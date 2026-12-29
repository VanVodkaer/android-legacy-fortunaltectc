# SPDX-License-Identifier: BSD-3-Clause
"""Offline reproduction of the G5309W R11a experiment, no device access.

Run python3 -IB Source/rebuild.py on Linux. The only output is a JSON record.
The optional --phone-tests flag compiles, but does not run, two *userspace*
checks, for which the original work tree, sibling labs and ARM sysroot are needed.
"""
import argparse, hashlib, io, json, lzma, os, shutil, struct, subprocess, sys, tarfile, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE/'RecoveryStage')]
import freeze, prepare
PROFILE = 'msm8916-samsung-fortunaltectc'
SNAPSHOT = '94e35081192c104d9591593d475ac502a7a9feac1abcce99643f526caf0c380c'
STAGE_SHA = 'fdcd83fb0c1c06398c9ef8c70426d8c15cba37215e936943c2eadc3f136b42fe'
PRE_SHA = '899eeb3a1168c2bd184c4024a2a734cb85adffaf8e200ea97c64b7f57c35043c'
QCDT_SHA = 'd2698af6a7bafa9c89dec8f0e8ec62971a5edcf46a78543654fbe47772d79fa8'
NEEDED = ['aboot_init','avb_sha256_final','boot_linux_from_mmc','ctc_boot_abi_label',
          'is_scm_call_available','lk2nd_device2nd_match_device_node','mmc_read',
          'platform_halt','scm_call','update_device_tree']
ABSENT = ['cmd_flash','fastboot_init','mmc_erase_card','mmc_write','reboot_device',
          'scm_elexec_call','target_display_init','udc_init']

def require(value, reason):
    if not value:raise ValueError(reason)
def digest(data):return hashlib.sha256(data).hexdigest()
def source(dst):
    data=(HERE/freeze.ARCHIVE).read_bytes()
    require(digest(data)==SNAPSHOT,'source digest')
    dst.mkdir()
    with tarfile.open(mode='r:xz',fileobj=io.BytesIO(data)) as t:
        require(t.pax_headers.get('comment')==freeze.REV and freeze.check_members(t)==1182,'source contents')
        t.extractall(path=dst,filter='data')
    for name in freeze.LINKS:
        require((dst/name).resolve(strict=True).is_relative_to(dst.resolve()),'external link')
    return dst
