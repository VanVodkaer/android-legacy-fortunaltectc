"""One volatile, offline QEMU run on an exact copy. No USB, ADB or host block devices."""
from disks import *
import time,re,selectors,importlib.util
HEXD='d551fe29fe5ae0d199beb648493c4b63d7f5be36a8a491c5afd764e7f19718e4'
K='4e142a752851276a5c8884a95667c6417c001a634fa277e00c011465da79c4d2'
Q='d032c2074bb22a4a24346168c0bfab7596b16b53c5ebf0fe6fe24be5acd8f7e3'
inits={'04':'4e5d7d8fd8b769797728c671e3ce52136b2330e37a196c4b6f896be95b149da1'}
inits['05']='397d1356e9d73772b47abe4b33c63342f10cb57e1ef2084666f5f859955768c4'
inits['06']='eba4796164529d37609d95b2e2e1fe76964fef68dcc881721be6d840e02e74a6'
inits['07']='6e00faef3c228528be546a0a7303cb6410cb2a3a21b7c2bc547ac3bb2ff2bdad'
inits['08']='037f64dba4e5f7b7067f64e9c09bf7c5f2871e41ddf2c80d12513f38f8063c44'
inits['09']='b608549f7ff553d2c22624d4d00a4ac4160762fa3a08676c9f58b9e8edf1c649'
has_recovery={'07','08','09'}
tree_versions={'08':('01','e602a4e555a13894465747e9f81caf3412145bb2ea8366676e2335ffc62de207')}
tree_versions['09']=tree_versions['08']
inits['10']='cb4dec3201fd8f550981ab24d3b2dfad1b38fbe6d336a9568ae7fdf651f40ae0'
has_recovery.add('10')
tree_versions['10']=tree_versions['09']
inits['12']='b3e3c3caaa70289ea8f5a539d818eaca9c4ad22066696f30bd4d3fc9e918f853'
inits['13']='9c09db88dac317e0db9d7140ee4a2a2871e390044d779ded88fb968835040612'
inits['15']='e87ca9a0f0a227430039a167a02601d169fbc9b0f34cf98e3a03a8d2b54d66fc'
inits['17']='3a42383cfc1c564518170bf5bdaeb4eacfa86781b63e1aba07bf87cce204824a'
for tag in ('12','13','15','17'):
    has_recovery.add(tag)
    tree_versions[tag]=tree_versions['09']
gpt_versions={'09','10','12','13','15','17'}
session_versions={'10','12','13','15','17'}
S5='77691be8de69219eb1b777f3312dec611e96de1548ad01718d3f3c1f38b86949'
KCLEAN='7c7135a3e249c550f36a42470df0d995c64e6ddd7fed0002ba7f598c4508a227'
H5='86067d30607e4d6375620d62bd00b46b5b2fbdf5e84debffe43a00fc31a6dabf'
S4='f3ec4f987b4353748ca571bf23175bf4b52c23e5b0f29500eabc05fae68390d9'
H4='b070b7e7b64a2de4a2cccf74892a506a3e83f92181d49075c6e950fc3d15f644'
H3='5e1c2e9cd3a2e754d539bcbda6eada5458a2e1d0e53a6340470207d2464434ca'
S3='a008609b322fd5f1d9b0ee5da6afae3a2edf000873f95c00c087fc93836cdc12'
K27='9cf5c2b4d9b88a0c6e5459b960ee1103028c98a4bfd5c9de0ac934f4cd9d9c9d'
H2='23ca2b89d4bfb329bf47b2fd771346c8bc4f513e537908f39868becbd18ae9e4'
unsafe={'used':('rename','not-armed'),'changed':('digest','digest'),'short':('short','metadata'),
        'mode':('mode','metadata'),'label':('label','host'),
        'owner':('parent','test-root'),'rights':('dir','directory'),
        'link':('link','metadata'),'symbolic':('symbolic','metadata'),
        'repeat':('repeat','not-armed'),'reserve':('reserve','reserve'),
        'shape':('shape','geometry'),'naming':('naming','partition-nodes')}
