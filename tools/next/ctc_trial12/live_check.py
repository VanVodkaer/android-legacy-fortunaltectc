#!/usr/bin/env python3
"""SM-G5309W · 只读 USB 运行检查。仅使用普通 Shell，不解锁、不唤醒、不收集账号或网络信息。"""
import re,subprocess,shutil,sys
from itertools import chain

PROPS=('ro.product.model','ro.product.device','ro.bootloader','ro.build.version.sdk',
       'ro.build.version.release','ro.product.cpu.abi','ro.zygote','ro.ctc.channel',
       'ro.ctc.revision','sys.boot_completed','persist.sys.timezone','ro.twrp.version')
DEVICE=('SM-G5309W','fortunaltectc','G5309WKEU1AOI1')
HAL={'图形':'graphics.composer','背光':'light','相机':'camera.provider','音频':'audio',
     '蓝牙':'bluetooth','无线网络':'wifi','传感器':'sensors','基带卡槽一':'radio','基带卡槽二':'radio'}
CHECKS={'盘容量':'/sys/block/zram0/disksize','换页倾向':'/proc/sys/vm/swappiness',
        '预读参数':'/proc/sys/vm/page-cluster'}
class Missing(Exception):pass
def check(ok,reason):
    if not ok:raise Missing(reason)
def one(text,prefix):
    found=[k[len(prefix):] for k in text.splitlines() if k.startswith(prefix)]
    check(len(found)==1,'无法唯一识别系统字段。')
    return found[0]
def identify(values):
    check(not values['ro.twrp.version'],'设备正在 Recovery 中，暂时无法检查 Android。')
    check(tuple(values[k] for k in PROPS[:3])==DEVICE,'机型、产品名或引导版本不符，已停止。')
    check(values['sys.boot_completed']=='1','系统尚未完成启动。')
    check([values[k] for k in PROPS[5:7]]==['armeabi-v7a','zygote32'] and values['arch']=='armv7l','实际架构不匹配。')
    pair=tuple(values[k] for k in PROPS[3:5])
    if pair==('32','12') and values['ro.ctc.channel'] in ('12L-C4.3','12L-C4.4'):
        return values['ro.ctc.channel'].removeprefix('12L-')
    if pair==('30','11') and values['ro.ctc.revision']=='11.4-Lite' and not values['ro.ctc.channel']:return '11.4-Lite'
    raise Missing('已识别目标设备，但版本不属于本次验证范围。')
def swap(rows,values):
    fields=[s.split() for s in rows.splitlines() if s.strip()]
    if len(fields)!=2 or fields[0]!=['Filename','Type','Size','Used','Priority']:return False,None
    row=fields[1]
    if len(row)!=5 or row[:3]!=['/dev/block/zram0','partition','524284'] or row[4]!='32758':return False,None
    if not re.fullmatch(r'[0-9]{1,6}',row[3]) or int(row[3])>524284:return False,None
    return values==['536870912','100','0'],int(row[3])
def interfaces(text):
    items=[s.split()[0] for s in text.splitlines() if s.startswith('android.hardware.') and '*' not in s]
    def found(key,base):
        match={'基带卡槽一':'IRadio/slot1','基带卡槽二':'IRadio/slot2'}.get(key,r'\w+/.+')
        expr=r'android\.hardware\.'+re.escape(base)+r'@\d+\.\d+::'+match
        return any(re.fullmatch(expr,x) for x in items)
    return {k:found(k,v) for k,v in HAL.items()}
