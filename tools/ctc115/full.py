"""Synchronize the full installer without changing the Lite /system image or Recovery."""
from slots import *
import package_lite
def full(folder,manager,audit):
    base()
    report=json.loads((D/audit).read_text())
    new=(D/manager/'new-with-manager.img').read_bytes()
    check(sha256(new)==report['pairs']['manager']['new'] and sha256(pkg.verify_legacy(new,True))==report['kernel'],'audited kernel')
    stage=D/folder
    stage.mkdir()
    (stage/'boot.img').write_bytes(new)
    code=package_lite.updater('11.4').replace('Android 11 R11.4 Lite','Android 11 R11.4 Lite HW1')
    check(code.count('Lite HW1')==1,'label')
    h=('#define SYSTEM_SHA256 "'+sys_sha+'"\n#define BOOT_SHA256 "'+sha256(new)+'"\n#define BOOT_IMAGE_LEN '+str(len(new))+'ULL\n')
    installer=pkg.compile_updater(stage,code,h)
    pkg.R=SYS.parent
    name='SM-G5309W-R11.4-Lite-HW1-Android11-LineageOS18.1-Magisk311.zip'
    target=pkg.archive(stage,name,installer)
    ts.TOP=stage
    ts.W=stage
    ts.B=SYS.parent
    ts.ZIP=target
    with tempfile.TemporaryDirectory(dir=stage) as tmp:
        lab=ts.Lab(tmp)
        lab.probes()
        lab.full('arm',target)
        f=lab.dev['boot']
        lab.remember()
        ini=(f.stat().st_mtime_ns,sha(f))
        lab.run('matching HW1 boot reused',0,arch='host',exe='install-fixture',argv=['3','1',target],writing=True)
        check(lab.count>=38 and (f.stat().st_mtime_ns,sha(f))==ini and sha(lab.dev['system'])==sys_sha,'reuse')
        cnt=lab.count
    record={'zip':name,'sha256':sha(target),'bytes':target.stat().st_size,'installer':sha256(installer),
            'system':sys_sha,'boot':sha256(new),'tests':cnt,'boot_match_skips_write':True}
    (stage/'tested.json').write_text(json.dumps(record,indent=2,sort_keys=True)+'\n')
    print('PASS',cnt,target.name,flush=True)
if __name__=='__main__':full(*sys.argv[1:])
