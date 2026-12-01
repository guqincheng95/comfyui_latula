"""Package only maintained connector and relay sources (never generated config)."""
import sys, zipfile, json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
version=json.loads((root/'frontend/version.json').read_text())['name']
output=Path(sys.argv[1]);output.mkdir(parents=True,exist_ok=True)
package='comfyui_latula_connector'
common=[root/'remote'/package/n for n in ('__init__.py','connector.py','protocol.py','p2p.py','requirements.txt')]
readme=root/'docs/REMOTE_CONNECTION.md'
with zipfile.ZipFile(output/f'latula-remote-connector-v{version}.zip','w',zipfile.ZIP_DEFLATED) as z:
    for p in common:z.write(p,package+'/'+p.name)
    z.write(readme,package+'/README.md')
with zipfile.ZipFile(output/f'latula-remote-relay-v{version}.zip','w',zipfile.ZIP_DEFLATED) as z:
    for p in common:z.write(p,package+'/'+p.name)
    for name in ('relay.py','provision.py','requirements.txt'):z.write(root/'remote'/name,name)
    z.write(readme,'README.md')
