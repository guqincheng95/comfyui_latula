"""Only the ComfyUI operations needed by the paired Latula phone are transported."""
import json
import re
from urllib.parse import parse_qs

MAX_BODY = 32 * 1024 * 1024
MAX_WIRE = 46 * 1024 * 1024
ID = re.compile(r'^[A-Za-z0-9_-]{1,128}$')


def operation(method, path, query=''):
    if method == 'GET' and not query and (path in ('/system_stats', '/object_info', '/queue') or re.fullmatch(r'/history/[A-Za-z0-9_-]{1,128}', path)):
        return True
    if method == 'POST' and not query and path in ('/prompt', '/upload/image', '/queue', '/free'):
        return True
    if method == 'GET' and path == '/view':
        args = parse_qs(query, keep_blank_values=True)
        if set(args) != {'filename', 'subfolder', 'type', 'task'} or any(len(v) != 1 for v in args.values()):
            return False
        filename, subfolder, kind, task = (args[k][0] for k in ('filename','subfolder','type','task'))
        return bool(ID.fullmatch(task) and filename and '/' not in filename and '\\' not in filename and filename not in ('.','..') and kind in ('output','temp') and not any(c in filename+subfolder for c in ('\x00','\\',':')) and (not subfolder or all(p not in ('','.','..') for p in subfolder.split('/'))))
    return False


def valid_free_request(body):
    if len(body) > 256:
        return False
    try:
        data = json.loads(body)
    except (ValueError, UnicodeError):
        return False
    return (
        isinstance(data, dict)
        and set(data) == {'unload_models', 'free_memory'}
        and data['unload_models'] is True
        and data['free_memory'] is True
    )
