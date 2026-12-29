"""Exercise a temporary display window over real binary WSL pipes without physical input."""
from pathlib import Path
import sys,os,queue,time,hashlib,subprocess as sp,json,zlib
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bridge import Reader
def run(mode,folder):
    folder.mkdir()
    r=Reader(mode); t0=time.monotonic()
    states=[];found=0
    def frame(n):
        nonlocal found
        try:
            while True:
                category,data=r.q.get_nowait()
                if category!='S':
                    raise RuntimeError((category,data,r.errors[-2:]))
                states.append(data)
                print(round(time.monotonic()-t0,2),data,flush=True)
                if data=='manual':raise RuntimeError('本轮未确认小企鹅按键已显示')
        except queue.Empty:pass
        new=r.screen()
        if new:
            w,h,b=new
            found+=1
            if found==1 or found%50==0:print('FRAME',found,w,h,len(b),flush=True)
            if w==544 and h==960 and len(b)>7000:(folder/(n+'.png')).write_bytes(b)
        if time.monotonic()-t0>2700:raise RuntimeError('smoke timeout')
    def wait(sec,name):
        end=time.monotonic()+sec
        while time.monotonic()<end:frame(name);time.sleep(.06)
    def tap(x,y):
        r.send('down',x,y);time.sleep(.15);r.send('up',x,y)
    def observe(name,read,minimum,maximum,stable=2):
        t=time.monotonic()
        prev=None;last=t
        p=folder/(name+'.png')
        while time.monotonic()-t<maximum:
            frame(name)
            now=time.monotonic()
            if p.is_file():
                b=p.read_bytes()
                data=zlib.decompress(b[41:-16])
                def region(l,r,u,v):
                    return b''.join(data[y*1633+l*3+1:y*1633+r*3+1] for y in range(u,v))
                result=read(region)
                if result!=prev:prev=result;last=now
                if result and now-last>stable and now-t>=minimum:
                    print(name,round(now-t,1),str(result)[:32],flush=True)
                    return result
            time.sleep(.24)
        raise RuntimeError('未确认界面更新 '+name+' '+str(prev))
    try:
        while 'interactive' not in states and 'ready' not in states:
            frame('startup');time.sleep(.09)
        wait(9,'initial')
        if not (folder/'initial.png').is_file() and (folder/'startup.png').is_file():
            (folder/'initial.png').write_bytes((folder/'startup.png').read_bytes())
        if mode=='typing':
            tap(164,846)
            # Wait for the IME to switch, then acknowledge each key only
            # after the candidate strip has changed and its popups are gone.
            def chinese(f):
                return hashlib.sha256(f(216,385,835,876)).hexdigest()[:12]=='5d17ba0c9cbf'
            observe('language',chinese,22,115)
            previous=''
            for i,(x,y) in enumerate([(380,790),(407,660),(326,722),(57,722),(461,660)]):
                def candidates(f):
                    strip=f(55,500,568,613)
                    token=hashlib.sha256(strip).hexdigest()[:16]
                    if token==previous or sum(x>187 for x in strip[::3])<60:return None
                    if not chinese(f):return None
                    if sum(x>175 for x in f(15,527,456,522)[::3])>40:return None
                    return token
                tap(x,y)
                previous=observe('candidate' if i==4 else 'key'+str(i+1),candidates,7,120,3.3)
            wait(6,'candidate')
            tap(286,846)
            observe('committed',lambda f:f(0,544,316,370).count(bytes.fromhex('7fe3c6'))>=60,5,135)
            b=(folder/'committed.png').read_bytes()
            raw=zlib.decompress(b[b.index(b'IDAT')+4:-16])
            assert len(raw)==(544*3+1)*960
            hits=raw[(544*3+1)*316:(544*3+1)*370].count(bytes.fromhex('7fe3c6'))
            print('PINYIN_COMMIT',hits,flush=True)
            if hits<60 or 'manual' in states:raise RuntimeError('没有确认你好')
        elif mode=='calculator':
            def full(f):
                grid=f(56,484,559,622)
                return grid.count(bytes.fromhex('a4f5b3'))>13500 and grid.count(bytes.fromhex('3b6569'))<80
            tap(333,369)
            observe('maximum',full,5,140)
        (folder/'states.json').write_text(json.dumps(dict(states=states,frames=found,secs=round(time.monotonic()-t0,1))))
    finally:
        r.close()
        print('EXIT',r.p.wait(timeout=110),r.errors[-2:])
if __name__=='__main__':run(sys.argv[1],Path(sys.argv[2]))