def debug(f,cmd,write=False):
    check(f.parent.parent==Path('/dev/shm') and f.is_file() and not f.is_symlink() and f.stat().st_nlink==1,'tmpfs only')
    return sp.check_output(['debugfs',*(['-w'] if write else []),'-R',cmd,f],stderr=sp.DEVNULL)
def native_layout(f,media=False):
    # The userdebug policy's nativetest mapping is for native test fixtures.
    # Use the actual path and its matching standard label on the QEMU outer disk.
    check(f.parent.parent==Path('/dev/shm') and f.name=='outer.ext4','vm')
    ctx='u:object_r:media_rw_data_file:s0' if media else 'u:object_r:nativetest_data_file:s0'
    commands=['mkdir /nativetest','mkdir /nativetest/ctc12']
    label=['/nativetest','/nativetest/ctc12']
    for directory in label:
        commands.extend(['set_inode_field '+directory+' '+field+' '+v for field,v in [('uid','0'),('gid','0'),('mode','040700')]])
    for n in ('armed','system.ext4','data.ext4','cache.ext4'):
        p='/ctc12/'+n
        commands+=['ln '+p+' /nativetest'+p,'unlink '+p]
        label.append('/nativetest'+p)
    commands+=['rmdir /ctc12']
    commands+=['ea_set '+p+' security.selinux '+ctx+'\\000' for p in label]
    if media:
        commands=[q.replace('/nativetest','/media') for q in commands]
        label=[q.replace('/nativetest','/media') for q in label]
        commands+=['set_inode_field /media '+q for q in ('uid 1023','gid 1023','mode 040770')]
    r=sp.run(['debugfs','-w','-f','-',f],input='\n'.join(commands)+'\n',text=True,capture_output=True,check=True)
    check(len(r.stderr.splitlines())<=1,r.stderr[:240])
    for p in label:
        check(debug(f,'ea_get -V '+p+' security.selinux').strip(b'\0\n')==ctx.encode(),'xattr '+p)
    sp.run(['e2fsck','-fn',f],check=True,stdout=sp.DEVNULL)
def corrupt(f,case,media=False):
    def change(file,cmd,write=False):return debug(file,cmd.replace('/nativetest','/media') if media else cmd,write)
    folder='/nativetest/ctc12/'
    if case=='owner':change(f,'set_inode_field /nativetest uid 2000',True)
    if case=='rights':change(f,'set_inode_field /nativetest/ctc12 mode 040777',True)
    if case=='link':
        change(f,'ln '+folder+'system.ext4 /second-system',True)
        change(f,'set_inode_field '+folder+'system.ext4 links_count 2',True)
    if case=='symbolic':
        change(f,'ln '+folder+'system.ext4 /second-system',True)
        change(f,'unlink '+folder+'system.ext4',True)
        change(f,'symlink '+folder+'system.ext4 /second-system',True)
    if case=='repeat':
        change(f,'write /dev/null '+folder+'used',True)
        check(b'Inode:' in change(f,'stat '+folder+'used'),'stale marker fixture')
    if case=='reserve':
        # The image is sparse. Reserve 1 GiB on the 4 GiB *test* filesystem.
        # The remaining space after data/cache allocation must be <512 MiB.
        change(f,'set_super_value r_blocks_count 262144',True)
        check(re.search(rb'Reserved block count:\s+262144\b',change(f,'stats')),'reserved fixture')
    if case=='used':
        change(f,'rm /nativetest/ctc12/armed',True)
    if case=='changed':
        b=int(change(f,'bmap /nativetest/ctc12/system.ext4 0').strip())
        check(10<b<1048576,'physical test block')
        with f.open('r+b') as h:
            h.seek(b*4096+17)
            value=h.read(1)
            h.seek(-1,1)
            h.write(bytes([value[0]^1]))
    if case=='short':change(f,'set_inode_field /nativetest/ctc12/system.ext4 size 1000000',True)
    if case=='mode':change(f,'set_inode_field /nativetest/ctc12/system.ext4 mode 0100644',True)
    if case=='label':change(f,'set_super_value volume_name otherlab',True)
