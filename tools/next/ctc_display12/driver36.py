# SPDX-License-Identifier: Apache-2.0
"""Offline C3.5 -> C3.6. Keep the Rev11 boot image and compiled policy intact."""
from pathlib import Path
import os,sys,hashlib,subprocess as sp,json,shutil,re
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(here.parents[1])]
from raw_ext4 import Ext4
from bootimage import require
import mdp
from mdp import sha
PARENT='92fb82a13462970e81c8b0dbedc8052b5c94b540b7d2e4d60c58d3aa21476fbc'
V='/system/vendor/etc/'
RC=V+'init/hw/init.qcom.rc'
TAB=V+'fstab.qcom'
BP='/system/build.prop'
ORIG={RC:'e2222f7a2c373f1287f3fa6c2284367472228b3243eeee88beb79ebaf0baea96',
      TAB:'5c5c4b6faa8212f6e5414395a7efba63b24a718ecb9c038f1af58d17cd12b8df',
      mdp.FC:'b34fb78a9482aae813394d659b27bdb38070ddaba431b0a92b383d307461fd7b',
      BP:'58cb92a3a9364050922f71622f86ac8f93557775c3b0f1c16aa8d5a868c161a5'}
UIO=['/sys/devices/soc.0/'+s for s in ['86700000.rmtfs_sharedmem/uio/uio0',
         '867e0000.dsp_sharedmem/uio/uio1','867e0000.mdm_sharedmem/uio/uio2']]
HEALTH={'/sys/devices/battery.80/power_supply/ps/type':'sysfs_battery_supply',
        '/sys/devices/soc.0/78d9000.usb/power_supply/msm-usb/type':'sysfs_usb_supply',
        '/sys/devices/soc.0/i2c.69/i2c-11/11-0034/rt5033-charger/power_supply/rt5033-charger/type':'sysfs_battery_supply',
        '/sys/devices/soc.0/i2c.68/i2c-10/10-0035/power_supply/sec-fuelgauge/type':'sysfs_battery_supply'}
