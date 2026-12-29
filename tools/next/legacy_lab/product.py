"""Build a disposable 3.10-compatible Android 12L ctcvirt64 from an immutable lab image."""
from pathlib import Path
import os,shutil,sys,tempfile,subprocess as sp,json,hashlib,re
from vendor_lab.proof import read,dump,sha,check
from vendor_lab.compose import free
from raw_ext4 import Ext4
from make_android_lab import diff_blocks
from run_android_lab import materialize
from legacy_lab.start import system,boot
lab=Path(os.environ['LAB'])
area=lab/'abi-dual/older'
old=lab/'abi-dual/merged02'
source=lab/'los19'
prod=lab/'a53-product/out/target/product/ctcvirt64/system'
def cfg():
    return {'etc/init/hw/init.rc':('rootdir/init.ctc.rc','18e647c30837e7c847a9480442c700a360d996894ad6530b7da3e392e9adc327'),
            'etc/task_profiles.json':('libprocessgroup/profiles/task_profiles.ctc.json','a665d30f0e5b81c29a1f4a831182c1493d4ac5fcdc181a984aeb207fdea84e91')}
def prepare(obj):
    data={}
    meta=read(obj/'finished/hashes.json')
    check(set(meta)=={'bin/netd','bin/bpfloader','bin/init','lib64/libprocessgroup_setup.so',
          'apex/com.android.art/lib64/libartbase.so','apex/com.android.art/lib/libartbase.so'},'build')
    for n,v in meta.items():
        f=obj/'finished'/n
        check(sha(f)==v,n)
        b=f.read_bytes()
        if n=='apex/com.android.art/lib/libartbase.so':
            check(b[:6]==b'\x7fELF\x01\x01' and b[18:20]==b'\x28\x00','AArch32 '+n)
        else:check(b[:6]==b'\x7fELF\x02\x01' and b[18:20]==b'\xb7\x00','aarch64 '+n)
        # Clang can fold a constant-length strcmp into integer comparisons.
        k={'bin/init':'system/core/init/service_utils.cpp',
           'lib64/libprocessgroup_setup.so':'system/core/libprocessgroup/setup/cgroup_map_write.cpp'}.get(
               n,'system/bpf/libbpf_android/include/bpf/CtcTarget.h')
        if n.endswith('/libartbase.so'):
            check(b'3.10.28-ctc64-rev11-virt' in (obj/'art/libartbase/base/memfd.cc').read_bytes(),n)
            check(sha(f)!=sha(prod/n),n)
        else:
            check(b'3.10.28-ctc64-rev11-virt' in (obj/k).read_bytes() and b'ctcvirt64' in b,n)
        data['/system/'+n]=b
    for n,(k,v) in cfg().items():
        f=source/'system/core'/k
        check(sha(f)==v,n)
        data['/system/'+n]=f.read_bytes()
    return data
def build(name,object_dir):
    obj=area/object_dir
    check(os.getuid()!=0 and re.fullmatch('trial[0-9]{2}',name) and re.fullmatch('obj[0-9]{2}',object_dir),'name')
    dest=area/name
    check(dest.resolve()==dest and not dest.exists() and not dest.is_symlink(),'new trial')
    conf=area/'blocks01.json'
    disk=old/'system.ext4'
    check(sha(disk)==system and sha(old/'first.gz')==boot,'immutable parent')
    check(sha(conf)=='6aa3dd32d77257fb03b6a47d03775f83e62f40bcf04f48fb88d85ad6a84dc7c0','parent layout')
    inv=read(conf)
    data=prepare(obj)
    for p in data:
        check(inv['info']['selected_shared'][p]==0,p)
        check(sha(prod/p[len('/system/'):])==inv['idx'][p]['sha256'],p)
    dest.mkdir()
    shutil.copyfile(old/'first.gz',dest/'first.gz')
    out=dest/'system.ext4'
    sp.run(['cp','--reflink=auto','--sparse=always',disk,out],check=True)
    check(out.stat().st_nlink==1 and sha(out)==system,'guest only')
    e=Ext4(out,readonly=False)
    for p,b in sorted(data.items()):
        check(hashlib.sha256(e.read(p)).hexdigest()==inv['idx'][p]['sha256'],p)
        e.replace(p,b)
    sp.run(['e2fsck','-fn',out],check=True)
    free_kib=4*free(e)
    final=sha(out)
    patch=dest/'patch.delta'
    blocks=diff_blocks(disk,out,patch)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        f=materialize(disk,patch,Path(tmp)/'system.ext4',final)
        sp.run(['cmp','-s',out,f],check=True)
    check(free_kib>1024 and sha(disk)==system,free_kib)
    dump(dest/'trial.json',dict(parent=system,system=final,init=boot,patch=sha(patch),blocks=blocks,edits=e.edits,free_kib=free_kib,
                               diff=sha(obj/'components.diff')))
    print(final,blocks,free_kib)
if __name__=='__main__':build(*sys.argv[1:])