def live():
    adb=shutil.which('adb')
    check(adb,'未找到 Android Platform Tools 中的 adb。')
    def shell(line):
        proc=subprocess.run([adb,'-d','shell',line],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE,encoding='utf-8',errors='replace',timeout=25)
        if 'unauthorized' in proc.stderr:raise Missing('此电脑尚未获得 USB 调试授权。')
        check(proc.returncode==0,'请确认只连接这一台手机，USB 调试已经授权，系统处于运行状态。')
        return proc.stdout.replace('\r','').strip()
    def identity():
        data=shell('for k in '+' '.join(PROPS)+'; do echo "$k=$(getprop $k)"; done; echo "arch=$(uname -m)"')
        return {k:one(data,k+'=') for k in (*PROPS,'arch')}
    vals=identity()
    version=identify(vals)
    target=version in ('C4.3','C4.4')
    print('SM-G5309W  ·  ARMv7  ·  '+('Android 12L '+version if target else 'Android 11 11.4-Lite，以下仅作基线'))
    checks='; '.join('echo "v%d=$(cat %s 2>/dev/null)"'%(i,f) for i,f in enumerate(CHECKS.values()))
    p=shell(checks+'; echo "screen=$(wm size 2>/dev/null | head -1)"; echo "delay=$(settings get system screen_off_timeout 2>/dev/null)"; echo "ime=$(pm path org.fcitx.fcitx5.android 2>/dev/null | head -1 | wc -l)"')
    nums=[one(p,'v%d='%i) for i in range(3)]
    rows=shell('cat /proc/swaps 2>/dev/null || true')
    result,usage=swap(rows,nums)
    if result:
        print('zRAM  已启用 512 MiB，当前已用 %.1f MiB，优先级 32758，换页参数 100 / 0'%(usage/1024))
    else:
        info=shell("grep -E '^SwapTotal:|^SwapFree:' /proc/meminfo 2>/dev/null || true")
        mem={k:int(v) for k,v in re.findall(r'(?m)^(SwapTotal|SwapFree):\s+(\d{1,10}) kB$',info)}
        if set(mem)=={'SwapTotal','SwapFree'} and mem['SwapTotal']>=mem['SwapFree']:
            print('交换空间  共 %.1f MiB，已用 %.1f MiB。'%(mem['SwapTotal']/1024,(mem['SwapTotal']-mem['SwapFree'])/1024))
        if not rows or '' in nums:print('部分只读参数不可见，暂不能确认 zRAM 的全部设置。')
        else:print('zRAM 容量、优先级或换页参数不符合本版预期。')
    ok=one(p,'screen=')=='Physical size: 540x960'
    ime=one(p,'ime=').strip()=='1'
    delay=one(p,'delay=')
    print('屏幕  '+('540 × 960' if ok else '未确认')+'    小企鹅  '+('已安装' if ime else '未确认'))
    print('当前设置（仅供参考）  '+('上海时区' if vals['persist.sys.timezone']=='Asia/Shanghai' else '其他时区')+
          '    息屏 '+(str(int(delay)/1000)+' 秒' if re.fullmatch('[0-9]{1,10}',delay) else '未知'))
    h=interfaces(shell("lshal -i 2>/dev/null | grep -E '^android.hardware\\.' | grep -v '\\*' | awk '{print $1}'"))
    check(identity()==vals,'读取过程中系统状态有变化，请重新检查。')
    print('硬件接口登记  %d / %d，登记情况不能证明实际功能正常。'%(sum(h.values()),len(h)))
    if not all(h.values()):print('未确认  '+'、'.join(k for k,v in h.items() if not v))
    if not target:print('当前系统没有运行 12L C4.3 或 C4.4。');return 2
    snap=shell("service check phone;service check isub;service check vibrator_manager;dumpsys battery |grep -E '^ *(level:|present:|voltage:|temperature:)' ;dumpsys media.camera |grep '^Number of camera devices:'|head -1;cmd wifi status |grep -E '^Wi-?fi is enabled' -i|head -1; settings get secure default_input_method|grep '^org.fcitx.fcitx5.android/' || true")
    n=re.search(r'Number of camera devices:\s*([0-9]+)',snap)
    cap=re.search(r'level:\s*(\d+)',snap)
    battery='present: true' in snap and cap is not None and 0<int(cap[1])<=100
    phone='Service phone: found' in snap and 'Service isub: found' in snap
    print('相机登记  '+(n[1]+' 路' if n else '未读到')+'    电池  '+(cap[1]+'%' if battery else '待检查')+'    电话服务  '+('已就绪' if phone else '待检查'))
    print('Wi-Fi  '+('已开启' if 'is enabled' in snap else '未开启或未就绪')+'    输入法  '+('小企鹅' if 'org.fcitx.fcitx5.android/' in snap else '其他'))
    check(identity()==vals,'读取期间系统重启。')
    if not (ok and ime and all(h.values()) and n and n[1]=='2' and battery and phone and 'Service vibrator_manager: found' in snap):
        print('有项目待复查。');return 3
    if not result and rows and '' not in nums:return 3
    print('12L '+version+' 主要服务登记正常。该检查不测试通话、拍照、无线连接或配对。')
    return 0
def test():
    v=dict(zip((*PROPS,'arch'),(*DEVICE,'32','12','armeabi-v7a','zygote32','12L-C4.3','12L-dev','1','Asia/Shanghai','','armv7l')))
    check(identify(v)=='C4.3','12L')
    check(identify({**v, 'ro.ctc.channel':'12L-C4.4'})=='C4.4','C4.4')
    hw={**v,'ro.ctc.channel':'','ro.ctc.revision':'11.4-Lite','ro.build.version.sdk':'30','ro.build.version.release':'11'}
    check(identify(hw)=='11.4-Lite','11')
    n=0
    for k in chain(PROPS[:8],('sys.boot_completed','ro.twrp.version','arch')):
        try:identify({**v,k:'bad'})
        except Missing:n+=1;continue
        raise AssertionError(k)
    header='Filename Type Size Used Priority\n'
    line='/dev/block/zram0 partition 524284 0 32758'
    vals=['536870912','100','0']
    check(swap(header+line,vals)==(True,0),'idle')
    check(swap(header+line.replace(' 0 ',' 524284 '),vals)==(True,524284),'full')
    for x in ('',line+'\n'+line,line.replace(' 0 ',' -1 '),line.replace(' 0 ',' 524285 '),
              line.replace('524284','8'),line.replace('32758','1'),line.replace('zram0','other')):
        check(not swap(header+x,vals)[0],'unexpected swap');n+=1
    for i in range(3):
        bad=vals.copy();bad[i]=''
        check(not swap(header+line,bad)[0],'missing');n+=1
    h=interfaces('android.hardware.radio@1.0::IRadio/slot1\nandroid.hardware.radio@1.0::IRadio/slot2 *\nandroid.hardware.wifi.supplicant@1.2::ISupplicant/default')
    check(sum(h.values())==1 and h['基带卡槽一'],'interfaces')
    print('离线测试通过，含 %d 组错误设备、版本或交换参数。'%n)
if __name__=='__main__':
    try:
        if sys.argv[1:]==['--self-test']:test()
        elif len(sys.argv)==1:sys.exit(live())
        else:raise Missing('仅支持无参数的 USB 检查或 --self-test 离线测试。')
    except (Missing,subprocess.TimeoutExpired,OSError) as e:
        print(str(e) if isinstance(e,Missing) else 'ADB 读取超时或不可用。')
        sys.exit(1)
