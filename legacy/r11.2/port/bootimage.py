"""Legacy Android v0 boot images, newc ramdisks and a rev11-only QCDT.

No device access. Refuse the wrong hardware ID or any image exceeding the
measured partition. Keep all original ramdisk metadata and hardlinks.
"""
from pathlib import Path
from dataclasses import dataclass
import gzip,hashlib,io,lzma,struct,tarfile

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"output"
W=ROOT/"work"
PAGE=2048
BOOT=13312*1024
RECOVERY=15360*1024
SYSTEM=1433600*1024
HDR=struct.Struct("<8s10I16s512s32s1024s")
FOOT=b"SEANDROIDENFORCE"
TWRP=ROOT/"downloads"/"twrp-3.7.0_9-0-fortuna3g.img"
TWRP_HASH="2910795e18790e26198d2325a5fb5cd6f39ccb05d1fb950d3deeb0dba2495419"
DTB=W/"kernel/msm8916-sec-fortunactc-r11.dtb"

def require(test,msg):
    if not test: raise ValueError(msg)

def align(n,a=PAGE):return (n+a-1)//a*a
def pad(b,a=PAGE):return b.ljust(align(len(b),a),b"\0")
def sha256(b):return hashlib.sha256(b).hexdigest()
def android_id(parts):
    h=hashlib.sha1()
    for i,p in enumerate(parts):
        if i==3 and not p: break
        h.update(p)
        h.update(struct.pack("<I",len(p)))
    return h.digest()

@dataclass
class Entry:
    fields:list
    name:str
    data:bytes

def parse_newc(b):
    p=0
    entries=[]
    while True:
        require(b[p:p+6]==b'070701',f"newc magic at {p}")
        fields=[int(b[p+6+8*i:p+14+8*i],16) for i in range(13)]
        start=p+110
        require(1<=fields[11]<=4096 and b[start+fields[11]-1]==0,"newc name")
        name=b[start:start+fields[11]-1].decode()
        require(not name.startswith("/") and ".." not in Path(name).parts, "newc path")
        off=align(start+fields[11],4)
        end=off+fields[6]
        require(end<=len(b),"truncated ramdisk")
        entries.append(Entry(fields,name,b[off:end]))
        p=align(end,4)
        if name=="TRAILER!!!":break
    require(not any(b[p:]),"unexpected additional ramdisk")
    return entries

def emit_newc(entries):
    b=bytearray()
    for e in entries:
        fields=e.fields.copy()
        name=e.name.encode()+b"\0"
        fields[6]=len(e.data)
        fields[11]=len(name)
        b.extend(pad(b'070701'+(''.join(f'{v:08x}' for v in fields)).encode()+name,4))
        b.extend(pad(e.data,4))
    return pad(bytes(b),256)

def unpack_ramdisk(r):
    if r.startswith(b"\x1f\x8b"):return gzip.decompress(r)
    if r.startswith(b"070701"):return r
    if r.startswith(b"\x5d\x00"):return lzma.decompress(r,format=lzma.FORMAT_ALONE)
    raise ValueError("unknown ramdisk format "+r[:12].hex())

def read_image(data):
    h=HDR.unpack_from(data)
    require(h[0]==b'ANDROID!' and h[8]==PAGE,"unexpected header")
    offset=PAGE
    parts=[]
    for size in (h[1],h[3],h[5],h[9]):
        require(offset+size<=len(data),"image section exceeds file")
        parts.append(data[offset:offset+size])
        offset+=align(size)
    require(h[13][:20]==android_id(parts),"legacy boot id mismatch")
    require(parts[0][36:40]==bytes.fromhex("18286f01"),"missing ARM zImage magic")
    require(not parts[2] and parts[3][:4]==b'QCDT',"expected separate Qualcomm device tree")
    cmd=(h[12]+h[14]).split(b"\0",1)[0].decode()
    return h,parts,cmd,data[offset:]

def qcdt(blob):
    require(struct.unpack_from(">I",blob)[0]==0xd00dfeed and
            struct.unpack_from(">I",blob,4)[0]==len(blob),"FDT length or magic")
    require(b"Samsung FORTUNA PROJECT Rev11\0" in blob,"not the expected revision")
    require(b"low-is-dual\0" in blob and b"zinitix,bt541_ts_device\0" in blob,"CTC hardware nodes")
    body=pad(blob)
    return pad(struct.pack("<4s8I",b"QCDT",2,1,206,0xCE08FF01,11,0,PAGE,len(body)))+body

