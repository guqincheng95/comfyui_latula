"""Latula application-specific relay; run behind an HTTPS reverse proxy, one worker."""
import argparse
import asyncio
import base64
import hashlib
import hmac
import json
import uuid
import ssl
from pathlib import Path
from aiohttp import web, WSMsgType
from comfyui_latula_connector.protocol import MAX_BODY, MAX_WIRE, operation, valid_free_request
from comfyui_latula_connector.p2p import validate_offer, ice_urls


def create_app(devices):
    app=web.Application(client_max_size=MAX_BODY)
    connected={}; outstanding={}
    def authorize(request, role):
        record=devices.get(request.match_info['device'],{})
        supplied=request.headers.get('Authorization','')
        token=supplied.removeprefix('Bearer ') if supplied.startswith('Bearer ') else ''
        expected=record.get(role+'_sha256','')
        if not token or not expected or not hmac.compare_digest(hashlib.sha256(token.encode()).hexdigest(),expected):
            raise web.HTTPUnauthorized(text='{"detail":"配对凭据无效，请重新配对"}',content_type='application/json')
        return request.match_info['device']
    async def agent(request):
        device=authorize(request,'agent')
        if device in connected: raise web.HTTPConflict()
        ws=web.WebSocketResponse(heartbeat=20,max_msg_size=MAX_WIRE,compress=False)
        connected[device]=ws;outstanding[device]={}
        try:
            await ws.prepare(request)
            async for msg in ws:
                if msg.type!=WSMsgType.TEXT: break
                try:
                    data=json.loads(msg.data);future=outstanding[device].get(data['id'])
                    if future and not future.done():
                        body=base64.b64decode(data['body'],validate=True);status=int(data['status']);mime=data['content_type'].split(';')[0]
                        if len(body)>MAX_BODY or not 200<=status<=599 or 300<=status<400: raise ValueError()
                        if not (mime.startswith(('image/','video/','audio/')) or mime in ('application/json','application/octet-stream','text/plain')): mime='application/octet-stream'
                        future.set_result((status,mime,body))
                except (ValueError,KeyError,TypeError): await ws.close(code=1008);break
        finally:
            connected.pop(device,None)
            for future in outstanding.pop(device,{}).values():
                if not future.done(): future.set_result((503,'application/json',b'{"detail":"connector disconnected; confirm task before retrying"}'))
        return ws
    async def mobile(request):
        device=authorize(request,'mobile');method=request.method;path='/'+request.match_info['operation'];query=request.raw_path.partition('?')[2]
        if path=='/p2p/config' and method=='GET' and not query:
            return web.json_response({'stun_servers':ice_urls(devices[device].get('stun_servers',[]))})
        offer=path=='/p2p/offer' and method=='POST' and not query
        if not offer and not operation(method,path,query): raise web.HTTPForbidden()
        ws=connected.get(device)
        if not ws or ws.closed: return web.json_response({'detail':'电脑连接组件离线，请确认 ComfyUI 已启动'},status=503)
        requests=outstanding[device]
        if len(requests)>=4: return web.json_response({'detail':'远程通道繁忙'},status=429)
        if offer:
            if request.content_length is not None and request.content_length>131072: raise web.HTTPRequestEntityTooLarge(max_size=131072,actual_size=request.content_length)
            data=bytearray()
            async for chunk in request.content.iter_chunked(16384):
                data.extend(chunk)
                if len(data)>131072:raise web.HTTPRequestEntityTooLarge(max_size=131072,actual_size=len(data))
            try:sdp=validate_offer(json.loads(data)['sdp'])
            except (ValueError,KeyError,TypeError):raise web.HTTPBadRequest()
            body=b''
        else:
            body = await request.read()
            if path == '/free' and not valid_free_request(body):
                return web.json_response({'detail': 'invalid resource release request'}, status=400)
        if connected.get(device) is not ws or ws.closed: return web.json_response({'detail':'电脑连接组件离线'},status=503)
        if len(requests)>=4: return web.json_response({'detail':'远程通道繁忙'},status=429)
        identifier=uuid.uuid4().hex;future=asyncio.get_running_loop().create_future();requests[identifier]=future
        try:
            message={'id':identifier,'kind':'p2p_offer','sdp':sdp} if offer else {'id':identifier,'method':method,'path':path,'query':query,'content_type':request.headers.get('Content-Type','application/json'),'body':base64.b64encode(body).decode('ascii')}
            await ws.send_json(message)
            status,mime,data=await asyncio.wait_for(future,timeout=20 if offer else 150)
            return web.Response(status=status,body=data,content_type=mime,headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
        except (asyncio.TimeoutError,ConnectionError): return web.json_response({'detail':'电脑响应超时；提交状态不明时请核对队列，不会自动重提'},status=504)
        finally: requests.pop(identifier,None)
    async def shutdown(app):
        await asyncio.gather(*(ws.close(code=1001) for ws in list(connected.values())),return_exceptions=True)
    app.on_shutdown.append(shutdown)
    async def health(request):return web.json_response({'status':'ok','version':'0.06','p2p_signaling':True})
    app.router.add_get('/healthz',health)
    app.router.add_get('/latula/v1/agent/{device}',agent)
    app.router.add_route('*','/latula/v1/devices/{device}/{operation:.*}',mobile)
    return app

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--devices',required=True);p.add_argument('--port',type=int,default=8765);p.add_argument('--host',default='127.0.0.1');p.add_argument('--tls-cert');p.add_argument('--tls-key');args=p.parse_args()
    if bool(args.tls_cert)!=bool(args.tls_key):p.error('both TLS certificate and key required')
    if args.host!='127.0.0.1' and not args.tls_cert:p.error('public listener requires valid TLS')
    context=None
    if args.tls_cert:
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.minimum_version=ssl.TLSVersion.TLSv1_2;context.load_cert_chain(args.tls_cert,args.tls_key)
    web.run_app(create_app(json.loads(Path(args.devices).read_text())),host=args.host,port=args.port,ssl_context=context,access_log=None)
