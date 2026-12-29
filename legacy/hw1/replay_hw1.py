"""Offline replay. No ADB is used and no block device is opened."""
from pathlib import Path
import hashlib,os,shutil,subprocess as sp,json,sys
def must(v,msg):
    if not v:raise ValueError(msg)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(dst,old,envroot,aapt,mode='all'):
    src=Path(__file__).resolve().parent
    rel=src.parent;h=src/'HW1'
    stage,old,tool,aapt=[Path(n).resolve() for n in (dst,old,envroot,aapt)]
    must(mode in ('all','kernel','zip'),'mode')
    must(' ' not in str(stage) and ' ' not in str(tool),'no spaces in build paths')
    f=old/'Packages/SM-G5309W-R11.2-Android11-LineageOS18.1-Magisk311.zip'
    for n in ('cross','sysroot','toolchain'):must((tool/n).is_dir(),n)
    cc=tool/'cross'
    env=dict(os.environ,TOP=str(tool),LC_ALL='C.UTF-8',LANG='C.UTF-8',PYTHONDONTWRITEBYTECODE='1')
    env.setdefault('JOBS','6')
    env['PATH']=str(tool/'sysroot/usr/bin')+':'+env.get('PATH','')
    env['LD_LIBRARY_PATH']=':'.join([str(p) for p in (cc/'usr/lib/x86_64-linux-gnu',tool/'sysroot/usr/lib/x86_64-linux-gnu')]+[env.get('LD_LIBRARY_PATH','')])
    env['PYTHONPATH']=':'.join(str(p) for p in (src/'tools',cc/'usr/lib/python3/dist-packages',
         tool/'sysroot/usr/lib/python3/dist-packages'))+':'+env.get('PYTHONPATH','')
    def call(*args,cwd=src):sp.run([str(x) for x in args],check=True,env=env,cwd=cwd)
    if mode in ('all','kernel'):
        stage.mkdir(parents=True)
        for n in ('zImage.sha256','vidc-priority.patch','vidc-priority.json'):shutil.copyfile(h/n,stage/n)
        call(sys.executable,'-Bu',h/'replay.py',src/'SM-G5309W-R11.2-source.tar.gz',stage/'kernel')
        inp=stage/'inputs';inp.mkdir()
        for kind in ('NoRoot','Magisk311'):
            n='SM-G5309W-R11.2-BOOT-ONLY-'+kind+'.zip'
            shutil.copyfile(old/'Packages'/n,inp/n)
        shutil.copyfile(rel/'Apps/Magisk-v31.1.apk',inp/'Magisk-v31.1.apk')
        call(sys.executable,'-Bu',h/'rebuild_boot.py',inp,stage/'kernel/out/arch/arm/boot/zImage',cwd=stage)
    expected=json.loads((rel/'Verification/audit01.json').read_bytes())
    for kind,n in [('plain','new-plain.img'),('manager','new-with-manager.img')]:
        must(sha(stage/n)==expected['pairs'][kind]['new'],n)
    print('PASS kernel and two boot images',flush=True)
    if mode=='kernel':return
    sysroot=stage/'system'
    if not sysroot.exists():call(sys.executable,'-Bu',src/'replay_lite.py',sysroot,f,cc,aapt)
    img=sysroot/'build/r114/system.img'
    must(sha(img)==expected['system'],'system image')
    env['TOP']=str(sysroot)
    env['WORK']=str(sysroot/'release')
    env['PATH']=str(cc/'usr/bin')+':'+env['PATH']
    env['PYTHONPATH']=':'.join(str(p) for p in (src/'tools/ctc11b',src/'tools/ctc11lite'))+':'+env['PYTHONPATH']
    call(sys.executable,'-Bu',h/'repack.py',stage,rel,cwd=stage)
if __name__=='__main__':run(*sys.argv[1:])
