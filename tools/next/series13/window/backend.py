"""Local binary protocol between the Python window and its own QEMU instance."""
from pathlib import Path
import re,json,struct,subprocess as sp,tempfile,threading,queue,sys,os,time,shutil,math,signal
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from guest import Guest,check,modes,ensure,read_volume
from frame import png,visible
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
def main(mode):
    check(mode in modes,'内存档位无效')
    threading.Thread(target=reader,daemon=True).start()
    send('S','verify')
    previous=-1
    def progress(done,size):
        nonlocal previous
        percent=done*100//size
        if percent!=previous:
            send('S','verify-'+str(percent))
            previous=percent
    with tempfile.TemporaryDirectory(prefix='virt13-',dir='/dev/shm') as tmp:
        src=ensure(stop,progress,Path(tmp))
        if stop.is_set():return
        send('S','disk')
        vm=Guest(src,Path(tmp),mode)
        try:
            phase=None;start=time.monotonic();check_at=frame_at=0
            last=None;interactive=False;ready=False
            volume='volume-wait';probe_at=0;wait_start=0
            while not stop.is_set():
                now=time.monotonic()
                check(vm.p.poll() is None,'QEMU 已停止')
                if now>=check_at:
                    status=vm.phase()
                    if status=='asleep':
                        ready=True
                    if status=='interactive':
                        ready=True
                        if not wait_start:wait_start=now
                        if volume!='volume-ok' and now>=probe_at:
                            current_volume=read_volume(Path(tmp))
                            if current_volume!='volume-wait':volume=current_volume
                            if volume=='volume-ok':send('S',volume)
                            probe_at=now+3.5
                        if volume!='volume-ok':
                            status=volume
                            check(now-wait_start<400,'未确认虚拟共享存储就绪，已关闭这次临时会话')
                        elif not interactive:status='drawing'
                    if status!=phase:
                        phase=status
                        send('S',status)
                    if not interactive:check(now-start<2400,'虚拟机冷启动超时')
                    check_at=now+(2.5 if interactive else .88)
                if now>=frame_at:
                    current=vm.frame()
                    if ready and phase=='drawing' and not interactive and visible(current):
                        interactive=True
                        phase='interactive'
                        last=None
                        send('S',phase)
                    if (vm.w,vm.h)==(544,960) and current!=last and (last is not None or len(set(current[32::47]))>5):
                        send('F',png(current));last=current
                    frame_at=now+(.20 if interactive else 1.35 if phase in ('system','booted') else 2.3)
                try:v=control.get(timeout=max(.002,min(.11,frame_at-time.monotonic())))
                except queue.Empty:continue
                if ((phase=='interactive' and interactive and (vm.w,vm.h)==(544,960))
                    or (ready and v==['key','power',False]) or v==['ping']):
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

