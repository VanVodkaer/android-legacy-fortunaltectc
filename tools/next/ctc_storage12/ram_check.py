"""RAM-only replay of the two observed systems from a compact published image plus changes.
Run in the original Ubuntu project as an ordinary user. No final archive, network, USB or phone commands.
"""
from pathlib import Path
import sys,os,shutil,tempfile,hashlib,gzip,json,subprocess as sp,argparse
HERE=Path(__file__).resolve().parent
TOP=Path.home()/'g5309w'
LAB=TOP/'lab'
SRC=LAB/'los19'
WORK=LAB/'armv7-handoff'
SDK=LAB/'ctc-audio-sdk'
ROOT=HERE.parents[2]
QA=ROOT/'SM-G5309W-Lab/Android12L-Isolated'
sys.path[:0]=[str(HERE),str(HERE.parent/'ctc_audio12'),str(HERE.parents[1])]
from kernel import check,sha
import labdelta as compact
import check_pair as pair
import display

def read(name):return json.loads((QA/name).read_bytes())
def image(t):
    check(t.parent==Path('/dev/shm') and t.resolve()==t and t.stat().st_mode&0o077==0,'temporary folder')
    check(sha(compact.LAB)=='3c0040a73dca583e05812e7cb07ae1e8c7b47bc021d934360e4972047ec473c3','compact changes')
    with (t/'system.ext4').open('xb') as out:compact.stream(sink=out)
    disk=t/'system.ext4'
    check(sha(disk)==pair.SYSTEM and disk.is_file() and disk.stat().st_nlink==1,'trial 1 in RAM')
    fs=pair.Ext4(disk,readonly=False)
    prior=fs.read(pair.TABLE)
    check(hashlib.sha256(fs.read(pair.LIB)).hexdigest()==pair.DIAGNOSED,'audio reference')
    updated,count=pair.check_mounts(prior,(SDK/'startup'/pair.AP/'system/vendor/etc/fstab.qcom').read_bytes())
    check(count==14,'fstab regression')
    pair.validate_mounts(updated)
    lib=WORK/'check-firmware01'/pair.SONAME
    check(sha(lib)==pair.NEW_HAL,'corrected audio')
    fs.replace(pair.TABLE,updated)
    fs.replace(pair.LIB,lib.read_bytes())
    rec=read('Evidence/pair.json')['verified']
    check(fs.edits==rec['edits'] and sha(disk)==rec['system'] and pair.evidence(fs)==read('Evidence/pair.json')['dependencies'],'trial 2 in RAM')
    sp.run(['e2fsck','-fn',disk],stdout=sp.DEVNULL,check=True)
    check(hashlib.sha256(fs.read('/system/bin/init')).hexdigest()==read('Second/board.json')['stage2'],'timer')
    first=pair.first(SRC,SDK,t/'init-build',rec['system'])
    check(sha(first)==rec['first_stage'],'first stage')
    images=[]
    actual=pair.verify_boot((WORK/'pair04/offline-only.bin').read_bytes(),prior,updated,first.read_bytes(),verified_output=images)
    check(len(images)==1 and actual==rec['boot'],'ramdisk')
    with (t/'pair05.bin').open('xb') as f:f.write(images[0])
    check(sha(t/'pair05.bin')==read('Second/board.json')['boot'],'original test revision')
    print('PASS reproduced the first and second board file systems, startup and audio.')
    display.collect(SRC,disk,t/'screen')
    for n in ('display.json','display-timeout.patch'):
        check(sha(t/'screen'/n)==sha(QA/'Storage'/n),n)
