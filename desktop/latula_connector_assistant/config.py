"""Validate only the existing provision.py pairing format; no self-provisioned tokens."""
import json
from pathlib import Path
from urllib.parse import urlsplit
from comfyui_latula_connector.protocol import ID
from comfyui_latula_connector.p2p import ice_urls


def _token(value):
    return isinstance(value, str) and 32 <= len(value) <= 512 and all(c.isascii() and (c.isalnum() or c in "-_") for c in value)


def validate(agent, phone=None):
    if not isinstance(agent,dict):
        raise ValueError("电脑配对资料格式错误")
    relay=agent.get("relay","")
    try:
        u=urlsplit(relay);port=u.port
    except (ValueError,TypeError):
        raise ValueError("中继地址格式错误") from None
    if not isinstance(relay,str) or len(relay)>512 or any(c.isspace() for c in relay) or u.scheme!="https" or not u.hostname or u.username or u.password or u.path not in ("","/") or u.query or u.fragment or (port is not None and not 1<=port<=65535):
        raise ValueError("需要有效的 HTTPS 中继地址")
    relay=relay.rstrip("/")
    device=agent.get("device")
    if not isinstance(device,str) or not ID.fullmatch(device) or not _token(agent.get("agent_token")):
        raise ValueError("电脑配对凭据无效")
    port=agent.get("comfy_port",8188)
    if type(port) is not int or not 1<=port<=65535:
        raise ValueError("ComfyUI 端口无效")
    stun=ice_urls(agent.get("stun_servers",[]))
    agent={"relay":relay,"device":device,"agent_token":agent["agent_token"],"comfy_port":port,"stun_servers":stun}
    if phone is not None:
        if not isinstance(phone,dict) or phone.get("address")!=relay+"/latula/v1/devices/"+device or not _token(phone.get("token")):
            raise ValueError("手机配对资料与电脑配对资料不匹配")
        if phone["token"]==agent["agent_token"]:
            raise ValueError("手机和电脑凭据不能相同")
        phone={"address":phone["address"],"token":phone["token"]}
    return {"agent":agent,"phone":phone}


def read_json(path):
    path=Path(path)
    if path.stat().st_size>32768:
        raise ValueError("配对文件过大")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def import_pairing(path):
    path=Path(path)
    if path.is_dir():
        path=path/"connector.json"
    agent=read_json(path)
    companion=path.with_name("phone-pairing.json")
    return validate(agent,read_json(companion) if companion.is_file() else None)


def find_legacy(root):
    if not root:
        return None
    root=Path(root)
    locations=[root,root/"ComfyUI"]
    for base in locations:
        p=base/"custom_nodes"/"comfyui_latula_connector"/"connector.json"
        if p.is_file():return p
    return None
