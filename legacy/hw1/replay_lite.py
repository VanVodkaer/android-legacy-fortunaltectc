"""Reproduce both Lite system images and the IME updater off-device.
This script only accepts an empty Linux staging folder and known digital artifacts.
The cross compiler, qemu-arm-static and aapt2 are local build prerequisites.
"""
from pathlib import Path
import os,sys,subprocess as sp,hashlib,shutil,json,zipfile
def check(v,m):
    if not v:raise RuntimeError(m)
def digest(f):
    with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def main(folder,previous,compiler,aapt):
    base=Path(__file__).resolve().parent
    rel=base.parent
    stage=Path(folder).resolve()
    old=Path(previous).resolve()
    cc=Path(compiler).resolve()
    aapt=Path(aapt).resolve()
    check((cc/'usr/bin/arm-linux-gnueabi-gcc').exists() and aapt.is_file(),'cross / aapt2')
    check(not stage.exists() and ' ' not in str(stage),'new directory without spaces')
    check(digest(old)=='5f577a6470e6f1f358ef7d6b00201ef08e9b4f625e4cfe072ebb8d81551bbff1','R11.2')
    stage.mkdir(parents=True)
    (stage/'cross').symlink_to(cc,target_is_directory=True)
    work=stage/'release'
    shutil.copytree(base/'tools',work/'tools')
    shutil.copytree(base/'downloads',work/'downloads')
    for path in ('work/r12','work/fcitx','output','SM-G5309W-R11.2/Packages'):
        (work/path).mkdir(parents=True)
    (stage/'build/r11b').mkdir(parents=True)
    other='SM-G5309W-R11.2-Android11-LineageOS18.1-Magisk311.zip'
    (work/'SM-G5309W-R11.2/Packages'/other).symlink_to(old)
    checkzip='SM-G5309W-R11-01-CHECK-ONLY.zip'
    shutil.copyfile(rel/'Packages'/checkzip,work/'output'/checkzip)
    for n in ('verified-metadata.json','org.fcitx.fcitx5.android_111.apk'):
        shutil.copyfile(base/'Fcitx5'/n,work/'work/fcitx'/n)
    with zipfile.ZipFile(old) as z:
        b=z.read('boot.img')
        check(hashlib.sha256(b).hexdigest()=='0fff5baefe8059d465075182f20b183ea56e750dbbbb415f0d3197a8ce599580','boot')
        # R11.2 supplies the exact boot payload and a source for comparing its
        # header, command line and DT. No boot patching happens in this replay.
        for t in ('work/boot.img','work/r12/root-ispd-m311.img'):(work/t).write_bytes(b)
        with z.open('system.img') as f,(stage/'build/r11b/system.img').open('xb') as x:
            shutil.copyfileobj(f,x,length=1024*1024)
    src=work/'tools'
    env=dict(os.environ,TOP=str(stage),WORK=str(work),CTC_AAPT2=str(aapt),LC_ALL='C.UTF-8',LANG='C.UTF-8',
             PYTHONDONTWRITEBYTECODE='1',PATH=str(cc/'usr/bin')+':'+os.getenv('PATH',''),
             LD_LIBRARY_PATH=str(cc/'usr/lib/x86_64-linux-gnu')+':'+os.getenv('LD_LIBRARY_PATH',''),
             PYTHONPATH=':'.join([str(src),str(src/'ctc11b'),str(src/'ctc11lite'),os.getenv('PYTHONPATH','')]))
    sp.run(['bash',src/'build-updater.sh'],cwd=stage,env=env,check=True)
    for script in ('slim11.py','ime11.py','ime_package.py'):
        sp.run([sys.executable,'-Bu',src/'ctc11lite'/script],cwd=stage,env=env,check=True)
    expected=json.loads((rel/'Verification/base-lite.json').read_text())
    actual=json.loads((stage/'build/r114/package/tested.json').read_text())
    check(actual['system']==expected['system'] and actual['boot']==expected['boot'],'payload differs')
    print('System and boot match exactly. Full ZIP identical:',actual['rom']==expected['rom'])
    check(actual==expected,'zip or compiler mismatch')
if __name__=='__main__':main(*sys.argv[1:])

