"""Opt-in first-party ComfyUI companion. No local network listener or generic proxy."""
import asyncio
import base64
import json
import logging
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
import aiohttp
from .protocol import MAX_BODY, MAX_WIRE, ID, operation, valid_free_request

LOG = logging.getLogger('latula.connector')

async def limited(response):
    data = bytearray()
    async for chunk in response.content.iter_chunked(65536):
        data.extend(chunk)
        if len(data) > MAX_BODY:
            raise ValueError('远程单文件超过 32 MiB')
    return bytes(data)

async def authorized_view(session,origin,query):
    # Caller must first validate the path/query with operation().
    args={k:v[0] for k,v in parse_qs(query,keep_blank_values=True).items()};task=args.pop('task')
    async with session.get(origin+'/history/'+task,allow_redirects=False) as response:
        history=json.loads(await limited(response)).get(task,{})
    allowed=any(isinstance(item,dict) and item.get('filename')==args['filename'] and item.get('subfolder','')==args['subfolder'] and item.get('type','output')==args['type'] for node in history.get('outputs',{}).values() for category in ('images','gifs','videos','audio') for item in node.get(category,[]))
    return urlencode(args) if allowed else None

async def execute(session, origin, call, *, body=None):
    method, path, query = call['method'], call['path'], call.get('query','')
    if not operation(method, path, query):
        return 403, 'application/json', b'{"detail":"operation not permitted"}'
    if body is None:body = base64.b64decode(call.get('body',''), validate=True)
    if len(body)>MAX_BODY: raise ValueError('body too large')
    content_type = call.get('content_type','application/json')
    if path == '/queue' and method == 'POST':
        data = json.loads(body)
        if set(data) != {'delete'} or not isinstance(data['delete'], list) or len(data['delete']) != 1 or not isinstance(data['delete'][0],str) or not ID.fullmatch(data['delete'][0]):
            return 403, 'application/json', b'{"detail":"single queued task only"}'
        async with session.get(origin+'/queue',allow_redirects=False) as response:
            queue = json.loads(await limited(response))
            if not any(item[1]==data['delete'][0] for item in queue.get('queue_pending',[])):
                return 409,'application/json',b'{"detail":"task is no longer queued"}'
    if path == '/free':
        if not valid_free_request(body):
            return 400, 'application/json', b'{"detail":"invalid resource release request"}'
        async with session.get(origin + '/queue', allow_redirects=False) as response:
            if response.status != 200:
                return 503, 'application/json', '{"detail":"无法确认 ComfyUI 队列状态"}'.encode()
            queue = json.loads(await limited(response))
        if not isinstance(queue, dict) or not all(isinstance(queue.get(key), list) for key in ('queue_running', 'queue_pending')):
            return 503, 'application/json', '{"detail":"无法确认 ComfyUI 队列状态"}'.encode()
        if queue['queue_running'] or queue['queue_pending']:
            return 409, 'application/json', '{"detail":"ComfyUI 有正在执行或排队的任务，请等队列空闲后再释放"}'.encode()
        async with session.post(origin + '/free', json={'unload_models': True, 'free_memory': True}, allow_redirects=False) as response:
            if 200 <= response.status < 300:
                return 200, 'application/json', b'{"accepted":true}'
            status = response.status if 400 <= response.status < 600 else 502
            return status, 'application/json', json.dumps({'detail': 'ComfyUI 拒绝释放请求，HTTP ' + str(response.status)}, ensure_ascii=False).encode()
    if path == '/view':
        query=await authorized_view(session,origin,query)
        if query is None:return 404,'application/json',b'{"detail":"result not found in task history"}'
    # Upload through a constrained multipart parser, rebuilding a single input file.
    if path == '/upload/image':
        from email.parser import BytesParser
        from email import policy
        msg = BytesParser(policy=policy.default).parsebytes(('Content-Type: '+content_type+'\r\nMIME-Version: 1.0\r\n\r\n').encode()+body)
        parts = list(msg.iter_parts())
        media = [p for p in parts if p.get_param('name',header='content-disposition')=='image' and p.get_filename()]
        if len(media)!=1: raise ValueError('one media file required')
        item=media[0]; name=item.get_filename()
        if not name or any(c in name for c in ('/','\\',':','\x00')) or name in ('.','..'): raise ValueError('invalid filename')
        form=aiohttp.FormData();form.add_field('image',item.get_payload(decode=True),filename=name,content_type='application/octet-stream');form.add_field('type','input');form.add_field('overwrite','false')
        payload, headers = form, {}
    elif method=='POST':
        payload,headers=body,{'Content-Type':'application/json'}
    else: payload,headers=None,{}
    async with session.request(method,origin+path+('?' + query if query else ''),data=payload,headers=headers,allow_redirects=False) as response:
        if 300<=response.status<400: raise ValueError('unexpected redirect')
        return response.status,response.headers.get('Content-Type','application/octet-stream'),await limited(response)

