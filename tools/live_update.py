"""SM-G5309W: replace the project's old ZIP, verify it, install locally in CWM.

Use separate stage and install calls. Never wipe or reboot. While connected,
ADB only monitors the on-device write job. The bootloader and CWM are kept.
"""
import sys,time,zipfile,re,json
from pathlib import Path
from check_phone import Phone,ROOT,ROM,CHECK,BIN,filehash
from bootimage import W,require,sha256
from flash_boot_test import check,now
from stage_cwm import SD,KNOWN_ROMS,FIRST_CHECK
from ctc_vintf import PATH as MANIFEST


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev


def bundle():
    state=json.loads((ROOT/"docs/system-edits.json").read_text())
    panel,=[e for e in state["edits"] if e["file"]==MANIFEST]
    require(panel["new"]=="c5f00a5cbc81a0cbec7d870063df6d38c2bccb541774a10d5d977b66c96700ce","wrong panel")
    require(state["boot"]==filehash(W/"boot.img"),"unexpected boot")
    require("All 37 executable tests passed" in (ROOT/"logs/test-installer-arm.log").read_text(errors="replace"),"offline tests")
    with zipfile.ZipFile(ROM) as z:
        install=z.read(BIN)
        require(sha256(z.read("boot.img"))==state["boot"] and state["boot"].encode() in install and
                state["system"].encode() in install and install==(W/"installer/install").read_bytes(),"installer")
    with zipfile.ZipFile(CHECK) as z:
        require(z.read(BIN)==(W/"installer/probe").read_bytes(),"probe mismatch")
    digest=filehash(ROM)
    require(digest in (ROOT/"logs/pack.log").read_text(),"unverified ROM")
    return digest,state

def cwm(p):
    check(p)
    require(p.raw("get-state")=="recovery","not CWM")
    require(p.sha("/sbin/recovery")=="fd04436b8bc82ddae19d695eea0e114e2268ce324aa31afcf47399093fbb13d5","CWM")
    require(p.shell("busybox readlink -f "+SD)==SD,"unexpected target")
    mounts=p.shell("cat /proc/mounts").splitlines()
    require(any(l.startswith("/dev/block/mmcblk0p27 /data ext4 rw,") for l in mounts),"need userdata")
    require(not any(" /system " in l or " /system_root " in l or "/mmcblk0p24 " in l for l in mounts),"unmount system")
    require(not p.exists("/cache/recovery/command"),"pending recovery")

def publish(p,src,expected,known):
    path=SD+"/"+src.name
    require(p.exists(path) and p.shell("busybox readlink -f "+path)==path,"known project ZIP only")
    prev=p.sha(path)
    if prev==expected:
        print(now(),"Already verified",src.name,prev,flush=True)
        return
    require(prev in known,"different original, stop "+prev)
    temp=path+".ctc-"+expected[:16]+".part"
    if not p.exists(temp):
        print(now(),"Copying",src.name,src.stat().st_size,flush=True)
        p.raw("push",str(src),temp,timeout=1200)
    require(p.shell("busybox readlink -f "+temp)==temp and p.sha(temp)==expected,"staged file")
    require(p.sha(path)==prev,"target changed")
    p.shell(f"chown 1023:1023 {temp} && chmod 664 {temp} && mv -f {temp} {path} && busybox sync",timeout=120)
    require(p.sha(path)==expected,"final file")
    print(now(),"Stored and verified",path,expected,flush=True)

def save_result(p,base,digest):
    result=p.shell("cat "+base+"/install.log")
    (ROOT/"logs"/("real-install-"+digest[:12]+".log")).write_text(result+"\n",encoding="utf-8")
    require(result.endswith("Installer exit 0") and "PASS  System and Boot verified. Data untouched." in result
            and p.shell("cat "+base+"/install.result")=="0","inspect CWM, do not reboot")
    print(now(),"Installed, read back system and boot. CWM preserved.",flush=True)

