# SPDX-License-Identifier: Apache-2.0
"""Calculated synthetic colour bars only. Compare x86-64, ARM and known answers."""
from pathlib import Path
import sys, subprocess, struct, json, hashlib
from itertools import product
def cases():
    for w,h in [(540,960),(960,540)]:
        for fmt in range(1,6):
            hdr=struct.pack('<4I',w,h,fmt,0x8810000)
            q=[(0,0,0),(255,255,255),(255,0,0),(0,255,0),(0,0,255)]
            def pack(rgb):
                r,g,b=rgb
                if fmt==4:return struct.pack('<H',((r*31//255)<<11)|((g*63//255)<<5)|(b*31//255))
                return bytes((b,g,r,255) if fmt==5 else (r,g,b,0)[:3 if fmt==3 else 4])
            for colors in ([q[0]],[q[1]],q,q[2:3],q[3:4],q[4:5],[(16,16,16),(17,17,17),(192,192,192),(193,193,193)]):
                block=b''.join(map(pack,colors))
                n=w*h//len(colors)
                assert n*len(colors)==w*h
                vals=[]
                for r,g,b in colors:
                    if fmt==4:r,g,b=r*31//255*255//31,g*63//255*255//63,b*31//255*255//31
                    vals.append((r*77+g*150+b*29+128)>>8)
                expected=[w,h,fmt,min(vals),max(vals),sum(vals)//len(vals),sum(v>16 for v in vals)*n,sum(v>192 for v in vals)*n]
                yield hdr+block*n,0,('frame '+' '.join(map(str,expected))+'\n').encode()
            frame=hdr+pack(q[0])*w*h
            yield frame[:-1],5,b''
            yield frame+b'\0',6,b''
    for n in (0,3,15):yield b'\0'*n,2,b''
    for w,h in [(0,0),(540,540),(960,960),(0xffffffff,960),(1,1)]:
        yield struct.pack('<4I',w,h,1,0),3,b''
    for fmt in (0,6,0xffffffff):yield struct.pack('<4I',540,960,fmt,0),4,b''
def check(artifacts):
    pairs=[[artifacts/'frame-host'],['qemu-arm-static',artifacts/'frame-arm']]
    h=hashlib.sha256()
    good=bad=0
    for data,rc,out in cases():
        for cmd in pairs:
            x=subprocess.run(cmd,input=data,capture_output=True,timeout=4)
            if (x.returncode,x.stdout,x.stderr)!=(rc,out,b''):
                raise ValueError((good,bad,rc,x.returncode,x.stdout[:100],out))
        if rc:bad+=1
        else:good+=1
        h.update(bytes([rc])+out)
    if (good,bad)!=(70,31):raise ValueError('cases')
    return dict(valid_per_runner=good,rejected_per_runner=bad,runners=['host','qemu-arm-static'],runs=len(pairs)*(good+bad),
       results_sha256=h.hexdigest(),input='synthetic pixel values and malformed headers only')
if __name__=='__main__':print(json.dumps(check(Path(sys.argv[1])),indent=2))
