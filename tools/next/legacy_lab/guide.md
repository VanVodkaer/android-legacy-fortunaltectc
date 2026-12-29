# 用 3.10 内核启动 64 位 Android 12L

**这份实验在电脑上完成，不能刷入手机。** 这轮把 Android 12L 双架构系统从较新的通用内核移到了与手机同源的 3.10.28 内核，启动到图形界面，运行了真实的 32 位和 64 位 Android 应用。ARM 指令由电脑上的 QEMU 执行，虚拟主板没有手机的屏幕、射频和相机硬件。

这台 SM-G5309W 仍在运行 [Android 11 精简版 HW1](../../SM-G5309W-R11.4-Lite-HW1/请先阅读.html)。骁龙 410 的 Cortex-A53 能执行 64 位指令。要在手机上原生运行 ARM64 应用，还需要原厂引导在这块 Rev11 主板上以 AArch64 交接、能启动的 64 位内核、双架构 Android 和一整套能工作的驱动。目前缺少第一步的实机证据。只支持 arm64-v8a 的应用仍无法直接装在这台手机上。

## 先看运行结果

| 检查 | 本次结果 | 原始记录 |
|---|---|---|
| Android 启动 | SDK 32，内核 aarch64，zygote64_32，SELinux Enforcing | [系统属性](Evidence/Boot/apps/identity.txt) · [界面](Evidence/Boot/apps/display.png) |
| ARMv7 和 ARM64 应用 | 两个进程分别加载自身位宽的 JNI 库，求和均为 2,096,128 | [32 位](Evidence/Boot/apps/app32.png) · [64 位](Evidence/Boot/apps/app64.png) |
| 位尺 | 64 位程序从 2³² 切换到 2⁶⁴−1，界面与返回值一致 | [最大值](Evidence/Boot/apps/maximum.png) · [控件树](Evidence/Boot/apps/maximum.xml) |
| 中文输入 | 小企鹅 112 的 ARM64 版从拼音 nihao 提交两个汉字，编辑框已结束组字 | [输入过程](Evidence/Boot/apps/keyboard.png) · [你好](Evidence/Boot/apps/chinese.png) |
| 进程通信 | 32 位调 64 位、64 位调 32 位，每个方向 128 次，分别传送 261,390 字节 | [底层记录](Evidence/ABI/ion/excerpt.txt) |
| 共享内存 | 两种位宽各做 8 组，两端分配、共享和导入，分别覆盖 3,134,464 字节 | [ABI 汇总](Evidence/ABI/ion/passed.json) |
| 软件音视频 | 两个位宽都完成 AAC、Opus、H.264 色卡及 Surface 测试 | [编解码结果](Evidence/Boot/media/codec.txt) · [第二轮](Evidence/Boot/repeat-media/codec.txt) |

每轮使用四个虚拟 Cortex-A53 核心、1 GiB 内存、384 MiB 压缩交换区和 540 × 960 画面。虚拟机不接网卡或手机 USB，不用手机数据。小米、华为探测地址和阿里时间服务器只检查配置值，联网结果见真机报告。桌面使用虚拟帧缓冲和 SwiftShader，应用内的硬件加速标记不能证明 Adreno 在工作。

## 手机主板适配到了哪一步

板级目标保留 MSM8916、FORTUNA_CTC、HX8389C 面板、MDSS、双卡检测和三星原有的 ION 支持。虚拟机专用显示与内存设备没有编入这个目标。两次独立构建得到一致的板级内核，另有两种供 QEMU 使用的构建。三个版本分别核验配置与符号表。

- 在 893 个设备树节点中，有 352 个启用且携带 compatible。32 位内核编译结果匹配 274 个，64 位匹配 276 个，原有匹配未减少。此处统计编译进内核的匹配关系，硬件能否实际初始化仍需开机验证。[节点表](Evidence/Board/board.json)
- 复核 1,055 项结构布局、1,280 条合成数据和 126 项相机 ISP 与显示 MDP 接口。双卡 GPIO 使用合成输入，没有读取手机 SIM 卡。[测试汇总](Evidence/Board/suite.txt) · [双卡](Evidence/Board/cases.json)
- 在独立的 ARM32 进程中加载相机、传感器、图形、主音频、RIL 等 12 个老模块并检查入口，同时检查 7 个图形库和 8 个服务的依赖。服务未用真实硬件启动，加载成功不能代表摄像头出图、蜂窝通话或蓝牙配对成功。[模块结果](Evidence/ABI/ion/excerpt.txt) · [前一版依赖分析](../Native64-Mix/实验报告.html)

板级文件只有一个压缩的 Linux 内核。没有手机启动包，没有替换固件，也没有把别的 G530 子型号当成电信版。适配依据见 [Rev11](../Native64-Rev11/实验报告.html)、[接口复核](../Native64-IO1/实验报告.html) 和 [双卡适配](../Native64-IO2/实验报告.html)。

## 旧内核怎样跑起新系统

