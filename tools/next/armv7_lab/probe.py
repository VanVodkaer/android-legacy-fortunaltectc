"""Build and run a diskless ARMv7 ABI smoke test. No external devices."""
from pathlib import Path
import os,re,hashlib,shutil,sys,subprocess as sp,json,time
from delta import check,change,sha
base=Path(__file__).resolve().parent
expected='4e142a752851276a5c8884a95667c6417c001a634fa277e00c011465da79c4d2'
lines=[
'CTC_GUEST 3.10.28-ctc32-virt armv7l',
'STAT_TEST bits=32 cases=8 masks=4 rounds=32 comparisons=1024 errno=6 attrs=0 PASS',
'CTC_IPC bits=32 protocol=8 notify=enabled version_after=8 disabled=1 PASS',
'BINDER_PAIR client=32 service=32 transactions=128 bytes=261390 PASS',
'CTC_ARMV7 result=0']
def setup(out,sysroot,pair,stat):
    check(os.getuid()!=0 and out.resolve()==out and not out.is_symlink() and not out.exists(),'new isolated output')
    check(sha(pair)=='3f6e03b413b23cd8273923a8a4d6244b14b816988457b3d5c39736a1adcd3401' and
          sha(stat)=='515eed2b8c905faa5a736287fc70dcc16c5c1d9173626676dc63e35904287cda','sources')
    header=sysroot/'usr/arm-linux-gnueabi/include/linux/android/binder.h'
    check(sha(header)=='9112f4f8c3c4b1216c46d10bb1785408983bc7251db52448fdfbef340dcfbffd','user API')
    out.mkdir()
    tree=out/'root'
    tree.mkdir()
    for n in ('proc','dev'):(tree/n).mkdir()
    (tree/'test.jar').write_bytes(b'CTC_STAT_DATA\n'*183)
    (tree/'test.jar').chmod(0o644)
    s=change(pair.read_text(),'ctc_qemu_check=rev11','ctc_qemu_check=armv7r3')
    s=change(s,'(a64||!strcmp(argv[2],"32")) && (sizeof(void*)==8)==(a64==serving)','!strcmp(argv[2],"32") && sizeof(void*)==4')
    s=change(s,'require(fd>=0,"open");','''require(fd>=0,"open");
    unsigned int notify=1;
    require(ioctl(fd,BINDER_ENABLE_ONEWAY_SPAM_DETECTION,&notify)==0,"notification");''')
    (out/'pair.c').write_text(s)
    common=['arm-linux-gnueabi-gcc','--sysroot='+str(sysroot),'-march=armv7-a','-marm','-mfloat-abi=soft',
            '-O2','-static','-s','-Wall','-Wextra','-Werror']
    for code,dst,inc in [(out/'pair.c','compat',header.parent),(base/'probe.c','init',stat.parent)]:
        sp.run([*common,'-I'+str(inc),code,'-o',tree/dst],check=True)
        (tree/dst).chmod(0o755)
    for p in [tree,*tree.rglob('*')]:
        if p.is_dir():p.chmod(0o755)
        os.utime(p,(0,0))
    with (out/'initramfs.gz').open('xb') as f:
        sp.run(['bash','-euo','pipefail','-c','find . -print0 | LC_ALL=C sort -z | cpio --null -o --format=newc --owner=0:0 --reproducible | gzip -n -1'],cwd=tree,check=True,stdout=f)
def run(kernel,initrd,log):
    check(sha(kernel)==expected and os.getuid()!=0,'known VM only')
    sh=os.environ.get('QEMU_SHARE_DIR')
    check(not log.exists() and log.resolve()==log and not log.is_symlink() and ',' not in str(log),'local log')
    args=['qemu-system-arm',*(['-L',sh] if sh else []),'-nodefaults','-no-user-config','-nic','none','-display','none',
          '-serial','file:'+str(log),'-monitor','stdio','-no-reboot','-machine','virt,gic-version=2,highmem=off',
          '-cpu','max','-smp','4','-m','1024M','-accel','tcg,thread=multi','-kernel',kernel,
          '-initrd',initrd,'-append','console=ttyAMA0,115200 rdinit=/init panic=1 loglevel=6 ctc_qemu_check=armv7r3']
    # This Linux 3.10 virt target halts without a PSCI SYSTEM_OFF.
    # The only monitor input is 'quit' on the private child's stdin after halt.
    until=time.monotonic()+60
    with sp.Popen(args,stdin=sp.PIPE,stdout=sp.DEVNULL,stderr=sp.PIPE) as result:
        try:
            while time.monotonic()<until and result.poll() is None:
                if log.is_file() and b'System halted.' in log.read_bytes():break
                time.sleep(.05)
            _,err=result.communicate(b'quit\n',timeout=5)
            check(result.returncode==0 and not err,(result.returncode,err[-180:]))
        finally:
            if result.poll() is None:result.kill();result.wait()
    s=log.read_text(errors='replace')
    # A PL011 device can emit one NUL on opening /dev/console.
    s=s.replace('\n\x00CTC_GUEST ','\nCTC_GUEST ',1)
    check('\x00' not in s,'unexpected serial framing')
    observed=[x.strip() for x in s.splitlines() if re.match(r'(CTC_|STAT_TEST|PAIR_|BINDER_PAIR)',x)]
    check(result.returncode==0 and observed==lines and s.strip().endswith('System halted.') and
          not re.search(r'Kernel panic|Oops:|BUG:|WARNING:|_FAIL',s),(result.returncode,observed))
    obj=dict(kernel=expected,initrd=sha(initrd),console=sha(log),rc=result.returncode,observed=observed)
    log.with_suffix('.json').write_text(json.dumps(obj,sort_keys=True,indent=2)+'\n')
    print('PASS',*observed,sep='\n')
if __name__=='__main__':
    mode=sys.argv[1]
    paths=[Path(p).absolute() for p in sys.argv[2:]]
    if mode=='make':setup(*paths)
    elif mode=='test':run(*paths)
    else:raise ValueError(mode)

