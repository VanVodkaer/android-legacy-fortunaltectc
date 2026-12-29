# SM-G5309W Rev.11 的 64 位驱动实验

这份资料供电脑上的 QEMU 实验使用。手机继续运行已试机的 R11.2。附件里的 Linux 内核、设备树、内存盘和补丁都不能交给 TWRP 或 Odin，不能覆盖手机分区。

## 做到了哪一步

| 层次 | 已验证的结果 | 仍需验证 |
| --- | --- | --- |
| 设备树 | 读取编译后的 DTB，核对板号 0xce08ff01、修订号 11、MSM 编号 206 和两段共 1 GiB 内存，检查显示接口、供电、复位与中断连接 | 真机固件以 AArch64 进入内核、保留内存、CPU 启动与电源初始化 |
| HX8389C 屏幕 | 从实机对应 Rev.11 设备树提取 26 条开启、2 条关闭指令。主机和 AArch64 测试重新拼出的指令与原始字节一致，逐个模拟 28 个写入错误，驱动均及时停止 | 实物显示、背光、待机唤醒和长时间稳定性 |
| K2HH 加速度计 | 虚拟 I²C 总线使用正确编号 0x41 时绑定，错误编号 0x34 时拒绝，错误设备配置写入次数为 0。逐轴读取 16384、−8192、4096，检查三档量程和 100 Hz 采样率 | 实机方向、中断、休眠、校准以及 Android 传感器服务 |
| BT541 触摸 | 启用上游 Zinitix 驱动并核对设备树，内核能注册驱动 | 真机触摸、固件版本和按键映射。该器件负责触屏，与蓝牙无关 |
| Android 接口 | 四核 Cortex-A53、1 GiB 的虚拟机上，32 位与 64 位程序均完成 Binder 调用，Android 12L 两种运行时执行同一 DEX 的结果均为 2096128 | 完整手机硬件、实际 AArch64 系统启动与日常体验 |
| 流量计量 | 使用 Android Common 的 quota2，在两个架构上均测得 IPv4 扣减 31 字节、IPv6 扣减 51 字节，删除规则后确认计数器已清除 | 手机基带、蜂窝数据、Wi-Fi 与运营商业务 |
| 原有二进制库 | 在三星 3.10.28 和本版 6.18.71 的 AArch64 虚拟内核上，以 32 位进程加载 R11.2 的 12 个旧库。两组均全部成功，相机守护进程能解析依赖 | 真实摄像头、图形、射频及内核接口交互 |

Linux 6.18.71 的主要配置覆盖 Android S 针对 5.10 所列 239 项内建选项中的 225 项。不同内核代际会新增和移除选项，详细差异见 `verification/android64-options.json`。这项对照无法证明 CTS、VTS 或硬件兼容性。

驱动绑定、命令和程序测试在通用虚拟板上进行。QEMU 使用自己的设备树，三星板级 DTB 单独解析和验证。虚拟 I²C 设备只放入单独的传感器测试内核，普通实验内核已检查不含模拟设备。测试没有走三星手机的固件和引导路径。保留原 32 位驱动库可以作为后续移植方案，还需要核对各驱动的兼容调用和固件加载。

## 在 Linux 电脑离线复测

解压实验附件后从解压目录运行。需要普通用户权限、Python 3.11 或更新版本、QEMU 的 AArch64 系统模拟器，以及可用的 TCG。无需手机、ADB、网络或 root 权限。第一条命令验证解压文件，第二条在内存虚拟总线上执行传感器和面板测试。

```bash
sha256sum --check --quiet SHA256SUMS
python3 demo/run_board_selftest.py
```

其余三项测试要提供对应的原始 ext4 文件，程序会核对 `demo/samples.json` 中的长度与 SHA-256，只读挂载，禁用虚拟网卡。32 位和 64 位对照系统来自 [PHH v416](https://github.com/phhusson/treble_experimentations/releases/tag/v416)，均使用 vanilla-secure、vndklite 版本。R11.2 使用刷机包中还原的完整 system 镜像。

```bash
python3 demo/run_board_selftest.py arm32 /path/to/arm32_binder64/system.img
python3 demo/run_board_selftest.py arm64 /path/to/arm64/system.img
python3 demo/run_board_selftest.py r11 /path/to/R11.2/system.img
```

## 从原版源码复核

原始源码在同批实验的 `ARM64/Source/linux-6.18.71.tar.xz`。解压本附件后，使用 AArch64 GNU 交叉工具链、常规 Linux 内核构建依赖、GNU patch、tar 和 Python 3.11 以上版本。重建脚本逐个校验补丁前后的 18 个文件，编译普通实验内核，核对 Image、Image.gz、设备树和配置文件。该批重建使用 GCC 13.2.0。更换编译器或构建环境后，二进制摘要可能不同。

```bash
python3 tools/rebuild_board64.py /path/to/linux-6.18.71.tar.xz recipe ./result.json
```

`recipe/board.patch` 包含相对上游源码的驱动、设备树、网络计量和测试代码。`recipe/config` 是本轮配置。单独的传感器测试额外使用构建参数 `CTC_IIO_MOCK=y`，仅用于 QEMU。其余开发脚本记录了原工作区的生成过程，会引用外部交叉工具链、旧内核源码、Android 源树和测试镜像。

## 亮度的两处断点

3.10 旧代码中，亮度输入 83 和 224 都会回落到 29。新驱动按左右相邻值分别补为 68 和 220。对原版和修订版 C 函数分别进行主机和 ARMv7 测试，两边得到相同结果，另外 254 档没有变化。可在 `optional-r112-source/` 查看差异补丁和 256 档完整对照。旧内核的可选补丁只通过了函数级测试，没有写入 R11.2 包或手机。

## 资料依据

面板和板级布线参考 [MSM8916 主线社区的 HX8389C 驱动](https://github.com/msm8916-mainline/linux/blob/ea3a5c52f8f62f6464b6cdc06b700f0704f1c04a/drivers/gpu/drm/panel/msm8916-generated/panel-samsung-hx8389c-gh9607501a.c) 和 [Fortuna 通用设备树](https://github.com/msm8916-mainline/linux/blob/ea3a5c52f8f62f6464b6cdc06b700f0704f1c04a/arch/arm64/boot/dts/qcom/msm8916-samsung-fortuna-common.dtsi)，具体时序、初始化字节与引脚按这台 Rev.11 核对。流量计量取自 [Android Common 的 xt_quota2](https://android.googlesource.com/kernel/common/+/ed4eb7cd878201429937953707f7c1aa637a8fbc/net/netfilter/xt_quota2.c)。固件交接条件参见 [Linux AArch64 启动文档](https://docs.kernel.org/arch/arm64/booting.html)。

