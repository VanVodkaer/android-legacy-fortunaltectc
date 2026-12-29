# Android 12L 双架构与老款驱动库

**仅供电脑离线实验，严禁刷入手机。** 这份系统盘可在电脑上启动 64 位 Android，同时运行 32 位程序。手里的 SM-G5309W 仍运行 [Android 11 HW1](../../SM-G5309W-R11.4-Lite-HW1/请先阅读.html)，只能原生安装支持 ARMv7 或无需本地库的兼容应用。

## 在这台电脑上体验

从资源管理器双击 [launch.cmd](launch.cmd)。在窗口选「64 位计算器」「小企鹅输入法」或「初始设置」，点击「启动实验」，等左侧提示可以操作。鼠标单击模拟触摸，按住可拖动。冷启动实测需要数分钟，有时会超过十分钟。

- 用「64 位计算器」点「最大值」。十进制结果是 18446744073709551615，十六进制显示四组 FFFF。只能凭计算结果确认功能，位宽另外通过进程记录核对。
- 用「小企鹅输入法」点地球键切到拼音，输入 nihao，选「你好」或按空格。这里使用 112 版 ARM64 输入法，手机保留已验证的 111 版 ARMv7。
- 预设使用电脑上的 Ubuntu WSL、Python 和 QEMU。WSL 需要至少 5 GiB 可用空间，请保留相邻的 [ARM64-Lite](../ARM64-Lite/实验报告.html)、[ARM64-View](../ARM64-View/使用说明.html) 和 [Android12L-ARM64-R2](../Android12L-ARM64-R2/实验报告.html)。启动时会检查参考盘和本次差分。
- 没有虚拟网卡，没有手机 USB、摄像头或麦克风透传。每次使用新的临时数据盘，正常关闭后删除。无需连接手机，请勿输入个人资料。

![点击最大值后显示无符号 64 位上限](Evidence/Desktop/maximum.png) ![小企鹅输入法已提交你好](Evidence/Desktop/committed.png)

[点击前](Evidence/Desktop/initial.png) · [触摸与启动时间](Evidence/Desktop/states.txt) · [拼音候选](Evidence/Desktop/candidate.png) · [输入测试过程](Evidence/Desktop/typing.json) · [系统和内核](Evidence/Desktop/identity.txt)

## 老驱动的兼容进展

旧厂商库只有 32 位。实验让 32 位进程加载这些库，同时保留 64 位运行时。加载器只能在同一位宽的地址空间内链接。不同位宽的进程可以通过 Binder 交互。当前并未建立各项硬件从应用到物理设备的完整通路。

|对照条件与记录|模块加载|服务依赖解析|Adreno 库加载|
|---|---:|---:|---:|
|[仅挂入板级厂商目录](Evidence/Runtime/vm02/excerpt.txt)|7 / 12|4 / 8|7 / 7|
|[再补齐引用的文件](Evidence/Runtime/vm03/excerpt.txt)|9 / 12|8 / 8|7 / 7|
|[加入同源 32 位链接器](Evidence/Runtime/vm04/excerpt.txt)|12 / 12|8 / 8|7 / 7|
|[单盘，默认样本路径](Evidence/Runtime/vm07/excerpt.txt)|12 / 12|6 / 8|7 / 7|
|[单盘，指定样本所属目录](Evidence/Runtime/vm06/excerpt.txt)|12 / 12|8 / 8|7 / 7|
|[同一单盘重复验证](Evidence/Runtime/vm08/excerpt.txt)|12 / 12|8 / 8|7 / 7|

模块包括相机、传感器及各自的包装层，另有 NFC、图形缓冲、合成、主音频、两套 RIL 和两个 JPEG 库。每个模块在单独的 32 位进程中加载并检查对应符号。8 个服务仅交给链接器列出依赖，未启动守护进程。7 个 Adreno 库未向真实 GPU 下发命令。

