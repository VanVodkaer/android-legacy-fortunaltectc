"""Recheck cross-width storage on the R9 virtual kernel. Never accesses USB, physical disks or the network."""
from pathlib import Path
import os,sys,tempfile,shutil,subprocess as sp,gzip,hashlib,json,time,re,select,io
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from kernel import check,sha
from micro_test import initrd
ROOT=HERE.parents[2]
Q=Path.home()/'g5309w/lab/sysroot'
CROSS=Path.home()/'g5309w/cross'
LAB=ROOT/'SM-G5309W-Lab/Native64-12L-Core'
OUT=ROOT/'SM-G5309W-Lab/ARM64-Startup'
def compile_guest(t):
    progs={}
    for arch,root,cc,flags in [(32,CROSS,'arm-linux-gnueabi-gcc',['-marm','-march=armv7-a','-mfloat-abi=soft']),
                              (64,Q,'aarch64-linux-gnu-gcc',['-march=armv8-a'])]:
        env=dict(os.environ,PATH=str(root/'usr/bin')+':/usr/bin:/bin',LD_LIBRARY_PATH=str(root/'usr/lib/x86_64-linux-gnu'))
        file=t/('program%d'%arch)
        sp.run([cc,'--sysroot='+str(root),*flags,'-static','-Os','-Wall','-Wextra','-Werror',
                '-fstack-protector-strong','-Wl,-z,noexecstack','-s',HERE/'dual_guest.c','-o',file],env=env,check=True)
        hdr=file.read_bytes()[:20]
        check(hdr[:4]==b'\x7fELF' and hdr[4]==arch//32 and int.from_bytes(hdr[18:20],'little')=={32:40,64:183}[arch],'ISA')
        progs[arch]=file
    (t/'initramfs.gz').write_bytes(initrd(progs[64].read_bytes(),[('helper32',0o100755,progs[32].read_bytes())]))
    return {str(k):sha(p) for k,p in progs.items()}
def blank(t):
    p=t/'blank.ext4'
    with p.open('xb') as f:f.truncate(64<<20)
    opts='^64bit,^metadata_csum,^metadata_csum_seed,^orphan_file,^fast_commit'
    uid='1ddbb006-3f53-4252-a7a1-f67bae7a6782'
    env=dict(os.environ,E2FSPROGS_FAKE_TIME='1710000000')
    sp.run(['mke2fs','-q','-t','ext4','-b','4096','-U',uid,'-O',opts,
            '-E','lazy_itable_init=0,lazy_journal_init=0,hash_seed='+uid+',nodiscard',p],check=True,env=env)
    (t/'mark').write_text('QEMU blank ext4 only\n')
    sp.run(['debugfs','-w','-f','-',p],input=b'set_current_time 1710000000\nwrite mark /EMPTY_LAB_ONLY\n',
           cwd=t,check=True,capture_output=True)
    check(sha(p)==json.loads((OUT.parent/'Android12L-Isolated/Storage/micro.json').read_bytes())['blank'],'same 64 MiB fixture')
    return p
def boot(t,idx,first):
    base=t/'blank.ext4';p=t/('fs%d.ext4'%idx)
    shutil.copyfile(base,p)
    check(p.resolve()==p and p.is_file() and p.stat().st_nlink==1 and p.parent.parent==Path('/dev/shm') and sha(p)==sha(base),'guest volume')
    env=dict(os.environ,LD_LIBRARY_PATH=str(Q/'usr/lib/x86_64-linux-gnu')+':'+str(Q/'lib/x86_64-linux-gnu'))
    args=[Q/'usr/bin/qemu-system-aarch64','-L',Q/'usr/share/qemu','-nodefaults','-no-user-config','-nic','none',
          '-display','none','-monitor','none','-serial','stdio','-no-reboot','-machine','virt,gic-version=2,highmem=off',
          '-global','virtio-mmio.force-legacy=true','-accel','tcg,thread=multi','-cpu','cortex-a53','-smp','4','-m','1024M',
          '-kernel',t/'Image','-initrd',t/'initramfs.gz','-drive','if=none,id=lab,format=raw,file='+str(p),
          '-device','virtio-blk-device,drive=lab',
          '-append','console=ttyAMA0,115200 earlyprintk=pl011,0x9000000 rdinit=/init panic=-1 loglevel=5 ctc_offline_storage=fixture1 ctc_first='+str(first)]
    buf=bytearray()
    with sp.Popen(args,env=env,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.STDOUT,bufsize=0) as proc:
        deadline=time.monotonic()+40
        try:
            while time.monotonic()<deadline and len(buf)<1<<20:
                if not select.select([proc.stdout],[],[],.5)[0]:continue
                row=os.read(proc.stdout.fileno(),8192)
                if not row:break
                buf.extend(row)
                if b'Kernel panic' in buf:break
                if re.search(rb'DUAL (?:pass |fail )[^\n]*\r?\n',buf):break
        finally:
            if proc.poll() is None:proc.terminate()
            try:proc.wait(8)
            except sp.TimeoutExpired:proc.kill();proc.wait();raise
    console=buf.decode('utf8','replace').replace('\r','')
    lines=[s[s.index('DUAL '):] for s in console.splitlines() if 'DUAL ' in s]
    if proc.returncode or b'DUAL pass ' not in buf:
        print(console[:1200],file=sys.stderr);raise ValueError('virtual test failed')
    steps=[(1,first),(2,96-first),(3,first),(5,first),(6,96-first),(4,32),(4,64),(7,32),(7,64)]
    expected=['DUAL machine=aarch64 kernel=3.10.28 cpus=4 first='+str(first)]
    expected+=['DUAL step=%d bits=%d uid=%d ok'%(step,bits,10123 if step>=5 else 1023) for step,bits in steps]
    expected+=['DUAL pass first=%d updates=1000 sparse_offset=4294967552 private_records=256 readonly=1'%first]
    check(lines==expected and 'Kernel panic' not in console,'result order')
    sp.run(['e2fsck','-fn',p],capture_output=True,check=True)
    readback=sp.run(['debugfs','-R','cat /user_de/0/probe/sample.bin',p],check=True,capture_output=True).stdout
    check(readback==b''.join(i.to_bytes(4,'little')+(first^i).to_bytes(4,'little') for i in range(256)),'private records')
    print('PASS',idx,first,'->',96-first,'and read-only remount, fsck and host readback OK',flush=True)
    return {'first':first,'steps':lines,'fsck':True,'private_sha256':hashlib.sha256(readback).hexdigest()}
def main():
    check(os.getuid()!=0 and sys.platform=='linux' and shutil.disk_usage('/dev/shm').free>550*2**20,'ordinary WSL user and RAM')
    with tempfile.TemporaryDirectory(dir='/dev/shm',prefix='ctc-dual-storage-') as d:
        t=Path(d);check(t.resolve()==t and not t.stat().st_mode&0o077,'private scratch')
        meta=json.loads((LAB/'Kernel/media-build.json').read_bytes())['build']
        raw=t/'Image'
        raw.write_bytes(gzip.decompress((LAB/'VirtOnly/kernel.gz').read_bytes()))
        check(sha(raw)==meta['arch/arm64/boot/Image']=='b11732fe01e66f76cb362f1488f93c05efa838f714dc4bc58218caaba20c20c5','R9 virtual kernel')
        progs=compile_guest(t);vol=blank(t)
        results=[boot(t,i,first) for i,first in enumerate([32,64,64,32])]
        check(results[0]==results[3] and results[1]==results[2],'independent repeats')
        evidence={'kernel':sha(raw),'fixture':sha(vol),'source':sha(HERE/'dual_guest.c'),'programs':progs,
                  'initramfs':sha(t/'initramfs.gz'),'virtual':True,'phone':False,'android_framework':False,
                  'cpu':'Cortex-A53','memory_mib':1024,'scratch_mib':64,'runs':results}
    check(not t.exists(),'no temporary files')
    return evidence
if __name__=='__main__':
    check(sys.argv[1:] in ([],['--record']),'arguments')
    data=main()
    report=OUT/'storage.json'
    if sys.argv[1:]:
        with report.open('x') as f:json.dump(data,f,indent=2,sort_keys=True);f.write('\n')
    else:check(data==json.loads(report.read_bytes()),'repeatability')
    print('PASS four runs in RAM; no phone, disk image or APK output.')
