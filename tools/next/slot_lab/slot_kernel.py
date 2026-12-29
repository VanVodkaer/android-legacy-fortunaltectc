#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Rebuild the stand-alone IO2 AArch64 board experiment. No installation or device access."""
from pathlib import Path
import sys,os,hashlib,json,shutil,subprocess as sp
root=Path(__file__).resolve().parent
source_hashes={'Kconfig':'afd4974d0b1cb80302bf0358169a34fd45d1b096553c440ba5fa3c9a65143750',
               'Makefile':'11cb6f44f5f9763c70c52b6caf26ecfeddfe8bf4087e57f5f295b0e35bd94b40'}
base_hashes={'compile.sh':'44f017904cdcf1b0e568d3447296b13d765d85e263b81c9d5728444b31d4ed16',
             'edits.json':'65a14c3800652dbfbc18b2dcfe4b5e85324c5eb56c747c4c72cc5155d890e9d0',
             'io1.patch':'a934896bc99b3da95b22e0605c8bb242211ffbd22fbbf7b7aaee99ba8b6a5c07'}
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(ok,t):
    if not ok:raise ValueError(t)
def once(text,old,new):
    check(text.count(old)==1,old)
    return text.replace(old,new)
def apply(d):
    repo=d/'drivers/misc'
    for k,v in source_hashes.items():check(sha(repo/k)==v,k)
    check(not (repo/'ctc_slot.c').exists(),'new slot driver')
    k=repo/'Kconfig';a=repo/'Makefile'
    key='config CHECK_SIMSLOT_COUNT\n'
    config='''config CTC_DT_SIMSLOT
    bool "SM-G5309W DT slot-count strap"
    depends on ARM64 && MACH_FORTUNA_CTC && OF_GPIO && PROC_FS && !CHECK_SIMSLOT_COUNT
    default y
    help
      Report the board slot count to userspace after the device-tree GPIO
      provider is ready. No physical SIM or radio state is queried.

'''.replace('    ','\t')
    k.write_text(once(k.read_text(),key,config+key))
    key='obj-$(CONFIG_CHECK_SIMSLOT_COUNT)'
    a.write_text(once(a.read_text(),key,'obj-$(CONFIG_CTC_DT_SIMSLOT) += ctc_slot.o\n'+key))
    shutil.copyfile(root/'ctc_slot.c',repo/'ctc_slot.c')
    print('DT slot code',sha(repo/'ctc_slot.c'),flush=True)
def main(kit,io1,dest):
    check(os.name=='posix' and os.getuid()!=0 and ' ' not in str(dest) and not dest.is_symlink(),'unprivileged Linux and a fresh output path required')
    check(sha(kit/'inputs.sha256')=='03a171d714198c841807cefcdc680a29a4df3258cd3fcaeff6ba3d7e7aadce20','Rev11 archive')
    dest.mkdir()
    recipe=dest/'recipe';recipe.mkdir()
    for n,h in base_hashes.items():
        check(sha(io1/n)==h,n)
        if n!='compile.sh':shutil.copyfile(io1/n,recipe/n)
    for n in ('slot_kernel.py','ctc_slot.c'):shutil.copyfile(root/n,recipe/n)
    script=(io1/'compile.sh').read_text()
    key='for t in "$tc"/aarch64-linux-androidkernel-*; do'
    script=once(script,key,'python3 -IB "$extra/slot_kernel.py" apply tree\n'+key)
    script=once(script,'LOCALVERSION=-ctc64-rev11-io1','LOCALVERSION=-ctc64-rev11-io2')
    script=once(script,'cmp "$src/rev11.config" .config','''grep -qx 'CONFIG_CTC_DT_SIMSLOT=y' .config
grep -qx '# CONFIG_CHECK_SIMSLOT_COUNT is not set' .config
grep -vx 'CONFIG_CTC_DT_SIMSLOT=y' .config |cmp "$src/rev11.config" -''')
    script=once(script,'sha256sum -c "$extra/io1.sha256"','''test -s drivers/misc/ctc_slot.o
grep -q " ctc_slot_probe$" System.map
sha256sum .config vmlinux arch/arm64/boot/Image arch/arm64/boot/Image.gz > "$extra/io2.sha256"''')
    (recipe/'compile.sh').write_text(script)
    sp.run(['bash',recipe/'compile.sh',dest/'build',kit],check=True)
    sums={n:sha(dest/'build/out'/n) for n in ['.config','vmlinux','arch/arm64/boot/Image','arch/arm64/boot/Image.gz']}
    result={'arch':'arm64','localversion':'-ctc64-rev11-io2','build':sums,'base':base_hashes,
            'files':{n:sha(dest/'build/tree/drivers/misc'/n) for n in ('Kconfig','Makefile','ctc_slot.c')}}
    (dest/'build.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    if (root/'reference.json').exists():check(result==json.loads((root/'reference.json').read_bytes()),'nonreproducible build')
    print('PASS board-only IO2',sums['arch/arm64/boot/Image.gz'])
if __name__=='__main__':
    if sys.argv[1]=='apply':apply(Path(sys.argv[2]).resolve())
    else:main(*[Path(x).resolve() for x in sys.argv[1:]])
