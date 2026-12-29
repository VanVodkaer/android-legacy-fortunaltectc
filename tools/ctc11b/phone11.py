"""SM-G5309W rev11 only. TWRP boot trials with explicit old/new host images.
No recovery, bootloader or data writes. Each write needs a matching live image.
"""
import sys,subprocess,time,secrets,re,json,datetime
from pathlib import Path


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from check_phone import Phone,PARTS,ROOT
from bootimage import W,BOOT,FOOT,sha256,read_image,require
D=W/'r12'
p=Phone(_ctc_serial())
base=(W/'boot.img').read_bytes()
recovery=(W/'recovery.img').read_bytes()
require(sha256(base)=='98777a85025d054b574145c459661836d0fe44e4f31a0a5e6cde23e470c556bd' and
        sha256(recovery)=='f4ffd5e37e233f7efa956baaf1ee2d79572b32269d8977c82101a113486756c6','known images')
s=p.shell
def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
def readback(i,img):
    require(i in (16,17) and len(img)%2048==16,"aligned image")
    dev=f"/dev/block/mmcblk0p{i}"
    return (f"( busybox dd if={dev} bs=2048 count={len(img)//2048} 2>/dev/null; "
            f"busybox dd if={dev} bs=16 skip={len(img)//16-1} count=1 2>/dev/null )"
            " | busybox sha256sum | busybox cut -d' ' -f1")
def getimage(name):
    require(re.fullmatch("[a-z0-9-]{2,48}",name),"image name")
    b=base if name=="base" else (D/(name+".img")).read_bytes()
    h,pp,c,t=read_image(b)
    hh,orig,cmd,_=read_image(base)
    require(pp[2:]==orig[2:] and c==cmd and t==FOOT and len(b)<BOOT,"DT, cmdline, footer")
    require(all(h[i]==hh[i] for i in range(15) if i not in (1,3,13)),"address/header change")
    return b
def health():
    values=s("cat /sys/class/power_supply/battery/capacity /sys/class/power_supply/battery/temp").splitlines()
    cap,temp=map(int,values)
    require(60<=cap<=100 and 50<=temp<=420,"battery level or temperature")
    print(stamp(),"battery",cap,temp/10,flush=True)
def hw():
    p.identified()
    require(s("getprop ro.product.device")=="fortunaltectc" and s("getprop ro.product.model")=="SM-G5309W","device")
    require(s("cat /sys/devices/soc0/soc_id")=="206" and re.search(r"Revision\s*:\s*000b\b",s("grep Revision /proc/cpuinfo")),"board id")
    health()
def ready(allow_our_request=False,*,expected_recovery=recovery):
    require(p.raw("get-state")=="recovery" and s("id -u")=="0","TWRP only")
    hw()
    require(s("getprop ro.ctc.recovery")=="rev11" and s("getprop ro.twrp.version")=="3.7.0_9-0" and
        p.sha("/sbin/recovery")=="0989af0a2b306e44ee2857380944e5efe54080e38c3a4464515f8ab9607aec67","verified TWRP")
    require(s("grep -c ' /cache ' /proc/mounts")=="1","cache not mounted")
    for name in ("boot","recovery","system","cache","userdata"):
        i,size=PARTS[name]
        require(s("busybox readlink -f /dev/block/bootdevice/by-name/"+name)==f"/dev/block/mmcblk0p{i}","alias "+name)
        sysdir=f"/sys/class/block/mmcblk0p{i}"
        require(s(f"cat {sysdir}/dev {sysdir}/size")==f"179:{i}\n{size*2}","partition "+name)
        require(s(f"grep '^PARTNAME=' {sysdir}/uevent")=="PARTNAME="+name,"label "+name)
    rec_hash=sha256(expected_recovery)
    require(rec_hash in (sha256(recovery),"5dae41ee7ecd3838fab280219dc22c2832a924552285de26bb081a6f8d920779") and
            s(readback(17,expected_recovery))==rec_hash,"recovery flash changed")
    require(not any(p.exists("/cache/recovery/"+f) for f in ("command","openrecoveryscript","extendedcommand")),"pending commands")
    cmd="busybox dd if=/dev/block/mmcblk0p18 bs=2048 count=1 2>/dev/null | busybox sha256sum"
    expected=sha256(b"boot-recovery".ljust(2048,b"\0"))
    value=s(cmd).split()[0]
    if allow_our_request and value==expected:
        require(s("busybox readlink -f /dev/block/bootdevice/by-name/fota")=="/dev/block/mmcblk0p18","fota alias")
        require(s("cat /sys/class/block/mmcblk0p18/dev /sys/class/block/mmcblk0p18/size /sys/class/block/mmcblk0/queue/logical_block_size")=="179:18\n26618\n512","sector size")
        require("PARTNAME=fota" in s("cat /sys/class/block/mmcblk0p18/uevent").splitlines(),"FOTA")
        require(not re.search("mmcblk0p18|by-name/fota",s("cat /proc/mounts")),"FOTA mounted")
        require(allow_our_request==expected,"request mismatch")
        # Only acknowledge this host's own, argument-free ADB reboot recovery.
        # The other 2035 bytes must have been zero. One logical sector only.
        s('test "$('+cmd+' | busybox cut -d" " -f1)" = '+expected+
          ' && busybox dd if=/dev/zero of=/dev/block/mmcblk0p18 bs=512 count=1 conv=notrunc,fsync && busybox sync')
        value=s(cmd).split()[0]
        with open(ROOT/"logs/recovery-request-11b.log","a") as f:
            f.write(stamp()+" acknowledged ADB reboot recovery "+expected+" -> "+value+"\n")
    require(value==sha256(bytes(2048)),"BCB pending")
    print(stamp(),"TWRP, aliases, battery and BCB OK",flush=True)
