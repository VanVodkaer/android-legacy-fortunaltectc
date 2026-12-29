# Android 12L · 双位宽媒体实验

**手机继续使用已经实测的 Android 11 和桌面 scrcpy 快捷方式。这个目录用于在电脑上体验 Android 12L、检查媒体驱动实验，不能刷入手机。**

## 打开实验桌面

在资源管理器里双击 [launch.cmd](launch.cmd)，选择「64 位计算器」「小企鹅输入法」或「初始设置」，点击「启动实验」。等状态变为可以操作后，在右侧画面点击和拖动。冷启动通常要几分钟，电脑繁忙时可能超过 15 分钟。

[ARM64-View](../ARM64-View/使用说明.html) 目录需要和本目录并排保留。启动时会核实基线，再在 WSL 内构造独立的系统盘。用户数据只保留到本次窗口关闭。窗口没有手机透传、联网或共享个人文件的入口。不要输入真实账号、密码或个人数据。

|版本|在什么地方运行|验证范围|
|---|---|---|
|Android 11 HW1|SM-G5309W 真机，32 位|高通 H.264 硬解、AAC 编解码和 scrcpy 投屏。手机没有安装本目录的库或测试 APK|
|Android 11 媒体副本|电脑上，32 位|从同一份系统镜像开始，换用虚拟显示、测试内核和独立数据盘，只启动到媒体服务阶段|
|Android 12L ARM32|电脑上，32 位|模拟设备，软件编解码，四组配置对照和视频测试|
|Android 12L ARM64|电脑上，双位宽|QEMU 的 4 核 Cortex-A53 和 1 GiB 内存，运行 Android 的 64 位及 32 位进程，检查音频、视频、图形和输入法|

**桌面演示。** 点击计算器「最大值」，应显示 18446744073709551615。输入法模式下切换到拼音，逐键输入 nihao，按空格确认。下面两张图是新系统的虚拟屏幕实测帧。

![计算器的 64 位最大值](Evidence/Desktop/maximum.png) ![小企鹅提交中文](Evidence/Desktop/committed.png)

## 视频为何有时能开，有时超时

第一步修复了虚拟图形驱动对 YUV 4:2:0 格式的支持。原先软件解码器申请 320×240 的缓冲区时，灵活 YUV 和 YV12 两种格式都会失败。新库实现分平面内存布局以及 Y、Cb、Cr 的锁定访问，检查边界并保持 48 字节句柄。32 位和 64 位的合计增量为 588 字节。

第二步排查首次编码超时。只改图形驱动后，Surface 路径可用，直接送入 YUV 的路径有时仍在配置编码器时超时。相同诊断系统的两次冷启动分别有[成功记录](Evidence/Android12L/tracePass64/codec.txt)和[失败记录](Evidence/Android12L/trace64/codec.txt)。[诊断日志](Evidence/Android12L/trace64/trace-armeabi-v7a.log)显示 H.264 编码器配置超过时限。

