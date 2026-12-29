# SPDX-License-Identifier: Apache-2.0
"""Standard Android 12L init + fstab RAM-only swap. Operates on private images."""
import sys,os,hashlib
from pathlib import Path
BASE='b2e7c6b6370534d78f5472f92d9d66b5becffcbe6189d7c08b70ba5bba1e4e0a'
TEST='2fd166becd46709c7e7f8d74dc7a4d9b2c4a384eee16b6d8ad4d11f8462f35e0'
ODM='/system/vendor/odm/etc/build.prop'
SEED='/system/etc/init/bootstat.rc'
RC='/system/etc/init/ctc-zram.rc'
FSTAB='/system/etc/ctc.zram.fstab'
# Android 12 fs_mgr initializes max_comp_streams to 0 and then tries to
# program a node missing on this 3.10 driver. A negative value leaves that
# optional setting alone. The ordinary zram size and swapon paths still run.
CONF=b'/dev/block/zram0 none swap defaults zramsize=536870912,swapprio=32758,max_comp_streams=-1\n'
ACTION=b'''# One RAM-backed swap device. No disk backing and no physical swap targets.
on post-fs-data && property:ro.config.low_ram=true
    wait /dev/block/zram0 2
    swapon_all /system/etc/ctc.zram.fstab
    write /proc/sys/vm/page-cluster 0
    write /proc/sys/vm/swappiness 100
'''
def need(v,msg):
    if not v:raise ValueError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def apply(fs):
    need(os.getuid()!=0 and fs.path.is_file() and not fs.path.is_symlink() and fs.path.stat().st_nlink==1,'isolated regular file')
    need(not fs.exists(FSTAB) and not fs.exists(RC),'no duplicate service')
    need(digest(fs.read(SEED))=='cfd91b1021066d911301b1a40d9f014ec89ca1f318e44c7641a60ca964b14c66','RC type')
    need(digest(fs.read('/system/bin/init'))=='88442e1ccc769c7bce91e28d39e6e3c219458fff05bd2886552818aefadbbecc','stock second-stage init')
    need(b'ro.config.low_ram=true\n' in fs.read('/system/build.prop'),'low RAM SKU')
    odm=fs.read(ODM)
    need(digest(odm)=='828cf93df118805369e75d6e718a7e9f714ca47d57c72039dfe8a2e13ae541dc','original ODM')
    for s in (b'ro.config.zram.enabled=true\n',b'ro.config.zram.size=512\n'):
        need(odm.count(s)==1,'legacy property')
        odm=odm.replace(s,b'')
    for f in ('/system/build.prop','/system/vendor/build.prop','/system/system_ext/etc/build.prop','/system/product/etc/build.prop'):
        need(b'ro.config.zram.' not in fs.read(f),'secondary enablement')
    for base in ('/system/etc/init','/system/etc/init/hw','/system/vendor/etc/init','/system/vendor/etc/init/hw'):
        for n in fs.ls(base):
            if n.endswith('.rc'):
                need(not any(l.lstrip().startswith(b'swapon_all') for l in fs.read(base+'/'+n).splitlines()),'another swap action '+n)
    need(b'getprop ro.config.zram.enabled' in fs.read('/system/vendor/bin/init.qcom.post_boot.sh'),'old late script gated')
    fs.replace(ODM,odm)
    fs.replace(FSTAB,CONF,template=SEED)
    fs.replace(RC,ACTION,template=SEED)
    need(fs.meta(SEED)==fs.meta(RC)==fs.meta(FSTAB) and fs.read(FSTAB)==CONF and fs.read(RC)==ACTION,'metadata')
    need(fs.read(ODM)==odm and b'ro.config.zram.' not in odm,'old zram properties removed')
    return dict(swap_device='/dev/block/zram0',bytes=536870912,priority=32758,max_comp_streams=-1,swappiness=100,page_cluster=0,early=True,flash_backing=False,
                property_file=digest(odm),rc=digest(ACTION),fstab=digest(CONF))
