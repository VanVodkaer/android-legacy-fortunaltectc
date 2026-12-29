"""The QEMU disk has no vendor ueventd.rc. Use the same system ION line as MSM8916 and Cuttlefish."""
from pathlib import Path
import os,sys,re,hashlib,subprocess as sp,tempfile,shutil,difflib
from legacy_lab.checks import stable,system,boot
from vendor_lab.proof import check,read,sha,dump
from vendor_lab.compose import free
from raw_ext4 import Ext4
from make_android_lab import diff_blocks
from run_android_lab import materialize
lab=Path(os.environ['LAB'])
area=lab/'abi-dual/older'
def create(name):
    check(os.getuid()!=0 and re.fullmatch('trial[0-9]{2}',name),'sandbox')
    d=area/name
    check(d.resolve()==d and not d.exists() and not d.is_symlink(),'new trial')
    s=lab/'los19'
    arch=s/'device/samsung/msm8916-common/rootdir/etc/ueventd.qcom.rc'
    ref=s/'device/google/cuttlefish/shared/config/ueventd.rc'
    init=s/'system/core/rootdir/ueventd.rc'
    path='/system/etc/ueventd.rc'
    check(sha(arch)=='00cf8b225e03513c70c0e3bf6ab16bcc7c9be3eef1ed9af21fa9083bb19f82b2','MSM8916')
    check(sha(init)=='f2223150afaa7dcaf20fe47dfe8a0fbf0d377f5f8065fecf373049e316a6d446','AOSP')
    old=init.read_text()
    def line(f):
        rows=[r for r in f.read_text().splitlines() if r.startswith('/dev/ion ')]
        check(len(rows)==1,f)
        return rows[0]
    check(line(arch).split()==line(ref).split()==['/dev/ion','0664','system','system'],'AOSP conf')
    anchor='/dev/dma_heap/system '
    check('/dev/ion ' not in old and old.count(anchor)==1,'ueventd')
    new=old.replace(anchor,line(arch)+'\n'+anchor)
    base=area/'trial03'
    source=base/'system.ext4'
    original=area.parent/'merged02/system.ext4'
    i=read(area/'ueventd-input.json')
    check(sha(source)==stable==i['system'] and i['shared']==0 and i['file']==path and i['value']['sha256']==sha(init),'baseline')
    check(sha(base/'first.gz')==boot and sha(original)==system,'Android')
    check(Ext4(source).read(path)==old.encode(),'original')
    d.mkdir()
    out=d/'system.ext4'
    shutil.copyfile(base/'first.gz',d/'first.gz')
    sp.run(['cp','--sparse=always','--reflink=auto',source,out],check=True)
    check(out.stat().st_nlink==1 and sha(out)==stable,'fresh copy')
    e=Ext4(out,readonly=False)
    e.replace(path,new.encode())
    check(Ext4(out).read(path)==new.encode(),'ueventd readback')
    sp.run(['e2fsck','-fn',out],check=True)
    parent=read(base/'trial.json')
    changes=parent['edits']+e.edits
    patch=d/'patch.delta'
    blocks=diff_blocks(original,out,patch)
    extra=d/'ion.delta'
    small=diff_blocks(source,out,extra)
    h=sha(out)
    with tempfile.TemporaryDirectory(dir=d) as t:
        tmp=Path(t)
        for k,f,v in [('base',original,patch),('inc',source,extra)]:
            p=materialize(f,v,tmp/k,h)
            sp.run(['cmp','-s',out,p],check=True)
            p.unlink()
    change=d/'ueventd.diff'
    change.write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),
                      'a/system/core/rootdir/ueventd.rc','b/system/core/rootdir/ueventd.rc')))
    check(len(changes)==9 and sha(source)==stable,'records')
    dump(d/'trial.json',dict(parent=system,system=h,init=boot,patch=sha(patch),blocks=blocks,edits=changes,free_kib=4*free(e),
                   diff=parent['diff'],ueventd=sha(change)))
    dump(d/'increment.json',dict(parent=system,direct_parent=stable,system=h,init=boot,patch=sha(extra),blocks=small,
                   edits=e.edits,ref=sha(arch),cuttlefish=sha(ref)))
    print(h,blocks,small,4*free(e))
if __name__=='__main__':create(*sys.argv[1:])

