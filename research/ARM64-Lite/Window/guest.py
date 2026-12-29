"""离线 Android 12L 测试窗口的 QEMU 后端，仅接受虚拟键盘和虚拟触控输入。"""
from pathlib import Path
import gzip,os,sys,hashlib,json,re,shutil,tempfile,subprocess as sp,time,threading,queue
def check(ok,why):
    if not ok:raise RuntimeError(why)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(*words):
    r=sp.run(words,stdout=sp.PIPE,stderr=sp.STDOUT)
    check(not r.returncode,(words[0],r.returncode,r.stdout[-350:]))
def tools(prefix):
    base=prefix.resolve()
    root=base/'usr'
    qemu=root/'bin/qemu-system-aarch64'
    check(qemu.is_file(),'请先准备本地 QEMU')
    modules=root/'lib/x86_64-linux-gnu/qemu'
    e=os.environ.copy()
    e.update(QEMU_MODULE_DIR=str(modules),LD_LIBRARY_PATH=str(modules.parent),LANG='C.UTF-8')
    return (str(qemu),str(root/'share/qemu'),e)
def boot_files(src,kernel):
    check(sha(src/'guest.json')=='ad810860be9579e68a9fefeb63db5692a138dcc90289627c6e881d8f875f0c87','需使用配套的桌面实验镜像')
    rec=json.loads((src/'guest.json').read_bytes())
    check(rec['source']=='a53' and rec['arch']=='arm64' and rec['sdk']==32,'需要专用 64 位实验镜像')
    check(rec['guest_system']==rec['sha256']['system.ext4'],'系统盘版本不符')
    for n in ('system.ext4','first.gz','Weichi64.apk','TestInput.apk'):
        check(sha(src/n)==rec['sha256'][n],n+' 文件校验不通过')
    check(sha(kernel)=='fce3b364cf98c94663ba227ce162b63525adaa52345b3ddffe80b587b1541a24','专用显示内核不匹配')
    check(os.getuid()!=0 and ',' not in str(src),'请在普通 Linux 用户及不含逗号的路径下运行')
    return rec

class Guest:
    def __init__(self,src,kernel,sysroot,work,mode='setup',multi=False):
        self.src=src.resolve()
        self.meta=boot_files(self.src,kernel)
        self.directory=work.resolve()
        self.directory.mkdir(mode=0o700,parents=True,exist_ok=False)
        self.trace=self.directory/'console.log'
        self.messages=queue.Queue()
        self.pointer=False;self.events=[]
        self.p=None
        self.seq=0;self.got_video=False
        qemu,share,env=tools(sysroot)
        check(mode in ('setup','test','typing','calculator'),'启动方式')
        check(',' not in str(self.directory),'临时目录包含逗号')
        with gzip.open(kernel,'rb') as stream:image=stream.read(32*2**20)
        check(image[56:60]==b'ARM\x64' and len(image)<32*2**20,'ARM64 镜像头')
        (work/'Image').write_bytes(image)
        seed=work/'seed/local/tmp/ctc-lab-apps'
        seed.mkdir(parents=True)
        (seed/'Desktop').write_text(mode+'\n')
        for n in (['Weichi64.apk','TestInput.apk'] if mode=='test' else ['Weichi64.apk'] if mode=='calculator' else ['TestInput.apk'] if mode=='typing' else []):
            shutil.copyfile(src/n,seed/n);(seed/n).chmod(0o644)
        args=[qemu,'-L',share,'-nodefaults','-no-user-config','-display','none','-nic','none','-no-reboot',
              '-serial','file:console.log','-monitor','none','-qmp','stdio','-machine','virt,gic-version=2,highmem=off',
              '-global','virtio-mmio.force-legacy=false','-cpu','cortex-a53','-smp','4','-m','1024M','-kernel','Image','-initrd',str(self.src/'first.gz')]
        if multi:args+=['-accel','tcg,thread=multi']
        else:args+=['-accel','tcg,thread=single','-icount','shift=0,align=off,sleep=off','-rtc','clock=vm']
        for n,mb in [('cache',256),('data',3072)]:
            f=work/(n+'.ext4')
            with f.open('xb') as h:h.truncate(mb*1024*1024)
            extra=['-d',work/'seed'] if n=='data' else []
            run('mke2fs','-q','-F','-t','ext4',*extra,'-L',n,'-b','4096','-m','0','-O','^64bit,^metadata_csum,^metadata_csum_seed,^orphan_file',f)
            args+=['-drive','file='+f.name+',if=none,id='+n+',format=raw','-device','virtio-blk-device,drive='+n]
        args+=['-drive','file='+str(self.src/'system.ext4')+',if=none,id=system,format=raw,readonly=on',
               '-device','virtio-blk-device,drive=system','-device','virtio-keyboard-device','-device','virtio-tablet-device',
               '-device','virtio-gpu-device,xres=540,yres=960,edid=on',
               '-append','console=ttyAMA0,115200 consoleblank=0 vt.global_cursor_default=0 rdinit=/init panic=3 loglevel=7 androidboot.hardware=ctcvirt androidboot.console=ttyAMA0 '
               'androidboot.fstab_suffix=ctcvirt androidboot.boot_devices=virtio-mmio androidboot.serialno=CTCLAB virtio_gpu.modeset=1 video=Virtual-1:540x960-32@60e']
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
        log=self.trace.read_bytes() if self.trace.exists() else b''
        for mark,state in [(b'Kernel panic','kernel_failed'),(b'CTC_LAB_PROBE_FINISHED','ready'),(b'CTC_DESKTOP_READY','interactive'),(b'CTC_DESKTOP_WAIT_IME','keyboard'),(b'CTC_DESKTOP_CONFIG','configure'),(b'CTC_LAB_FCITX','typing'),
            (b'CTC_LAB_WEICHI','calculator'),(b'CTC_LAB_ID_READY','welcome'),(b'CTC_BOOTCOMPLETE=1','booted'),
            (b'Entered the Android system server','system'),(b'Zygote','art'),(b'virtio_gpudrmfb','gpu'),(b'Linux version','kernel')]:
            if mark in log:return state
        return 'start'

