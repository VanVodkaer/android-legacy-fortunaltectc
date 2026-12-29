"""Non-photographic rear camera meter. Only the locally built CAMERA-only APK."""
import re,sys,hashlib,time,json
from pathlib import Path
from phone_interfaces import safe,sh,p,filehash,sample,stamp,require
base=Path(__file__).resolve().parents[2]
app=base/'work/r12/optics/probe.apk'
known='f9076cbf0fe3564c36d356876651b97b21d78e41e64f89a148fc758c0b3595e0'
pkg='org.ctclab.optics'
def state():
    s=sh("dumpsys power|grep -E 'mWakefulness=|mLastUserActivityTime='|head -2")
    awake='mWakefulness=Awake' in s
    t=re.search(r'mLastUserActivityTime=(\d+) \((\d+) ms ago\)',s)
    require(t and (awake or 'mWakefulness=Asleep' in s),'unknown state')
    return awake,int(t[1]),int(t[2])
def lock():
    s=sh("dumpsys window policy|grep -E '^ *secure=|^ *showing='|head -2")
    require(re.search(r'^\s*secure=false$',s,re.M) and 'showing=' in s,'locked or unknown')
    return 'showing=true' in s
def closed():
    r=sh("dumpsys media.camera|grep -E 'Device [01] is closed'|head -2")
    return all(('Device %d is closed'%i) in r for i in (0,1))
def installed():
    s=sh('pm path '+pkg+' || true').removeprefix('package:')
    if not s:return None
    require(re.fullmatch(r'/data/app/[~+=a-zA-Z0-9._/\\-]+/base\.apk',s) and '..' not in s,'app path')
    return sh('sha256sum '+s).split()[0]
def run(label):
    require(re.fullmatch(r'rear[0-9]+',label) and filehash(app)==known,'sample')
    dest=app.parent/(label+'.json')
    require(not dest.exists() and not installed() and not sh('pm list packages -u '+pkg),'occupied')
    safe()
    awake,old,ms=state()
    require(not awake and ms>120000 and closed(),'busy')
    lock()
    marker=sh('cat /proc/sys/kernel/random/boot_id')
    report=dict(when=stamp(),app=known,before=sample())
    own=None
    require('Success' in p.raw('install','-g',str(app),timeout=90),'install')
    try:
        require(installed()==known and not state()[0] and closed(),'current app or idle')
        lock()
        sh('input keyevent KEYCODE_WAKEUP')
        time.sleep(1)
        if lock():
            sh('input swipe 270 805 270 172 380')
            time.sleep(1.1)
        awake,own,_=state()
        require(awake and not lock() and closed(),'foreground')
        start=sh('am start -W -n '+pkg+'/.Meter',timeout=25)
        require('Status: ok' in start,'start')
        time.sleep(1)
        own=state()[1]
        pid=sh('pidof '+pkg).strip()
        require(re.fullmatch(r'[0-9]+',pid),'camera meter pid')
        current=[]
        report['metrics']=current
        until=time.monotonic()+32
        while time.monotonic()<until:
            r=sh('logcat -d -b main --pid='+pid+' -s CTCOptics:I -v raw |tail -24')
            for line in r.splitlines():
                t=line.strip()
                if t.startswith(('begin','config ','phase=','applied=','end ')) and t not in current:
                    current.append(t)
            if any(t.startswith('end ') for t in current):break
            time.sleep(.82)
        else:raise RuntimeError('sample expired')
        require(current[0]=='begin' and current[1].startswith('config '),'missing initial telemetry')
        print('\n'.join(current))
        require(current[-1].startswith('end status=done '),'incomplete')
    finally:
        try:
            if installed()==known:
                require('Success' in p.raw('uninstall',pkg,timeout=60),'cleanup')
            report['removed']=not installed()
            awake,now,_=state()
            if awake and own is not None and now==own:sh('input keyevent KEYCODE_SLEEP');time.sleep(1)
            report.update(after=sample(),cameras_closed=closed(),same_boot=sh('cat /proc/sys/kernel/random/boot_id')==marker,sleeping=not state()[0])
            print('cleanup',report['removed'],report['cameras_closed'],report['same_boot'],report['sleeping'])
        finally:
            dest.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    require(report['cameras_closed'] and report['same_boot'] and report['removed'],'post-test')
if __name__=='__main__':run(sys.argv[1])
