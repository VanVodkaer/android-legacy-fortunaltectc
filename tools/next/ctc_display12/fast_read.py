# SPDX-License-Identifier: Apache-2.0
"""Preview only the fixed integer log in one unmounted, disposable ext4 file.
The authoritative result is from a second read with journal recovery in RAM.
This reader performs no writes and supports only the known test image geometry.
"""
import struct
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from read_panel import decode
def check(v):
    if not v:raise ValueError('not the complete known report')
def u32(x,n):return struct.unpack_from('<I',x,n)[0]
def u16(x,n):return struct.unpack_from('<H',x,n)[0]
def preview(block,ref):
    cache={}
    def one(i):
        check(type(i) is int and 0<=i<393216 and len(cache)<52)
        if i not in cache:cache[i]=block(i)
        check(len(cache[i])==4096)
        return cache[i]
    sb=one(0)[1024:2048]
    check(len(ref)==4096 and ref[1024+104:1024+136]==sb[104:136])
    check(sb[120:136]==b'ctc12data'+b'\0'*7 and u16(sb,56)==0xef53)
    check([u32(sb,i) for i in (0,4,20,24,32,40)]==[98304,393216,0,2,32768,8192])
    check(u16(sb,88)==256 and (u32(sb,96)&~4)==578 and u16(sb,254)==0)
    table=one(1)
    def inode(n):
        check(2<=n<=98304)
        group,index=divmod(n-1,8192)
        pos=u32(table,group*32+8)
        check(2<=pos and pos+512<=393216)
        row,entry=divmod(index,16)
        node=one(pos+row)[entry*256:entry*256+256]
        check(u32(node,20)==0 and u16(node,26)>0 and u32(node,108)==0)
        check(u32(node,32)&0x80000 and u16(node,40)==0xf30a and u16(node,46)==0)
        check(1<=u16(node,42)<=4 and 0<u32(node,4)<=65536)
        return node
    def content(node):
        size=u32(node,4)
        raw=b''
        for j in range(u16(node,42)):
            off,count,hi,lo=struct.unpack_from('<IHHI',node,52+12*j)
            check(hi==0 and lo>=2 and 0<count<=16 and off*4096==len(raw))
            for k in range(count):
                if len(raw)>=size:break
                raw+=one(lo+k)
            if len(raw)>=size:break
        check(len(raw)>=size)
        return raw[:size]
    target=inode(2)
    for name,kind in [(b'local',2),(b'tmp',2),(b'ctc-screen-e1.txt',1)]:
        check(u16(target,0)&0xf000==0x4000)
        buf=content(target)
        off=0
        keys=[]
        while off<len(buf):
            num,step,n,type_=struct.unpack_from('<IHBB',buf,off)
            check(step>=8+n and step%4==0 and off+step<=len(buf) and off%4096+step<=4096)
            if num and buf[off+8:off+8+n]==name and type_==kind:keys.append(num)
            off+=step
        check(len(keys)==1)
        target=inode(keys[0])
    check(u16(target,0)==0o100600 and u16(target,26)==1 and u16(target,2)==2000 and u16(target,24)==2000)
    check(u16(target,120)==u16(target,122)==0)
    r=decode(content(target))
    check(r['count'] and r['records'][0][0]=='start')
    return r,len(cache)