async def run(config, *, allow_test_http=False):
    relay=config['relay'].rstrip('/');device=config['device'];token=config['agent_token'];port=config.get('comfy_port',8188)
    url=urlsplit(relay)
    if not (url.scheme=='https' or allow_test_http and url.scheme=='http' and url.hostname=='127.0.0.1') or not url.hostname or url.username or url.password or url.query or url.fragment or url.path not in ('','/') or not ID.fullmatch(device) or not isinstance(port,int) or not 1<=port<=65535:
        raise ValueError('连接配置无效：需要 HTTPS 中继、设备 ID 和本地 ComfyUI 端口')
    origin=f'http://127.0.0.1:{port}'
    timeout=aiohttp.ClientTimeout(total=150,connect=15)
    from .p2p import PeerManager
    async with aiohttp.ClientSession(timeout=timeout,trust_env=False) as session:
        peers=PeerManager(session,origin,config.get('stun_servers',[]))
        try:
            await connect_loop(session,relay,device,token,origin,peers)
        finally:await peers.close()

async def connect_loop(session,relay,device,token,origin,peers):
        while True:
            try:
                async with session.ws_connect(relay+'/latula/v1/agent/'+device,headers={'Authorization':'Bearer '+token},heartbeat=20,max_msg_size=MAX_WIRE,autoclose=True) as ws:
                    LOG.info('拉图远程连接组件：已连接中继')
                    # Bounded concurrency; only the local API is reachable.
                    pending=set()
                    async def respond(call):
                        try:
                            if call.get('kind')=='p2p_offer':
                                answer=await peers.offer(call['sdp']);status,mime,body=200,'application/json',json.dumps({'sdp':answer,'type':'answer'}).encode()
                            else:status,mime,body=await execute(session,origin,call)
                        except Exception: status,mime,body=502,'application/json',b'{"detail":"local ComfyUI request failed or exceeded size limit"}'
                        await ws.send_json({'id':call['id'],'status':status,'content_type':mime,'body':base64.b64encode(body).decode('ascii')})
                    try:
                        async for message in ws:
                            if message.type!=aiohttp.WSMsgType.TEXT: break
                            call=json.loads(message.data)
                            if len(pending)>=4: await ws.send_json({'id':call['id'],'status':503,'content_type':'application/json','body':base64.b64encode(b'{"detail":"connector busy"}').decode()});continue
                            task=asyncio.create_task(respond(call));pending.add(task)
                            def finished(t):
                                pending.discard(t)
                                if not t.cancelled(): t.exception()
                            task.add_done_callback(finished)
                    finally:
                        for task in pending:task.cancel()
                        await asyncio.gather(*pending,return_exceptions=True)
            except asyncio.CancelledError: raise
            except Exception: LOG.warning('拉图远程连接组件：连接断开，稍后重连')
            await asyncio.sleep(3)
