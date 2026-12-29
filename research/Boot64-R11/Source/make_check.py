"""Offline build of the ARMv7 userspace test with lk2nd's own parsing and inflate sources.
Run with Python 3.12 in the original Ubuntu environment. No phone or network access.
"""
from pathlib import Path
import os,sys,subprocess as sp,hashlib,json,struct,zipfile,shutil
SRC=Path(__file__).resolve().parent
WP=SRC.parents[2]
W=Path.home()/'g5309w'
LAB=SRC.parent.parent
CROSS=W/'cross'
release=WP/'SM-G5309W-R11.4-Lite-HW1'
def need(c,label):
    if not c:raise ValueError(label)
def hashb(b):return hashlib.sha256(b).hexdigest()
def sha(p):return hashb(p.read_bytes())
def take(src,a,b):
    need(src.count(a)==1,'anchor '+a)
    return src[src.index(a):src.index(b,src.index(a))]
def build(lk,dt_dir,dst,cc):
    os.umask(0o077)
    need(not dst.exists() and os.getuid()!=0,'private build')
    dst.mkdir()
    env=dict(os.environ,PATH=str(CROSS/'usr/bin')+':/usr/bin:/bin',LD_LIBRARY_PATH=str(CROSS/'usr/lib/x86_64-linux-gnu'))
    def run(*cmd):
        sp.run(cmd,cwd=dst,env=env,check=True)
    dt=lk/'lk2nd/device/dts'
    a=lk/'app/aboot';device=lk/'lk2nd/device'
    lib=lk/'lib/libfdt';zlib=lk/'lib/zlib_inflate'
    # Assemble the unmodified generic control DT as an independent negative case.
    run(cc/'arm-none-eabi-cpp','-nostdinc','-undef','-x','assembler-with-cpp','-D_DTB_NAME_="msm8916-samsung"',
        '-I',dt,'-I',dt/'include','-I',dt_dir,dt/'msm8916/msm8916-samsung.dts','-o','plain.dts')
    run('dtc','-O','dtb','-I','dts','--align','16','-o','plain.dtb','plain.dts')
    dtb=dt_dir/'lk2nd/device/dts/msm8916/msm8916-samsung-fortunaltectc.dtb'
    ctl=dtb.read_bytes()
    need((dt_dir/'qcdt.img').read_bytes()[2048:2048+len(ctl)]==ctl,'packed control DT')
    (dst/'control.dtb').write_bytes(ctl)
    old=release/'Packages/SM-G5309W-R11.4-Lite-HW1-Android11-LineageOS18.1-Magisk311.zip'
    with zipfile.ZipFile(old) as archive:boot=archive.read('boot.img')
    need(hashb(boot)=='1e5f0b3ab787936d43b7d952a78f6c714a91693edf069e8964850429dc7291d6','HW1 boot')
    (dst/'hw1.bin').write_bytes(boot[2048:2112])
    image=LAB/'Native64-12L-Core/BoardOnly/kernel-aarch64.gz'
    need(sha(image)=='a2d1f18299f80953e844e5c326bdb7ed6d9e7599269c69618f2e9bca53db4e17','board source')
    shutil.copyfile(image,dst/'r9.gz')
    asm='.section .rodata\n'
    for sym,name in [('image_gz','r9.gz'),('hw1head','hw1.bin'),('standard','plain.dtb'),('ctl','control.dtb')]:
        asm+=f'.balign 16\n.global {sym},{sym}_end\n{sym}:\n.incbin "{name}"\n{sym}_end:\n'
    (dst/'fixed.S').write_text(asm+'.section .note.GNU-stack,"",%progbits\n')
    aboot=(a/'aboot.c').read_text()
    addresses=(lk/'platform/msm8916/include/platform/iomap.h').read_text()
    snippet='uint32_t get_ddr_start(void);\n#define ABOOT_IGNORE_BOOT_HEADER_ADDRS 1\n'
    snippet+='\n'.join(l for l in addresses.splitlines() if l.startswith(('#define DDR_START ','#define ABOOT_FORCE_')))+'\n'
    snippet+=next(l for l in aboot.splitlines() if l.startswith('#define IS_ARM64('))+'\n'
    snippet+=take(aboot,'static void update_ker_tags_rdisk_addr(','static void ptentry_to_tag(')
    (dst/'aboot_select.inc').write_text(snippet)
    (dst/'select_node.inc').write_text(take((device/'device.c').read_text(),'static int find_device_node(','static bool do_device_init('))
    (dst/'parse_dtb.inc').write_text(take((device/'2nd/parse-tags.c').read_text(),'static void copy_dtb_cmdline(','static bool parse_dtb('))
    # Debug and USB registration are not part of this userspace test.
    (dst/'debug.h').write_text('#pragma once\n#include <stdio.h>\n#include <stdint.h>\n#include <stdbool.h>\n#include <string.h>\n#define dprintf(...) ((void)0)\nchar *strstrn(const char *,const char *,size_t);\n')
    (dst/'platform.h').write_text('#define board_machtype() 0u\n')
    (dst/'fastboot.h').write_text('#define FASTBOOT_INIT(x)\n#define fastboot_stage(...) ((void)0)\n#define fastboot_register(...) ((void)0)\n')
    ss=(lk/'lib/libc/string/strstr.c').read_text()
    (dst/'strstrn.c').write_text('#include <string.h>\n'+ss[ss.index('char *\nstrstrn('):])
    args=['arm-linux-gnueabi-gcc','--sysroot='+str(CROSS),'-static','-marm','-march=armv7-a','-mfloat-abi=soft',
          '-Os','-Wall','-Werror=implicit-function-declaration','-DWITH_LK2ND_DEVICE_2ND=1','-Wl,-z,noexecstack',
          '-fstack-protector-strong','-ffunction-sections','-fdata-sections','-Wl,--gc-sections','-s',
          '-I.', '-I',device/'2nd','-I',lib,'-I',a,'-I',zlib,'-o','preflight',
          SRC/'handset_check.c','fixed.S','strstrn.c',device/'2nd/match.c',device/'2nd/parse-cmdline.c']
    fs=['fdt','fdt_ro','fdt_wip','fdt_sw','fdt_rw','fdt_strerror','fdt_empty_tree','fdt_addresses','fdt_overlay','fdt_check']
    zs=['zutil','adler32','inftrees','inflate','inffast','uncompr','decompress']
    run(*args,*[lib/(n+'.c') for n in fs],*[zlib/(n+'.c') for n in zs])
    file=dst/'preflight'
    need(file.read_bytes()[:5]==b'\x7fELF\x01' and struct.unpack_from('<H',file.read_bytes(),18)[0]==40,'32-bit executable')
    report=dict(abi='ARMv7',mode='userspace',probe_sha256=sha(file),probe_bytes=file.stat().st_size,
                control=sha(dtb),generic=sha(dst/'plain.dtb'),source=sha(SRC/'handset_check.c'),
                loader_helpers={n:sha(dst/n) for n in ('aboot_select.inc','select_node.inc','parse_dtb.inc')},
                components={str(f.relative_to(lk)):sha(f) for f in (a/'aboot.c',device/'2nd/parse-tags.c',device/'2nd/parse-cmdline.c',
                 device/'2nd/match.c',device/'device.c',zlib/'decompress.c')},
                r9_gzip=sha(image),hw1_input=sha(dst/'hw1.bin'),kernel_execution=False)
    (dst/'check.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print('PASS',report['probe_sha256'],report['probe_bytes'])
if __name__=='__main__':
    build(*(Path(x).resolve() for x in sys.argv[1:]))