1. 补齐块设备映射、文件系统 ACL、内存映射随机化设置，以及两种位宽的部分系统调用。检查 12 个入口，修正 AArch64 取时路径和 32 位 time64 兼容入口。六种时钟共做 24,576 次区间比对，另有 6 组 32 位 time64 校验。[内核变更](Kernel/board.json) · [系统调用](Evidence/Kernels/syscalls-media.json)
2. 修复 Binder 中调用方安全上下文传递，补齐 Android 旧内核分支对 cgroup v1、传统流量统计和 memfd 的使用。只在指定旧内核和实验机配置下启用对应分支。没有把 eBPF 缺失当成成功。[系统源码差异](Source/Android/components.diff)
3. 最早的虚拟机没有可用 ION 堆。音视频测试即使返回码为 0，两个进程仍分别有 6 项不可用。加入只使用内存的普通 ION 堆后，设备节点声明缺失仍导致失败。补上与现有设备源码一致的声明后重测，全程保留虚拟机的 SELinux 强制模式。[失败项](Evidence/Controls/no-ion/codec.txt) · [节点缺失记录](Evidence/Controls/missing-declaration/observations.json) · [节点声明](Source/Android/ueventd.diff)
4. 每个位宽分别完成 AAC 24 帧与 Opus 25 帧的往返测试。立体声每路相关系数大于 0.99，串扰低于 0.03。320 × 240 H.264 色卡编码和解码各 12 帧，时间戳全部相符，144 处亮度和色度采样最大误差 1。另一路 Surface 测试的 12 帧亮度均合格。使用 Android 软件编解码器，真机高通硬解结果请看 [HW1 报告](../HW1-Checks/说明.html)。

## 1 GiB 低内存对照

默认保留原有内存回收策略。实验配置只将两个缓存档位从 216 和 315 MiB 降到 144 和 180 MiB，前四档 72、90、108、126 MiB 不变，进程优先级也不变。这些调节只在指定的虚拟机生效。

@TABLE@

缓存回收统计整轮测试。合并内核和 ActivityManager 对调整值至少为 900 的缓存进程的回收，排除脚本主动停止应用，再按 PID 去重。主缺页、换入和换出为全系统从应用安装完毕到测试结束的增量，页大小为 4 KiB。空栏表示该用例没有采集相同指标。详细值见 [统计表](Evidence/summary.json)、[默认配置](Evidence/Boot/media/memory.txt) 和 [试验配置](Evidence/Boot/cache-media/memory.txt)。

切换测试先依次打开两个 JNI 应用、位尺、输入框及两种位宽的合成色卡。进行一次 64 位音视频负载后逐一回访，再换 32 位负载并重复。每轮有 12 次回访。核对前台窗口、前后进程号和启动类型，SystemUI 也必须保持原进程。最早使用系统时钟和设置的两轮受到权限对话框与窗口焦点影响，均已作废，不计入比较。[中断记录](Evidence/Controls/interrupted-switch/switch.txt) · [默认回访](Evidence/Boot/switch/visits.json) · [调整后回访](Evidence/Boot/cache-switch/visits.json)

第二轮调换了两组的启动顺序。默认两轮都没有保住原进程，调整后分别保留了 11 次和 10 次，合计 21 / 24。每次的进程号与 Android 报告的冷热启动类型一致。两组回访累计换出分别是 13,655 页和 31,164 页。调整后少了重复启动，代价是换页增多。这里的交换区在压缩内存里，不能把换出页数换算成闪存写入量。样本少，且两台虚拟机共享电脑算力，无法据此推算手机提速或省电比例。[默认复测](Evidence/Boot/repeat-switch/visits.json) · [调整复测](Evidence/Boot/repeat-cache-switch/visits.json)

## 查看、重放和限制

- **只看结果** 可用 [报告源文](实验报告.md)、[用例目录](Evidence/runs.json) 和 [文件校验值](SHA256SUMS.txt)。双击 check.cmd 只读核验归档，不会发出手机指令。
- **在这台电脑上复测** 请保留相邻目录和原有 Ubuntu WSL 工程。运行 run-abi.cmd 检查底层，run-apps.cmd 检查两种位宽和中文输入，run-media.cmd 检查音视频，run-switch.cmd 检查应用回访。每次从全新数据盘运行。这里用固定脚本记录结果，如需操作桌面，使用 [交互实验版](../Native64-Mix/实验报告.html) 的 launch.cmd，它使用另一套内核。[复建说明](Source/README.md)
- **控制占用** 相对上版虚拟系统只改 9 个文件，另 3,241 个普通文件保持一致，4,268 项扩展属性逐一核对。系统盘增量是 788 个 4 KiB 块，含索引共 3,230,808 字节。原始盘为 1,400 MiB，剩余空间有限，使用前要校验父盘，不适合往里继续塞应用。[差异审计](Evidence/System/system.json)
- **仍未解决** 通用虚拟机缺少手机的充电控制、蓝牙和部分厂商服务，日志还有权限拒绝、部分 Binder 特性、跟踪文件、eBPF 和设备配置告警。没有用屏蔽告警的方式宣称全部功能正常。[运行告警](Evidence/Boot/apps/observations.json) 只统计已列出的类别。

原理与接口可查 [Linux ARM64 启动要求](https://docs.kernel.org/arch/arm64/booting.html)、[Android ABI](https://developer.android.com/ndk/guides/abis)、[进程控制组](https://source.android.com/docs/core/perf/cgroups)、[网络流量统计](https://source.android.com/docs/core/data/ebpf-traffic-monitor)、[Android 内存回收](https://source.android.com/docs/core/perf/lmkd) 和 [ION 与共享缓冲区](https://source.android.com/docs/core/architecture/kernel/dma-buf-heaps)。这些资料用于核对接口。本机的构建和运行结论以随附记录为准。

