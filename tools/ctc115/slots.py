"""Build a reversible boot pair. All tests run on ordinary temporary files, no ADB."""
from audit import *
sys.path.insert(0,str(H.parent/'ctc11b'))
import package11 as pkg
import test_installer as ts
import tempfile,zipfile,shutil
def source(to_hw):
    code=(H.parent/'update.c').read_text()
    code=code.replace('CTC Rev11   TEST','CTC Rev11   R11.4 Lite / '+('HW1 VIDC' if to_hw else 'Restore R11.4 Lite'))
    code=code.replace('    {"system.img",SYSTEM_SHA256,SYSTEM_BYTES},\n','')
    start=code.index('static void transfer(')
    end=code.index('\n#endif\n\nint main(',start)
    code=code[:start]+(H/'slot.inc').read_text()+code[end:]
    branch='    if(argc==3 && !strcmp(argv[1],"--verify-zip"))'
    check(code.count(branch)==1,'guard location')
    code=code.replace(branch,'''    if(argc==3 && !strcmp(argv[1],"--check-target")){
        check_hardware();
        stage(argv[2]);
        target(false);
        return 0;
    }
'''+branch)
    return code
def header(b,a):
    return ('#define SYSTEM_SHA256 "' +sys_sha+'"\n#define RECOVERY_SHA256 "'+fb_sha+'"\n#define RECOVERY_LEN 12806160ULL\n'+
        '#define BEFORE_SHA256 "'+sha256(b)+'"\n#define BEFORE_LEN '+str(len(b))+'ULL\n'+
        '#define BOOT_SHA256 "'+sha256(a)+'"\n#define BOOT_IMAGE_LEN '+str(len(a))+'ULL\n')
def fill(path,data,offset=0):
    with path.open('r+b') as f:
        f.seek(offset);f.write(data)
def checks(stage,path,old,new):
    ts.TOP=stage
    args=['3','1',path]
    with tempfile.TemporaryDirectory(dir=stage) as folder:
        t=ts.Lab(folder)
        run=lambda name,status,cmd=args,arch='host',write=False:t.run(name,status,arch=arch,exe='install-fixture',argv=cmd,writing=write)
        t.run('production rejects host',11,exe='install-release',argv=args)
        t.run('ARM validates ZIP in RAM',0,exe='install-release',argv=['--verify-zip',path])
        run('bad protocol',2,['2','1',path])
        run('foreign recovery',34)
        fill(t.dev['recovery'],FB.read_bytes());t.remember()
        run('unknown existing boot',34)
        fill(t.dev['boot'],old);t.remember()
        for name,txt,rc in [('proc/cmdline','bad',11),('proc/cpuinfo','Revision : 000c',12),
                ('default.prop','ro.product.device=fortuna3g',13),('sys/devices/soc0/soc_id','205',14),
                ('proc/self/mountinfo','22 12 179:24 / /system rw - ext4 /dev/block/mmcblk0p24 rw\n',23),
                ('sys/class/power_supply/battery/capacity','20',20),('sys/class/power_supply/battery/temp','440',21)]:
            t.set(name,txt);run('rejected '+name,rc);t.set(name,ts.FILES[name])
        boot=t.dev['boot'];sz=boot.stat().st_size
        with boot.open('r+b') as f:f.truncate(sz-1)
        t.remember();run('boot size',18)
        with boot.open('r+b') as f:f.truncate(sz)
        t.remember()
        bad=Path(folder)/'bad.zip'
        with zipfile.ZipFile(bad,'w') as z:
            z.writestr(ts.BIN,b'test')
            z.writestr('META-INF/com/google/android/updater-script',b'#')
            z.writestr('boot.img',bytes([new[0]^2])+new[1:])
        run('wrong boot contents',34,['3','1',bad])
        run('system mismatch',34)
        shutil.copyfile(SYS,t.dev['system'])
        t.remember()
        run('read-only dry run',0,['--check-target',path])
        baseline=boot.read_bytes()
        for fault in ['CTC_FIXTURE_PARTIAL_WRITE','CTC_FIXTURE_VERIFY_ERROR']:
            try:
                os.environ[fault]='1'
                run(fault,39,write=True)
            finally:os.environ.pop(fault,None)
            t.unchanged(('boot',));check(boot.read_bytes()==baseline,'restore original on error')
            t.remember()
        run('ARM boot only',0,arch='arm',write=True)
        t.unchanged(('boot',))
        check(boot.read_bytes()==new+baseline[len(new):] and sha(t.dev['system'])==sys_sha,'only the exact bytes')
        t.remember()
        run('cannot apply twice',34)
        return t.count
def build(version,manager,auditfile):
    base()
    report=json.loads((D/auditfile).read_text())
    a=(D/manager/'new-with-manager.img').read_bytes()
    b=OLD.read_bytes()
    check(sha256(a)==report['pairs']['manager']['new'] and report['pairs']['manager']['old']==sha256(b),'audited pair')
    dest=D/version
    dest.mkdir()
    for hw in (False,True):
        name='HW1-Install' if hw else 'HW1-RestoreLite'
        stage=dest/name
        stage.mkdir()
        old,new=(b,a) if hw else (a,b)
        (stage/'boot.img').write_bytes(new)
        exe=pkg.compile_updater(stage,source(hw),header(old,new))
        check(b'CTC_FIXTURE' not in exe and b'system.img' not in exe and b'--check-target' in exe,'release executable')
        path=pkg.archive(stage,'SM-G5309W-R11.4-Lite-'+name+'-BootOnly.zip',exe,False)
        count=checks(stage,path,old,new)
        record={'zip':path.name,'sha256':sha(path),'bytes':path.stat().st_size,'installer':sha256(exe),
                'fb1':fb_sha,'system':sys_sha,'from':sha256(old),'to':sha256(new),'tests':count}
        (stage/'tested.json').write_text(json.dumps(record,indent=2,sort_keys=True)+'\n')
        print('PASS',count,path.name,flush=True)
if __name__=='__main__':build(*sys.argv[1:])
