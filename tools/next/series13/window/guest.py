"""No real Android or host devices, external network, forwarded ports, or disk writes to the OS images."""
from pathlib import Path
import hashlib,json,os,queue,re,shutil,subprocess as sp,sys,threading,time
here=Path(__file__).resolve().parent
host=Path.home()/'g5309w/lab/sysroot/usr'
modes={'small':1024,'normal':1536,'large':2048}
def check(condition,msg):
    if not condition:raise RuntimeError(msg)
def mount_phase(raw):
    # Only Android's own system-server result for user 0 counts as completion.
    has=b'StorageManagerService: Mounted volume VolumeInfo{emulated;0}:'
    retry=b'StorageManagerService: Failed to mount volume VolumeInfo{emulated;0}:'
    p,q=raw.rfind(has),raw.rfind(retry)
    if p>q:return 'volume-ok'
    if q>=0:return 'volume-retry'
    return 'volume-wait'
def read_volume(directory):
    # The temporary Android partition contains only synthetic state from this session.
    # Read logcat through debugfs without a write handle. No host/device logs or external media.
    path=directory/'data.ext4'
    check(directory.parent==Path('/dev/shm') and directory.name.startswith('virt13-')
          and path==path.resolve() and path.is_file() and path.stat().st_nlink==1
          and path.stat().st_uid==os.getuid() and path.stat().st_size==3072*2**20,
          '临时数据盘不符合启动配置')
    for ext in ['', '.1','.2','.3']:
        try:
            result=sp.run(['/usr/sbin/debugfs','-R','cat /misc/logd/logcat'+ext,path],
                          stdin=sp.DEVNULL,capture_output=True,timeout=2,env={'LANG':'C'})
        except sp.TimeoutExpired:return 'volume-wait'
        if result.returncode:continue
        phase=mount_phase(result.stdout.replace(b'\0',b''))
        if phase!='volume-wait':return phase
    return 'volume-wait'
def sha(p):
    with p.open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def ensure(stop,callback,work):
    check(sys.platform=='linux' and os.getuid()!=0,'请用本机 Ubuntu 的普通用户运行')
    manifest=json.loads((here/'manifest.json').read_text(encoding='utf-8'))
    root=here.parent/'Images'
    if not root.exists():root=Path('/mnt/d/SM-G5309W-Android13-Lab/Images')
    check(root.is_dir() and root.resolve()==root and ',' not in str(root),'没有找到 D 盘的虚拟镜像目录')
    check(host.resolve()==host and host.is_dir(),'未找到本机 Ubuntu 的 QEMU 环境')
    exe=host/'bin/qemu-system-aarch64'
    check(sha(exe)=='9dc32916240bd459aab53fc94a0485b6474055f73881152b8c4ccf43404ae531','QEMU 可执行文件已变更')
    check(set(manifest)=={'Image','first.gz','system.ext4','vendor.ext4'},'镜像清单格式错误')
    check(work.parent==Path('/dev/shm') and work==work.resolve() and work.is_dir(),'临时磁盘路径')
    size_needed=sum(x[0] for x in manifest.values())+3600*2**20
    check(shutil.disk_usage(work).free>size_needed,'请先关闭另一台虚拟机，临时内存盘需要约 5.5 GiB 可用空间')
    copy=work/'boot'
    copy.mkdir(mode=0o700)
    for name,(size,h) in sorted(manifest.items()):
        p=root/name
        check(p.is_file() and p==p.resolve() and p.stat().st_size==size,'镜像不存在或大小有误，'+name)
        digest=hashlib.sha256()
        cached=copy/name
        with p.open('rb') as f,cached.open('xb') as out:
            while True:
                if stop.is_set():return None
                b=f.read(4*1024**2)
                if not b:break
                digest.update(b)
                out.write(b)
                if name=='system.ext4':callback(f.tell(),size)
        cached.chmod(0o400)
        check(digest.hexdigest()==h and sha(cached)==h,'镜像校验失败，'+name)
    for name in ['mke2fs','debugfs']:check(Path('/usr/sbin',name).is_file(),'需要 Ubuntu 的 e2fsprogs 工具包')
    check(shutil.disk_usage('/dev/shm').free>3600*1024**2,'虚拟机的临时内存盘空间不足')
    return copy
def arguments(src,work,mode):
    check(mode in modes and work.resolve()==work and work.parent==Path('/dev/shm'),'启动参数')
    args=[str(host/'bin/qemu-system-aarch64'),'-L',str(host/'share/qemu'),'-nodefaults','-no-user-config','-nic','none',
          '-display','none','-monitor','none','-serial','file:console.log','-qmp','stdio','-no-reboot',
          '-machine','virt,gic-version=2,highmem=off','-global','virtio-mmio.force-legacy=false','-accel','tcg,thread=multi,tb-size=768',
          '-cpu','cortex-a53','-smp','4','-m',str(modes[mode])+'M','-kernel',str(src/'Image'),'-initrd',str(src/'first.gz')]
    def attach(p,n,ro=True):
        check(p.is_file() and p==p.resolve() and ',' not in str(p),'磁盘路径')
        args.extend(['-drive',f'file={p},if=none,id={n},format=raw'+(',readonly=on' if ro else ''),'-device','virtio-blk-device,drive='+n])
    attach(src/'vendor.ext4','vendor')
    for name,size in [('cache',256),('data',3072)]:
        from tempdisk import blank_disk
        blank=blank_disk(work,name,size)
        attach(blank,name,False)
    attach(src/'system.ext4','system')
    flags='console=ttyAMA0,115200 consoleblank=0 vt.global_cursor_default=0 rdinit=/init panic=3 loglevel=7 androidboot.hardware=ctcvirt androidboot.console=ttyAMA0 '
    flags+='androidboot.fstab_suffix=ctcvirt androidboot.boot_devices=virtio-mmio androidboot.serialno=CTCLAB virtio_gpu.modeset=1 video=Virtual-1:540x960-32@60e'
    args+=['-device','virtio-keyboard-device','-device','virtio-tablet-device','-device','virtio-gpu-device,xres=540,yres=960,edid=on','-append',flags]
    return args
