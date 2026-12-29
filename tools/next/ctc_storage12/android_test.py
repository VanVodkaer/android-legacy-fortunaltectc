"""Cold-boot the same Android 12L guest twice, changing only ext4 ACL in the virtual kernel."""
import tempfile,os,sys,subprocess as sp,re,time,json,shutil,gzip,collections
from pathlib import Path
from kernel import check,sha
from micro_test import SUPPORTED,CONTROL
root=Path(os.environ['R3'])
work=Path(os.environ['TST'])
arm=Path(os.environ['M12'])
qt=Path(os.environ['QROOT'])
sys.path.insert(0,str(root))
import replay as r
pinned={'cache.ext4':'39f1fcb721f4610ff08576cb28aa3fabefde52fa1c9ffa5897bcb9d3e5e18dfc',
        'data.ext4':'34273183fc0681a4b41b4c7ef3228bf6db6fd37907caf7401d5c8db5b6de9d95',
        'system.ext4':'e92517dbbe2108509ad0af83303c308f137bc48247932f601a5ba08f13a29fb5',
        'first.gz':'6d0c4db6fca35ba0f4bc58163b89d8281ddb3e8cd999702c9f3a2ed0f796287c',
        'monitor_init.py':'675c99e4130925cc7c059f7876d9d1ec2cc487e8cb9cfa38d38781f9f9e3d72a'}
def get(disk,command):
    return sp.run(['debugfs','-R',command,disk],capture_output=True,check=True,timeout=45).stdout
def decode(disk):
    check(disk.resolve()==disk and disk.is_file() and disk.stat().st_nlink==1 and disk.parent.parent==Path('/dev/shm'),'fixture')
    def text(s):
        b=get(disk,'cat '+s)
        if b.startswith(b'\x1f\x8b'):b=gzip.decompress(b)
        return b.decode('utf8','replace')
    def files(s):
        rows=get(disk,'ls -p '+s).decode('utf8','replace').splitlines()
        return [a[5] for row in rows if (a:=row.split('/')) and len(a)>6 and re.fullmatch('[a-zA-Z0-9_.@-]+',a[5]) and a[5] not in ('.','..')]
    def has(s):return b'Inode:' in get(disk,'stat '+s)
    tests={s:has(s) for s in ['/system/users/0/settings_global.xml','/system/packages.xml','/media/0','/media/0/Android',
                             '/vendor_de/0','/system_de/0','/misc_de/0','/user_de/0',
                             '/misc/bootstat/boot_complete','/misc/bootstat/factory_reset_boot_complete',
                             '/local/tmp/ctc-lab/display.png','/local/tmp/ctc-lab/identity.txt']}
    meta=get(disk,'ea_list /media/0')
    drops=files('/system/dropbox')
    tags=collections.Counter(f.split('@')[0] for f in drops if '@' in f)
    known=dict(storage_prepare='StorageManagerService.prepareUserStorageInternal',user_zero='prepareUserData failed for user 0',
               reboot_error='error rebooting into recovery',user_prepare='UserDataPreparer.prepareUserDataLI',no_nits='requesting nits when no mapping exists',
               agent_failure='SQLiteCantOpenDatabaseException')
    counts=collections.Counter()
    for f in drops:
        if f.startswith(('system_app_crash@','system_server_wtf@','system_server_crash@','system_server_watchdog@')):
            body=text('/system/dropbox/'+f)
            for name,k in known.items():
                if k in body:counts[name]+=1
    identity=text('/local/tmp/ctc-lab/identity.txt')
    return dict(paths=tests,default_acl=b'system.posix_acl_default' in meta,access=b'system.posix_acl_access' in meta,
                tags=dict(tags),matches=dict(counts),framework_boot='sys.boot_completed=1' in identity,
                screen_bytes=len(get(disk,'cat /local/tmp/ctc-lab/display.png')))