def run(mode):
    require(mode in ("stage","install","status"),"mode")
    p=Phone(_ctc_serial())
    digest,state=bundle()
    base="/tmp/g5309w-refresh-"+digest[:12]
    dest=SD+"/"+ROM.name
    record=ROOT/"logs"/("phone-"+digest[:12]+".json")
    if mode!="status":
        cwm(p)
    else:
        p.identified()
        print(p.shell("cd "+base+" && tail -n 5 install.log && if test -f install.result; then cat install.result; fi"))
        if p.exists(base+"/install.result"):
            save_result(p,base,digest)
        return
    if mode=="stage":
        publish(p,CHECK,filehash(CHECK),(FIRST_CHECK,))
        previous=list(KNOWN_ROMS)
        for rec in (ROOT/"logs").glob("phone-????????????.json"):
            data=json.loads(rec.read_text())
            if data.get("verified") and rec.stem=="phone-"+data["zip"][:12]:
                previous.append(data["zip"])
        publish(p,ROM,digest,previous)
        p.shell("mkdir -p "+base+" && chmod 700 "+base)
        job=(W/"cwm-local-job.sh").read_text()
        job=job.replace("/tmp/g5309w-refresh-5d530390fbe7",base)
        for name,source in (("probe","probe"),("zipcheck","install")):
            src=W/"installer"/source
            job,n=re.subn(r"(\[ .*sha256sum \./"+name+r'.*? = ")[a-f0-9]{64}(" \])',lambda m:m[1]+filehash(src)+m[2],job)
            require(n==1,"installer template")
            p.raw("push",str(src),base+"/"+name)
            require(p.sha(base+"/"+name)==filehash(src),"RAM copy "+name)
        require("cd "+base+" " in job and "ROM="+dest+"\n" in job,"job mismatch")
        script=W/"cwm-update-job.sh"
        script.write_bytes(job.encode("ascii"))
        p.raw("push",str(script),base+"/job.sh")
        require(p.sha(base+"/job.sh")==filehash(script),"local job copy")
        p.shell("cd "+base+" && chmod 700 probe zipcheck && /sbin/sh -n job.sh")
        result=p.shell("cd "+base+" && /sbin/sh ./job.sh check")
        require("PASS  Read-only check" in result and "Detached preflight OK" in result,"preflight")
        print(now(),"Preflight OK. Checking ZIP on phone.",flush=True)
        v=p.shell("cd "+base+" && ./zipcheck --verify-zip "+dest,timeout=1200)
        require("离线校验通过" in v,"payload")
        (ROOT/"logs/cwm-verify-zip.txt").write_text(v+"\n",encoding="utf-8")
        record.write_text(json.dumps(dict(utc=now(),verified=True,zip=digest,boot=state["boot"],
                                  system=state["system"],job=filehash(script)),indent=2)+"\n")
        print(now(),"Ready",digest,"No partitions written")
        return
    rec=json.loads(record.read_text())
    require(rec["zip"]==digest and rec["verified"] and rec["system"]==state["system"] and
            rec["boot"]==state["boot"] and p.sha(base+"/job.sh")==rec["job"]==filehash(W/"cwm-update-job.sh"),"staged evidence")
    require(not p.exists(base+"/install.lock"),"job already started")
    require(p.sha(dest)==digest,"ZIP changed")
    require(p.shell("busybox dd if=/dev/block/mmcblk0p18 bs=2048 count=1 2>/dev/null | busybox sha256sum").split()[0]==sha256(bytes(2048)),"BCB pending")
    cwm(p)
    print(now(),"Starting detached on-device update",digest,flush=True)
    print(p.shell("cd "+base+" || exit 1; /sbin/busybox nohup /sbin/busybox setsid /sbin/sh ./job.sh install </dev/null >./install.log 2>&1 & echo PID=$!; busybox sleep 1"))
    last=""
    while not p.exists(base+"/install.result"):
        status=p.shell("cd "+base+" && busybox grep -E 'Checking|Writing|Reading back|PASS|Installer' install.log | busybox tail -n 1")
        if status!=last:print(now(),status,flush=True)
        last=status
        time.sleep(6)
    save_result(p,base,digest)

if __name__=="__main__":run(sys.argv[1])
