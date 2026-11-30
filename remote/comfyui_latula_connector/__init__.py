"""ComfyUI custom_nodes entry point; disabled until expressly configured."""
import asyncio
import json
import logging
import threading
from pathlib import Path
from .connector import run
NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}
config_path = Path(__file__).with_name('connector.json')
if config_path.is_file():
    def start():
        try: asyncio.run(run(json.loads(config_path.read_text(encoding='utf-8'))))
        except Exception: logging.getLogger('latula.connector').error('拉图连接配置无效，请检查 connector.json')
    threading.Thread(target=start,daemon=True,name='LatulaConnector').start()
