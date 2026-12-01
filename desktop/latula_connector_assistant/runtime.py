"""Stand-alone frontend to the unchanged 0.06 ComfyUI-specific transport."""
import asyncio
import logging
import threading
import time
from queue import SimpleQueue
import aiohttp
from comfyui_latula_connector.connector import connect_loop
from comfyui_latula_connector.p2p import PeerManager
from .config import validate


class RelayHandler(logging.Handler):
    def __init__(self,events):
        super().__init__(logging.INFO);self.events=events
    def emit(self,record):
        # Only the two pre-existing fixed messages, never exception text/credentials.
        msg=record.getMessage()
        if msg=="拉图远程连接组件：已连接中继":
            self.events.put(("relay","已连接"))
        elif msg=="拉图远程连接组件：连接断开，稍后重连":
            self.events.put(("relay","连接中断 · 重试中"))


async def bounded(response,limit):
    data=bytearray()
    async for chunk in response.content.iter_chunked(16384):
        data.extend(chunk)
        if len(data)>limit:raise ValueError("response too large")
    return bytes(data)


async def probe_local(port):
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=3),trust_env=False) as s:
            async with s.get(f"http://127.0.0.1:{port}/system_stats",allow_redirects=False) as r:
                if r.status==200 and "application/json" in r.headers.get("Content-Type",""):
                    # ComfyUI returns a JSON object containing system and device metadata.
                    data=await bounded(r,1024*1024)
                    import json
                    value=json.loads(data)
                    return isinstance(value,dict) and "system" in value
    except Exception:pass
    return False


async def probe_relay(relay):
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5),trust_env=False) as s:
            async with s.get(relay+"/healthz",allow_redirects=False) as r:
                if r.status!=200:return "服务器 HTTP "+str(r.status)
                data=await bounded(r,8192)
                import json
                value=json.loads(data)
                if value.get("version")=="0.06" and value.get("p2p_signaling") is True:return "HTTPS / 0.06 正常"
                return "服务协议不匹配"
    except aiohttp.ClientConnectorCertificateError:return "HTTPS 证书验证失败"
    except Exception:return "服务器不可达或超时"


class Runtime:
    def __init__(self,events=None):
        self.events=events if events is not None else SimpleQueue()
        self.thread=None
        self.stop_request=threading.Event()
        self.lock=threading.Lock()
    @property
    def running(self):
        return self.thread is not None and self.thread.is_alive()
    def start(self,agent):
        agent=validate(agent)["agent"]
        with self.lock:
            if self.running:return False
            self.stop_request.clear()
            self.thread=threading.Thread(target=self._worker,args=(agent,),name="LatulaTransport",daemon=True)
            self.thread.start()
        return True
    def stop(self):
        self.stop_request.set()
    def _worker(self,agent):
        handler=RelayHandler(self.events)
        logger=logging.getLogger("latula.connector")
        old=logger.level;logger.setLevel(logging.INFO);logger.addHandler(handler)
        self.events.put(("run","运行中"));self.events.put(("relay","正在连接"))
        try:asyncio.run(self._run(agent))
        except Exception:self.events.put(("diagnostic","连接组件启动失败，请重新导入配对资料或检查网络。"))
        finally:
            logger.removeHandler(handler);logger.setLevel(old)
            self.events.put(("run","已停止"));self.events.put(("relay","未连接"));self.events.put(("p2p","未连接"))
    async def _run(self,agent):
        origin=f"http://127.0.0.1:{agent['comfy_port']}"
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=150,connect=15),trust_env=False) as session:
            peers=PeerManager(session,origin,agent["stun_servers"])
            task=asyncio.create_task(connect_loop(session,agent["relay"],agent["device"],agent["agent_token"],origin,peers))
            try:
                while not self.stop_request.is_set() and not task.done():
                    count=sum(p.connectionState=="connected" for p in list(peers.peers))
                    self.events.put(("p2p",f"直连会话 {count}" if count else "等待手机直连"))
                    await asyncio.sleep(0.5)
                if task.done():await task
            finally:
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)
                await peers.close()


def diagnose(events,port,relay=None):
    def work():
        async def check():
            local,cloud=await asyncio.gather(probe_local(port),probe_relay(relay) if relay else asyncio.sleep(0,result="尚未导入配对"))
            events.put(("local","ComfyUI 已在线" if local else "ComfyUI 未响应"))
            events.put(("health",cloud))
        try:asyncio.run(check())
        except Exception:events.put(("diagnostic","检测未能完成，请重试。"))
        finally:events.put(("checked",True))
    threading.Thread(target=work,name="LatulaDiagnosis",daemon=True).start()
