# SM-G5309W 运行内存实测

## C4.4 能释放多少内存

在一台 1 GiB 的 Rev11 上，打开设置、设置搜索、小企鹅输入法，回到桌面并息屏。四轮开启优化时，三个应用的图形内存合计回收中位数为 **14.59 MiB**。四轮关闭时均为 **0 MiB**。两组中桌面、设置、搜索、输入法进程在每轮前后都保持原进程。使用前没有分配过这些图形资源时，不能再省一遍。

**切回有成本。** 按上一轮是否释放过图形资源分组，重新打开设置的中位耗时为 463 毫秒和 262 毫秒，搜索为 364 毫秒和 291 毫秒。两组键盘显示时间都约 0.67 秒。三次短时间返回设置分别为 240、199、178 毫秒，前台窗口的图形资源在 5 次检查中保持 5,570,560 字节。计时样本少，后台换页、首次绘制和进程状态都会影响结果。

### 实现

[状态机](../tools/next/ctc_memory12/IdleState.h) 跟踪同一进程的绘图窗口。最后一个窗口失去绘图表面后才开始计时。设置、设置搜索、小企鹅等待 20 秒，Trebuchet 桌面等待 60 秒。只要有一个窗口重新获得表面，便取消回收。连续切换也只保留一个待处理计时任务。

到期时，[渲染线程](../tools/next/ctc_memory12/CtcIdle.inc) 再检查是否有活动窗口和 OpenGL 上下文，满足条件才调用 Android 12L 原有的图形清理函数。应用界面再次显示时由系统重建上下文。没有新后台服务或定时轮询。补丁不向应用发送内存不足通知，不停止进程，也不清应用数据。SystemUI、相机服务和第三方应用不在名单内。内核、zRAM、系统回收阈值、默认应用和动画设置保持原样。

### 真机对照

2026 年 12 月 28 日，Android 12L C4.4，使用同一台手机、同一次启动。用[无权限测试输入框](../tools/next/ctc_display12/ime_probe/Field.java)验证 `nihao` 能输入“你好”。每轮都先使用上述界面，再回到桌面息屏。只切换测试开关，没有手动清后台或主动发送 trim 命令。首轮 C01 用于预热，不计入回收中位数。数据见[测量记录](../manifests/memory-c4.4.json)。

| 轮次 | 回收开关 | 设置 | 设置搜索 | 输入法 | 三项合计 |
| --- | --- | ---: | ---: | ---: | ---: |
| C02 | 关 | 0 | 0 | 0 | 0 |
| C03 | 开 | 5.25 | 5.21 | 4.04 | 14.50 |
| C04 | 开 | 5.25 | 5.27 | 4.04 | 14.56 |
| C05 | 关 | 0 | 0 | 0 | 0 |
| L01 | 开 | 5.19 | 5.39 | 4.04 | 14.62 |
| L02 | 关 | 0 | 0 | 0 | 0 |
| L03 | 关 | 0 | 0 | 0 | 0 |
| L04 | 开 | 5.19 | 5.33 | 4.10 | 14.62 |

单位为 MiB。高通 KGSL 驱动的进程 `kernel` 计数按字节记录，表中先取差值、换算到两位小数再相加。C 组同时采集两份 `dumpsys meminfo`，L 组在一次 shell 会话里约每三秒读一次内核计数，共十次。两组使用相反的开关顺序。切回延迟使用 C02 到 L04 的启动记录，按**上一轮**的回收开关分组，各 4 次。设置和搜索读取 `am start -W` 的 `TotalTime`，键盘时间从发起启动测试输入框至系统确认输入法已显示，含 ADB 和轮询耗时。

另做一次桌面测试。在设置保持前台约 70 秒时，关闭优化的对照组中桌面保持约 5.73 MiB。开启后桌面的图形分配从 6.57 MiB 降到 0，变化发生在第 59.33 到 63.58 秒之间，前台设置一直保持 5,439,488 字节。两个条件下返回桌面都保留了原进程，启动耗时分别为 192 与 284 毫秒。两次桌面初始分配不同。这是另一种使用场景，不能和上表收益直接相加。

### 怎么看整机数字

关闭调试开关覆盖、使用 C4.4 默认行为复测时，三个进程合计回收 **14.74 MiB**。这一轮整机 `MemFree` 增加了 39.36 MiB。同期有 6,233 页换出、1,055 页换入，其他应用和内核也会使用内存，因此只把能逐进程对上的图形计数作为补丁效果。

