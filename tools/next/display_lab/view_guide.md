# 在电脑上操作 Android 12L ARM64

手机依旧运行 Android 11。这个窗口启动一台独立的虚拟机，适合查看 ARM64 程序、练习中文输入、体验初始设置。在里面修改的内容不会写到手机上。**请勿将本目录内任何文件刷进手机。**

## 打开窗口

1. 在资源管理器打开本目录，双击 **launch.cmd**。左边选择“64 位计算器”“小企鹅输入法”或“初始设置”，点击“启动实验”。只打开窗口不会启动虚拟机。
2. 等右侧出现“可以操作了”再点画面。启动期间会经过系统、欢迎页和所选应用，有时会短暂变黑。看到欢迎页时不用抢先操作。实验在电脑 CPU 上翻译 ARM 指令，冷启动可能需要 6 至 15 分钟，繁忙时更久。
3. 在画面内按住左键拖动可滑动。退出时点“关闭实验”或关闭窗口，临时数据盘随会话删除。换另一个启动项需要重新冷启动。

**无网络、无手机透传、无共享相册。** 只有虚拟显示和输入。不要在这里填账号、密码或个人信息。没有外接手机或安装任意第三方 APK 的入口。

## 在 64 位应用里试算

选“64 位计算器”启动，点击画面上的“最大值”。十进制栏应出现 **18446744073709551615**，下方四组 FFFF，64 个方格全部点亮。下面是虚拟屏幕点击前后的真实帧。

![点击之前](Evidence/before.png) ![点击最大值之后](Evidence/maximum.png)

[触屏事件](Evidence/calculator-events.txt) · [Android 控件文本](Evidence/desktop.xml) · [触控设备](Evidence/tablet.txt) · [启动记录](Evidence/calculator.log)

虚拟机里的应用用 ARM64 原生库计算，Windows 电脑负责模拟 Cortex-A53。这个结果不能证明三星手机的引导程序支持 AArch64。手机上可直接使用单独提供的 ARMv7 版位尺，功能相同。

## 小企鹅输入

选“小企鹅输入法”。看到完整按键后，如果空格上写着 English，先点键盘底行的地球图标。等空格改为“拼音”，用屏幕键盘点 n、i、h、a、o，等候选词出现再点空格。初次载入词库会慢一点。快速连点时画面可能落后，请等候选区更新。用电脑实体键盘敲字会触发小企鹅的硬件键盘模式。

![输入拼音](Evidence/candidate.png) ![提交中文](Evidence/committed.png)

输入界面只在本次虚拟会话中新建。启动脚本会检测空白输入框下方有没有真正画出按键。首次没有画出时会重新打开本次测试的空白输入页，最多两次，之后才会交给你操作。自动测试用的是空白示例，窗口正常使用期间不保留输入画面。

[切换前](Evidence/initial.png) · [拼音模式](Evidence/language.png) · [本轮状态记录](Evidence/states.json)

## 初始设置

选“初始设置”可从 LineageOS 中文欢迎页开始。测试覆盖这个页面的冷启动显示，未走完所有开通步骤。虚拟机无法验证真实 Wi-Fi、蓝牙、相机、基带、扬声器、触屏排线或背光。

![虚拟机欢迎页](Evidence/setup.png)

## 这次改了哪些地方

- 把系统、厂商、产品和系统扩展四组编译属性用同一版本号重新生成，保留系统兼容性检查。两次最终版显示测试中均未见版本不匹配弹窗和应用致命异常。前版 R2 归档保持原样。
- 虚拟显示器用 virtio-gpu，触控用绝对坐标设备。帧缓冲宽 544 像素，Android 逻辑宽 540 像素。左边、右边各有两个边缘像素。高均为 960 像素，密度 240 dpi。
- 同一版前测中，单线程从启动到能点击约 577 秒，多线程约 355 秒。两台机器同时冷启动并伴有其他测试时，最终版的一次计算器测试约 496 秒。**只代表这台电脑上的几轮计时，与手机性能无关。** 可用逻辑 CPU 达到 6 个才自动使用多线程。
- 图形内核从全新源码重建，配置、Image 和 Image.gz 三项完全一致。从 R2 归档提取虚拟机输入，重新生成属性和启动脚本，构建出的系统盘、元数据与 20 块差分也都一致。

[分区属性](Evidence/partitions.json) · [系统差分](Evidence/system.json) · [从归档复建](Evidence/replay.json) · [内核复编](Evidence/kernel.json) · [单线程](Evidence/single.log) · [多线程](Evidence/multi.log) · [全部校验值](SHA256SUMS.txt)

## 本机依赖和检查

这套环境按本机 Windows、Python 3.11 或更高版本、Tk 和 WSL Ubuntu 普通用户配置。Linux 侧要有 Python 3.11 或更高版本、e2fsprogs、QEMU ARM 系统模拟器以及固件数据。本机使用现有的 ~/g5309w/lab/sysroot 工具目录。无第三方 Python 运行时包要求。

保留相邻 Android12L-ARM64-R2 文件夹及其 tar.gz。已有可用系统盘时直接校验复用。缺少缓存时先从 R2 归档取出固定的五项输入，再生成只读系统盘，至少需要 5 GiB 空余空间。检查失败会停止，不覆盖损坏的现存缓存。每次运行使用新的临时数据盘。

在当前目录执行下列 Windows 命令可检查文件、结果、六种缩放下的像素和点击位置，不会启动虚拟机。

```
python -IB -X utf8 verify_lab.py
python -IB -X utf8 check_ui.py --gui
```

若要重新冷启动测试，可在命令行执行下列任一行。输出目录必须还不存在，测试只操作自己的临时虚拟机。

```
python -IB -X utf8 smoke.py calculator check-calculator
python -IB -X utf8 smoke.py typing check-typing
```

## 从源材料复核

以下命令在 Linux 普通用户下、当前目录内执行。使用新报告文件名。复建系统盘还需要 debugfs、脚本中的本机构建工具、可执行的 Linux 临时工作目录与可用空间。原始 ARM64 R2 压缩包和内核源码存档均在相邻目录。内核复编使用 aarch64-linux-gnu GCC 13.2.0 及配套工具，需要 Linux 常规内核编译依赖。工作目录宜放在 WSL 的 Linux 文件系统上。

```
python3 -IB Source/reproduce.py ../Android12L-ARM64-R2/CTC-cortex-A53-Android12L-ARM64-lab.tar.gz ~/view-rebuild.json
python3 -IB Source/desktop_kernel.py ../ARM64/Source/linux-6.18.71.tar.xz Source/recipe ~/view-kernel.json
```

脚本只读输入，在新目录生成结果。与实际刷机有关的操作请看项目首页的 Android 11 说明。
