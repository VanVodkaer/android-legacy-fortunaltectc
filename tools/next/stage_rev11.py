#!/usr/bin/env python3
"""Whitelist packaging for the Samsung Rev11 AArch64 port and its isolated checks."""
from pathlib import Path
import os,sys,re,hashlib,shutil,json,subprocess as sp
top=Path(os.environ['TOP'])
lab=Path(os.environ['LAB'])
ctc=top/'build/r115/primary05'
here=Path(__file__).resolve().parent
work=here.parents[1]
host=lab/'native64'
dst=host/sys.argv[1]
assert dst.parent==host and re.fullmatch(r'publish[0-9]+',dst.name)
dst.mkdir()
ev=dst/'Evidence'
tests=dst/'Tests'
board=dst/'BoardOnly'
virt=dst/'VirtOnly'
kernel=dst/'Kernel'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def put(f,p):
    assert not f.is_symlink() and f.is_file() and not p.exists(),(f,p)
    p.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(f,p)
    assert sha(p)==sha(f),f
def dump(d,p):p.write_text(json.dumps(d,indent=2,sort_keys=True,ensure_ascii=False)+'\n',encoding='utf8')
def inputs(out):
    return {k:sha(out/f) for k,f in [('full_elf','vmlinux'),('image','arch/arm64/boot/Image'),('gzip','arch/arm64/boot/Image.gz'),('config','.config')]}
for f in ['ctc-baseline.tar.xz','images.sha256','inputs.sha256','native_snapshot.py','rebuild_rev11.sh','rev11-arm64.patch','rev11.config','source.json','wanted.json']:
    put(host/'snap09'/f,kernel/f)
put(host/'tree/COPYING',kernel/'COPYING')
for f in ['imports07.json','imports08.json','imports09.json','imports10.json','imports11.json']:put(host/f,kernel/'Upstream'/f)
put(host/'replica03/out/arch/arm64/boot/Image.gz',board/'Rev11-kernel.gz')
(board/'说明.txt').write_text('SM-G5309W Rev11 · 裸 AArch64 内核，仅供离线核验。没有 RAM 盘、引导封装和可用的 64 位启动交接证明。请勿刷入任何分区。\\n'.replace('\\n','\n'),encoding='utf8')
for f in ['abi.py','board.py','bus.py','isp.c','mdp.c','stub.c','phone_board.py']:
    put(here/'abi_rev11'/f,tests/'abi_rev11'/f)
for f in ['run_virt.sh','qemu_console.py','virt_check.c','virt_hal.c','virt_hal.h','virt_memfd.h','virt_rev11.h','virt_binder_pair.c','virt_net_check.h','virt_quota.h','virt_iio.h','CtcRuntime.java','build_native64.sh','native_profile.py']:
    put(here/f,tests/f)
put(here/'verify_board.py',dst/'verify_board.py')
for src,n in [('generic10/arch/arm64/boot/Image.gz','guest.gz'),('generic10/.config','guest.config'),('generic10/wanted.json','wanted.json'),('qemu-generic10-11-kernel-native/initramfs.gz','initramfs.gz')]:
    put(host/src,virt/n)
(virt/'说明.txt').write_text('仅限 QEMU virt 的通用版编译。离线运行 verify_board.py --vm 即可，未包含可刷包。\\n'.replace('\\n','\n'),encoding='utf8')
for f in ['abi.json','isp32.vector','isp64.vector','mdp32.vector','mdp64.vector']:
    put(host/'abi10'/f,ev/f)
for src,n in [('abi01/abi.json','abi-before.json'),('board10.json','board.json'),('bus01.json','bus.json'),('elf09/hw1.sym','hw1.sym'),('elf09/rev11.sym','rev11.sym'),('elf09/repeat.json','stripped.json')]:
    put(host/src,ev/n)
put(ctc/'out/.config',ev/'hw1.config')
put(work/'work/compat/ctc-rev11.dtb',ev/'ctc-rev11.dtb')
put(work/'work/r115/hw1dt01.json',ev/'live-board.json')
for f,n in [('11-kernel-native','guest'),('12-arm32-java-ctc-hal30','android11-arm'),('13-arm32-java-ctc-hal32','android12l-arm'),('14-arm64-java-ctc','android12l-arm64')]:
    put(host/('qemu-generic10-'+f)/'console.log',ev/(n+'.log'))
def msgs(k):
    warnings=[r.strip() for r in (host/f'replica{k}-01.log').read_text(errors='replace').splitlines() if 'warning:' in r or 'error:' in r]
    return warnings
tc=lab/'los19/prebuilts/gcc/linux-x86/aarch64/aarch64-linux-android-4.9'
build={'primary':inputs(host/'replica02/out'),'independent':inputs(host/'replica03/out'),
       'guest_image':sha(host/'generic10/arch/arm64/boot/Image'),'guest_config':sha(host/'generic10/.config'),
       'cc':sha(tc/'bin/real-aarch64-linux-android-gcc'),'cc_commit':'5e030eafe024784a73cdf47e6936ac0dbfc763dc',
       'reference_elf':sha(ctc/'out/vmlinux'),'jobs':[6,6],'source':json.loads((kernel/'source.json').read_bytes())['result'],
       'diagnostics':msgs('03'),'host':'Ubuntu 24.04 x86-64','gcc_host':sp.check_output(['gcc','-dumpfullversion'],text=True).strip(),
       'android_systems':{'android11-arm':sha(top/'build/r114/system.img'),'android12l-arm':sha(lab/'exports12/ctc13-03/recovered01/demo/system.ext4'),'android12l-arm64':sha(lab/'a53-product/system.ext4')}}
assert build['primary']==build['independent'] and build['cc']==sha(host/'cc03/bin/real-aarch64-linux-android-gcc')
assert build['android_systems']['android11-arm']=='b1f67c95a1eb0cbcd5b544968aee13326dfa2974990e764f4e0c27fd38772c42'
dump(build,ev/'build.json')
files=sorted(p for p in dst.rglob('*') if p.is_file())
for f in files:
    if f.suffix not in ('.xz','.gz','.sym','.vector','.dtb'):
        data=f.read_bytes()
        assert all(pattern not in data for pattern in (b'/home/'+os.environ['USER'].encode()+b'/',b'/mnt/c/Users/',b'-----BEGIN PRIVATE KEY',b'-----BEGIN RSA PRIVATE KEY')),f
        if f.suffix=='.py':compile(data,str(f),'exec')
(dst/'SHA256SUMS.txt').write_text(''.join(sha(p)+'  '+p.relative_to(dst).as_posix()+'\n' for p in files),encoding='utf8')
print('Whitelisted',len(files),sum(p.stat().st_size for p in files),sha(dst/'SHA256SUMS.txt'))
