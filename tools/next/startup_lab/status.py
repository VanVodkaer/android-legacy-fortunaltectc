"""SM-G5309W 启动状态快照。只读、单次、无提权。"""
from pathlib import Path
import json,datetime,shutil,sys,subprocess as sp,re
UNKNOWN='未取得'
# Only fixed property names and public board state. No logcat, input stream, files from /data, or screenshots.
identify='''echo model=$(getprop ro.product.model)
echo product=$(getprop ro.product.device)
echo loader=$(getprop ro.bootloader)
echo fw=$(getprop ro.boot.bootloader)
echo build=$(getprop ro.ctc.revision)
echo recovery=$(getprop ro.twrp.version)
echo version=$(getprop ro.build.version.release)
echo kernel=$(uname -r)
echo machine=$(uname -m)
echo completed=$(getprop sys.boot_completed)
echo zygote=$(getprop init.svc.zygote)
echo reason=$(getprop ro.boot.bootreason)
echo current=$(getprop sys.boot.reason)
echo previous=$(getprop sys.boot.reason.last)
echo up=$(cat /proc/uptime)
'''
counters='''single() { if [ -r "$2" ]; then echo "$1=$(cat "$2" 2>/dev/null)"; fi; }
single key /sys/class/sec/sec_key/sec_key_pressed
single level /sys/class/leds/lcd-backlight/brightness
single charge /sys/class/power_supply/battery/capacity
single temperature /sys/class/power_supply/battery/temp
single supply /sys/class/power_supply/battery/status
echo up2=$(cat /proc/uptime)
'''
android='''echo boots=$(settings get global boot_count 2>/dev/null)
dumpsys power 2>/dev/null | grep -E '^[ ]*(mWakefulness=|Display Power: state=)'
'''
reasons=('reboot','reboot,recovery-test','reboot,recovery','recovery','normal','power_on','poweroff',
         'hard_reset','key','charger','cold','hard','warm','watchdog','kernel_panic','unknown','powerkey',
         'reboot,adb','reboot,userrequested','reboot,userspace','reboot,bootloader','reboot,rtc','reboot,ota',
         'shutdown','shutdown,battery','shutdown,thermal','shutdown,userrequested','rtc','bootloader')
def allow(x,seq):
    return x if x in seq else None
def bounded(s,low,high):
    return int(s) if re.fullmatch(r'-?\d{1,9}',s) and low<=int(s)<=high else None
def uptime(s):
    a=s.partition(' ')[0]
    return int(float(a)) if re.fullmatch(r'\d{1,9}(?:\.\d{1,6})?',a) else None
def props(s):
    result={}
    for line in s.splitlines():
        k,e,v=line.strip().partition('=')
        if e and k not in result:result[k]=v.strip()
    return result
def failure(code):
    return dict(mode=code)
def evaluate_usb(available):
    targets=[]
    for raw in available.splitlines():
        a=raw.split()
        if len(a)>=2 and (a[1] in ['device','unauthorized','offline','recovery','sideload','bootloader','rescue','authorizing'] or 'no permissions' in raw):
            targets.append(a[:2])
    if not targets:return None,'none'
    if len(targets)>1:return None,'many'
    serial,state=targets[0]
    if not re.fullmatch('[a-zA-Z0-9_-]{3,64}',serial) or serial.startswith('emulator-'):return None,'other'
    if state in ('authorizing','unauthorized'):return None,'unauthorized'
    if state in ('device','recovery'):return serial,state
    return None,'offline' if state=='offline' else 'special'
def board(data):
    p=props(data)
    fw=[p.get(n) for n in ('loader','fw') if p.get(n) and p[n] not in ('unknown','0')]
    if not fw or any(s!='G5309WKEU1AOI1' for s in fw):return None
    if p.get('machine')!='armv7l':return None
    if p.get('recovery')=='3.7.0_9-0' and p.get('kernel') in ('3.10.28-g5309w-r-twrp-fb','3.10.28-g5309w-r-twrp'):
        return 'fb1' if p['kernel'].endswith('-fb') else 'twrp'
    if (p.get('model')=='SM-G5309W' and p.get('product')=='fortunaltectc' and p.get('version')=='11'
            and p.get('build')=='11.4-Lite' and not p.get('recovery')):
        return 'android'
    return None
def sanitize(first,second,mode):
    p=props(first);q=props(second)
    t0=uptime(p.get('up',''));t1=uptime(q.get('up2',''))
    if board(first)!=mode:return failure('other')
    if t0 is None or t1 is None or t1<t0 or t1-t0>60:return failure('changed')
    completed=mode=='android' and p.get('completed')=='1' and p.get('zygote')=='running'
    screen=allow(q.get('Display Power: state'),('ON','OFF','DOZE','DOZE_SUSPEND','VR')) if completed else None
    wake=allow(q.get('mWakefulness'),('Awake','Asleep','Dozing','Dreaming')) if completed else None
    result=dict(mode=mode if completed or mode!='android' else 'starting',uptime_s=t1,
        backlight=bounded(q.get('level',''),0,65535),keys=bounded(q.get('key',''),0,1),
        battery_percent=bounded(q.get('charge',''),0,100),battery_deci_c=bounded(q.get('temperature',''),-400,1000),
        battery_supply=allow(q.get('supply'),['Charging','Discharging','Not charging','Full','Unknown']),
        reason=allow(p.get('reason'),reasons),current=allow(p.get('current'),reasons),
        prior=allow(p.get('previous'),reasons),screen=screen,wake=wake,completed=completed,
        boot_count=bounded(q.get('boots',''),0,99999999) if completed else None)
    return result
