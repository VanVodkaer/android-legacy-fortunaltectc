"""Verify only the selected on-device run, rejecting a one-colour screenshot."""
import re,sys,json
from PIL import Image
from bootimage import ROOT,require,sha256

def verify(run, restart=False):
    require(re.fullmatch("[a-z]{1,5}",run),"bad label")
    logs=ROOT/"logs"
    read=lambda item:(logs/item).read_text(encoding="utf-8",errors="replace")
    probe=read(f"ctc-probe-{run}.txt")
    early=read(f"ctc-early-{run}.log")
    stage=read(f"ctc-stage-{run}.txt")
    for key in ["sys.boot_completed=1","ro.build.version.sdk=30","ro.product.model=SM-G5309W",
                "ro.build.version.release=11","ro.adb.secure=1","ro.zygote=zygote32",
                "Physical size: 540x960","Physical density: 240","emulated;0 mounted null",
                "Number of camera devices: 2","init.svc.vendor.camera-provider-2-4=running",
                "bootanim_end=stopped","screencap=0","settings_screencap=0","Status: ok"]:
        require(key in probe.splitlines(),key)
    require("WelcomeActivity" in probe and "display_test=" in probe and
            "com.android.settings.Settings$DisplaySettingsActivity" in probe,"foreground activities")
    require("Facing: Back" in probe and "Facing: Front" in probe,"camera metadata")
    require("CTC-DIAG check finished" in early,"probe did not end cleanly")
    for token in ("GPU PAGE FAULT","possible gpu syncpoint deadlock","Kernel panic",
                  "FATAL EXCEPTION","Fatal signal","openSession failed","switching to fallback",
                  "display commit fail","fence timeout on","Could not create private region",
                  "Failed to create JIT Code Cache","Failed to create read write cache"):
        require(token not in early+stage+probe,"trial failed: "+token)
    if restart:
        require("sys.powerctl='reboot,restart'" in early,"Android restart action")
        require("CTC-DIAG second entry" in read(f"ctc-prior-{run}.log"),"restart destination")
    info={}
    tags=["test","settings"]
    if "begin_sleep_wake" in probe:
        wake=probe.split("begin_sleep_wake",1)[1]
        require("wake_screencap=0" in wake and
                re.search(r"mScreenState=OFF.*mScreenState=ON",wake,re.S),"panel sleep and wake")
        tags.append("wake")
    if "Storage pass 1" in probe:
        from check_phone import CHECK,filehash
        checksum=filehash(CHECK)
        passes=probe.split("Storage pass ")[1:]
        require(len(passes)==6,"incomplete storage observation")
        for number,part in enumerate(passes,1):
            require(part.startswith(str(number)+"\n") and "emulated;0 mounted null" in part and
                    checksum+"  /sdcard/Download/G5309W-R11-TEST/"+CHECK.name in part,"media test "+str(number))
        for label in ("com.android.providers.media.module","system_server","com.android.systemui"):
            ids=[re.search(r"(?m)^ *([0-9]+) +[0-9]+ +[0-9]+ +"+re.escape(label)+r"$",v) for v in passes]
            if any(ids):
                require(all(ids) and len({m[1] for m in ids})==1,"service restarted "+label)
        print("Six matching internal storage reads with mounted FUSE")
    for tag in tags:
        p=logs/f"ctc-{tag}-{run}.png"
        with Image.open(p) as im:
            require(im.size==(540,960) and im.format=="PNG","geometry")
            colors=im.convert("RGB").getcolors(540*960)
            info[tag]={"sha256":sha256(p.read_bytes()),"colors":len(colors)}
            require(len(colors)>=32 and max(n for n,c in colors)<540*960*0.999,"uniform "+tag)
    require(info["test"]["sha256"]!=info["settings"]["sha256"],"identical screens")
    print("Verified Android 11 on phone",run,json.dumps(info))
    return info

if __name__=="__main__":verify(sys.argv[1],"--restart" in sys.argv)
