"""Capture a native-resolution recovery framebuffer, without sending input."""
from check_phone import Phone,ROOT,filehash
from bootimage import W,require
from pathlib import Path
import sys,re,struct


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev


def capture(name):
    require(re.fullmatch(r'[a-z0-9-]{1,40}',name),"snapshot label")
    p=Phone(_ctc_serial())
    p.identified()
    require(p.raw("get-state")=="recovery","recovery only")
    require(p.shell("getprop ro.ctc.recovery")=="rev11" or
            p.shell("getprop ro.build.display.id")=="KTU84P.G5309WZNU1AOE2","unknown recovery")
    require(p.shell("cat /sys/devices/soc0/soc_id")=="206" and
            re.search(r'Revision\s*:\s*000b\b',p.shell("grep Revision /proc/cpuinfo")),"wrong board")
    binary=W/"recovery-screen"
    tmp="/tmp/ctc-screen-"+filehash(binary)[:12]
    p.shell("mkdir -p "+tmp+" && chmod 700 "+tmp)
    app=tmp+"/readscreen"
    p.raw("push",str(binary),app)
    require(p.sha(app)==filehash(binary),"USB mismatch")
    print(p.shell("chmod 700 "+app+" && "+app+" --info"))
    remote=tmp+"/screen.png"
    p.shell(app+" > "+remote)
    out=ROOT/"logs"/(name+".png")
    p.raw("pull",remote,str(out))
    require(p.sha(remote)==filehash(out),"capture hash")
    data=out.read_bytes()
    require(data.startswith(b'\x89PNG\r\n\x1a\n') and struct.unpack_from(">II",data,16)==(540,960),"picture")
    print(out,len(data))

if __name__=="__main__":capture(sys.argv[1])
