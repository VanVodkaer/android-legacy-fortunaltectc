"""Development launcher. Use replay.py in the final archive."""
from pathlib import Path
import os,shutil,re,sys,tempfile
from vendor_lab.proof import check,sha,read
from bridge_lab.overlay import copy_base,apply,base,kernel,ipc_kernel
from bridge_lab.start import launch,modes,switch_apks,appsums,mediasums,boot,route_apks
def setup(t,apks,dest):
    for n,h in apks.items():
        path='abi-dual/measure01/demo' if n in mediasums else 'app-tests/verified' if n.startswith('Probe') else 'abi-dual/merged02'
        src=dest/path/n if n not in route_apks else dest/'abi-dual/bridge/audio01'/n
        check(sha(src)==h and not src.is_symlink(),n)
        folder=t/path
        folder.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(src,folder/n)
def run(mode,run_id,build='media03'):
    src=Path(os.environ['LAB'])
    o=src/'abi-dual/older'
    r=src/'abi-dual/bridge'
    ref=o/'trial07'
    k=r/build/'build/out'
    out=r/(mode+run_id)
    check(mode in modes and re.fullmatch('[0-9]{2}',run_id) and not out.exists() and not out.is_symlink(),'fresh')
    check(sha(k/'arch/arm64/boot/Image')=={'media02':kernel,'media03':ipc_kernel}[build] and sha(ref/'first.gz')==boot,'kernel pair')
    check(shutil.disk_usage('/dev/shm').free>=2048*1024**2,'free memory')
    with tempfile.TemporaryDirectory(dir='/dev/shm') as td:
        t=Path(td)
        disk=t/'abi-dual/older/trial13'
        disk.mkdir(parents=True)
        f=disk/'system.ext4'
        route=mode in ('before','route')
        switch=mode in ('normal','middle','light')
        folder=r/('disk02' if mode=='before' else 'disk03')
        copy_base(t,ref/'system.ext4',f,folder,modes[mode] if route else base)
        if switch:
            folder=r/'variants02'/mode
            apply(t,f,folder,base,modes[mode])
        check(sha(f)==modes[mode],mode)
        shutil.copyfile(folder/'trial.json',disk/'trial.json')
        shutil.copyfile(ref/'first.gz',disk/'first.gz')
        setup(t,appsums if mode=='apps' else route_apks if route else switch_apks,src)
        os.environ['LAB']=str(t)
        print('Start isolated VM',mode,run_id,flush=True)
        code=launch(disk,k,out,2100,multi=True,capture=True,trial=True,apps=mode=='apps',switch=switch,route=route)
        check(code==0,code)
        if switch:
            from legacy_lab.checks import switch_stats
            print('Kept',switch_stats(out)['kept'],'/12')
        print('PASS',mode,run_id)
if __name__=='__main__':run(*sys.argv[1:])

