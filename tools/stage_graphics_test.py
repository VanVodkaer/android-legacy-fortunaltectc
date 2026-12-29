"""Add one new test HAL under this phone's already replaced system image.
The existing Qualcomm HAL and gralloc.default must never be overwritten.
Only the test ramdisk requests the extra HAL. The final system replaces it.
"""
import sys,re
from check_phone import Phone,ROOT,filehash
from flash_boot_test import now,check
from bootimage import W,require
from ctc_vintf import ORIGINAL


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev


def stage():
    p=Phone(_ctc_serial())
    check(p)
    require(p.raw("get-state")=="recovery" and
            p.sha("/sbin/recovery")=="fd04436b8bc82ddae19d695eea0e114e2268ce324aa31afcf47399093fbb13d5","CWM")
    source=W/"gralloc-trial.so"
    digest=filehash(source)
    require(source.stat().st_size<32768 and source.read_bytes()[:6]==b"\x7fELF\x01\x01","ARM test HAL")
    require("mmcblk0p24 " not in p.shell("cat /proc/mounts"),"mounted")
    mp="/tmp/ctc-hw-check"
    tmp="/tmp/gralloc-"+digest[:12]+".so"
    p.raw("push",str(source),tmp)
    require(p.sha(tmp)==digest,"RAM")
    p.shell("mkdir -p "+mp+" && busybox mount -t ext4 -o rw /dev/block/mmcblk0p24 "+mp)
    try:
        d=mp+"/system/vendor/lib/hw"
        require(p.shell("busybox readlink -f "+d)==d and
            p.sha(d+"/gralloc.msm8916.so")=="264ef8631a5f8dfaf1473fa59274f29913e93817fa7d4c1e86e1b6e24635a24b","vendor")
        require(p.sha(mp+"/system/vendor/etc/vintf/manifest.xml")==ORIGINAL,"not the installed test build")
        target=d+"/gralloc.ctctestb.so"
        if not p.exists(target):
            require(not p.exists(target+".tmp"),"leftover temporary file")
            p.shell("cd "+d+" && test ! -L gralloc.ctctestb.so && test ! -L gralloc.ctctestb.so.tmp && "
                    "cp "+tmp+" gralloc.ctctestb.so.tmp && chown 0:0 gralloc.ctctestb.so.tmp && chmod 644 gralloc.ctctestb.so.tmp")
            require(p.sha(target+".tmp")==digest,"disk copy")
            label=p.shell("ls -lZ "+target+".tmp")
            if "u:object_r:vendor_file:s0" not in label:
                print(p.raw("shell","chcon u:object_r:vendor_file:s0 "+target+".tmp"))
            p.shell("test ! -e "+target+" && mv "+target+".tmp "+target+" && busybox sync")
        require(p.sha(target)==digest,"hash mismatch")
        print(p.shell("ls -lZ "+target).splitlines()[-1])
        line=now()+" New unselected /vendor/lib/hw/gralloc.ctctestb.so "+digest+" verified"
        print(line)
        with (ROOT/"logs/graphics-stage.txt").open("a") as f:print(line,file=f)
    finally:
        p.shell("busybox umount "+mp)

if __name__=="__main__":stage()
