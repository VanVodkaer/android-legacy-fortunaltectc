# ARM32 R3 的重建和验证

## 本机复核

从本目录的上一级 Android12L-ARM32-R3 打开终端。Windows 下可用 Python 3.11 或更高版本运行 `python -IB -X utf8 verify_r3.py`。它会检查归档内容、两次复编、板级和虚拟差分，以及各轮的核心输出。Windows 命令文件会使用本机既有的 Ubuntu 和本地 QEMU。

```sh
python3 -IBu replay.py --mode abi
python3 -IBu replay.py --mode board
python3 -IBu replay.py --mode audio
python3 -IBu replay.py --mode apps
```

每条命令使用新的输出目录。请逐条运行，可在末尾指定 WSL 主目录内尚不存在的目录。abi 在没有磁盘的 ARMv7 虚拟机中测试接口。board 只核对重建结果。audio 和 apps 从空白数据盘冷启 32 位虚拟机，apps 还会执行桌面和小企鹅测试。重放需要本机既有的 `~/g5309w/lab/sysroot`、e2fsprogs 和足够临时内存。不使用手机、主机网卡或用户应用。启动时间、进程号、日志和画面细节可能随调度变化。

- [R2 档案](../../Android12L-ARM32-R2/实验报告.html) 提供基线。脚本先校验打包文件，再只提取固定的普通文件。板级差分以 R2 板级系统为父版。虚拟差分在同一板级系统上先应用 R2 的 virtual.delta，再应用本版差分。两者的顺序和指纹不能互换。
- [生成工具](armv7_lab/disks.py) 比较文件系统路径、数据块、权限、链接和扩展属性。成品只含差分及核验资料。重放时每一步重建都核对整盘指纹，再只读执行 e2fsck。原始文件不写入。
- [音频测试](armv7_lab/Route.java) 在虚拟机中请求两条静音 PCM 音轨，按 Media、Ring、Alarm、Notification 查询音量。最小进度要求为半秒。结果不包含麦克风采样或实际声学测量。前后对照见 Evidence 下各目录的 findings.json 和 route.txt。
- [并发修复](settings_lab/fix.py) 使用双架构实验中同一份设置服务。APK 大小、AndroidManifest 和资源未改，修改的是 classes.dex 和对应签名条目。没有提供签名私钥。

## 在现有环境中复编

内核沿用 GPL-2.0，见 [许可证](../Kernel/COPYING)。Android 开源部分参见 [Apache 2.0](Apache-2.0)。内核输入为已校验解开的 R2 归档，其中包含 R11.2 内核源、R2 补丁和虚拟板级支持。交叉工具链沿用 R2 的 Android ARM GCC 环境。以下是本机目录示例。以普通用户从 Android12L-ARM32-R3 根目录运行，输出目录必须是新的 Linux 路径。

```sh
R2="$HOME/g5309w/lab/ctc12r2/archive01"
TOOL="$HOME/g5309w/toolchain"
JOBS=5 python3 -B Source/armv7_lab/build.py board "$R2" "$TOOL" Kernel "$HOME/ctc-r3-board"
JOBS=5 python3 -B Source/armv7_lab/build.py virt "$R2" "$TOOL" Kernel "$HOME/ctc-r3-virt"
python3 -B Source/armv7_lab/probe.py make "$HOME/ctc-r3-probe" "$HOME/g5309w/cross" Source/virt_binder_pair.c Source/bridge_lab/stat_check.h
```

[构建脚本](armv7_lab/build.py) 会检查基线和补丁指纹，在独立内存目录中生成内核，核对最终符号表、原始 Image 及 zImage 内部压缩流。8 条板级构建告警和 13 条虚拟构建告警原样保留在 Kernel 下。除便于复核的执行入口外，开发脚本还依赖原工作区、同批交叉工具和相邻源码树。该归档不能单独从零全编 Android。

## 参考

- [statx 系统调用](https://man7.org/linux/man-pages/man2/statx.2.html) 与 [内核补丁](../Kernel/vfs32.diff)。支持基础字段。创建时间等扩展字段未实现，请求强制同步或禁止同步会收到不支持。
- [Binder 驱动参考](https://github.com/torvalds/linux/blob/v6.18/drivers/android/binder_alloc.c) 与 [内核补丁](../Kernel/notify32.diff)。ARM32 保留 64 位 Binder 协议元素，用户应用指针仍为 32 位。
- [LineageOS 19.1 音频服务](https://raw.githubusercontent.com/LineageOS/android_hardware_interfaces/lineage-19.1/audio/common/all-versions/default/service/service.cpp) 将 SoundTrigger 归为可选接口。移除前逐一检查 R2 板级及虚拟盘中 ELF 文件的显式依赖，保留接口库。静态引用无法覆盖所有动态加载，故同时执行实际虚拟启动并保留查找失败的计数。
- [设置服务基线](https://github.com/LineageOS/android_lineage-sdk/blob/lineage-19.1/packages/LineageSettingsProvider/src/org/lineageos/lineagesettings/LineageSettingsProvider.java)。本版使用的修改和对照测试详见同工作区的 Native64-12L-Core。
