"""Integrate the release-signed Magisk manager's ARM payload in this ROM.
Runs the upstream ramdisk section on the authorized Android device. No block
device access, no image kernel or device-tree edits, no ADB privilege changes.
"""
from phone11 import getimage,p,s,hw,D,ROOT,stamp
from bootimage import *
import zipfile,secrets,lzma,os,json,re,hashlib,sys

def build(current,version='31.1'):
    require(version in ('31.1',),'unsupported input')
    apk=ROOT/'downloads'/('Magisk-v'+version+'.apk')
    require(sha256(apk.read_bytes())=='89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7','official release APK digest')
    z=zipfile.ZipFile(apk)
    stock=getimage("plain-"+current)
    h,parts,cmd,tail=read_image(stock)
    cpio=unpack_ramdisk(parts[1])
    files={e.name:e for e in parse_newc(cpio)}
    require("init" in files and "init.android" not in files and "fstab.qcom" in files,"plain ROM init only")
    require(p.raw("get-state")=="device" and s("getprop sys.boot_completed")=="1" and s("getprop ro.ctc.board")=="G5309W-R11-AOI1","normal Android")
    hw()
    require(s("id -u")=="2000","use ordinary ADB shell")
    app=s("pm path com.topjohnwu.magisk").splitlines()[0].removeprefix("package:")
    require(app.startswith("/data/app/") and app.endswith("/base.apk"),"official manager must be installed")
    require(s("sha256sum '"+app+"'").split()[0]==sha256(apk.read_bytes()),"installed manager digest")
    label=current+"-m"+version.replace('.','')
    out=D/'magisk'/label
    out.mkdir(exist_ok=True)
    payload={name:z.read('lib/armeabi-v7a/lib'+name+'.so') for name in ('magiskboot','magisk','init-ld','magiskinit')}
    require(all(a[:5]==b"\x7fELF\x01" and a[18:20]==b"\x28\0" for a in payload.values()),"32-bit ARM release")
    patch=z.read("assets/boot_patch.sh").decode()
    a=patch.index('ui_print "- Patching ramdisk"')
    b=patch.index('rm -f ramdisk.cpio.orig',a)
    section=patch[a:b]
    require('backup ramdisk.cpio.orig' in section and 'magiskboot cpio' in section and
            '/dev/block' not in section and 'kernel' not in section,'ramdisk section')
    bootid=hashlib.sha1(stock).hexdigest()
    job="""#!/system/bin/sh
set -eu
export KEEPVERITY=true KEEPFORCEENCRYPT=true RECOVERYMODE=false VENDORBOOT=false
export PATCHVBMETAFLAG=false LEGACYSAR=false
BOOTMODE=true
PREINITDEVICE=''
RAMDISK=ramdisk.cpio
SKIP_BACKUP=''
ui_print(){ echo "$@"; }
abort(){ echo "$@"; exit 20; }
cp ramdisk.cpio.orig ramdisk.cpio
./magiskboot cpio ramdisk.cpio test
SHA1="""+bootid+"\n"+section+"""
set +e
./magiskboot cpio ramdisk.cpio test
n=$?
set -e
[ "$n" -eq 1 ]
cp ramdisk.cpio restore.cpio
./magiskboot cpio restore.cpio restore
./magiskboot cpio restore.cpio test
echo CTC_RAMDISK_OK
"""
    src={**payload,'ramdisk.cpio.orig':cpio,'patch-ramdisk.sh':job.encode()}
    temp='/data/local/tmp/ctc11b-'+secrets.token_hex(6)
    require(re.fullmatch('/data/local/tmp/ctc11b-[a-f0-9]{12}',temp),'temporary path')
    s("mkdir -m 700 "+temp)
    result={}
    try:
        for n,v in src.items():
            (out/n).write_bytes(v)
            p.raw("push",str(out/n),temp+"/"+n)
            require(s("sha256sum "+temp+"/"+n).split()[0]==sha256(v),"ADB transfer "+n)
        report=s("cd "+temp+" && chmod 700 magisk magiskboot && /system/bin/sh ./patch-ramdisk.sh 2>&1",120)
        require(report.endswith("CTC_RAMDISK_OK"),"patch failed")
        (out/"patch.log").write_text(report+"\n")
        for n in ("ramdisk.cpio","restore.cpio","config"):
            p.raw("pull",temp+"/"+n,str(out/n))
            result[n]=(out/n).read_bytes()
            require(s("sha256sum "+temp+"/"+n).split()[0]==sha256(result[n]),"pull "+n)
    finally:
        names=list(src)+['ramdisk.cpio','restore.cpio','config','magisk.xz','init-ld.xz']
        s("cd "+temp+" && rm -f "+" ".join(names)+" && cd / && rmdir "+temp)
    restored={e.name:e for e in parse_newc(result['restore.cpio'])}
    def eq(a,b):return a.data==b.data and a.fields[1:4]==b.fields[1:4]
    require(set(restored)==set(files) and all(eq(e,restored[k]) for k,e in files.items()),"manager restore round trip")
    new={e.name:e for e in parse_newc(result["ramdisk.cpio"])}
    require(new["init"].data==payload["magiskinit"],"official Magisk init")
    require(all(k=="init" or (k in new and eq(v,new[k])) for k,v in files.items()),"ROM ramdisk changed")
    for n in ('magisk','init-ld'):
        require(lzma.decompress(new["overlay.d/sbin/"+n+".xz"].data)==payload[n],"official "+n)
    cfg=dict(line.split('=',1) for line in new[".backup/.magisk"].data.decode().splitlines())
    for key,value in dict(KEEPVERITY="true",KEEPFORCEENCRYPT="true",RECOVERYMODE="false",VENDORBOOT="false",SHA1=bootid).items():
        require(cfg.get(key)==value,key)
    require(set(cfg)<=set(("KEEPVERITY","KEEPFORCEENCRYPT","RECOVERYMODE","VENDORBOOT","SHA1","PREINITDEVICE")),"unexpected flags")
    require(cfg.get('PREINITDEVICE','') in ('','userdata','cache','persist','metadata','mmcblk0p25','mmcblk0p27'),'unrecognized preinit target')
    ram=gzip.compress(result["ramdisk.cpio"],compresslevel=9,mtime=0)
    parts[1]=ram
    hh=list(h);hh[3]=len(ram);hh[13]=android_id(parts)
    b=pad(HDR.pack(*hh))+b"".join(map(pad,parts))+tail
    require(len(b)<BOOT and read_image(b)[1:]==(parts,cmd,tail),"CTC repack")
    name="root-"+label
    path=D/(name+'.img')
    require(not path.exists() or b==path.read_bytes(),"use new label")
    path.write_bytes(b)
    require(getimage(name)==b and read_image(stock)[1][0]==parts[0],"original kernel and DT")
    proof=dict(utc=stamp(),apk=sha256(apk.read_bytes()),boot_before=sha256(stock),boot=sha256(b),length=len(b),config=cfg,
               kernel=sha256(parts[0]),dt=sha256(parts[3]),restore=True,ramdisk_only=True)
    (ROOT/'logs'/("verified-"+label+".json")).write_text(json.dumps(proof,indent=2)+"\n")
    print(name,len(b),sha256(b),"restore PASS pre-init",cfg.get("PREINITDEVICE","default"))
if __name__=="__main__":build(*sys.argv[1:])
