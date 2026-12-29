"""Decode a full Android block OTA v4 to a raw image. No device I/O."""
import argparse, hashlib, os, pathlib, shutil, subprocess, zipfile
from bootimage import SYSTEM, ROOT, require, sha256

P=pathlib.Path
TOP=P(os.environ.get("TOP",P.home()/"g5309w"))
B=TOP/"build"
BASE=ROOT/"downloads/lineage-18.1-20220120-UNOFFICIAL-fortunalteub-V6stable.zip"
BASE_MD5="07c9069f250aa38d859018c7892ca046"
BS=4096

def digest(path,algo="sha256"):
    with open(path,'rb') as f:
        return hashlib.file_digest(f,algo).hexdigest()

def decode_zip(src,b):
    b.mkdir(parents=True,exist_ok=True)
    print("Input",src.name,src.stat().st_size,flush=True)
    if src==BASE:
        require(digest(src,"md5")==BASE_MD5,"AFH checksum mismatch")
    print("SHA256",digest(src),flush=True)
    with zipfile.ZipFile(src) as z:
        require(len(set(z.namelist()))==len(z.namelist()),"duplicate members")
        for member in ("boot.img","META-INF/com/google/android/updater-script","META-INF/com/android/metadata","system.transfer.list"):
            if member in z.namelist():
                (b/("base-"+P(member).name)).write_bytes(z.read(member))
        transfer=z.read("system.transfer.list").decode().strip().splitlines()
        require(transfer[0]=="4" and transfer[2:4]==["0","0"],"full v4 image required")
        new=[]
        stats=dict(erase=0,new=0,zero=0)
        occupied=bytearray(SYSTEM//BS)
        for ln in transfer[4:]:
            kind,regions=ln.split()
            require(kind in stats, "incremental/unknown op "+kind)
            v=list(map(int,regions.split(",")))
            require(v[0]+1==len(v) and v[0]%2==0,"range count")
            for start,end in zip(v[1::2],v[2::2]):
                require(0<=start<end<=len(occupied),"image exceeds physical partition")
                if kind!="erase":
                    require(not any(occupied[start:end]),"overlap")
                    occupied[start:end]=b"\x01"*(end-start)
                stats[kind]+=end-start
                if kind=="new":
                    new.append((start*BS,(end-start)*BS))
        print("4KiB blocks",stats,"target",len(occupied),flush=True)
        require(stats["new"]+stats["zero"]==int(transfer[1]),"total block count")
        srcimg=b/"source.img"
        with z.open('system.new.dat.br') as f,open(srcimg,"wb") as o:
            o.truncate(SYSTEM)
            import brotli
            decoder=brotli.Decompressor()
            chunk=b""
            for offset,amount in new:
                o.seek(offset)
                while amount:
                    if not chunk:
                        inp=f.read(65536)
                        require(bool(inp),"truncated Brotli stream")
                        chunk=decoder.process(inp)
                    n=min(amount,len(chunk))
                    o.write(chunk[:n])
                    chunk=chunk[n:]
                    amount-=n
            while inp:=f.read(65536):
                require(not decoder.process(inp),"trailing blocks")
            require(not chunk and decoder.is_finished(),"Brotli length mismatch")
        subprocess.run(["e2fsck","-fn",srcimg],check=True)
        print("Original ext4",digest(srcimg),flush=True)
        with open(srcimg,"rb") as f:
            f.seek(1024)
            sb=f.read(1024)
            require(sb[56:58]==b"\x53\xef","not ext4")
            sz=int.from_bytes(sb[4:8],"little")*(1024<<int.from_bytes(sb[24:28],"little"))
            print("File system",sz,flush=True)
            require(0<sz<=SYSTEM,"filesystem does not fit")
        require(z.testzip() is None,"source ZIP CRC")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--reference",action="store_true")
    args=p.parse_args()
    if args.reference:
        decode_zip(ROOT/"downloads/aex10.zip",TOP/"reference10")
    else:
        decode_zip(BASE,B)
