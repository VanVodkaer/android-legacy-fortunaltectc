# ARM64-Lite · 离线复测

适用本机 Windows、Ubuntu WSL、Python 3.11 以上、Tk 8.6、e2fsprogs 和已有 QEMU 8.2 实验环境。所有新建的磁盘都在 WSL 用户目录。不要用 root 运行。复测不使用 adb、真实分区、网卡或 USB。文中命令从实验包根目录执行。

## 在 Windows 核对

```powershell
python -IB -X utf8 verify.py
python -IB -X utf8 Source/memory_lab/window_status.py .
python -IB -X utf8 Window/check_ui.py --gui Evidence/Desktop/maximum.png Evidence/Desktop/committed.png
```

第一条重新计算 SHA-256、内核展开结果、三份差分的区块编号、两次复编、两次桌面重建、PNG 像素和试验数据。早期 AAC 失败那一轮必须保留预期的错误，不能计入成功数。串口诊断只归档计数和完整日志的摘要。Trials 内的 metrics.json 由对应的 memory.txt、codec.txt、identity.txt 和 boot.json 重算。后两条使用隐藏窗口，检查实际界面字体、重置、坐标映射和六种缩放。

## 在 WSL 重跑音视频

```bash
python3 -IBu replay.py off "$HOME/ctc-no-swap-01"
python3 -IBu replay.py on "$HOME/ctc-lz4-01"
```

每次选择新的输出目录，至少保留 6 GiB WSL 可用空间。默认按指令计时，可加 `--multi` 改为多线程和主机时钟，或加 `--prepare-only` 只重建并验证文件系统。已有基线正常时，程序只在一次性目录中生成当前实验镜像。正常退出后保留当轮的 run 和 proof。测试不播放或录制用户音频。

控制组与实验组使用同一套测试内核、同一枚合成媒体 APK、同一份初始内存盘。相对原始 ARM64-View 的系统差分分别为 287、293 块。桌面额外启用 virtio-gpu，使用另一份内核和独立的 288 块差分。三者不能混用。相邻 Media-Compat/Source 提供音视频探针和图形库的源代码。

## 从 Linux 源码重编

本机运行环境已在 ~/g5309w/lab 下配置依赖。要复编两套内核，可进入此文件夹并执行以下操作。重建阶段还需要 5 GiB 临时空间、make、GCC、Binutils、bc、bison、flex、OpenSSL 开发文件和 AArch64 交叉工具链。

```bash
export LAB="$HOME/g5309w/lab"
export LHOST="$LAB/sysroot"
export PATH="$LHOST/usr/bin:$PATH"
export LD_LIBRARY_PATH="$LHOST/usr/lib/x86_64-linux-gnu"
export JOBS=5
python3 -IBu Source/memory_lab/rebuild.py ../ARM64/Source/linux-6.18.71.tar.xz "$HOME/ctc-vm-rebuild-01"
```

rebuild.py 只接受已核过摘要的 Linux 6.18.71 源码。三组基础补丁从 Source/recipe 读取。每组都检查应用前后的文件散列，再以 Source/baseline 下的原始配置分别构建。build.sh 固定编译时间、身份字段和局部版本，核对七项配置差异，拒绝启用磁盘写回。测试配置和显示配置分别与 Evidence/Kernel 中的成品比较。成功后保留两份日志和 rebuilt.json，源码树及编译中间文件随临时目录释放。内核和补丁遵循 GPL-2.0-only，系统调用例外及授权文件在 Source/LICENSES。

## 构造试验镜像

Source/memory_lab 下的 stage.py、desktop.py、test_disk.py 和 package.py 是本次使用的制作脚本。它们依赖原有的本地 Android 12L 工程和特定的中间镜像。需要从零构建时，设置 LAB 与 LHOST，并将本包 Source 加入 PYTHONPATH。stage.py 比对 A53 测试盘，写入六个采样点和可选的 zRAM 配置。desktop.py 只在同一份虚拟系统的桌面基线上写入三个配置文件及一次启动采样。test_disk.py 在独立目录复原测试盘并逐字节比对，package.py 最后生成 Windows 前端。

验证发布版或直接试用时用上方命令即可。重建脚本保留了对历史输入和本地工具链的严格校验，遇到版本不同会直接停止。Android 盘来自 AOSP 和 LineageOS 实验构建。不要用于真实设备。
