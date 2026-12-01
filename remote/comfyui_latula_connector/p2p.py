"""Paired ComfyUI data channel. Binary, bounded windows; no generic network tunnel."""
import asyncio
import json
import logging
import tempfile
from urllib.parse import parse_qs, urlencode
import aiohttp
from .protocol import operation, MAX_BODY

CHUNK = 16 * 1024
WINDOW = 512 * 1024
MAX_UPLOAD = 500 * 1024 * 1024
MAX_DOWNLOAD = 2 * 1024 * 1024 * 1024
MAX_CONTROL = 4 * 1024 * 1024
LOG = logging.getLogger('latula.p2p')


def ice_urls(value):
    if not isinstance(value, list) or len(value) > 4 or any(not isinstance(s,str) or not s.startswith('stun:') or len(s)>256 or any(c.isspace() for c in s) or any(c in s for c in ('@','/','?','#')) for s in value):
        raise ValueError('Invalid STUN configuration')
    return value


def validate_offer(sdp):
    if not isinstance(sdp,str) or len(sdp.encode())>65536: raise ValueError('Invalid SDP')
    media=[line for line in sdp.splitlines() if line.startswith('m=')]
    if len(media)!=1 or not media[0].startswith('m=application '): raise ValueError('Only a data channel is supported')
    return sdp


class DataSession:
    def __init__(self, channel, session, origin):
        self.channel=channel;self.session=session;self.origin=origin
        self.request=None;self.file=None;self.received=0;self.credited=0;self.job=None;self.ack=None;self.closed=False
        self.deadline=None
        channel.on('message',self.receive)
        channel.on('close',self.close)
    def send(self, data):
        if self.channel.readyState!='open': raise ConnectionError('Data channel closed')
        self.channel.send(json.dumps(data,separators=(',',':')) if isinstance(data,dict) else data)
    def reset_deadline(self):
        if self.deadline:self.deadline.cancel()
        self.deadline=asyncio.get_running_loop().call_later(90,self.abort)
    def close(self):
        if self.closed:return
        self.closed=True
        if self.deadline:self.deadline.cancel()
        if self.job and not self.job.done():self.job.cancel()
        if self.ack and not self.ack.done():self.ack.cancel()
        if self.file:self.file.close();self.file=None
    def abort(self):
        self.close();self.channel.close()
    def receive(self,msg):
        try:
            self.reset_deadline()
            if isinstance(msg,bytes):
                if self.request is None or self.job or not self.file or len(msg)>CHUNK or self.received+len(msg)>self.request['length'] or self.received-self.credited+len(msg)>WINDOW:raise ValueError('Invalid data block')
                self.file.write(msg);self.received+=len(msg);return
            if not isinstance(msg,str) or len(msg)>16384:raise ValueError('Invalid control message')
            data=json.loads(msg);kind=data['type']
            if kind=='request':
                if self.request is not None or self.job:raise ValueError('Channel already busy')
                method,path,query=data['method'],data['path'],data.get('query','')
                if not operation(method,path,query):raise ValueError('Operation not allowed')
                length=data['length'];limit=MAX_UPLOAD if path=='/upload/image' else MAX_CONTROL
                if type(length) is not int or not 0<=length<=limit or (method=='GET' and length):raise ValueError('Invalid request length')
                if path=='/upload/image':
                    name=data.get('filename','')
                    if not isinstance(name,str) or not name or len(name)>255 or name in ('.','..') or any(c in name for c in ('/','\\',':','\x00','\r','\n')):raise ValueError('Invalid input filename')
                self.request=data;self.received=self.credited=0;self.file=tempfile.SpooledTemporaryFile(max_size=1024*1024,mode='w+b')
            elif kind=='window':
                if not self.request or self.job or data['offset']!=self.received or self.received<=self.credited:raise ValueError('Invalid upload window')
                self.credited=self.received;self.send({'type':'ack','offset':self.received})
            elif kind=='end':
                if not self.request or self.job or self.received!=self.request['length'] or data['offset']!=self.received or self.credited!=self.received:raise ValueError('Incomplete upload')
                self.file.seek(0);self.job=asyncio.create_task(self.handle())
            elif kind=='ack':
                if not self.ack or self.ack.done() or data['offset']!=self.expected_ack:raise ValueError('Unexpected ACK')
                self.ack.set_result(None)
            else:raise ValueError('Unknown message')
        except Exception:self.abort()
    async def send_bytes(self, status, mime, chunks, length=None, limit=MAX_BODY):
        if length is not None and not 0<=length<=limit:raise ValueError('Response exceeds size limit')
        mime=mime.split(';')[0];mime=mime if mime.startswith(('image/','video/','audio/')) or mime in ('application/json','application/octet-stream','text/plain') else 'application/octet-stream'
        self.send({'type':'response','status':status,'mime':mime,'length':length});self.started=True
        sent=0;credited=0
        async def flush():
            self.expected_ack=sent;self.ack=asyncio.get_running_loop().create_future()
            self.send({'type':'window','offset':sent});await asyncio.wait_for(self.ack,60);self.ack=None
        async for block in chunks:
            for i in range(0,len(block),CHUNK):
                chunk=block[i:i+CHUNK]
                if sent+len(chunk)>limit or (length is not None and sent+len(chunk)>length):raise ValueError('Response exceeds announced size')
                if sent-credited+len(chunk)>WINDOW:await flush();credited=sent
                # ACK windows also cap memory at the receiving application.
                self.send(chunk);sent+=len(chunk)
        if sent>credited:await flush()
        if length is not None and sent!=length:raise ValueError('Incomplete response')
        self.send({'type':'end','offset':sent})
    async def send_small(self,status,mime,body):
        async def chunks():yield body
        await self.send_bytes(status,mime,chunks(),len(body))
    async def handle(self):
        request=self.request;path=request['path'];self.started=False
        try:
            if path=='/upload/image':
                form=aiohttp.FormData();form.add_field('image',self.file,filename=request['filename'],content_type='application/octet-stream');form.add_field('type','input');form.add_field('overwrite','false')
                async with self.session.post(self.origin+path,data=form,allow_redirects=False,timeout=aiohttp.ClientTimeout(total=None,sock_read=90,connect=15)) as response:
                    from .connector import limited
                    await self.send_small(response.status,response.headers.get('Content-Type','application/json'),await limited(response))
            elif path=='/view':
                from .connector import authorized_view
                query=await authorized_view(self.session,self.origin,request['query'])
                if query is None:await self.send_small(404,'application/json',b'{"detail":"result not found in task history"}')
                else:
                    async with self.session.get(self.origin+path+'?'+query,allow_redirects=False,headers={'Accept-Encoding':'identity'},timeout=aiohttp.ClientTimeout(total=None,sock_read=90,connect=15)) as response:
                        lim=min(MAX_DOWNLOAD,request.get('response_limit',MAX_BODY))
                        if type(lim) is not int or lim<=0:raise ValueError('Invalid response limit')
                        if response.content_length is not None and response.content_length>lim:await self.send_small(413,'application/json',b'{"detail":"file exceeds preview or download limit"}')
                        else:await self.send_bytes(response.status,response.headers.get('Content-Type','application/octet-stream'),response.content.iter_chunked(CHUNK),response.content_length,lim)
            else:
                from .connector import execute
                status,mime,body=await execute(self.session,self.origin,request,body=self.file.read())
                await self.send_small(status,mime,body)
        except asyncio.CancelledError:raise
        except Exception:
            if not self.started and not self.closed:
                try:await self.send_small(502,'application/json',b'{"detail":"ComfyUI request failed; check queue before repeating a submission"}')
                except Exception:self.abort()
            else:self.abort()
        finally:
            if self.file:self.file.close();self.file=None
            self.request=None;self.job=None;self.received=self.credited=0
            if self.deadline:self.deadline.cancel();self.deadline=None


