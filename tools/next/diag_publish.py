"""Build an optional, independent HW1 diagnosis folder. Publishing never invokes ADB."""
from pathlib import Path
import sys,shutil,subprocess as sp,json
here=Path(__file__).resolve().parent
base=here.parents[1]
sys.path.insert(0,str(here.parent/'ctc115'))
from render import render,sha,check,manifest
import rear_test
name='HW1-Checks'
def make(target):
    target.mkdir()
    def place(src,out):
        d=target/out
        d.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,d)
        check(sha(src)==sha(d),d)
    for n in ['rear_test.py','phone_readonly.py']:place(here/n,n)
    for n in ['Meter.java','AndroidManifest.xml']:place(here/'optics'/n,'Source/'+n)
    place(here.parent/'ctc11b/probe/build.py','Source/build.py')
    place(base/'work/r12/phone-idle01.json','services.json')
    place(base/'work/r12/optics/rear02.json','rear02.json')
    place(base/'work/r12/optics/probe.apk','Meter.apk')
    d=json.loads((target/'services.json').read_bytes())
    c=json.loads((target/'rear02.json').read_bytes())
    check(sha(target/'Meter.apk')==c['app']==rear_test.known,'APK')
    m=rear_test.verify(c['metrics'])
    check(all(c[s] for s in ['removed','same_boot','cameras_closed','sleeping']),'cleanup')
    for k,n in [('binder',39),('hal',21),('profile',15)]:check(sum(d[k].values())==len(d[k])==n,k)
    check(d['probe_absent'] and d['cameras_idle'],'cleanup')
    z=d['zram_bytes']
    md=f"""# Android 11 · 实机接口复查

适用 SM-G5309W、R11.4 Lite HW1。手机已经完成本页测试。两项临时探针均已卸载，没有留下图像或录音。这里的工具单独放在电脑，不占手机常驻空间。

## 后摄为什么很暗

用户确认测试时手机屏幕朝上放在桌上，传感器也记录为屏幕朝上。后镜头可能被桌面挡住。五段测试均收到连续预览帧，曝光改变后亮度按预期变化，负片和恢复也有响应。**尚缺有光环境下的成像和对焦确认。** 这次只统计了 640 × 480 预览流，未测试照片写入和录像。

| 后摄阶段 | 采样帧 | 每秒帧数 | 平均亮度，0 至 255 | 标准差 |
| --- | ---: | ---: | ---: | ---: |
"""
    for k,t in zip(m,['自动','增加一档','降低一档','负片','恢复自动']):
        x=m[k]
        md+=f"| {t} | {x['samples']} | {x['fps']:.2f} | {x['y']:.3f} | {x['sd']:.3f} |\n"
    md+=f"""
测试结束后再次读取了系统相机状态。前后两个摄像头均关闭，测试应用已卸载，手机没有重启并恢复息屏。[后摄原始数值](rear02.json) · [相机源码](Source/Meter.java) · [权限声明](Source/AndroidManifest.xml)

## 系统服务

[本次快照](services.json) 记录于 {d['time'][:16].replace('T',' ')}，北京时间。当时系统已经连续运行 {d['uptime_seconds']/3600:.2f} 小时，用户分区可用 {d['data_kib']['free']/2**20:.2f} GiB，电池温度 {d['battery']['temperature']/10:.1f} ℃。

| 观测 | 结果 |
| --- | --- |
| Android 服务 | 所选 39 项均已登记，包括音频、相机、输入法、显示、电话、存储、联网、温控、定位和通知服务。 |
| 硬件抽象层 | 所选 21 项在服务列表中可见，包括双卡、蓝牙、摄像头、传感器、GNSS、Wi-Fi、USB、硬件合成及编解码接口。 |
| 运行配置 | 所选 15 项均与当前版本一致，包括默认小企鹅、上海时区、阿里 NTP、小米和华为网络检测地址、自动时间及低内存模式。 |
| 内存压缩 | 本次读取的 zRAM 原始页合计 {z['orig_data_size']/2**20:.1f} MiB，实际占用约 {z['mem_used_total']/2**20:.1f} MiB，两者相差 {(z['orig_data_size']-z['mem_used_total'])/2**20:.1f} MiB。数据随时间变化。 |
| 尚待现场确认 | 有光时的后摄画面、实际通话、蜂窝数据、蓝牙发现及配对、卫星定位、扬声器和麦克风。服务登记无法证明这些场景均正常。 |

## 可选复查

以后后镜头朝向明亮物体时，可以先用手机内置相机查看画面。需要再测数值时，关闭其他摄像应用，连接已授权的 USB 数据线，解锁并保持亮屏。在本文件夹打开 PowerShell，使用 Python 3.11 以上和已配置的 ADB。

只复核原始数值的命令不会接触设备。

```powershell
python -IB -X utf8 rear_test.py
```

只读检查手机当前的接口登记和配置时，运行下面的命令。执行期间不会拍照、切换界面、安装应用或更改配置。

```powershell
python -IB -X utf8 phone_readonly.py
```

下面的命令才会启动后摄实测。它临时安装 [Meter.apk](Meter.apk)，只授予相机运行权限，约 20 秒后退出并移除。保持镜头朝向有光的物体，不要对准人或私人内容。若期间 USB 断开导致未能自动移除，可在应用列表里检查“后摄接口自检”。不要手动点击 APK 安装。

```powershell
python -IB -X utf8 rear_test.py --live
```

[只读脚本](phone_readonly.py) · [后摄脚本](rear_test.py) · [文件摘要](SHA256SUMS.txt)"""
    (target/'说明.md').write_text(md,encoding='utf8')
    (target/'SHA256SUMS.txt').touch()
    render(md,target/'说明.html','只读检查与临时相机检测相互独立。实测统计只保留数值。',[('系统服务','39 / 39'),('硬件接口登记','21 / 21'),('后摄采样','192 帧'),('用户空间',f"{d['data_kib']['free']/2**20:.2f} GiB")],'SM-G5309W　/　真机　/　Android 11 HW1')
    manifest(target)
    sp.run([sys.executable,'-IB','-X','utf8',target/'rear_test.py'],check=True)
    for row in (target/'SHA256SUMS.txt').read_text('utf8').splitlines():
        digest,rel=row.split('  ',1)
        check(sha(target/rel)==digest,rel)
    print('Checked',sha(target/'SHA256SUMS.txt'))
if __name__=='__main__':
    out=base/'work/r12'/('checks'+sys.argv[1])
    to=base/'SM-G5309W-Lab'/name
    check(sys.argv[1].isdigit() and not out.exists() and not to.exists(),'new release only')
    make(out)
    out.rename(to)
