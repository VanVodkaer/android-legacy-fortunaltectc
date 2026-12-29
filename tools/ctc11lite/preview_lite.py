"""Bench test for 11.3 Lite. Local-only, no screenshots, no photos, no network.
Test application has FLAG_SECURE. It emits numeric counters for 2 paths.
"""
from phone_lite import *
from watch_lite import details
import time
apk=ROOT/'work/r12/probe/probe.apk'
package='local.ctc.probe'
apk_hash='848bf2046b42e77b025f6e3aa74d8cda91462cfd19f652212d9dd822478e3604'
def closed():
    state=s("dumpsys media.camera|grep 'Device [01] is closed'|head -n2")
    return all('Device %d is closed'%i in state for i in (0,1))
def awake():
    return s("dumpsys power|grep 'mWakefulness='|head -1|cut -d= -f2")=='Awake'
def no_secure_lock():
    return s("dumpsys window policy|grep '^ *secure='|head -1")=='secure=false'
def keyguard():
    return s("dumpsys window policy|grep '^ *showing='|head -1")=='showing=true'
def wake():
    require(no_secure_lock(),'locked device')
    if not awake():s('input keyevent KEYCODE_WAKEUP');time.sleep(1.3)
    if keyguard():
        require(no_secure_lock(),'secure lock')
        s('input swipe 270 805 270 172 380');time.sleep(1.4)
    for _ in range(8):
        if awake() and not keyguard():return
        time.sleep(.55)
    raise RuntimeError('not ready')
def stats(rows):
    out={}
    for l in rows:
        m=re.fullmatch(r'(NV21|Texture) n=(\d+) fps=([.0-9-]+) k=(\d+) mean=([.0-9-]+) sd=([.0-9-]+) range=([.0-9-]+) varied=(\d+)',l.strip())
        if not m:continue
        out[m[1]]=dict(frames=int(m[2]),fps=float(m[3]),samples=int(m[4]),mean=float(m[5]),sd=float(m[6]),levels=m[7],varied=int(m[8]))
    return out
def main(name,sequence):
    require(re.fullmatch('[a-z0-9-]+',name) and not (L/('preview-'+name+'.json')).exists(),'fresh label')
    p.identified()
    require(s("getprop ro.ctc.revision")==rev and s('getprop sys.boot_completed')=='1','system')
    require(no_secure_lock() and closed(),'active camera or password')
    require(filehash(apk)==apk_hash and not s('pm list packages -u '+package),'installed package or wrong build')
    require(all(re.fullmatch('[01]-(640|1920)',x) for x in sequence),'modes')
    idle=not awake()
    report=dict(utc=stamp(),id=bootid(),apk=apk_hash,results=[],initial=details('before-preview'))
    require('Success' in p.raw('install','-g',str(apk),timeout=100),'installation')
    try:
        path=s('pm path '+package)
        require(re.fullmatch(r'package:/data/app/[~+a-zA-Z0-9./_=-]+/base.apk',path)
            and s('sha256sum '+path[8:]).split()[0]==apk_hash,'apk integrity')
        wake()
        for a in sequence:
            facing,size=a.split('-')
            require(awake() and not keyguard() and closed(),'busy')
            old=s("logcat -b main -d -s CTCProbe:I -v threadtime|grep 'result facing='|tail -1")
            start=s('am start -W -n local.ctc.probe/.Preview --ei facing '+facing+' --ei preferred '+size+' --ei secs 8',25)
            require('Status: ok' in start,'launch')
            deadline=time.monotonic()+15
            while time.monotonic()<deadline:
                time.sleep(1.3)
                row=s("logcat -b main -d -s CTCProbe:I -v threadtime|grep 'result facing='|tail -1")
                raw=s('logcat -b main -d -s CTCProbe:I -v raw|tail -8')
                if row and row!=old and raw.endswith('released'):break
            lines=raw.splitlines()
            mode=next((l.split()[0][9:] for l in reversed(lines) if l.startswith('selected=')),None)
            result={'test':a,'selected':mode,'ended':row!=old and 'result facing='+facing+' deadline' in row and raw.endswith('released'),'streams':stats(lines)}
            time.sleep(.9)
            result['closed']=closed()
            report['results'].append(result)
            print(stamp(),result,flush=True)
            require(result['closed'] and result['ended'],'HAL did not finish')
            require(mode=={'640':'640x480','1920':'1920x1080'}[size] and all(result['streams'].get(k,{}).get('frames',0)>24 for k in ('NV21','Texture')),'counters or resolution')
    finally:
        if 'package:'+package==s('pm list packages '+package):
            require('Success' in p.raw('uninstall',package),'remove local test app')
        report['removed']=not s('pm list packages '+package)
        if idle and awake() and not keyguard() and s("dumpsys window | grep 'mCurrentFocus=' |grep -cE 'launcher|trebuchet|Launcher|ctc.probe' || true")=='1':
            s('input keyevent KEYCODE_SLEEP')
            time.sleep(1.1)
        report['end']=details('after-preview')
        log('preview-'+name+'.json',report)
if __name__=='__main__':main(sys.argv[1],sys.argv[2:])

