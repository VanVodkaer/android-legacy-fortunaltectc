"""Interpret the Android RGBA software framebuffer shown via virtio XRGB and QMP."""
import struct,re,zlib,sys
from pathlib import Path
def pixels(data):
    m=re.match(rb'P6\s+(\d+)\s+(\d+)\s+255\s',data)
    if not m:raise ValueError('Invalid RGB header')
    w,h=map(int,m.groups())
    if not(0<w<=1920 and 0<h<=1920 and len(data)-m.end()==3*w*h):raise ValueError('Frame size')
    return w,h,memoryview(data)[m.end():]
def keys_painted(data):
    # The isolated test field is white. Two dark key rows should have
    # contrasting bright glyphs; a bottom inset alone can precede the IME.
    w,h,p=pixels(data)
    if (w,h)!=(544,960):return False
    def strip(y):
        return b''.join(p[3*(w*row+30)+2:3*(w*row+512)+2:3].tobytes()
                        for row in range(y-6,y+6))
    if sum(q>193 for q in strip(248))<4800:return False
    for y in (648,718):
        r=strip(y)
        if sum(q>193 for q in r)<230 or sum(q<103 for q in r)<3700:return False
    return True
def blank_field(data):
    # Only recognize the empty light text field of our disposable test app.
    w,h,p=pixels(data)
    if (w,h)!=(544,960):return False
    def shade(x,y):
        return tuple(p[3*(w*y+x):3*(w*y+x)+3])
    return all(max(shade(x,y))<60 for x,y in ((20,220),(20,325),(411,382))) and all(
        min(shade(x,y))>215 for x,y in ((81,244),(350,242),(472,278)))
def png(data):
    w,h,p=pixels(data)
    # fbdev advertises XRGB to QEMU while this Android gralloc writes RGBA.
    # QMP's first and third colour channels therefore arrive in BGR order.
    if (w,h)==(544,960):
        rgb=bytearray(p)
        rgb[0::3],rgb[2::3]=p[2::3].tobytes(),p[0::3].tobytes()
        p=memoryview(rgb)
    def block(key,payload):
        obj=key+payload
        return struct.pack('>I',len(payload))+obj+struct.pack('>I',zlib.crc32(obj))
    raw=b''.join(b'\x00'+p[i:i+w*3].tobytes() for i in range(0,len(p),3*w))
    return b'\x89PNG\r\n\x1a\n'+block(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+block(b'IDAT',zlib.compress(raw,2))+block(b'IEND',b'')
def compact_frame(frame,a,b):
    """Draw the local 544x960 RGB transport at a fractional scale, without Tk block zoom."""
    if (a,b) not in ((9,10),(4,5),(3,4),(2,3),(3,5),(1,2)):
        raise ValueError('scale')
    w=544;h=960
    limit=(3*w+1)*h
    if frame[37:41]!=b'IDAT' or struct.unpack_from('>II',frame,16)!=(w,h):
        raise ValueError('transport')
    dec=zlib.decompressobj()
    raw=dec.decompress(frame[41:-16],limit+1)
    if len(raw)!=limit or not dec.eof or any(raw[::3*w+1]):raise ValueError('row layout')
    W=(w*a+b-1)//b; H=(h*a+b-1)//b
    # One gather for each component and phase. Sampling once per destination
    # pixel avoids magnifying blocks of 9 pixels on 1080p laptop screens.
    lines=b''.join(raw[min(h-1,((2*y+1)*b)//(2*a))*(w*3+1)+1:(min(h-1,((2*y+1)*b)//(2*a))+1)*(w*3+1)]
                   for y in range(H))
    result=bytearray(W*3*H)
    paths=[]
    for k in range(a):
        count=(W-1-k)//a+1
        first=min((2*k+1)*b//(2*a),w-1)
        valid=min(count,(w-1-first)//b+1)
        paths.append((k*3,first*3,valid,count))
    for y in range(H):
        old=y*w*3;new=y*W*3
        for col,src,valid,count in paths:
            for c in range(3):
                offset=old+src+c
                dest=new+col+c
                result[dest:dest+3*a*valid:3*a]=lines[offset:offset+3*b*valid:3*b]
                if count>valid:result[dest+3*a*valid]=lines[old+3*(w-1)+c]
    return ('P6\n%d %d\n255\n'%(W,H)).encode()+result
if __name__=='__main__':
    f=Path(sys.argv[1])
    with f.with_suffix('.png').open('xb') as out:out.write(png(f.read_bytes()))