def flag(out,code):
    (out/'result.json').write_text(json.dumps(code,indent=2,sort_keys=True)+'\n')
def fsck(out,f,fix=False):
    with (out/('fs-'+f.name+'.log')).open('ab') as log:
        r=sp.run(['e2fsck','-p' if fix else '-fn',f],stdout=log,stderr=sp.STDOUT)
    check(r.returncode in ([0,1] if fix else [0]),f.name+' fsck '+str(r.returncode))
def inspect(out,disk,rec):
    def cleancheck(p):
        env0=dict(os.environ,LC_ALL='C')
        info=sp.check_output(['dumpe2fs','-h',p],stderr=sp.DEVNULL,env=env0,text=True)
        flag_clean=bool(re.search(r'^Filesystem state:\s+clean\s*$',info,re.M)) and 'needs_recovery' not in info
        trial=sp.run(['e2fsck','-fn',p],stdout=sp.PIPE,stderr=sp.STDOUT,env=env0)
        (out/('readonly-'+p.name+'.log')).write_bytes(trial.stdout)
        rec.setdefault('clean_without_repair',{})[p.name]=flag_clean and trial.returncode==0
    cleancheck(disk)
    fsck(out,disk,True)
    fsck(out,disk)
    check(debug(disk,'cat /outside')==b'Outer sentinel for isolation testing\n','outer canary')
    rec['outside']=True
    sub='/ctc12/' if rec['init']==inits['04'] else ('/media/ctc12/' if rec['init']==inits['17'] else '/nativetest/ctc12/')
    check(debug(disk,'cat '+sub+'used')==b'CTC12-ARM32-VM-1\n' and not debug(disk,'cat '+sub+'armed'),'one start')
    rec['consumed']=True
    for item in ('system','data','cache'):
        p=disk.with_name(item+'.ext4')
        debug(disk,'dump '+sub+p.name+' '+str(p))
        check(p.is_file() and p.stat().st_nlink==1,'dump')
        cleancheck(p)
        if item=='system':
            check(sha(p)=={inits['10']:S3,inits['12']:S4,inits['13']:S4,inits['15']:S5,inits['17']:S5}.get(rec['init'],g),'system image modified')
            rec['system_unchanged']=True
        else:fsck(out,p,True)
        fsck(out,p)
        rec[item+'_fsck']=True
        if item=='data' and rec['ready']:
            f=demo/'run_android_lab.py'
            check(sha(f)=='e4084cc5f3593de07d5b6baa3f66b88061b9b9c89f1c5e0303318f1f7081374b','diagnostics')
            spec=importlib.util.spec_from_file_location('screen12',f)
            m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
            check(not debug(p,'cat /outside'),'outside visible in /data')
            r=m.output_capture(p,out,json.loads((demo/'guest.json').read_text()))
            (out/'checked.json').write_text(json.dumps(r,indent=2,sort_keys=True)+'\n')
            rec['screen']=r['display_size']
        p.unlink()