def run(cwd,*args):
    proc=subprocess.run(args,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
    if proc.returncode:
        print(proc.stdout[-2800:],file=sys.stderr)
        raise RuntimeError(f'{args[0]} failed with {proc.returncode}')
    return proc.stdout
def compile_tree(root,stage):
    d=source(root)
    shutil.copyfile(HERE/(PROFILE+'.dts'),d/'lk2nd/device/dts/msm8916'/(PROFILE+'.dts'))
    flags=['TOOLCHAIN_PREFIX=arm-none-eabi-', 'TARGET_BUILD_VARIANT=user',
        'LK2ND_VERSION=23.1-ctc-r11-lab','LK2ND_ADTBS=', 'LK2ND_QCDTBS='+PROFILE+'.dtb',
        'MKBOOTIMG_ARGS=--ramdisk_offset=0x02000000 --tags_offset=0x01e00000']
    if stage:
        prepare.install(d)
        flags.extend(prepare.FLAGS)
    output=run(d,'make','-j5',*flags,'lk2nd-msm8916')
    build=d/'build-lk2nd-msm8916'
    img=(build/'lk2nd.img').read_bytes()
    lk=(build/'lk.bin').read_bytes()
    q=(build/'qcdt.img').read_bytes()
    require(img[2048:2048+len(lk)]==lk and img[-4112:-16]==q,'contents')
    require(img[:8]==b'ANDROID!' and img[-16:]==b'SEANDROIDENFORCE','container')
    require(struct.unpack_from('<10I',img,8)==(len(lk),0x80008000,1,0x82000000,0,
                0x80f00000,0x81e00000,2048,4096,0),'addresses')
    require(digest(q)==QCDT_SHA and digest(img)==(STAGE_SHA if stage else PRE_SHA),'reproduction')
    syms={}
    for line in run(build,'arm-none-eabi-nm','lk').splitlines():
        row=line.split()
        if len(row)==3:syms[row[-1]]=row[0]
    entry={'flags': flags,'image_bytes': len(img),'image_sha256':digest(img),
           'lk_bytes':len(lk),'lk_sha256':digest(lk),'qcdt_sha256':digest(q)}
    if stage:
        require(all(n in syms for n in NEEDED) and not set(ABSENT).intersection(syms),'linked functions')
        require(syms['__fastboot_init_start']==syms['__fastboot_init_end'],'USB command table')
        require(not any(name.startswith(('fastboot_','cmd_oem_','mmc_write')) for name in syms),'stray commands')
        cfg=(build/'config.h').read_text().splitlines()
        require('#define PANIC_REBOOT_MODE NO_REBOOT' in cfg and '#define DISPLAY_SPLASH_SCREEN 0' in cfg,
                'halt and display configuration')
        require(img==lzma.decompress((HERE.parent/'Offline/R11a-recovery-only.bin.xz').read_bytes()),
                'different from phone-tested copy')
        entry.update(present=NEEDED,absent=ABSENT,fastboot_table_bytes=0,panic_reboot=False,
                    source_sha256={n:digest((d/n).read_bytes()) for n in [
                      'app/aboot/aboot.c','app/aboot/ctc_r11.h','platform/msm_shared/dev_tree.c',
                      'platform/msm_shared/mmc_wrapper.c','arch/arm/system-onesegment.ld',
                      'target/msm8916/rules.mk','platform/msm_shared/scm.c','platform/msm_shared/include/scm.h']})
    else:require('scm_elexec_call' in syms,'unmodified reference')
    return entry
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--phone-tests',action='store_true',help='also compile the Android userspace tests in the original Linux workspace')
    opt=p.parse_args()
    require(sys.platform=='linux' and os.getuid()!=0 and sys.version_info>=(3,12),'normal Linux user and Python 3.12+ required')
    os.umask(0o077)
    for n in ('MAKEFLAGS','MFLAGS','GNUMAKEFLAGS','MAKEOVERRIDES','MAKEFILES','CROSS_COMPILE','CFLAGS','CPPFLAGS','LDFLAGS'):
        os.environ.pop(n,None)
    os.environ.update(BUILD_NUM='ctc11',SOURCE_DATE_EPOCH='1710000000',LC_ALL='C',TZ='UTC',PYTHONDONTWRITEBYTECODE='1')
    gcc=Path(shutil.which('arm-none-eabi-gcc') or '')
    require(gcc.is_file(),'arm-none-eabi-gcc in PATH')
    tools={p:run(HERE,p,v).splitlines()[0] for p,v in [
        ('arm-none-eabi-gcc','-dumpfullversion'),('arm-none-eabi-ld','--version'),('dtc','--version'),('make','--version')]}
    require(tools['arm-none-eabi-gcc']=='13.2.1','compiler 13.2.1')
    report=dict(source=freeze.REV,snapshot=SNAPSHOT,tools=tools)
    with tempfile.TemporaryDirectory(prefix='ctc-r11a-') as work:
        tmp=Path(work)
        require(' ' not in str(tmp),'use a TMPDIR without spaces')
        report['reference']=compile_tree(tmp/'reference',False)
        report['stage']=compile_tree(tmp/'stage',True)
        if opt.phone_tests:
            home=tmp/'reference'
            run(tmp,sys.executable,'-IB',HERE/'make_check.py',home,home/'build-lk2nd-msm8916',tmp/'m',gcc.parent)
            run(tmp,sys.executable,'-IB',HERE/'RecoveryStage/make_guard.py',tmp/'stage',tmp/'m',tmp/'g')
            for meta,record in [(tmp/'m/check.json','preflight.json'),(tmp/'g/guard.json','fb1-01.json')]:
                res=json.loads(meta.read_bytes())
                expected=json.loads((HERE.parent/record).read_bytes())
                require(res==expected.get('build',expected),'userspace test mismatch: '+record)
            report['phone_tests_rebuilt']=True
    print(json.dumps(report,sort_keys=True,indent=2))
if __name__=='__main__':main()
