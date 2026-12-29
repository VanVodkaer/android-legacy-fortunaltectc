# 旧内核上的 Android 12L 双架构实验

**手机仍运行 [Android 11 精简版 HW1](../../SM-G5309W-R11.4-Lite-HW1/请先阅读.html)。** 这份 R9 在电脑上用 QEMU 测试 64 位 Android 和 32 位旧驱动。来宾系统有真正的 arm64-v8a 和 armeabi-v7a 进程，指令由电脑模拟执行。这里没有可供手机安装的升级包。

这台 SM-G5309W 的 [骁龙 410](https://www.qualcomm.com/news/releases/2013/12/qualcomm-technologies-introduces-snapdragon-410-chipset-integrated-4g-lte) 支持 64 位。现有引导版本 G5309WKEU1AOI1 能否按 [Linux AArch64 启动约定](https://docs.kernel.org/arch/arm64/booting.html) 把控制权交给 64 位内核，尚缺本型号证据。手机目前启动的是 ARMv7 内核与 zygote32。虚拟机中通过的 64 位 APK 不能直接装到当前手机运行。

## 先看能用到哪一步

| 项目 | 可核对的结果 | 验证范围 |
|---|---|---|
| 双架构应用 | [32 位](Evidence/Boot/apps03/app32.png) 与 [64 位](Evidence/Boot/apps03/app64.png) JNI 程序启动，另有 [64 位整数运算](Evidence/Boot/apps03/maximum.png) | 虚拟系统，4 个 Cortex-A53 核心，1 GiB 内存 |
| 输入法 | 预装小企鹅，实际执行 [拼音输入](Evidence/Boot/apps03/chinese.png) | 使用虚拟输入设备和固定测试文字 |
| 旧驱动 | [8 个模块入口](Evidence/ABI/modules/details.txt)，两种传感器描述信息 | 查询模块元数据，未打开手机硬件 |
| 播放 | 32 位及 64 位各四类音量曲线，另各测两种播放格式 | 验证系统接口和播放进度，未测声学效果 |
| 板级内核 | [双次构建记录](Evidence/Kernels/board-repeat.json)，[主板检查](Evidence/Board/board.json) | 离线编译与接口检查，未在手机启动 |

[总览](../请先阅读.html) · [上一版 3.10 实验](../Native64-12L/实验报告.html) · [可交互的较新内核桌面](../Native64-Mix/实验报告.html) · [文件校验表](SHA256SUMS.txt)

## 低内存下的应用切换

每轮从新建的空白数据盘启动。依次打开六个应用，再分别在两种位宽的音频处理负载下切回，合计 12 次。按应用包名和进程号比对原进程是否仍在。缓存回收按进程去重，包含测试应用以外的缓存进程。换入、换出和主缺页均是安装结束到测试结束的累计增量，页大小为 4 KiB。

@TABLE@

六轮实验使用同一个修复后的设置服务。每档只改最后两级内存回收阈值，前四级保持 72、90、108、126 MiB。默认档最后两级为 216、315 MiB，中间档为 180、240 MiB，较低档为 144、180 MiB。压缩交换区均为 384 MiB。

每轮切回 12 次，默认档两轮都没保住原进程，中间档平均保住 8 次，较低档平均保住 11 次。要兼顾切回体验和内存压力，下一轮优先验证中间档。它平均每轮换出 8,948.5 页，比较低档的 11,974.5 页少 25.3%，换入页也少 35.5%。代价是每轮平均多重开 3 次。这里只测了两轮，无法据此判断真机最适合哪档。换出指写入内存中的压缩交换区，和写手机闪存是两回事。

[逐轮统计](Evidence/summary.json) 和 [进程切换原始记录](Evidence/Boot/middle03/switch.txt) 可用于复核。主缺页和换页会随调度变化。QEMU 的耗时不能代表手机速度，未将试验阈值写入手机。修复设置服务之前的试跑单独归档，没有混进上表。

## 怎样修正内核接口和音频

1. **文件属性查询**。为 3.10.28 增补 [statx](Kernel/statx.diff) 基础字段，使用原有 VFS 路径。32 位和 64 位各在 8 种路径、4 个掩码下重复 32 次，与原接口对照，共 2,048 次。另查 12 次错误返回。暂未实现创建时间等扩展字段，强制刷新和禁止刷新请求明确返回不支持。[调用测试](Evidence/ABI/both/excerpt.txt)
2. **Binder 通信**。加入 Android 使用的[单向事务负载通知](Kernel/async.diff)。在相同早期系统盘上，只补文件接口时出现 281 条通知设置错误，补齐 Binder 后为 0。保留协议 8，两种方向各核对 128 次请求与回复。负载统计另用 [900 组合成输入](Evidence/Kernels/binder.txt) 测试，未在手机制造高负载。
3. **音量映射**。旧配置引用缺失的 XML，策略载入失败时，应用还能写入音轨，但查询不到有效音量档位。补回同一版本的 [Android 12L 配置文件](VirtOnly/disk03/surround_sound_configuration_5_0.xml)，两种架构各恢复媒体 0 至 15、铃声和通知 0 至 7、闹钟 1 至 7 的逐档变化。各写入 3 秒的 48 kHz 立体声和 44.1 kHz 单声道 PCM，验证播放头前进至少半秒，方向单调。[缺项时](Evidence/Boot/before01/route.txt) · [补齐后](Evidence/Boot/route01/route.txt) · [归档重放](Evidence/Boot/route02/route.txt)

虚拟系统还去掉了重复的网络权限配置包，以及缺少对应硬件服务的可选充电策略声明。保留平台网络权限、网络栈、Health 2.1 和电池服务。[文件级差异](VirtOnly/disk03/audit.json) 中可检查权限、标签和未改变的文件。

## 老驱动和设置服务

**传感器**。旧库使用机型名查找厂商模块。仅改变属性仍无法找到它。只在虚拟系统里增加一个指向原库的相对链接之后，转接库与厂商库都能列出 K2HH 加速度计和 GP2A002 距离传感器。加速度计报告最短采样间隔 10 毫秒。两份库内容未改。此检查未接管系统传感器服务，也没有采集数据。相机仅检查方法表，未打开镜头。

[原始查找](Evidence/Boot/plain02/route.txt) · [只改属性](Evidence/Boot/select02/route.txt) · [加入别名](Evidence/Boot/alias02/route.txt)

**启动稳定性**。一次冷启动出现 [SQLite 连接池关闭异常](Evidence/Settings/failed/stack.txt)。该轮保留为失败样本。修改 LineageSettingsProvider，使文件迁移先于数据库对象共享，表迁移时继续使用已有连接。原有三张设置表的迁移逻辑保留。[源代码差异](Source/settings_lab/provider.diff)

从相关代码抽取并发读写场景，在两种位宽的测试应用中各运行 32 次。旧逻辑 64 次读到已关闭的连接，修复逻辑 64 次均读回预期值。测试数据库由程序创建，测的是文件迁移和延迟读取之间的时序。完整系统只在新数据盘冷启，尚未验证带真实旧设置的原地升级。[测试输出](Evidence/Boot/sessions01/route.txt)

## 在这台电脑复核

- 双击 `check.cmd`，校验目录文件并重新判断已归档的数据。保留相邻的 Native64-12L、Native64-Mix 及原有实验环境。
- `run-abi.cmd` 和 `run-modules.cmd` 运行内核与旧模块检查。用 `run-apps.cmd` 重放应用和中文输入，`run-route.cmd` 重放音频。设置服务用 `run-sessions.cmd`。传感器可对照 `run-plain.cmd` 与 `run-alias.cmd`。
- `run-normal.cmd`、`run-middle.cmd`、`run-light.cmd` 每次只跑一档。每次新建工作目录，使用本机 Ubuntu 的 QEMU 和内存临时盘。运行结束后按窗口提示查看结果。不要并发启动多份。
- 分析与构建环境见 [源码说明](Source/README.md)。BoardOnly 和 VirtOnly 对应不同目标，均未提供刷写入口。

## 仍待实机验证

Linux 主线的三份 Grand Prime 设备树分别对应 [SM-G530W](https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/qcom/msm8916-samsung-gprimeltecan.dts)、[SM-G530FZ](https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/qcom/msm8916-samsung-grandprimelte.dts) 和 [SM-G530H](https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/qcom/msm8216-samsung-fortuna3g.dts)。本机的 [SM-G5309W 电信版固件记录](https://samfw.com/firmware/SM-G5309W/CTC/G5309WKEU1AOI1) 只用于确认型号和软件版本，不能据此判断启动执行状态。没有使用其他型号的引导文件。

虚拟机日志保留了麦克风静音状态查询返回 -38、无以太网服务、部分权限拒绝及早期启动告警。系统能进入桌面，不能据此确认实体基带、相机预览、触控、蓝牙、录音、通话、GPU 或硬件编解码全部可用。实验系统使用旧内核和开发签名，运行时没有连接实体 USB 或外部网络。
