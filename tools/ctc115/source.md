# R11.4 Lite HW1 的离线复建

本目录的 `制作说明.md` 和 `replay_lite.py` 负责原 R11.4 Lite 基线。本说明覆盖更新后的内核、启动镜像和三份新 ZIP。为复核相同工具链下的结果，保留了原 R11.2 内核源码和 R11.4 Lite 的完整精简、中文输入以及安装器重建步骤。

## 构建输入

- 同一工作区已封存的 `SM-G5309W-R11.2` 目录，内含原版完整 ZIP 和两个相配的 Boot Only ZIP。仅作为电脑上的构建输入。
- 运行 Linux 的 x86-64 电脑，Python 3.12、Brotli、JDK 17、GNU 构建工具、patch、bison、flex、e2fsprogs、qemu-arm-static、Android aapt2。工具链目录下需有 `toolchain`、`cross`、`sysroot`。此次实际使用 Android ARM 4.9.x 20150123 的 GCC 和 Ubuntu 24.04 的 arm-linux-gnueabi GCC 13。内核交叉编译器别名前缀为 `toolchain/ctc/arm-linux-androidkernel-`，系统镜像和安装器另用 `cross/usr/bin`。
- 以普通账户运行，无须 ADB 或连接手机。输入目录和新建的输出目录不要含空格。建议预留至少 16 GiB 空闲空间。

在 Source 目录运行以下命令，按本地安装路径修改参数。

```sh
JOBS=8 python3 -Bu replay_hw1.py /tmp/ctc-hw1 /path/to/SM-G5309W-R11.2 /path/to/tool-root /path/to/aapt2
```

脚本解出 `SM-G5309W-R11.2-source.tar.gz` 中的三星 3.10.28 源码、配置和 6 个基线覆盖文件。它核对补丁前后的源码，再应用 `HW1/vidc-priority.patch`。通过相同相对路径与统一调试路径重编 zImage，同时复建普通和 Magisk 启动镜像。原始管理器使用 [Magisk 31.1](https://github.com/topjohnwu/Magisk/releases/tag/v31.1) 的 MagiskBoot。设备树、命令行、模块导出表及配置与基线保持一致。管理器内置记录中只有用于指向新普通启动镜像的 SHA-1 字段改变。这里用 SHA-256 校验交付文件。

脚本还从 R11.2 重建 R11.4 Lite 系统分区，复核小企鹅输入法签名与源包，使用 `HW1/full`、`HW1/HW1-Install` 和 `HW1/HW1-RestoreLite` 里的 C 源文件和清单头文件构建各自的更新程序，再生成三个 ZIP。验证结果见上一级 Verification 目录的 rebuilt.json。内核、启动镜像、三个 ZIP 在本次全新目录复建中逐字节相同。更换编译器、zlib 或打包工具可能影响文件内容。

## 改动和回退

这台手机原先使用的高通用户空间库通过 V4L2 请求控制号 `0x00992049`。旧内核缺少此项，导致解码器初始化失败。现在 0 对应实时模式，1 对应非实时模式。处理函数将数值转换为旧版 HFI 接口所需的正向启用值，保留其他控制项和编码器逻辑。新的启动镜像有 6,512,656 字节。系统分区、Recovery 以及开机固件不随小补丁改动。

两份小补丁都会校验目标硬件、分区映射、电量、温度、挂载状态、原启动镜像、完整系统和 FB1 镜像。仅在写入时将原有目标区域暂存于 RAM。断电或 eMMC 故障时不能保证恢复。补丁已经过各 20 项测试，包括临时文件上模拟中途短写和读回失败。完整安装器另外经过 38 项测试。实机采用只改 boot 的升级包，回退路径在临时分区验证过，未为测试回退而反复刷实机。

## 播放测试

`HW1/test` 收录无应用权限的 Java 测试程序及合成视频生成脚本。测试只对合成画面、静音数据和标准接口计数，不需要麦克风、存储、相册或联网权限。测试包只在实验时安装，已从手机移除。合成视频由 FFmpeg 和 PyAV 18.1 生成，长 8 秒、240 帧。可用 `python3 film.py film.mp4 make` 生成，或省略 `make` 验证色标和时间戳。将其作为不压缩的 assets/film.mp4，与 AndroidManifest.xml 和所有 Java 源文件一起编译，使用本地测试签名。

六次按时播放交替采用硬解、软解、软解、硬解、硬解、软解的次序。在测试进程启动前与退出后分别读取 media.codec 的用户和系统 CPU 时钟计数，核对 PID 未变化并按每秒 100 个时钟单位换算。测试 APK 另测本进程的 CPU 时间。快放对照每种仅一次。每帧纹理回读对 CPU 和 GPU 有额外消耗。指标只用于比较这一台机器的固定样片，未测整机能耗或其他编码格式。

## 许可和上游资料

新增内核补丁按 GPL-2.0-only 提供，许可证见 GPL-2.0.txt。基线内核、第三方源码、原版应用与商标各自遵循原始授权。目录中的文件用于本机个人测试，未对外发布。可参考 [Android MediaCodec](https://developer.android.com/reference/android/media/MediaCodec)、[F-Droid 小企鹅输入法](https://f-droid.org/zh_Hans/packages/org.fcitx.fcitx5.android/) 和 [scrcpy 的音频兼容说明](https://github.com/Genymobile/scrcpy/blob/v3.3.4/doc/audio.md)。
