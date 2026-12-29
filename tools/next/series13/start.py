"""No ADB, external media, host sharing, real inputs, radio, network or persistent userdata."""
import json,time,sys,shutil,os,subprocess as sp,tempfile,re,select
from pathlib import Path
from policy import ok,work,sha
from virt_tree import thirteen,C13
from vendor_disk import kernel,kh
from control import Inputs
from observe import snapshot
from window.frame import png as present
from window.wake import board
class Display:
    def __init__(self,p,folder,workdir):
        self.p=p;self.folder=folder;self.workdir=workdir;self.buffer=b'';self.serial=0
        ok('QMP' in self.receive(),'QMP banner')
        self.command('qmp_capabilities')
    def receive(self):
        while b'\n' not in self.buffer:
            if not select.select([self.p.stdout],[],[],12)[0]:raise TimeoutError('monitor')
            b=os.read(self.p.stdout.fileno(),32768)
            if not b:raise EOFError('monitor')
            self.buffer+=b
        data,_,self.buffer=self.buffer.partition(b'\n')
        return json.loads(data)
    def command(self,cmd,**args):
        self.serial+=1
        self.p.stdin.write((json.dumps({'execute':cmd,'id':self.serial,'arguments':args})+'\n').encode())
        self.p.stdin.flush()
        while True:
            r=self.receive()
            if r.get('id')==self.serial:
                ok('return' in r,r)
                return r['return']
    def capture(self,tag):
        ok(re.fullmatch('screen[0-9]{3,4}',tag),'screen name')
        path=self.workdir/(tag+'.ppm')
        self.command('screendump',filename=path.name)
        ok(path.resolve()==path and path.is_file() and path.stat().st_size<16*1024*1024,'virtual display')
        with (self.folder/(tag+'.png')).open('xb') as f:
            f.write(present(path.read_bytes()))
        print('frame',tag,path.stat().st_size)
        path.unlink()
def collect(blank,dest):
    ok(blank==blank.resolve() and blank.name=='data.ext4' and blank.parent.parent==Path('/dev/shm'),'temporary data')
    fs=sp.run(['e2fsck','-p',blank],capture_output=True)
    (dest/'test-fs.log').write_bytes(fs.stdout+fs.stderr)
    print('ephemeral filesystem',fs.returncode)
    for folder in ('/misc/logd','/tombstones'):
        listing=sp.run(['debugfs','-R','ls -p '+folder,blank],capture_output=True)
        (dest/(Path(folder).name+'.index')).write_bytes(listing.stdout+listing.stderr)
    # Read only named diagnostics from our new, isolated guest. Never inspect other storage.
    for name in ('/misc/logd/logcat','/misc/logd/logcat.1','/misc/logd/logcat.2','/misc/logd/logcat.3','/tombstones/tombstone_00','/tombstones/tombstone_01'):
        blob=sp.run(['debugfs','-R','cat '+name,blank],check=True,capture_output=True).stdout
        if blob and len(blob)<8*1024*1024:
            (dest/(Path(name).name+'.txt')).write_bytes(blob)
            print(name,len(blob))
