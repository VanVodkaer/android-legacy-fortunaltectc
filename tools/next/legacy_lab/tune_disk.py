"""Use a disposable copy of the 12L VM disk for each LMKD profile."""
from pathlib import Path
import os,sys,hashlib,subprocess as sp,re,tempfile,shutil
from vendor_lab.tree import inventory
from vendor_lab.proof import check,sha,dump,read
from vendor_lab.compose import free
from legacy_lab.checks import stable,system,boot,media,ion_system,ion_media
from raw_ext4 import Ext4
from make_android_lab import diff_blocks
from run_android_lab import materialize
area=Path(os.environ['LAB'])/'abi-dual/older'
def build(name,object_dir,parent='trial03'):
    check(os.getuid()!=0 and re.fullmatch('trial[0-9]{2}',name) and re.fullmatch('obj[0-9]{2}',object_dir),'path')
    check(parent in ('trial03','trial05','trial07','trial08'),'input')
    dest=area/name
    check(not dest.exists() and dest.resolve()==dest and not dest.is_symlink(),'new')
    obj=area/object_dir
    path='/system/bin/lmkd';target=obj/'finished/bin/lmkd'
    data=target.read_bytes()
    tune=read(obj/'tune.json')
    check(b'CTC_CACHE_TEST pages4K' in data and sha(target)==read(obj/'finished/hashes.json')['bin/lmkd'],'lmkd')
    disk=area/parent/'system.ext4'
    init=area/parent/'first.gz'
    prev={'trial03':stable,'trial05':media,'trial07':ion_system,'trial08':ion_media}[parent]
    check(sha(disk)==prev and sha(init)==boot,'source')
    inv=area/(parent+'-lmkd-check.json')
    if not inv.exists():
        idx,counts=inventory(disk,[path])
        dump(inv,dict(parent=prev,hash=idx[path]['sha256'],shared=counts['selected_shared'][path]))
    check(read(inv)==dict(parent=prev,hash='69ffa868459859314cc040d42542fabc04937335fb1fe5742efa28c12457406f',shared=0),'shared blocks')
    dest.mkdir()
    shutil.copyfile(init,dest/'first.gz')
    out=dest/'system.ext4'
    sp.run(['cp','--reflink=auto','--sparse=always',disk,out],check=True)
    check(out.stat().st_nlink==1 and sha(out)==prev,'guest only')
    e=Ext4(out,readonly=False)
    e.replace(path,data)
    check(Ext4(out).read(path)==data,'readback')
    sp.run(['e2fsck','-fn',out],check=True)
    free_kib=4*free(e);final=sha(out)
    patch=dest/'cache.delta'
    blocks=diff_blocks(disk,out,patch)
    with tempfile.TemporaryDirectory(dir=dest) as t:
        f=materialize(disk,patch,Path(t)/'system.ext4',final)
        sp.run(['cmp','-s',out,f],check=True)
    check(free_kib>1024 and sha(disk)==prev,'stored')
    dump(dest/'trial.json',dict(parent=system,direct_parent=prev,system=final,init=boot,patch=sha(patch),blocks=blocks,
                               edits=e.edits,free_kib=free_kib,tune=tune,diff=sha(obj/'components.diff')))
    print(final,blocks,free_kib,tune)
if __name__=='__main__':build(*sys.argv[1:])