def blank(t):
    os.environ.update(L12=str(WORK),LF13=str(t),A32=str(LAB/'ctc12r2/archive01'),B32=str(LAB/'armv7-r3'))
    sys.path.insert(0,str(HERE.parent/'boot12_lab'))
    from layout import create,duration
    table=read('Storage/guest-inputs.json')['guest']
    d=t/'layout02';d.mkdir()
    for name,size,category in (('cache',128,'cache_file'),('data',1536,'system_data_root_file')):
        p=d/(name+'.ext4')
        create(p,size,'ctc12'+name)
        tag=d/(name+'.xattr')
        tag.write_bytes(('u:object_r:'+category+':s0\0').encode())
        cmd='set_current_time '+str(duration)+'\nea_set -f '+str(tag)+' / security.selinux\n'
        sp.run(['debugfs','-w','-f','-',p],input=cmd,text=True,check=True,capture_output=True)
        # The scratch filesystem affects mke2fs I/O accounting. Reproduce the
        # s_kbytes_written counter in the original blank, non-checksummed ext4
        # templates. This only touches our freshly created files on tmpfs.
        check(p.parent.parent.parent==Path('/dev/shm') and p.resolve()==p and
              p.is_file() and p.stat().st_nlink==1 and p.stat().st_size==size<<20,'blank file')
        blocks=[1024]+[group*(128<<20) for group in (1,3,5,7,9) if group*128<size]
        with p.open('r+b') as raw:
            for offset in blocks:
                raw.seek(offset+56)
                check(raw.read(2)==b'\x53\xef','ext4')
                raw.seek(offset+100)
                check(not int.from_bytes(raw.read(4),'little')&0x400,'unchecksummed ext4')
                raw.seek(offset+376)
                raw.write({'cache':24713,'data':57901}[name].to_bytes(8,'little'))
        check(sha(p)==table[p.name],'blank '+name)
        sp.run(['e2fsck','-fn',p],check=True,capture_output=True)
    print('PASS both blank volumes verified.')
def run(kernels):
    check(sys.platform=='linux' and os.getuid()!=0 and shutil.disk_usage('/dev/shm').free>=4500*2**20,'ordinary account and free tmpfs')
    for p in [WORK,SDK,SRC,TOP/'toolchain',LAB/'ctc12r2/archive01']:
        check(p.is_dir(),p.name)
    os.environ.update(PATH=str(TOP/'cross/usr/bin')+':'+str(TOP/'sysroot/usr/bin')+':/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',
        LD_LIBRARY_PATH=str(TOP/'cross/usr/lib/x86_64-linux-gnu')+':'+str(TOP/'sysroot/usr/lib/x86_64-linux-gnu'),
        W=str(TOP),TOP=str(TOP),TOP12=str(SRC),M12=str(WORK),QROOT=str(LAB/'sysroot'),JOBS='5',PYTHONDONTWRITEBYTECODE='1')
    with tempfile.TemporaryDirectory(prefix='ctc-ram-',dir='/dev/shm') as folder:
        t=Path(folder)
        dest=t/'kernels';dest.mkdir();os.environ['TST']=str(dest)
        image(t)
        blank(t)
        if kernels:
            import kernel,fit_check,micro_test
            env=dict(os.environ,PATH=str(TOP/'toolchain/bin')+':'+str(TOP/'sysroot/usr/bin')+':/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin')
            for profile,index,qa in [('virt','01','control'),('board','01','board'),('board','02','board')]:
                target=dest/(profile+index)
                with (dest/(profile+index+'.txt')).open('wb') as out:
                    r=sp.run([sys.executable,'-IBu',HERE/'kernel.py',profile,LAB/'ctc12r2/archive01',TOP/'toolchain',WORK,target],
                             env=env,stdout=out,stderr=sp.STDOUT)
                if r.returncode:
                    with (dest/(profile+index+'.txt')).open('rb') as f:
                        f.seek(max(0,f.seek(0,2)-1400))
                        print(f.read().decode(errors='replace'),file=sys.stderr)
                    r.check_returncode()
                check(sha(target/'report.json')==sha(QA/'Storage'/(qa+'.json')),'rebuilt '+profile)
                print('PASS',profile,index)
            fit_check.go();micro_test.main()
            for test,file in [('fit.json','fit.json'),('acl.json','micro.json')]:
                check(json.loads((dest/test).read_text())==read('Storage/'+file),file)
    check(not t.exists(),'temp cleanup')
    print('PASS no images or logs retained.')
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--kernels',action='store_true')
    run(a.parse_args().kernels)
