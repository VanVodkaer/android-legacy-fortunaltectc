# SPDX-License-Identifier: Apache-2.0
"""Rev11 only. Restore the HAL1 socket directory, offline clock and MDP on boot."""
from pathlib import Path
import json,os,re,shutil,sys
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(here.parents[1])]
from driver36 import V,RC,TAB,BP,require,sub,filehash,Ext4,mdp,sha,preserve_primary

PARENT='84415bd75c2a2007634019f891e3fff0eae2f722000b38cb14fbbf7a6c88238c'
SRC={RC:'e7c8a6aa99f6f0e6dd5ddcfa08c631a0cb1363922a4dc534d79239e725c92744',
     mdp.FC:'5b29e0d8220ef52fd6c8336c21fb6426c0183c141a42d9eea230a09b77babae2',
     mdp.RC:'e35839d5482a7e897dda9ec08f108550e2540784d013fabb7bf5d94cb5fe33ed',
     BP:'2711dec9dd44632eda152967b8a18edd8e92e5c7609a64a8136d9a26253f5318'}
CAMERA='/data/misc/camera'
CTX='u:object_r:vendor_camera_data_file:s0'
PLAT='/system/etc/selinux/plat_file_contexts'
BASE='service vendor.time_daemon /vendor/bin/time_daemon\n   class late_start\n'
MDP='    setprop vendor.display.ctc.booted 1\n'
DIR='    mkdir /data/misc/camera 0770 camera camera\n'
def camera_labels(fs):
    original=fs.read(mdp.FC)
    platform=fs.read(PLAT).rstrip()+b'\n'
    # On this Rev11 the v4l2 devices are 0 dummy, 1 config, 2 and 3 sensors.
    # camera.c sets event_data->session_id to pvdev->vdev->num.
    hooks=[CAMERA,CAMERA+'/cam_socket2',CAMERA+'/cam_socket3']
    others=[CAMERA+'server',CAMERA+'s',CAMERA+'/cam_socket0',CAMERA+'/cam_socket11',
            CAMERA+'/cam_socket1',CAMERA+'/cam_socket4',CAMERA+'/cam_socket',CAMERA+'/subdir','/data/camera',
            '/data/vendor/camera','/data/misc','/data/time','/dev/video1','/efs','/dev/alarm']
    require(b'/data/misc/camera/cam_socket%d' in fs.read('/system/vendor/bin/mm-qcamera-daemon')
            and b'/data/misc/camera/cam_socket%d' in fs.read('/system/vendor/lib/libmmcamera_interface.so'),
            'shared Qualcomm HAL path')
    addition=CAMERA+' '+CTX+'\n'+CAMERA+'/cam_socket[23] '+CTX+'\n'
    labels=original.rstrip()+b'\n'+addition.encode()
    before=mdp.lookup(platform+original,hooks+others)
    after=mdp.lookup(platform+labels,hooks+others)
    require(all(after[n]==CTX and before[n]=='u:object_r:camera_data_file:s0' for n in hooks),'HAL socket types')
    require(all(after[n]==before[n] for n in others),'unrelated paths preserved')
    return labels,dict(exact=hooks,unchanged=len(others),label=CTX)
def plan(fs):
    a={n:fs.read(n) for n in SRC}
    require({n:sha(b) for n,b in a.items()}==SRC,'C3.9 inputs')
    require(sha(fs.read(mdp.POLICY))==mdp.OLD_POLICY,'stock C3 SELinux')
    fc,record=camera_labels(fs)
    board=a[RC].decode()
    # The parent belongs to system data, and only platform init creates it.
    board=sub(board,DIR,'    # The HAL1 directory is created by ctc-mdp.rc in post-fs-data.\n')
    system=a[mdp.RC].decode().rstrip()+('\n\n# Two legacy camera sockets on Rev11 only.\n'
        'on post-fs-data && property:ro.hardware=qcom && property:ro.product.system.device=fortunaltectc\n'
        +DIR+'    restorecon_recursive /data/misc/camera\n')
    # This old binary changes to UID 1000 and GID 3004 before restoring TOD.
    # Start with the final IDs plus only the standard Android setter capability.
    require(sha(fs.read('/system/vendor/bin/time_daemon'))=='95f145c5250a911e9284612586de8c0df775b6357a945894621bea2d0e7701ea','RTC service')
    board=sub(board,BASE+'   user root\n   group root\n',
             BASE+'   user system\n   group net_raw\n   capabilities SYS_TIME\n')
    board=sub(board,MDP,MDP+'    setprop vendor.display.ctc.mdpcomp 1\n')
    require('on property:sys.boot_completed=1\n'+MDP in board and board.count('vendor.display.ctc.mdpcomp')==1,'late activation')
    bp=sub(a[BP].decode(),'ro.ctc.channel=12L-C3.9\n','ro.ctc.channel=12L-C4.0\n')
    require('ro.adb.secure=1\n' in bp and 'ro.secure=1\n' in bp,'debug authentication')
    return {RC:board.encode(),mdp.FC:fc,mdp.RC:system.encode(),BP:bp.encode()},record

def make(parent,dest):
    require(os.getuid()!=0 and not dest.exists() and not dest.is_symlink(),'unprivileged clean staging')
    require(filehash(parent)==PARENT,'Rev11 C3.9 only')
    original=Ext4(parent)
    changes,labels=plan(original)
    dest.mkdir(mode=0o700)
    dst=dest/'system.img'
    with parent.open('rb') as a,dst.open('xb') as b:shutil.copyfileobj(a,b,2**20)
    fs=Ext4(dst,False)
    for n,data in changes.items():
        require((len(original.read(n))+4095)//4096==(len(data)+4095)//4096,'no file extent growth')
        fs.replace(n,data)
        require(fs.read(n)==data and fs.meta(n)==original.meta(n),'integrity '+n)
    for n in (mdp.POLICY,V+'selinux/vendor_sepolicy.cil',PLAT,'/system/etc/selinux/plat_sepolicy.cil',TAB,
              '/system/vendor/bin/time_daemon','/system/vendor/bin/mm-qcamera-daemon',
              '/system/apex/com.android.adbd/bin/adbd','/system/etc/init/hw/init.rc'):
        require(original.read(n)==fs.read(n),'unchanged '+n)
    require(len(fs.edits)==4 and {v['file'] for v in fs.edits}==set(SRC),'four updated files')
    preserve_primary(parent,dst)
    free=int(re.search(rb'Free blocks:\s+(\d+)',fs.cmd('stats'))[1])*4096
    require(free>160*2**20,'system headroom')
    r=dict(parent=PARENT,system=filehash(dst),edits=fs.edits,labels=labels,channel='12L-C4.0',
           policy=mdp.OLD_POLICY,free_bytes=free,size_bytes=dst.stat().st_size)
    (dest/'driver40.json').write_text(json.dumps(r,sort_keys=True,indent=2)+'\n')
    print('OK',r['channel'],r['system'],free,flush=True)
if __name__=='__main__':make(*[Path(v).absolute() for v in sys.argv[1:]])
