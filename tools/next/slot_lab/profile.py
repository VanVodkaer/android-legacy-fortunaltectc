#!/usr/bin/env python3
"""只读取已连接手机公开的设备树、GPIO 控制器元数据和静态双卡配置。"""
from pathlib import Path
import os,sys,shutil,subprocess as sp,re,datetime,json,hashlib,struct
def check(ok,why):
    if not ok:raise ValueError(why)
def read():
    adb=shutil.which('adb')
    check(adb,'需要 Android 平台工具')
    def call(*a):
        r=sp.run([adb,*a],capture_output=True,timeout=22)
        check(r.returncode==0,'ADB 读取失败')
        return r.stdout.decode('utf8',errors='replace')
    eligible=[x.split()[0] for x in call('devices').splitlines()[1:] if re.fullmatch(r'[\w.-]+\s+device',x)]
    check(len(eligible)==1,'请仅连接这部已授权的手机')
    shell=lambda cmd:call('-s',eligible[0],'shell',cmd)
    identity=shell('getprop ro.product.model;getprop ro.product.device;getprop ro.bootloader;getprop ro.ctc.revision;getprop sys.boot_completed;uname -m').splitlines()
    check(identity==['SM-G5309W','fortunaltectc','G5309WKEU1AOI1','11.4-Lite','1','armv7l'],'型号、版本或运行状态不匹配')
    output=shell('''
p=/proc/device-tree/soc/samsung,simslot
for n in compatible samsung,sim-slot low-is-dual status;do
 if [ -r "$p/$n" ]; then
  printf "%s=" "$n"; od -An -tx1 "$p/$n" |tr -d " \\n";echo
 fi
done
for f in /sys/class/gpio/gpiochip*/label;do
 [ -r "$f" ] || continue
 if [ "$(cat "$f")" = msm_tlmm_v4_gpio ];then
    d=${f%/label}
    echo "base=${d##*gpiochip}"
    echo "pins=$(cat "$d/ngpio")"
 fi
done
echo "mode=$(getprop persist.radio.multisim.config)"
echo "slots=$(getprop ro.multisim.simslotcount)"
''')
    data=dict(x.strip().split('=',1) for x in output.splitlines() if '=' in x)
    check(data.get('compatible')=='73696d736c6f7400' and data.get('low-is-dual')=='' and data.get('status')=='6f6b00','设备树未匹配')
    ref,offset,flags=struct.unpack('>III',bytes.fromhex(data['samsung,sim-slot']))
    check((ref,offset,flags)==(63,106,1) and int(data['pins'])>offset,'控制器或引脚不匹配')
    return {'identity':identity,'time':datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
           'property_hex':{k:data[k] for k in ('compatible','samsung,sim-slot','low-is-dual','status')},
           'controller':dict(name='msm_tlmm_v4_gpio',base=int(data['base']),pins=int(data['pins']),phandle=ref),
           'offset':offset,'flags':flags,'global_pin':int(data['base'])+offset,
           'static_mode':data['mode'],'static_slots':int(data['slots']),'pin_level_sampled':False}
if __name__=='__main__':
    if len(sys.argv)!=3 or sys.argv[1]!='--live':sys.exit('需要 --live 和一个尚不存在的新 JSON 文件名')
    p=Path(sys.argv[2])
    check(not p.exists() and not p.is_symlink() and p.suffix=='.json','请使用新文件名')
    r=read()
    with p.open('x',encoding='utf8') as f:json.dump(r,f,indent=2,sort_keys=True);f.write('\n')
    print('设备树已匹配。控制器基址',r['controller']['base'],'偏移',r['offset'],'静态配置',r['static_mode'],r['static_slots'])
