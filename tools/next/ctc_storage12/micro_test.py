"""Minimal ARM32 VM check. No ADB. Both kernels get the same blank regular file, probe and boot args."""
from pathlib import Path
import os,hashlib,gzip,tempfile,json,subprocess as sp,shutil,re,select,time
from kernel import check,sha,HERE
SUPPORTED='7c7135a3e249c550f36a42470df0d995c64e6ddd7fed0002ba7f598c4508a227'
CONTROL='56bd7a75a03460cd547ba5372b9f62ab05f966780e20af32f725eeeff9c0f9ae'
def initrd(binary,extras=None):
    b=bytearray()
    def entry(name,mode,data=b'',major=0,minor=0):
        src=name.encode('ascii')+b'\0'
        cells=[len(b)+1,mode,0,0,2 if mode==0o40755 else 1,0,len(data),0,0,major,minor,len(src),0]
        b.extend(b'070701'+b''.join(b'%08x'%v for v in cells)+src)
        b.extend(b'\0'*(-len(b)%4));b.extend(data);b.extend(b'\0'*(-len(b)%4))
    for d in ['dev','proc','sys','data']:entry(d,0o40755)
    entry('dev/console',0o20600,b'',5,1)
    entry('init',0o100755,binary)
    if extras:
        for name,mode,dat in extras:entry(name,mode,dat)
    entry('TRAILER!!!',0)
    b.extend(b'\0'*(-len(b)%512))
    return gzip.compress(b,mtime=0)
def runvm(sysroot,kernel,ram,disk,seconds=34):
    check(disk.resolve()==disk and disk.parent.parent==Path('/dev/shm') and disk.is_file() and disk.stat().st_nlink==1,'regular fixture')
    q=sysroot/'usr/bin/qemu-system-arm'
    env=dict(os.environ,LD_LIBRARY_PATH=str(sysroot/'usr/lib/x86_64-linux-gnu')+':'+str(sysroot/'lib/x86_64-linux-gnu'))
    cmd=[q,'-L',sysroot/'usr/share/qemu','-nodefaults','-no-user-config','-nic','none','-display','none',
         '-serial','stdio','-monitor','none','-no-reboot','-machine','virt,gic-version=2,highmem=off',
         '-cpu','max','-smp','2','-m','384M','-kernel',kernel,'-initrd',ram,'-global','virtio-mmio.force-legacy=true',
         '-drive','if=none,id=scratch,format=raw,file='+str(disk),'-device','virtio-blk-device,drive=scratch',
         '-append','console=ttyAMA0,115200 rdinit=/init panic=-1 loglevel=5 androidboot.hardware=ctcvirt']
    # This Linux 3.10 virtual target lacks the QEMU PSCI reset driver. The
    # probe unmounts, syncs, prints its result and waits for the host to stop it.
    transcript=bytearray()
    with sp.Popen(cmd,stdout=sp.PIPE,stderr=sp.STDOUT,env=env,bufsize=0) as proc:
        end=time.monotonic()+seconds
        try:
            while time.monotonic()<end and len(transcript)<1048576:
                if not select.select([proc.stdout],[],[],0.5)[0]:continue
                b=os.read(proc.stdout.fileno(),8192)
                if not b:break
                transcript.extend(b)
                if re.search(rb'STORAGE_TEST end=\d+ line=\d+ err=\d+\r?\n',transcript):break
        finally:
            if proc.poll() is None:proc.terminate()
            try:proc.wait(8)
            except sp.TimeoutExpired:proc.kill();proc.wait();raise
    text=transcript.decode('utf8','replace').replace('\r','')
    rows=[r[r.index('STORAGE_TEST'):] for r in text.splitlines() if 'STORAGE_TEST' in r]
    if proc.returncode or 'STORAGE_TEST end=0 ' not in text:
        print(text[-750:])
        raise RuntimeError('guest test failure')
    return rows
def main():
    cross=Path(os.environ['W'])/'cross'
    lab=Path(os.environ['M12'])
    dest=Path(os.environ['TST'])
    qroot=Path(os.environ['QROOT'])
    check(os.getuid()!=0 and not (dest/'acl.json').exists(),'new run')
    files=[lab/'vkernel02/zImage',dest/'virt01/zImage']
    check(list(map(sha,files))==[SUPPORTED,CONTROL],'pinned ARM kernels')
    with tempfile.TemporaryDirectory(dir='/dev/shm',prefix='ctc-acl-') as w:
        wd=Path(w)
        prog=wd/'probe'
        sp.run(['arm-linux-gnueabi-gcc','--sysroot='+str(cross),'-marm','-march=armv7-a','-mfloat-abi=soft',
                '-static','-Os','-Wall','-Wextra','-Werror','-fstack-protector-strong','-Wl,-z,noexecstack','-s',
                HERE/'storage_probe.c','-o',prog],check=True)
        check(prog.read_bytes()[:5]==b'\x7fELF\1','32 bit')
        rd=wd/'ram.gz';rd.write_bytes(initrd(prog.read_bytes()))
        image=wd/'blank.ext4'
        with image.open('xb') as out:out.truncate(64<<20)
        opts='^64bit,^metadata_csum,^metadata_csum_seed,^orphan_file,^fast_commit'
        uid='1ddbb006-3f53-4252-a7a1-f67bae7a6782'
        env=dict(os.environ,E2FSPROGS_FAKE_TIME='1710000000')
        sp.run(['mke2fs','-q','-t','ext4','-b','4096','-U',uid,'-O',opts,
                '-E','lazy_itable_init=0,lazy_journal_init=0,hash_seed='+uid+',nodiscard',image],check=True,env=env)
        (wd/'mark').write_text('QEMU blank ext4 only\n')
        sp.run(['debugfs','-w','-f','-',image],input=b'set_current_time 1710000000\nwrite mark /EMPTY_LAB_ONLY\n',cwd=wd,
               check=True,capture_output=True)
        results={}
        for idx,label in enumerate(('off','on','off_again','on_again')):
            kernel=files[1-idx%2]
            volume=wd/(label+'.ext4')
            shutil.copyfile(image,volume);check(sha(image)==sha(volume),'same blank')
            rows=runvm(qroot,kernel,rd,volume)
            check(any(('acl=0 errno=0' if idx%2 else 'acl=-1 errno=95') in s for s in rows),'vold outcome')
            check(('STORAGE_TEST clean remount OK' in rows)==bool(idx%2),'persistence')
            sp.run(['e2fsck','-fn',volume],check=True,capture_output=True)
            results[label]=dict(kernel=sha(kernel),observed=rows,fsck=True)
            print(label,rows,flush=True)
        check(results['off']==results['off_again'] and results['on']==results['on_again'],'repeat')
        record=dict(virtual=True,board_tested=False,probe=sha(prog),source=sha(HERE/'storage_probe.c'),
                    initrd=sha(rd),blank=sha(image),variable='CONFIG_EXT4_FS_POSIX_ACL',results=results)
    check(not wd.exists(),'cleanup')
    (dest/'acl.json').write_text(json.dumps(record,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':main()
