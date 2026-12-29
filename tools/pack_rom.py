"""Package local raw images using a v3 native recovery update-binary."""
from pathlib import Path
import os,shutil,zipfile,json,subprocess
from bootimage import ROOT,W,OUT,require,sha256,BOOT,SYSTEM
from test_installer import BIN,ZIP,CHECK
from unpack_system import B,TOP,digest

def put(z,name,src,mode=0o644,compress=False):
    info=zipfile.ZipInfo(name,date_time=(2026,1,1,0,0,0))
    info.create_system=3
    info.external_attr=(0o100000|mode)<<16
    info.compress_type=zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
    if isinstance(src,bytes):z.writestr(info,src)
    else:
        info.file_size=src.stat().st_size
        with open(src,"rb") as f,z.open(info,"w") as out:
            shutil.copyfileobj(f,out,1024**2)

def build(probe):
    path=CHECK if probe else ZIP
    exe="probe" if probe else "install"
    binary=(W/"installer"/exe).read_bytes()
    require(binary==(TOP/"updater/arm"/(exe+"-release")).read_bytes() and b"test-root/" not in binary,
            "invalid updater")
    require(binary.startswith(b"\x7fELF\x01\x01") and binary[18:20]==b"\x28\0","expected ARM32")
    if not probe:
        state=json.loads((ROOT/"docs/system-edits.json").read_text())
        for name,p,limit in [("system",B/"system.img",SYSTEM),("boot",W/"boot.img",BOOT)]:
            expected=state[name]
            require(expected.encode() in binary and digest(p)==expected and p.stat().st_size<=limit,
                    "binary/payload mismatch "+name)
    note=b"# SM-G5309W CTC Rev11 only. Native API 3 updater. "
    note+=b"READ ONLY\n" if probe else b"UNSIGNED EXPERIMENTAL BUILD. Back up first.\n"
    if probe:require(b"system.img" not in binary and b"boot.img" not in binary,"probe code")
    tmp=B/(path.name+".part")
    with zipfile.ZipFile(tmp,"w",allowZip64=False) as z:
        put(z,BIN,binary,0o755)
        put(z,"META-INF/com/google/android/updater-script",note)
        if not probe:
            put(z,"boot.img",W/"boot.img")
            put(z,"system.img",B/"system.img",compress=True)
    with zipfile.ZipFile(tmp) as z:
        require(z.testzip() is None,"bad CRC")
        require(len(z.namelist())==(2 if probe else 4),"unexpected ZIP layout")
    if not probe:
        subprocess.run([TOP/"updater/host/install-release","--verify-zip",tmp],check=True,
                       stdout=subprocess.DEVNULL)
    dst=B/path.name
    tmp.replace(dst)
    draft=path.with_suffix(".zip.partial")
    shutil.copyfile(dst,draft)
    require(digest(dst)==digest(draft),"copy error")
    draft.replace(path)
    print(path.name,path.stat().st_size,digest(dst),flush=True)

if __name__=="__main__":
    OUT.mkdir(exist_ok=True)
    build(True)
    build(False)
