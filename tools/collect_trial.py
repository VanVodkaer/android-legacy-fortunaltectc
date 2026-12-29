"""Read only the test files created by our own boot probe on a single phone."""
import sys,re
from check_phone import Phone,ROOT,failif,filehash
from bootimage import require


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev


def fetch(p,remote,limit=2500000):
    if not p.exists(remote):
        print("Absent",remote)
        return
    require(p.shell('busybox readlink -f '+remote)==remote,"unexpected link")
    size=int(p.shell('busybox wc -c < '+remote))
    require(0<=size<=limit,"size outside diagnostic limits")
    dest=ROOT/"logs"/remote.split("/")[-1]
    sha=p.sha(remote)
    if not dest.is_file() or filehash(dest)!=sha:
        p.raw("pull",remote,str(dest))
    require(filehash(dest)==sha,"phone to PC mismatch")
    print(dest.name,size,"bytes OK")

def collect(run):
    require(re.fullmatch('[a-z]{1,5}',run),"test label")
    p=Phone(_ctc_serial())
    p.identified()
    require(p.shell("getprop ro.build.display.id")=="KTU84P.G5309WZNU1AOE2","CWM only")
    require(p.shell("cat /sys/devices/soc0/soc_id")=="206","MSM8916")
    require(p.shell("id -u")=="0","CWM shell")
    print("CWM uptime",p.shell("cat /proc/uptime").split()[0])
    print("charge/temp",p.shell("cat /sys/class/power_supply/battery/capacity /sys/class/power_supply/battery/temp").split())
    mounts=p.shell("cat /proc/mounts").splitlines()
    for mp,num in (("cache",25),("data",27)):
        start="/dev/block/mmcblk0p%d /%s ext4 "%(num,mp)
        mounted=any(s.startswith(start) for s in mounts)
        if not mounted:
            require(not any(s.split()[1]=="/"+mp for s in mounts),"different mount")
            require(p.shell("busybox grep '^PARTNAME=' /sys/class/block/mmcblk0p%d/uevent"%num)=="PARTNAME="+("cache" if num==25 else "userdata"),"partition")
            p.shell("busybox mount -t ext4 -o ro,noload /dev/block/mmcblk0p%d /%s"%(num,mp))
        try:
            if mp=="cache":
                print("Marker",p.exists("/cache/ctc-trial-"+run))
                fetch(p,"/cache/ctc-early-"+run+".log")
                fetch(p,"/cache/ctc-prior-"+run+".log")
            else:
                fetch(p,"/data/local/tmp/ctc-probe-"+run+".txt",100000)
                fetch(p,"/data/local/tmp/ctc-stage-"+run+".txt",950000)
                fetch(p,"/data/local/tmp/ctc-test-"+run+".png",3000000)
                fetch(p,"/data/local/tmp/ctc-display-"+run+".png",3000000)
                fetch(p,"/data/local/tmp/ctc-settings-"+run+".png",3000000)
                fetch(p,"/data/local/tmp/ctc-wake-"+run+".png",3000000)
                print("Android initialized directories",{d:p.exists("/data/"+d) for d in ("local/tmp","system","tombstones","dalvik-cache")})
        finally:
            if not mounted:p.shell("busybox umount /"+mp)

if __name__=="__main__":collect(sys.argv[1])
