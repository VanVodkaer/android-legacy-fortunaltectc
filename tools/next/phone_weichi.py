"""无 root 的本地安装验收。只读取本次工具的前台页面，右上角状态栏不用于报告。"""
from mobile_vm import ready,sample,p,sh,stamp,d,require,filehash
import re,time,sys,subprocess as sp,xml.etree.ElementTree as ET,json,secrets
from pathlib import Path
pkg='org.ctclab.bits.lab'
activity=pkg+'/org.ctclab.bits.Main'
known={'w02':'3759c491ed6c82a32c3f74b946e2b2073ad9b1ceacde9b32d23c31cca83d1b23'}
focus="dumpsys window|grep 'mCurrentFocus='|grep -qF '"+activity+"'"
def foreground():
    require(sh('if '+focus+';then echo ok;else echo no;fi')=='ok','not on test page')
def policy():
    return sh("dumpsys window policy|grep -E '^ *(secure|showing)='|head -2").split()
def wake():
    require('secure=false' in policy(),'secure screen')
    sh('input keyevent KEYCODE_WAKEUP')
    time.sleep(1.1)
    if 'showing=true' in policy():
        require('secure=false' in policy(),'lock')
        sh('input swipe 270 805 270 172 380')
        time.sleep(1.2)
    require(set(policy())=={'secure=false','showing=false'},'lock screen')
def path():
    a=sh('pm path '+pkg+' || true')
    if a=='':return ''
    a=a.removeprefix('package:')
    require(re.fullmatch(r'/data/app/[~+a-zA-Z0-9._=/\-]+/base\.apk',a) and '..' not in a,'layout')
    return a
def verify_installed(expected):
    a=path()
    require(a and sh('toybox sha256sum '+a).split()[0]==expected,'APK identity')
def xml():
    foreground()
    temp='/data/local/tmp/ctc-ui-'+secrets.token_hex(12)+'.xml'
    try:
        data=p.raw('shell','umask 077; if '+focus+' && uiautomator dump --compressed '+temp+
                   ' >/dev/null 2>&1 && '+focus+';then cat '+temp+';fi',timeout=18)
    finally:
        sh('rm -f '+temp)
    foreground()
    require('<hierarchy' in data and '</hierarchy>' in data,'no accessibility output')
    root=ET.fromstring(data[data.index('<hierarchy'):data.index('</hierarchy>')+12])
    nodes=[node.attrib for node in root.iter('node') if node.attrib.get('package')==pkg]
    require(len(nodes)>=10,'test page not available')
    return nodes
