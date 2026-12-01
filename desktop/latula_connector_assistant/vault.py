"""Current-user DPAPI storage; never store unencrypted pairing by default."""
from __future__ import annotations
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import tempfile
from .config import validate


class Blob(ctypes.Structure):
    _fields_=[("cbData",wintypes.DWORD),("pbData",ctypes.POINTER(ctypes.c_ubyte))]


def crypt(data:bytes, decrypt=False):
    if os.name!="nt":
        raise OSError("配对凭据持久化仅支持 Windows DPAPI")
    crypt32=ctypes.WinDLL("crypt32",use_last_error=True)
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    source=(ctypes.c_ubyte*len(data)).from_buffer_copy(data)
    src=Blob(len(data),ctypes.cast(source,ctypes.POINTER(ctypes.c_ubyte)))
    result=Blob()
    args=[ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    fn=crypt32.CryptUnprotectData if decrypt else crypt32.CryptProtectData
    fn.argtypes=args;fn.restype=wintypes.BOOL
    kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
    if not fn(ctypes.byref(src),None,None,None,None,1,ctypes.byref(result)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:return ctypes.string_at(result.pbData,result.cbData)
    finally:kernel.LocalFree(ctypes.cast(result.pbData,ctypes.c_void_p))


def default_path():
    return Path(os.environ.get("LOCALAPPDATA",str(Path.home()))) / "Latula" / "Connector" / "pairing.dpapi"


class Vault:
    def __init__(self,path=None):
        self.path=Path(path) if path else default_path()
    def load(self):
        if not self.path.exists():return None
        if self.path.stat().st_size>131072:raise ValueError("本机配对文件异常")
        value=json.loads(crypt(self.path.read_bytes(),True))
        return validate(value["agent"],value.get("phone"))
    def save(self,bundle):
        value=validate(bundle["agent"],bundle.get("phone"))
        data=crypt(json.dumps(value,ensure_ascii=False).encode("utf-8"))
        self.path.parent.mkdir(parents=True,exist_ok=True)
        fd,temp=tempfile.mkstemp(dir=self.path.parent,prefix=".pairing-")
        try:
            with os.fdopen(fd,"wb") as f:f.write(data)
            os.replace(temp,self.path)
        finally:
            if os.path.exists(temp):os.unlink(temp)
    def clear(self):
        self.path.unlink(missing_ok=True)
