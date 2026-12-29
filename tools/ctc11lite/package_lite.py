#!/usr/bin/env python3
"""Rebuild and exercise the SM-G5309W R11.3-Lite installer locally, with no device."""
from slim11 import D,out,source_sha,previous
import package11 as pkg
from bootimage import require,sha256,ROOT,SYSTEM,W
from unpack_system import digest
import test_installer as checks
import json,os,tempfile,zipfile,subprocess as sp,shutil,re
name='SM-G5309W-R11.3-Lite-Android11-LineageOS18.1-Magisk311.zip'
boot_sha='0fff5baefe8059d465075182f20b183ea56e750dbbbb415f0d3197a8ce599580'
def updater(revision='11.3'):
    require(revision in ('11.3','11.4'),'release')
    b=(ROOT/'tools/update.c').read_text()
    def once(a,z):
        nonlocal b
        require(b.count(a)==1,'unexpected updater source '+a[:44])
        b=b.replace(a,z)
    once('CTC Rev11   TEST','CTC Rev11   Android 11 R'+revision+' Lite   Magisk 31.1')
    # Check the current boot hash only after opening both partitions exclusively.
    # No content is written when the exact boot payload is already present.
    once('static void end_hash(', 'static bool finish_matches(')
    once('    if(strcmp(hex,im->hash))die(34,"SHA256 校验失败");','''    return !strcmp(hex,im->hash);
}
static void end_hash(mbedtls_sha256_context *ctx,const struct image *im) {
    if(!finish_matches(ctx,im))die(34,"SHA256 校验失败");''')
    once('static void verify_written(', 'static bool disk_matches(')
    once('    end_hash(&ctx,im);\n}\nstatic void install(','''    return finish_matches(&ctx,im);
}
static void install(''')
    once('''    for(size_t i=0;i<ARRAY_LEN(images);i++){
        msg("Writing %s",images[i].name);
        transfer(zip,&images[i],fd[i],0.4);
        msg("Reading back %s",images[i].name);
        verify_written(fd[i],&images[i]);''',
    '''    const bool boot_ok=disk_matches(fd[1],&images[1]);
    if(lseek(fd[1],0,SEEK_SET)!=0)die(37,images[1].name);
    for(size_t i=0;i<ARRAY_LEN(images);i++){
        if(i==1 && boot_ok){
            msg("Boot matches, no boot write needed.");
        } else {
            msg("Writing %s",images[i].name);
            transfer(zip,&images[i],fd[i],0.4);
        }
        msg("Reading back %s",images[i].name);
        if(!disk_matches(fd[i],&images[i]))die(34,"分区回读校验失败");''')
    require('{"system.img",SYSTEM_SHA256,SYSTEM_BYTES},' in b and
            '{"boot.img",BOOT_SHA256,BOOT_IMAGE_LEN}' in b and 'check_hardware();' in b,'updater profile')
    return b
def package(revision='11.3'):
    if revision=='11.4':
        import ime11
        cd=ime11.D
        image=ime11.out
    else:
        require(revision=='11.3','release')
        cd=D
        image=out
    return package_image(cd,image,name.replace('R11.3-','R'+revision+'-'),revision)
def package_image(D,out,name,revision):
    info=json.loads((D/'system.json').read_text())
    require(info['base']==source_sha and digest(out)==info['system'] and out.stat().st_size==SYSTEM,'Lite system')
    work=D/'package';work.mkdir(exist_ok=True)
    original=ROOT/'SM-G5309W-R11.2/Packages/SM-G5309W-R11.2-Android11-LineageOS18.1-Magisk311.zip'
    require(digest(original)==previous,'R11.2 image')
    with zipfile.ZipFile(original) as z:boot=z.read('boot.img')
    require(sha256(boot)==boot_sha and boot==(W/'r12/root-ispd-m311.img').read_bytes(),'preserve Magisk boot')
    pkg.verify_legacy(boot,True)
    (work/'boot.img').write_bytes(boot)
    header='#define SYSTEM_SHA256 "'+info['system']+'"\n#define BOOT_SHA256 "'+boot_sha+'"\n#define BOOT_IMAGE_LEN '+str(len(boot))+'ULL\n'
    exe=pkg.compile_updater(work,updater(revision),header)
    pkg.R=D
    path=pkg.archive(work,name,exe)
    if revision=='11.4':
        from fcitx import get
        require(info['keyboard']==get('arm')[2] and
            path.stat().st_size<original.stat().st_size+info['keyboard']['size'],'IME budget')
    else:
        require(path.stat().st_size<original.stat().st_size,'no saving')
    checks.TOP=work
    checks.W=work
    checks.B=D
    checks.ZIP=path
    with tempfile.TemporaryDirectory(dir=D,prefix='installer-') as tmp:
        test=checks.Lab(tmp)
        test.probes()
        test.full('arm',path)
        # Repetition on the 11.2-to-Lite path must leave all boot bytes and
        # the boot file mtime untouched. The system is always verified.
        test.remember()
        bootfile=test.dev['boot']
        old=(bootfile.stat().st_mtime_ns,digest(bootfile))
        test.run('matching boot reuse',0,arch='host',exe='install-fixture',argv=['3','1',path],writing=True)
        require((bootfile.stat().st_mtime_ns,digest(bootfile))==old and digest(test.dev['system'])==info['system'],'boot rewrite')
        require(test.count>=38,'missing tests')
        count=test.count
    report=dict(boot=boot_sha,system=info['system'],zip=name,rom=digest(path),bytes=path.stat().st_size,
        previous_bytes=original.stat().st_size,installer=sha256(exe),tests=count,boot_match_skips_write=True)
    (work/'tested.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print('PASS',count,'installer tests, ZIP',report['bytes'],'SHA-256',report['rom'],flush=True)
if __name__=='__main__':package()

