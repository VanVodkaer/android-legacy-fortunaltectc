# SPDX-License-Identifier: Apache-2.0
"""Propagate the measured Rev11 filesystem compatibility change to a C4.0 image."""
from pathlib import Path
import json, os, re, shutil, subprocess as sp, sys, tempfile
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(here.parents[1])]
from driver36 import BP, Ext4, TAB, filehash, mdp, preserve_primary, require, sha, sub
PARENT='ef535dfb917d7005d53d42ed9d1a11d1fe72dc2557c08c2bba93ef3eb55c918c'
VOLD='/system/bin/vold'
OLD='88a7256b5d2def09f3a72c91dcaaf28356055f8a0f15ffebff3e121dd696319e'
NEW='b53533323df10483e0d0d58ef498c3b4f70a31dac7bcedba4b0848819c225eca'
LIBC='/system/apex/com.android.runtime/lib/bionic/libc.so'
def elf(work,fs,edited):
    def abi(p):
        return sp.check_output(['readelf','-W','-h','-d','--dyn-syms',p],text=True)
    with tempfile.TemporaryDirectory(dir=work) as d:
        path=Path(d)/'base'
        path.write_bytes(fs.read(VOLD))
        base=abi(path)
        path.write_bytes(fs.read(LIBC))
        libc=abi(path)
        require(filehash(path)=='96a7c3c28e96644fcbb910e2900d4bb9efc4ee8aea597c674e6ad8ad54e998fa','Bionic')
        require(re.search(r'GLOBAL\s+DEFAULT\s+\d+\s+fstatfs@@LIBC\b',libc),'fstatfs ABI')
    new=abi(edited)
    needed=lambda z:re.findall(r'\(NEEDED\).*?\[([^]]+)\]',z)
    imports=lambda z:set(re.findall(r'\bUND +(\S+)',z))
    require(needed(base)==needed(new) and len(needed(new))==31,'same dependencies')
    require(imports(new)-imports(base)=={'fstatfs@LIBC'} and not imports(base)-imports(new),'one standard-library addition')
    require(all(k in new for k in ['ELF32','ARM','DYN','BIND_NOW']),'32-bit PIE')
    return dict(needed=len(needed(new)),added='fstatfs@LIBC',bionic=sha(fs.read(LIBC)),unmodified_reference=OLD)
def make(parent,edited,dest):
    require(os.getuid()!=0 and not dest.exists() and not dest.is_symlink() and dest.resolve()==dest,'new staging dir')
    require(filehash(parent)==PARENT and filehash(edited)==NEW,'pinned components')
    original=Ext4(parent)
    require(sha(original.read(VOLD))==OLD,'original volume manager')
    require(original.meta(VOLD)==('100755','0','2000',b'u:object_r:vold_exec:s0\0'),'vold identity')
    prop=original.read(BP)
    require(sha(prop)=='1daa3d875e10ab623374cb3d957fea8fc59660f4924e56c3991c9b6288adbf43','build properties')
    channel=b'ro.ctc.channel=12L-C4.0\n'
    require(prop.count(channel)==1,'channel')
    changes={VOLD:edited.read_bytes(),BP:prop.replace(channel,b'ro.ctc.channel=12L-C4.1\n')}
    dest.mkdir(mode=0o700)
    proof=elf(dest,original,edited)
    dst=dest/'system.img'
    with parent.open('rb') as a,dst.open('xb') as b:shutil.copyfileobj(a,b,2**20)
    fs=Ext4(dst,False)
    for n,data in changes.items():
        require((len(original.read(n))+4095)//4096==(len(data)+4095)//4096,'same allocation')
        fs.replace(n,data)
        require(fs.read(n)==data and fs.meta(n)==original.meta(n),'integrity '+n)
    for n in (mdp.POLICY,TAB,LIBC,'/system/etc/init/vold.rc','/system/etc/init/hw/init.rc',
              '/system/apex/com.android.adbd/bin/adbd','/system/etc/selinux/plat_sepolicy.cil',
              '/system/vendor/etc/selinux/vendor_sepolicy.cil','/system/bin/vold_prepare_subdirs'):
        require(original.read(n)==fs.read(n),'unchanged '+n)
    require(len(fs.edits)==2 and {v['file'] for v in fs.edits}==set(changes),'two files')
    preserve_primary(parent,dst)
    free=lambda obj:int(re.search(rb'Free blocks:\s+(\d+)',obj.cmd('stats'))[1])*4096
    require(free(fs)==free(original)>160*2**20,'equal system usage')
    sp.run(['e2fsck','-fn',dst],stdout=sp.DEVNULL,check=True)
    r=dict(parent=PARENT,system=filehash(dst),edits=fs.edits,elf=proof,channel='12L-C4.1',
           policy=mdp.OLD_POLICY,free_bytes=free(fs),size_bytes=dst.stat().st_size)
    (dest/'driver41.json').write_text(json.dumps(r,sort_keys=True,indent=2)+'\n')
    print('OK',r['channel'],r['system'],free(fs),flush=True)
if __name__=='__main__':make(*[Path(v).absolute() for v in sys.argv[1:]])