def verify(src,kernel,sysroot,work,limit=2700,mode='setup',multi=False):
    vm=Guest(src,kernel,sysroot,work,mode,multi=multi)
    last=None;collected=set();ts=None;sent=False
    try:
        until=time.monotonic()+limit
        while time.monotonic()<until:
            stage=vm.phase()
            check(stage!='kernel_failed','内核运行失败')
            check(b'failed to open framebuffer device: No such file' not in vm.trace.read_bytes(),'无法打开显示设备')
            data=vm.frame()
            colors=len(set(data[16::17]))
            state=(stage,vm.w,vm.h)
            if last!=state:print(round(time.monotonic()-vm.born,1),state,colors,flush=True);last=state
            if stage not in collected and colors>=12:
                (work/(stage+'.ppm')).write_bytes(data);collected.add(stage)
            if mode=='test' and stage=='interactive' and not sent and colors>=12:
                vm.point('down',333,369)
                time.sleep(.09)
                vm.point('up',333,369)
                sent=True
                print('QMP absolute touch sent',flush=True)
            if stage=='ready':
                ts=ts or time.monotonic()
                if time.monotonic()-ts>=8:
                    (work/'last.ppm').write_bytes(data)
                    log=vm.trace.read_bytes()
                    check(b'Mismatched fingerprints' not in log and b'CTC_DESKTOP_EXIT=0' in log,'虚拟设备初始化异常')
                    check(b'FATAL EXCEPTION' not in log and b'Fatal signal' not in log,'虚拟服务异常退出')
                    check(mode!='test' or (sent and b'CTC_DESKTOP_TOUCH_OK' in log),'没有收到触控响应')
                    check(colors>=12 and (vm.w,vm.h)==(544,960),'显示规格或颜色不正确')
                    print('PASS DISPLAY',vm.w,vm.h,colors,sha(work/'last.ppm'),flush=True)
                    return
            time.sleep(3)
        raise RuntimeError('冷启动超时')
    finally:vm.close()
if __name__=='__main__':
    verify(*map(Path,sys.argv[1:5]),int(sys.argv[5]),sys.argv[6],sys.argv[7:]==['--multi'])
