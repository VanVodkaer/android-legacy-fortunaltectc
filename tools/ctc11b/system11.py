"""Add Chinese defaults to a copy of the verified SM-G5309W system image.
The manager is distributed separately as the unmodified, release-signed APK.
"""
from bootimage import ROOT,W,SYSTEM,require,sha256
from raw_ext4 import Ext4
from unpack_system import TOP,B,digest
from pathlib import Path
import subprocess,json,os
H=Path(__file__).resolve().parent
OUT=TOP/'build/r11b'
OUT.mkdir(exist_ok=True)
base=B/'system.img'
basehash="989dea8a395d4fe95eb601710894b750cafca3222600299b80af7a3d52fde905"
def edit():
    require(digest(base)==basehash and base.stat().st_size==SYSTEM,"base must be the verified R11 release")
    subprocess.run(["python3",H/"test_regional.py"],check=True)
    dest=OUT/"system.img"
    tmp=OUT/"regional-tmp.img"
    require(not tmp.is_symlink() and not dest.is_symlink(),"unexpected link")
    subprocess.run(["cp","--sparse=always",base,tmp],check=True)
    im=Ext4(tmp,False)
    props=im.read("/system/build.prop")
    require(b"ro.ctc.board=G5309W-R11-AOI1\n" in props and b"ro.adb.secure=1\n" in props and b"persist.sys.timezone=" not in props,"base props")
    props+=b"\n# Defaults for R11. Existing /data property selections have priority.\nro.ctc.revision=11.2\npersist.sys.timezone=Asia/Shanghai\n"
    im.replace("/system/build.prop",props)
    for name,folder,template in [("ctc-regional.rc","/system/etc/init/","bootstat.rc"),
                                 ("ctc-regional.sh","/system/bin/","settings")]:
        data=(H/name).read_bytes().replace(b"\r\n",b"\n").rstrip(b"\n")+b"\n"
        require(b"\r" not in data and b"\0" not in data,"text file")
        im.replace(folder+name,data,folder+template)
    require(len(im.edits)==3,"expected files")
    subprocess.run(["e2fsck","-fn",tmp],check=True)
    require(tmp.stat().st_size==SYSTEM,"partition size")
    systemhash=digest(tmp)
    if dest.exists():require(digest(dest)==systemhash,"do not replace a labeled image")
    os.replace(tmp,dest)
    manifest=dict(base=basehash,system=systemhash,edits=im.edits)
    (OUT/"system.json").write_text(json.dumps(manifest,indent=2)+"\n")
    (ROOT/"logs/system-11b.json").write_text(json.dumps(manifest,indent=2)+"\n")
    print("system.img",SYSTEM,systemhash)
if __name__=="__main__":edit()