在这个 Android 12L 基线中，如果没有开启硬件接口清单检查，[HIDL 服务查询](https://raw.githubusercontent.com/LineageOS/android_system_libhidl/lineage-19.1/transport/ServiceManagement.cpp)每次要多等一秒。[CCodec 配置时限](https://raw.githubusercontent.com/LineageOS/android_frameworks_av/lineage-19.1/media/codec2/sfplugin/CCodec.cpp)为 1.5 秒。已确认[设备清单](Evidence/YUV/device.xml)列有图形分配器、映射器和合成器，[框架清单](Evidence/YUV/software.xml)也列出了软件编解码服务。为两种位宽的系统库启用 Android 自带的严格清单选项后，两库合计增加 356 字节。保留原来的超时限制和 SELinux 强制模式。

|同一 APK 的多线程冷启动对照|320×240 分配失败|找不到图形服务|MediaCodec 报错|视频结果，两个进程分别验证|
|---|---:|---:|---:|---|
|[原始基线](Evidence/Android12L/original64/counters.json)|14|57|2|两条路径都失败|
|[只修图形库](Evidence/Android12L/graphics64/counters.json)|0|58|4|Surface 通过，原始 YUV 失败|
|[图形库和严格清单](Evidence/Android12L/dual64/counters.json)|0|0|0|两条路径都通过|

上表是三次实际运行中特定日志的条数。它们会随进程初始化顺序变化，不能换算成整机速度或耗电量。前两列统计的是分配 320×240 图像失败和尝试启动不存在的图形服务。除了这些指定日志，虚拟机中仍有与设备缺失及受限权限有关的日志。

## 视频完整性

- **原始像素。** 代码生成 12 帧 320×240 色卡，分别送入 H.264 编码器和解码器。逐帧比对显示时间戳，并在每帧四个象限检查 Y、U、V。32 位系统和双位宽系统的两个进程均解出 12 帧，时间戳全部一致，144 个采样点中最大绝对误差为 1。
- **Surface。** 用图形接口送帧，再从解码器收取 12 帧，检查输出字节数和亮度。不同软件编码器允许产出不同码流。没有把码流逐字节一致列为跨实现条件。
- **内存布局。** 取出实际函数，用两种 ABI 检查 5,160 组有效布局、5,160 组裁剪和 23,744 组异常输入。两边返回的 165,120 字节布局记录逐字节相同。
- **复建。** 先用原参数验证 4 个系统库都可逐字节复建，再做两轮独立编译。生成的系统盘、元数据和 280 个区块的差分均一致。系统文件净增加 944 字节，差分文件约 1.10 MiB。前一个数字不代表安装时的磁盘占用。

[ARM32 完整记录](Evidence/Android12L/dual32/codec.txt) · [ARM64 首次验证](Evidence/Android12L/dual64/codec.txt) · [另一次冷启动](Evidence/Android12L/repeat64/codec.txt) · [布局验证](Evidence/YUV/layout.json) · [系统改动](Evidence/YUV/upgrade.json)

从候选材料重新构建并运行了 [ARM32](Evidence/Replay/dual32/codec.txt) 和 [ARM64](Evidence/Replay/dual64/codec.txt) 两个副本。ARM64 复测期间虚拟内核有[一次内存页分配警告](Evidence/Replay/dual64/replay.json)，发生在虚拟磁盘提交请求时。该次测试随后正常完成。1 GiB 的虚拟机没有启用交换空间，应用切换或并发任务仍可能卡顿。

这里使用软件 H.264，不能证明手机上的 Adreno、相机、显示或视频硬件已经支持 64 位。真机的高通硬解数据请看 [HW1 实测报告](../../SM-G5309W-R11.4-Lite-HW1/请先阅读.html)。

## 投屏声音与 Opus

**真机继续用 AAC。** [实测记录](Evidence/handset.json)显示在手机的 34 个常规编解码组件中，AAC 可正常往返 25 帧，但创建 Opus 编码器失败。已在 Windows 的 scrcpy 快捷方式指定 AAC。短时连接实测可启动图像和声音通道，音质没有做主观听测。[scrcpy 的音频选项](https://github.com/Genymobile/scrcpy/blob/v3.3.4/doc/audio.md)也支持这样设置。

在电脑上，从同一份 Android 11 系统镜像的独立副本开始验证。副本只使用通用软件媒体组件，因此常规列表基线为 25 个。真机含有高通组件，两者总数不同。

|Android 11 副本|常规名称数|Opus 默认往返|
|---|---:|---|
|[原配置](Evidence/Android11/baseline/audio.txt)|25|创建编码器失败|
|[开放通用 Codec2](Evidence/Android11/normal/audio.txt)|54|可以编码。旧 OMX 解码器不接受组合在一起的初始化数据，拆分后能解码|
|[调整旧解码器顺序](Evidence/Android11/opus/audio.txt)|54|通过，但也增加了其他组件|
|[只开放 Opus](Evidence/Android11/minimal/audio.txt)|27|通过，原来 24 个非 Opus 条目的顺序、规范名称及硬件标志不变|

[最小化配置](Config/media_codecs_c2.xml)由 Android 11 和 12L 两份已核实的清单分别生成，结果相同。它配合副本的媒体启动设置，把旧的解码器名称映射到 Codec2。直接复制 XML 到另一部设备并不能保证得到相同结果。没有修改手机的媒体属性、系统分区或 APEX。

为确认声音数据真的完成了往返，测试程序生成每个声道都不同的 48 kHz 合成信号，没有打开麦克风，也不采集或播放用户音频。测量时先对齐编解码延迟，再比较有重叠的音频帧。下表取 Android 11 最小化配置。

|编码|参与比较的双声道帧|左声道相关性|右声道相关性|交叉相关性|
|---|---:|---:|---:|---:|
|AAC|43,008|0.99731|0.99736|0.01672|
|Opus|39,936|0.99212|0.99326|0.02555|

同声道相关性接近 1、交叉相关性接近 0，说明这段测试信号中的左右声道得到保留。它不能代替实际扬声器、麦克风或蓝牙耳机测试。

## 校验和复现

在本目录运行 `python -IB -X utf8 verify_media.py`，只对现有文件做离线复核，无需连接手机。[复现说明](Source/README.md)列出了在当前电脑重建和重新运行测试的命令。[完整性清单](SHA256SUMS.txt)包含源码、桌面差分、测试 APK 和证据。

运行桌面时，需要当前电脑的 Windows Python、Tk、WSL Ubuntu、QEMU 和原有的本地实验目录。测试 APK 严格限定给虚拟系统，切勿向手机安装。想使用投屏，请直接开桌面的 scrcpy 快捷方式。

