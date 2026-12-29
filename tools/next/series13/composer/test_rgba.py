"""Validate the exact same C implementation on a sanitizer host, AArch64 and ARMv7."""
import subprocess as sp,os,json,sys,hashlib,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
def main(target):
    archs=[
       ('host',['gcc','-fno-pie','-no-pie','-fsanitize=address,undefined','-fno-sanitize-recover=all','-fno-omit-frame-pointer'],[]),
       ('aarch64',['aarch64-linux-gnu-gcc','-static','--sysroot='+os.environ['LHOST'],'-mcpu=cortex-a53'],['qemu-aarch64-static','-cpu','cortex-a53']),
       ('armv7',['arm-linux-gnueabi-gcc','-static','--sysroot='+os.environ['TOP']+'/cross','-march=armv7-a','-mfpu=neon','-mfloat-abi=softfp'],['qemu-arm-static','-cpu','cortex-a15'])]
    src=['rgba.h','rgba.c','rgba_test.c']
    results={}
    output=Path(target)
    assert not output.exists()
    with tempfile.TemporaryDirectory(dir='/dev/shm') as work:
        for abi,cc,run in archs:
            p=Path(work)/abi
            sp.run(cc+['-std=c11','-O3','-Wall','-Wextra','-Werror','rgba.c','rgba_test.c','-o',str(p)],cwd=here,check=True,timeout=45)
            r=sp.run(run+[p],capture_output=True,text=True,timeout=38)
            if r.returncode or r.stderr:raise ValueError(r.stderr[:420])
            results[abi]=json.loads(r.stdout)
            assert results[abi]==results['host']
            print(abi,r.stdout.strip(),flush=True)
    assert results['host']['reject']==21 and results['host']['cases']==1800
    obj=dict(results=results,sources={k:hashlib.sha256((here/k).read_bytes()).hexdigest() for k in src})
    with output.open('x') as fp:json.dump(obj,fp,indent=2)
if __name__=='__main__':main(sys.argv[1])
