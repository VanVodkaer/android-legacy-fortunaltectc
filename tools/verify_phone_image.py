"""Inspect the refreshed system in the original CWM before the final tests."""
import json,sys
from check_phone import ROOT,Phone
from bootimage import require,sha256,W
from live_update import cwm,bundle,MANIFEST
from commit_recovery import readback
from flash_boot_test import now


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev


def inspect(compare_superblock=False):
    p=Phone(_ctc_serial())
    digest,state=bundle()
    cwm(p)
    install_log=ROOT/"logs"/("real-install-"+digest[:12]+".log")
    accounting=None
    if not install_log.exists():
        uploaded=json.loads((ROOT/"logs"/("phone-"+digest[:12]+".json")).read_text())
        old=json.loads((ROOT/"logs/phone-image-4873400c74cf.json").read_text())
        require(uploaded["verified"] and uploaded["zip"]==digest and uploaded["previous"]==old["zip"]
                and uploaded["boot"]==state["boot"] and uploaded["system"]==old["system"]==state["system"],
                "no matching installed system image")
        install_log=ROOT/"logs/real-install-4873400c74cf.log"
        print("Independent raw system readback in progress",state["system"],flush=True)
        if compare_superblock:
            from compare_live_ext4 import compare
            from datetime import datetime,timezone
            data=json.loads((ROOT/"logs/ctc-phone-raw-sha.json").read_text())
            age=(datetime.now(timezone.utc)-datetime.fromisoformat(data["utc"])).total_seconds()
            require(0<=age<1200,"use a fresh unmounted device readback")
            require(p.shell("busybox dd if=/dev/block/mmcblk0p24 bs=4096 count=1 2>/dev/null | busybox sha256sum").split()[0]
                    ==sha256((ROOT/"logs/ctc-raw-first.block").read_bytes()),"first block changed")
            accounting=compare(state["system"],data["sha256"])
            require(accounting["fully_compared"] and len(accounting["changed_offsets"])==10,
                    "wrong ext4 comparison")
            print("Full partition matches apart from 10 ext4 accounting bytes.",flush=True)
        else:
            require(p.sha("/dev/block/mmcblk0p24")==state["system"],"different system partition")
            print("Full partition matches the new ZIP. Checking restored boot next.",flush=True)
    require(install_log.read_text(encoding="utf-8").endswith("Installer exit 0\n"),"incomplete update")
    require(p.shell(readback(16,(W/"boot.img").read_bytes()))==state["boot"],"BOOT")
    require(p.shell("busybox dd if=/dev/block/mmcblk0p18 bs=2048 count=1 2>/dev/null | busybox sha256sum").split()[0]==sha256(bytes(2048)),"BCB")
    result={"utc":now(),"zip":digest,"boot":state["boot"],"system":state["system"],"files":{}}
    if accounting:
        result["ext4_comparison"]=accounting
        result["raw_system"]=accounting["observed_sha256"]
    mount="/tmp/ctc-os-"+digest[:12]
    require(p.shell("mkdir -p "+mount+" && busybox readlink -f "+mount)==mount,"mountpoint")
    p.shell("busybox mount -t ext4 -o ro,noload /dev/block/mmcblk0p24 "+mount)
    try:
        require(any(l.startswith("/dev/block/mmcblk0p24 "+mount+" ext4 ro,") for l in
                p.shell("cat /proc/mounts").splitlines()),"read-only inspection")
        changed={item["file"]:item["new"] for item in state["edits"]}
        checks={k:changed[k] for k in (MANIFEST,"/system/build.prop","/system/bin/init")}
        checks["/system/vendor/lib/hw/gralloc.msm8916.so"]="264ef8631a5f8dfaf1473fa59274f29913e93817fa7d4c1e86e1b6e24635a24b"
        for path,want in checks.items():
            require(p.sha(mount+path)==want,"onsite mismatch "+path)
            result["files"][path]=want
        require(not any("ctctest" in n for n in p.shell("busybox ls -1 "+mount+"/system/vendor/lib/hw").splitlines()),"trial HAL")
        result["properties"]=p.shell(r"busybox grep -E '^ro\.(build\.version\.(sdk|release|security_patch)|product\.locale|adb\.secure|ctc\.board)=' "+mount+"/system/build.prop").splitlines()
        require("ro.build.version.sdk=30" in result["properties"] and "ro.adb.secure=1" in result["properties"],"system")
    finally:
        p.shell("busybox umount "+mount)
    cwm(p)
    (ROOT/"logs"/("phone-image-"+digest[:12]+".json")).write_text(json.dumps(result,indent=2))
    print("BOOT, BCB, OS and display files verified. Trial providers absent.",result["properties"])

if __name__=="__main__":
    require(sys.argv[1:] in ([],["--compare-ext4-accounting"]),"unexpected arguments")
    inspect(bool(sys.argv[1:]))
