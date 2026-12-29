"""Static cross-check of device HALs against the image's ARM ELF exports."""
from functools import lru_cache
from pathlib import Path
import re,sys,subprocess
from raw_ext4 import Ext4
from unpack_system import B,TOP,ROOT,require
from bootimage import sha256

V=TOP/"refs/vendor18"
S=ROOT/"hardware/stock-system"
SENSOR=V/"gprimeltezt/proprietary/lib/hw/sensors.vendor.msm8916.so"
RIL=V/"fortuna3g/proprietary/vendor/lib"
NFC=S/"lib/hw/nfc_nci.MSM8916.so"
VLIB="/system/vendor/lib/"
LIBRARIES={VLIB+"hw/sensors.vendor.msm8916.so":SENSOR,
           VLIB+"libsec-ril.so":RIL/"libsec-ril.so",
           VLIB+"libsec-ril-dsds.so":RIL/"libsec-ril-dsds.so",
           VLIB+"hw/nfc_nci.msm8916.so":NFC}

class ElfCheck:
    def __init__(self,im):
        self.im=im
        self.cache=B/"abi"
        self.cache.mkdir(exist_ok=True)
    @lru_cache(maxsize=None)
    def get(self,name):
        for parent in ("/system/vendor/lib","/system/lib","/system/apex/com.android.runtime/lib/bionic",
                       "/system/system_ext/lib","/system/product/lib","/system/apex/com.android.art.release/lib"):
            if name in self.im.ls(parent) and self.im.ls(parent)[name][0].startswith("10"):
                return self.im.read(parent+"/"+name)
        raise KeyError(name)
    @lru_cache(maxsize=None)
    def elf(self,data):
        require(data[:6]==b'\x7fELF\x01\x01' and data[18:20]==b"\x28\x00","not 32-bit ARM ELF")
        p=self.cache/(sha256(data)+".so")
        if not p.is_file():p.write_bytes(data)
        text=subprocess.check_output(["readelf","-W","-d","--dyn-syms",p],text=True)
        deps=set(re.findall(r"\(NEEDED\).*?\[([^\]]+)\]",text))
        exports,imports=set(),set()
        for l in text.splitlines():
            # GNU readelf renders ARM STT_GNU_IFUNC as three tokens.
            v=l.replace("<OS specific>: 10","IFUNC").split()
            if len(v)<8 or not v[0].endswith(":") or v[4] not in ("GLOBAL","WEAK"):continue
            n=v[7].split("@")[0]
            if v[6]!="UND" and v[5] in {"DEFAULT","PROTECTED"}:exports.add(n)
            if v[6]=="UND" and v[4]=="GLOBAL":imports.add(n)
        return deps,exports,imports
    def audit(self,path,data,extra=()):
        deps,own,imports=self.elf(data)
        exports=set(own)
        pending=list(deps|set(extra))
        seen,missing=set(),set()
        while pending:
            n=pending.pop()
            if n in seen:continue
            seen.add(n)
            try:children,e,i=self.elf(self.get(n))
            except KeyError:
                missing.add(n)
                continue
            exports.update(e)
            pending.extend(children-seen)
        unresolved=imports-exports
        print(path,"NEEDED",len(deps),"total",len(seen),"imports",len(imports),
              "missing libraries",sorted(missing),"unknown symbols",sorted(unresolved),flush=True)
        return missing,unresolved
    def check(self,read_from_image=True):
        errors=0
        for path,src in LIBRARIES.items():
            d=self.im.read(path) if read_from_image else src.read_bytes()
            extra=("libshim_secril.so",) if "libsec-ril" in path else ()
            if any(self.audit(path,d,extra)):errors+=1
        return errors

if __name__=="__main__":
    final="--final" in sys.argv
    im=Ext4(B/("system.img" if final else "source.img"))
    audit=ElfCheck(im)
    if not final:
        for path in [VLIB+"libsec-ril.so",VLIB+"hw/camera.vendor.msm8916.so",VLIB+"hw/nfc_nci.msm8916.so"]:
            audit.audit("base "+path,im.read(path),("libshim_secril.so",) if "libsec-ril" in path else ())
    sys.exit(audit.check(final))
