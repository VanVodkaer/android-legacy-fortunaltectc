"""Check this port's TWRP hardware, fstab and read-only installer on-device."""
from check_phone import Phone,ROOT,PARTS,CHECK,ROM,filehash
from stage_cwm import SD
from bootimage import W,require,read_image,parse_newc,unpack_ramdisk,sha256
import json,re,datetime


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev


def probe():
    p=Phone(_ctc_serial())
    p.identified()
    require(p.raw("get-state")=="recovery","recovery only")
    require(p.shell("id -u")=="0","recovery shell")
    for name,want in [("ro.ctc.recovery","rev11"),("ro.product.device","fortunaltectc"),
                      ("ro.product.model","SM-G5309W")]:
        require(p.shell("getprop "+name)==want,"wrong recovery "+name)
    require(p.shell("cat /sys/devices/soc0/soc_id")=="206","MSM8916")
    require(re.search(r"Revision\s*:\s*000b\b",p.shell("grep Revision /proc/cpuinfo")),"Rev11")
    image=(W/"recovery.img").read_bytes()
    files={e.name:e.data for e in parse_newc(unpack_ramdisk(read_image(image)[1][1]))}
    report={"utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"recovery_sha256":sha256(image),
            "kernel":p.shell("uname -r"),"files":{},"layout":{}}
    require(report["kernel"].endswith("-g5309w-r-twrp"),"incorrect recovery kernel")
    report["version"]=p.shell("getprop ro.twrp.version")
    require(report["version"]=="3.7.0_9-0","TWRP version")
    report["panel"]=p.shell("cat /tmp/ctc-panel.log")
    require("fb0 540x960 virtual=540x1920 stride=2176 bpp=32" in report["panel"] and
            "after=4177920 expected=4177920" in report["panel"],"panel initialization")
    report["mtp_driver"]=p.shell("test -c /dev/mtp_usb && echo mtp_usb")
    require(report["mtp_driver"]=="mtp_usb","MTP interface")
    for item in ("sbin/recovery","sbin/ctc-start","init.recovery.service.rc","twres/languages/zh_CN.xml","twres/fonts/DroidSansFallback.ttf","etc/recovery.fstab"):
        require(p.sha("/"+item)==sha256(files[item]),"unexpected live file "+item)
        report["files"][item]=sha256(files[item])
    print("Recovery version marker, executable, font, translation and fstab OK",flush=True)
    for name,(n,kib) in PARTS.items():
        block="/dev/block/mmcblk0p"+str(n)
        require(p.shell("busybox readlink -f /dev/block/bootdevice/by-name/"+name)==block,"wrong device "+name)
        require(p.shell("cat /sys/class/block/mmcblk0p%d/size"%n)==str(kib*2),"size "+name)
        report["layout"][name]=[block,kib]
    report["input"]=p.shell("cat /sys/class/input/input*/name").splitlines()
    require("sec_touchscreen" in report["input"],"missing touch screen")
    report["screen"]=p.shell("cat /sys/class/graphics/fb0/virtual_size")
    require(report["screen"].startswith("540,"),"wrong screen")
    print(report["input"],report["screen"],flush=True)
    data=p.shell("busybox grep ' /data ' /proc/mounts || true")
    report["data_mounted"]=" /data ext4 " in data
    report["local_storage"]=p.exists(SD)
    exe=W/"installer/probe"
    target="/tmp/ctc-readonly-"+filehash(exe)[:12]
    p.raw("push",str(exe),target)
    require(p.sha(target)==filehash(exe),"probe transfer")
    require(report["data_mounted"] and report["local_storage"] and
            p.shell("busybox readlink -f "+SD)==SD,"internal storage not ready")
    result=p.shell("chmod 700 "+target+" && "+target+" 3 1 "+SD+"/"+CHECK.name)
    print(result,flush=True)
    require("PASS  Read-only check" in result,"recovery probe failed")
    report["probe_passed"]=True
    print("data mounted",report["data_mounted"],"internal storage",report["local_storage"],flush=True)
    report["packages"]={}
    for path in (CHECK,ROM):
        expected=filehash(path)
        require(p.sha(SD+"/"+path.name)==expected,"readback of internal ZIP "+path.name)
        report["packages"][path.name]=expected
        print("TWRP can read",path.name,expected,flush=True)
    (ROOT/"logs/twrp-device.json").write_text(json.dumps(report,indent=2)+"\n")

if __name__=="__main__":probe()
