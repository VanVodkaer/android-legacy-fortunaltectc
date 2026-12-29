"""Copy approved releases on the local workstation after two complete hash checks."""
from pathlib import Path
import re,sys,shutil,hashlib,subprocess as sp,json,statistics
here=Path(__file__).resolve().parent
base=here.parents[1]
home=base/'SM-G5309W-Lab'
sys.path.insert(0,str(here.parent/'ctc115'))
from render import render,manifest,check,sha
def verify(src,target):
    index=src/'SHA256SUMS.txt'
    check(sha(index)==target,'Index mismatch')
    actual={p.relative_to(src).as_posix() for p in src.rglob('*') if p.is_file() and p!=index}
    known=set()
    for s in index.read_text('utf8').splitlines():
        value,name=s.split('  ',1)
        check(name not in known and name in actual,name)
        f=src/name
        check(not f.is_symlink() and f.is_file() and sha(f)==value,name)
        known.add(name)
    check(actual==known,actual-known)
    return len(actual)
def publish(folder,src,target,caption):
    dest=home/folder
    local=base/'work'/'r115'/('preview-'+folder+'-'+target[:10])
    check(not dest.exists() and not local.exists() and src.is_dir() and re.fullmatch('[a-f0-9]{64}',target),str(local))
    verify(src,target)
    shutil.copytree(src,local)
    verify(local,target)
    caption(local)
    manifest(local)
    sha2=sha(local/'SHA256SUMS.txt')
    verify(local,sha2)
    if folder=='Mobile64':
        sp.run([sys.executable,'-IB','-X','utf8',str(local/'verify_mobile.py')],check=True)
    if folder=='Native64-Rev11':
        sp.run([sys.executable,'-IB','-X','utf8',str(local/'verify_board.py')],check=True)
    check(not dest.exists(),str(dest))
    local.rename(dest)
    print(dest.name,verify(dest,sha2),'verified,',sha2)
