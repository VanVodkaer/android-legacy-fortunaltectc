#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Offline re-build in this workspace only. No ADB, flashing, root, or network."""
import hashlib, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
def require(flag, message):
    if not flag:
        raise ValueError(message)
def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()
def main():
    require(sys.version_info >= (3,11) and sys.platform == "linux" and os.getuid()!=0, "WSL Linux, Python 3.11+, normal account required")
    require(len(sys.argv)==1, "No command line arguments needed")
    script=Path(__file__).resolve()
    require(script.parent.name=="ctc_trial12" and script.parents[2].name=="tools","Use tools/next/ctc_trial12/reproduce.py from the workspace")
    wp=script.parents[3]
    t=script.parents[1]
    w=Path.home()/"g5309w"
    lab=w/"lab"
    build=lab/"los19"
    sdk=build/"prebuilts/sdk/tools/linux/bin"
    java=build/"prebuilts/jdk/jdk11/linux-x86"
    sign=build/"build/make/target/product/security"
    cross=w/"cross"
    cache=lab/"ctc12-tools/aapt2-8.7"
    require(sha(cache)=="5c2d1f8c7a78809bddac9be986b28f1d59c5d7bc6d3c28ce58a6dd13ff328bd5","Google aapt2 8.7.3-12006047 build tool")
    require(shutil.disk_usage(lab).free > 65*1024**3 and lab.resolve()==lab,"65 GiB scratch space in WSL")
    env=dict(HOME=str(Path.home()),LANG="C.UTF-8",LC_ALL="C.UTF-8",PATH=":".join(str(i/"usr/bin") for i in (cross,lab/"sysroot",w/"sysroot"))+":/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
             PYTHONDONTWRITEBYTECODE="1",LD_LIBRARY_PATH=":".join(str(i/"usr/lib/x86_64-linux-gnu") for i in (cross,lab/"sysroot",w/"sysroot")))
    for key,val in dict(W=w,TOP=w,WP=wp,LAB=lab,TD=t,TOP12=build,A32=lab/"ctc12r2",B32=lab/"armv7-r3",L12=lab/"armv7-handoff",CROSSDIR=cross,QROOT=lab/"sysroot",AUX=w/"sysroot",SDK=sdk,SIGN=sign,JAVA_HOME=java).items():
        env[key]=str(val)
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=lab,prefix="c3-rebuild-") as tmp:
        d=Path(tmp)
        def call(*args, code=None, overlay=False):
            cur=dict(env)
            if overlay:
                cur["PATH"]=f"{java}/bin:{sdk}:"+cur["PATH"]
            result=subprocess.run(args,input=code,env=cur,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,cwd=d,text=True,errors="replace")
            if result.returncode:
                raise ValueError(result.stdout[-2400:])
            print(result.stdout.strip()[-198:],flush=True)
        py=("/usr/bin/python3","-IBu")
        def run(name,*args):
            call(*py,script.parent/(name+".py"),*args)
        print("1/5  R3 base and resource overlay",flush=True)
        call(*py,"-",code="import sys,os\nfrom pathlib import Path\nTD=Path(os.environ['TD'])\nsys.path[:0]=[str(TD/q) for q in ['ctc_audio12','boot12_lab','ctc_storage12']]+[str(TD.parent)]\nfrom labdelta import *\npath=Path.cwd()/'prod-r3.ext4'\nneed(sha(R2)==R2_ARCHIVE and sha(R3)==P3,'archive')\nchanges=blocks(gzip.decompress(R3.read_bytes()))\nassert len(changes)>0\nbase=hashlib.sha256()\nwith tarfile.open(R2,'r|gz',bufsize=STEP) as tr:\n entry=next(m for m in tr if m.name=='demo/system.ext4')\n need(entry.isreg() and entry.size==SIZE,'entry')\n with tr.extractfile(entry) as inp, path.open('xb') as out:\n  for i in range(SIZE//STEP):\n   buf=inp.read(STEP)\n   need(len(buf)==STEP,'short')\n   base.update(buf)\n   out.write(patch(buf,changes.get(i)))\nneed(base.hexdigest()==R2_HASH and sha(path)==R3_HASH,'replay')\nprint('OK - R3 input',R3_HASH)\n")
        call("/bin/bash","-s","--","overlay",code="set -eu\nO=\"$TD/ctc_trial12/timeout\"\ntest ! -e \"$1\"\nmkdir \"$1\"\ncd \"$1\"\naapt2 compile --dir \"$O/res\" -o items.zip\naapt2 link --manifest \"$O/AndroidManifest.xml\" -I \"$TOP12/prebuilts/sdk/32/public/android.jar\" --no-resource-deduping --no-resource-removal -o raw.apk items.zip\nzipalign -f 4 raw.apk aligned.apk\njava -jar \"$SDK/../lib/apksigner.jar\" sign --key \"$SIGN/platform.pk8\" --cert \"$SIGN/platform.x509.pem\" --min-sdk-version 32 --v4-signing-enabled false --out CtcTimeout.apk aligned.apk\nzipalign -c 4 CtcTimeout.apk\njava -jar \"$SDK/../lib/apksigner.jar\" verify --print-certs CtcTimeout.apk |grep 'SHA-256'\nsha256sum CtcTimeout.apk\naapt2 dump resources CtcTimeout.apk|head -10\naapt2 dump xmltree --file res/xml/overlays.xml CtcTimeout.apk |head -9\naapt2 dump xmltree --file AndroidManifest.xml CtcTimeout.apk|grep -E 'priority|Static|targetPackage|hasCode|resourcesMap'\n",overlay=True)
        print("2/5  ARMv7 ACL kernel",flush=True)
        call(*py,"-",d/"kernel",code="import sys,os\nfrom pathlib import Path\nTD=Path(os.environ['TD'])\nsys.path[:0]=[str(TD/q) for q in ['ctc_audio12','boot12_lab','ctc_storage12']]+[str(TD.parent)]\nimport kernel\nkernel.HIST={'board':('board03','recipe01','a149261d96ee147ed3ca42bea0143f6f53c1173a0c39c1214cd8d93012a1117c')}\nkernel.run('board',Path(os.environ['A32'])/'archive01',Path(os.environ['W'])/'toolchain',Path(os.environ['B32']),Path(sys.argv[1]))")
        print("3/5  Normal system and boot",flush=True)
        hw=wp/"SM-G5309W-R11.4-Lite-HW1"
        run("product",d/"prod-r3.ext4",lab/"armv7-handoff/check-firmware01/audio.primary.msm8916.so",d/"overlay/CtcTimeout.apk",cache,d/"daily","--ram","--rev11-mdp","--rev11-io")
        usbtools=t/'ctc_display12'
        patch=usbtools/'legacy-review.patch'
        require(sha(patch)=='e7d8f14e18bbf312777686394c20351575e92fe9edc7a69a83723ef91459b87a','USB compatibility source')
        print("3b  USB transport for kernel 3.10",flush=True)
        env.update(CTC_USB_WORK=str(d/'usbsource'),CTC_FFS_PATCH=str(patch),CTC_SYNC_KERNEL="3.10")
        call('/bin/bash',usbtools/'build_usb12.sh')
        adbd=d/'usbsource/out/target/product/fortunaltectc/system/apex/com.android.adbd/bin/adbd'
        require(sha(adbd)=='5381dbc5891954b8d818cbaa38e086463740b836c373f1fcfde0c9e3ff74cf60','same Rev11 USB binary')
        call(*py,usbtools/'usb35.py',d/'daily/system.img',adbd,d/'usb')
        system=d/'usb/system.img'
        run("normal_boot",lab/"armv7-r3/image03/lab-only.boot.bin",d/"kernel/zImage",system,hw/"Apps/Magisk-v31.1.apk",d/"normal")
        print('3c  WCNSS, dedicated clock, Bluetooth and UI fixes',flush=True)
        call(*py,usbtools/'driver36.py',system,d/'radio36')
        call(*py,usbtools/'driver37.py',d/'radio36/system.img',d/'radio37')
        call(*py,usbtools/'driver38.py',d/'radio37/system.img',d/'radio38')
        call(*py,'-',code="from pathlib import Path\nimport sys,os\nsys.path.insert(0,str(Path(os.environ['TD']).parent))\nfrom raw_ext4 import Ext4\nPath('before.apk').write_bytes(Ext4('radio38/system.img').read('/system/system_ext/priv-app/SystemUI/SystemUI.apk'))")
        call(*py,usbtools/'quick_header.py',d/'before.apk',d/'header')
        print('3d  Isolated 19.1 HAL1 and matching framework boot image',flush=True)
        cw=d/'camera'
        cw.mkdir()
        env.update(CTC_CAM_WORK=str(cw),JOBS='4')
        call(*py,usbtools/'prep_hal12.py')
        call('/bin/bash',usbtools/'build_cam12.sh')
        call(*py,usbtools/'driver39.py',d/'radio38/system.img',cw/'out',d/'header/SystemUI.apk',d/'driver39')
        system=d/'driver39/system.img'
        require(sha(system)=='84415bd75c2a2007634019f891e3fff0eae2f722000b38cb14fbbf7a6c88238c','C3.9 full system')
        call(*py,usbtools/'driver40.py',system,d/'driver40')
        system=d/'driver40/system.img'
        require(sha(system)=='ef535dfb917d7005d53d42ed9d1a11d1fe72dc2557c08c2bba93ef3eb55c918c','C4.0 full system')
        print("3e  Unmodified vold reference and Rev11 compatibility",flush=True)
        vol=cw/'out/target/product/fortunaltectc/system/bin/vold'
        env.update(CTC_DISK_VARIANT='base',CTC_DISK_SOURCE=str(build/'system/vold/Utils.cpp'))
        call('/bin/bash',usbtools/'build_disk12.sh')
        require(sha(vol)=='88a7256b5d2def09f3a72c91dcaaf28356055f8a0f15ffebff3e121dd696319e','original vold')
        env.update(CTC_DISK_VARIANT='rev11',CTC_DISK_SOURCE=str(cw/'port1/system/vold/Utils.cpp'))
        call('/bin/bash',usbtools/'build_disk12.sh')
        require(sha(vol)=='b53533323df10483e0d0d58ef498c3b4f70a31dac7bcedba4b0848819c225eca','rev11 vold')
        call(*py,usbtools/'driver41.py',system,vol,d/'driver41')
        system=d/'driver41/system.img'
        require(sha(system)=='5790377196d63106765e3750e2aec1bdb34a91d5d2d810b93a246d6a3d0ed849','C4.1 full system')
        init=cw/'out/target/product/fortunaltectc/system/bin/init'
        env.update(CTC_SOCKET_VARIANT='base',CTC_SOCKET_SOURCE=str(build/'system/core/init/service_utils.cpp'))
        call('/bin/bash',usbtools/'build_sockets12.sh')
        require(sha(init)=='88442e1ccc769c7bce91e28d39e6e3c219458fff05bd2886552818aefadbbecc','original second-stage init')
        env.update(CTC_SOCKET_VARIANT='rev11',CTC_SOCKET_SOURCE=str(cw/'port1/system/core/init/service_utils.cpp'))
        call('/bin/bash',usbtools/'build_sockets12.sh')
        require(sha(init)=='048c947f7a3aa4efbb21f85a85a922db5259641ac38b87f18e5c2f3401da2427','Rev11 socket descriptor names')
        call(*py,usbtools/'driver42.py',system,init,d/'driver42')
        system=d/'driver42/system.img'
        require(sha(system)=='fddfe5608774079806f68cf36578cf8ac1258f0d03fb08343b03d03d5c457468','C4.2 full system')
        print("3f  Native netd, Lineage home overlay and audited trust anchors",flush=True)
        # Reuse accumulated Soong output and its read-only source overlay.
        netd=cw/'out/target/product/fortunaltectc/system/bin/netd'
        env.update(CTC_NET_WORK=str(cw),CTC_NET_VARIANT='base')
        call('/bin/bash',usbtools/'build_net12.sh')
        require(sha(netd)=='5aba29dca5a3730274bc9bc6aa112a0fce067677158674ad69249241e6596b55','original netd')
        env['CTC_NET_VARIANT']='rev11'
        call('/bin/bash',usbtools/'build_net12.sh')
        require(sha(netd)=='90a2b623a081bb7131eddd5e55eef2ee0accbce4dae76d79de436acc4abaafe7','netd route fallback')
        call('/bin/bash',usbtools/'hide_ime43.sh',d/'trebuchet43')
        call('/usr/bin/g++','-Wall','-Wextra','-Werror','-std=c++17',usbtools/'net43_test.cpp','-o',d/'net43_test')
        call(d/'net43_test')
        roots=usbtools/'roots43'
        if not roots.is_dir():
            roots=d/'roots43'
            call(*py,usbtools/'fetch_ca43.py',roots)
        call(*py,usbtools/'driver43.py',system,netd,d/'trebuchet43/TrebuchetOverlay.apk',roots,d/'driver43')
        system=d/'driver43/system.img'
        require(sha(system)=='ce2124fa6615512506538f31e9bb8121ced950290e0bb024abd295c0cc25eb96','C4.3 system')
        print("4/5  Full ZIP and boot choices, fixture tests",flush=True)
        run("package",system,d/"normal/manager.img",hw,d/"release")
        run("options",system,d/"normal",d/"options")
        print("5/5  Checking three pre-recorded ZIP digests",flush=True)
        for directory,wanted,tests in [
            ("release","d6f2ef7d66d89a110ea996251c550b7e1de769ed5a1491161b041da25e0d3815",38),
            ("options/NoRoot","c2ac383bd310712dc0fc264008ab4df86420fc47e3230f0c592e9c9f95677d62",20),
            ("options/Magisk311","ec1c4ca8f06e237b11c43fe760ff79e1206107f472a43ca3b6ea5eed75ae54c1",20)]:
            folder=d/directory
            r=json.loads((folder/"report.json").read_bytes())
            require(r["tests"]==tests and sha(folder/r["zip"])==r["sha256"]==wanted, directory)
            print("PASS",r["tests"],r["zip"],wanted,flush=True)
    print("Reproduction verified. Scratch space removed.")
if __name__=="__main__":
    main()
