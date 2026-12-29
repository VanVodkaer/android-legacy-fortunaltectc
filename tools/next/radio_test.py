"""Android 11 SM-G5309W 前台蓝牙自检。只输出计数，不连接。"""
import argparse,datetime,subprocess as sp,re,shutil,time,hashlib,json,sys
from pathlib import Path
app='org.ctclab.discovery'
known='d925a89ca16ab4ed08a08254b1b52567e22dab919e439546afbcc78759ace6ae'
def check(ok,msg):
    if not ok:raise ValueError(msg)
def decode(lines):
    cfg=['started','ended','reports','devices','named','classic_or_dual','audio_video']
    ble=['reports','devices','named','error']
    def parse(prefix,order,t):
        chunks=t.split()
        check(chunks and chunks[0]==prefix and len(chunks)==len(order)+1,'记录不全')
        out={}
        for label,chunk in zip(order,chunks[1:]):
            k,eq,v=chunk.partition('=')
            check(k==label and eq and re.fullmatch(r'true|false' if k in ('started','ended') else r'[0-9]{1,9}',v),'字段异常')
            out[k]=(v=='true') if k in ('started','ended') else int(v)
        check(out['named']<=out['devices']<=out['reports'],'计数冲突')
        return out
    check(len(lines)==4 and lines[0]=='begin' and lines[-1]=='end status=done','本次扫描未完整结束')
    a,b=parse('inquiry',cfg,lines[1]),parse('ble',ble,lines[2])
    check(a['devices']>=max(a['audio_video'],a['classic_or_dual']) and a['started'] and a['ended'] and b['error']==0,'扫描状态不完整')
    return {'discovery':a,'ble':b}
def live(apk,dest):
    exe=shutil.which('adb')
    check(exe and apk.is_file() and hashlib.sha256(apk.read_bytes()).hexdigest()==known,'ADB 或程序校验未通过')
    def call(*args):
        p=sp.run([exe,*args],capture_output=True,encoding='utf-8',errors='replace',timeout=65)
        check(not p.returncode,'USB 连接或 ADB 执行异常')
        return p.stdout.strip()
    rows=[s.split()[0] for s in call('devices').splitlines()[1:] if re.fullmatch(r'[a-zA-Z0-9._-]+\s+device',s)]
    check(len(rows)==1,'只连接一台已授权设备')
    adb=lambda *a:call('-s',rows[0],*a)
    sh=lambda s:adb('shell',s)
    def platform():
        check(sh('getprop ro.product.model; getprop ro.product.device; getprop ro.build.version.sdk; getprop ro.ctc.revision; getprop sys.boot_completed').splitlines()==['SM-G5309W','fortunaltectc','30','11.4-Lite','1'],'设备或系统不匹配')
    def ready():
        check(sh("dumpsys power|grep 'mWakefulness='|head -1")=='mWakefulness=Awake' and sh("dumpsys window policy|grep '^ *showing='|head -1")=='showing=false','手机须已亮屏解锁')
        check(sh("dumpsys telephony.registry|grep 'mCallState='|grep -cv 'mCallState=0' || true")=='0','通话中')
        check(sh('settings get global bluetooth_on;settings get secure location_mode').splitlines() in [['1','3'],['1','1'],['1','2']],'蓝牙或定位未开启')
    def installed():
        path=sh('pm path '+app+' || true').removeprefix('package:')
        if not path:return None
        check(re.fullmatch(r'/data/app/[~+=a-zA-Z0-9._/-]+/base\.apk',path) and '..' not in path,'路径异常')
        return sh('sha256sum '+path).split()[0]
    platform();ready()
    check(not installed() and not sh('pm list packages -u '+app),'同名应用存在')
    check(not dest.exists() and dest.parent.is_dir(),'结果文件已存在或目录丢失')
    when=datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()
    marker=sh('cat /proc/sys/kernel/random/boot_id')
    lines=[]
    try:
        check('Success' in adb('install','-g',str(apk)) and installed()==known,'临时安装未通过')
        ready()
        check('Status: ok' in sh('am start -W -n '+app+'/.Radio'),'应用没有打开')
        pid=sh('pidof '+app)
        check(re.fullmatch(r'[0-9]+',pid),'未取得应用进程')
        end=time.monotonic()+41
        while time.monotonic()<end:
            for s in sh('logcat -b main -d --pid='+pid+' -s CTCRadio:I -v raw |tail -8').splitlines():
                if s=='begin' or s.startswith(('inquiry ','ble ','end ')):
                    if s not in lines:lines.append(s)
            if lines and lines[-1].startswith('end '):break
            time.sleep(.8)
    finally:
        platform()
        if installed()==known:check('Success' in adb('uninstall',app),'未能移除临时应用')
        check(not installed(),'蓝牙自检应用未移除')
        print('临时自检已移除。')
    if lines and re.fullmatch('end status=[a-z_]+',lines[-1]):print(lines[-1])
    record=decode(lines)
    record.update(when=when,app=known,removed=True,unchanged_boot=sh('cat /proc/sys/kernel/random/boot_id')==marker,
                  enabled=sh('settings get global bluetooth_on')=='1')
    with dest.open('x',encoding='utf-8') as f:json.dump(record,f,ensure_ascii=False,indent=2)
    print(json.dumps(record['discovery']),json.dumps(record['ble']),dest.name)
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--live',action='store_true')
    ap.add_argument('--apk',type=Path,default=Path(__file__).with_name('Radio.apk'))
    ap.add_argument('--save',type=Path,default=Path('radio-counts.json'))
    a=ap.parse_args()
    if a.live:
        try:live(a.apk,a.save)
        except (OSError,sp.SubprocessError,ValueError) as e:sys.exit('未完成。'+str(e))
    else:ap.print_help()

