# SPDX-License-Identifier: BSD-3-Clause
"""Build a read-only, unprivileged ARM test. Requires make_check.py inputs."""
import sys,os,shutil,subprocess as sp,json,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from make_check import CROSS,SRC,sha,need,take

def build(lk,base,dst):
    os.umask(0o077)
    need(os.getuid()!=0 and not dst.exists(),'private directory')
    need(sha(base/'control.dtb')==json.loads((base/'check.json').read_bytes())['control'],'DTB')
    dtpath=lk/'build-lk2nd-msm8916/lk2nd/device/dts/msm8916/msm8916-samsung-fortunaltectc.dtb'
    need(sha(dtpath)==sha(base/'control.dtb'),'selected profile')
    need(sha(lk/'app/aboot/ctc_r11.h')==sha(HERE/'recovery.h'),'guard version')
    dst.mkdir()
    for n in ['aboot_select.inc','parse_dtb.inc','select_node.inc','debug.h','platform.h','fastboot.h',
              'control.dtb','plain.dtb','strstrn.c']:
        shutil.copyfile(base/n,dst/n)
    (dst/'fixed.S').write_text('.section .rodata\n'+''.join(f'.balign 16\n.global {k},{k}_end\n{k}:\n.incbin "{v}"\n{k}_end:\n'
              for k,v in [('ctl','control.dtb'),('standard','plain.dtb')])+'.section .note.GNU-stack,"",%progbits\n')
    (dst/'identity.inc').write_text((SRC/'handset_check.c').read_text().split('int main(void){')[0])
    checked=(HERE/'recovery.h').read_text()
    guard=take(checked,'#define CTC_FB_LENGTH','/* The Qualcomm boot ABI')
    need('scm_call' not in guard and 'smc' not in guard and 'ctc_boot_abi_label' not in guard,'no firmware')
    (dst/'restrictions.inc').write_text(guard.replace('static int ctc_admitted;',''))
    avb=lk/'platform/msm_shared/avb/libavb'
    defs=take((avb/'avb_sha.h').read_text(),'/* Block size in bytes of a SHA-256 digest. */','/* Data structure used for SHA-512. */')
    impl=(avb/'avb_sha256.c').read_text()
    need(impl.count('#include "avb_sha.h"')==1,'libavb SHA source')
    (dst/'local_hash.inc').write_text('#define AVB_SHA256_DIGEST_SIZE 32\n#define avb_memcpy memcpy\n#define avb_memset memset\n'+
            defs+impl.replace('#include "avb_sha.h"',''))
    lib=lk/'lib/libfdt';a=lk/'app/aboot';dev=lk/'lk2nd/device'
    files=['fdt','fdt_ro','fdt_wip','fdt_sw','fdt_rw','fdt_strerror','fdt_empty_tree','fdt_addresses','fdt_overlay','fdt_check']
    env=dict(os.environ,PATH=str(CROSS/'usr/bin')+':/usr/bin:/bin',LD_LIBRARY_PATH=str(CROSS/'usr/lib/x86_64-linux-gnu'))
    args=['arm-linux-gnueabi-gcc','--sysroot='+str(CROSS),'-static','-marm','-march=armv7-a','-mfloat-abi=soft',
            '-Os','-Wall','-Werror=implicit-function-declaration','-DWITH_LK2ND_DEVICE_2ND=1','-Wl,-z,noexecstack',
            '-fstack-protector-strong','-ffunction-sections','-fdata-sections','-Wl,--gc-sections','-s',
            '-I.','-I',dev/'2nd','-I',lib,'-I',a,'-I',lk/'lib/zlib_inflate','-o','test_guard',
            HERE/'guard_test.c','fixed.S','strstrn.c',dev/'2nd/match.c',dev/'2nd/parse-cmdline.c']
    sp.run(args+[lib/(name+'.c') for name in files],cwd=dst,env=env,check=True)
    binary=dst/'test_guard'
    need(binary.read_bytes()[:5]==b'\x7fELF\x01','ARM')
    meta={'sha256':sha(binary),'bytes':binary.stat().st_size,'inputs':{p.name:sha(p) for p in (
             HERE/'guard_test.c',HERE/'recovery.h',avb/'avb_sha256.c',dst/'control.dtb',
             dst/'restrictions.inc',dst/'identity.inc',dst/'local_hash.inc')}}
    (dst/'guard.json').write_text(json.dumps(meta,sort_keys=True,indent=2)+'\n')
    print('PASS',sha(binary),binary.stat().st_size)
if __name__=='__main__':
    build(*(Path(x).resolve() for x in sys.argv[1:]))
