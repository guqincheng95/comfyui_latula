import asyncio
import datetime
import hashlib
import ipaddress
import json
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import ssl
import tempfile
import unittest
from unittest.mock import patch
import aiohttp
from aiohttp import web
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from latula_connector_assistant.config import validate,import_pairing,find_legacy
from latula_connector_assistant.vault import Vault
from latula_connector_assistant.runtime import Runtime,probe_local,probe_relay
from relay import create_app

AGENT={"relay":"https://relay.example.invalid","device":"fixture-device","agent_token":"a"*43,"comfy_port":8188,"stun_servers":[]}
PHONE={"address":AGENT["relay"]+"/latula/v1/devices/"+AGENT["device"],"token":"b"*43}


class ConfigTests(unittest.TestCase):
    def test_import_pair_and_match(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"connector.json").write_text(json.dumps(AGENT));(p/"phone-pairing.json").write_text(json.dumps(PHONE))
            self.assertEqual(import_pairing(p),validate(AGENT,PHONE))
            (p/"phone-pairing.json").write_text(json.dumps({**PHONE,"address":"https://else.example.invalid"}))
            with self.assertRaises(ValueError):import_pairing(p)
    def test_reject_bad_values(self):
        for update in [{"relay":"http://relay.example.invalid"},{"relay":"https://me:pass@relay.example.invalid"},{"relay":"https://relay.example.invalid/other"},{"relay":"https://relay.example.invalid:99999"},{"comfy_port":True},{"comfy_port":65536},{"agent_token":"short"},{"device":"a/../b"},{"stun_servers":["turn:relay.example.invalid"]}]:
            with self.subTest(update=update), self.assertRaises(ValueError):validate({**AGENT,**update})
        with self.assertRaises(ValueError):validate(AGENT,{**PHONE,"token":AGENT["agent_token"]})
    def test_legacy_path(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"ComfyUI"/"custom_nodes"/"comfyui_latula_connector"/"connector.json";p.parent.mkdir(parents=True);p.write_text("{}")
            self.assertEqual(find_legacy(Path(d)),p)
            self.assertIsNone(find_legacy(Path(d)/"Other"))
    @unittest.skipUnless(os.name=="nt","DPAPI requires Windows")
    def test_dpapi(self):
        with tempfile.TemporaryDirectory() as d:
            v=Vault(Path(d)/"pairing.dpapi");bundle=validate(AGENT,PHONE);v.save(bundle)
            self.assertEqual(v.load(),bundle);self.assertNotIn(b"a"*43,v.path.read_bytes());self.assertNotIn(b"b"*43,v.path.read_bytes())
            v.clear();self.assertIsNone(v.load())


def tls_fixture(directory):
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"Latula test CA")])
    now=datetime.datetime.now(datetime.timezone.utc)
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now-datetime.timedelta(minutes=1)).not_valid_after(now+datetime.timedelta(days=1))
          .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),critical=False)
          .add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True).sign(key,hashes.SHA256()))
    p=Path(directory);certpath=p/"fixture.pem";keypath=p/"fixture-key.pem";certpath.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    keypath.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    server=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);server.load_cert_chain(certpath,keypath)
    client=ssl.create_default_context(cafile=str(certpath))
    return server,client


async def serve(app,context=None):
    runner=web.AppRunner(app,access_log=None);await runner.setup()
    site=web.TCPSite(runner,"127.0.0.1",0,ssl_context=context);await site.start()
    return runner,site._server.sockets[0].getsockname()[1]


class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_https_registration_and_local_api(self):
        # Test-only trusted local TLS CA; production continues to verify system trust.
        with tempfile.TemporaryDirectory() as d:
            server_context,client_context=tls_fixture(d)
            app=web.Application()
            async def stats(request):return web.json_response({"system":{"os":"fixture"},"devices":[]})
            app.router.add_get("/system_stats",stats)
            comfy,port=await serve(app)
            digest=lambda v:hashlib.sha256(v.encode()).hexdigest()
            devices={AGENT["device"]:{"agent_sha256":digest(AGENT["agent_token"]),"mobile_sha256":digest(PHONE["token"]),"stun_servers":[]}}
            relay,relay_port=await serve(create_app(devices),server_context)
            agent={**AGENT,"relay":f"https://127.0.0.1:{relay_port}","comfy_port":port}
            events=SimpleQueue();runtime=Runtime(events);original=aiohttp.ClientSession
            def session(*args,**kwargs):
                return original(*args,connector=aiohttp.TCPConnector(ssl=client_context),**kwargs)
            try:
                self.assertTrue(await probe_local(port))
                with patch("latula_connector_assistant.runtime.aiohttp.ClientSession",side_effect=session):
                    self.assertEqual(await probe_relay(agent["relay"]),"HTTPS / 0.06 正常")
                    self.assertTrue(runtime.start(agent));self.assertFalse(runtime.start(agent))
                    target=agent["relay"]+"/latula/v1/devices/"+agent["device"]+"/system_stats"
                    async with original(connector=aiohttp.TCPConnector(ssl=client_context)) as mobile:
                        headers={"Authorization":"Bearer "+PHONE["token"]}
                        for _ in range(50):
                            async with mobile.get(target,headers=headers) as r:
                                if r.status==200:
                                    self.assertEqual((await r.json())["system"]["os"],"fixture");break
                            await asyncio.sleep(.1)
                        else:self.fail("desktop runner never registered with relay")
                        async with mobile.get(target) as r:self.assertEqual(r.status,401)
                    runtime.stop()
                    for _ in range(50):
                        if not runtime.running:break
                        await asyncio.sleep(.1)
                    self.assertFalse(runtime.running)
                    messages=[]
                    while True:
                        try:messages.append(events.get_nowait())
                        except Empty:break
                    self.assertIn(("relay","已连接"),messages)
                    self.assertIn(("run","已停止"),messages)
            finally:
                runtime.stop()
                if runtime.thread:await asyncio.to_thread(runtime.thread.join,5)
                await relay.cleanup();await comfy.cleanup()


if __name__=="__main__":unittest.main()
