"""Functional tests for isolated AArch64 and compat timers, shared buffers, IPC, ART and ELF imports."""
from pathlib import Path
import os,sys,hashlib,tempfile,subprocess as sp,shutil,re
from vendor_lab.proof import check,sha,read,dump,extract
from legacy_lab.start import system
base=Path(os.environ.get('LAB',str(Path.home()/'g5309w/lab')))/'abi-dual'
here=Path(__file__).resolve().parent
name='3.10.28-ctc64-rev11-virt'
def edit(s,a,b):
    check(s.count(a)==1,a)
    return s.replace(a,b)
def prepare(d,ion=False):
    from vendor_lab.guest import B,H
    check(os.getuid()!=0 and d.resolve().parent==base/'older' and re.fullmatch('abi[0-9]{2}',d.name),'local')
    trial=base/'vm06'
    src=trial/'init.c'
    check(sha(src)=='1229da5505cae6b59452fd02adad3ba467d650607ac8605bda1003683ae30c7c','R7')
    check(sha(here.parent/'virt_rev11.h')==H['virt_rev11.h'],'base')
    d.mkdir()
    tree=d/'root'
    tree.mkdir()
    for f in ('dev','proc','g','brd','sys'):(tree/f).mkdir()
    for n,h in B.items():
        if n=='compat':continue
        check(sha(trial/'root'/n)==h,n)
        shutil.copyfile(trial/'root'/n,tree/n)
        (tree/n).chmod(0o644 if n=='test.jar' else 0o755)
    code=edit(src.read_text(),'static int binder(void) {','#include "time_test.h"\nstatic int binder(void) {')
    code=edit(code,'int r=binder();return r | test_filter();','int r=binder();return r | test_filter() | platform_tests();')
    code=edit(code,'    int r=binder();\n    if(sizeof','    int r=binder();\n    r |= platform_tests();\n    if(sizeof')
    (d/'init.c').write_text(code)
    (d/'virt_rev11.h').write_text(edit((here.parent/'virt_rev11.h').read_text(),'3.10.28-ctc64-rev11-lab',name))
    shutil.copyfile(here/'time_test.h',d/'time_test.h')
    if ion:
        hdr=base/'older/tree/drivers/staging/android/uapi/linux/ion.h'
        check(sha(hdr)=='1033dab5c735e2b7ea8cdd81af8470750b7611974b63a3972066bf6afdb9b35d','ION UAPI')
        shutil.copyfile(hdr,d/'ctc_ion_abi.h')
        shutil.copyfile(here/'ion_test.h',d/'ion_test.h')
        t=d/'time_test.h'
        t.write_text('#include "ion_test.h"\n'+edit(t.read_text(),'if (!r) r=shared_abi();','if (!r) r=shared_abi();\n    if (!r) r=ctc_ion_check();'))
    for cc,home,target,flags in [('aarch64-linux-gnu-gcc',os.environ['LHOST'],'init',['-march=armv8-a','-DCTC_CHECK_VENDOR']),
              ('arm-linux-gnueabi-gcc',os.environ['TOP']+'/cross','compat',['-march=armv7-a','-marm','-mfloat-abi=soft','-DCOMPAT_CHECK'])]:
        sp.run([cc,'--sysroot='+home,*flags,'-O2','-static','-s','-Wall','-Wextra','-Werror','-DCTC_REV11_RUNTIME',
                '-I'+str(here.parent),d/'init.c','-o',tree/target],check=True)
    for p in [tree,*tree.rglob('*')]:
        if p.is_dir():p.chmod(0o755)
        os.utime(p,(0,0))
    with (d/'initramfs.gz').open('xb') as f:
        sp.run(['bash','-euo','pipefail','-c','find . -print0 | LC_ALL=C sort -z | cpio --null -o --format=newc --owner=0:0 --reproducible | gzip -n -1'],cwd=tree,check=True,stdout=f)