def press(nodes,caption):
    es=[node for node in nodes if node.get('text')==caption and node.get('enabled')=='true' and node.get('clickable')=='true']
    require(len(es)==1,'button unavailable')
    a,b,c,h=map(int,re.findall('[0-9]+',es[0]['bounds']))
    require(0<=a<c<=540 and 34<=b<h<=960 and h-b>25,'rectangle')
    sh('if '+focus+'; then input tap %d %d;else false;fi'%((a+c)//2,(b+h)//2))
def capture(dst):
    foreground()
    require(set(policy())=={'secure=false','showing=false'},'screen not available')
    data=sp.check_output(p.adb+['exec-out','sh','-c','if '+focus+';then screencap -p;fi'],timeout=12)
    foreground()
    require(data[:8]==b'\x89PNG\r\n\x1a\n' and int.from_bytes(data[16:20],'big')==540 and int.from_bytes(data[20:24],'big')==960,'ui')
    dst.write_bytes(data)
def events(pid):
    txt=sh("logcat -b main -d --pid="+pid+" -s WeichiLab:I -v raw|tail -20")
    return [l for l in txt.splitlines() if re.fullmatch(r'(?:READY_AARCH64_ART_JNI64 ms=\d+|KERNEL_AARCH64|EMU_STARTED|EXIT stage=\d+ code=-?\d+|ERROR stage=\d+ type=[a-zA-Z0-9$]+|EMU_ERROR [a-z]+|CLOSED)',l)]
def run(ver,trial):
    require(ver in known and re.fullmatch('run[0-9]+',trial),'label')
    apk=d/ver/'arm/WeichiLab32.apk';digest=known[ver]
    out=d/ver/trial
    require(not out.exists() and filehash(apk)==digest,'new test, verified APK')
    info=ready(96)
    tel=lambda:sh("dumpsys telephony.registry|grep 'mCallState='|grep -cv 'mCallState=0' || true")=='0'
    require(not path() and not sh('pm list packages '+pkg) and 'secure=false' in policy() and tel(),'busy')
    require(sh('wm size;wm density').splitlines()==['Physical size: 540x960','Physical density: 240'],'screen')
    out.mkdir()
    getboot=lambda:sh('cat /proc/sys/kernel/random/boot_id')
    initial=getboot()
    data=dict(when=stamp(),revision='11.4-Lite',uid=2000,sha256=digest,prior=info,events=[],samples=[],removed=False)
    print('Installing',ver,trial,info,flush=True)
    require('Success' in p.raw('install',str(apk),timeout=140),'install failed')
    try:
        verify_installed(digest)
        ready(96);wake()
        require('Status: ok' in sh('am start -W -n '+activity),'launch')
        time.sleep(1.5);foreground()
        pid=sh('pidof '+pkg);require(re.fullmatch('[0-9]{2,6}',pid),'application pid')
        nodes=xml()
        require('启动 64 位运行时' in [n.get('text') for n in nodes],'initial page')
        capture(out/'initial.png')
        foreground();press(nodes,'启动 64 位运行时')
        started=time.monotonic()
        print('Started',stamp(),flush=True)
        while time.monotonic()-started<253:
            time.sleep(3);foreground()
            m=sample();m['elapsed_s']=round(time.monotonic()-started,1)
            hist=events(pid)
            if hist!=data['events'] or len(data['samples'])%7==0:print(hist,m['elapsed_s'],m['temp'],flush=True)
            data['events']=hist;data['samples'].append(m)
            if m['temp']>=395 or m['free_plus_file_cache_kib']<118000:raise RuntimeError('resource stop')
            if any(x.startswith(('READY_','ERROR ','EXIT ','CLOSED')) for x in hist):break
            if len(data['samples'])%4==1:require(tel(),'call')
        time.sleep(.8)
        nodes=xml();values=[n.get('text') for n in nodes]
        if not any(x.startswith('READY_') for x in data['events']):
            capture(out/'issue.png')
            raise RuntimeError('runtime stopped or timed out')
        require('模拟 ARM64' in values and '0000 0001 0000 0000' in values,'first result')
        capture(out/'value32.png')
        checks=[]
        for button,expected in [('最大值','FFFF FFFF FFFF FFFF'),('十六进制','18446744073709551615'),('2⁶³','8000 0000 0000 0000'),('反转位序','1'),('十进制','0000 0000 0000 0001')]:
            foreground();press(nodes,button);time.sleep(.75);nodes=xml()
            values=[n.get('text') for n in nodes]
            require(expected in values and '模拟 ARM64' in values,'wrong result')
            checks.append([button,expected]);data['checks']=checks
            if button=='2⁶³':capture(out/'value63.png')
        press(nodes,'停止');time.sleep(3);nodes=xml()
        require('未启动' in [n.get('text') for n in nodes],'stop')
        data['events']=events(pid)
        require('CLOSED' in data['events'],'emulator not closed')
        data['passed']=True
    finally:
        try:
            data['same_boot']=getboot()==initial
            if data['same_boot']:
                verify_installed(digest)
                if sh('if '+focus+';then echo ok;else echo no;fi')=='ok':
                    sh('if '+focus+';then input keyevent KEYCODE_SLEEP;fi')
                require('Success' in p.raw('uninstall',pkg,timeout=90),'uninstall test')
                data['removed']=not path()
                data['after']=sample()
                print('Cleanup',data['removed'],data['same_boot'],flush=True)
        finally:(out/'result.json').write_text(json.dumps(data,indent=2,sort_keys=True,ensure_ascii=False)+'\n',encoding='utf8')
    require(data['same_boot'] and data['removed'],'cleanup')
    print('PASS',ver,stamp())
if __name__=='__main__':run(*sys.argv[1:])
