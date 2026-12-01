"""Create one paired device. Keep generated files out of Git."""
import argparse, hashlib, json, secrets
from pathlib import Path
from urllib.parse import urlsplit
from comfyui_latula_connector.p2p import ice_urls
p=argparse.ArgumentParser();p.add_argument('--relay',required=True);p.add_argument('--directory',required=True);p.add_argument('--comfy-port',type=int,default=8188);p.add_argument('--stun',action='append',default=[]);args=p.parse_args()
try:stun=ice_urls(args.stun)
except ValueError:p.error('invalid STUN URL')
u=urlsplit(args.relay)
if u.scheme!='https' or not u.hostname or u.username or u.password or u.query or u.fragment or u.path not in ('','/'):p.error('use an HTTPS origin')
if not 1<=args.comfy_port<=65535:p.error('invalid port')
output=Path(args.directory);output.mkdir(mode=0o700,parents=True,exist_ok=False)
device=secrets.token_hex(12);agent=secrets.token_urlsafe(32);mobile=secrets.token_urlsafe(32);relay=args.relay.rstrip('/')
for name,data in [('devices.json',{device:{'agent_sha256':hashlib.sha256(agent.encode()).hexdigest(),'mobile_sha256':hashlib.sha256(mobile.encode()).hexdigest(),'stun_servers':stun}}),('connector.json',{'relay':relay,'device':device,'agent_token':agent,'comfy_port':args.comfy_port,'stun_servers':stun}),('phone-pairing.json',{'address':relay+'/latula/v1/devices/'+device,'token':mobile})]:
    path=output/name
    with path.open('x',encoding='utf8') as f:f.write(json.dumps(data,indent=2)+'\n')
    path.chmod(0o600)
print('配对文件已创建。仅通过私密渠道交付对应设备；修改密钥后重启中继。')