def identify(name):
    img=getimage(name)
    require(s(readback(16,img))==sha256(img),"live boot is not "+name)
    print(stamp(),"active boot",name,sha256(img),flush=True)
    return img
def change(old,new,commit=False):
    ready()
    before=identify(old)
    data=getimage(new)
    if new.startswith("watch-"):
        require(not p.exists("/cache/ctc-trial-"+new[6:]),"trial already used")
    require(data!=before,"already matches")
    digest=sha256(data)
    temp="/tmp/ctcboot-"+secrets.token_hex(5)
    s("mkdir -m 700 "+temp)
    path=W/"boot.img" if new=="base" else D/(new+".img")
    p.raw("push",str(path),temp+"/boot.img")
    require(p.sha(temp+"/boot.img")==digest,"file transfer")
    script=f"""#!/sbin/sh
set -eu
cd {temp}
export PATH=/sbin:/system/bin
test "$(busybox cat /sys/class/block/mmcblk0p16/size)" = 26624
busybox grep -qx 'PARTNAME=boot' /sys/class/block/mmcblk0p16/uevent
test "$(busybox cat /sys/class/block/mmcblk0p16/dev)" = 179:16
test "$(busybox sha256sum boot.img | busybox cut -d' ' -f1)" = {digest}
test "$( {readback(16,before)})" = {sha256(before)}
test "$( {readback(17,recovery)})" = {sha256(recovery)}
busybox dd if=boot.img of=/dev/block/mmcblk0p16 bs=4096 conv=notrunc,fsync
busybox sync
test "$( {readback(16,data)})" = {digest}
echo BOOT_OK
"""
    local=D/(temp.rsplit("/",1)[1]+".sh")
    local.write_bytes(script.encode())
    p.raw("push",str(local),temp+"/job.sh")
    require(p.sha(temp+"/job.sh")==sha256(script.encode()),"job transfer")
    print(stamp(),"staged",new,temp,digest,flush=True)
    if not commit: return
    s("cd "+temp+" || exit 1; /sbin/busybox nohup /sbin/busybox setsid /sbin/sh ./job.sh </dev/null >./result 2>&1 & echo PID=$!; busybox sleep 1")
    for i in range(35):
        out=s("cat "+temp+"/result")
        if out.endswith("BOOT_OK"):break
        time.sleep(1)
    print(out,flush=True)
    require(out.endswith('BOOT_OK'),"stop in recovery")
    identify(new)
    require(s(readback(17,recovery))==sha256(recovery),"recovery verification")
    with open(ROOT/"logs/boot-changes.jsonl","a",encoding="utf-8") as f:
        f.write(json.dumps(dict(utc=stamp(),old=old,new=new,sha256=digest,recovery=sha256(recovery),verified=True))+"\n")
def observe(target,secs):
    last=""
    start=time.monotonic()
    while time.monotonic()-start<secs:
        try:
            state=p.raw("get-state",timeout=5)
            detail=""
            if state=="device":
                detail=s("getprop sys.boot_completed; getprop init.svc.bootanim; getprop init.svc.zygote",5).replace("\n","/")
            if state=="recovery":
                detail=s("getprop ro.ctc.recovery; getprop ro.twrp.version",5).replace("\n","/")
        except (RuntimeError,subprocess.TimeoutExpired):
            state="offline"
            detail=""
        if last!=(state,detail):
            print(stamp(),int(time.monotonic()-start),state,detail,flush=True)
            last=(state,detail)
        if state==target:
            if state=="device" and detail.startswith("1/"):
                hw()
                return
            if state=="recovery" and detail=="rev11/3.7.0_9-0":
                time.sleep(5)
                ready()
                return
        if target=="device" and state=="recovery" and time.monotonic()-start>24:
            raise RuntimeError("returned to recovery")
        time.sleep(2)
    raise TimeoutError("no retry, inspect state")
if __name__=="__main__":
    action,*a=sys.argv[1:]
    if action in ("enter","return") and not a:
        require(p.raw("get-state")=="device" and s("getprop sys.boot_completed")=="1" and s("getprop ro.ctc.board")=="G5309W-R11-AOI1","normal R11")
        hw()
        # R11 kernel recognizes recovery* from the warm-restart reason.
        # The test suffix leaves the FOTA command area untouched.
        p.raw("reboot","recovery-test" if action=="return" else "recovery")
        observe("recovery",100)
    elif action=="recovery":ready()
    elif action=="ack" and len(a)==1:ready(allow_our_request=a[0])
    elif action=="check":ready();identify(a[0])
    elif action in ("preflight","commit") and len(a)==2:change(*a,commit=action=="commit")
    elif action=="start" and len(a)==1:
        ready();identify(a[0])
        p.raw("reboot")
        observe("device",260)
    elif action=="observe" and a[0] in ("device","recovery"):observe(a[0],int(a[1]))
    else:raise RuntimeError("operation")
