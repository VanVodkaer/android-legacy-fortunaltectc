"""Offline checks: transport, real Tk decoding, viewport scaling, and input mapping."""
from pathlib import Path
import sys,zlib,hashlib,struct,time
folder=Path(__file__).resolve().parent
sys.path.insert(0,str(folder))
from frame import compact_frame,pixels,keys_painted,blank_field
def check(value,msg):
    if not value:raise RuntimeError(msg)
def raw(b):
    check(b[37:41]==b'IDAT' and struct.unpack_from('>II',b,16)==(544,960),'RGB frame')
    body=zlib.decompress(b[41:-16])
    check(len(body)==(544*3+1)*960,'frame size')
    return b''.join(body[y*(544*3+1)+1:(y+1)*(544*3+1)] for y in range(960))
def tovm(b):
    p=bytearray(raw(b));p[0::3],p[2::3]=p[2::3],p[0::3]
    return b'P6\n544 960\n255\n'+p
def main(samples,gui=False):
    if gui:
        import tkinter as tk
        from types import SimpleNamespace
        from viewer import App
        root=tk.Tk();root.withdraw()
        app=App(root)
        class Fake:
            def __init__(self):self.got=[]
            def send(self,*args):self.got.append(args)
    for f in samples:
        buf=f.read_bytes();src=raw(buf)
        before=time.perf_counter()
        for a,b in [(9,10),(4,5),(3,4),(2,3),(3,5),(1,2)]:
            ppm=compact_frame(buf,a,b)
            w,h,t=pixels(ppm)
            check((w,h)==((544*a+b-1)//b,(960*a+b-1)//b),'shape')
            for y in [0,1,7,h//2,h-1]:
                for x in range(w):
                    px=min(543,(2*x+1)*b//(2*a));py=min(959,(2*y+1)*b//(2*a))
                    n=3*(py*544+px);m=3*(y*w+x)
                    check(src[n:n+3]==t[m:m+3],(x,y,w,h))
            if gui:
                app.a=a;app.b=b;app.width=w;app.height=h
                app.drawn((544,960,buf))
                check((app.picture.width(),app.picture.height())==(w,h),'Tk size')
                root.update_idletasks()
                app.ready=True;app.task=Fake()
                app.pointer(SimpleNamespace(x=0,y=0),'down')
                app.pointer(SimpleNamespace(x=w-1,y=h-1),'up')
                check(app.task.got==[('down',0,0),('up',543,959)],'pointer mapping')
                app.task=None;app.ready=False
        print(f.name,'6 scales OK','keys',keys_painted(tovm(buf)),'field',blank_field(tovm(buf)),
              'elapsed=%.2fs'%(time.perf_counter()-before))
    if gui:app.quit()
if __name__=='__main__':
    main([Path(p) for p in sys.argv[1:] if p!='--gui'] or sorted((folder/'Evidence').glob('*.png')),'--gui' in sys.argv)
