"""Verify the two builds, the installed base and the kernel-only boot image delta."""
from pathlib import Path
import json,hashlib,sys,os,re,subprocess as sp
from bootimage import read_image,parse_newc,unpack_ramdisk,sha256,BOOT,FOOT,ROOT,W,SYSTEM
from vidc import check,sha
T=Path(os.environ['TOP'])
D=T/'build/r115'
H=Path(__file__).resolve().parent
SYS=T/'build/r114/system.img'
BASE=T/'build/r11b/ispd-m311'
OLD=BASE/'boot-Magisk311/boot.img'
PRE=BASE/'boot-NoRoot/boot.img'
FB=W/'r114/fb/recovery.img'
base_sha='0fff5baefe8059d465075182f20b183ea56e750dbbbb415f0d3197a8ce599580'
pre_sha='c4975c6884d3c8ac70883fd6724698bfed357f81a4a08b33150401862fb1e9f2'
sys_sha='b1f67c95a1eb0cbcd5b544968aee13326dfa2974990e764f4e0c27fd38772c42'
fb_sha='5dae41ee7ecd3838fab280219dc22c2832a924552285de26bb081a6f8d920779'
def base():
    check(sha(OLD)==base_sha and sha(PRE)==pre_sha and sha(SYS)==sys_sha and
          SYS.stat().st_size==SYSTEM and FB.stat().st_size==12806160 and sha(FB)==fb_sha,'base')
    r=json.loads((W/'r114/fb/verified.json').read_bytes())
    s=json.loads((W/'r114/installed.json').read_bytes())
    check(r['recovery']==fb_sha and r['boot']==s['boot']==base_sha and s['system']==sys_sha,'phone record')
def check_ram(r1,r2,root,plain):
    def rd(r):return {x.name:(x.fields[1:4],x.data) for x in parse_newc(unpack_ramdisk(r))}
    a,b=rd(r1),rd(r2)
    keys=[k for k in a if a[k]!=b.get(k)]
    check(a.keys()==b.keys() and keys==(['.backup/.magisk'] if root else []),'unplanned ramdisk change')
    if root:
        k=keys[0]
        prev=hashlib.sha1(PRE.read_bytes()).hexdigest().encode()
        now=hashlib.sha1(plain).hexdigest().encode()
        check(a[k][0]==b[k][0] and a[k][1].count(prev)==1 and a[k][1].replace(prev,now)==b[k][1],'manager SHA1')
    else:check(r1==r2,'non-root ramdisk bytes')
    return dict(entries=len(a),changes=keys)
def audit(label,rep,primary,replay,dst):
    base()
    a,b=D/label/'out',D/rep/'out'
    old=T/'k11bobj'
    v=json.loads((D/rep/'replay.json').read_bytes())
    k=a/'arch/arm/boot/zImage'
    for n in ('arch/arm/boot/Image','arch/arm/boot/zImage','Module.symvers','.config','include/config/kernel.release','System.map'):
        check(sha(a/n)==sha(b/n),n)
        if n in ('Module.symvers','.config','include/config/kernel.release'):check(sha(a/n)==sha(old/n),n+' vs base')
    check(sha(k)==v['kernel'] and b'/home/' not in (a/'arch/arm/boot/Image').read_bytes(),'kernel verification')
    out={'system':sys_sha,'fb1':fb_sha,'kernel':sha(k),'config':sha(a/'.config'),'module_abi':sha(a/'Module.symvers'),
       'version':(a/'include/config/kernel.release').read_text().strip(),'repeat_kernel':True,'pairs':{}}
    plain=(D/primary/'new-plain.img').read_bytes()
    for title,installed,name,root in [('plain',PRE,'new-plain.img',False),('manager',OLD,'new-with-manager.img',True)]:
        new=(D/primary/name).read_bytes()
        check(new==(D/replay/name).read_bytes() and len(new)<BOOT,'repeated boot')
        h1,p1,c1,f1=read_image(installed.read_bytes())
        h2,p2,c2,f2=read_image(new)
        delta=[i for i in range(len(h1)) if h1[i]!=h2[i]]
        check(set(delta)<={1,3,13} and c1==c2 and f1==f2==FOOT and p1[2:]==p2[2:],'boot metadata')
        check(p1[0]==(old/'arch/arm/boot/zImage').read_bytes() and p2[0]==k.read_bytes(),'kernel payload')
        out['pairs'][title]=dict(old=sha(installed),new=sha256(new),bytes=len(new),old_bytes=installed.stat().st_size,
            dt=sha256(p2[3]),cmdline_unchanged=True,header_delta=delta,ramdisk=check_ram(p1[1],p2[1],root,plain))
    check(not (D/dst).exists(),'fresh audit')
    (D/dst).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print('PASS boot invariants and independent builds',out['pairs']['manager']['new'])
if __name__=='__main__':audit(*sys.argv[1:])
