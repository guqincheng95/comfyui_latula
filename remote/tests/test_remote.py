import asyncio
import hashlib
import json
import sys
import unittest
from pathlib import Path
from aiohttp import web, ClientSession, FormData
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from relay import create_app
from comfyui_latula_connector.connector import run
from comfyui_latula_connector.protocol import operation

class RemoteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.received=[];self.runners=[];self.agent=None;self.idle=False
        self.media=b'fixture image bytes'; self.task='test-task'; self.name='猫+image.png'
        app=web.Application(client_max_size=550*1024*1024)
        async def stats(req):return web.json_response({'system':{'os':'fixture'}})
        async def schema(req):return web.json_response({'SomeNode':{'input':{'required':{}}}})
        async def upload(req):
            form=await req.post();self.received.append(('upload',form['image'].file.read(),form['type'],form['overwrite']));return web.json_response({'name':'input.png'})
        async def prompt(req):
            self.received.append(('prompt',await req.json()));return web.json_response({'prompt_id':self.task})
        async def history(req):
            return web.json_response({self.task:{'status':{'completed':True},'outputs':{'1':{'images':[{'filename':self.name,'subfolder':'test dir','type':'output'}]}}}})
        async def view(req):
            self.received.append(('view',dict(req.query)));return web.Response(body=self.media,content_type='image/png')
        async def queue(req):
            if req.method=='POST':self.received.append(('cancel',await req.json()));return web.json_response({})
            return web.json_response({'queue_pending':[] if self.idle else [[0,self.task]],'queue_running':[]})
        async def free(req):
            self.received.append(('free',await req.json()))
            return web.Response(status=200)
        for path,handler in [('/system_stats',stats),('/object_info',schema),('/view',view),('/history/{id}',history)]:app.router.add_get(path,handler)
        app.router.add_post('/upload/image',upload);app.router.add_post('/prompt',prompt);app.router.add_route('*','/queue',queue);app.router.add_post('/free',free)
        self.comfy_port=await self.start(app)
        sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
        self.relay_port=await self.start(create_app({'device-a':{'agent_sha256':sha('fixture-agent'),'mobile_sha256':sha('fixture-mobile')},'device-b':{'agent_sha256':sha('other-agent'),'mobile_sha256':sha('other-mobile')}}))
        self.origin=f'http://127.0.0.1:{self.relay_port}';self.address=self.origin+'/latula/v1/devices/device-a';self.session=ClientSession(headers={'Authorization':'Bearer fixture-mobile'})
    async def start(self,app):
        runner=web.AppRunner(app,access_log=None);await runner.setup();site=web.TCPSite(runner,'127.0.0.1',0);await site.start();self.runners.append(runner);return site._server.sockets[0].getsockname()[1]
    async def asyncTearDown(self):
        if self.agent:self.agent.cancel();await asyncio.gather(self.agent,return_exceptions=True)
        await self.session.close()
        for runner in reversed(self.runners):await runner.cleanup()
    async def test_full_flow_and_auth(self):
        async with self.session.get(self.address+'/system_stats') as r:self.assertEqual(r.status,503)
        self.agent=asyncio.create_task(run({'relay':self.origin,'device':'device-a','agent_token':'fixture-agent','comfy_port':self.comfy_port},allow_test_http=True))
        for _ in range(100):
            async with self.session.get(self.address+'/system_stats') as r:
                if r.status==200:self.assertEqual((await r.json())['system']['os'],'fixture');break
            await asyncio.sleep(.02)
        else:self.fail('agent not connected')
        async with self.session.get(self.address+'/object_info') as r:self.assertIn('SomeNode',await r.json())
        form=FormData();form.add_field('image',b'bytes',filename='input.png');form.add_field('overwrite','true');form.add_field('subfolder','unwanted')
        async with self.session.post(self.address+'/upload/image',data=form) as r:self.assertEqual((await r.json())['name'],'input.png')
        self.assertIn(('upload',b'bytes','input','false'),self.received)
        async with self.session.post(self.address+'/prompt',json={'prompt':{'1':{'class_type':'SaveImage','inputs':{}}}}) as r:self.assertEqual((await r.json())['prompt_id'],self.task)
        async with self.session.get(self.address+'/history/'+self.task) as r:self.assertTrue((await r.json())[self.task]['status']['completed'])
        args={'filename':self.name,'subfolder':'test dir','type':'output','task':self.task}
        async with self.session.get(self.address+'/view',params=args) as r:self.assertEqual(r.status,200);self.assertEqual(await r.read(),self.media)
        async with self.session.get(self.address+'/view',params={**args,'filename':'other.png'}) as r:self.assertEqual(r.status,404)
        async with self.session.post(self.address+'/queue',json={'clear':True}) as r:self.assertEqual(r.status,403)
        async with self.session.post(self.address+'/queue',json={'delete':[self.task]}) as r:self.assertEqual(r.status,200)
        flags={'unload_models':True,'free_memory':True}
        async with self.session.post(self.address+'/free',json={'free_memory':True}) as r:self.assertEqual(r.status,400)
        async with self.session.post(self.address+'/free',json=flags,headers={'Authorization':'Bearer fixture-agent'}) as r:self.assertEqual(r.status,401)
        async with self.session.post(self.address+'/free',json=flags) as r:self.assertEqual(r.status,409)
        self.assertFalse(any(action[0]=='free' for action in self.received))
        self.idle=True
        async with self.session.post(self.address+'/free',json=flags) as r:
            self.assertEqual(r.status,200);self.assertTrue((await r.json())['accepted'])
        self.assertIn(('free',flags),self.received)
        async with self.session.get(self.address+'/other') as r:self.assertEqual(r.status,403)
        async with self.session.get(self.address+'/system_stats',headers={'Authorization':'Bearer fixture-agent'}) as r:self.assertEqual(r.status,401)
        async with self.session.get(self.origin+'/latula/v1/devices/device-b/system_stats') as r:self.assertEqual(r.status,401)
        self.assertEqual(sum(x[0]=='prompt' for x in self.received),1)
        self.agent.cancel();await asyncio.gather(self.agent,return_exceptions=True);self.agent=None
        await asyncio.sleep(.1)
        async with self.session.get(self.address+'/system_stats') as r:self.assertEqual(r.status,503)
    async def test_data_channel_live_and_signal_shutdown(self):
        asyncio.get_running_loop().set_debug(False)
        from aiortc import RTCPeerConnection, RTCConfiguration, RTCSessionDescription
        from comfyui_latula_connector.p2p import CHUNK,WINDOW
        self.agent=asyncio.create_task(run({'relay':self.origin,'device':'device-a','agent_token':'fixture-agent','comfy_port':self.comfy_port},allow_test_http=True))
        for _ in range(100):
            async with self.session.get(self.address+'/system_stats') as r:
                if r.status==200:break
            await asyncio.sleep(.02)
        else:self.fail('agent not connected')
        pc=RTCPeerConnection(RTCConfiguration(iceServers=[]));channel=pc.createDataChannel('latula-v1',ordered=True);opened=asyncio.Event();messages=asyncio.Queue()
        channel.on('open',opened.set);channel.on('message',messages.put_nowait)
        async def rpc(path,method='GET',body=b'',filename=None,limit=32*1024*1024):
            route,_,query=path.partition('?');send=lambda obj:channel.send(json.dumps(obj))
            send({'type':'request','path':route,'query':query,'method':method,'length':len(body),'filename':filename,'response_limit':limit})
            for offset in range(0,len(body),WINDOW):
                window=body[offset:offset+WINDOW]
                for n in range(0,len(window),CHUNK):channel.send(window[n:n+CHUNK])
                send({'type':'window','offset':offset+len(window)})
                self.assertEqual(json.loads(await asyncio.wait_for(messages.get(),30)),{'type':'ack','offset':offset+len(window)})
            send({'type':'end','offset':len(body)})
            result=json.loads(await asyncio.wait_for(messages.get(),30));self.assertEqual(result['type'],'response');out=bytearray()
            while True:
                msg=await asyncio.wait_for(messages.get(),30)
                if isinstance(msg,bytes):out.extend(msg);continue
                info=json.loads(msg);self.assertEqual(info['offset'],len(out))
                if info['type']=='end':return result,bytes(out)
                self.assertEqual(info['type'],'window');send({'type':'ack','offset':len(out)})
        try:
            await pc.setLocalDescription(await pc.createOffer())
            async with self.session.post(self.address+'/p2p/offer',json={'sdp':pc.localDescription.sdp},headers={'Authorization':'Bearer fixture-agent'}) as r:self.assertEqual(r.status,401)
            async with self.session.post(self.address+'/p2p/offer',json={'sdp':pc.localDescription.sdp}) as r:
                self.assertEqual(r.status,200);answer=await r.json()
            await pc.setRemoteDescription(RTCSessionDescription(sdp=answer['sdp'],type='answer'));await asyncio.wait_for(opened.wait(),12)
            # Stop the actual signaling listener and its websocket. Established WebRTC must survive.
            relay_runner=self.runners.pop();await relay_runner.cleanup()
            _,data=await rpc('/system_stats');self.assertEqual(json.loads(data)['system']['os'],'fixture')
            flags=b'{"unload_models":true,"free_memory":true}'
            header,_=await rpc('/free','POST',flags);self.assertEqual(header['status'],409)
            self.idle=True
            header,data=await rpc('/free','POST',flags);self.assertEqual(header['status'],200);self.assertTrue(json.loads(data)['accepted'])
            sample=(b'latula-binary-'*((34*1024*1024)//14+1))[:34*1024*1024] # above old relay limit
            _,data=await rpc('/upload/image','POST',sample,'p2p.png');self.assertEqual(json.loads(data)['name'],'input.png');self.assertEqual(hashlib.sha256(self.received[-1][1]).digest(),hashlib.sha256(sample).digest())
            _,data=await rpc('/prompt','POST',b'{"prompt":{}}');self.assertEqual(json.loads(data)['prompt_id'],self.task)
            self.media=sample
            from urllib.parse import urlencode
            args={'filename':self.name,'subfolder':'test dir','type':'output','task':self.task}
            response,_=await rpc('/view?'+urlencode(args));self.assertEqual(response['status'],413)
            response,data=await rpc('/view?'+urlencode(args),limit=2*1024*1024*1024);self.assertEqual(response['status'],200);self.assertEqual(hashlib.sha256(data).digest(),hashlib.sha256(sample).digest())
            self.assertEqual(sum(x[0]=='prompt' for x in self.received),1)
        finally:await pc.close()

    def test_operation_boundaries(self):
        self.assertTrue(operation('POST','/free'))
        self.assertFalse(operation('POST','/free','unexpected=1'))
        for method,path in [('GET','/'),('GET','/userdata'),('POST','/interrupt'),('GET','/free'),('POST','/view'),('GET','/history/a/b')]:self.assertFalse(operation(method,path))
        self.assertFalse(operation('GET','/view','filename=a.png&subfolder=../other&type=output&task=task'))
        self.assertFalse(operation('GET','/view','filename=a.png&subfolder=&type=input&task=task'))

if __name__=='__main__': unittest.main()
