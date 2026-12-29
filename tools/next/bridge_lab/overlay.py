"""Read/verify fixed-block overlays, only on private disposable Android images."""
from pathlib import Path
import os,struct,subprocess as sp,shutil
from vendor_lab.proof import check,sha,read
from legacy_lab.start import boot,system
from legacy_lab.checks import ion_system
early='bf8ed1a0de7da3a2ff7611aa47d774f5e8d762f27a853a52db44a49c4559f69f'
missing='1b7993bc8bddadd68d6e7425945cc69e674329702ed74d5f653e760f3b0e65dc'
base='d0007cd04fea57d57fa0b19bccdd85833ecf03ca86964e66aee11d9bfc418b0b'
kernel='6c04a55a90c7d47069c2e83b6cc4835d0aef7d717d19bb5c39959c1277f75567'
ipc_kernel='b11732fe01e66f76cb362f1488f93c05efa838f714dc4bc58218caaba20c20c5'
def private(temp,disk):
    return (os.getuid()!=0 and temp.resolve()==temp and temp.is_dir() and temp.stat().st_uid==os.getuid()
      and temp.stat().st_mode & 0o077==0 and temp.name.startswith('tmp')
      and disk.is_file() and disk.resolve()==disk and disk.is_relative_to(temp)
      and disk.name=='system.ext4' and disk.stat().st_size==1468006400 and disk.stat().st_nlink==1)
def apply(temp,disk,folder,prior,final):
    m=read(folder/'trial.json')
    delta=folder/'patch.delta'
    check(m['parent']==system and m['init']==boot and m['direct_parent']==prior and m['system']==final and
          private(temp,disk) and sha(disk)==prior and sha(delta)==m['patch'] and 0<m['blocks']<=96,'input')
    with delta.open('rb') as p,disk.open('r+b') as b:
        check(p.read(8)==b'CTCVM001','diff')
        for _ in range(m['blocks']):
            pos=struct.unpack('<I',p.read(4))[0]*4096
            check(b.tell()<=pos<1468006400,'block range')
            data=p.read(4096)
            check(len(data)==4096,'block')
            b.seek(pos)
            b.write(data)
        check(not p.read(1),'length')
    check(sha(disk)==final,'output')
    sp.run(['e2fsck','-fn',disk],check=True,stdout=sp.DEVNULL)
def copy_base(t,src,dst,folder,expected=base):
    check(t.resolve()==t and dst.resolve()==dst and dst.parent.is_relative_to(t) and not dst.exists()
          and src.resolve()==src and sha(src)==ion_system,'private temp')
    with dst.open('xb') as f,src.open('rb') as r:shutil.copyfileobj(r,f,1024**2)
    check(expected in (base,early,missing),'R9')
    apply(t,dst,folder,ion_system,expected)

