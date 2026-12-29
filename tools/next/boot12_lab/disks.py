"""Reconstruct R3 data files offline without mounting images or using ADB."""
from pathlib import Path
import io,os,hashlib,gzip,tempfile,shutil,subprocess as sp,struct,sys,json
def check(v,label):
    if not v:raise ValueError(label)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def env(k):return Path(os.environ[k])
W=env('L12')
D=env('LF13')
demo=env('A32')/'demo'
r3=env('B32')
base='c5104e5ca6e2cec9a8186483a0b377df04778d5978b2dd78370da3298e12b4dd'
gv2='4117ddce15330cd4f121250e1ccdb154de815fe498a0277e00e861ecdbcfc494'
g='e92517dbbe2108509ad0af83303c308f137bc48247932f601a5ba08f13a29fb5'
b='6e5cc77779ac1d768e9d6b921bee1b9ded8ebbc606ad390f73e0aea1a477954e'
def unpack(image,patch,pre,post,checksum):
    check(image.resolve()==image and image.is_file() and image.parent.name.startswith("tmp")
        and image.stat().st_nlink==1 and image.stat().st_size==1468006400 and sha(image)==pre,'parent')
    check(sha(patch)==checksum,'delta')
    buf=patch.read_bytes()
    if patch.name.endswith(".gz"):buf=gzip.decompress(buf)
    check(buf[:8]==b"CTCVM001" and (len(buf)-8)%4100==0,"delta format")
    last=-1
    with image.open('r+b') as f:
        for i in range(8,len(buf),4100):
            block=struct.unpack_from("<I",buf,i)[0]
            check(last<block<358400,"offset")
            f.seek(block*4096)
            check(f.write(buf[i+4:i+4100])==4096,"write")
            last=block
    check(sha(image)==post,"updated image")
def disks():
    source=demo/'system.ext4'
    check(sha(source)==base,'base R2')
    for which,expected,digest in [
        ('guest',g,'4cf16c3338fe35e2b60f3ce85b0efd85cdc35367f4448f46326ad78014de4d21'),
        ('board',b,'220a08f8e4c71aa5e809f62f8c90a1eedb2c9414b42db43d8156b3f6e0ddcc1a')]:
        target=D/('r3-'+which+'.ext4')
        if target.exists():
            check(sha(target)==expected,'existing')
            continue
        with tempfile.TemporaryDirectory(dir=W) as tmp:
            p=Path(tmp)/'system.ext4'
            shutil.copyfile(source,p)
            if which=='guest':
                unpack(p,demo/'virtual.delta',base,gv2,'080f11403466bfb9ebdfc0257537ef16a55d48ad5c2ff71eabf5093102ccdb00')
            unpack(p,r3/('disk-'+which+'-isolated02')/'image.delta.gz',gv2 if which=='guest' else base,expected,digest)
            sp.run(['e2fsck','-fn',p],stdout=sp.DEVNULL,check=True)
            with target.open('xb') as dst,p.open('rb') as src:shutil.copyfileobj(src,dst,4*1024**2)
            check(sha(target)==expected,'copy')
            print(target.name,expected,flush=True)
if __name__=='__main__':disks()
