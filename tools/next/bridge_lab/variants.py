"""Generate fixed switch workloads for the R9 VM only, using in-RAM disposable files."""
from pathlib import Path
import os,shutil,tempfile,hashlib,subprocess as sp
from bridge_lab.system import amend,post
from bridge_lab.overlay import copy_base,base
from raw_ext4 import Ext4
from vendor_lab.proof import sha,dump,check,read
from vendor_lab.compose import free
from legacy_lab.start import system,boot
from make_android_lab import diff_blocks
profiles={'normal':(None,'69ffa868459859314cc040d42542fabc04937335fb1fe5742efa28c12457406f',[216,315]),
          'middle':('obj08','c0248db47aa326065dc3f886c10f82270634f335c6877703f779b84f8b48b495',[180,240]),
          'light':('obj07','c3add7bf3e931272aa16f19ee9297dab7e6fc11a1af2a9ff8e250eff90d43051',[144,180])}
old=Path(os.environ['LAB'])/'abi-dual/older'
lmk='/system/bin/lmkd'
def make(dest,clean):
    src=old/'switch02/regular/ctc-postboot.sh'
    check(sha(src)=='3564380c8a54874abc08c93cceb892810df5f995da14fd7479d8e22f701c8428','switch harness')
    token='    echo "PROFILE $(getprop sys.lmk.minfree_levels)"\n'
    check(src.read_text().count(token)==1,'unused diagnostic')
    data=amend(src.read_text().replace(token,''))
    check(os.getuid()!=0 and dest.resolve()==dest and not dest.exists() and shutil.disk_usage('/dev/shm').free>=3200*1024**2,'new path')
    dest.mkdir()
    (dest/'ctc-postboot.sh').write_bytes(data)
    with tempfile.TemporaryDirectory(dir='/dev/shm') as td:
        t=Path(td);a=t/'system.ext4'
        copy_base(t,old/'trial07/system.ext4',a,clean)
        check(sha(a)==base and hashlib.sha256(Ext4(a).read(lmk)).hexdigest()==profiles['normal'][1],'base')
        for tag,(obj,h,levels) in profiles.items():
            out=dest/tag
            out.mkdir()
            with tempfile.TemporaryDirectory(dir=td) as wd:
                b=Path(wd)/'system.ext4'
                shutil.copyfile(a,b)
                check(sha(b)==base and b.stat().st_nlink==1 and b.resolve()==b,'copy')
                e=Ext4(b,readonly=False)
                e.replace(post,data)
                if obj:
                    binfile=old/obj/'finished/bin/lmkd'
                    check(sha(binfile)==h and read(old/obj/'tune.json')['cache_mib']==levels,'lmkd')
                    e.replace(lmk,binfile.read_bytes())
                checked=Ext4(b)
                check(checked.read(post)==data and hashlib.sha256(checked.read(lmk)).hexdigest()==h,'test readback')
                sp.run(['e2fsck','-fn',b],check=True,stdout=sp.DEVNULL)
                patch=out/'patch.delta'
                n=diff_blocks(a,b,patch)
                check(n<=48 and sha(a)==base,'parent')
                digest=sha(b)
                dump(out/'trial.json',dict(parent=system,direct_parent=base,system=digest,init=boot,patch=sha(patch),
                    blocks=n,edits=e.edits,levels_mib=levels,lmkd=h,post=sha(dest/'ctc-postboot.sh'),free_kib=4*free(checked)))
                print(tag,n,digest)
if __name__=='__main__':
    import sys
    make(*(Path(p).absolute() for p in sys.argv[1:]))

