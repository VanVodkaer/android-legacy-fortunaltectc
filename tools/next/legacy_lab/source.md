# R8 复核和重建

## 文件边界

从本文件的上级目录 Native64-12L 执行命令。保留同级的 Native64-Mix、Native64-Rev11、Native64-IO2、ARM64-Lite、ARM64-View 和 Android12L-ARM64-R2。系统盘用相邻版本的增量逐层复建。本目录不是独立软件开发套件，WSL 工程、QEMU 及工具链仍在原电脑。文件清单用来检测内容变化，不是厂家数字签名。

- BoardOnly 只收录一个板级 Linux 内核压缩文件。它不包含 Android 启动头、引导程序、设备树或手机的文件系统。不能送给 Odin、TWRP 或分区工具。
- VirtOnly 放通用虚拟机内核、固定测试用初始内存盘、七个 APK 以及系统差分。vfb 和独立的 ION 测试堆只在虚拟机上生效。
- Kernel 下有内核修改、三种配置、编译结果摘要和许可证。两种虚拟配置的内核运行在同一 QEMU 板型。board 是三星板级编译目标，virt 是共享内存改动前的对照，media 是带 ION 的默认测试内核。
- Evidence 保存板级、ABI、开机及对照记录。Boot 目录每个子目录对应一次从空数据盘开始的实验。console.log 散列和事件统计保存在 observations.json。完整串口日志留在 WSL 本机，归档仅附选定文件。
- Source/Android 和 Source/Cache 分别保存 Android 层修改、可选的内存试验和构建输入摘要。Source/Probe 保存 ABI 探针，Source/app_probe 保存 JNI 和色卡应用源文件。Source/legacy_lab 放置各阶段构建、审计与功能检查脚本。旧实验用源码有原电脑编译目录依赖，仅核验与启动脚本定位到了归档目录。

## 离线核验

在 Windows 打开此目录，执行以下命令或双击 check.cmd。使用 Python 3.11 或更新版本，不连接手机，也不启动虚拟机。

```powershell
python -IB -X utf8 verify.py
```

verify.py 核对清单、内核和系统盘差分、应用文件、图像、记录、对照试验、回收去重与负载区间统计。它不会把摘要等同于实机验证。重放会另外核验父盘、重建后的整盘散列以及只读文件系统。

## 冷启动重放

本机 Ubuntu WSL 使用普通用户，从本目录一次选一项。可直接双击对应 run-*.cmd。默认在 WSL 主目录下创建随机名称的全新结果目录。命令行可指定主目录下的新路径，路径中不要包含空格或逗号。系统盘只读，每次使用独立的临时缓存与数据盘，结束后清除临时盘并保留输出。WSL 需要至少 4 GiB 空闲磁盘，还需检查 Windows 所在卷余量。启用 --ram-work 可用共享内存暂存复建中的系统盘，建议另外预留 4 GiB 可用内存。不要同时启动多份。

```bash
python3 -IBu replay.py --mode abi --ram-work
python3 -IBu replay.py --mode android --ram-work
python3 -IBu replay.py --mode apps --ram-work
python3 -IBu replay.py --mode media --ram-work
python3 -IBu replay.py --mode switch --ram-work
```

对应 cache-apps、cache-media、cache-switch 三个模式只调整虚拟机的进程回收。没有手机 USB、麦克风、摄像头、图形透传或网络。启动的是非交互式实验，console.log 记录进度。完整 Android 用例每次最多等 35 分钟。正常产物包括 result/boot.json、identity.txt、display.png 和该模式的记录。ABI 专项有独立的输出格式。每次实验启动时间、进程号、日志、回收和等待时长会波动，核验采用功能要求，不要求所有运行数据逐字相同。

## 内核复编

本机 WSL 的 JDK、工具链和 Android 源码保留在原有工程。以下命令只在普通 Linux 文件目录操作，输出目录必须不存在。用 board、virt 或 media 选择一种配置。先确保宿主卷及 WSL 空余空间充足。

```bash
export LAB="$HOME/g5309w/lab"
export TC="$LAB/los19/prebuilts/gcc/linux-x86/aarch64/aarch64-linux-android-4.9/bin"
export JOBS=6
python3 -IB Source/legacy_lab/rebuild.py board .. Kernel "$HOME/ctc-r8-board-check-01"
```

rebuild.py 核验相邻 Rev11 内核源码、IO2 工具和本版增量散列，再从源码打补丁并编译，检查配置差异、导出符号、内核和压缩产物。Source/legacy_lab/board_tests.sh 是开发机使用的板级合成复核脚本。其设备树匹配数量与实际硬件成功探测数量含义不同。Source/Android/components.diff 需要已有的 12L 工程及中间产物，系统实验重放无需完整编译 Android。

## 重新生成测试应用

在原电脑的 WSL 开发环境，已设定上文 LAB 后运行。构建流程使用临时普通应用签名，构建结束即弃用。每次重新构建 APK 的散列会不同。不要用新 APK 覆盖归档或用于手机刷机。回放时只使用归档中已核验的固定应用。

```bash
python3 -B Source/app_probe/build.py "$HOME/ctc-r8-probe-01"
python3 -B Source/app_probe/build.py "$HOME/ctc-r8-cards-01" --images
```

合成色卡分别选择 armeabi-v7a 和 arm64-v8a，进程自查运行位宽。每个前台实例保留三张 1280 × 720 的 ARGB_8888 图像，像素净占约 10.55 MiB。切换测试按首次打开、64 位音视频后回访、32 位音视频后回访逐个记录前台窗口、进程号和启动状态。系统计数来自整个虚拟机，不能用于估算真实手机上某应用的内存、交互延迟或耗电。

## 资料与授权

Linux 使用 Kernel/COPYING，增量与对应源码一起阅读。Android 代码保留原文件许可证。Source/Apache-2.0 和 Source/LICENSES 附相关条款。小企鹅输入法和其他第三方组件沿用相邻发行目录中的来源及许可证。归档限本机工程复核，未提供厂商二进制再分发授权。

