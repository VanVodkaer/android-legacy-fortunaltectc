"""Development helper only. Write and verify the BOOT slot on one CWM target."""
from bootimage import *
from check_phone import Phone
import sys, time, re, datetime
import base64
from tempfile import TemporaryDirectory


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')

def check(p):
    p.identified()
    require(p.shell("getprop ro.build.display.id")=="KTU84P.G5309WZNU1AOE2","CWM only")
    require(p.shell("id -u")=="0","recovery shell")
    require(p.shell("cat /sys/devices/soc0/soc_id")=="206","soc")
    require(re.search(r"Revision\s*:\s*000b\b",p.shell("grep Revision /proc/cpuinfo")),"revision")
    for i,name,size in [(16,"boot",BOOT),(17,"recovery",RECOVERY),(24,"system",SYSTEM)]:
        base="/sys/class/block/mmcblk0p%d/"%i
        require(p.shell("cat "+base+"size")==str(size//512),"partition size")
        v=dict(l.split("=",1) for l in p.shell("cat "+base+"uevent").splitlines() if "=" in l)
        require(v.get('PARTNAME')==name and v.get('MAJOR')=="179" and v.get('MINOR')==str(i),"partition identity")
    charge,temp=map(int,p.shell('cat /sys/class/power_supply/battery/capacity /sys/class/power_supply/battery/temp').split())
    print(now(),"CWM rev11, battery",charge,temp/10,flush=True)
    require(60<=charge<=100 and 50<=temp<=420,"charge/temp")

def control_parts(p):
    """Use the running third-party CWM kernel as a control, in memory."""
    def get(offset,n):
        require(offset%PAGE==0 and n<=8000000 and offset+n<=RECOVERY,"range")
        cmd=f'busybox dd if=/dev/block/mmcblk0p17 bs=2048 skip={offset//2048} count={align(n)//2048} 2>/dev/null'
        v=base64.b64decode(''.join(p.shell(cmd+' | busybox base64').split()),validate=True)
        require(len(v)==align(n),'short read')
        expected=p.shell(cmd+' | busybox sha256sum').split()[0]
        require(sha256(v)==expected,'bad transfer')
        return v[:n]
    h=HDR.unpack_from(get(0,PAGE))
    require(h[0]==b'ANDROID!' and h[1]==7967272 and h[8]==2048 and h[9]==1247232 and
            h[13][:20].hex()=='9568aa5f52d64ccbd795e43ad600df9dcd66558e','unknown recovery')
    offset=sum(align(i) for i in (PAGE,h[1],h[3],h[5]))
    tb=get(offset,PAGE)
    require(struct.unpack_from('<4sII',tb)==(b'QCDT',2,44),'wrong DT table')
    rows=[struct.unpack_from('<6I',tb,12+i*24) for i in range(44)]
    r,=[r for r in rows if r[:4]==(206,0xce08ff01,11,0)]
    blob=get(offset+r[4],r[5])
    from compare_board import selected
    import json
    props=json.loads((ROOT/'hardware/board-comparison.json').read_text())['17']['tree']
    require(selected(blob)==props,'unexpected CWM hardware')
    dt=pad(struct.pack('<4s8I',b'QCDT',2,1,*r[:4],PAGE,len(blob)))+blob
    k=get(PAGE,h[1])
    print('CWM kernel',sha256(k),'DT',sha256(dt),flush=True)
    return k,dt,h[12]

def flash(filename,reboot=False,control=False):
    require(re.fullmatch(r'(?:boot|diagnostic-[a-z]+|recovery|trial-[a-z]+)\.img',filename),"filename")
    f=W/filename
    b=f.read_bytes()
    h,parts,cmd,tail=read_image(b)
    require(len(b)<=BOOT and len(b)%PAGE==16 and tail==FOOT,"invalid image size or tail")
    if '--known' in sys.argv:
        require(not control and filename=='diagnostic-o.img' and not reboot,"known control image only")
        require(sha256(b)=="ba01ae6e99c39264ee8acd7b1ee57f46eeeac7d8eb8db82adac4161802c3ef40","unrecognized control")
        require(parts[3]==qcdt((W/'compat/ctc-rev11.dtb').read_bytes()),"Rev11 hardware tree")
        require(parts[0]==(W/"known-o/zImage").read_bytes(),"control kernel")
    elif '--compat' in sys.argv or '--r11' in sys.argv or '--trial' in sys.argv:
        sr=W/("ctctrial" if '--trial' in sys.argv else "ctc11" if '--r11' in sys.argv else "compat")
        if filename=="recovery.img" and "--r11" in sys.argv:
            sr=W/"ctcrecovery"
            files={e.name:e.data for e in parse_newc(unpack_ramdisk(parts[1]))}
            require(files["sbin/ctc-start"]==(W/"ctc-start").read_bytes() and
                    b"ro.ctc.recovery=rev11\n" in files["default.prop"],"TWRP only")
        if '--trial' in sys.argv:
            require(filename.startswith('diagnostic-') and 'androidboot.init_rc=/postinstall/ctc.rc' in cmd,"only supervised diagnostics")
        require((filename.startswith("diagnostic-") or filename in ('recovery.img','boot.img')) and not control,"CTC kernel")
        require(parts[3]==qcdt((W/'compat/ctc-rev11.dtb').read_bytes()),"CTC hardware tree")
        require(parts[0]==(sr/"zImage").read_bytes(),"compat kernel")
        require('CONFIG_MACH_FORTUNA_CTC=y' in (sr/'config').read_text().splitlines(),"CTC")
    else:
        dt=(W/'compat/ctc-rev11.dtb') if ('--ctctree' in sys.argv and filename.startswith('diagnostic-')) else DTB
        require(parts[3]==qcdt(dt.read_bytes()),"rev11 device tree")
        require(parts[0]==(W/"kernel/zImage").read_bytes(),"kernel")
    require(h[2]==0x80008000 and h[4]==0x82000000 and h[7]==0x81e00000,"addresses")
    require("init" in [e.name for e in parse_newc(unpack_ramdisk(parts[1]))],"ramdisk")
    p=Phone(_ctc_serial())
    check(p)
    if control:
        require(filename.startswith('diagnostic-'),"control test only")
        k,dt,oldcmd=control_parts(p)
        pc=(k,parts[1],b'',dt)
        header=HDR.pack(b"ANDROID!",len(k),h[2],len(parts[1]),h[4],0,h[6],h[7],PAGE,len(dt),0,b"",oldcmd,android_id(pc),b"")
        b=pad(header)+b''.join(map(pad,pc))+FOOT
        require(len(b)<=BOOT and read_image(b)[1]==list(pc),"bad control")
        filename+=" (control)"
    digest=sha256(b)
    path="/tmp/boot-"+digest[:16]
    p.shell("mkdir -p "+path+" && chmod 700 "+path)
    with TemporaryDirectory() as t:
        local=Path(t)/'t.img'
        local.write_bytes(b)
        p.raw('push',str(local),path+'/input.img')
    require(p.sha(path+'/input.img')==digest,"transfer")
    job=f"""#!/sbin/sh
set -e
bb=/sbin/busybox
dev=/dev/block/mmcblk0p16
test "$($bb cat /sys/class/block/mmcblk0p16/size)" = 26624
$bb grep -qx 'PARTNAME=boot' /sys/class/block/mmcblk0p16/uevent
test "$($bb sha256sum input.img | $bb cut -d' ' -f1)" = {digest}
$bb dd if=input.img of=$dev bs=4096 conv=fsync
$bb sync
actual=$(( $bb dd if=$dev bs=2048 count={len(b)//PAGE} 2>/dev/null; $bb dd if=$dev bs=16 skip={len(b)//16-1} count=1 2>/dev/null ) | $bb sha256sum | $bb cut -d' ' -f1)
echo "readback $actual"
test "$actual" = {digest}
echo BOOT_OK
""".replace("actual=$((","actual=$( (")
    with TemporaryDirectory() as t:
        s=Path(t)/"job.sh"
        s.write_bytes(job.encode('ascii'))
        p.raw("push",str(s),path+"/job.sh")
        require(p.sha(path+"/job.sh")==sha256(s.read_bytes()),"job transfer")
    p.shell("cd "+path+" && /sbin/sh -n job.sh")
    print(now(),filename,len(b),digest,"RAM verified",flush=True)
    p.shell("cd "+path+" || exit 1; /sbin/busybox nohup /sbin/busybox setsid /sbin/sh ./job.sh </dev/null >./result 2>&1 & echo PID=$!; busybox sleep 1")
    for j in range(45):
        log=p.shell("cat "+path+"/result")
        if log.endswith("BOOT_OK") or 'readback' in log:break
        time.sleep(1)
    print(log,flush=True)
    require(log.endswith("readback "+digest+"\nBOOT_OK"),"boot write not confirmed, stay in CWM")
    with (ROOT/"logs/boot-tests.txt").open('a',encoding='utf-8') as out:
        print(now(),filename,len(b),digest,"RAM+BOOT verified",file=out)
    if reboot:
        print(now(),"Normal reboot",flush=True)
        began=time.monotonic()
        p.raw("reboot")
        if '--observe' in sys.argv:
            time.sleep(5)
            for _ in range(90):
                try:
                    r=p.raw('get-state',timeout=3)
                    if r in ("recovery","device"):
                        u=p.shell("cat /proc/uptime").split()[0]
                        info=p.shell("getprop ro.build.display.id; getprop ro.ctc.recovery; ls /cache/ctc-early-*.log 2>/dev/null; true")
                        line=f"{now()} {filename} +{time.monotonic()-began:.1f}s {r} up {u}s {info}"
                        print(line)
                        with (ROOT/"logs/boot-tests.txt").open('a',encoding='utf-8') as out:
                            print(line,file=out)
                        return
                    if r=='unauthorized':
                        print("ADB authorization needed")
                        return
                except Exception:
                    pass
                time.sleep(1)
            print(now(),"No ADB return observed")

if __name__=="__main__":
    flash(sys.argv[1],"--reboot" in sys.argv[2:],"--control" in sys.argv[2:])