def filehash(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def sub(data,a,b):
    require(data.count(a)==1,'expected one match for '+a[:70])
    return data.replace(a,b)
def labels(old):
    want={}
    rules=[]
    for p in UIO:
        for leaf in ('','/name','/maps','/maps/map0','/maps/map0/addr','/maps/map0/size','/maps/map0/name','/maps/map0/offset'):
            want[p+leaf]='u:object_r:sysfs_uio_file:s0'
        rules.append(p.replace('.',r'\.')+r'(/(name|maps(/map0(/(addr|name|offset|size))?)?))?    u:object_r:sysfs_uio_file:s0')
    for p,c in HEALTH.items():
        want[p]='u:object_r:'+c+':s0'
        rules.append(p.replace('.',r'\.')+'    '+want[p])
    extra=[p+'/uevent' for p in UIO]+[p+'/maps/map1/size' for p in UIO]+[p+'0/name' for p in UIO]
    extra+=[p[:-4]+'online' for p in HEALTH]+[p.replace('soc.0/','socX0/')+'/name' for p in UIO]
    extra+=[mdp.MDP,mdp.LED,mdp.ALIAS,'/sys/devices/battery.80/power_supply/battery/type',
            '/firmware','/firmware/image/wcnss.mdt','/firmware-modem']
    # Preserve the original ext4 block count, including the superblock. The
    # only change to existing FC rows is reducing alignment spaces before
    # the context column. Do not touch a pathname or a regex escape.
    rows=old.rstrip(b'\n').split(b'\n')
    stop=len(old)-4096
    pos=0
    compact=[]
    for row in rows:
        s=re.sub(rb'(?<=[^\\ \t]) {2,}(?=u:object_r:[a-zA-Z0-9_]+:s0$)',b' ',row) if pos>stop else row
        require(s.split()==row.split(),'FC tokens')
        compact.append(s)
        pos+=len(row)+1
    new=b'\n'.join(compact)+b'\n'+('\n'.join(rules)+'\n').encode()
    require((len(old)+4095)//4096==(len(new)+4095)//4096,'fixed block count')
    tests=list(want)+extra
    before=mdp.lookup(old,tests)
    after=mdp.lookup(new,tests)
    require(all(before[k] is None and after[k]==v for k,v in want.items()),'real UIO and health paths')
    require(all(before[k]==after[k] for k in extra) and after[mdp.MDP]==mdp.CONTEXT,'unrelated nodes')
    require(all(after[k]=='u:object_r:firmware_file:s0' for k in extra[-3:]),'firmware class')
    return new,dict(rules=rules,positive=len(want),preserved=len(extra))
def adapt(fs):
    require(sha(fs.read(mdp.POLICY))==mdp.OLD_POLICY,'original SELinux policy')
    src={p:fs.read(p) for p in ORIG}
    require({p:sha(v) for p,v in src.items()}==ORIG,'original C3.5 files')
    tab=src[TAB].decode()
    # Both vfat volumes are already read-only. Do not change partition names, owners or wait rules.
    old='ro,shortname=lower,uid=1000,gid=1026,dmask=227,fmask=337'
    new='ro,nosuid,nodev,noexec,shortname=lower,uid=1000,gid=1026,dmask=0227,fmask=0337,context=u:object_r:firmware_file:s0'
    mounts=[]
    for name,point,suffix in [('modem','/firmware-modem',''),('apnhlos','/firmware','0')]:
        line=next(m for m in tab.splitlines() if m.split()[:1]==['/dev/block/bootdevice/by-name/'+name])
        require(line.split()[1:]==[point,'vfat',old+suffix,'wait'],'firmware options')
        target=sub(line,old+suffix,new)
        tab=sub(tab,line,target)
        mounts.append(target)
    require(sum(x!=y for x,y in zip(tab.splitlines(),src[TAB].decode().splitlines()))==2,'two mounts')
    rc=src[RC].decode()
    platform=fs.read('/system/etc/init/hw/init.rc').decode()
    for path in ['/sys/power/wake_lock','/sys/power/wake_unlock']:
        require('chown radio wakelock '+path+'\n' in platform and 'chmod 0660 '+path+'\n' in platform,'platform mode')
        rc=sub(rc,'    chown radio radio '+path+'\n','')
    require('    group system wakelock\n' in rc[rc.index('service vendor.rmt_storage '):][:180],'AOSP wakelock group')
    require('    mount_all /vendor/etc/fstab.qcom --early\n' in rc,'second stage fstab')
    rc=sub(rc,'on init\n','on init\n'+''.join('    restorecon '+p+'\n' for p in HEALTH))
    rc=sub(rc,'on boot\n    start vendor.rmt_storage\n','on boot\n'+''.join('    restorecon_recursive '+p+'\n' for p in UIO)+'    start vendor.rmt_storage\n')
    fc,info=labels(src[mdp.FC])
    bp=sub(src[BP].decode(),'ro.ctc.channel=12L-C3.5\n','ro.ctc.channel=12L-C3.6\n')
    require('ro.adb.secure=1\n' in bp and 'ro.secure=1\n' in bp,'debugging stays authorized')
    for p,b in [(TAB,tab.encode()),(RC,rc.encode()),(mdp.FC,fc),(BP,bp.encode())]:
        fs.replace(p,b)
        require(fs.read(p)==b,p+' readback')
    return dict(mounts=mounts,wake_group='wakelock',labels=info,policy=mdp.OLD_POLICY)
def preserve_primary(parent,dst):
    # debugfs counts its own writes to the staging file. Keep the parent's
    # lifetime-write counter when that is the only changed superblock field.
    # This part of the filesystem is never written by the incremental installer.
    require(parent.is_file() and dst.is_file() and dst.resolve()==dst.absolute() and dst.name=="system.img" and parent.resolve()!=dst.resolve(),'offline image only')
    with parent.open('rb') as orig,dst.open('r+b') as image:
        before,after=orig.read(4096),image.read(4096)
        off=1024+0x178
        require(before[1080:1082]==bytes.fromhex('53ef') and before[:off]==after[:off] and before[off+8:]==after[off+8:],'all filesystem geometry unchanged')
        kib=lambda buf:int.from_bytes(buf[off:off+8],'little')
        require(0<=kib(after)-kib(before)<4096,'generated image bookkeeping only')
        image.seek(off)
        image.write(before[off:off+8])
        image.seek(0)
        require(image.read(4096)==before,'primary superblock unchanged')
    sp.run(['e2fsck','-fn',dst],check=True,stdout=sp.DEVNULL)
def make(parent,dest):
    require(not dest.exists() and not dest.is_symlink() and os.getuid()!=0,'fresh destination')
    require(filehash(parent)==PARENT,'known image')
    dest.mkdir(mode=0o700)
    dst=dest/'system.img'
    with parent.open('rb') as a,dst.open('xb') as b:shutil.copyfileobj(a,b,2**20)
    original=Ext4(parent)
    fs=Ext4(dst,False)
    evidence=adapt(fs)
    for p in [mdp.POLICY,V+'selinux/vendor_sepolicy.cil','/system/etc/selinux/plat_sepolicy.cil',
              V+'init/hw/init.qcom.usb.rc','/system/apex/com.android.adbd/bin/adbd','/system/etc/init/hw/init.rc',
              '/system/vendor/bin/wcnss_service','/system/vendor/bin/rmt_storage']:
        require(original.read(p)==fs.read(p),p+' untouched')
    require(len(fs.edits)==4 and {k['file'] for k in fs.edits}==set(ORIG),'four board files')
    preserve_primary(parent,dst)
    result=dict(parent=PARENT,system=filehash(dst),edits=fs.edits,evidence=evidence,channel='12L-C3.6',size_bytes=dst.stat().st_size)
    (dest/'driver.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
    print('OK',result['channel'],result['system'],flush=True)
if __name__=='__main__':make(*[Path(s).absolute() for s in sys.argv[1:]])