def test(t,k,enabled,base,report,timeout):
    tag='on' if enabled else 'off'
    for n in ('cache.ext4','data.ext4'):
        p=t/n
        check(sha(base/n)==pinned[n] and not p.exists(),'fresh '+n)
        with (base/n).open('rb') as src,p.open('xb') as dst:shutil.copyfileobj(src,dst,2**20)
        check(sha(p)==pinned[n] and p.resolve()==p and p.stat().st_nlink==1,'copy')
    check(sha(k)==(SUPPORTED if enabled else CONTROL),'kernel')
    check(all(sha(t/n)==h for n,h in pinned.items()),'identical guest inputs')
    q=qt/'usr/bin/qemu-system-arm'
    check(sha(q)=='d032c2074bb22a4a24346168c0bfab7596b16b53c5ebf0fe6fe24be5acd8f7e3','QEMU')
    args=['qemu-system-arm','-L',str(qt/'usr/share/qemu'),'-nodefaults','-no-user-config','-nic','none','-display','none',
          '-serial','stdio','-monitor','none','-no-reboot','-machine','virt,gic-version=2,highmem=off','-cpu','max',
          '-smp','4','-m','1024M','-kernel',str(k),'-initrd',str(t/'first.gz'),'-global','virtio-mmio.force-legacy=true',
          '-accel','tcg,thread=multi']
    for n in ('cache','data','system'):
        args+=['-drive','file='+str(t/(n+'.ext4'))+',if=none,id='+n+',format=raw'+(',readonly=on' if n=='system' else ''),
               '-device','virtio-blk-device,drive='+n]
    args+=['-append','console=ttyAMA0,115200 rdinit=/init panic=3 loglevel=7 androidboot.hardware=ctcvirt androidboot.console=ttyAMA0 androidboot.fstab_suffix=ctcvirt androidboot.boot_devices=virtio-mmio androidboot.serialno=CTCLAB video=vfb:540x960-32,bpp=32,memsize=8388608']
    env=dict(os.environ,LD_LIBRARY_PATH=str(qt/'usr/lib/x86_64-linux-gnu'),PATH=str(qt/'usr/bin')+':/usr/bin:/bin:/usr/sbin:/sbin',CTC_CAPTURE='1',CTC_APP_PROBE='0')
    log=report/(tag+'.log')
    start=time.monotonic()
    print('Starting virtual Android',tag,time.strftime('%T'),flush=True)
    with log.open('xb') as f:
        p=sp.run([sys.executable,'-IBu',t/'monitor_init.py',str(timeout),*args],env=env,stdin=sp.DEVNULL,stdout=f,stderr=sp.STDOUT)
    elapsed=round(time.monotonic()-start,2)
    console=log.read_bytes()
    check(sha(t/'system.ext4')==pinned['system.ext4'],'system preserved')
    volume=t/'data.ext4'
    recovery=sp.run(['e2fsck','-p','-E','journal_only',volume],capture_output=True)
    check(recovery.returncode in (0,1),'replay copied journal')
    health=sp.run(['e2fsck','-fn',volume],capture_output=True)
    rec=decode(volume)
    rec.update(virtual=True,enabled=enabled,kernel=sha(k),wall_seconds=elapsed,console_sha256=sha(log),
        system_unchanged=True,control_returncode=p.returncode,fsck=health.returncode,
        kernel_started=b'Linux version 3.10.28' in console,probe=b'CTC_LAB_PROBE_FINISHED' in console,
        serial_complete=b'CTC_BOOTCOMPLETE=1' in console,media_acl_error=console.count(b'Failed to set default ACL on /data/media/0'),
        panic=b'Kernel panic' in console,android_started=b'init second stage started' in console)
    print(tag,elapsed,'monitor',p.returncode,'media/0',rec['paths']['/media/0'],'default ACL',rec['default_acl'],'events',rec['matches'],flush=True)
    (report/(tag+'.json')).write_text(json.dumps(rec,indent=2,sort_keys=True)+'\n')
    for n in ('cache.ext4','data.ext4'):
        path=t/n
        check(path.is_file() and path.resolve()==path and path.parent.parent==Path('/dev/shm'),'private disk')
        path.unlink()
    return rec
def main():
    name=sys.argv[1]
    check(re.fullmatch(r'guest[0-9]{2}',name) and os.getuid()!=0 and shutil.disk_usage('/dev/shm').free>4200*2**20,'lab')
    base=work.parent/'layout02'
    report=work/name
    report.mkdir()
    with tempfile.TemporaryDirectory(dir='/dev/shm') as temp:
        t=Path(temp)
        r.materialize(t,'guest')
        physical=work.parent/'system.ext4'
        check(sha(physical)=='b431060224e5783d4b3eb54fccc148e1e9ac7fd30912b4308dd3f93c147abba3','phone experiment version')
        binaries={}
        for path in ('/system/bin/vold','/system/framework/services.jar','/system/etc/init/bootstat.rc'):
            a=get(t/'system.ext4','cat '+path);b=get(physical,'cat '+path)
            check(len(a)>100 and a==b,path)
            binaries[path]=__import__('hashlib').sha256(a).hexdigest()
        print('Identical vold, framework services and bootstat script.',flush=True)
        (report/'inputs.json').write_text(json.dumps(dict(shared=binaries,guest=pinned),indent=2,sort_keys=True)+'\n')
        controls=[(work/'virt01/zImage',False),(arm/'vkernel02/zImage',True)]
        for k,enabled in controls:test(t,k,enabled,base,report,1000)
    check(not t.exists(),'RAM cleanup')
    print('Both experiments finished, all temporary volumes gone',time.strftime('%T'))
if __name__=='__main__':main()
