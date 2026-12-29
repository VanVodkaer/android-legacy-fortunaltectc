# SPDX-License-Identifier: Apache-2.0
"""Propagate the measured Rev11 legacy thermal FD compatibility change to a C4.1 image."""
from pathlib import Path
import json, os, re, shutil, subprocess as sp, sys, tempfile
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(here.parents[1])]
from driver36 import BP, Ext4, TAB, filehash, mdp, preserve_primary, require, sha, sub
PARENT='5790377196d63106765e3750e2aec1bdb34a91d5d2d810b93a246d6a3d0ed849'
INIT='/system/bin/init'
OLD='88442e1ccc769c7bce91e28d39e6e3c219458fff05bd2886552818aefadbbecc'
NEW='048c947f7a3aa4efbb21f85a85a922db5259641ac38b87f18e5c2f3401da2427'
LIBC='/system/apex/com.android.runtime/lib/bionic/libc.so'
def elf(work,fs,edited):
    def abi(p):
        return sp.check_output(['readelf','-W','-h','-d','--dyn-syms',p],text=True)
    with tempfile.TemporaryDirectory(dir=work) as d:
        path=Path(d)/'base'
        path.write_bytes(fs.read(INIT))
        base=abi(path)
        path.write_bytes(fs.read(LIBC))
        require(filehash(path)=='96a7c3c28e96644fcbb910e2900d4bb9efc4ee8aea597c674e6ad8ad54e998fa','Bionic')
    new=abi(edited)
    needed=lambda z:re.findall(r'\(NEEDED\).*?\[([^]]+)\]',z)
    imports=lambda z:set(re.findall(r'\bUND +(\S+)',z))
    require(needed(base)==needed(new) and len(needed(new))==20,'same dependencies')
    require(imports(base)==imports(new),'same imports')
    aliases=[b'ANDROID_SOCKET_thermal-'+x+b'\0' for x in (b'send-client',b'recv-client',b'recv-passive-client')]
    require(all(x not in fs.read(INIT) and edited.read_bytes().count(x)==1 for x in aliases),'three legacy descriptor names')
    require(all(k in new for k in ['ELF32','ARM','DYN','BIND_NOW']),'32-bit PIE')
    return dict(needed=len(needed(new)),new_imports=0,aliases=len(aliases),bionic=sha(fs.read(LIBC)),unmodified_reference=OLD)
def make(parent,edited,dest):
    require(os.getuid()!=0 and not dest.exists() and not dest.is_symlink() and dest.resolve()==dest,'new staging dir')
    require(filehash(parent)==PARENT and filehash(edited)==NEW,'pinned components')
    original=Ext4(parent)
    require(sha(original.read(INIT))==OLD,'original second-stage init')
    require(original.meta(INIT)==('100755','0','2000',b'u:object_r:init_exec:s0\0'),'init identity')
    fixeddirs={
        '/system/vendor/etc/init/hw/init.qcom.rc':'05d34f851c4e5902cf20aa23925b3f144cc9e16de01b3b00679f2176ad74b42c',
        '/system/vendor/lib/libthermalclient.so':'7d9b510633a215d6a8c1fda8f5153c22d171bc86e5a5541b82298f9312704351',
        '/system/vendor/bin/thermal-engine':'7b17b731233113f7b83c3035f25a799df1b4bbc3a10cf3f7e20e1c85e4f03e9a',
        '/system/bin/vold':'b53533323df10483e0d0d58ef498c3b4f70a31dac7bcedba4b0848819c225eca'}
    for n,digest in fixeddirs.items():require(sha(original.read(n))==digest,'pinned dependency '+n)
    prop=original.read(BP)
    require(sha(prop)=='dc4775ff61063fc3b0a950afff60db7bb111abeeb8cecd0773f9f4099ae3fa55','build properties')
    channel=b'ro.ctc.channel=12L-C4.1\n'
    require(prop.count(channel)==1,'channel')
    changes={INIT:edited.read_bytes(),BP:prop.replace(channel,b'ro.ctc.channel=12L-C4.2\n')}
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
              '/system/vendor/etc/selinux/vendor_sepolicy.cil','/system/bin/vold_prepare_subdirs',*fixeddirs):
        require(original.read(n)==fs.read(n),'unchanged '+n)
    require(len(fs.edits)==2 and {v['file'] for v in fs.edits}==set(changes),'two files')
    preserve_primary(parent,dst)
    free=lambda obj:int(re.search(rb'Free blocks:\s+(\d+)',obj.cmd('stats'))[1])*4096
    require(free(fs)==free(original)>160*2**20,'equal system usage')
    sp.run(['e2fsck','-fn',dst],stdout=sp.DEVNULL,check=True)
    r=dict(parent=PARENT,unchanged=fixeddirs,system=filehash(dst),edits=fs.edits,elf=proof,channel='12L-C4.2',
           policy=mdp.OLD_POLICY,free_bytes=free(fs),size_bytes=dst.stat().st_size)
    (dest/'driver42.json').write_text(json.dumps(r,sort_keys=True,indent=2)+'\n')
    print('OK',r['channel'],r['system'],free(fs),flush=True)
if __name__=='__main__':make(*[Path(v).absolute() for v in sys.argv[1:]])
