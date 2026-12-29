"""Local binary protocol between the Python window and its own QEMU instance."""
from pathlib import Path
import re,json,struct,subprocess as sp,tempfile,threading,queue,sys,os,time,shutil,math,signal
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from install import ensure,restore,check,base,lab,earlier
from guest import Guest
from frame import png,keys_painted
stop=threading.Event()
control=queue.Queue(96)
def send(category,value):
    if isinstance(value,str):value=value.encode('utf-8')
    check(len(value)<5*1024*1024,'帧过大')
    wire=sys.stdout.buffer
    wire.write(category.encode('ascii')+struct.pack('>I',len(value)))
    wire.write(value)
    wire.flush()
def reader():
    try:
        pending=b''
        while not stop.is_set():
            while b'\n' not in pending:
                if len(pending)>320:return
                more=os.read(sys.stdin.fileno(),321)
                if not more:return
                pending+=more
            data,pending=pending.split(b'\n',1)
            if len(data)>320:return
            v=json.loads(data)
            if v==['close']:return
            if not isinstance(v,list) or not v:continue
            if v[0]=='move' and control.qsize()>10:continue
            try:control.put(v,timeout=.75)
            except queue.Full:continue
    finally:stop.set()
def act(vm,v):
    if v==['ping']:
        send('S','alive')
        return
    if len(v)==3 and v[0] in ['down','move','up']:
        if not all(type(n)==int for n in v[1:]):return
        if v[0]!='down' and not vm.pointer:return
        if 0<=v[1]<vm.w and 0<=v[2]<vm.h:vm.point(*v)
    elif len(v)==3 and v[0]=='key' and type(v[1])==str and type(v[2])==bool:
        vm.key(v[1],v[2])
def main(mode,gui=True):
    check(mode in ['setup','calculator','typing'],'启动模式无效')
    if gui:threading.Thread(target=reader,daemon=True).start()
    send('S','verify')
    src=ensure()
    if stop.is_set():return
    send('S','disk')
    tools=lab/'sysroot'
    if not (tools/'usr/bin/qemu-system-aarch64').is_file():tools=Path('/')
    check(shutil.which('mke2fs') and shutil.which('e2fsck'),'需要 Linux e2fsprogs')
    check(shutil.disk_usage(base).free>5*2**30,'请给 WSL 留出 5 GiB 运行空间')
    base.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base,prefix='ctc-display-session-') as temp:
        multi=len(os.sched_getaffinity(0))>=6
        d=restore(src,Path(temp)/"disk")
        vm=Guest(d,earlier/'Image.gz',tools,Path(temp)/'runtime',mode,multi=multi)
        try:
            phase=None;last=None;frame_at=0;check_at=0;interactive=False;start=time.monotonic()
            first_ime=None;painted=None
            while not stop.is_set():
                now=time.monotonic()
                if now>=check_at:
                    s=vm.phase()
                    if s in ['ready','interactive'] and mode=='typing' and not interactive:
                        trace=vm.trace.read_bytes()
                        check(b'CTC_DESKTOP_READY' in trace and b'CTC_DESKTOP_KEYS_PAINTED' in trace,'小企鹅在本次冷启动中未能显示，请关闭后重试。')
                        current=vm.frame()
                        first_ime=first_ime or now
                        if keys_painted(current):
                            painted=painted or now
                            if now-painted<7:s='keyboard'
                        else:
                            painted=None
                            if now-first_ime<60:s='keyboard'
                            else:s='manual'
                    if s in ('ready','interactive','manual') and not interactive:
                        trace=vm.trace.read_bytes()
                        mem=re.search(rb'CTC_RAM_KIB (\d+) (\d+) (\d+)',trace)
                        check(mem and b'Adding 393212k swap on /dev/block/zram0' in trace,'未确认虚拟压缩内存，结束本次实验。')
                        total,stored,available=map(int,mem.groups())
                        check(total==393212 and 0<=stored<=total and 0<available<=1048576,'虚拟内存读数超出范围')
                        send('S','ram-%d-%d-%d'%(total,stored,available))
                    if s!=phase:
                        phase=s
                        send('S',phase)
                    check(phase!='kernel_failed','虚拟内核未能启动')
                    if phase in ['ready','interactive','manual']:
                        log=vm.trace.read_bytes()
                        check(b'CTC_DESKTOP_READY' in log and b'Mismatched fingerprints' not in log,'演示程序未正常就绪')
                        interactive=True
                    if not interactive:check(now-start<3400,'冷启动超时')
                    check_at=now+(1.8 if interactive else .8)
                check(vm.p.poll() is None,'QEMU 已停止')
                if now>=frame_at:
                    data=vm.frame()
                    if data!=last and (last is not None or len(set(data[32::31]))>6):
                        send('F',png(data)); last=data
                    frame_at=now+(.21 if interactive else .60 if phase in ['booted','configure','welcome','keyboard'] else 2.5)
                try:v=control.get(timeout=max(.001,min(.1,frame_at-time.monotonic())))
                except queue.Empty:continue
                if interactive or v==['ping']:
                    act(vm,v)
                    if v[0]!='move':frame_at=min(frame_at,now+.08)
        finally:
            vm.close()
    send('S','stopped')
if __name__=='__main__':
    for sig in [signal.SIGINT,signal.SIGTERM]:signal.signal(sig,lambda *_:stop.set())
    try:main(sys.argv[1])
    except BrokenPipeError:sys.exit(0)
    except Exception as e:
        try:send('E',str(e)[:350])
        except BrokenPipeError:pass
        sys.exit(1)
