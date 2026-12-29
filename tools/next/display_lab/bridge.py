"""Fixed local process transport. No TCP, ADB or host devices."""
from pathlib import Path
import subprocess as sp,queue,threading,sys,os,re,json,struct,time,shutil
root=Path(__file__).resolve().parent
def args(mode):
    if mode not in ('setup','calculator','typing'):raise ValueError('启动项')
    if os.name=='nt':
        wsl=Path(os.environ['SystemRoot'])/'System32/wsl.exe'
        name=(root/'backend.py').as_posix()
        if not re.fullmatch('[a-zA-Z]:/[^\\r\\n]+',name):raise ValueError('请放在 Windows 本地磁盘上')
        script='/mnt/'+name[0].lower()+name[2:]
        return [str(wsl),'-d','Ubuntu','--exec','/usr/bin/python3','-IBu',script,mode]
    return [sys.executable,'-IBu',str(root/'backend.py'),mode]
class Reader:
    def __init__(self,mode):
        self.q=queue.Queue()
        self.lock=threading.Lock()
        self.frame=None
        self.errors=[]
        self.p=sp.Popen(args(mode),stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,
            creationflags=sp.CREATE_NO_WINDOW if os.name=='nt' else 0)
        self.closing=False
        threading.Thread(target=self.pump,daemon=True).start()
        threading.Thread(target=self.err,daemon=True).start()
    def err(self):
        for b in self.p.stderr:
            self.errors.append(b.replace(b'\0',b'').decode('utf-8','replace').strip()[:300])
            self.errors=self.errors[-5:]
    def pump(self):
        try:
            while True:
                h=self.p.stdout.read(5)
                if not h:break
                if len(h)!=5 or h[:1] not in (b'S',b'E',b'F'):raise ValueError('WSL 启动异常，请检查 Ubuntu 终端和安装指南。')
                n=struct.unpack('>I',h[1:])[0]
                if n>5*1024*1024:raise ValueError('数据长度')
                b=self.p.stdout.read(n)
                if len(b)!=n:raise ValueError('画面传输未完成')
                if h[0]==70:
                    if b[:8]!=b'\x89PNG\r\n\x1a\n' or len(b)<32:raise ValueError('图像格式')
                    w,height=struct.unpack('>II',b[16:24])
                    if w*height>1920**2 or max(w,height)>1920 or min(w,height)<8:raise ValueError('画面尺寸')
                    with self.lock:self.frame=(w,height,b)
                else:self.q.put((h[:1].decode(),b.decode('utf8','replace')))
        except (OSError,ValueError) as exc:
            self.q.put(('E',str(exc)))
            self.close()
        finally:
            self.q.put(('Q',''))
    def screen(self):
        with self.lock:
            out=self.frame;self.frame=None;return out
    def send(self,*args):
        if self.closing:return
        try:
            self.p.stdin.write((json.dumps(args)+'\n').encode('ascii'))
            self.p.stdin.flush()
        except (BrokenPipeError,ValueError,OSError):self.closing=True
    def close(self):
        if self.closing:return
        self.send('close');self.closing=True
        try:self.p.stdin.close()
        except (BrokenPipeError,ValueError,OSError):pass