def main(n,init,case,cache=None):
    check(os.getuid()!=0 and re.fullmatch('[0-9]{2}',n) and init in inits and case in {'full',*unsafe},'arguments')
    host='01' if init in ('04','05') else '02'
    bounded=init in session_versions
    if bounded:host={'10':'03','12':'04','13':'04','15':'05','17':'05'}[init]
    ref=D/('layout'+host)/('host'+host+'.ext4')
    if cache is not None:
        check(init in ('15','17') and case in unsafe and cache.parent.parent==Path('/dev/shm')
              and cache.name=='cache05.ext4' and cache.resolve()==cache and not cache.is_symlink()
              and cache.stat().st_uid==os.getuid() and cache.stat().st_nlink==1,'negative fixture')
        ref=cache
    expected={'01':HEXD,'02':H2,'03':H3,'04':H4,'05':H5}[host]
    q=env('LHOST')/'usr/bin/qemu-system-arm'
    k=r3/'virt03/zImage'
    gpt=init in gpt_versions
    check(gpt or case not in ('shape','naming'),'partitioned case')
    if gpt:k=W/'vkernel01/zImage'
    kernel_digest=K27 if gpt else K
    if init in ('15','17'):
        k=W/'vkernel02/zImage'
        kernel_digest=KCLEAN
    ram=W/('init'+init)/'trial.gz'
    check(sha(q)==Q and sha(k)==kernel_digest and sha(ram)==inits[init],'components')
    dt=None
    if init in tree_versions:
        folder,h=tree_versions[init]
        dt=W/('virt_tree'+folder)/'layout.dtb'
        check(dt.is_file() and not dt.is_symlink() and sha(dt)==h,'virtual DTB')
    out=W/('run'+n)
    out.mkdir()
    before=time.monotonic()
    check(shutil.disk_usage('/dev/shm').free>6300*1024**2,'tmpfs capacity')
    with tempfile.TemporaryDirectory(prefix='ctc12-',dir='/dev/shm') as temp:
        disk=Path(temp)/'outer.ext4'
        check(ref.is_file() and ref.stat().st_size==4294967296,'fixture')
        with ref.open('rb') as f,disk.open('xb') as d:shutil.copyfileobj(f,d,4*1024**2)
        check(sha(disk)==expected,'copy')
        if init!='04':native_layout(disk,init=='17')
        if case!='full':corrupt(disk,case,init=='17')
        if gpt:
            import partition_vm
            disk,guards=partition_vm.enter(disk,case)
        lined='console=ttyAMA0,115200 rdinit=/init panic=3 loglevel=7 androidboot.hardware=ctcvirt androidboot.console=ttyAMA0'
        lined+=' androidboot.fstab_suffix=ctcvirt androidboot.boot_devices=virtio-mmio androidboot.serialno=CTCLAB video=vfb:540x960-32,bpp=32,memsize=8388608'
        args=[q,'-L',env('LHOST')/'usr/share/qemu','-nodefaults','-no-user-config','-nic','none','-display','none',
          '-serial','stdio','-monitor','none','-no-reboot','-machine','virt,gic-version=2,highmem=off','-cpu','max',
          '-smp','4','-m','1024M','-kernel',k,'-initrd',ram,'-global','virtio-mmio.force-legacy=true',
          '-accel','tcg,thread=multi','-drive','file='+str(disk)+',if=none,id=host,format=raw',
          '-device','virtio-blk-device,drive=host','-append',lined]
        if dt:args.extend(['-dtb',dt])
        start=time.monotonic()
        rec=dict(init=inits[init],kernel=kernel_digest,outer=expected,case=case,prep=round(start-before,2),boot=False,ready=False)
        if dt:rec['dt']=sha(dt)
        print(n,case,'prepared',rec['prep'],flush=True)
        seen=set()
        with (out/'console.log').open('wb') as log,selectors.DefaultSelector() as selector:
            proc=sp.Popen(args,stdout=sp.PIPE,stderr=sp.STDOUT,stdin=sp.DEVNULL)
            try:
                selector.register(proc.stdout,selectors.EVENT_READ)
                end=start+(1260 if case=='full' else 380)
                buf=b''
                while time.monotonic()<end:
                    if not selector.select(timeout=2):
                        if proc.poll() is not None:break
                        continue
                    b=os.read(proc.stdout.fileno(),65536)
                    if not b:break
                    log.write(b);log.flush()
                    buf=(buf+b)[-24000:]
                    for k0 in ('CTC_TRIAL prepare','CTC_TRIAL verified /system','CTC_TRIAL verified /data','CTC_TRIAL verified /cache','CTC_TRIAL detached','CTC_BOOTCOMPLETE=1','CTC_LAB_PROBE_FINISHED','CTC_SESSION return window 480','CTC_SESSION requesting recovery through Android shutdown'):
                        if k0 not in seen and k0.encode() in buf:
                            seen.add(k0);rec[k0]=round(time.monotonic()-start,2)
                            print(k0,rec[k0],flush=True)
                    rec['boot']='CTC_BOOTCOMPLETE=1' in seen
                    rec['ready']='CTC_LAB_PROBE_FINISHED' in seen
                    refuse=re.search(rb'CTC_TRIAL refuse ([a-z0-9-]+) errno=',buf)
                    if refuse:
                        rec['refusal']=refuse[1].decode()
                        if init not in has_recovery:break
                        end=min(end,time.monotonic()+22)
                    restart=re.search(rb"Restarting system with command '([a-zA-Z0-9-]+)'",buf)
                    if restart:
                        rec['restart_target']=restart[1].decode()
                        break
                    if (rec['ready'] and not bounded) or b'Kernel panic - not syncing' in buf or b'Reboot failed -- System halted' in buf:break
            finally:
                if proc.poll() is None:proc.terminate()
                try:proc.wait(timeout=7)
                except sp.TimeoutExpired:proc.kill();proc.wait()
        rec['seconds']=round(time.monotonic()-start,2)
        if bounded and case=='full':
            trace=(out/'console.log').read_bytes()
            rec['shutdown']={x:trace.count(x.encode()) for x in ('CTC_SESSION isolated recovery target, no BCB',
                'Clear action queue and start shutdown trigger','Reboot start, reason: reboot,recovery, reboot_target: recovery',
                'sync() before umount took','sync() after umount took','Failed to set bootloader message',
                'Failed to read bootloader message','Fatal signal ','ANR in ','IRadio/slot1','CTC_TRIAL outer read-only result=0 readonly=1',
                'umount timeout, last resort','Shutdown timeout: 15000 ms','FATAL EXCEPTION: ')}
        if dt:rec['dt_order']=b'CTC_TRIAL DT cache,data,system' in (out/'console.log').read_bytes()
        flag(out,rec)
        print('done',rec['seconds'],rec.get('refusal'),flush=True)
        if gpt:
            disk=partition_vm.leave(disk,guards)
            rec.update(outside_sha256=guards,protected=b'CTC_TRIAL protected parent and partitions 1..26, verified 27' in (out/'console.log').read_bytes())
            flag(out,rec)
            check(rec['protected']==(case not in ('shape','naming')),'block protections')
        if case in unsafe:
            check(not rec['boot'] and rec.get('refusal')==unsafe[case][1] and 'CTC_TRIAL detached' not in seen,'unexpected negative')
            if init in has_recovery:check(rec.get('restart_target')=='recovery','reboot target')
            check(debug(disk,'cat /outside')==b'Outer sentinel for isolation testing\n','outer unchanged')
            parent='/media' if init=='17' else '/nativetest'
            has_used=b'Inode:' in debug(disk,'stat '+parent+'/ctc12/used')
            has_armed=b'Inode:' in debug(disk,'stat '+parent+'/ctc12/armed')
            check(has_used==(case=='repeat') and has_armed==(case!='used'),'marker changed despite rejection')
            rec.update(outside=True,consumed=False,marker_intact=True)
        else:
            check('CTC_TRIAL detached' in seen,'attachment failed')
            try:inspect(out,disk,rec)
            finally:flag(out,rec)
            check(rec['boot'] and rec['ready'] and rec['screen'],'cold boot incomplete')
            if bounded:
                elapsed=rec['CTC_SESSION requesting recovery through Android shutdown']-rec['CTC_SESSION return window 480']
                rec['window_seconds']=round(elapsed,2)
                flag(out,rec)
                check(rec.get('restart_target')=='recovery' and 469<elapsed<545,'time window or final target')
                if init in ('12','13','15','17'):
                    metrics=list(rec['shutdown'].values())
                    check(metrics[:3]==[1,1,1] and not any(metrics[5:9]),'shutdown or runtime failure')
                    if init in ('15','17'):
                        check(metrics[3:5]==[1,1] and metrics[10:]==[1,0,1,0],'mount lifecycle or startup failure')
                        checks=rec['clean_without_repair']
                        check(len(checks)==4 and all(checks.values()),'journal replay would be needed')
        if dt and case!='naming':check(rec['dt_order'],'DT path was not exercised')
        rec['passed']=True
        flag(out,rec)
        print('passed',case,flush=True)
if __name__=='__main__':main(*sys.argv[1:])