def make_image(ramdisk,cmdline,limit,version=0,*,compat=False,ctctree=False):
    kdir=W/("ctctrial" if compat=="trial" else "ctc11" if compat=="r11" else "compat" if compat else "kernel")
    if compat=="r11" and limit==RECOVERY:
        kdir=W/"ctcrecovery"
        require(kdir.joinpath("zImage").read_bytes()!=(W/"ctc11/zImage").read_bytes(),"dedicated recovery kernel")
    kernel=(kdir/"zImage").read_bytes()
    dt=qcdt(((W/"compat/ctc-rev11.dtb") if compat or ctctree else DTB).read_bytes())
    require(b'CONFIG_MACH_FORTUNA_CTC=y\n' in (kdir/"config").read_bytes(),"kernel variant")
    parts=(kernel,ramdisk,b"",dt)
    cmd=cmdline.encode()
    require(len(cmd)<512 and b"\0" not in cmd,"cmdline")
    h=HDR.pack(b"ANDROID!",len(kernel),0x80008000,len(ramdisk),0x82000000,
               0,0x80f00000,0x81e00000,PAGE,len(dt),version,b"",cmd,android_id(parts),b"")
    result=pad(h)+b"".join(map(pad,parts))+FOOT
    require(len(result)<=limit,"image too large")
    parsed=read_image(result)
    require(parsed[1]==list(parts) and parsed[2]==cmdline and parsed[3]==FOOT,"bad boot rebuild")
    return result

def recovery():
    base=TWRP.read_bytes()
    require(sha256(base)==TWRP_HASH,"wrong source TWRP")
    h,parts,cmdline,tail=read_image(base)
    raw=unpack_ramdisk(parts[1])
    entries=parse_newc(raw)
    require(emit_newc(entries)==raw,"newc round trip")
    names={e.name:e for e in entries}
    p=names["default.prop"]
    p.data=p.data.replace(b"ro.product.model=fortuna3g",b"ro.product.model=SM-G5309W")
    p.data=p.data.replace(b"fortuna3g",b"fortunaltectc")
    p.data+=b"\nro.ctc.recovery=rev11\n"
    require(b"ro.product.device=fortunaltectc\n" in p.data,"model")
    fs=names["etc/recovery.fstab"]
    # Limit the UI to relevant partitions. Do not expose the two modem
    # partitions or HIDDEN for formatting. Keep EFS available for backup.
    fs.data=b"\n".join(l for l in fs.data.splitlines() if not l.startswith((b"/modem",b"/mdm",b"/preload")))+b"\n"
    for n in (b"system",b"boot",b"recovery",b"cache",b"userdata",b"efs"):
        require(b"/dev/block/bootdevice/by-name/"+n in fs.data, f"missing {n!r}")
    fs.data=fs.data.replace(b"/by-name/efs\n",b"/by-name/efs\tflags=backup=1;wipeingui=0;canbewiped=0\n")
    rc=names["init.recovery.service.rc"]
    require(rc.data.count(b"service recovery /sbin/recovery\n")==1,"recovery service")
    rc.data=rc.data.replace(b"service recovery /sbin/recovery\n",b"service recovery /sbin/ctc-start\n")
    start=(W/"ctc-start").read_bytes()
    require(start[:6]==b"\x7fELF\x01\x01" and start[18:20]==b"\x28\x00" and
            b"/dev/graphics/fb0\0" in start and b"/sbin/recovery\0" in start,"ARM panel starter")
    require("sbin/ctc-start" not in names and names["sbin/sh"].data==b"/sbin/busybox","shell layout")
    fields=names["sbin/recovery"].fields.copy()
    require(fields[4]==1 and fields[1]&0o111,"recovery service mode")
    fields[0]=max(e.fields[0] for e in entries)+1
    entries.insert(-1,Entry(fields,"sbin/ctc-start",start))
    for item,template in [("twres/languages/zh_CN.xml","twres/languages/en.xml"),
                          ("twres/fonts/DroidSansFallback.ttf","twres/fonts/RobotoCondensed-Regular.ttf")]:
        require(item not in names,"language already present")
        fields=names[template].fields.copy()
        fields[0]=max(e.fields[0] for e in entries)+1
        require(fields[4]==1,"hard link for translation template")
        entries.insert(-1,Entry(fields,item,(W/"zh"/Path(item).name).read_bytes()))
    new=emit_newc(entries)
    require(len(parse_newc(new))==len(entries),"cpio count")
    img=make_image(gzip.compress(new,compresslevel=9,mtime=0),cmdline,RECOVERY,compat="r11")
    require(len(img)<=BOOT,"cannot safely test this recovery on boot")
    OUT.mkdir(exist_ok=True)
    # An Odin AP tar with exactly one member and a conventional md5sum tail.
    dest=OUT/"SM-G5309W-R11-TWRP-3.7.0-port-TEST.tar.md5"
    buf=io.BytesIO()
    info=tarfile.TarInfo("recovery.img")
    info.size=len(img)
    info.mtime=1767225600
    info.mode=0o644
    with tarfile.open(mode="w",fileobj=buf,format=tarfile.USTAR_FORMAT) as tar:
        tar.addfile(info,io.BytesIO(img))
    tarbytes=buf.getvalue()
    dest.write_bytes(tarbytes+(hashlib.md5(tarbytes).hexdigest()+"  "+dest.stem+"\n").encode())
    (W/"recovery.img").write_bytes(img)
    (W/"ctc11/dt.img").write_bytes(qcdt((W/"compat/ctc-rev11.dtb").read_bytes()))
    print(dest.name, "recovery.img", len(img), "remaining",RECOVERY-len(img),sha256(img))

if __name__=="__main__": recovery()
