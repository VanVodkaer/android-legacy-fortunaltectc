"""检查模拟的 USB 回复和状态判定。未包含任何连接真机的路径。"""
from pathlib import Path
import sys,json,hashlib,tempfile
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import status
start='''model=SM-G5309W
product=fortunaltectc
loader=G5309WKEU1AOI1
fw=G5309WKEU1AOI1
build=11.4-Lite
recovery=
version=11
kernel=3.10.28
machine=armv7l
completed=1
zygote=running
reason=reboot,recovery-test
current=reboot,recovery-test
previous=reboot,recovery-test
up=102.49 210.33'''
second='''key=0
level=0
charge=100
temperature=251
supply=Full
up2=102.98 212.99
boots=31
  mWakefulness=Asleep
Display Power: state=OFF'''
fb='''fw=G5309WKEU1AOI1
recovery=3.7.0_9-0
kernel=3.10.28-g5309w-r-twrp-fb
machine=armv7l
up=102.49 210.33'''
def require(ok,test):
    if not ok:raise RuntimeError(test)
def tests():
    checked=[]
    def test(name,state='device',a=start,b=second,expected='android',checks=3):
        listing='List of devices attached\n'+('usbTEST42\t'+state+'\n' if state else '')+'\n'
        calls=[]
        def fake(*cmd):
            i=len(calls)
            calls.append(cmd)
            if i==0:
                require(cmd==('devices',),cmd)
                return listing
            require(cmd[0:3]==('-s','usbTEST42','shell') and len(cmd)==4,'wrong target')
            require('input keyevent' not in cmd[3] and not any(k in cmd[3] for k in ('setprop','reboot','screencap','/data/','settings put','/dev/block','kill','logcat','/cache/','getevent',' su ')),'unexpected command')
            if i==1:
                require(cmd[3]==status.identify,'id')
                return a
            require(i==2 and cmd[3].startswith(status.counters),'read')
            if expected in ('twrp','fb1','starting'):
                require('settings' not in cmd[3] and 'dumpsys' not in cmd[3],'services')
            return b
        r=status.snapshot(fake)
        require(expected==r['mode'] and len(calls)==checks,(name,r,len(calls)))
        require('usbTEST42' not in json.dumps(r),'identity')
        r.update(time='2026-12-27T04:19:59+08:00')
        status.rows(r);status.explain(r)
        checked.append(r)
        return r
    r=test('requested recovery but Android now')
    require(status.explain(r)[0]=='Android 已启动，屏幕休眠','role of old reason')
    require(status.explain(test('awake',b=second.replace('Asleep','Awake').replace('OFF','ON').replace('level=0','level=140')))[0]=='Android 已完成启动','awake')
    require('背光为零' in status.explain(test('panel',b=second.replace('Asleep','Awake').replace('OFF','ON')))[0],'panel')
    require('实体键按下' in status.explain(test('key',b=second.replace('key=0','key=1')))[1],'keys')
    require('实体键按下' in status.explain(test('panel-key',b=second.replace('OFF','ON').replace('key=0','key=1')))[1],'keys on')
    test('initializing',a=start.replace('completed=1','completed=0'),expected='starting')
    test('zygote missing',a=start.replace('zygote=running','zygote=stopped'),expected='starting')
    test('fb1',state='recovery',a=fb,expected='fb1')
    test('fb1-alt',state='device',a=fb,expected='fb1')
    test('old recovery',state='recovery',a=fb.replace('-twrp-fb','-twrp'),expected='twrp')
    test('old recovery held key',state='recovery',a=fb.replace('-twrp-fb','-twrp'),b=second.replace('key=0','key=1'),expected='twrp')
    test('wrong model',a=start.replace('SM-G5309W','SM-G530X'),expected='other',checks=2)
    test('wrong loader',a=start.replace('G5309WKEU1AOI1','G5309WNEW',1),expected='other',checks=2)
    test('unmatched revision',a=start.replace('11.4-Lite','11.2'),expected='other',checks=2)
    test('unknown recovery',a=fb.replace('3.7.0_9-0','3.0.0'),expected='other',checks=2)
    test('mode transition',state='recovery',expected='changed',checks=2)
    test('clock restarted',b=second.replace('102.98','3.75'),expected='changed')
    test('invalid time',a=start.replace('102.49','nan'),expected='changed')
    test('stale reading',b=second.replace('102.98','999.67'),expected='changed')
    safe=test('unstructured text',a=start.replace('reboot,recovery-test','HIDDEN'),b=second.replace('100','HIDDEN').replace('OFF','HIDDEN')+'\nprivate=HIDDEN')
    require('HIDDEN' not in json.dumps(safe) and safe['reason'] is None and safe['screen'] is None and safe['battery_percent'] is None,'unknown tokens')
    test('nodes absent',b='up2=103.0 340.77')
    for v,w in [('', 'none'),('offline','offline'),('unauthorized','unauthorized'),('authorizing','unauthorized'),('sideload','special'),('bootloader','special'),('device\nsecond\trecovery','many'),('device\nsecond\tno permissions','many')]:
        test(v,state=v,expected=w,checks=1)
    for s in ['emulator-5554','192.0.2.5:5555','abc+def']:
        require(status.evaluate_usb(s+'\tdevice')==(None,'other'),'target selection')
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'sample.json'
        status.save(r,p)
        try:status.save(safe,p)
        except FileExistsError:pass
        else:raise RuntimeError('overwrite')
        require(json.loads(p.read_bytes())==r,'reported data')
    print('PASS',len(checked),'state fixtures + 3 non-USB exclusions + file protection')
    return checked
def windows(cases):
    import tkinter as tk
    from window import Window,compare
    w=tk.Tk()
    w.withdraw()
    app=Window(w)
    for x in cases:
        app.display(x)
        w.update_idletasks()
        require(app.title.winfo_reqwidth()<=app.wrap+24,'headline')
        require(app.detail.winfo_reqheight()<147,'description')
        width=max(a.winfo_reqwidth() for a,b in app.lines)+max(b.winfo_reqwidth() for a,b in app.lines)
        require(width<app.wrap-35,'row too wide')
        require(w.winfo_reqheight()<=min(710,w.winfo_screenheight()-86),'window content '+str(w.winfo_reqheight()))
    require('变短' in compare(cases[0],dict(cases[0],uptime_s=2)),'reboot')
    require('计数不同' in compare(cases[0],dict(cases[0],boot_count=42)),'counter')
    require('没有倒退' in compare(cases[0],cases[0]),'same')
    w.destroy()
    print('PASS',len(cases),'hidden windows + 3 comparisons')
if __name__=='__main__':
    v=tests()
    if '--gui' in sys.argv:windows(v)
