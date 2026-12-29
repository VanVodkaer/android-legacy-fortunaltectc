"""A short-lived command queue, restricted to the window of a single virtual guest."""
from pathlib import Path
import re,os,time,sys,json
from policy import ok,work
keys=r'[a-z0-9]|spc|ret|backspace|tab|esc|up|down|left|right|delete|dot|minus|comma|slash|power|home|menu|back|ctrl|meta_l|f[1-9]'
def validate(action):
    ok(isinstance(action,list) and len(action)<=8,'batch')
    for task in action:
        ok(isinstance(task,list) and 1<=len(task)<=5,'task')
        op,*args=task
        if op in ('tap','slide'):
            ok(len(args)==(2 if op=='tap' else 4) and all(type(i)==int and 0<=i<(960 if j%2 else 544) for j,i in enumerate(args)),'coordinates')
        elif op=='key':ok(len(args)==1 and re.fullmatch(keys,args[0]),'key')
        elif op=='wait':ok(len(args)==1 and type(args[0])==int and 0<=args[0]<=8000,'wait')
        elif op=='text':ok(len(args)==1 and re.fullmatch('[a-z0-9]{1,20}',args[0]),'keyboard')
        elif op=='snap':ok(len(args)==1 and type(args[0])==int and 1000<=args[0]<=9999,'capture')
        elif op=='finish':ok(not args,'finish')
        elif op=='button':ok(not args,'button')
        else:raise ValueError('not a display command')
class Inputs:
    def __init__(self,display,path):
        self.display=display
        self.folder=path/'controls'
        self.folder.mkdir()
        self.started=time.monotonic()
        self.last=0
    def point(self,phase,x,y):
        events=[dict(type='abs',data=dict(axis=a,value=round(32767*p/(w-1)))) for a,p,w in [('x',x,544),('y',y,960)]]
        if phase!='move':events.append(dict(type='btn',data=dict(button='touch',down=phase=='down')))
        self.display.command('input-send-event',events=events)
    def key(self,k):
        self.display.command('send-key',keys=[dict(type='qcode',data=k)],**{'hold-time':68})
    def process(self):
        if time.monotonic()-self.started<0.15:return False
        self.started=time.monotonic()
        src=self.folder/('%04d.json'%(self.last+1))
        if not src.is_file():return False
        ok(not src.is_symlink() and src.stat().st_size<=1200 and src==src.resolve(),'message')
        msg=json.loads(src.read_bytes())
        validate(msg)
        self.last+=1
        done=False
        for op,*args in msg:
            if op=='tap':
                self.point('down',*args);time.sleep(.13);self.point('up',*args)
            elif op=='slide':
                x,y,a,b=args
                self.point('down',x,y)
                for j in range(1,13):
                    time.sleep(.035)
                    self.point('move',round(x+(a-x)*j/12),round(y+(b-y)*j/12))
                self.point('up',a,b)
            elif op=='key':self.key(args[0])
            elif op=='button':self.display.command('system_powerdown')
            elif op=='text':
                for k in args[0]:self.key(k);time.sleep(.25)
            elif op=='wait':time.sleep(args[0]/1000)
            elif op=='snap':self.display.capture('screen%04d'%args[0])
            elif op=='finish':done=True
        src.with_suffix('.ok').write_text('ok\n')
        return done
def post(n,tasks):
    ok(re.fullmatch(r'[0-9]{2,3}',n),'trial')
    validate(tasks)
    path=work/('trial'+n)/'controls'
    ok(path.resolve()==path and path.is_dir() and not (path.parent/'result.json').exists(),'not active')
    num=max([0]+[int(p.stem) for p in path.glob('????.json') if p.stem.isdecimal()])+1
    ok(num<=9999,'request limit')
    tmp=path/('%04d.tmp'%num)
    with tmp.open('x') as f:json.dump(tasks,f)
    tmp.rename(tmp.with_suffix('.json'))
    print(num)
if __name__=='__main__':post(sys.argv[1],json.loads(sys.argv[2]))

