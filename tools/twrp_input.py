"""Send a single test touch to the port's visible TWRP screen only.

Rejects a changed page, absent touch panel, or any other recovery build.
The event records are Linux ARM32 input_event structures in recovery RAM.
"""
import re,sys,struct,time
from tempfile import TemporaryDirectory
from pathlib import Path
from PIL import Image
from bootimage import W,ROOT,require,read_image,parse_newc,unpack_ramdisk,sha256
from check_phone import Phone,filehash
from recovery_screen import capture


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev


def page(name):
    require(re.fullmatch("twrp[-a-z0-9]+",name),"screen name")
    with Image.open(ROOT/"logs"/(name+".png")) as img:
        require(img.size==(540,960) and len(img.getcolors(540*960))>32,"no visible screen")
        # Ignore the clock and battery status. Compare all control pixels.
        return img.crop((0,62,540,960)).tobytes()

def touch(before,after,x,y,ex=None,ey=None):
    require(before!=after and before!="twrp-compare" and
            re.fullmatch("twrp[-a-z0-9]+",after),"screen labels")
    points=[(x,y)]
    if ex is not None:
        require(ey is not None and (x==ex or y==ey),"linear swipe")
        points.extend((round(x+(ex-x)*f/24),round(y+(ey-y)*f/24)) for f in range(1,25))
    require(all(0<px<539 and 62<py<959 for px,py in points),"panel bounds")
    p=Phone(_ctc_serial())
    p.identified()
    require(p.raw("get-state")=="recovery" and p.shell("getprop ro.ctc.recovery")=="rev11","TWRP")
    entries=parse_newc(unpack_ramdisk(read_image((W/"recovery.img").read_bytes())[1][1]))
    require(p.sha("/sbin/recovery")==sha256(next(e.data for e in entries if e.name=="sbin/recovery")),"TWRP binary")
    events=re.findall(r"(?m)^/sys/class/input/(event[0-9]+)$",p.shell(
        'for a in /sys/class/input/event*; do if test "$(cat $a/device/name)" = sec_touchscreen; then echo "$a"; fi; done'))
    require(len(events)==1,"no unique screen")
    target="/dev/input/"+events[0]
    p.shell("test -c "+target)
    def ev(t,code,v):return struct.pack("<iiHHi",0,0,t,code,v)
    packets=[]
    for i,(a,b) in enumerate(points):
        one=ev(3,47,0)
        if not i:one+=ev(3,57,213)+ev(1,330,1)+ev(3,48,7)
        packets.append(one+ev(3,53,a)+ev(3,54,b)+ev(0,0,0))
    packets.append(ev(3,47,0)+ev(3,57,-1)+ev(1,330,0)+ev(0,0,0))
    with TemporaryDirectory() as td:
        f=Path(td)/"events"
        f.write_bytes(b"".join(packets))
        dest="/tmp/ctc-tap-"+filehash(f)[:16]
        p.raw("push",str(f),dest)
        require(p.sha(dest)==filehash(f),"event transfer")
        wait="18000" if ex is not None else "80000"
        p.shell("busybox usleep 1000 && busybox dd if="+dest+" of=/dev/null bs=16 count=1 2>/dev/null")
        ops=[]
        for i,packet in enumerate(packets):
            start=sum(len(pkt) for pkt in packets[:i])//16
            ops.append(f"busybox dd if={dest} bs=16 skip={start} count={len(packet)//16} 2>/dev/null")
            if i+1<len(packets):ops.append("busybox usleep "+wait)
        old=page(before)
        capture("twrp-compare")
        require(page("twrp-compare")==old,"screen changed, inspect it again")
        p.shell("( "+" && ".join(ops)+" ) > "+target)
    time.sleep(1.1)
    capture(after)
if __name__=="__main__":
    touch(sys.argv[1],sys.argv[2],*map(int,sys.argv[3:]))