class PeerManager:
    def __init__(self,session,origin,stun):
        self.session=session;self.origin=origin;self.stun=ice_urls(stun);self.peers=set()
    async def offer(self,sdp):
        from aiortc import RTCPeerConnection, RTCConfiguration, RTCIceServer, RTCSessionDescription
        validate_offer(sdp)
        if len(self.peers)>=2:raise ValueError('Too many active paired connections')
        peer=RTCPeerConnection(RTCConfiguration(iceServers=[RTCIceServer(urls=url) for url in self.stun]));self.peers.add(peer)
        channels=[]
        @peer.on('datachannel')
        def open_channel(channel):
            if channels or channel.label!='latula-v1' or not channel.ordered:channel.close();return
            channels.append(DataSession(channel,self.session,self.origin))
        @peer.on('connectionstatechange')
        async def state():
            if peer.connectionState in ('failed','closed'):
                for c in channels:c.close()
                self.peers.discard(peer)
                if peer.connectionState!='closed':await peer.close()
        async def expire():
            await asyncio.sleep(35)
            if peer.connectionState!='connected':await peer.close();self.peers.discard(peer)
        asyncio.create_task(expire())
        try:
            await peer.setRemoteDescription(RTCSessionDescription(sdp=sdp,type='offer'))
            await asyncio.wait_for(peer.setLocalDescription(await peer.createAnswer()),12)
            return peer.localDescription.sdp
        except BaseException:await peer.close();self.peers.discard(peer);raise
    async def close(self):
        await asyncio.gather(*(p.close() for p in list(self.peers)),return_exceptions=True);self.peers.clear()
