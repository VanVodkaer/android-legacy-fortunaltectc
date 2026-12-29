"""Build the SM-G5309W Rev11 personal test port. Never opens a device."""
from pathlib import Path
import hashlib,json,os,shutil,subprocess,re,struct
from bootimage import (ROOT,W,BOOT,SYSTEM,sha256,require,read_image,unpack_ramdisk,
                       parse_newc,make_image)
from unpack_system import TOP,B,digest
from raw_ext4 import Ext4
from ctc_vintf import PATH as PANEL_MANIFEST,panel_manifest
from abi_check import ElfCheck,V,S,RIL,SENSOR,NFC,LIBRARIES,VLIB

BASE_EXT4="766a05cb46d04002a27bc942ecdc3b2abb7c836027af9677796578faf12c7150"
DEVICE="fortunaltectc"
FP="samsung/ctc11/fortunaltectc:11/RQ3A.211001.001/R11:userdebug/test-keys"
OLD_FP=b"google/walleye/walleye:11/RP1A.201005.004.A1/6934943:user/release-keys"
PROPS=["/default.prop","/system/build.prop","/system/product/build.prop",
       "/system/system_ext/build.prop","/system/vendor/build.prop","/system/vendor/odm/etc/build.prop"]
RECOVERY_FILES=["/system/vendor/etc/init/vendor_flash_recovery.rc",
                "/system/vendor/bin/install-recovery.sh",
                "/system/vendor/recovery-from-boot.p","/system/vendor/etc/recovery-resource.dat"]
DOC=ROOT/"docs"
V14=TOP/"refs/vendor14/gprimeltectc/proprietary"

def md5(data):
    return hashlib.md5(data).hexdigest()

def setprop(s,key,val):
    pat=r"(?m)^"+re.escape(key)+r"=.*$"
    ln=key+"="+val
    s,n=re.subn(pat,ln,s)
    require(n<2,"duplicate "+key)
    return s if n else s.rstrip()+"\n"+ln+"\n"

def props(name,data):
    s=data.decode()
    s=s.replace("lineage_fortunalteub","ctc11").replace("fortunalteub",DEVICE).replace("SM-G530M","SM-G5309W")
    s=s.replace("eng.gabbox.20220120.172427","R11")
    s=re.sub(r"(?m)^(ro\..*?build\.fingerprint|ro\.bootimage\.build\.fingerprint)=.*$",r"\1="+FP,s)
    s=re.sub(r"(?m)^ro.adb.secure=.*$","ro.adb.secure=1",s)
    s=re.sub(r"(?m)^persist.sys.usb.config=.*$","persist.sys.usb.config=none",s)
    s=re.sub(r"(?m)^persist.service.(adb.enable|debuggable)=.*\n","",s)
    if name=="/system/build.prop":
        require("ro.build.version.security_patch=2021-12-05\n" in s and
                "ro.build.version.sdk=30\n" in s and "ro.build.version.release=11\n" in s,
                "unexpected base")
        s+="\n# SM-G5309W CTC Rev11 experimental port\n"
        for k,v in {
            "ro.build.display.id":"LineageOS 18.1  SM-G5309W CTC Rev11 TEST",
            "ro.build.fingerprint":FP,
            "ro.product.locale":"zh-CN",
            "ro.sf.lcd_density":"240",
            "ro.ctc.base":"18.1-20220120-V6",
            "ro.ctc.board":"G5309W-R11-AOI1",
            "ro.multisim.simslotcount":"2",
            "persist.radio.multisim.config":"dsds",
            "rild.libpath2":"/vendor/lib/libsec-ril-dsds.so",
            "ro.multisim.audio_follow_default_sim":"false",
            "ro.telephony.ril.config":"simactivation",
            "ro.nfc.fw_dl_on_boot":"false"}.items():
            s=setprop(s,k,v)
        for v in ("ro.config.low_ram=true","ro.config.zram.size=512","ro.config.zram.enabled=true",
                  "ro.adb.secure=1","rild.libpath=/vendor/lib/libsec-ril.so","ro.product.cpu.abi=armeabi-v7a"):
            require(v in s.splitlines(),v)
    require("fortunalteub" not in s and "SM-G530M" not in s and "ro.adb.secure=0" not in s,"foreign properties")
    return s.encode()

def clean_identity(data):
    """Remove foreign device identity constants from the common vendor init.

    Only two same-length, NUL-terminated .rodata strings may change. The
    security patch string is the existing base metadata, not a new patch.
    """
    require(md5(data)=="6929c9d6652df26b9017ef54360d12d6","unexpected init executable")
    sections=subprocess.check_output(["readelf","-SW",B/"ctc-init.before"],text=True)
    m=re.search(r"\.rodata\s+PROGBITS\s+[0-9a-f]+\s+([0-9a-f]+)\s+([0-9a-f]+)",sections)
    require(m,"missing .rodata")
    start,size=[int(n,16) for n in m.groups()]
    for old,new in ((OLD_FP,FP.encode()),(b"2020-10-05",b"2021-12-05")):
        require(len(old)==len(new) and data.count(old+b"\0")==1,"constant size or count")
        pos=data.index(old+b"\0")
        require(start<=pos<pos+len(new)<=start+size and data[pos-1]==0,".rodata location")
        data=data[:pos]+new+data[pos+len(old):]
    require(b"walleye" not in data and b"SM-G5309W\0" in data and b"fortunaltectc\0" in data,
            "missing real CTC branch")
    return data