def verify(data,ion=False):
    lines=data.splitlines()
    def exact(l):
        check(lines.count(l)==1,l)
    exact('GUEST '+name+' aarch64 cpus=4')
    exact('CROSS_DISKS single=/dev/vda mode=readonly')
    exact('CROSS_PROFILE single additional=0 board_linker=1')
    for size,arch in [(32,'armv8l'),(64,'aarch64')]:
        for nr in (0,1,4,5,6,7):
            exact(f'TIME_ABI bits={size} id={nr} count=2048 syscall_range=ok PASS')
            if size==32:exact(f'TIME64_COMPAT id={nr} value=ok resolution=ok PASS')
        exact(f'MEMFD bits={size} modes=plain,sealed size=8192 two_views=ok seals=ok PASS')
        if ion:exact(f'ION_TEST bits={size} buffers=8 clients=2 cached=both bytes=3134464 share_import=ok PASS')
        exact(f'NATIVE word={size} binder=8 ok=1')
        exact(f'BINDER_PAIR client={size} service={96-size} transactions=128 bytes=261390 PASS')
        exact(f'FILTER word={size} getpid=allowed getppid=EPERM PASS')
        exact(f'ANDROID_ART vm=Dalvik version=2.1.0 os.arch={arch} bits={size} result=2096128 PASS')
    exact('ZRAM synthetic_pages=512 bytes=2097152 PASS')
    exact('BIONIC_SUMMARY ok=12 total=12')
    exact('EGL_DRIVER_TEST failed=0')
    for pref,count in [('BIONIC_LOAD ',12),('EGL_LOAD ',7),('VENDOR_LINKER_LIST ',7),('CAMERA_DAEMON_LINKER_LIST ',1)]:
        s=[r for r in lines if r.startswith(pref)]
        check(len(set(s))==len(s)==count and not any('failed=1' in k for k in s),pref)
    exact('RESULT PASS')
    check('FAILURE' not in data and 'Kernel panic' not in data,'errors')
def start(d,build,source):
    check(os.getuid()!=0 and d.resolve().parent==base/'older' and source.resolve().parent==base/'older','WSL')
    cfg=(build/'.config').read_text().splitlines()
    check(all(k in cfg for k in ('CONFIG_ARCH_VEXPRESS=y','# CONFIG_ARCH_MSM is not set','CONFIG_ARM64=y',
          'CONFIG_COMPAT=y','CONFIG_SECURITY_SELINUX=y','CONFIG_SECCOMP_FILTER=y')),'virt only')
    disk=source/'system.ext4';meta=read(source/'trial.json')
    check(meta['parent']==system and sha(disk)==meta['system'] and not disk.is_symlink(),'lab')
    kernel=build/'arch/arm64/boot/Image';boot=d/'initramfs.gz'
    host=here.parent/'qemu_console.py'
    check(sha(host)=='dc9ac1156ef899427fd729afc8a58fa18e15d00bef5df3a19eb3d68b2fcbb257','control')
    flags='console=ttyAMA0,115200 earlyprintk=pl011,0x9000000 rdinit=/init panic=2 loglevel=7 ctc_qemu_check=rev11 ctc_dual_harness=12'
    args=[sys.executable,'-IB',host,'360','qemu-system-aarch64','-L',Path(os.environ['LHOST'])/'usr/share/qemu',
          '-nodefaults','-no-user-config','-no-reboot','-nic','none','-display','none','-serial','stdio','-monitor','none',
          '-machine','virt,gic-version=2,highmem=off','-global','virtio-mmio.force-legacy=true',
          '-accel','tcg,thread=multi','-cpu','cortex-a53','-smp','4','-m','1024M','-kernel',kernel,'-initrd',boot,
          '-drive','if=none,id=single,format=raw,readonly=on,file='+str(disk),'-device','virtio-blk-device,drive=single',
          '-append',flags]
    dump(d/'config.json',dict(system=meta['system'],kernel=sha(kernel),boot=sha(boot),flags=flags))
    with (d/'console.log').open('xb') as f:code=sp.run(args,stdin=sp.DEVNULL,stdout=f,stderr=sp.STDOUT).returncode
    raw=(d/'console.log').read_bytes()
    log=extract(raw)+'\n'.join(x for x in raw.decode('utf8','replace').splitlines() if x.startswith(('TIME_','TIME64_COMPAT ','MEMFD ','FILTER ','ION_TEST'))) + '\n'
    (d/'excerpt.txt').write_text(log)
    print('\n'.join(t for t in log.splitlines() if t.startswith(('GUEST ','RESULT ','TIME_OR_MEMORY','MEMFD ','CROSS_PROFILE','ANDROID_ART'))))
    check(code==0,code)
    verify(log,ion='CONFIG_ION=y' in cfg)
    dump(d/'passed.json',dict(console=sha(d/'console.log'),excerpt=sha(d/'excerpt.txt'),config=sha(d/'config.json')))
    print('PASS 24576 time comparisons, both shared-memory ABIs, guest IPC, filters, ART, zRAM and HAL entry checks')
if __name__=='__main__':
    d,k,t=[base/'older'/s for s in sys.argv[1:]]
    prepare(d,ion='CONFIG_ION=y' in (k/'.config').read_text().splitlines())
    start(d,k,t)

