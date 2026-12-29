"""SM-G5309W HW1 · 只读取目标手机的运行状态，从不切换界面、安装应用或执行 root 命令。"""
import argparse,hashlib,json,subprocess as sp,re,sys,datetime,shutil
from pathlib import Path
svc='activity alarm audio battery batteryproperties bluetooth_manager connectivity display graphicsstats hardware_properties input input_method isub location media.audio_flinger media.audio_policy media.camera media.camera.proxy media.extractor media.metrics media.player media.resource_manager media_projection mount notification package phone power sensorservice SurfaceFlinger telecom thermalservice usb vibrator wallpaper webviewupdate wifi wifip2p window'.split()
hal=['audio@6.0::IDevicesFactory/default','audio.effect@6.0::IEffectsFactory/default','bluetooth@1.0::IBluetoothHci/default',
     'bluetooth.audio@2.0::IBluetoothAudioProvidersFactory/default','camera.provider@2.4::ICameraProvider/legacy/0','gnss@1.0::IGnss/default',
     'graphics.allocator@2.0::IAllocator/default','graphics.composer@2.1::IComposer/default','graphics.mapper@2.0::IMapper/default',
     'health@2.1::IHealth/default','light@2.0::ILight/default','media.c2@1.1::IComponentStore/software','media.omx@1.0::IOmx/default',
     'media.omx@1.0::IOmxStore/default','radio@1.0::IRadio/slot1','radio@1.0::IRadio/slot2','sensors@1.0::ISensors/default',
     'usb@1.0::IUsb/default','vibrator@1.0::IVibrator/default','wifi@1.0::IWifi/default','wifi.supplicant@1.3::ISupplicant/default']
def check(ok,what):
    if not ok:raise ValueError(what)
def collect():
    adb=shutil.which('adb')
    check(adb,'需要把 Android Platform Tools 的 adb 加入 PATH')
    def call(*a):
        p=sp.run([adb,*a],stdout=sp.PIPE,stderr=sp.PIPE,encoding='utf-8',errors='replace',timeout=30)
        check(p.returncode==0,'ADB 读取失败，请检查数据线与设备是否在线')
        return p.stdout.strip()
    rows=call('devices').splitlines()[1:]
    targets=[r.split()[0] for r in rows if re.fullmatch(r'[\w.-]+\s+device',r)]
    check(len(targets)==1,'请只连接这一台已授权的 USB 手机')
    shell=lambda line:call('-s',targets[0],'shell',line)
    ref=shell('getprop ro.product.model; getprop ro.product.device; getprop ro.build.version.release; getprop ro.bootloader; getprop ro.ctc.revision;getprop sys.boot_completed;uname -m;getprop ro.zygote;getprop ro.product.cpu.abilist').splitlines()
    check(ref[:3]==['SM-G5309W','fortunaltectc','11'] and ref[4:6]==['11.4-Lite','1'],'不是指定的 Android 11 Lite 目标或尚未完成开机')
    info={'time':datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
          'platform':dict(zip(['model','device','release','bootloader','base','boot_completed','kernel_arch','zygote','abi'],ref))}
    s=shell('for i in '+' '.join(svc)+'; do service check "$i"; done')
    info['binder']={k:('Service '+k+': found' in s.splitlines()) for k in svc}
    hw=set(shell("lshal -i 2>/dev/null | grep -E '^android.hardware\\.' |grep -v '\\*'|awk '{print $1}'").splitlines())
    info['hal']={k:('android.hardware.'+k in hw) for k in hal}
    commands={'fcitx':('settings get secure default_input_method','org.fcitx.fcitx5.android/.input.FcitxInputMethodService'),
      'ntp_aliyun':('settings get global ntp_server','ntp.aliyun.com'),'tz_shanghai':('getprop persist.sys.timezone','Asia/Shanghai'),
      'auto_time':('settings get global auto_time','1'),'auto_time_zone':('settings get global auto_time_zone','1'),
      'xiaomi_http':('settings get global captive_portal_http_url','http://connect.rom.miui.com/generate_204'),
      'xiaomi_https':('settings get global captive_portal_https_url','https://connect.rom.miui.com/generate_204'),
      'huawei_http':('settings get global captive_portal_fallback_url','http://connectivitycheck.platform.hicloud.com/generate_204'),
      'huawei_https':('settings get global captive_portal_other_fallback_urls','https://connectivitycheck.platform.hicloud.com/generate_204'),
      'low_ram':('getprop ro.config.low_ram','true'),'media':('getprop init.svc.media','running'),
      'omx':('getprop init.svc.vendor.media.omx','running'),'swcodec':('getprop init.svc.media.swcodec','running'),
      'legacy_omx':('getprop debug.stagefright.ccodec','0'),'time_daemon':('getprop init.svc.vendor.time_daemon','running')}
    out=shell(';'.join('printf "%s="; %s'%(name,cmd) for name,(cmd,_) in commands.items()))
    info['profile']={name:(name+'='+ref in out.splitlines()) for name,(_,ref) in commands.items()}
    mem=shell("grep -E '^(MemTotal|MemFree|Buffers|Cached|SReclaimable|Shmem|SwapTotal|SwapFree):' /proc/meminfo")
    info['mem_kib']={k:int(v) for k,v in re.findall(r'(?m)^([A-Za-z]+):\s*(\d+)\s*kB',mem)}
    info['zram_bytes']={name:int(n) for name,n in re.findall(r'(?m)^([a-z_]+)=(\d+)$',shell('for i in orig_data_size compr_data_size mem_used_total;do if test -r /sys/block/zram0/$i;then echo "$i=$(cat /sys/block/zram0/$i)"; fi;done'))}
    info['battery']={k:int(v) for k,v in re.findall(r'\b(level|temperature|status):\s*(-?\d+)',shell("dumpsys battery |grep -E 'level:|temperature:|status:'"))}
    info['data_kib']=dict(zip(['size','used','free'],map(int,shell("df -k /data |tail -1|awk '{print $2,$3,$4}'").split())))
    info['uptime_seconds']=int(float(shell('cat /proc/uptime').split()[0]))
    info['screen_asleep']='mWakefulness=Asleep' in shell('dumpsys power|grep mWakefulness=|head -1')
    devices=shell("dumpsys media.camera|grep -E 'Device [01] is closed' |head -2 || true")
    info['cameras_idle']=all('Device %d is closed'%n in devices for n in [0,1])
    info['probe_absent']=not shell("pm list packages org.ctclab |grep -E '^package:org.ctclab\\.(optics|interfacecheck)$' || true")
    return info
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path,nargs='?')
    args=p.parse_args()
    try:
        if args.output:check(args.output.suffix=='.json' and not args.output.is_symlink() and not args.output.exists(),'请使用新的 JSON 文件名')
        r=collect()
        for n,caption in [('binder','系统服务'),('hal','硬件接口登记'),('profile','配置匹配')]:
            print(caption,sum(r[n].values()),'/',len(r[n]),'  待复查',','.join(k for k,v in r[n].items() if not v) or '无')
        print('开机 %.1f 小时，数据空间余 %.2f GiB'%(r['uptime_seconds']/3600,r['data_kib']['free']/1024**2))
        print('本项只检查接口登记和系统设置。真实成像、配对及通话要另行实测。')
        if args.output:
            with args.output.open('x',encoding='utf8') as f:json.dump(r,f,sort_keys=True,ensure_ascii=False,indent=2)
    except (ValueError,OSError,sp.SubprocessError) as e:sys.exit('没有完成状态读取。'+str(e))
