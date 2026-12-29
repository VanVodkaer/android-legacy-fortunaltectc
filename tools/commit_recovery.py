"""Commit only the exact TWRP previously started from BOOT on this handset.

Run in the original CWM, after restoring and verifying the Android BOOT.
Reads only by default. The writing job uses recovery RAM, no dependency on
continued USB connectivity. No filesystem/format/repartition commands.
"""
import sys,json,re,time,tarfile,zipfile
from tempfile import TemporaryDirectory
from pathlib import Path
from check_phone import Phone,ROOT,OUT,ROM,filehash
from bootimage import (require,sha256,read_image,parse_newc,unpack_ramdisk,
                       W,BOOT,RECOVERY,PAGE,FOOT,qcdt)
from flash_boot_test import check,now
from verify_runtime import verify


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev


def evidence(run):
    require(re.fullmatch("[a-z]{1,5}",run),"run name")
    verify(run, restart=True)
    log=ROOT/"logs"
    boot=(W/"boot.img").read_bytes()
    img=(W/"recovery.img").read_bytes()
    with zipfile.ZipFile(ROM) as z:
        require(z.read("boot.img")==boot,"ROM boot mismatch")
    packed=OUT/"SM-G5309W-R11-TWRP-3.7.0-port-TEST.tar.md5"
    with tarfile.open(packed,"r:") as t:
        require(t.getnames()==["recovery.img"] and t.extractfile("recovery.img").read()==img,
                "recovery archive mismatch")
    for data,cap in ((boot,BOOT),(img,RECOVERY)):
        h,parts,cmd,tail=read_image(data)
        require(parts[0]==(W/("ctc11" if cap==BOOT else "ctcrecovery")/"zImage").read_bytes(),
                "wrong kernel for partition")
        require(0<len(data)<cap and len(data)%PAGE==16 and tail==FOOT,"image size")
        require(parts[3]==qcdt((W/"compat/ctc-rev11.dtb").read_bytes()),"wrong hardware")
        require(h[2]==0x80008000 and h[4]==0x82000000 and h[7]==0x81e00000,"addresses")
        names=[e.name for e in parse_newc(unpack_ramdisk(parts[1]))]
        require("init" in names and "init.android" not in names and "androidboot.init_rc" not in cmd,
                "diagnostic ramdisk")
        require(len(cmd)<270 and ("sbin/recovery" in names)==(data==img),"target")
    probe=(log/("ctc-probe-"+run+".txt")).read_text(errors="replace").splitlines()
    require("sys.boot_completed=1" in probe and "ro.build.version.sdk=30" in probe,
            "no Android boot success")
    diag=(W/("diagnostic-"+run+".img")).read_bytes()
    require(read_image(diag)[1][0]==read_image(boot)[1][0],"unverified release kernel")
    require("CTC-DIAG second entry" in (log/("ctc-prior-"+run+".log")).read_text(errors="replace"),
            "missing normal reboot evidence")
    report=json.loads((log/"twrp-device.json").read_text())
    require(report["recovery_sha256"]==sha256(img) and report["probe_passed"] and
            report["data_mounted"] and report["local_storage"],"no TWRP verification")
    digest=filehash(ROM)
    require(report["packages"][ROM.name]==digest,"TWRP must read the delivered ROM")
    require(report==json.loads((log/"twrp-boot-test.json").read_text()) and
            report["version"]=="3.7.0_9-0" and report["kernel"].endswith("-g5309w-r-twrp")
            and report["mtp_driver"]=="mtp_usb","wrong trial")
    require("p16 recovery.img "+sha256(img)+" verified from TWRP" in
            (log/"twrp-trial-readback.log").read_text(),"TWRP must verify test boot")
    dry=(log/"twrp-checkonly.log").read_text(encoding="utf-8")
    require("PASS  Read-only check. No partitions written." in dry and
            "Updater process ended with RC=0" in dry,"TWRP ZIP probe")
    installed=json.loads((log/("phone-image-"+digest[:12]+".json")).read_text())
    require(installed["zip"]==digest and installed["boot"]==sha256(boot),"final Android verification")
    comp=installed["ext4_comparison"]
    require(comp["fully_compared"] and comp["byte_count"]==1468006400 and
            comp["package_sha256"]==installed["system"] and comp["observed_sha256"]==installed["raw_system"]
            and comp["changed_offsets"]==list(range(1068,1077))+[1400],"unexpected ext4 content")
    trace=(log/"boot-tests.txt").read_text()
    for n,d in (("recovery.img",img),("diagnostic-"+run+".img",diag),("boot.img",boot)):
        require(f" {n} {len(d)} {sha256(d)} RAM+BOOT verified" in trace,"BOOT evidence "+n)
    return boot,img

