# R9 复核和构建记录

## 重放

在已配置的本机 Ubuntu 中使用普通用户，保留整个 SM-G5309W-Lab 的目录关系和原有 QEMU 工具。Windows 端的 check.cmd 只读校验。需要 Python 3.11 或更新版本。以下命令从 Native64-12L-Core 根目录执行。

```sh
python3 -IB -X utf8 verify_core.py
python3 -IBu replay.py --ram-work --mode abi
python3 -IBu replay.py --ram-work --mode route
```

每个命令独立运行。脚本依次检查 Native64-Mix、Native64-12L 和本版内容，使用前两版的已核验数据重建虚拟盘。默认输出在 WSL 用户主目录下全新目录。虚拟盘只在临时位置应用差分，运行中只读。命令行不接受外部系统镜像、任意 APK 或物理块设备。需要足够的临时内存，避免与其他大型构建同时运行。

| 模式 | 观察内容 |
|---|---|
| abi、modules | 一次性内存盘，测试内核接口或只读旧模块信息 |
| before、route | 补齐音频配置之前和之后的 32 / 64 位播放及音量 |
| plain、alias | 厂商模块原始选择与仅虚拟机映射 |
| sessions | 合成 SQLite 数据库与并发读取，对照查询和迁移顺序 |
| apps | 两种位宽应用、64 位整数运算和小企鹅输入 |
| normal、middle、light | 固定的一组前台任务，三种进程回收阈值 |

before 使用早期设置服务。其余整机重放均使用修改后的服务。要单独核对音频改动，以 Evidence/Boot/before01 与 route01 为准，两者设置服务相同。route02 来自将当前归档还原后再次启动。Evidence/Settings/failed 是另一次失败启动的独立摘录，不在成功样本中。全部成功样本的用途与版本写在 Evidence/runs.json。重放会重新测量，启动耗时、PID 和换页数都可能变化。

## 变更来源

- [内核重建脚本](bridge_lab/build.py) 复用上版 [基线和源码说明](../../Native64-12L/Source/README.md)。Kernel 中的 statx.diff 和 async.diff 应用在上版补丁之后。内核源码与修改沿用 GPL-2.0，参见 [许可证](../Kernel/COPYING)。两个目标的配置、二次编译记录和调用入口检查分开保存。
- [文件查询实现](bridge_lab/stat_patch.py) 参考 [Linux 4.14 fs/stat.c](https://github.com/torvalds/linux/blob/v4.14/fs/stat.c) 及 [statx 接口](https://man7.org/linux/man-pages/man2/statx.2.html)。沿用旧内核权限检查和读取路径，报告基础字段。支持掩码和错误处理范围由 [字段对照](bridge_lab/stat_check.h) 确定。
- [单向事务通知](bridge_lab/binder_patch.py) 参考 [Linux Binder 分配器](https://github.com/torvalds/linux/blob/v6.18/drivers/android/binder_alloc.c)。运行时检查通信和通知开关。低内存记账分支由 [离线合成案例](bridge_lab/check_async.c) 覆盖。
- [音频策略](https://source.android.com/docs/core/audio/implement-policy) 的 XML 来自同版 frameworks/av/services/audiopolicy/config。原设置服务来自 [LineageOS 19.1](https://github.com/LineageOS/android_lineage-sdk/blob/lineage-19.1/packages/LineageSettingsProvider/src/org/lineageos/lineagesettings/LineageSettingsProvider.java)。[变更](settings_lab/provider.diff) 和 [内存阈值变更](Middle/components.diff) 保留在源码目录，Android 开源部分参见 [Apache 2.0](Apache-2.0)。
- [探针](driver_lab/enumerate.c) 根据 libhardware 的模块选择规则查找传感器模块。virtual 平台只在 alias 和 sessions 模式下增加映射。板级镜像不应添加这个别名。

## 内核复编

在上版记录的交叉工具链准备好、原始源码仍在的前提下，从本版目录运行。以下示例输出路径必须先不存在。

```sh
python3 -IB Source/bridge_lab/build.py board ../Native64-12L Kernel "$HOME/ctc-r9-board"
python3 -IB Source/bridge_lab/build.py media ../Native64-12L Kernel "$HOME/ctc-r9-virt"
```

使用与本机构建时相同的环境和路径。用于复核系统的 replay.py 不需要重新编译。Source 下其余开发脚本记录制作过程，部分依赖本机 LineageOS 19.1 源码树、Soong 构建图和旧实验目录，单独复制到另一台电脑不能从零全编 Android。未随包分发签名私钥、手机用户数据、厂商固件下载器或刷机脚本。
