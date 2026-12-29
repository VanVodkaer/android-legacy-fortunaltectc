"""Non-personal local text-input acceptance check. Only counters are retained."""
from preview_lite import p,s,require,ROOT,L,filehash,awake,no_secure_lock,keyguard,wake,time,stamp,bootid,log
import re,sys,json
from pathlib import Path
from fcitx import component,package,profiles
test='local.ctc.imetest'
apk=ROOT/'work/r12/imetest/probe.apk'
def stats():
    lines=s('logcat -d -b main -s CTCInputTest:I -v raw|tail -30')
    lines=lines.split('BEGIN')[-1]
    return [x.strip() for x in lines.splitlines() if re.fullmatch(r'(?:visible bottom=[0-9]+ width=[0-9]+ arch=(?:32|64)|edit nonempty=(?:true|false) composing=(?:true|false) correct=(?:true|false)|PINYIN_COMMIT_OK)',x.strip())]
def ready():
    require(s("dumpsys window|grep 'mCurrentFocus='|grep -cF 'local.ctc.imetest/local.ctc.imetest.TestInput' || true")=='1','test box is no longer focused')
    require(s("dumpsys input_method|grep -Ec 'mCur(Id|MethodId)=org.fcitx.fcitx5.android/' || true")!='0','Fcitx is inactive')
def tap(k,x,y):
    require(18<=x<=520 and k+10<=y<=935,'bounds')
    return 'input tap '+str(x)+' '+str(y)
def commit(seq):
    ready()
    for cmd in seq:
        require(re.fullmatch('input (?:tap [0-9]+ [0-9]+|text nihao|keyevent KEYCODE_SPACE)',cmd),'controlled input')
        s("if dumpsys window|grep 'mCurrentFocus='|grep -qF 'local.ctc.imetest/local.ctc.imetest.TestInput'; then "+cmd+";else exit 50;fi",12)
        time.sleep(.16)
    time.sleep(1.1)
def main(label,mode):
    p.identified()
    require(re.fullmatch('[a-z0-9-]+',label) and not (L/('ime-'+label+'.json')).exists(),'new label')
    require(s('getprop ro.ctc.revision') in ('11.3-Lite','11.4-Lite') and s('getprop sys.boot_completed')=='1' and no_secure_lock(),'device')
    require(s('settings get secure default_input_method')==component,'original selection')
    require(not s('pm list packages -u '+test),'existing diagnostic')
    path=s('pm path '+package)[8:]
    require(re.fullmatch(r'/(?:data/app|system/product/app|product/app)/[~+a-zA-Z0-9./_=-]+\.apk',path) and '..' not in path and s('sha256sum '+path).split()[0]==profiles['arm'][2],'app version')
    require(filehash(apk)=='b9d1e56f2a86b37f38549572ab8772fd62c304c6730639625bb95c4be3d1ec2d','test build')
    idle=not awake()
    result=dict(utc=stamp(),id=bootid(),package=package,ime=component,mode=mode,initial=idle,system=not path.startswith('/data/'),revision=s('getprop ro.ctc.revision'),apk=profiles['arm'][2])
    require('Success' in p.raw('install',str(apk),timeout=90),'install diagnostic only')
    try:
        wake()
        out=s('am start -W -n '+test+'/.TestInput',40)
        require('Status: ok' in out,'launch local test UI')
        time.sleep(3)
        ready()
        for tick in range(12):
            info=stats()
            bottoms=[int(x.split('=')[1].split()[0]) for x in info if x.startswith('visible bottom=') and 'width=540' in x]
            if bottoms and 250<=bottoms[-1]<740:break
            if tick==2:commit(['input tap 270 140'])
            time.sleep(.55)
        print('before',info[-3:],flush=True)
        require(bottoms and 250<=bottoms[-1]<740,'keyboard is hidden')
        k=bottoms[-1];result['top']=k
        if mode=='hw':
            commit(['input text nihao','input keyevent KEYCODE_SPACE'])
        elif mode=='touch':
            # QWERTY keyboard without a number row; account for the candidate bar.
            top=k+round(44*1.5)
            unit=(960-top)/4
            seq=[(378,2),(405,0),(324,1),(55,1),(459,0),(271,3)]
            commit([tap(k,x,min(926,round(top+(row+.5)*unit))) for x,row in seq])
        elif mode!='inspect':raise RuntimeError('mode')
        result['counters']=stats()
        result['committed']='PINYIN_COMMIT_OK' in result['counters']
        print(stamp(),result['counters'][-6:],'committed:',result['committed'],flush=True)
    finally:
        require('Success' in p.raw('uninstall',test),'delete diagnostic')
        result['removed']=not s('pm list packages '+test)
        if idle and awake() and not keyguard() and s("dumpsys window|grep 'mCurrentFocus='|grep -icE 'launcher|trebuchet' || true")=='1':
            s('input keyevent KEYCODE_SLEEP')
        log('ime-'+label+'.json',result)
    return 0 if result['committed'] or mode=='inspect' else 1
if __name__=='__main__':sys.exit(main(*sys.argv[1:]))

