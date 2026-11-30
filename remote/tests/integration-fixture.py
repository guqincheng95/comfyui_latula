"""Only for native emulator test; uses the existing mock ComfyUI server, not the internet."""
import asyncio, hashlib, sys
from pathlib import Path
from aiohttp import web
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from relay import create_app
from comfyui_latula_connector.connector import run

async def main():
    token='fixture-mobile-'+'x'*32;agent='fixture-agent-'+'x'*32
    sha=lambda x:hashlib.sha256(x.encode()).hexdigest()
    runner=web.AppRunner(create_app({'fixture-device':{'mobile_sha256':sha(token),'agent_sha256':sha(agent)}}),access_log=None)
    await runner.setup();site=web.TCPSite(runner,'127.0.0.1',5174);await site.start()
    try: await run({'relay':'http://127.0.0.1:5174','device':'fixture-device','agent_token':agent,'comfy_port':5173},allow_test_http=True)
    finally: await runner.cleanup()
asyncio.run(main())