这台手机的[内核配置](../kernel/board/12l.config)启用了三星 RTCC。上游内核 `drivers/staging/android/rtcc.c` 的 `get_reclaim_count()` 和 `rtcc_thread()` 会根据空闲页选择回收步长，`mm/vmscan.c` 的 `rtcc_reclaim_pages()` 执行回收。在这次开机约第 628 到 663 秒，内核连续记录了 8 次换出，每次 1,041～1,051 页，间隔约 5 秒。按本机 4 KiB 一页计算，每次约 4 MiB。这个节奏只描述该段观测，不能推断它会一直持续。两组都出现换页，未据此改变 zRAM 或内核参数，也未将所有 `allocstall` 计为用户感知卡顿。

### 自己复测

仅连接一台已授权 USB 调试的手机。采样脚本只读，不打开应用，不记录界面、输入内容或进程 ID。默认单次采样读系统概况和目标应用 PSS。加 `--timeline` 时只连续读十次内核计数。仅已允许 Shell 使用 Root 且希望读取 KGSL 时，才添加 `--kgsl`。

```bash
python tools/next/ctc_memory12/measure.py
python tools/next/ctc_memory12/measure.py --timeline --kgsl
```

1. 使用设置和设置搜索，展开小企鹅输入法，随后回到桌面。立即开始连续采样。记录 `same_process`、应用的 `kgsl_bytes` 和换入换出计数。缺少进程或驱动计数时不能把缺失值当成节省量。
2. 需要在 C4.4 上做对照时，执行 `adb -d shell setprop debug.hwui.ctc_idle_trim false`，重新打开相同界面再重复。此开关只阻止后续延迟回收，不会把已释放的页面分配回来。
3. 执行 `adb -d shell setprop debug.hwui.ctc_idle_trim true` 恢复回收。开关不持久化，普通重启即可清除覆盖。测试期间不要同时录像、安装应用或执行其他大规模内存采集。

下文保留 C4.3 的原始数据，便于理解系统设置页的口径。

## C4.3 运行内存实测

2026 年 12 月 28 日，在一台 [SM-G5309W Rev11](testing.md) 上读取。系统为 Android 12L ARM32，已启用低内存配置。采样时设置停在「开发者选项 → 内存」，小企鹅是默认输入法，键盘已收起。未清后台、重启或调整系统参数。以下数据只代表这台机器当时的状态。

**设置页估算平均已用约 79%，同一时段的实时快照有约 198～202 MiB 空闲或可回收。** 一个是按时间统计的用量，另一个是即时状态。不要直接拿其中一项去减另一项。

### 1 GiB 到了哪里

| 来源 | 大小 | 如何核对 |
| --- | ---: | --- |
| 设备树中的物理内存 | 1,024 MiB | 两段各 512 MiB |
| 从普通系统内存移除 | 111 MiB | 基带和音频 DSP 90 MiB，外部镜像 14 MiB，外设 6 MiB，pstore 1 MiB |
| `/proc/iomem` 中的 System RAM | 913 MiB | 三段分别为 90、311、512 MiB |
| System RAM 与 MemTotal 的差额 | 32.3 MiB | 包括启动和内核保留等开销，未逐页归属 |
| `/proc/meminfo` 中的 MemTotal | 880.7 MiB | 901,832 KiB，约 923.5 MB |

表中是逐步扣减的关系。四段移除区域均已对照开机后的设备树与内存映射，见 [Rev11 设备树](../kernel/board/ctc-rev11.dts)。其余标注为连续内存的区域不能全部再扣一遍。精简应用不会改变上述硬件保留区。

### 设置为何显示得更高

