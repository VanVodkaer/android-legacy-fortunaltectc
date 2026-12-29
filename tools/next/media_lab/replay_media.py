"""Launch only this project's offline ARM guests, using the existing local WSL workspace."""
from pathlib import Path
import sys,os,shutil,argparse,json,subprocess as sp,tempfile
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
sys.path.insert(0,str(here/'Source'))
from verify_media import ensure,sha,verify_files
def run(target,dest):
    ensure(os.name=='posix' and os.getuid()!=0,'ordinary Linux user required')
    top=Path.home()/'g5309w';lab=top/'lab';sd=lab/'sysroot';r2=lab/'ctc12r2'
    ensure(lab.is_dir() and sd.is_dir(),'original WSL lab not found')
    ensure(not dest.exists() and not dest.is_symlink() and dest.parent.is_dir() and not (set(str(dest))&set(' ,\n')),'new private Linux output directory required')
    ensure(shutil.disk_usage(dest.parent).free>6*2**30,'6 GiB required on Linux')
    verify_files(here)
    os.environ['LAB']=str(lab)
    os.environ['PATH']=str(sd/'usr/bin')+':/usr/bin:/bin:/usr/sbin:/sbin'
    os.environ['QEMU_SHARE_DIR']=str(sd/'usr/share/qemu')
    os.environ['LD_LIBRARY_PATH']=str(sd/'usr/lib/x86_64-linux-gnu')
    if target.startswith('r-'):
        from media_lab.early_media import main
        mode=target[2:]
        main(dest,mode,here/'VM/ctc-media.jar')
        ref=json.loads((here/'Evidence/Android11'/mode/'stage.json').read_bytes())
        stage=json.loads((dest/'stage.json').read_bytes())
        ensure(ref==stage,'staged image mismatch')
        if mode=='minimal':
            from verify_media import signal
            t=(dest/'audio.txt').read_text()
            ensure('CTC_MEDIA REGULAR=27' in t and 'COMPLETE unavailable=0' in t,'test outcome')
            tests=[signal(s) for s in t.splitlines() if s.startswith('CTC_MEDIA SIGNAL ')]
            ensure(len(tests)==2,'signal records')
    else:
        dest.mkdir()
        dual=target=='s64'
        with tempfile.TemporaryDirectory(dir=dest) as temp:
            root=Path(temp)/'stage'
            if dual:
                from media_lab.dual_media import main
                main(lab/'guest-tests/a5311/demo',lab/'display64/r3-04/demo',root,here/'VM/dual.apk',
                     here/'VM/graphics',None,here/'VM/hidl')
            else:
                from lab_codec import main
                apk='dual.apk' if target=='s32' else 'csd.apk'
                main(r2/'guest03',root,here/'VM'/apk,'4',r2/'ion02/arm32/out-fixed/arch/arm/boot/zImage','opus-only')
            ref=here/'Evidence/Android12L'/('dual64' if dual else 'dual32' if target=='s32' else 'minimal')/'guest.json'
            ensure(sha(root/'demo/guest.json')==sha(ref),'virtual image differs')
            sp.run([sys.executable,'-IBu',root/'demo/run_android_lab.py',dest/'run','--limit','3000',*(['--multi'] if dual else [])],check=True)
            text=(dest/'run/codec.txt').read_text()
            ensure('CTC_MEDIA_TEST_END' in text and text.count('INSTRUMENTATION_CODE: -1')==(2 if dual else 1),'test execution')
            if target!='s32-csd':
                from check_graphics import validate_text
                validate_text(text,dual)
                ensure(sha(dest/'run/codec.txt')==json.loads((dest/'run/checked.json').read_bytes())['codec.txt'],'saved results')
            else:
                ensure('opus-default unavailable=' not in text and 'count=25 bytes=75 decoder=c2.android.opus.decoder decoded=25 decoded_bytes=47376' in text,'Opus')
            print('\n'.join(s for s in text.splitlines() if any(k in s for k in ('BEGIN sdk','FAILED','SIGNAL','unavailable','COMPLETE'))))
    print('Virtual test finished. Saved diagnostic output in',dest)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('target',choices=['r-baseline','r-normal','r-opus','r-minimal','s32-csd','s32','s64'])
    p.add_argument('output',type=Path)
    a=p.parse_args()
    run(a.target,a.output.absolute())
