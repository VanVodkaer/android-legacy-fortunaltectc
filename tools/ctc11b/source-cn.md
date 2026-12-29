# SM-G5309W Rev11 · R11.2 源码与核验

这份源码对应 Android 11 的 R11.2 刷机包。板号 0x000b，SoC ID 206，启动固件 G5309WKEU1AOI1。仅支持 ARMv7 和本机的分区表。内核主体采用 GPL v2，原文件保留各自许可。第三方相机二进制文件仍受原许可约束。

## 内核

在 Linux 区分大小写的文件系统里解压，准备 GNU Make、BC、Bison、Flex、Perl、Python 3、GCC、G++、xz 及 ARM EABI GCC 4.9.x 工具链。输入文件哈希见 `inputs.sha256`。

- `kernel28r` 是 R11 原始移植树，供编译独立的 TWRP 内核。
- `r11.2/overlay` 保存全部 6 个新增或改动的内核源文件。编译脚本将它们合入独立的 `kernel11b`。主板配置文件、设备树和内核校验值在 `board` 目录。
- 运行 `bash rebuild-ctc-kernel.sh ~/g5309w/toolchain android` 生成 `k11bobj/arch/arm/boot/zImage`。编译恢复内核时将末尾的 `android` 换成 `recovery`。不要把裸 zImage 直接刷进手机。
- 编译路径、工具链版本和内核调试信息会影响二进制校验值。本次构建路径为 Linux 用户主目录下的 `g5309w/kernel11b`。

## 本次修改

相机增加 56 字节和 72 字节两套输入结构的分派。较短的结构补零并映射到新字段。选用 Fortuna 的跳帧枚举，并让 VFE 4.0 每帧提交更新。视频队列只在相机守护进程明确拒绝开流时回滚。本机加速度计使用原生 2g 量程，在向安卓上报时换算到每 g 8192 个单位，补充开机时间戳，延后启动时的采样率设置，原始校准文件保持不变。

磁盘镜像增加中国区首启设置和默认时区。见 `r11.2/port/system11.py`、`ctc-regional.rc` 和 `ctc-regional.sh`。已存在的设置值优先。完整包和两个仅切换启动分区的小包对应的 C 源文件与校验头分别存放在 `r11.2/installers`。原始移植背景与依赖见 `README-R11.md`。脚本依赖既有 Linux 构建目录的交叉工具和镜像，源码包不包含 Android 全量源码、厂商私有源代码或可运行的交叉编译器。

## 离线核验启动镜像

安装 qemu-arm-static，将解包后的源码作为当前目录，运行以下命令。参数指向带有 Packages 和 Apps 两个子目录的交付目录。

```sh
PYTHONPATH=port python3 r11.2/port/rebuild_boot.py /path/to/SM-G5309W-R11.2
```

脚本只处理本地文件，先对照本版的两个启动包和官方 APK 的 SHA-256，再以 ARM 用户态模拟器调用官方 MagiskBoot 处理内存盘。它验证原内核、设备树、启动参数和内存盘还原结果。加上第二个参数指向重新编译的 zImage 可生成一对未验证镜像。脚本不会刷机。不要用新生成的镜像覆盖已验证包。

使用了 [Magisk v31.1 官方发布](https://github.com/topjohnwu/Magisk/releases/tag/v31.1) 中的 ARMv7 组件。对应 [上游源代码和许可证](https://github.com/topjohnwu/Magisk/tree/v31.1)。本机适配只把管理组件集成到启动内存盘，未引入隐藏功能、额外模块或预设授权。

上游内核基于 [KitKat Fortuna](https://github.com/alexax66/KitKat_kernel_fortunave3g/tree/7f7e8435a42012fcbe934defe2b914c8944d0fd4) 和 [MSM8916 Android 11 分支](https://github.com/Gabboxl/android_kernel_samsung_msm8916/tree/01ac00cf92d6b93124bf130c00d3dafc2a091513)。R11.2 中的测光跳帧值和寄存器更新逻辑参考了该分支的 `camera_v2_fortuna`。
