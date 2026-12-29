# SPDX-License-Identifier: Apache-2.0
"""Offline change for on-boot initialization of the existing Qualcomm service.
Never opens a phone device. The factory partitions are not part of the build."""
import hashlib,json,os,re,shutil,sys
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(here.parents[1])]
from driver36 import V,RC,TAB,BP,UIO,require,sub,filehash,preserve_primary,Ext4,sha,mdp
PARENT='ced5500b3f6f385eee633cf4d9ca9e331b82cac4e62a86ce6d23165a741eecca'
FC='9b19a8123f9ba090203e8af7ea844e822dfa6d74ca3e82bd8da182fbd6cf18dc'
MODEM='u:object_r:modem_efs_partition_device:s0'
UIO_TYPE='u:object_r:sysfs_uio_file:s0'
PARTS=('modemst1','modemst2','fsg','fsc')
MOUNTS=('/dev/block/bootdevice/by-name/','/dev/block/platform/soc.0/7824900.sdhci/by-name/')
def plan(fs):
    old=fs.read(mdp.FC)
    require(sha(old)==FC and sha(fs.read(mdp.POLICY))==mdp.OLD_POLICY,'known sources')
    src=old.decode()
    uio=r'(/(name|maps(/map0(/(addr|name|offset|size))?)?))?    '+UIO_TYPE
    require(src.count(uio)==3,'exact board UIO rows')
    src=src.replace(uio,uio.replace('(name|maps','(name|version|maps'))
    # Reproduce the eight explicit HW1 aliases. Android ueventd resolves the
    # partition name when creating the tmpfs node. Never match by disk number.
    aliases=[d+name for d in MOUNTS for name in PARTS]
    rows=[name.replace('.',r'\.')+' '+MODEM for name in aliases]
    # Keep the existing FC tokens unchanged. Shrink column padding at the top of the table.
    b=src.splitlines(keepends=True)
    clean=[]
    for line in b:
        v=re.sub(r'(?<=[^\\ \t]) {2,}(?=u:object_r:[a-zA-Z0-9_]+:s0$)',' ',line) if len(''.join(clean))<16000 else line
        require(line.split()==v.split(),'preserved FC tokens')
        clean.append(v)
    updated=(''.join(clean).rstrip('\n')+'\n'+'\n'.join(rows)+'\n').encode()
    require((len(updated)+4095)//4096==(len(old)+4095)//4096,'FC block count')
    possible=[m+'/version' for m in UIO]
    want={p:UIO_TYPE for p in possible}
    want.update({p:MODEM for p in aliases})
    extra=[m+k for m in MOUNTS for k in ('modemst','modemst3','modem','ssd','efs','fota','aboot','persist','boot','recovery','apnhlos','system','userdata','radio','fsc1','fsg1','misc')]
    extra+=[p+'0' for p in aliases]+[p.replace('soc.0','socX0') for p in aliases if 'soc.0' in p]
    extra+=[m+s for m in UIO for s in ('/name','/uevent','/maps/map0/size','/version2')]
    extra+=['/dev/block/mmcblk0','/dev/block/mmcblk0p14',mdp.LED,mdp.MDP,'/firmware','/firmware-modem']
    paths=list(want)+extra
    a,b=mdp.lookup(old,paths),mdp.lookup(updated,paths)
    require(all(a[p] is None and b[p]==v for p,v in want.items()),'version and HW1 device names')
    require(all(a[p]==b[p] for p in extra),'unrelated labels')
    require(all('restorecon_recursive '+k+'\n' in fs.read(RC).decode() for k in UIO),'boot path')
    return updated,dict(aliases=aliases,version_nodes=possible,preserved=len(extra),old=FC,labels=sha(updated),policy=mdp.OLD_POLICY)
def make(parent,dest):
    require(os.getuid()!=0 and not dest.exists() and not dest.is_symlink(),'private output')
    require(filehash(parent)==PARENT,'verified C3.6 input')
    original=Ext4(parent)
    fc,desc=plan(original)
    props=sub(original.read(BP).decode(),'ro.ctc.channel=12L-C3.6\n','ro.ctc.channel=12L-C3.7\n').encode()
    dest.mkdir(mode=0o700)
    dst=dest/'system.img'
    with parent.open('rb') as a,dst.open('xb') as b:shutil.copyfileobj(a,b,2**20)
    fs=Ext4(dst,False)
    fs.replace(mdp.FC,fc)
    fs.replace(BP,props)
    require(len(fs.edits)==2 and fs.read(mdp.FC)==fc and fs.read(BP)==props,'two-file readback')
    for p in (mdp.POLICY,V+'selinux/vendor_sepolicy.cil','/system/etc/selinux/plat_sepolicy.cil',RC,TAB,
              '/system/apex/com.android.adbd/bin/adbd','/system/vendor/bin/rmt_storage'):
        require(original.read(p)==fs.read(p),p+' unchanged')
    preserve_primary(parent,dst)
    report=dict(parent=PARENT,system=filehash(dst),edits=fs.edits,radio=desc,channel='12L-C3.7',size_bytes=dst.stat().st_size)
    (dest/'radio.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    print('OK',report['channel'],report['system'],flush=True)
if __name__=='__main__':make(*[Path(v).absolute() for v in sys.argv[1:]])