保留了单盘 6 / 8 的对照。两个失败样本是相机和 Wi-Fi，解析 libxml2.so 的间接依赖时找不到 libandroidicu.so。实验把服务当作普通文件保存，默认搜索路径跟原服务不同。为样本指定与模块一致的隔离搜索路径后，两次均为 8 / 8。三次的系统盘完全相同，差别在独立测试程序的配置。可对照 [默认配置](Evidence/Runtime/vm07/init.c)、[指定路径的配置](Evidence/Runtime/vm06/init.c) 和 [Android 链接器命名空间](https://source.android.com/docs/core/architecture/partitions/linker-namespace)。

## 两种内核分别测了什么

**Linux 3.10.28** 采用同源 Rev11 的 ARM64 虚拟机配置。单盘运行时测试中，AArch64 和 ARMv7 的 ART 程序各自算出 2096128。两边轮流作为 Binder 客户端和服务端，每个方向完成 128 次事务，传输 261390 字节。此项使用专用测试环境，只验证两种位宽、程序入口和通信。[复测步骤](Source/README.md)需要保留 [Native64-Rev11](../Native64-Rev11/实验报告.html)。

**Linux 6.18.71** 提供完整虚拟桌面。4 个虚拟 Cortex-A53 核心，内存 1 GiB。Android 12L、SDK 32、双 Zygote、SELinux 强制模式、SwiftShader 和 384 MiB LZ4 压缩交换区一起启动。计算器这轮开机完成标志在 283 秒左右出现，约 421 秒可操作，已验证触摸后数值改变。输入法另一轮从启动到确认文字共约 639 秒。电脑采用 QEMU 指令翻译，耗时不能用来推算手机速度。

## 1 GiB 下的音视频复测

媒体测试使用同一系统盘的副本，只变更了跟踪脚本所在的 8 个磁盘块。每轮均从空白数据盘开始。每种位宽都完成了 AAC、Opus 双声道、H.264 色卡和 Surface 测试。320 × 240 色卡每次编码、解码各 12 帧，12 个时间戳全匹配，144 个采样点最大误差 1。使用的是 Android 软件编解码器。

|记录|末次可用内存|六次采样中最低值|主缺页|内存分配警告|
|---|---:|---:|---:|---:|
|[启动参数 10](Evidence/Media/wm10-01/metrics.json) · [音视频](Evidence/Media/wm10-01/codec.txt)|460.3 MiB|421.8 MiB|10249|0|
|[启动参数 100](Evidence/Media/wm100-01/metrics.json) · [音视频](Evidence/Media/wm100-01/codec.txt)|453.0 MiB|335.3 MiB|10626|0|

两次指定了不同的 [内核可用内存水位参数](https://docs.kernel.org/admin-guide/sysctl/vm.html)，采样记录没有读回参数实际值。两行只代表独立复测，不能据此推荐调大参数。交互系统维持原有设置。更完整的内存对照和先前出现过的警告见 [压缩内存实验](../ARM64-Lite/实验报告.html)。

## 体积和精简取舍

静态分析覆盖 135 个入口，按 [仅厂商目录](Evidence/Dependencies/vendor.json)、[补依赖](Evidence/Dependencies/dependencies.json)、[应用兼容映射](Evidence/Dependencies/adapted.json) 三个阶段，需人工复核的入口从 31 个降至 4 个，最后为 0。实际整合只选择动态测试覆盖的 27 个入口与依赖，涉及 100 个板级文件，约 18.45 MiB。

为保持 1400 MiB 只读盘容量，在实验副本移除独立音乐播放器 Eleven。仍保留日历和日历数据、两套中文字体、两种位宽的 WebView、原键盘和小企鹅。保留原来的虚拟图形、音频和电话服务。8 个服务样本以不可执行的普通文件保存。其余 3151 个普通文件的内容与原盘一致。系统盘余 2400 KiB，这个数字与手机可存照片和应用的空间无关。

[首次构建清单](Evidence/first.json) · [独立重建](Evidence/repeat.json) · [离线验收程序](verify.py) · [包内文件校验](SHA256SUMS.txt)

## 距离实机原生 64 位还有什么

骁龙 410 的 Cortex-A53 支持 AArch64。手机当前启动链已证实能进入 32 位内核，尚未验证在这台电信版 Rev11 上能以 AArch64 把控制权交给 Linux。即使交接成立，还要逐项验证真实板卡的内存、显示、触控、存储、相机和通信。详见 [Linux ARM64 启动要求](https://docs.kernel.org/arch/arm64/booting.html) 和 [Android 应用 ABI](https://developer.android.com/ndk/guides/abis)。本目录没有可刷机的 boot、Recovery 或系统包。

