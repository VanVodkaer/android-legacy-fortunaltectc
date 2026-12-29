"""Independent consistency checks on the deliverables and handset parameters."""
import hashlib,io,json,re,struct,tarfile,zipfile,zlib,subprocess
from pathlib import Path
from bootimage import (ROOT,W,OUT,BOOT,RECOVERY,SYSTEM,PAGE,sha256,require,
                       read_image,unpack_ramdisk,parse_newc,FOOT,align)
from compare_board import selected,nodes,numbers
from unpack_system import digest,TOP,B,BASE
from port_system import FP,OLD_FP,PROPS,RECOVERY_FILES
from test_installer import ZIP,CHECK,BIN
from raw_ext4 import Ext4
from abi_check import LIBRARIES,ElfCheck
DTB=W/"compat/ctc-rev11.dtb"

def passed(label):
    print("PASS",label,flush=True)
def verify_hw(tree,device):
    require(selected(tree)==device["ctc11"]["tree"] and sha256(tree)==device["ctc11"]["sha256"],"comparison needs refresh")
    active=nodes(tree)
    require(numbers(active["/"]["qcom,msm-id"])==[206,0],"SoC ID")
    require(numbers(active["/"]["qcom,board-id"])==[0xce08ff01,11],"board ID")
    require([v["qcom,mdss-dsi-panel-name"] for v in active.values() if "qcom,mdss-dsi-panel-name" in v]
            ==[b"HX8389C qhd video mode dsi panel\0"],"panel selection")
    for which in ["16","17"]:
        hw=device[which]["tree"]
        current=selected(tree)
        def panel(nodes):return next(v for v in nodes.values() if "qcom,mdss-dsi-on-command" in v)
        for k in ("panel-width","panel-height","panel-framerate","panel-timings","on-command","off-command",
                  "h-front-porch","h-back-porch","h-pulse-width","v-front-porch","v-back-porch","v-pulse-width"):
            key="qcom,mdss-dsi-"+k
            require(panel(hw)[key]==panel(current)[key],"different display "+k)
        hits=0
        for path in hw.keys()-{"/"}:
            require(hw[path]==current.get(path),"different device setting "+path)
            hits+=1
        require(hits>=35,"not enough original parameters matched")
        passed(f"p{which} board and all 12 screen settings including DSI init bytes, {hits} matching device nodes, charging tables")
    props=list(active.values())
    cpu=next(numbers(p["qcom,cpufreq-table"]) for p in props if "qcom,cpufreq-table" in p)
    gpu={numbers(p["qcom,gpu-freq"])[0] for p in props if "qcom,gpu-freq" in p}
    require(cpu==[200000,762,400000,762,533330,1525,800000,1525,998400,3051,1094400,3051,1190400,4066] and
            gpu=={400000000,310000000,200000000,19200000},"unexpected frequencies")
    require(any("low-is-dual" in p for p in props),"SIM slot polarity")
    require(all(p.get("status")==b"disabled\0" for p in props if
            p.get("compatible")==b"qcom,qpnp-linear-charger\0"),"unused charger active")
    cfg=(W/"ctc11/config").read_text().splitlines()
    for flag in ("MACH_FORTUNA_CTC","EXT4_FS","EXT4_FS_SECURITY","TOUCHSCREEN_ZINITIX_BT541",
                 "ANDROID_BINDER_IPC","ASHMEM","SENSORS_K2HH","SENSORS_GP2A002","CHARGER_RT5033",
                 "FUELGAUGE_RT5033","NFC_PN547","PRONTO_WLAN","CHECK_SIMSLOT_COUNT","ZRAM","CPU_FREQ_DEFAULT_GOV_PERFORMANCE",
                 "CPU_FREQ_GOV_INTERACTIVE","SECCOMP","SECCOMP_FILTER","PROC_DEVICETREE","SECURITY_SELINUX",
                 "MSM_KGSL","MSM_IOMMU","KGSL_PER_PROCESS_PAGE_TABLE","SYNC","ONESHOT_SYNC","FUSE_FS"):
        require("CONFIG_"+flag+"=y" in cfg,flag)
    for flag in ("FORCE_FAST_CHARGE","ANDROID_BINDER_IPC_32BIT","RESTART_REASON_SEC_PARAM","SDCARD_FS"):
        require(not any(v.startswith("CONFIG_"+flag+"=") for v in cfg),flag)
    require('CONFIG_ANDROID_BINDER_DEVICES="binder,hwbinder,vndbinder"' in cfg,"binder nodes")
    require('CONFIG_ARCH_MMAP_RND_BITS=16' in cfg,"Android 11 ARM ASLR")
    require(any("qcom,chipid" in p and numbers(p["qcom,chipid"])==[0x03000600] for p in props),"Adreno 306")
    passed("Adreno 306, KGSL sync, per-process GPU page tables, Android FUSE")
    def address_space_init(kernel):
        db=(TOP/kernel/"fs/inode.c").read_text()
        first=db.index("mapping->a_ops = &empty_aops;")
        last=db.index("mapping->writeback_index = 0;",first)
        return db[first:last]
    block=address_space_init("kernel28r")
    require(block==address_space_init("kernel18") and
            block.count("atomic_set(&mapping->i_mmap_writable, 0);")==1,"memfd address_space initialization")
    passed("Per-inode mapping state initialized as in the matching Android 11 kernel")
    passed("1.1904 GHz CPU, 400 MHz GPU, RT5033, USB current negotiation, CTC configuration")
