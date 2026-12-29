# Android 12L 双架构实验镜像 · R2

**只用于电脑上的 QEMU。请勿交给 TWRP、Odin 或任何手机刷写工具。** 这份系统的内核和 Android 运行时都使用 AArch64。采用通用虚拟硬件，和 SM-G5309W 的原厂引导接口不同。

[系统欢迎页](Verification/run/display.png) · [运行 ARMv7 应用](Verification/run/app32.png) · [运行 ARM64 应用](Verification/run/app64.png) · [位尺 64](Verification/run/maximum.png) · [拼音候选词](Verification/run/second.png) · [中文上屏](Verification/run/chinese.png)

## 验证结果

R2 调整了空白数据盘上的输入法冷启动测试。上一版复测有时键盘还在计算高度，另有输入框保留英文前缀的情况。现在等布局稳定后才点屏幕，必要时重新打开本地测试输入框。验证条件仍要求收到完整的“你好”，不能带英文前缀。归档所附这次测试使用了一次输入框重开，没有改小企鹅 APK。

| 项目 | 实际观察 |
| --- | --- |
| 引导和进程 | 64 位 Linux 6.18.71，模拟 Cortex-A53 四核，分配 1 GiB 内存。Android 12L，API 32，zygote64_32，两个应用运行时均启动，SELinux 为 Enforcing。 |
| 镜像空间 | 保持 1,400 MiB 的只读系统盘。启用 ext4 共享数据块，清理了虚拟环境用不到的 NFC 应用、动态壁纸和主题选择器。余 15,073,280 字节。保留原键盘、两套 CJK 字体和双架构 WebView。 |
| 实际应用 | 在空白数据盘上安装两个普通测试 APK。JNI 分别报告 32 和 64 位，均计算得 2,096,128。系统界面修改密度再复原，SystemUI 进程号保持不变。 |
| 中文输入 | [小企鹅输入法](https://f-droid.org/zh_Hans/packages/org.fcitx.fcitx5.android/) 的 F-Droid 112 版来自系统分区。原始 APK 保留签名，24 个 ARM64 库逐一核对。进程指令集为 arm64。在软键盘点地球键切换拼音，逐键点 nihao 并确认候选词，测试页收到“你好”。 |
| 64 位计算 | 应用只含 arm64-v8a 原生库。自动打开后 2³² 显示为 0000 0001 0000 0000。实际点击最大值，输入框与结果分别为 18446744073709551615 和 FFFF FFFF FFFF FFFF。 |
| 地区 | 中文，亚洲上海时区，小米联网检测、华为后备地址和阿里云时间源。虚拟机没有网卡，只核验配置读取。 |

解包后 `demo/Weichi64.apk` 是可单独安装的普通 ARM64 工具。它没有网络、相机、存储或联系人权限。原机目前使用 32 位 Android，不能直接安装它。发布目录另放了一份相同的 [位尺 64 安装包](Apps/Weichi64.apk)。

## 复测

准备普通 Linux 用户环境、Python 3.11 或更高版、QEMU 8.2 系统模拟器及 e2fsprogs 1.47。预留 6 GiB 空间。解压实验包后在根目录执行以下命令。不要以 root 身份运行。

```sh
sha256sum -c SHA256SUMS
python3 -B demo/run_android_lab.py trial-01 --limit 4800 --apps --ui-cycle --weichi --ime
```

第一次全系统模拟启动可能需要十几分钟或更久。每次指定一个新目录。脚本没有 USB 透传、物理机分区或网络接口，只会创建临时虚拟盘。退出后留下模拟器日志、测试状态和画面。脚本不会安装应用到真实手机。

## 适用范围

这份镜像运行在 [QEMU virt](https://www.qemu.org/docs/master/system/arm/virt.html) 上。显示采用内存帧缓冲和 SwiftShader。窗口验证覆盖首屏和应用画面，无法证明真实面板、相机、基带、音频、蓝牙、充电或待机功耗。测试日志中仍有部分同构虚拟 CPU 上的 cpuset 移组请求被拒、无线硬件服务查找和不支持的图形扩展提示，没有因此放宽访问权限。测试期间未记录应用崩溃或系统崩溃。离线自检不代表日常使用稳定性。

三星现有启动链只实测通过了 32 位交接。需要确认固件支持的 AArch64 入口，核对内存映射、设备树和 32 位厂商驱动的兼容层，才适合推进原机启动。请保留现有手机系统和 Recovery。

## 源码和复核

镜像基于 [LineageOS 19.1](https://github.com/LineageOS/android/tree/lineage-19.1)。归档中的 `sources/dual` 含固定源码提交及此虚拟产品的叠加目录，`kernel` 含内核基线、配置、补丁与重编工具，`sources/fcitx` 含小企鹅相应的 F-Droid 源码存档。未附带整个 Android 源码树或任何本地签名私钥。上游 Android 12L 的启动与 ABI 约束可参见 [Android ABI 指南](https://developer.android.com/ndk/guides/abis) 和 [Linux arm64 启动文档](https://docs.kernel.org/arch/arm64/booting.html)。

如果更换应用签名或自行修改软件，需要重新生成期望的哈希值。内核重建记录、应用签名摘要、镜像检查和实测摘要分别在 `verification` 下。完整性清单用于发现损坏，不能代替身份认证。
