"""Assemble an offline research bundle in a new directory, without user data."""
import hashlib,os,re,json,sys,shutil,subprocess as sp
from pathlib import Path
from run_android_lab import sha,check
here=Path(__file__).resolve().parent
env=os.environ
root=Path(env['R2']); lab=root.parent
source=Path(env['L12']); ref=Path(env['REF11'])
def read(p):return json.loads(p.read_bytes())
def save(p,s):p.write_text(json.dumps(s,indent=2,sort_keys=True,ensure_ascii=False)+'\n',encoding='utf8')
def allowed(f):
    check(not f.is_symlink() and f.name not in ('.git','__pycache__') and f.suffix.lower() not in ('.jks','.pass','.pem','.pk8','.key','.keystore','.pfx','.p12','.pyc','.lnk'),f)
def cp(src,dst):
    allowed(src)
    if src.is_dir():
        dst.mkdir(parents=True)
        for p in sorted(src.iterdir()):
            if p.name=='__pycache__':continue
            cp(p,dst/p.name)
    else:
        check(src.is_file() and not dst.exists(),src)
        dst.parent.mkdir(parents=True,exist_ok=True)
        if src.stat().st_size>200000000:sp.run(['cp','--sparse=always','--reflink=auto',src,dst],check=True)
        else:shutil.copyfile(src,dst)
        check(sha(src)==sha(dst),dst)
def apps(d):
    apks={}
    for f in sorted((d/'demo').glob('*.apk')):
        jdk=Path(env['SD'])/'prebuilts'
        sp.run([jdk/'jdk/jdk11/linux-x86/bin/java','-jar',jdk/'sdk/tools/linux/lib/apksigner.jar','verify',f],check=True)
        data=sp.check_output([Path(env['X12'])/'bin/aapt2','dump','permissions',f],text=True)
        check(re.fullmatch('package: org.ctclab.[A-Za-z.0-9]+',data.strip()),data)
        apks[f.name]=dict(sha256=sha(f),package=data.strip().split()[-1],verified=True,permissions=[])
    check(len(apks)==3,'test APKs only')
    return apks
def kernel(out):
    cp(source/'kernel',out/'baseline/kernel')
    cp(source/'sources',out/'baseline/sources')
    dest=out/'kernel-r2'
    k=root/'k04/sid32'
    for n in ['binder-context.json','binder-context.patch','brightness.patch','compat32.json','compat32.patch','vidc-priority.json','vidc-priority.patch','board-fixed']:cp(k/n,dest/n)
    for n in ['rebuild_r2.py','sid_board.sh']:cp(root/'repro02'/n,dest/n)
    w=(root/'repro02/build.log').read_text(errors='replace').splitlines()
    lines=[s.replace(str(lab.parent),'$TOP') for s in w if 'warning:' in s]
    check(len(lines)==8 and not any(('msm-pm.c:' in l or 'binder.c:' in l) for l in lines),'warnings')
    (dest/'warnings.txt').write_text('\n'.join(lines)+'\n')
def bundle(out,j):
    check(out.parent.resolve()==root and not out.exists(),out)
    out.mkdir()
    ksrc=root/('guest'+j)
    info=read(ksrc/'demo/guest.json')
    check(info['guest_system']=='4117ddce15330cd4f121250e1ccdb154de815fe498a0277e00e861ecdbcfc494','guest')
    cp(ksrc/'demo',out/'demo')
    cp(ksrc/'scripts',out/'scripts')
    cp(root/'board02',out/'board')
    cp(ref/'Fcitx5',out/'Fcitx5')
    kernel(out)
    t=out/'tools'
    cp(here/'r2_keyboard.sh',t/'r2_keyboard.sh')
    for name in 'abi12 check12_detail check_graphics r2_system r2_guest32 r2_driver32 r2_boot verify12 run_android_lab make_android_lab r2_kernel_recipe'.split():
        cp(here/(name+'.py'),t/(name+'.py'))
    for name in ['ctc-postboot.sh','ctc-ime.sh','ctc-weichi.sh']:
        cp(here/'a53_root'/name,t/'a53_root'/name)
    for name in ['app_probe','mobile_app','typing32']:cp(here/name,t/name)
    cp(here.parent/'ctc11b/probe/build.py',t/'typing_build.py')
    for name in ['fcitx.py','slim11.py']:cp(here.parent/'ctc11lite'/name,t/name)
    for name in ['bootimage.py','raw_ext4.py']:cp(here.parent/name,t/name)
    # Existing helper imports Brotli only for unpacking an old OTA. This replay
    # accepts already verified raw images, so defer that unused optional import.
    u=(here.parent/'unpack_system.py').read_text()
    check(u.count('\nimport brotli\n')==1 and u.count('decoder=brotli.Decompressor()')==1,'Brotli dependency')
    (t/'unpack_system.py').write_text(u.replace('\nimport brotli\n','\n').replace('decoder=brotli.Decompressor()','import brotli\n            decoder=brotli.Decompressor()'))
    cp(here/'replay_r2_images.py',out/'replay_r2_images.py')
    vr=out/'verification'
    for n,rel in [('system.json','system02/system/image.json'),('emulator.json','system02/emulator/image.json'),
                  ('abi.json','abi02.json'),('detail.json','detail02.json'),('rebuilt-board.json','repro02/report.json')]:
        cp(root/rel,vr/n)
    cp(source/'verification/rebuilt-guest.json',vr/'rebuilt-guest.json')
    x=read(vr/'system.json')
    save(vr/'image.json',dict(boot=read(out/'board/boot.json'),system=dict(raw_sha256=x['sha256'],raw_size=(out/'demo/system.ext4').stat().st_size,free=x['final_free'])))
    save(vr/'apps.json',apps(out))
    trace=(lab/'native64/qemu-generic10-15-arm32-java-ctc-hal32/console.log').read_text(errors='replace').splitlines()
    evidence=[s for s in trace if s.startswith(('NATIVE ','FILTER ','ZRAM ','BINDER_PAIR ','BIONIC_LOAD ','BIONIC_SUMMARY ','VENDOR_LINKER_LIST ','ANDROID_ART ','RESULT '))]
    check(evidence[-1]=='RESULT PASS' and 'BIONIC_SUMMARY ok=12 total=12' in evidence and len([s for s in evidence if s.startswith('BINDER_PAIR ')])==2,'service checks')
    save(vr/'separate-vm.json',dict(system=x['sha256'],board=False,description='Separate generic ARM64 kernel with this ARM32 userspace, in QEMU. No hardware.',results=evidence))
    print('READY',out.name,sha(out/'demo/guest.json'))
if __name__=='__main__':bundle(root/sys.argv[1],sys.argv[2])
