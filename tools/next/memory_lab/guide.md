# Android 12L 双架构 · 1 GiB 内存实测

**本目录仅供这台电脑离线运行，不能刷到手机。** 这台 SM-G5309W 已使用 [Android 11 HW1](../../SM-G5309W-R11.4-Lite-HW1/请先阅读.html)，本次未修改手机的压缩内存、启动分区或系统库。

## 怎么体验

在资源管理器打开 [launch.cmd](launch.cmd)，选择「64 位计算器」「小企鹅输入法」或「初始设置」，点击「启动实验」。右侧出现可操作提示后，用鼠标点击和拖动。首次运行需要在本机的 Ubuntu WSL 环境里校验镜像。请保留同级的 [ARM64-View](../ARM64-View/使用说明.html) 和 [Android12L-ARM64-R2](../Android12L-ARM64-R2/实验报告.html) 文件夹。

电脑通过 QEMU 翻译 ARM 指令。冷启动可能超过 10 分钟，启动时短暂黑屏可先等待左侧状态变化。模拟器不连接网络、不使用手机摄像头或麦克风，不读取手机存储。关闭窗口后删除当次临时数据。仅提供预设实验，请勿输入个人信息。

- 选择计算器，点击「最大值」，结果应为 18446744073709551615，十六进制显示四组 FFFF。
- 选择小企鹅输入法，点地球键切换拼音，依次输入 nihao，按空格确认「你好」。这份系统预装 F-Droid 112 版 ARM64 小企鹅。真机使用 ARMv7 的 111 版。
- 左侧显示一次**就绪时**的内存快照。「交换已用」是逻辑交换空间的占用量。物理内存用量需要从另外的统计项读取。

![虚拟屏幕点选最大值](Evidence/Desktop/maximum.png) ![虚拟屏幕输入你好](Evidence/Desktop/committed.png)

[点击前的画面](Evidence/Desktop/initial.png) · [拼音候选词](Evidence/Desktop/candidate.png) · [计算器启动记录](Evidence/Desktop/calculator.json) · [小企鹅启动记录](Evidence/Desktop/typing.json)

## 是否值得打开压缩内存

在这个 4 核、1 GiB 的虚拟设备上，**三组配对实验的末次可用内存增加约 141 至 183 MiB**。文件页被回收后再次读取的计数下降，但涉及额外取页操作的主缺页次数增加。不同负载对压缩、回收和再次调入的成本感受不同，不能把这个差值换算成手机提速比例。

同一测试内核分别启用和停用 zRAM。每轮从新的数据盘开始，经过系统启动、框架就绪、安装合成媒体探针、64 位测试、32 位测试和结束六个采样点。每行的两个数依次是关闭和开启后的结果。样本最低值只覆盖六个时点。

|配对及记录|末次可用 MiB|样本最低可用 MiB|文件页重新读入计数|主缺页计数|
|---|---:|---:|---:|---:|
|指令计时一 [关](Evidence/Trials/off1/metrics.json) / [开](Evidence/Trials/on1/metrics.json)|318.8 / 459.7|313.1 / 388.2|637,487 / 406,171|5,193 / 10,734|
|主机计时 [关](Evidence/Trials/off2/metrics.json) / [开](Evidence/Trials/on2/metrics.json)|305.3 / 487.8|281.1 / 383.1|789,015 / 448,323|5,917 / 11,134|
|指令计时二 [关](Evidence/Trials/off3/metrics.json) / [开](Evidence/Trials/on3/metrics.json)|329.4 / 488.3|318.1 / 420.6|619,890 / 416,021|5,019 / 11,905|

两组指令计时使用 QEMU 单线程翻译和虚拟时钟。另一组使用多线程翻译和主机时钟，时间容易受电脑负载影响。同组比较使用同一计时方式、镜像基线、测试应用和内存上限。这里未做持续帧率或耗电评价。

## 384 MiB 的含义

内核以 LZ4 压缩可换出的内存页，按使用量分配池内存，未启用向闪存写回。扣除交换头后可用交换区是 393,212 KiB。**设置 384 MiB 上限不等于增加 384 MiB 的物理内存。**