def readback(number,data):
    require(number in (16,17) and len(data)%2048==16,"readback")
    dev="/dev/block/mmcblk0p%d"%number
    return (f"( busybox dd if={dev} bs=2048 count={len(data)//2048} 2>/dev/null; "
            f"busybox dd if={dev} bs=16 skip={len(data)//16-1} count=1 2>/dev/null )"
            " | busybox sha256sum | busybox cut -d' ' -f1")

def commit(run,write=False):
    boot,img=evidence(run)
    p=Phone(_ctc_serial())
    require(p.raw("get-state")=="recovery","recovery required")
    check(p)
    require(p.sha("/sbin/recovery")=="fd04436b8bc82ddae19d695eea0e114e2268ce324aa31afcf47399093fbb13d5","CWM")
    for i,n in [(16,"boot"),(17,"recovery")]:
        alias="/dev/block/platform/soc.0/7824900.sdhci/by-name/"+n
        require(p.shell("busybox readlink -f "+alias)=="/dev/block/mmcblk0p%d"%i,"bad alias")
    require(p.shell(readback(16,boot))==sha256(boot),"restore normal BOOT first")
    require(not any(p.exists(a) for a in ("/cache/recovery/command","/cache/recovery/openrecoveryscript",
                         "/cache/recovery/extendedcommand")),"pending recovery command")
    require(p.shell("busybox dd if=/dev/block/mmcblk0p18 bs=2048 count=1 2>/dev/null | busybox sha256sum").split()[0]==sha256(bytes(2048)),"BCB pending")
    digest=sha256(img)
    print(now(),"Device, boot, trial reports and recovery verified",digest,flush=True)
    if not write:return
    temp="/tmp/ctc-final-recovery-"+digest[:16]
    p.shell("mkdir -m 700 "+temp)
    job=f"""#!/sbin/sh
set -e
export PATH=/sbin
test "$(busybox cat /sys/class/block/mmcblk0p17/size)" = 30720
busybox grep -qx 'PARTNAME=recovery' /sys/class/block/mmcblk0p17/uevent
test "$(busybox cat /sys/class/block/mmcblk0p17/dev)" = 179:17
test "$(busybox sha256sum recovery.img | busybox cut -d' ' -f1)" = {digest}
test "$( {readback(16,boot)})" = {sha256(boot)}
busybox dd if=recovery.img of=/dev/block/mmcblk0p17 bs=4096 conv=notrunc,fsync
busybox sync
test "$( {readback(17,img)})" = {digest}
echo RECOVERY_OK
"""
    with TemporaryDirectory() as t:
        script=Path(t)/"job.sh"
        script.write_bytes(job.encode("ascii"))
        for f in (script,W/"recovery.img"):
            dest=temp+"/"+f.name
            p.raw("push",str(f),dest)
            require(p.sha(dest)==filehash(f),"transfer error")
    p.shell("cd "+temp+" && /sbin/sh -n job.sh")
    p.shell("cd "+temp+" || exit 1; /sbin/busybox nohup /sbin/busybox setsid /sbin/sh ./job.sh </dev/null >./result 2>&1 & echo PID=$!; busybox sleep 1")
    for _ in range(55):
        out=p.shell("cat "+temp+"/result")
        if out.endswith("RECOVERY_OK"):break
        time.sleep(1)
    print(out)
    require(out.endswith("RECOVERY_OK"),"stop in CWM and inspect readback")
    for i,b in ((16,boot),(17,img)):
        require(p.shell(readback(i,b))==sha256(b),"readback failed, remain in CWM")
        line=f"{now()} p{i} {len(b)} {sha256(b)} verified"
        with (ROOT/"logs/commit-recovery.log").open("a") as f:print(line,file=f)
        print(line)

if __name__=="__main__":
    require(len(sys.argv) in (2,3) and sys.argv[2:] in ([],["--commit-tested-recovery"]),"arguments")
    commit(sys.argv[1],len(sys.argv)==3)