def verify_boot(im,limit):
    h,parts,cmd,tail=read_image(im)
    require(len(im)<=limit and tail==FOOT,"length/footer")
    refs=json.loads((ROOT/"hardware/board-comparison.json").read_text())
    addr=[hex(h[i]) for i in (2,4,6,7)]
    require(addr==refs["16"]["physical_addresses"]==refs["17"]["physical_addresses"],"real address mismatch")
    require(limit in (BOOT,RECOVERY),"target partition")
    kernel=W/("ctc11" if limit==BOOT else "ctcrecovery")
    require(parts[0]==(kernel/"zImage").read_bytes(),"zImage mismatch")
    require(parts[3]==(W/"ctc11/dt.img").read_bytes(),"DT image mismatch")
    require(h[10]==0 and "init_rc=" not in cmd and "init_fatal_reboot_target" not in cmd,"legacy v0 header, no trial override")
    q=struct.unpack_from("<4s8I",parts[3])
    require(q[:8]==(b"QCDT",2,1,206,0xce08ff01,11,0,PAGE),"DT board tuple")
    require(q[-1]+q[-2]==len(parts[3]),"DT length")
    dt=DTB.read_bytes()
    require(parts[3][PAGE:PAGE+len(dt)]==dt and not any(parts[3][PAGE+len(dt):]),"DT bytes")
    require("androidboot.bootdevice=7824900.sdhci" in cmd,"bootdevice")
    rd=parse_newc(unpack_ramdisk(parts[1]))
    entries={e.name:e.data for e in rd}
    require(len(rd)==len(entries),"duplicate cpio path")
    if limit==BOOT:
        require(parts[1]==read_image((B/"base-boot.img").read_bytes())[1][1],"first-stage ramdisk")
        require(entries["fstab.qcom"]==Ext4(B/"system.img").read("/system/vendor/etc/fstab.qcom"),"fstab")
    else:
        fs=entries["etc/recovery.fstab"].decode()
        require("ro.ctc.recovery=rev11" in entries["default.prop"].decode(),"recovery identity")
        require("canbewiped=0" in fs and "wipeingui=0" in fs,"EFS protection")
        for p in ("twres/languages/zh_CN.xml","twres/fonts/DroidSansFallback.ttf"):
            require(entries[p]==(W/"zh"/Path(p).name).read_bytes(),"Chinese UI "+p)
        require(set(re.findall(r"by-name/(\w+)",fs))=={"system","boot","cache","userdata","recovery","efs"},"recovery layout")
        require(entries["sbin/recovery"].startswith(b"\x7fELF"),"recovery binary")
        require(entries["sbin/ctc-start"]==(W/"ctc-start").read_bytes() and
                b"service recovery /sbin/ctc-start\n" in entries["init.recovery.service.rc"] and
                entries["sbin/sh"]==b"/sbin/busybox","recovery startup")
        cfg=(W/"ctc11/config").read_text()
        for key in ("CONFIG_SEC_RESTRICT_FORK","CONFIG_USB_ANDROID_SAMSUNG_MTP"):
            require(cfg.count(key+"=y\n")==1,"Android config "+key)
            cfg=cfg.replace(key+"=y\n","# "+key+" is not set\n")
        require(cfg==(kernel/"config").read_text() and parts[0]!=(W/"ctc11/zImage").read_bytes(),
                "recovery config pair")
    passed(f"boot v0, SHA-1 ID, physical addresses, CPIO, QCDT and Samsung footer, {len(im)} of {limit} bytes")