def start(dest,duration,dir_,memory):
    ok(dest.resolve()==dest and dest.parent==work and re.fullmatch('trial[0-9]{2,3}',dest.name) and not dest.exists(),'trial')
    ok(os.getuid()!=0 and 5<=duration<=3600 and memory in (1024,1280,1536,1792,2048),'resource limits')
    info=json.loads((dir_/'vendor.json').read_text())
    vendor=dir_/'vendor.ext4';ram=dir_/'first.gz'
    ok(sha(vendor)==info['vendor'] and sha(ram)==info['ramdisk'] and sha(kernel)==kh==info['kernel'],'virtual boot files')
    ok(info['system']==C13 and thirteen.stat().st_size==454956*4096 and thirteen.resolve()==thirteen,'system identity')
    dest.mkdir()
    with tempfile.TemporaryDirectory(dir='/dev/shm') as tmp:
        t=Path(tmp)
        system=thirteen
        cache_readonly=os.environ.get('CTC_CACHE')=='1'
        prep=time.monotonic()
        if cache_readonly:
            ok(shutil.disk_usage(t).free>5600*(1<<20),'tmpfs space')
            def cache_file(path,name,h):
                import hashlib
                d=hashlib.sha256()
                copy=t/name
                ok(path.is_file() and path.resolve()==path and copy.parent==t,'cached image')
                with path.open('rb') as source,copy.open('xb') as out:
                    while True:
                        data=source.read(4*(1<<20))
                        if not data:break
                        out.write(data)
                        d.update(data)
                ok(d.hexdigest()==h and sha(copy)==h,'RAM copy')
                copy.chmod(0o400)
                return copy
            system=cache_file(thirteen,'system.ext4',C13)
            vendor=cache_file(vendor,'vendor.ext4',info['vendor'])
        prep=round(time.monotonic()-prep,3)
        args=['qemu-system-aarch64','-L',str(Path(os.environ['LHOST'])/'usr/share/qemu'),'-nodefaults','-no-user-config','-nic','none','-display','none',
            '-monitor','none','-serial','file:'+str(dest/'console.log'),'-qmp','stdio','-no-reboot','-machine','virt,gic-version=2,highmem=off',
            '-global','virtio-mmio.force-legacy=false','-accel','tcg,thread=multi','-cpu','cortex-a53','-smp','4','-m',str(memory)+'M',
            '-kernel',str(kernel),'-initrd',str(ram)]
        def attach(p,n,ro=True):
            ok(p.is_file() and p==p.resolve() and ',' not in str(p),n)
            args.extend(['-drive',f'file={p},if=none,id={n},format=raw'+(',readonly=on' if ro else ''),'-device','virtio-blk-device,drive='+n])
        attach(vendor,'vendor')
        for name,size in [('cache',256),('data',3072)]:
            from window.tempdisk import blank_disk
            marker=dir_/'data-mode.txt'
            use_quota=marker.exists() and marker.read_text()=='ext4-project-quota\n'
            blank=blank_disk(t,name,size,quota=use_quota)
            if name=='data' and os.environ.get('CTC_MEDIA_AOT')=='1':
                from window.media_cache import seed
                m=seed(blank,Path(os.environ['SC'])/'android13-art01/media02',C13)
                (dest/'media-cache.txt').write_text(m+'\n')
            attach(blank,name,False)
        attach(system,'system')
        flags='console=ttyAMA0,115200 consoleblank=0 vt.global_cursor_default=0 rdinit=/init panic=3 loglevel=7 androidboot.hardware=ctcvirt androidboot.console=ttyAMA0 '
        flags+='androidboot.fstab_suffix=ctcvirt androidboot.boot_devices=virtio-mmio androidboot.serialno=CTCLAB virtio_gpu.modeset=1 video=Virtual-1:540x960-32@60e'
        args+=['-device','virtio-keyboard-device','-device','virtio-tablet-device','-device','virtio-gpu-device,xres=540,yres=960,edid=on','-append',flags]
        properties=(dir_/'vendor-properties.txt').read_text().splitlines()
        if 'ro.sf.lcd_density=160' in properties:
            flags=flags.replace('540x960-32@60e','360x640-32@60e')
            args[args.index('virtio-gpu-device,xres=540,yres=960,edid=on')]='virtio-gpu-device,xres=360,yres=640,edid=on'
            args[-1]=flags
        cache_mb=int(os.environ.get('CTC_TB_MIB','0'))
        ok(cache_mb in (0,256,512,768,1024,1280,1536,1792),'bounded TCG cache')
        if cache_mb:
            args[args.index('tcg,thread=multi')]+=',tb-size='+str(cache_mb)
        (dest/'launch.json').write_text(json.dumps(dict(vendor=dir_.name,mem=memory,limit=duration,flags=flags,system=C13,kernel=kh,ram=info['ramdisk'],image=info['vendor'],ramcopy=cache_readonly,prepare=prep,tb_mib=cache_mb,media_opt=os.environ.get('CTC_MEDIA_AOT')=='1'),indent=2)+'\n')
        print('start',dest.name,dir_.name,memory,duration)
        start=time.monotonic();reason='exit'
        with (dest/'stderr.log').open('xb') as err:
            lib=Path(os.environ['LHOST'])/'usr/lib/x86_64-linux-gnu'
            env=dict(os.environ,QEMU_MODULE_DIR=str(lib/'qemu'),LD_LIBRARY_PATH=str(lib))
            if os.environ.get('CTC_GPIO','1')=='1':
                args=board(args,t,env)
                (dest/'button.txt').write_text('PL061 gpio-keys 3 KEY_POWER wakeup-source\n')
            p=sp.Popen(args,stdin=sp.PIPE,stdout=sp.PIPE,stderr=err,cwd=t,env=env)
            try:
                display=Display(p,dest,t)
                controls=Inputs(display,dest)
                previous=-5
                next_sample=start+86
                capture=[55,90,135,190,255,335,435,550,700,900]
                while p.poll() is None:
                    try:p.wait(timeout=.42)
                    except sp.TimeoutExpired:pass
                    if time.monotonic()-start>duration:
                        reason='time'
                        break
                    if p.poll() is None and controls.process():
                        reason='finished'
                        break
                    if p.poll() is None and capture and time.monotonic()-start>capture[0]:
                        when=capture.pop(0)
                        display.capture('screen%03d'%when)
                        if os.environ.get('CTC_JIT_INFO')=='1':
                            # Only aggregate QEMU translator counters. No guest memory or debugger.
                            counters=display.command('human-monitor-command',**{'command-line':'info jit'})
                            with (dest/('tcg-%03d.txt'%when)).open('x') as f:
                                f.write(counters.replace('\r',''))
                    if p.poll() is None and time.monotonic()>next_sample:
                        snapshot(dest=dest,data=t/'data.ext4')
                        next_sample=time.monotonic()+30
                    if time.monotonic()-previous<3:continue
                    previous=time.monotonic()
                    try:buf=(dest/'console.log').read_bytes()
                    except OSError as e:
                        if e.errno==61:continue
                        raise
                    if len(re.findall(rb"Service '(?:surfaceflinger|zygote|system_server)' \(pid \d+\) received signal (?:11|6)",buf))>=2:
                        reason='repeated crash'
                        break
                    if len(re.findall(rb"Service 'zygote' \(pid \d+\) received signal 9",buf))>=2:
                        reason='repeated framework restart'
                        break
            finally:
                if p.poll() is None:
                    p.terminate()
                    try:p.wait(timeout=10)
                    except sp.TimeoutExpired:p.kill();p.wait()
        summary=dict(seconds=round(time.monotonic()-start,1),rc=p.returncode,reason=reason,log=sha(dest/'console.log'))
        (dest/'result.json').write_text(json.dumps(summary)+'\n')
        print(summary)
        collect(t/'data.ext4',dest)
        print((dest/'stderr.log').read_text(errors='replace')[:177])
        print(*(l[:136] for l in (dest/'console.log').read_text(errors='replace').splitlines()[-3:]),sep='\n')
if __name__=='__main__':start(work/('trial'+sys.argv[1]),int(sys.argv[3]),work/('vendor'+sys.argv[2]),int(sys.argv[4]))

