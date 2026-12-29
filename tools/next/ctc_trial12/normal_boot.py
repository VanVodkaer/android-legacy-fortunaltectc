# SPDX-License-Identifier: Apache-2.0
"""Produce the normal ARMv7 board boot and verify the optional existing HW1 Magisk integration offline."""
from pathlib import Path
import json, os, sys, hashlib, subprocess, tempfile, gzip, zipfile, struct
tool=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(tool))
from bootimage import read_image,parse_newc,unpack_ramdisk,sha256,pad,android_id,HDR,FOOT,require,BOOT
from raw_ext4 import Ext4
R3='7c5761f3aa9b04631badbb179edb7995f5a77822c9a2a329dc46fcba4888f0c4'
NORMAL='5b1215d3dedd46f994d40f74471d9e2a2a7285fba4a95083600abd445dff01bb'
HW='76f92de7d50d0b707777a232f7f1a4eb0df7eaaee2261b27faf8b21f0fa93baa'
APP='89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7'
def pack(head,parts):
    q=list(head)
    q[1]=len(parts[0]);q[3]=len(parts[1])
    q[13]=android_id(parts)+head[13][20:]
    result=pad(HDR.pack(*q))+b''.join(map(pad,parts))+FOOT
    h,parsed,cmd,tail=read_image(result)
    require(len(result)<BOOT and tail==FOOT and parsed==parts and tuple(q)==h and h[10]>>25==12,'legacy header')
    return result
def normal(src,kernel,system,app,target):
    require(os.getuid()!=0 and not target.exists() and target.resolve()==target,'fresh staging')
    target.mkdir(mode=0o700)
    original=src.read_bytes()
    require(sha256(original)==R3 and sha256(kernel.read_bytes())==NORMAL,'source identity')
    h,p,cmd,foot=read_image(original)
    require(pack(h,p)==original and [h[j] for j in (2,4,7,8)]==[0x80008000,0x82000000,0x81e00000,2048],'legacy offsets')
    require(not p[2] and sha256(p[3])==HW and foot==FOOT,'device tree')
    dt=target/'board.dtb'
    dt.write_bytes(p[3][2048:])
    def get(path,name,kind='s'):
        return subprocess.check_output(['fdtget','-t',kind,dt,path,name],text=True).strip()
    require(get('/','model')=='Samsung FORTUNA PROJECT Rev11' and get('/','qcom,board-id','x')=='ce08ff01 b','revision')
    require(get('/firmware/android/fstab/system','dev')=='/dev/block/platform/soc.0/7824900.sdhci/by-name/system','native root')
    def rd(buf):
        return {entry.name:(entry.fields[1:4],entry.data) for entry in parse_newc(unpack_ramdisk(buf))}
    files=rd(p[1])
    require(sha256(files['init'][1])=='634c9e739563ffb9778b5b9efbe499797565084160a10dff8ff9d7d7ce650640','ordinary Android init')
    fs=Ext4(system)
    require(files['fstab.qcom'][1]==fs.read('/system/vendor/etc/fstab.qcom'),'matching fstab')
    require(not any(x in files['init'][1] for x in (b'ctc12g5309w',b'CTC_TRIAL',b'CTC_SESSION')),'normal first stage')
    require(sha256(fs.read('/system/bin/init'))=='88442e1ccc769c7bce91e28d39e6e3c219458fff05bd2886552818aefadbbecc','normal second stage')
    require(not any(x in cmd for x in ('permissive','enforcing=0','ctcvirt','init=','console=tty')),'boot options')
    p[0]=kernel.read_bytes()
    plain=pack(h,p)
    (target/'plain.img').write_bytes(plain)
    report=dict(plain=sha256(plain),plain_bytes=len(plain),qcdt=HW,kernel=NORMAL,base=R3,cmdline=cmd,
        fstab=sha256(files['fstab.qcom'][1]),first_stage=sha256(files['init'][1]),ordinary_init=True)
    if app:
        require(sha256(app.read_bytes())==APP,'official Magisk 31.1')
        # Invoke the existing pinned offline recipe. Preserve verity and encryption.
        recipe=tool/'ctc11b/rebuild_boot.py'
        require(sha256(recipe.read_bytes())=='552e44f632b326a86d3c9bd836b2817f604fca7fe364d426a390bb1098c63a07','recipe')
        body=recipe.read_text()
        body=body[body.index('with tempfile.TemporaryDirectory() as directory:'):body.index('    rebuilt=pack(h,parts)')]
        require('KEEPVERITY="true"' in body and 'KEEPFORCEENCRYPT="true"' in body and 'PATCHVBMETAFLAG="false"' in body,'expected settings')
        variables=dict(globals(),testing=True,app=app,plain=plain,parts=list(p))
        exec(compile(body,str(recipe),'exec'),variables)
        rooted=pack(h,variables['parts'])
        a,b,c,d=read_image(rooted)
        packed=rd(b[1])
        require(c==cmd and d==foot and b[0]==p[0] and b[2:]==p[2:] and packed['fstab.qcom']==files['fstab.qcom'],'unchanged board')
        require(all(packed[k]==files[k] for k in files if k not in ('init','TRAILER!!!')),'unchanged ramdisk metadata')
        (target/'manager.img').write_bytes(rooted)
        report.update(manager=sha256(rooted),manager_bytes=len(rooted),manager_apk=APP,roundtrip=True)
    (target/'boot.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    print('boot',report['plain'],report.get('manager'))
if __name__=='__main__':
    normal(*[None if q=='-' else Path(q) for q in sys.argv[1:]])