def main():
    report=json.loads((ROOT/"docs/system-edits.json").read_text())
    require(digest(B/"system.img")==report["system"],"image checksum manifest")
    require((B/"system.img").stat().st_size==SYSTEM,"target length")
    verify_hw(DTB.read_bytes(),json.loads((ROOT/"hardware/board-comparison.json").read_text()))
    tar=OUT/"SM-G5309W-R11-TWRP-3.7.0-port-TEST.tar.md5"
    data=tar.read_bytes()
    mark=re.search(rb"([a-f0-9]{32})  ([^\n]+)\n\Z",data)
    require(mark and mark[2].decode()==tar.stem,"Odin filename trailer")
    body=data[:mark.start()]
    require(hashlib.md5(body).hexdigest()==mark[1].decode(),"Odin MD5")
    with tarfile.open(fileobj=io.BytesIO(body),mode="r:") as tf:
        require(tf.getnames()==["recovery.img"] and tf.getmembers()[0].isreg(),"Odin members")
        rec=tf.extractfile("recovery.img").read()
    require(rec==(W/"recovery.img").read_bytes(),"raw recovery")
    passed("Odin AP archive contains only recovery.img and valid MD5 trailer")
    verify_boot(rec,RECOVERY)
    for path,kind in [(CHECK,"probe"),(ZIP,"install")]:
        with zipfile.ZipFile(path) as z:
            expected={BIN,"META-INF/com/google/android/updater-script"}
            if kind=="install":expected.update(["system.img","boot.img"])
            require(set(z.namelist())==expected and len(z.namelist())==len(expected),"zip layout")
            require(z.getinfo(BIN).external_attr>>16==0o100755 and
                    z.read(BIN)==(TOP/"updater/arm"/(kind+"-release")).read_bytes(),"updater mismatch")
            require(z.testzip() is None,"ZIP CRC")
            if kind=="install":
                require(z.getinfo("system.img").file_size==SYSTEM,"raw image length")
                h=hashlib.sha256()
                with z.open("system.img") as f:
                    while block:=f.read(2**20):h.update(block)
                require(h.hexdigest()==report["system"],"system payload")
                boot=z.read("boot.img")
                require(sha256(boot)==report["boot"],"boot payload")
                verify_boot(boot,BOOT)
            else:require(b"system.img" not in z.read(BIN),"probe should not contain payload code")
        passed("CRC, exact files, ARM32 updater, payload checksums: "+path.name)
    im=Ext4(B/"system.img")
    for item in report["edits"]:
        p=item["file"]
        if item["new"] is None:require(not im.exists(p),p)
        else:
            require(sha256(im.read(p))==item["new"],"content "+p)
            mode,u,g,ctx=im.meta(p)
            require((mode,u,g,ctx.rstrip(b"\0").decode())==tuple(item[x] for x in ("mode","uid","gid","context")),"metadata "+p)
    require(all(not im.exists(p) for p in RECOVERY_FILES),"auto-recovery files")
    require(not any(n.startswith("gralloc.ctc") for n in im.ls("/system/vendor/lib/hw")),
            "experimental gralloc must not be in the release image")
    require(sha256(im.read("/system/vendor/lib/hw/gralloc.msm8916.so"))==
            "264ef8631a5f8dfaf1473fa59274f29913e93817fa7d4c1e86e1b6e24635a24b","original Adreno provider")
    from ctc_vintf import PATH as PANEL_MANIFEST,panel_manifest
    require(im.read(PANEL_MANIFEST)==panel_manifest(Ext4(B/"source.img").read(PANEL_MANIFEST)),
            "Rev11 panel HAL mismatch")
    passed("Only unsupported LiveDisplay extensions removed from VINTF, standard display and lights retained")
    props="\n".join(im.read(p).decode() for p in PROPS)
    require(all(s not in props for s in ("SM-G530M","fortunalteub","ro.adb.secure=0","ro.secure=0")),"foreign or unsafe defaults")
    for v in ("ro.build.version.release=11","ro.build.version.sdk=30","ro.build.version.security_patch=2021-12-05",
              "ro.adb.secure=1","ro.secure=1","ro.product.locale=zh-CN","ro.sf.lcd_density=240","ro.config.low_ram=true",
              "ro.product.vendor.model=SM-G5309W","ro.product.vendor.device=fortunaltectc","persist.radio.multisim.config=dsds"):
        require(v in props.splitlines(),v)
    require(FP.encode() in im.read("/system/bin/init") and OLD_FP not in im.read("/system/bin/init"),"identity")
    require(all(im.read(p)==s.read_bytes() for p,s in LIBRARIES.items()),"HAL content")
    require(ElfCheck(im).check()==0,"ELF dependency mismatch")
    passed("Android 11 API 30, CTC build, low RAM, zh-CN, USB debugging authorization, no automatic recovery replacement")
    passed(str(len(report["edits"]))+" filesystem changes rechecked including mode, uid/gid, SELinux xattrs")
    subprocess.run(["e2fsck","-fn",B/"system.img"],check=True)
    print("Offline artifact checks completed. No boot success inferred.")
if __name__=="__main__":main()