|在两种位宽都跑完之后|逻辑交换量|压缩池物理占用|两者差值|
|---|---:|---:|---:|
|[指令计时一](Evidence/Trials/on1/memory.txt)|261.9 MiB|53.1 MiB|208.8 MiB|
|[主机计时](Evidence/Trials/on2/memory.txt)|260.0 MiB|52.2 MiB|207.8 MiB|
|[指令计时二](Evidence/Trials/on3/memory.txt)|280.0 MiB|54.0 MiB|226.0 MiB|

表中三列按同一次 Android 内存汇总中的整数 KiB 分别换算，独立四舍五入。压缩池的物理计量包括分配器开销。缓存、内核、应用和取样时点都会影响系统整体可用内存。详见 [Linux zRAM 统计说明](https://docs.kernel.org/admin-guide/blockdev/zram.html) 和 [Android 内存管理](https://developer.android.com/topic/performance/memory-management)。

## 通过的项目和仍有的风险

三组配对共六轮，32 位和 64 位进程都完成了 AAC、Opus 双声道以及 H.264 检查。YUV 色卡每个进程编码和解码各 12 帧，时间戳匹配 12 帧，检查 144 个颜色采样点，最大误差 1。Surface 路径另解出 12 帧。音频和图形都由测试程序合成。编码器由虚拟 Android 软件提供。真机高通硬解数据见 [HW1 报告](../../SM-G5309W-R11.4-Lite-HW1/请先阅读.html)。

**全部 11 轮中 10 轮音视频完整通过。** 另有一次开启压缩的早期多线程运行，32 位 AAC 双声道配置报错。后来的同配置复测通过。保留了[首次失败](Evidence/Trials/stress/codec.txt)、[配置阶段计数](Evidence/Trials/stress/boot.json)和[后续成功](Evidence/Trials/on2/codec.txt)，不能把单次失败直接归因于压缩内存或电脑负载。

[旧内核基线](Evidence/Trials/previous/boot.json)和[第二组开启压缩的指令计时](Evidence/Trials/on3/boot.json)各有一次内存页分配警告，后续测试完成。六点记录都未发现内核 OOM 杀进程计数增长，系统仍可能按策略回收后台应用。无论是否开启 zRAM，都不能保证长时间或高负载下没有内存压力。

## 适配和复查

- 两种 Linux 6.18.71 虚拟内核分别独立构建两次，再从[干净源码复编](Evidence/Kernel/rebuilt.json)一次。各自只新增 [七项配置](Evidence/Kernel/view/delta.json)，包含 LZ4、zsmalloc 和 zRAM。桌面使用虚拟图形内核，合成媒体检查使用独立的测试内核。
- [Android 12L 的 fs_mgr](https://raw.githubusercontent.com/LineageOS/android_system_core/lineage-19.1/fs_mgr/fs_mgr.cpp) 仍会访问新版 [Linux zRAM 驱动](https://raw.githubusercontent.com/torvalds/linux/v6.18/drivers/block/zram/zram_drv.c) 不再提供的并发流数量接口。将对应设置置为 -1 后跳过该旧接口。原来只配置容量时[还无法启用交换](Evidence/Trials/untyped/boot.json)。
- 按照 Android 虚拟设备的规则，只给 /dev/block/zram0 指定已有的交换设备类型，用原策略校验文件标签，未增加许可规则。Android 12L 全系统运行时为 Enforcing。网络、上海时区和双架构配置见[身份记录](Evidence/Trials/on1/identity.txt)。
- 桌面只分发相对 ARM64-View 的 288 个差分块，已包含[媒体适配](../Media-Compat/实验报告.html)。两次独立复建的系统盘 SHA-256 一致。关闭本窗口后，仍可单独打开旧版窗口。

在这个文件夹运行 `python -IB -X utf8 verify.py` 可离线检查文件和试验记录，不会连接手机或启动虚拟机。

[复测和编译说明](Source/README.md) · [11 组试验索引](Evidence/trials.json) · [桌面镜像复建记录](Evidence/Desktop/repeat.json) · [SHA-256 文件清单](SHA256SUMS.txt)
