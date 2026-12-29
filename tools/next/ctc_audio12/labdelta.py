"""Verify the small board patch in a streaming pass. No real partitions, device or temporary images."""
from pathlib import Path
import hashlib,gzip,tarfile,struct,sys,os
HOME=Path(os.environ.get('CTC_INPUT_ROOT', Path(__file__).resolve().parents[3]))/'SM-G5309W-Lab'
R2=HOME/'Android12L-ARM32-R2/SM-G5309W-Rev11-Android12L-ARM32-R2-lab.tar.gz'
R3=HOME/'Android12L-ARM32-R3/BoardOnly/image.delta.gz'
LAB=Path(__file__).resolve().with_name('isolated.delta.gz')
SIZE=1468006400
STEP=1048576
R2_ARCHIVE='c53818562467a454dd8a0ffef3a366ae784d189c11b01960b0d95e25a7044553'
R2_HASH='c5104e5ca6e2cec9a8186483a0b377df04778d5978b2dd78370da3298e12b4dd'
P3='220a08f8e4c71aa5e809f62f8c90a1eedb2c9414b42db43d8156b3f6e0ddcc1a'
R3_HASH='6e5cc77779ac1d768e9d6b921bee1b9ded8ebbc606ad390f73e0aea1a477954e'
ISOLATED='6afb25868eafe5f9934d15008a52bbdaccc1b3895673b845268c72ad42a8e037'
def need(b,msg):
    if not b:raise ValueError(msg)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def blocks(raw):
    need(raw.startswith(b'CTCVM001') and len(raw)%4100==8,'delta format')
    last=-1
    groups={}
    for i in range(8,len(raw),4100):
        n=struct.unpack_from('<I',raw,i)[0]
        need(last<n<SIZE//4096,'block order')
        groups.setdefault(n*4096//STEP,[]).append((n*4096%STEP,raw[i+4:i+4100]))
        last=n
    return groups
def patch(buf,changes):
    if not changes:return buf
    v=bytearray(buf)
    for start,data in changes:v[start:start+4096]=data
    return bytes(v)
def stream(inputdisk=None,sink=None):
    need(R2.is_file() and sha(R2)==R2_ARCHIVE and sha(R3)==P3,'base')
    p3=blocks(gzip.decompress(R3.read_bytes()))
    if inputdisk:
        need(inputdisk.is_file() and not inputdisk.is_symlink() and inputdisk.stat().st_size==SIZE,'lab file')
        fp=inputdisk.open('rb')
        delta=bytearray(b'CTCVM001')
    else:
        need(LAB.stat().st_size<4*STEP,'lab delta')
        lab=blocks(gzip.decompress(LAB.read_bytes()))
    hashes=[hashlib.sha256() for _ in range(3)]
    with tarfile.open(R2,'r|gz',bufsize=STEP) as t:
        im=next(m for m in t if m.name=='demo/system.ext4')
        need(im.isreg() and im.size==SIZE,'lab R2 member')
        with t.extractfile(im) as parent:
            for i in range(SIZE//STEP):
                v=parent.read(STEP)
                need(len(v)==STEP,'R2 chunk')
                hashes[0].update(v)
                v=patch(v,p3.get(i))
                hashes[1].update(v)
                if inputdisk:
                    target=fp.read(STEP)
                    if target!=v:
                        for n in range(0,STEP,4096):
                            if v[n:n+4096]!=target[n:n+4096]:
                                delta.extend(struct.pack('<I',(i*STEP+n)//4096))
                                delta.extend(target[n:n+4096])
                        need(len(delta)<32*STEP,'unexpected edits')
                else:
                    target=patch(v,lab.get(i))
                hashes[2].update(target)
                if sink:sink.write(target)
    need([h.hexdigest() for h in hashes]==[R2_HASH,R3_HASH,ISOLATED],'board inputs')
    if inputdisk:
        fp.close()
        raw=gzip.compress(delta,compresslevel=9,mtime=0)
        need(len(raw)<4*STEP,'size')
        with LAB.open('xb') as out:out.write(raw)
        print('Changes',(len(delta)-8)//4100,'blocks',len(raw),'bytes')
    print('PASS R2 to R3 to isolated test input. No device used.')
if __name__=='__main__':
    need(len(sys.argv)==1,'verification only')
    stream()
