# SM-G5309W 的 64 位实验

**仅供电脑离线验证。不要把这里的文件交给 TWRP 或 Odin。** 手机继续使用单独保存的 R11.2。实验没有改动手机的引导程序、分区表或安全固件。

## 结论

[骁龙 410 支持 64 位](https://www.qualcomm.com/news/releases/2013/12/qualcomm-technologies-introduces-snapdragon-410-chipset-integrated-4g-lte)。这部 Rev11 机器的 CPU 是四核 Cortex-A53，具备 ARMv8-A 的 AArch64 指令集。实机系统报告 ARMv7、zygote32 和 armeabi-v7a。它可以使用 64 位 Binder 协议，但只能运行 32 位 Android 应用。

本次完成了两个方向的工作。一是将实际使用的三星内核源码移植到 ARM64，二是让两个版本的内核在模拟器中运行 Android 12L 的 32 位和 64 位程序。**目前没有确认这台手机能进入 AArch64 内核。** 用户可继续使用 Android 11，64 位应用仍不能直接装到这台手机上。

## 验证到哪一步

| 对象 | 已验证 | 仍待验证 |
| --- | --- | --- |
| 三星 3.10.28，MSM8916 配置 | 编译成 AArch64 ELF，四核、ACC、eMMC、SELinux、Binder、按应用流量统计已编入。用 R11.2 源码和补丁全新编译两次得到相同的压缩镜像 | 真机进入 64 位、屏幕、相机、触控、供电以及其他手机驱动 |
| 三星 3.10.28，虚拟硬件配置 | 与上一行使用相同源码。QEMU 中 4 核上线，64 位和 32 位 Binder 协议 8，套接字标记、取消标记、回环数据包和网络规则接口通过。重新编译的镜像一致 | 这套配置用于虚拟硬件，不含高通手机外设 |
| 上游 Linux 6.18.71 | 编译为 ARM64，QEMU 4 核、两种位宽和 Binder 通过。另编译、检查了实验设备树 | 基于 PSCI 的 CPU 启动与原厂 ACC 不同。屏幕、通信、充电等路径未启用或未完成 |
| Android 12L 运行时 | 两种虚拟内核分别运行 32 位和 64 位 Android shell、toybox、ART，四组 Java 测试都得到 2096128 | 测试使用只读系统镜像和临时内存盘，未完整启动 Android 桌面或手机 HAL |

虚拟机为 QEMU 8.2 的 virt，四核 Cortex-A53，1 GiB 内存，关闭外部网络和 USB 转接。旧内核执行新用户空间时打印了寄存器诊断，摘要保留了次数。测试进程均成功退出。网络测试只使用本机回环并核对统计接口表头和 owner、quota2 的 IPv4 与 IPv6 注册情况，没有验证 Android 整机流量计数或移动网络。启用了内核的 SELinux 编译选项，模拟运行不构成 Android 强制策略验证。

## 距离实机运行还差什么

1. [ARM64 启动协议](https://docs.kernel.org/arch/arm64/booting.html)要求固件以合适的执行状态和异常级进入新内核。三星 ARM64 镜像头要求的加载偏移为 0x80000，实机原有 32 位内核从 0x80008000 启动。缺少该机型受支持的 AArch64 交接路径。[同系列其他机型的资料](https://lists.infradead.org/pipermail/linux-arm-kernel/2023-June/844708.html)只能作为参考。
2. 自制的板级设备树匹配 Rev11 的板号 0xce08ff01、1 GiB 内存、90 MiB 基带和 6 MiB 无线子系统保留区。10 段保留区边界连续。BT541 的分辨率为 540 × 960，触控 IRQ 为 GPIO13，供电使能为 GPIO73。编译警告和上游参照设备完全相同，共 12 条。板上的 HX8389C 屏幕和 K2HH 加速度计仍需独立适配。设备树对照只证明属性和范围一致。
3. 用高通平台配置在通用虚拟机上跑到平台驱动初始化时遇到了硬件依赖。虚拟机测试改用了 VExpress 配置。3.10 的 ARM64 分支缺少旧 32 位板级代码和部分系统调用过滤支持，原有厂商库也以 32 位为主。
4. [对照镜像来自 PHH v416](https://github.com/phhusson/treble_experimentations/releases/tag/v416)，使用 arm32_binder64 和 arm64 的 vanilla-secure、vndklite 镜像。测试时双架构镜像比手机的 1400 MiB 系统分区大约 350.68 MiB。此机没有 [GSI 所需的 Treble 支持](https://source.android.com/docs/core/tests/vts/gsi)。这些镜像只作为虚拟机输入，不随实验附件分发。

## 文件和复现

- `SM-G5309W-ARM64-offline-lab.tar.gz` 中的 `kernels` 收录三组 Image.gz 和完整配置，`source` 含三星源码差异、实验 DTS、内核脚本、测试用 C 和 Java 源码。`reference` 内含设备树二进制与原设备树的非隐私字段摘录。
- `Verification` 中的 `board.json`、`rebuild.json`、`inputs.json`、`console-excerpts.txt` 分别记录板级检查、复编哈希、外部输入哈希和四组模拟测试摘要。附件内也保留一份，路径为 `checks`。
- `Source/linux-6.18.71.tar.xz` 是此次编译使用的[上游内核源码](https://cdn.kernel.org/pub/linux/kernel/v6.x/)。三星基础源码在稳定版目录 `SM-G5309W-R11.2/Source/SM-G5309W-R11.2-source.tar.gz`。两者的 SHA-256 可查 `inputs.json`。
- Linux 环境需准备 AArch64 GNU 工具链、ARM GNU EABI 工具链、相应静态 libc、内核构建依赖、dtc、QEMU、JDK 11、Android D8 和平台 android.jar。三星内核使用 `inputs.json` 指向的 [LineageOS GCC 4.9](https://github.com/LineageOS/android_prebuilts_gcc_linux-x86_aarch64_aarch64-linux-android-4.9/tree/5e030eafe024784a73cdf47e6936ac0dbfc763dc)，上游使用 Ubuntu GCC 13.2 与 binutils 2.42。
- 可直接复查本次保留的工作目录。WSL 中 TOP 为 `~/g5309w`，LAB 为 `$TOP/lab`，LHOST 为 `$LAB/sysroot`，WORK 为 Windows 的 samsung 项目目录挂载路径。把 `$LHOST/usr/bin`、`$TOP/cross/usr/bin` 和 `$TOP/sysroot/usr/bin` 加入 PATH，并按实际解包位置设置库路径。脚本均在这些变量已导出时运行。

在全新工作目录复编时，将稳定版源码包中的 `kernel28r` 复制到 `$LAB/arm64/samsung`，再覆盖 `r11.2/overlay` 的内容，进入该目录执行 `patch -p1 --fuzz=0` 读入 `source/samsung-ctc-arm64.patch`。把两套 3.10 的 kernel.config 分别作为 `$LAB/arm64/out-oem/.config` 和 `$LAB/arm64/out-generic310/.config`。将 GCC 放入 `$LAB/los19` 下的相对路径。使用归档的配置后无需再编辑网络配置。以下命令从实验附件的解压根目录执行。

```sh
sha256sum -c SHA256SUMS
bash source/build_oem64.sh
VIRTUAL_TEST=2 bash source/build_oem64.sh
# 上游源码先解压到 $LAB/src/linux-6.18.71
bash source/arm64_lab.sh config
REV11_DTS="$PWD/reference/rev11-properties.txt" python3 source/verify_board.py
```

Java 验证使用 `$LAB/los19/prebuilts/jdk/jdk11/linux-x86`、`$WORK/work/sdk/tools/lib/d8.jar` 和 `$WORK/work/sdk/platform/android.jar`。只读原始 ext4 对照镜像分别放到 `$LAB/arm64/control/arm32/system.img` 和 `$LAB/arm64/control/arm64/system.img`。在该布局下可运行下列测试。

```sh
for bits in arm32 arm64
do
    OEM=2 bash source/run_virt.sh "$bits" java
    OEM=0 bash source/run_virt.sh "$bits" java
done
```

复编比较使用相同的源码绝对路径、编译环境和时间戳。不同路径下的调试信息和 ELF 构建标识可能变化。以上步骤不连接手机。