def check_stock():
    for ln in (S/"SHA256SUMS").read_text(encoding="utf-8-sig").splitlines():
        if ln.strip():
            h,path=ln.split(maxsplit=1)
            require(digest(S/path.replace("\\","/"))==h,"changed stock file "+path)

def apply(im):
    im.replace(PANEL_MANIFEST,panel_manifest(im.read(PANEL_MANIFEST)))
    for name in RECOVERY_FILES:
        im.remove(name)
    for name in PROPS:
        im.replace(name,props(name,im.read(name)))
    data=im.read("/system/bin/init")
    (B/"ctc-init.before").write_bytes(data)
    im.replace("/system/bin/init",clean_identity(data))
    # Reuse identical files specified by the CTC maintainer, in the R tree.
    require(SENSOR.read_bytes()==(V14/"lib/hw/sensors.msm8916.so").read_bytes() and
            digest(SENSOR,"md5")=="fb5fbe6b832c242e18ab0a5cb53ad91c","CTC sensor HAL")
    camera=im.read(VLIB+"hw/camera.vendor.msm8916.so")
    require(camera==(V14/"lib/hw/camera.vendor.msm8916.so").read_bytes(),"camera HAL differs")
    acdb=sorted((V/"gprimeltezt/proprietary/etc").glob("*_cal.acdb"))
    require(len(acdb)==7,"audio database count")
    for p in acdb:
        require(p.read_bytes()==(V14/"etc"/p.name).read_bytes(),"ACDB mismatch")
        im.replace("/system/etc/"+p.name,p.read_bytes())
    require(digest(RIL/"libsec-ril.so","md5")=="dc359a4a1c39cd80b4b66fe8e0c91b79"
            and digest(RIL/"libsec-ril-dsds.so","md5")=="89bc1cbefeae3c1821cdacd56b989920","DSDS pair")
    for path,p in LIBRARIES.items():
        template=VLIB+"libsec-ril.so" if path.endswith("-dsds.so") else None
        im.replace(path,p.read_bytes(),template)
    # The original device node and NXP configuration are device specific.
    # Do not ship /vendor/firmware/libpn547_fw.so or request firmware flashing.
    require(b"/dev/pn547\0" in NFC.read_bytes(),"not the original NFC HAL")
    for n in ("libnfc-nxp.conf","libnfc-brcm.conf"):
        im.replace("/system/etc/"+n,(S/"etc"/n).read_bytes(),"/system/etc/libnfc-sec-hal.conf")
    im.remove("/system/etc/libnfc-sec-hal.conf")
    require(not im.exists("/system/vendor/firmware/libpn547_fw.so"),"unexpected firmware")
    # The static /system data file is a model template, not a live /persist dump.
    nv="etc/firmware/wlan/prima/WCNSS_qcom_wlan_nv.bin"
    require((S/nv).stat().st_size==len(im.read("/system/"+nv))==29816,"WLAN NV layout")
    im.replace("/system/"+nv,(S/nv).read_bytes())
    require(b"start vendor.ril-daemon2" in im.read("/system/vendor/bin/init.class_main.sh"),"SIM2 startup")
    rc=im.read("/system/vendor/etc/init/hw/init.qcom.rc")
    require(b"/dev/pn547" in rc and b"/vendor/lib/libsec-ril-dsds.so" in rc,"vendor services")
    return im.edits

def boot(im):
    original=(B/"base-boot.img").read_bytes()
    require(hashlib.sha1(original).hexdigest()=="f09bb715ca0c7928dce692a78af545eca57673f8","unexpected boot input")
    h,parts,cmd,tail=read_image(original)
    ramdisk=parts[1]
    es=parse_newc(unpack_ramdisk(ramdisk))
    fstab=next(x.data for x in es if x.name=="fstab.qcom")
    require(fstab==im.read("/system/vendor/etc/fstab.qcom"),"fstab mismatch")
    required={"system","userdata","cache","persist","boot","recovery","fota","modem","apnhlos","efs"}
    require(set(re.findall(r"by-name/(\w+)",fstab.decode()))==required,"unexpected partitions")
    require("androidboot.bootdevice=7824900.sdhci" in cmd,"boot controller")
    # The AOI1 loader expects the unused field in the old image header to be 0.
    new=make_image(ramdisk,cmd,BOOT,0,compat="r11")
    (W/"boot.img").write_bytes(new)
    print("boot.img",len(new),sha256(new),"remaining",BOOT-len(new))
    return new

def main():
    DOC.mkdir(exist_ok=True)
    check_stock()
    require(digest(B/"source.img")==BASE_EXT4,"unexpected base ext4")
    subprocess.run(["cp","--sparse=always",B/"source.img",B/"system.img"],check=True)
    im=Ext4(B/"system.img",False)
    edits=apply(im)
    bootdata=boot(im)
    require(ElfCheck(im).check()==0,"ELF dependencies")
    require((B/"system.img").stat().st_size==SYSTEM,"system length")
    subprocess.run(["e2fsck","-fn",B/"system.img"],check=True)
    systemhash=digest(B/"system.img")
    print("system.img",SYSTEM,systemhash,flush=True)
    (TOP/"updater").mkdir(exist_ok=True)
    (TOP/"updater/payload.h").write_text(
        '#define SYSTEM_SHA256 "'+systemhash+'"\n#define BOOT_SHA256 "'+sha256(bootdata)+
        '"\n#define BOOT_IMAGE_LEN '+str(len(bootdata))+'ULL\n')
    (DOC/"system-edits.json").write_text(json.dumps(
        dict(base=BASE_EXT4,system=systemhash,boot=sha256(bootdata),edits=edits),
        indent=2,ensure_ascii=False)+"\n")

if __name__=="__main__":main()
