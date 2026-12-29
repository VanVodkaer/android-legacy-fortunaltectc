"""Create compact, reproducible lab-only media test disks. Disk inputs are unmodified."""
import sys,tempfile,os,subprocess as sp
from pathlib import Path
from memory_lab.archive import sha,read,check,dump,put
from make_android_lab import diff_blocks
from run_android_lab import materialize
R3='c12bc15f6221855883a5cad1bbf2c7c243b85047bd52722e87ef8734fc28d991'
ref='49228e13166f1d91526a9eb46b7691bbe3e89e43dffda34bee7d7d6d4804bd03'
def build(src,off,on,dest):
    check(os.getuid()!=0 and not dest.exists() and not dest.is_symlink(),'fresh ordinary Linux workspace')
    source=src/'system.ext4'
    check(sha(source)==R3 and source.stat().st_size==1468006400,'R3 image')
    dest.mkdir()
    for name,d in [('off',off),('on',on)]:
        setup=read(d/'setup.json')
        meta=d/'demo/guest.json'
        g=read(meta)
        check(sha(meta)==setup['guest'] and g['arch']=='arm64' and g['source']=='a53' and g['sdk']==32,'A53')
        check(setup['image']==g['sha256']['Image.gz']==ref and setup['zram_mib']==(384 if name=='on' else 0),'test conditions')
        for f,h in g['sha256'].items():
            check(sha(d/'demo'/f)==h,f)
            if f=='first.gz':check(sha(src/f)==h,f)
            elif f!='system.ext4':
                if name=='off':put(d/'demo'/f,dest/'shared'/f)
                else:check(sha(dest/'shared'/f)==h,'unexpected change '+f)
        path=d/'demo/system.ext4'
        out=dest/name
        put(meta,out/'guest.json')
        put(d/'setup.json',out/'setup.json')
        delta=out/'system.delta'
        n=diff_blocks(source,path,delta)
        check(0<n<600,'disk differences')
        with tempfile.TemporaryDirectory(dir=dest) as temp:
            expected=g['guest_system']
            file=materialize(source,delta,Path(temp)/'system.ext4',expected)
            sp.run(['cmp','-s',file,path],check=True)
            sp.run(['e2fsck','-fn',file],stdout=sp.DEVNULL,check=True)
        dump(out/'delta.json',dict(source=R3,blocks=n,patch=sha(delta),system=expected))
        print('Verified',name,n,sha(delta))
if __name__=='__main__':build(*map(Path,sys.argv[1:]))

