"""Build R11.2 in a distinct staging area and test with disposable partitions."""
from pathlib import Path
import zipfile,shutil,os,sys,json,re,tempfile,subprocess
from bootimage import ROOT,BOOT,SYSTEM,FOOT,W,sha256,read_image,parse_newc,unpack_ramdisk,require
from unpack_system import TOP,B,digest
from pack_rom import put
import test_installer as checks
D=W/"r12"
R=B/"r11b"
H=Path(__file__).resolve().parent
def command(*args,**kw):subprocess.run(list(map(str,args)),check=True,**kw)
def compile_updater(stage,body,header):
    up=stage/"updater"
    up.mkdir(parents=True,exist_ok=True)
    source=up/"update.c"
    source.write_text(body)
    (up/"payload.h").write_text(header)
    z=TOP/'refs/zlib'
    m=TOP/'refs/mbedtls'
    for arch in ("host","arm"):
        folder=up/arch
        folder.mkdir(exist_ok=True)
        obj=TOP/"updater"/arch
        cc=["gcc"] if arch=="host" else ["arm-linux-gnueabi-gcc","--sysroot="+str(TOP/"cross"),"-marm","-march=armv7-a","-mfloat-abi=soft"]
        objects=sorted(obj.glob("*.o"))
        require({p.stem for p in objects}==set("adler32 crc32 inffast inflate inftrees ioapi platform_util sha256 unzip zutil".split()),"dependencies")
        for mode in ("release","fixture"):
            shutil.copyfile(obj/("probe-"+mode),folder/("probe-"+mode))
            (folder/("probe-"+mode)).chmod(0o755)
            command(*cc,"-O2","-fstack-protector-strong","-D_FORTIFY_SOURCE=2","-ffunction-sections","-fdata-sections","-D_FILE_OFFSET_BITS=64","-DNOCRYPT",
                "-I"+str(z),"-I"+str(z/"contrib/minizip"),"-I"+str(m/"include"),"-I"+str(up),
                source,"-Wall","-Wextra","-Werror",*(["-DFIXTURE"] if mode=="fixture" else []),*objects,
                "-Wl,--gc-sections,-z,noexecstack","-static","-s","-o",folder/("install-"+mode))
    exe=(up/'arm/install-release').read_bytes()
    require(exe[:5]==b'\x7fELF\x01' and exe[18:20]==b'\x28\0' and b'test-root/' not in exe,"ARM updater")
    return exe
def archive(stage,name,binary,has_system=True):
    target=stage/name
    tmp=stage/(name+".part")
    with zipfile.ZipFile(tmp,'w',allowZip64=False) as z:
        put(z,checks.BIN,binary,0o755)
        put(z,"META-INF/com/google/android/updater-script",b"# SM-G5309W CTC Rev11 only. Installation handled by update-binary.\n")
        put(z,"boot.img",stage/"boot.img")
        if has_system:put(z,"system.img",R/"system.img",compress=True)
    with zipfile.ZipFile(tmp) as z:
        require(z.testzip() is None and len(z.namelist())==(4 if has_system else 3),"ZIP consistency")
        require(z.read("boot.img")== (stage/"boot.img").read_bytes(),"boot contents")
    require(not target.exists() or digest(target)==digest(tmp),"immutable package name")
    os.replace(tmp,target)
    print(target.name,target.stat().st_size,digest(target),flush=True)
    return target
def verify_legacy(image,root):
    h,parts,c,t=read_image(image)
    old,op,cmd,_=read_image((W/"boot.img").read_bytes())
    require(c==cmd and t==FOOT and len(image)<BOOT and parts[3]==op[3] and not parts[2],"boot structure")
    files={e.name:e for e in parse_newc(unpack_ramdisk(parts[1]))}
    require("init.android" not in files and "init" in files and "fstab.qcom" in files,"no temporary supervisor")
    require((".backup/.magisk" in files)==root,"root state")
    require(re.search(rb"(?m)^/dev/block/bootdevice/by-name/system\s+/",files["fstab.qcom"].data),"fstab")
    return parts[0]
def main(label):
    require(re.fullmatch("[a-z]+-m[0-9]+",label),"version")
    stage=R/label
    stage.mkdir(exist_ok=True)
    system=R/"system.img"
    info=json.loads((R/"system.json").read_text())
    require(system.stat().st_size==SYSTEM and digest(system)==info["system"],"system hash")
    boot=(D/("root-"+label+".img")).read_bytes()
    plain=(D/("plain-"+label.split("-")[0]+".img")).read_bytes()
    require(verify_legacy(boot,True)==verify_legacy(plain,False),"same kernel")
    proof=json.loads((ROOT/"logs"/("verified-"+label+".json")).read_text())
    require(proof['boot']==sha256(boot) and proof['boot_before']==sha256(plain) and proof["restore"],"proof")
    require(not (stage/"boot.img").exists() or (stage/"boot.img").read_bytes()==boot,'immutable')
    (stage/"boot.img").write_bytes(boot)
    header='#define SYSTEM_SHA256 "'+info['system']+'"\n#define BOOT_SHA256 "'+sha256(boot)+'"\n#define BOOT_IMAGE_LEN '+str(len(boot))+'ULL\n'
    code=(ROOT/"tools/update.c").read_text().replace('CTC Rev11   TEST','CTC Rev11   Android 11 R11.2   Magisk')
    binary=compile_updater(stage,code,header)
    name="SM-G5309W-R11.2-Android11-LineageOS18.1-Magisk"+label.split('-m')[1]+".zip"
    zipfile_path=archive(stage,name,binary)
    checks.TOP=stage
    checks.W=stage
    checks.B=R
    checks.ZIP=zipfile_path
    with tempfile.TemporaryDirectory(dir=stage,prefix="fixture-") as td:
        lab=checks.Lab(td)
        lab.probes()
        lab.full("arm",zipfile_path)
        print("PASS",lab.count,"installer tests",flush=True)
    (stage/"tested.json").write_text(json.dumps(dict(system=digest(system),boot=sha256(boot),rom=digest(zipfile_path),zip=name,installer=sha256(binary),tests=lab.count),indent=2)+"\n")
if __name__=='__main__':main(sys.argv[1])