class Guest:
    def __init__(self,src,work,mode):
        self.directory=work
        self.trace=work/'console.log'
        self.messages=queue.Queue()
        self.pointer=False;self.events=[]
        self.p=None;self.seq=0;self.w=544;self.h=960
        args=arguments(src,work,mode)
        lib=host/'lib/x86_64-linux-gnu'
        env=dict(PATH='/usr/local/bin:/usr/bin:/bin',HOME=str(work),LANG='C.UTF-8',QEMU_MODULE_DIR=str(lib/'qemu'),LD_LIBRARY_PATH=str(lib))
        from wake import board
        args=board(args,work,env)
        self.last_power=-100
        self.born=time.monotonic()
        self.errors=work/'emulator.log'
        with self.errors.open('wb') as err:
            self.p=sp.Popen(args,cwd=work,env=env,stdin=sp.PIPE,stdout=sp.PIPE,stderr=err)
        def reader():
            try:
                for ln in self.p.stdout:
                    self.messages.put(json.loads(ln))
            finally:self.messages.put(None)
        threading.Thread(target=reader,daemon=True).start()
        try:
            check('QMP' in self.recv(25),'QMP')
            self.request('qmp_capabilities')
            check(self.request('query-status').get('running'),'模拟器没有开始执行')
        except BaseException:
            self.close();raise
    def recv(self,timeout):
        try:msg=self.messages.get(timeout=timeout)
        except queue.Empty:raise RuntimeError('模拟器响应超时')
        if msg is None:raise RuntimeError('模拟器退出 '+self.errors.read_text(errors='replace')[-420:])
        return msg
    def request(self,name,**kwargs):
        self.seq+=1
        self.p.stdin.write((json.dumps(dict(execute=name,arguments=kwargs,id=self.seq))+'\n').encode())
        self.p.stdin.flush()
        until=time.monotonic()+28
        while True:
            r=self.recv(max(.01,until-time.monotonic()))
            if 'event' in r:
                self.events.append(r['event']);continue
            check(r.get('id')==self.seq and 'return' in r,(name,r.get('error')))
            return r['return']
    def frame(self):
        f=self.directory/'screen.ppm'
        self.request('screendump',filename=f.name)
        check(f.is_file() and f.stat().st_size<=12*1024*1024,'画面不完整')
        data=f.read_bytes();f.unlink()
        m=re.match(b'P6\\s+(\\d+)\\s+(\\d+)\\s+255\\s',data)
        check(m is not None and int(m[1])*int(m[2])*3==len(data)-m.end(),'PPM')
        self.w,self.h=int(m[1]),int(m[2])
        return data
    def point(self,kind,x,y):
        check(kind in ('down','move','up') and 0<=x<self.w and 0<=y<self.h,'触控坐标')
        keys=[dict(type='abs',data=dict(axis=axis,value=round(32767*v/(o-1)))) for axis,v,o in [('x',x,self.w),('y',y,self.h)]]
        if kind in ('down','up'):
            keys.append(dict(type='btn',data=dict(button='touch',down=kind=='down')))
        self.request('input-send-event',events=keys)
        self.pointer=kind!='up'
    def key(self,q,shift=False):
        check(re.fullmatch(r'[a-z0-9]|spc|ret|backspace|tab|esc|up|down|left|right|delete|dot|minus|comma|slash|power',q),'不支持的按键')
        if q=='power':
            now=time.monotonic()
            if now-self.last_power>2.5:
                self.last_power=now
                # On QEMU arm virt this pulses PL061 GPIO 3 and only affects this guest.
                self.request('system_powerdown')
            return
        events=[dict(type='qcode',data=n) for n in (['shift',q] if shift else [q])]
        self.request('send-key',keys=events,**{'hold-time':65})
    def close(self):
        if self.p is not None and self.p.poll() is None:
            try:
                self.p.stdin.write(b'{"execute":"quit"}\n');self.p.stdin.flush()
                self.p.wait(timeout=5)
            except (OSError,sp.TimeoutExpired):
                self.p.terminate()
                try:self.p.wait(timeout=3)
                except sp.TimeoutExpired:self.p.kill();self.p.wait()
    def phase(self):
        trace=self.trace.read_bytes() if self.trace.is_file() else b''
        check(len(trace)<16*1024*1024,'虚拟机日志异常增长')
        check(b'Kernel panic' not in trace,'虚拟内核在启动中停止')
        check(not re.search(rb"Service '(zygote|surfaceflinger)' \(pid \d+\) received signal (6|9|11)",trace),'虚拟机在启动过程中重启了系统服务')
        if b'processing action (sys.boot_completed=1)' in trace:
            check(b'Adding 393212k swap on /dev/block/zram0' in trace,'虚拟压缩内存未启用')
            if trace.rfind(b'PM: suspend entry')>trace.rfind(b'PM: suspend exit'):return 'asleep'
            return 'interactive'
        for token,phase in [(b"Service 'bootanim'",'booted'),(b'zygote-start','system'),(b'Loading SELinux policy','art'),
                            (b'Compiling SELinux policy','art'),(b'fb0: virtio_gpudrmfb','gpu'),(b'Linux version','kernel')]:
            if token in trace:return phase
        return 'start'

