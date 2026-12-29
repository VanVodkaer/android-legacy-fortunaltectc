"""Read normal-mode stock properties or copy and verify the ROM using adb.

Windows, Python >=3.11. No root, reboot, recovery, or writes to block devices.
The optional upload uses this handset's existing BusyBox utilities.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse,subprocess,sys,re,os,hashlib,zipfile,json,time

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"output"
ROM=OUT/"SM-G5309W-R11-Android11-LineageOS18.1-TEST.zip"
CHECK=OUT/"SM-G5309W-R11-01-CHECK-ONLY.zip"
BIN="META-INF/com/google/android/update-binary"
PARTS={"system":(24,1433600),"boot":(16,13312),"recovery":(17,15360),
       "efs":(13,14336),"cache":(25,307200),"userdata":(27,5687280),
       "apnhlos":(1,15360),"modem":(2,58816),"persist":(22,8192)}
REQUIRED={"ro.product.device":"fortunaltectc","ro.product.model":"G5309W",
          "ro.bootloader":"G5309WKEU1AOI1","ro.boot.bootloader":"G5309WKEU1AOI1",
          "ro.revision":"11","ro.boot.bootdevice":"7824900.sdhci",
          "ro.product.cpu.abi":"armeabi-v7a","ro.product.board":"MSM8916",
          "ro.multisim.simslotcount":"2","ro.sf.lcd_density":"240",
          "ro.build.version.release":"4.4.4","ro.build.version.sdk":"19"}
TARGET="/sdcard/Download/G5309W-R11-TEST"
def failif(b,why):
    if b:raise RuntimeError(why)

def filehash(f):
    with f.open("rb") as h:return hashlib.file_digest(h,"sha256").hexdigest()

class Phone:
    def __init__(self,dev):
        self.adb=["adb"]+(["-s",dev] if dev else [])
    def raw(self,*args,timeout=90):
        p=subprocess.run([*self.adb,*args],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
        s=p.stdout.decode("utf-8","replace").replace("\r","").strip()
        failif(p.returncode,s[-300:])
        return s
    def shell(self,cmd,timeout=90):
        out=self.raw("shell",cmd+"; echo __CTC_RC=$?",timeout=timeout)
        failif(not out.endswith("__CTC_RC=0"),"ADB shell failed "+out[-180:])
        return out.rsplit("__CTC_RC=0",1)[0].strip()
    def identified(self):
        failif(self.shell("getprop ro.bootloader")!=REQUIRED["ro.bootloader"],"wrong phone")
    def hardware(self):
        vals=self.shell(" ; ".join("getprop "+p for p in REQUIRED)).splitlines()
        props=dict(zip(REQUIRED,vals))
        failif(props!=REQUIRED,"Unexpected properties "+str(props))
        failif(self.shell("cat /sys/devices/soc0/soc_id")!="206","unexpected SoC")
        cpu=self.shell("grep Revision /proc/cpuinfo")
        failif(not re.search(r"Revision\s*:\s*000b\b",cpu),"wrong board")
        parts=self.shell("cat /proc/partitions")
        syms=self.shell("ls -l /dev/block/bootdevice/by-name/")
        for n,(i,kb) in PARTS.items():
            failif(not re.search(rf"(?m)^\s*179\s+{i}\s+{kb}\s+mmcblk0p{i}\s*$",parts),n+" size or number")
            failif(not re.search(rf"\s{n} -> /dev/block/mmcblk0p{i}\s*$",syms,re.M),n+" alias")
        v=self.shell("cat /sys/class/power_supply/battery/capacity /sys/class/power_supply/battery/temp").splitlines()
        print("Stock firmware identifiers, board, SoC and 9 partition aliases/sizes OK",flush=True)
        print("Battery",int(v[0]),"%, temperature",int(v[1])/10,"C",flush=True)
        info=dict(props=props,soc=206,board_revision=11,partitions_kib=PARTS,
                  battery_percent=int(v[0]),battery_deci_c=int(v[1]))
        (ROOT/"logs/stock-preflight.json").write_text(json.dumps(info,indent=2)+"\n")
    def sha(self,path):
        v=self.shell("busybox sha256sum "+path,timeout=240).split()[0]
        failif(not re.fullmatch("[0-9a-f]{64}",v),"hash unavailable")
        return v
    def exists(self,path):
        return self.shell("if [ -e "+path+" ]; then echo yes; else echo no; fi")=="yes"
    def upload(self,source,td):
        h=filehash(source)
        final=TARGET+"/"+source.name
        if self.exists(final):
            failif(self.sha(final)!=h,"An existing file has a different checksum. No overwrite.")
            print("On-device SHA256",h,source.name,flush=True)
            return final
        prefix="/data/local/tmp/g5309w-"+h[:16]
        self.shell("mkdir -p "+prefix+" && chmod 700 "+prefix)
        chunk=td/"part"
        todo=[]
        with open(source,"rb") as f:
            while data:=f.read(12*1024**2):
                name=prefix+"/p%04d"%len(todo)
                dh=hashlib.sha256(data).hexdigest()
                chunk.write_bytes(data)
                for attempt in range(1,7):
                    try:
                        self.identified()
                        if not self.exists(name) or self.sha(name)!=dh:
                            self.raw("push",str(chunk),name)
                            failif(self.sha(name)!=dh,"chunk mismatch")
                        break
                    except (RuntimeError,subprocess.TimeoutExpired) as err:
                        print("Retry",attempt,name.split("/")[-1],str(err)[:80],flush=True)
                        if attempt>=6:raise
                        self.raw("wait-for-device",timeout=45)
                todo.append(name)
                print("Checked",len(todo),f.tell(),"/",source.stat().st_size,flush=True)
        tmp=final+"."+h[:16]+".partial"
        self.identified()
        listed=" ".join(n.split("/")[-1] for n in todo)
        self.shell("cd "+prefix+" && busybox cat "+listed+" > "+tmp,timeout=240)
        failif(self.sha(tmp)!=h,"assembled SHA256 mismatch")
        self.shell("[ ! -e "+final+" ] && mv "+tmp+" "+final)
        print("On-device SHA256",h,source.name,flush=True)
        self.shell("cd "+prefix+" && rm "+listed+" && cd .. && rmdir "+prefix)
        return final
    def stage(self):
        self.identified()
        self.shell("mkdir -p "+TARGET)
        with TemporaryDirectory() as t:
            tmp=Path(t)
            self.upload(CHECK,tmp)
            loc=self.upload(ROM,tmp)
            with zipfile.ZipFile(ROM) as z:
                content=z.read(BIN)
            failif(content!=(ROOT/"work/installer/install").read_bytes(),"updater mismatch")
            p=tmp/"zipcheck"
            p.write_bytes(content)
            h=filehash(p)
            exe="/data/local/tmp/g5309w-test-"+h[:16]
            print("Checking both images on physical ARMv7 hardware, verify only",flush=True)
            self.identified()
            self.raw("push",str(p),exe)
            failif(self.sha(exe)!=h,"on-device executable differs")
            self.shell("chmod 700 "+exe)
            t0=time.monotonic()
            result=self.shell(exe+" --verify-zip "+loc,timeout=1000)
            failif("set_progress 0.4000" not in result or "boot.img" not in result or
                   "离线校验通过" not in result,"incomplete result")
            (ROOT/"logs/adb-verify-zip.txt").write_text(result+"\n",encoding="utf-8")
            self.shell("rm "+exe)
            print("On-device image verification PASS",round(time.monotonic()-t0,1),"s",flush=True)
            self.hardware()

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--serial")
    ap.add_argument("--copy-and-check",action="store_true")
    args=ap.parse_args()
    phone=Phone(args.serial)
    phone.hardware()
    if args.copy_and_check:phone.stage()
