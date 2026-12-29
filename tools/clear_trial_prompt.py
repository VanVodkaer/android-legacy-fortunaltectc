"""Undo only the exact new zh_CN RescueParty message from the CTC trial.

The first 2048 bytes were zero before the trial. Never operate on other
recovery/OTA requests. An independent CWM readback is required afterwards.
"""
import base64,sys
from check_phone import Phone,ROOT
from flash_boot_test import check,now
from bootimage import require,sha256


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev


message=(b"boot-recovery".ljust(64,b"\0")+
         b"recovery\n--prompt_and_wipe_data\n--reason=RescueParty\n--locale=zh_CN\n\n").ljust(2048,b"\0")
match="c56054cea9cdd3424a2f17773c15ef7cefc0a90c514ddf6b1b6e02b8c00b363e"
zero=sha256(bytes(2048))
require(sha256(message)==match and message[512:]==bytes(1536),"unexpected reference")
dev="/dev/block/mmcblk0p18"
cmd="busybox dd if="+dev+" bs=2048 count=1 2>/dev/null"

def clear(run,commit=False):
    require(run.islower() and run.isalpha() and len(run)<6,"trial")
    p=Phone(_ctc_serial())
    check(p)
    require(p.sha("/sbin/recovery")=="fd04436b8bc82ddae19d695eea0e114e2268ce324aa31afcf47399093fbb13d5","wrong CWM")
    require(p.shell("busybox readlink -f /dev/block/platform/soc.0/7824900.sdhci/by-name/fota")==dev,"FOTA alias")
    require(p.shell("cat /sys/class/block/mmcblk0p18/size")=="26618","wrong FOTA size")
    require(p.shell("cat /sys/class/block/mmcblk0/queue/logical_block_size")=="512","sector")
    require("PARTNAME=fota" in p.shell("cat /sys/class/block/mmcblk0p18/uevent").splitlines(),"identity")
    require(not any(n in p.shell("cat /proc/mounts") for n in (dev,"/by-name/fota")),"in use")
    def read():
        b=base64.b64decode(''.join(p.shell(cmd+" | busybox base64").split()),validate=True)
        require(len(b)==2048 and sha256(b)==p.shell(cmd+' | busybox sha256sum').split()[0],"read error")
        return b
    before=read()
    if before==bytes(2048):
        print("BCB already clear. No writes.")
        return
    require(before==message,"different request, will not write")
    path=ROOT/"logs"/("ctc-early-"+run+".log")
    require(p.exists("/cache/ctc-trial-"+run) and sha256(path.read_bytes())==p.sha("/cache/"+path.name),"unverified boot attempt")
    require(b"Received sys.powerctl='reboot,recovery'" in path.read_bytes() and
            b"(system_server)" in path.read_bytes(),"no Android recovery request")
    require(not p.exists("/cache/recovery/command"),"other pending recovery action")
    print("Only this test's exact RescueParty command is present",match)
    if not commit:return
    # Check again immediately before writing just the single affected sector.
    p.shell("test \"$(" +cmd+" | busybox sha256sum | busybox cut -d' ' -f1)\" = "+match+
            " && busybox dd if=/dev/zero of="+dev+" bs=512 count=1 conv=notrunc,fsync && busybox sync")
    after=read()
    require(sha256(after)==zero and after[512:]==before[512:],"BCB readback")
    line=now()+" run="+run+" BCB first sector: "+match+" -> "+zero+" verified"
    print(line)
    with (ROOT/"logs/bcb-adjustment.txt").open("a") as f:print(line,file=f)

if __name__=="__main__":clear(sys.argv[1],sys.argv[2:]==["--restore-trial-sector"])