def snapshot(run):
    serial,state=evaluate_usb(run('devices'))
    if not serial:return failure(state)
    def shell(cmd):return run('-s',serial,'shell',cmd)
    first=shell(identify)
    mode=board(first)
    if mode is None:return failure('other')
    if state=='recovery' and mode=='android':return failure('changed')
    p=props(first)
    ready=mode=='android' and p.get('completed')=='1' and p.get('zygote')=='running'
    second=shell(counters+(android if ready else ''))
    return sanitize(first,second,mode)
def collect():
    adb=shutil.which('adb')
    def read(*a):
        r=sp.run([adb,*a],capture_output=True,encoding='utf8',errors='replace',timeout=16,check=True,
                 creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
        return r.stdout
    try:
        x=snapshot(read) if adb else failure('no_adb')
    except sp.TimeoutExpired:x=failure('timeout')
    except (OSError,sp.SubprocessError):x=failure('changed')
    return {'time':datetime.datetime.now().astimezone().isoformat(timespec='seconds'),**x}
def elapsed(sec):
    return '%d 小时 %02d 分 %02d 秒'%(sec//3600,(sec%3600)//60,sec%60)
def explain(x):
    kind=x['mode']
    options={
        'no_adb':('找不到 ADB','请检查电脑是否仍装有 Android 平台工具，并确认 adb 在 PATH 中。'),
        'none':('暂时没有 ADB 连接','可能是插头松动、尚未启动到 ADB、下载模式或已关机。仅凭断线无法判定重启。先观察屏幕，确认数据线插稳。'),
        'offline':('ADB 离线','手机尚未响应。请先检查线缆，稍后再读取。离线不能证明系统损坏。'),
        'many':('连接了多个目标','没有向任何手机发送读取命令。只保留目标手机的 USB 调试连接后再试。'),
        'other':('机型或版本没有匹配','此工具只为 SM-G5309W 的当前系统和指定 TWRP 制作。保留原状态，不对其他设备继续检查。'),
        'unauthorized':('USB 调试还未授权','电脑不能读取系统状态。请只在自己信任的电脑上确认调试请求。'),
        'special':('处于特殊传输模式','没有读取手机内部状态。正在传输或安装时请等操作结束，勿强制重启。'),
        'timeout':('ADB 读取超时','连接或系统服务没及时响应。请先观察画面，稍后再查。'),
        'changed':('读取期间状态发生变化','本次快照不完整，无法判断是否重新启动。检查接线，等设备稳定后再查。'),
        'starting':('Android 还在启动','系统尚未报告启动完成。请先等待，避免在开机期间连续按电源键。'),
        'fb1':('当前在 TWRP · FB1','识别到修正首帧的 Recovery 内核。若没有安装任务，需要返回 Android 时，在手机上选择「重启」和「系统」。'),
        'twrp':('当前在 TWRP 旧版','识别到旧版 Recovery 内核。早期版本可能无法正常显示首帧。请勿在黑屏时盲点或清除数据。')}
    if kind=='android':
        if x.get('wake')=='Asleep' and x.get('screen')=='OFF' and x.get('backlight') in (None,0):
            label='Android 已启动，屏幕休眠'
            note='系统已完成启动并报告显示关闭。当前没有处于 Recovery，息屏本身无需处理。'
        elif x.get('screen')=='ON' and x.get('backlight')==0:
            label='Android 已启动，背光为零'
            note='系统要求显示画面，但采样时背光为零。若刚切换屏幕状态，可等几秒再查。一次快照无法确认屏幕硬件故障。'
        else:
            label='Android 已完成启动'
            note='系统服务正在运行。当前处于 Android。只能读到软件报告的显示状态，不能确认面板的实际亮度。'
        if any('recovery' in (x.get(n) or '') for n in ('reason','current','prior')):
            note+='启动原因中含 Recovery 字样，可能沿用了之前的重启指令。'
    else:label,note=options[kind]
    if x.get('keys')==1:note+='检查时有实体键按下。请留意保护壳或桌面是否压住按键。'
    return label,note
def rows(x):
    def show(n):return x[n] if x.get(n) is not None else UNKNOWN
    cells=[]
    cells.append(('采样时间',show('time')))
    if 'uptime_s' not in x:return cells
    cells.append(('内核运行时间',elapsed(x['uptime_s'])))
    cells.append(('屏幕与背光',f"{show('wake')}   /   {show('screen')}   /   {show('backlight')}"))
    cells.append(('按键汇总',{1:'检测到按下',0:'采样时已松开'}.get(x.get('keys'),UNKNOWN)))
    v=[]
    if x.get('battery_percent') is not None:v.append(str(x['battery_percent'])+'%')
    if x.get('battery_deci_c') is not None:v.append('%.1f ℃'%(x['battery_deci_c']/10))
    cells.append(('电量与温度','   /   '.join(v) or UNKNOWN))
    if x.get('boot_count') is not None:cells.append(('Android 启动计数',str(x['boot_count'])))
    cells.append(('启动固件报告',show('reason')))
    if x.get('current') is not None:cells.append(('系统记录原因',show('current')))
    return cells
def save(data,target):
    f=Path(target)
    if f.suffix.lower()!='.json' or f.is_symlink():raise ValueError('请选择新的 JSON 文件名')
    with f.open('x',encoding='utf8') as s:json.dump(data,s,indent=2,sort_keys=True,ensure_ascii=False);s.write('\n')
if __name__=='__main__':
    if len(sys.argv) not in (1,2):raise SystemExit('python -IB -X utf8 status.py [新文件.json]')
    result=collect()
    print(*explain(result),sep='\n')
    for k,v in rows(result):print(k,str(v))
    if len(sys.argv)==2:save(result,sys.argv[1])
