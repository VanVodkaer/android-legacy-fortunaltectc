"""Generate an instrumented copy of the lab system. No mounts, no physical hardware."""
from pathlib import Path
import os,shutil,sys,tempfile,subprocess as sp,hashlib,re
from vendor_lab.proof import read,dump,sha,check
from vendor_lab.compose import free
from raw_ext4 import Ext4
from make_android_lab import diff_blocks
from run_android_lab import materialize
from legacy_lab.start import system,boot
lab=Path(os.environ['LAB'])
area=lab/'abi-dual/older'
stable='7d686a2055020d8135d5cacca6fe6d9fe499a06116757c0cdc0158c35491ac01'
before='2d08ae9fe9fbd84b0ce4d0f695cd68a5fb1f5c3672af37822d2809da6ed4dc63'
after='2e58c4affa2faed00280480f07e8ff2a91345912add8807ebb4c51f9d4d4539d'
def build(name,parent='trial03'):
    check(os.getuid()!=0 and re.fullmatch('trial[0-9]{2}',name),'name')
    dest=area/name
    check(dest.resolve()==dest and not dest.exists() and not dest.is_symlink(),'new trial')
    base={'trial03':stable,'trial07':'2447ed6537018dfb610b22f7cded5ad2b3ac4710326afc982e46d1baf0b1a530'}[parent]
    disk=area/parent/'system.ext4'
    init=area/parent/'first.gz'
    check(sha(disk)==base and sha(init)==boot,'stable image')
    path='/system/etc/ctc-postboot.sh'
    p=Ext4(lab/'abi-dual/measure01/demo/system.ext4').read(path)
    check(hashlib.sha256(p).hexdigest()==after and hashlib.sha256(Ext4(disk).read(path)).hexdigest()==before,'script')
    dest.mkdir()
    shutil.copyfile(init,dest/'first.gz')
    out=dest/'system.ext4'
    sp.run(['cp','--reflink=auto','--sparse=always',disk,out],check=True)
    check(out.stat().st_nlink==1 and sha(out)==base,'guest only')
    e=Ext4(out,readonly=False)
    e.replace(path,p)
    check(Ext4(out).read(path)==p,'readback')
    sp.run(['e2fsck','-fn',out],check=True)
    free_kib=4*free(e)
    final=sha(out)
    patch=dest/'media.delta'
    blocks=diff_blocks(disk,out,patch)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        f=materialize(disk,patch,Path(tmp)/'system.ext4',final)
        sp.run(['cmp','-s',out,f],check=True)
    check(free_kib>1024 and sha(disk)==base,free_kib)
    dump(dest/'trial.json',dict(parent=system,direct_parent=base,system=final,init=boot,patch=sha(patch),blocks=blocks,
                              edits=e.edits,free_kib=free_kib))
    print(final,blocks,free_kib)
if __name__=='__main__':build(*sys.argv[1:])