「内存」默认看过去 3 小时。一次 `procstats --hours 3` 返回的统计跨度约 3 小时 18 分，内核等全局项目有 46 次采样。根据 [Settings 统计实现](https://github.com/LineageOS/android_packages_apps_Settings/blob/3794ac65095e46dcb7a7ec6016b3e01aeea9ac30/src/com/android/settings/applications/ProcStatsData.java#L379-L441) 与 [系统阈值来源](https://github.com/LineageOS/android_frameworks_base/blob/3676eb651a39b95dda31807c3af644fedc9fe7ce/services/core/java/com/android/server/am/ProcessList.java#L1577-L1589) 复算如下。

1. 汇总值约 791 MiB，其中内核约 119 MiB、本地进程约 69 MiB、zRAM 约 64 MiB。设置把统计结果按实际总量校正，系数约为 `880.7 ÷ 791 ≈ 1.11`。
2. 文件缓存、空闲页和可回收进程等合计约 296 MiB（184 + 69 + 41 + 2.3），校正后约 330 MiB。本机缓存进程对应的阈值是 36,864 个 4 KiB 页，即 **144 MiB**。在这次样本中，设置将这部分从空闲移到已用。该阈值影响统计和回收策略，不会预先分配一块 144 MiB 的内存。
3. 平均已用约为 `880.7 − 330 + 144 ≈ 695 MiB`，按设置显示的十进制约为 **729 MB**。应用列表中的「Android 操作系统」合并[本地进程、内核与基础缓存](https://github.com/LineageOS/android_packages_apps_Settings/blob/3794ac65095e46dcb7a7ec6016b3e01aeea9ac30/src/com/android/settings/applications/ProcStatsData.java#L229-L265)，约为 `(69 + 119 + 144) × 1.11 ≈ 370 MiB`，约 **388 MB**。该条目与单个 `system_server` 进程含义不同。

这些是用已取整的统计值复算的近似数。切换时间范围或重新打开设置会看到变化。「正在运行的服务」还有[另一套统计方式](https://github.com/LineageOS/android_packages_apps_Settings/blob/3794ac65095e46dcb7a7ec6016b3e01aeea9ac30/src/com/android/settings/applications/RunningProcessesView.java#L357-L370)。

### 一次实时快照

下表采用同一次 `dumpsys meminfo` 输出，状态为 `normal`。同一物理页可能被多个进程使用，进程统计使用分摊共享页的 [PSS](https://developer.android.com/tools/dumpsys#meminfo)。

| 项目 | 大小 | 组成 |
| --- | ---: | --- |
| Free RAM | 201.9 MiB | 直接空闲 82.1，内核缓存 84.4，缓存进程 35.5 |
| Used RAM | 501.2 MiB | 活跃进程 PSS 370.9，内核 130.3 |
| zRAM 实占 | 69.4 MiB | 逻辑交换容量 512 MiB，已用交换槽约 199 MiB |
| Lost RAM | 108.1 MiB | 从总量扣除已统计各项后的差额，未分摊给单一进程 |

取整后总和略有误差。Free RAM 含可回收项，回收也有成本。zRAM 的容量上限、已用交换槽和实际占用的物理内存是三个不同的量，参考 [Linux zRAM 文档](https://docs.kernel.org/admin-guide/blockdev/zram.html)。本机内核没有提供完整的现代图形内存统计接口。`Lost RAM` 是[框架计算的差额](https://github.com/LineageOS/android_frameworks_base/blob/3676eb651a39b95dda31807c3af644fedc9fe7ce/services/core/java/com/android/server/am/ActivityManagerService.java#L11220-L11235)，无法直接断定是泄漏。

| 进程 | 多次采样的 PSS |
| --- | ---: |
| 设置和设置搜索服务合计 | 约 75～82 MiB |
| 小企鹅输入法 | 约 67～72 MiB |
| `system_server` | 约 64～67 MiB |
| 系统界面 SystemUI | 约 50～52 MiB |
| Trebuchet Go 桌面 | 约 21～24 MiB |

这些进程已计入总体。小企鹅一次采样约有 34 MiB 本地堆，另有约 11～14 MiB 的只读词库映射，干净的文件页可回收。隐藏图标仍会保留默认输入服务。进入设置本身也会增加占用，切到桌面后不能假定这部分会马上全部释放。

另一次从高通 KGSL 驱动读到 `page_alloc` 约 45 MiB，`mapped` 约 19 MiB。驱动计数、进程映射和 Android 的内存统计有交叉，不把两项再加到总占用，也不据此把全部差额归给 GPU。

### 如何判断卡顿

息屏后每 15 秒读取一次计数，共 9 次、约 121 秒。直接空闲 84.4～85.2 MiB，累计换入、换出、直接回收扫描和内存分配停顿均无新增。短时静置没有持续换页的迹象。还需要在出现卡顿的操作前后对比计数，才能判断是否与内存、存储或渲染有关。

```sh
adb -d shell dumpsys meminfo
adb -d shell dumpsys procstats --hours 3
adb -d shell dumpsys meminfo org.fcitx.fcitx5.android
adb -d shell "grep -E '^(pswpin|pswpout|pgmajfault|pgscan_direct|allocstall|compact_stall)' /proc/vmstat"
```

先比较关闭设置界面、停留桌面和打开常用应用三种状态。优先验证输入法的常驻堆和设置搜索服务的驻留时间。仅删除很少运行的 APK 对常驻内存帮助有限，直接降低回收阈值也可能增加切换应用的等待时间。

**存储空间单独计算。** 本机系统分区已用约 1.13 GiB，数据分区剩余约 4.80 GiB。两者分区固定，删掉系统 APK 不会自动扩大数据分区。
