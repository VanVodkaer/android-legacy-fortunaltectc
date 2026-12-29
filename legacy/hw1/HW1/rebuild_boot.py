"""Offline self-check. Inputs: directory with R11.2 packages, optional zImage.
Runs only the pinned, statically linked upstream ARM32 MagiskBoot under QEMU.
No phone access. No kernel, fstab or device tree modifications by MagiskBoot.
"""
from bootimage import read_image,parse_newc,unpack_ramdisk,sha256,pad,android_id,HDR,FOOT,require,BOOT
from pathlib import Path
import sys,os,subprocess,tempfile,gzip,zipfile,lzma,hashlib
release=Path(sys.argv[1]).resolve()
packages=release/'Packages' if (release/'Packages').exists() else release
apks=release/'Apps' if (release/'Apps').exists() else release
app=apks/'Magisk-v31.1.apk'
require(sha256(app.read_bytes())=='89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7','official v31.1 required')
def load(name):
    with zipfile.ZipFile(packages/('SM-G5309W-R11.2-BOOT-ONLY-'+name+'.zip')) as z:return z.read('boot.img')
def pack(header,parts):
    h=list(header)
    h[1]=len(parts[0]);h[3]=len(parts[1]);h[13]=android_id(parts)
    img=pad(HDR.pack(*h))+b''.join(map(pad,parts))+FOOT
    require(len(img)<=BOOT and read_image(img)[1]==parts,"size or header")
    return img
plain=load('NoRoot')
ref=load('Magisk311')
require(sha256(plain)=='c4975c6884d3c8ac70883fd6724698bfed357f81a4a08b33150401862fb1e9f2' and
        sha256(ref)=='0fff5baefe8059d465075182f20b183ea56e750dbbbb415f0d3197a8ce599580',"reference version")
h,parts,cmd,tail=read_image(plain)
require(pack(h,parts)==plain,'original roundtrip')
require(cmd==read_image(ref)[2] and parts[3]==read_image(ref)[1][3] and tail==FOOT,'original layout')
testing=len(sys.argv)>2
if testing:
    parts[0]=Path(sys.argv[2]).read_bytes()
    plain=pack(h,parts)
    print("New kernel",sha256(parts[0]))
with tempfile.TemporaryDirectory() as directory:
    t=Path(directory)
    env=dict(os.environ,KEEPVERITY="true",KEEPFORCEENCRYPT="true",PATCHVBMETAFLAG="false",LEGACYSAR="false")
    def mb(*cmd):
        subprocess.run(["qemu-arm-static","./magiskboot",*cmd],check=True,cwd=directory,env=env)
    with zipfile.ZipFile(app) as z:
        for n in ('magiskboot','magiskinit','magisk','init-ld'):
            (t/n).write_bytes(z.read("lib/armeabi-v7a/lib"+n+".so"))
    (t/"magiskboot").chmod(0o700)
    for n in ('ramdisk.cpio','ramdisk.cpio.orig'):(t/n).write_bytes(unpack_ramdisk(parts[1]))
    mb('cpio','ramdisk.cpio','test')
    for n in ('magisk','init-ld'):mb('compress=xz',n,n+'.xz')
    (t/"config").write_text("KEEPVERITY=true\nKEEPFORCEENCRYPT=true\nRECOVERYMODE=false\nVENDORBOOT=false\nPREINITDEVICE=userdata\nSHA1="+hashlib.sha1(plain).hexdigest()+"\n")
    mb("cpio","ramdisk.cpio","add 0750 init magiskinit","mkdir 0750 overlay.d","mkdir 0750 overlay.d/sbin",
       "add 0644 overlay.d/sbin/magisk.xz magisk.xz","add 0644 overlay.d/sbin/init-ld.xz init-ld.xz",
       "patch"," backup ramdisk.cpio.orig","mkdir 000 .backup","add 000 .backup/.magisk config")
    new=(t/"ramdisk.cpio").read_bytes()
    if not testing:
        require(unpack_ramdisk(read_image(ref)[1][1])==new,'unpacked ramdisk mismatch')
        print('PASS uncompressed root ramdisk, manager payload and header inputs')
    mb("cpio","ramdisk.cpio","restore")
    def contents(cpio):return {e.name:(e.fields[1:4],e.data) for e in parse_newc(cpio)}
    require(contents((t/"ramdisk.cpio").read_bytes())==contents(unpack_ramdisk(parts[1])),'restore')
    packed=gzip.compress(new,compresslevel=9,mtime=0)
    # RFC 1952. Python 3.11/3.12 pass through zlib's OS byte. 3.13+
    # always use OS 255 (unknown). Match the original cross-platform header.
    parts[1]=packed[:9]+b'\xff'+packed[10:]
    rebuilt=pack(h,parts)
    print("PASS restored original ramdisk. Root image SHA-256",sha256(rebuilt))
    if testing:
        with open("new-plain.img","xb") as f:f.write(plain)
        with open("new-with-manager.img","xb") as f:f.write(rebuilt)
        print("New images are unverified and not included in a ZIP.")
    elif rebuilt==ref:print('PASS bit-identical boot image')
    else:print("Same uncompressed data. gzip implementation differs.")
