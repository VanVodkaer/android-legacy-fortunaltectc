"""Compare the rev11 CWM memory reservations with the runtime configuration."""
from bootimage import *
from check_phone import Phone
from compare_board import nodes, numbers
import base64,json,re


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev


def cwm_tree():
    p=Phone(_ctc_serial())
    p.identified()
    require(p.shell('getprop ro.build.display.id')=='KTU84P.G5309WZNU1AOE2','CWM')
    def read(o,n):
        require(o%2048==0 and n<300000 and o+n<RECOVERY,"metadata only")
        s=p.shell(f'busybox dd if=/dev/block/mmcblk0p17 bs=2048 skip={o//PAGE} count={align(n)//PAGE} 2>/dev/null | busybox base64')
        return base64.b64decode("".join(s.split()),validate=True)[:n]
    h=HDR.unpack_from(read(0,PAGE))
    off=sum(align(i) for i in (PAGE,h[1],h[3],h[5]))
    table=read(off,PAGE)
    require(struct.unpack_from('<4sII',table)==(b'QCDT',2,44),'table')
    rows=[struct.unpack_from('<6I',table,12+24*i) for i in range(44)]
    r,=[r for r in rows if r[:4]==(206,0xce08ff01,11,0)]
    return nodes(read(off+r[4],r[5]))

def parts(data):
    ret={}
    for path,d in data.items():
        if not (path.startswith('/memory') or re.search(r'(smem@|memory-region|wdt$|qseecom@|tz-log@|mdss_fb_primary|imem@|^/chosen$)',path)):continue
        v={}
        for k,a in d.items():
            if k in ('linux,phandle','phandle','interrupts','qcom,msm-bus,vectors-KBps') or len(a)>200:continue
            v[k]=a.rstrip(b'\x00').decode('ascii').replace('\x00',' ') if a and a[0]!=0 and all(x==0 or 32<=x<127 for x in a) else ' '.join(hex(i) for i in numbers(a))
        ret[path]=v
    return ret
if __name__=="__main__":
    for name,m in [('cwm',cwm_tree()),('port',nodes(DTB.read_bytes()))]:
        (ROOT/('hardware/regions-'+name+'.json')).write_text(json.dumps(parts(m),indent=1))