def mobile(path):
    def load(s):return json.loads((path/'Evidence'/s).read_bytes())
    a,b,c=(load(n+'.json') for n in ('armv7','arm','arm64'))
    x=load('phone-armv7.json')
    y=load('phone-lab.json')
    data=load('apk01.json')
    fast=x['tests']
    check([t['android_total_ms'] for t in fast]==[643,521,502] and y['events'][2].endswith('ms=71500'),'sample')
    times=statistics.median(t['engine_us'] for t in fast)/1000
    md=f"""# 位尺　同一项计算，三种运行方式

## 当前手机怎么选

日常用 [位尺 · 本机版](APK/WeichiARMv7.apk)。点选 2³²、2⁶³ 或最大值，查看 64 个二进制位，切换十进制和十六进制，或反转位序。程序在这台手机的 32 位 Android 上直接运行。ARMv7 可以用多条指令处理 64 位整数，操作数的位数和程序的 ABI 是两个概念。

| 安装包 | 所需系统 | 实际执行 |
|---|---|---|
| [本机版 · 25,114 字节](APK/WeichiARMv7.apk) | 支持 armeabi-v7a 的 Android 8.0 以上 | 当前手机直接调用 ARMv7 JNI，适合日常使用 |
| [原生 64 位 · 25,112 字节](APK/Weichi64.apk) | 提供 arm64-v8a 应用环境的 Android 8.0 以上 | Android 12L 虚拟设备已安装试用。当前真机缺这个 ABI |
| [实验版 · 40.2 MiB](APK/WeichiLab32.apk) | 支持 armeabi-v7a 且可运行内置辅助程序的 Android | 当前手机启动独立的 ARM64 虚拟机，演示经过 ART 和 JNI 执行的固定工作负载 |

三版包名各自独立，均未申请 Android 权限。两个真机测试包已在验证后卸载。安装仅需选中一个 APK，通过 Android 自带安装界面操作。实验版会占用更多 CPU 和内存，离开界面或就绪后空闲三分钟会停止。它不提供导入其他应用、通用安卓桌面或手机硬件直通功能。

## 实机记录

真机为 SM-G5309W，运行 R11.4 Lite HW1、Android 11、armv7l。先后测试两个包，每一轮前后分别核对开机标识。结果均未出现手机重启。

| 记录 | 测量值 | 这个数字的范围 |
|---|---|---|
| 本机版三次冷进程启动 | 643、521、502 ms | Android 启动统计 TotalTime，中位 521 ms |
| 本机版原生库初始化和自检 | 中位 {times:.3f} ms | Java 侧计时，不含界面加载 |
| 本机版进程常驻内存 | 中位 {statistics.median(t['rss_kib'] for t in fast)/1024:.1f} MiB | 只代表取样当时的 RSS |
| 实验版内核、ART 与 JNI 就绪 | 71.5 秒 | 真机单次，客体内存 96 MiB，包含启动和模拟开销 |

两种计时的起止点不同，不能将二者直接相除作为 CPU 性能倍数。真机的两轮操作都通过了 5 项检查，覆盖无符号最大值 18446744073709551615、十六进制表示、2⁶³ 和反转位序等。[本机版记录](Evidence/phone-armv7.json) · [实验版记录](Evidence/phone-lab.json)

![真机直接运行 ARMv7](Evidence/armv7-32.png)　![同一手机运行实验版](Evidence/lab-32.png)

[本机版 2⁶³](Evidence/armv7-63.png) · [实验版 2⁶³](Evidence/lab-63.png)

## 为什么有模拟版

高通 Snapdragon 410 的 Cortex-A53 核能执行 AArch64。当前手机运行 AArch32 内核和 32 位 Android 应用进程，缺少原生装载 64 位库的路径。指令集、内核入口、Android 进程和驱动兼容要逐层成立。应用无法自己把手机内核切为 64 位。

实验版由手机的 ARMv7 界面接收按钮操作，使用静态 ARMv7 QEMU 运行单核 Cortex-A53 虚拟机。客体运行 Linux 6.18.71、Android 12L ART 和打包在只读 EROFS 里的原生版程序。客体只执行这个 APK 的计算入口和 JNI，界面仍画在手机原来的 Android 11 上。测试不读手机分区，不提供网络、任意外部命令或 USB 转发。

[Arm 的执行状态说明](https://documentation-service.arm.com/static/67ac57fb091bfc3e0a9479cc) · [Linux AArch64 启动条件](https://docs.kernel.org/arch/arm64/booting.html) · [Android ABI 说明](https://developer.android.com/ndk/guides/abis)

## 如何复核

用 Python 3.11 或更新版本，在此目录执行以下命令检查文件清单、APK 内的 ELF 类型、嵌入内容摘要和真机记录。该步骤不会连接手机。

~~~text
python -IB -X utf8 verify_mobile.py
~~~

在 Linux 上另装 qemu-system-aarch64、支持 --extract 的 fsck.erofs 和 Android SDK apksigner 后，可以独立复测。APKSIGNER 支持指向 apksigner.jar，FSCK_EROFS 和 QEMU_AARCH64 可指定工具路径。工具只在临时目录解出本包内容。

~~~text
python3 -IB verify_mobile.py --runtime --extract-test --signatures
~~~

电脑已经从实验版 APK 的实际偏移读取只读镜像，校验内置 APK 与独立 64 位版逐字节一致，内置 JNI 也与该 APK 的库一致。在 PC 上重新跑通 {data['positive']} 组有效和 {data['invalid']} 组无效输入，比对每条回答。[实测记录](Evidence/apk01.json) · [结果序列](Evidence/apk01.log) · [组件哈希](Evidence/index.json)

| 文件 | SHA-256 |
|---|---|
| WeichiARMv7.apk | `{a['sha256']}` |
| Weichi64.apk | `{c['sha256']}` |
| WeichiLab32.apk | `{b['sha256']}` |

三包的本地测试签名证书 SHA-256 为 `{a['signer_sha256']}`。证书仅表明同一测试签名，不能代表三星或应用商店认证。包内没有签名私钥。

## 代码与来源

[应用源码和构建脚本](Source/tools/next/mobile_app/build.py) · [普通 ARMv7 算法](Source/tools/next/mobile_app/armv7/metric.c) · [ARM64 算法](Source/tools/next/mobile_app/arm64/metric.c) · [客体入口](Source/tools/next/mobile_init.c) · [验证脚本](verify_mobile.py)

- Android 12L 的工具和运行库来自 [本地构建对应的源码清单](Source/Android/all-source-commits.xml)，见 [Android 许可](Source/Android/NOTICE.html.gz)。依赖 LineageOS 19.1 源码、已构建的 ctcvirt64 工程和交叉工具链。
- [Linux 6.18.71 源码](Source/Linux/linux-6.18.71.tar.xz) 配套 [ashmem 补丁](Source/Linux/ashmem.patch)、[配置](Source/Linux/config) 和 [构建脚本](Source/tools/next/build_mobile_kernel.sh)，遵循 [GPL-2.0](Source/Linux/GPL-2.0.txt) 与各源文件标识。此内核只用于客体。
- [Ubuntu 的 QEMU 8.2.2 与依赖源码](Source/QEMU/ubuntu-sources.tar) 包含原始压缩包、Debian 打包信息和版本记录。[QEMU 许可](Source/QEMU/LICENSE) · [GNU GPL](Source/QEMU/COPYING) · [GNU LGPL](Source/QEMU/COPYING.LIB) · [构建脚本](Source/tools/next/build_mobile_qemu.sh)。
- [工程复建条件](Source/构建说明.md) 说明外部依赖。完整安卓源码、编译输出和原签名私钥不随应用分发，重新签名产生新 APK 哈希。
"""
    notes="""# 位尺工程的构建条件

交付目录保存了应用和辅助程序源码、内核和 QEMU 侧的源码与构建配方。原始构建机为 x86_64 Ubuntu 24.04。先用 verify_mobile.py 检查现成 APK，验证运行不需要构建整个 Android。

## Android 应用

LAB 指向 Linux 实验目录。los19 是按 Android/all-source-commits.xml 同步的 Android 12L/LineageOS 19.1 代码树，已建成 host aapt2、mkfs.erofs、JDK 11、SDK 32、Clang r416183b1 和 ctcvirt64 的系统输出。tools/next/mobile_app/build.py 从 LAB/los19 及其 out 读取工具。使用新的输出标签，目录已存在时脚本会拒绝覆盖。首次会在实验目录为本地复建生成新的签名材料，请自行保管。

~~~sh
export PYTHONPATH="$PWD/tools:$PWD/tools/next"
python3 tools/next/mobile_app/build.py w101 armv7
python3 tools/next/mobile_app/build.py w101 arm64
~~~

## 运行实验版

1. 使用 Ubuntu 24.04 中的交叉工具和库，版本参考 QEMU/sources-armhf.json 及 QEMU/ubuntu-sources.tar 中各 Sources.entry。工具目录为 LAB/mobile64/host/rootfs，ARMv7 硬浮点静态库为 LAB/mobile64/rootfs。将 QEMU 原始源码置于 LAB/mobile64/qemu-8.2.2，源码包中的 qemu 等子目录放在 LAB/mobile64/sources 下。CTC_DISK=1 bash tools/next/build_mobile_qemu.sh 选择带 virtio-blk 的构建。脚本应用 Ubuntu 跳过无关 EDK2 解包的补丁并创建专用设备配置。
2. 在 LAB/mobile64/kern101/tree 解开 Linux 源码，按补丁文件的 a/ 和 b/ 前缀用 patch -p1 应用 ashmem.patch。用 Linux/config 作为 kern101/out/.config，运行 bash tools/next/build_mobile_kernel.sh kern101。依赖 aarch64-linux-gnu-gcc 与常用 kbuild 工具。
3. 只读运行环境需要 LAB/sysroot 下的 ARM64 Linux 交叉环境，以及 LAB/a53-product/out 下已经构建的 ctcvirt64 系统和 soong 中间文件。mobile_rootfs.py 的发布副本省去了最后会被移除的独立 LP64 探针文件，其他部分沿用原构建流程。下列标签只作示例。

~~~sh
python3 - <<'PY'
import os
from pathlib import Path
from mobile_rootfs import make
m=Path(os.environ['LAB'])/'mobile64'
make('ui101',disk=True,app=m/'w101/arm64/Weichi64.apk',kernel=m/'kern101/out/arch/arm64/boot/Image')
PY
python3 tools/next/mobile_app/build.py w101 arm ui101
~~~

用以上步骤重新签署的 APK 具有新的哈希，只能与自身的组件清单比对。模拟程序不接收外部镜像或其他 APK。"""
    (path/'Source/构建说明.md').write_text(notes,encoding='utf8')
    render(md,path/'实验报告.html','真机原生版适合日常计算。实验版用于核对 Android 12L 的 64 位指令、ART 与 JNI。',[('本机 APK','24.5 KiB'),('冷启动中位','521 ms'),('真机按钮检查','两版各 5/5'),('离线输入复测','293 / 293')],'SM-G5309W　/　应用实验　/　Android 11 与 12L')
if __name__=='__main__':
    if sys.argv[1]=='Mobile64':publish('Mobile64',Path(sys.argv[2]),sys.argv[3],mobile)
    elif sys.argv[1]=='Native64-Rev11':
        from native_doc import native
        publish(sys.argv[1],Path(sys.argv[2]),sys.argv[3],native)
    elif sys.argv[1]=='Android12L-ARM32-R2':
        from r2_doc import doc
        publish(sys.argv[1],Path(sys.argv[2]),sys.argv[3],doc)
    else:raise SystemExit(2)
