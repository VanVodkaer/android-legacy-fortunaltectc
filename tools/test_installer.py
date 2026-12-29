"""Recovery updater integration tests, isolated sparse regular files only."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse,os,subprocess,hashlib,zipfile,shutil,sys,time
from unpack_system import B,TOP,ROOT,digest
from bootimage import require,OUT,BOOT,SYSTEM,W,sha256

ZIP=OUT/"SM-G5309W-R11-Android11-LineageOS18.1-TEST.zip"
CHECK=OUT/"SM-G5309W-R11-01-CHECK-ONLY.zip"
BIN="META-INF/com/google/android/update-binary"
PROTOCOL=["3","1","dummy.zip"]
# Independent transcription of the device's /proc/partitions and label list.
MAP={"boot":(16,13312),"system":(24,1433600),"userdata":(27,5687280),
     "recovery":(17,15360),"cache":(25,307200),"efs":(13,14336),
     "apnhlos":(1,15360),"modem":(2,58816),"persist":(22,8192)}
FILES={"proc/cmdline":"console=null samsung.board_rev=11 androidboot.hardware=qcom androidboot.bootdevice=7824900.sdhci androidboot.bootloader=G5309WKEU1AOI1",
       "proc/cpuinfo":"Processor\t: ARMv7 Processor rev 0 (v7l)\nHardware\t: Qualcomm Technologies, Inc MSM8916\nRevision\t: 000b\n",
       "default.prop":"ro.product.device=fortunaltectc\nro.product.model=SM-G5309W\nro.ctc.recovery=rev11\n",
       "sys/devices/soc0/soc_id":"206\n","sys/class/power_supply/battery/capacity":"83\n",
       "sys/class/power_supply/battery/temp":"289\n",
       "proc/self/mountinfo":"22 12 0:11 / / rw - rootfs rootfs rw\n23 22 179:27 / /data rw - ext4 /dev/block/mmcblk0p27 rw\n"}

class Lab:
    def __init__(self,td):
        self.t=Path(td)
        self.root=self.t/"test-root"
        self.by=self.root/"dev/block/bootdevice/by-name"
        self.by.mkdir(parents=True)
        self.count=0
        for name,txt in FILES.items():self.set(name,txt)
        self.dev={}
        self.stamp={}
        for name,(n,kb) in MAP.items():
            p=self.dev[name]=self.root/f"dev/block/mmcblk0p{n}"
            with open(p,"xb") as f:
                f.write(b"PRESERVE_"+os.urandom(32))
                f.truncate(kb*1024)
            (self.by/name).symlink_to(f"../../{p.name}")
        self.remember()
    def set(self,name,s):
        p=self.root/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(s)
    def remember(self):
        self.stamp={k:(p.stat().st_mtime_ns,p.stat().st_size) for k,p in self.dev.items()}
    def unchanged(self,except_for=()):
        for k,p in self.dev.items():
            if k not in except_for:
                require(self.stamp[k]==(p.stat().st_mtime_ns,p.stat().st_size),f"unexpected write to {k}")
    def run(self,case,expect,arch="arm",exe="probe-fixture",argv=PROTOCOL,writing=False):
        cmd=(["qemu-arm-static"] if arch=="arm" else [])+[TOP/"updater"/arch/exe]+list(argv)
        t0=time.monotonic()
        result=subprocess.run(cmd,cwd=self.t,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=1800)
        require(result.returncode==expect,f"{case} exit {result.returncode}, expected {expect}\n{result.stdout[-600:]}")
        self.unchanged(("system","boot") if writing else ())
        self.count+=1
        print(f"PASS {self.count:02} {arch:4} {case} [rc={expect}, {time.monotonic()-t0:.2f}s]",flush=True)
    def probes(self):
        self.run("matching Rev11",0)
        cwm="ro.product.model=SM-G5309W\nro.product.name=fortunaltezn\nro.product.device=fortunalte\nro.build.display.id=KTU84P.G5309WZNU1AOE2\n"
        self.set("default.prop",cwm)
        self.run("CWM with wrong eMMC path",15)
        by=self.root/"dev/block/platform/soc.0/7824900.sdhci/by-name"
        by.parent.mkdir(parents=True,exist_ok=True)
        by.symlink_to(self.by)
        self.run("CWM 6.0.5.1 layout",0)
        self.set("default.prop",cwm.replace("AOE2","AOE3"))
        self.run("other CWM build",13)
        self.set("default.prop",FILES["default.prop"])
        self.run("invalid protocol",2,argv=["1","1","dummy"])
        self.run("invalid UI pipe",2,argv=["3","0","dummy"])
        self.run("production probe outside recovery",11,exe="probe-release")
        for name,bad,code,label in [
            ("proc/cmdline",FILES["proc/cmdline"].replace("G5309W","G530W"),11,"different model G530W"),
            ("proc/cmdline",FILES["proc/cmdline"]+"Z",11,"model prefix collision"),
            ("proc/cmdline",FILES["proc/cmdline"].replace("7824900","7824901"),11,"different eMMC controller"),
            ("proc/cpuinfo","Revision\t: 000a\n",12,"Rev10 board"),
            ("default.prop","ro.product.device=fortunalteub\n",13,"unmatched recovery"),
            ("sys/devices/soc0/soc_id","248\n",14,"different SoC"),
            ("sys/class/power_supply/battery/capacity","59\n",20,"low battery"),
            ("sys/class/power_supply/battery/capacity","N/A\n",19,"invalid capacity"),
            ("sys/class/power_supply/battery/temp","421\n",21,"high temperature"),
            ("sys/class/power_supply/battery/temp","49\n",21,"low temperature"),
            ("proc/self/mountinfo","21 8 179:24 / /other rw - ext4 /dev/foo rw\n",23,"system mounted under alias"),
            ("proc/self/mountinfo","21 8 0:55 / /system_root rw - ext4 /dev/foo rw\n",23,"system-as-root mounted"),
            ("proc/self/mountinfo","invalid\n",22,"unknown mount state")]:
            self.set(name,bad)
            self.run(label,code)
            self.set(name,FILES[name])
        p=self.by/"system"
        t=p.readlink()
        p.unlink()
        self.run("missing partition alias",15)
        p.symlink_to("../../mmcblk0p16")
        self.run("swapped partition aliases",16)
        p.unlink()
        p.symlink_to(t)
        for name,(n,kb) in MAP.items():
            path=self.dev[name]
            os.truncate(path,kb*1024-4096)
            self.remember()
            self.run("incorrect size "+name,18)
            os.truncate(path,kb*1024)
        self.remember()
    def full(self,arch,source):
        for name,archive in (("probe",CHECK),("install",ZIP)):
            with zipfile.ZipFile(archive) as z:
                require(z.read(BIN)==(TOP/"updater/arm"/(name+"-release")).read_bytes(),"executable mismatch")
        require("placeholder" not in (TOP/"updater/payload.h").read_text(),"invalid build")
        ins="install-fixture"
        self.run("real installer rejects WSL",11,exe="install-release")
        self.run("missing ZIP",29,exe=ins)
        tmp=self.t/"dummy.zip"
        with zipfile.ZipFile(tmp,"w") as z:z.writestr("system.img",b"short")
        self.run("truncated member",30,exe=ins)
        shutil.copyfile(source,tmp)
        with zipfile.ZipFile(tmp) as z:bi=z.getinfo("boot.img")
        # Recreate a ZIP with a different boot.img, valid CRC, unchanged size.
        # Do not spend time recompressing the large system member.
        require(bi.compress_type==zipfile.ZIP_STORED,"stored boot member required for corruption test")
        import struct,zlib
        with open(tmp,"r+b") as f:
            f.seek(bi.header_offset+26)
            nl,el=struct.unpack("<HH",f.read(4))
            at=f.tell()+nl+el
            f.seek(at)
            orig=f.read(bi.file_size)
            damaged=orig[:-1]+bytes([orig[-1]^0x04])
            f.seek(at)
            f.write(damaged)
            crc=struct.pack("<I",zlib.crc32(damaged))
            f.seek(bi.header_offset+14)
            f.write(crc)
            f.seek(-16384,2)
            at=f.tell()
            cen=f.read()
            mark=cen.rfind(b"boot.img")-46
            require(cen[mark:mark+4]==b"PK\x01\x02","central dir entry")
            f.seek(at+mark+16)
            f.write(crc)
        with zipfile.ZipFile(tmp) as z:require(z.read("boot.img")==damaged,"CRC of test member")
        self.run("correct CRC, wrong boot hash, system untouched",34,arch="host",exe=ins)
        tmp.unlink()
        self.run("release verify-only",0,arch="host",exe="install-release",argv=["--verify-zip",source])
        self.run("full preflight, install and readback on regular files",0,arch=arch,exe=ins,argv=["3","1",source],writing=True)
        require(digest(self.dev["system"])==digest(B/"system.img"),"system mismatch")
        boot=(W/"boot.img").read_bytes()
        actual=self.dev["boot"].read_bytes()
        require(actual[:len(boot)]==boot and not any(actual[len(boot):]),"boot mismatch")
        subprocess.run(["e2fsck","-fn",self.dev["system"]],check=True)
        print("Independent hashes for both destinations and ext4 check passed. Other seven partitions untouched.")

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--full",choices=("arm","host"))
    args=ap.parse_args()
    with TemporaryDirectory(dir=TOP,prefix="lab-") as td:
        lab=Lab(td)
        lab.probes()
        if args.full:
            path=B/ZIP.name
            if not path.is_file() or digest(path)!=digest(ZIP):
                shutil.copyfile(ZIP,path)
            lab.full(args.full,path)
        print("All",lab.count,"executable tests passed")
