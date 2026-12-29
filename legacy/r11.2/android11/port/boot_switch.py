"""Optional R11.2 boot-only ZIPs. Require an exact match of the opposite boot."""
from package11 import *
def make(label,to_root):
    release=R/label
    manifest=json.loads((release/"tested.json").read_text())
    direction="Magisk"+label.split('-m')[1] if to_root else "NoRoot"
    stage=release/("boot-"+direction)
    stage.mkdir(exist_ok=True)
    rooted=(release/"boot.img").read_bytes()
    plain=(D/("plain-"+label.split("-")[0]+".img")).read_bytes()
    require(manifest["boot"]==sha256(rooted) and verify_legacy(rooted,True)==verify_legacy(plain,False),"verified sibling images")
    old,new=(plain,rooted) if to_root else (rooted,plain)
    (stage/"boot.img").write_bytes(new)
    h='#define BOOT_SHA256 "'+sha256(new)+'"\n#define BOOT_IMAGE_LEN '+str(len(new))+'ULL\n'
    h+='#define BEFORE_SHA256 "'+sha256(old)+'"\n#define BEFORE_LEN '+str(len(old))+'ULL\n'
    code=(ROOT/"tools/update.c").read_text()
    code=code.replace('CTC Rev11   TEST','CTC Rev11   R11.2   Boot-only '+direction)
    code=code.replace('    {"system.img",SYSTEM_SHA256,SYSTEM_BYTES},\n','')
    a=code.index("    int fd[2];")
    b=code.index("\n}",a)
    code=code[:a]+"""    /* Only allow the verified opposite R11.2 boot. Check before writing. */
    const struct image before={"current R11.2 boot",BEFORE_SHA256,BEFORE_LEN};
    char pathbuf[128];
    if(parts[1].number!=16||strcmp(parts[1].name,"boot"))die(35,"boot mapping");
    devpath(pathbuf,sizeof(pathbuf),parts[1].number);
    int fd=open(pathbuf,O_RDWR|O_EXCL|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0)die(35,"Cannot open boot");
    check_part(fd,&parts[1]);
    msg("Checking existing R11.2 image");
    verify_written(fd,&before);
    if(lseek(fd,0,SEEK_SET)!=0)die(37,"seek");
    dprintf(ui,"set_progress 0.5\\\\n");
    msg("Writing boot only");
    transfer(zip,&images[0],fd,0.4);
    verify_written(fd,&images[0]);
    if(close(fd))die(37,"boot");
    unzClose(zip);
    dprintf(ui,"set_progress 1.0\\\\n");
    msg("PASS  Boot only. System, data and recovery untouched.");"""+code[b:]
    code=code.replace('\\\\n");','\\n");')
    exe=compile_updater(stage,code,h)
    require(b'system.img' not in exe,'no system image')
    target=archive(stage,"SM-G5309W-R11.2-BOOT-ONLY-"+direction+".zip",exe,False)
    checks.TOP=stage
    with tempfile.TemporaryDirectory(dir=stage,prefix="boot-lab-") as td:
        lab=checks.Lab(td)
        args=["3","1",target]
        lab.run("release rejects host",11,exe="install-release",argv=args)
        lab.run("unrecognized existing boot refused",34,exe="install-fixture",argv=args)
        with open(lab.dev['boot'],'r+b') as bfile:bfile.write(old)
        lab.remember()
        lab.run("exact opposite boot accepted",0,exe="install-fixture",argv=args,writing=True)
        lab.unchanged(("boot",))
        actual=lab.dev['boot'].read_bytes()
        require(actual[:len(new)]==new and actual[len(new):len(old)]==old[len(new):],"only target range")
        lab.remember()
        lab.run("duplicate switch refused",34,exe="install-fixture",argv=args)
        print("PASS boot switch",direction,flush=True)
    (stage/"tested.json").write_text(json.dumps(dict(boot=sha256(new),before=sha256(old),sha256=digest(target),zip=target.name,tests=lab.count),indent=2)+"\n")
if __name__=="__main__":
    label=sys.argv[1]
    make(label,False)
    make(label,True)
