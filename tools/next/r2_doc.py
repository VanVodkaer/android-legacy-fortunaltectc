"""Windows HTML and Markdown for the ARM32-only CTC 12L experiment."""
import json,subprocess as sp,sys
from render import render,sha,check
def doc(path):
    def load(name):return json.loads((path/'Verification'/name).read_bytes())
    runner=load('run/checked.json')
    image=load('system.json')
    board=load('image.json')['boot']
    archive,=list(path.glob('*.tar.gz'))
    code=sha(archive)
    check(runner['fcitx']['application_bits']==32 and runner['fcitx']['pinyin'] and board['lab_only'],'R2')
    check(load('replayed.json')['board/boot.img']==board['sha256'] and image['sha256']==load('replayed.json')['system/system.ext4'],'roundtrip')
    sp.run([sys.executable,'-IB','-X','utf8',path/'verify_r2.py',archive,'--sha256',code],check=True)
    md=f"""# Android 12L · ARM32 R2

**这是一份电脑实验归档。不要刷入手机。** 它把已适配的 32 位驱动改动和中文输入移到 Android 12L。手机继续使用已实刷的 Android 11 HW1。

[打开归档]({archive.name}) · [离线校验工具](verify_r2.py) · [复建指南](Source/README.md)

## 中文输入

使用空白数据盘冷启动，先选择小企鹅，再通过虚拟触屏切换到拼音，逐键输入 nihao，按空格确认。测试应用收到了两个已提交的汉字，输入框已退出组词状态。下面两张图都来自这次虚拟机测试。

![按键输入和候选词](Verification/run/first.png) ![提交你好后的输入框](Verification/run/chinese.png)

先前自动点击使用带导航栏的坐标，点到字母 X。R2 按 540 × 960 无导航栏画面和实际键盘高度计算落点，校验目标应用与输入法都走 ARMv7 进程。[输入事件和进程记录](Verification/run/ime.txt)

## 系统与应用

| 测试 | 已验证范围 |
| --- | --- |
| 启动与显示 | Android 12L，API 32，四核、1 GiB 虚拟机。SELinux 为 Enforcing。屏幕密度从 240 调至 252 再回到 240，SystemUI 进程未更换，时钟显示恢复。 |
| 图形与 JNI | 真实窗口绘制在虚拟屏幕上。无权限应用调用 ARMv7 本地库，指针宽度 32 位，校验值 2,096,128。 |
| 计算应用 | 本机 ARMv7 版完成两个窗口测试，最大输入为 18,446,744,073,709,551,615。宽整数的计算结果无法证明处理器已进入 64 位执行状态。 |
| 应用组件 | 93 个原有 APK 的摘要保持一致，加入版本码 111 的小企鹅和 24 个配套库，最终共 94 个 APK。保留 Camera2、短信、电话、双卡、系统键盘、WebView 和蓝牙。 |
| 网络与电池 | 删除了与平台签名权限包重复的副本，保留 InProcessNetworkStack。撤下缺少厂商实现的可选充电策略声明，电池和连接服务可查询。两条原有启动错误未再出现。 |
| 语言与网络参数 | 保留上海时区、阿里授时、小米探测与华为后备地址。实验机没有接入外网，只核对参数。 |
| 空间 | 移除主题、动态壁纸选择器等后，系统分区空闲从 {image['first_free']/2**20:.2f} 增至 {image['after_trim']/2**20:.2f} MiB。加入小企鹅后剩 {image['final_free']/2**20:.2f} MiB。静态壁纸仍由图库处理。 |

![ARMv7 本地接口](Verification/run/app32.png) ![计算应用边界值](Verification/run/maximum.png)

[启动属性](Verification/run/identity.txt) · [完整测试记录](Verification/run/checked.json) · [系统改动](Verification/system.json) · [服务与 WebView](Verification/detail.json)

## 驱动和内核

板级内核沿用原来的 Rev11 配置。加入 Android 11 已实测的高通视频优先级控制，修正无线接口参数、音频配置依赖、系统节点输出长度、电源统计和 Binder 地址类型。首次构建与从原始源码归档复建的内核摘要相同。编译仍有 [8 条告警](Source/kernel-r2/warnings.txt)。启动镜像沿用上一版 12L 的设备树、内存盘、命令行与尾标。重建的板级镜像、系统盘、虚拟盘和差分逐项一致。

本地库核对了 135 个入口、455 个读取对象。另一台通用 ARM64 虚拟机加载本版 ARM32 用户空间，12 个动态库加载成功，7 个服务程序通过链接检查。跨 32 位和 64 位的 Binder 通信双向各 128 次。两次测试使用不同的虚拟内核。

**尚未通过实机验证。** 手机启动链、触屏、蜂窝网络、GPU、摄像头、音频、蓝牙、休眠和充电都还需要单独验证。虚拟机未提供三星的真实硬件，设备服务可能报告缺少硬件。不要把通用虚拟机的运行结果当作本机可以启动 ARM64 的证据。

[内核复建](Verification/rebuilt-board.json) · [镜像复建](Verification/replayed.json) · [本地依赖](Verification/abi.json) · [另一台虚拟机的测试](Verification/separate-vm.json) · [启动头](Source/board/boot.json)

## 完整性

归档共 {archive.stat().st_size:,} 字节。下面是完整文件的 SHA-256 值。

```text
{code}
```

在当前文件夹执行以下命令即可只读验证。校验器只检查归档与已记录结果。要实际重新跑一轮，按[复建指南](Source/README.md)在 Linux 主机上操作。

```powershell
python -IB -X utf8 verify_r2.py {archive.name} --sha256 {code}
```

[小企鹅软件来源](https://f-droid.org/zh_Hans/packages/org.fcitx.fcitx5.android/) · [Android 支持的 ABI](https://developer.android.com/ndk/guides/abis) · [网络组件源码](https://android.googlesource.com/platform/packages/modules/NetworkStack/+/adfbdeedd0072d9a544d079faecc9f65de3d219d/Android.bp)"""
    (path/'实验报告.md').write_text(md,encoding='utf8')
    render(md,path/'实验报告.html','只在电脑上运行。请不要把归档中的镜像写入手机。',[('运行环境','ARMv7'),('系统组件','94 个 APK'),('拼音提交','你好'),('内核复建','一致')],'SM-G5309W　/　Rev11　/　Android 12L　/　R2')
