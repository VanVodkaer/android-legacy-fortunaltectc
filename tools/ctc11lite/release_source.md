# R11.4 Lite 制作说明

本目录包含从已保存的 R11.2 整包制作 R11.4 Lite 的离线步骤。R11.4 不改 Android 内核、设备树、Magisk 或相机驱动。R11.2 的内核、GPL 源码、供应商文件说明和重建工具见本目录的 `SM-G5309W-R11.2-source.tar.gz`，授权文本也在此处。更新程序的完整 C 文件与镜像哈希头文件在 `updater`，构建程序在 `tools`。

## 输入与环境

- 前一版整包为 `SM-G5309W-R11.2-Android11-LineageOS18.1-Magisk311.zip`。SHA-256 必须为 `5f577a6470e6f1f358ef7d6b00201ef08e9b4f625e4cfe072ebb8d81551bbff1`。电脑上的原有 R11.2 发布目录保留。
- Linux x86-64、Python 3.11 或更高、Python Brotli 模块、GCC、GNU binutils、glibc 静态库、e2fsprogs、QEMU 的 qemu-arm-static 和 Android aapt2。构建用 Ubuntu 24.04，交叉环境是包含 `usr/bin/arm-linux-gnueabi-gcc` 及相应头文件和静态库的独立目录。部分发行版需另设 `LD_LIBRARY_PATH`。工具版本会影响最终二进制和压缩结果。
- 需要一个尚未创建的临时目录，建议准备 10 GiB 以上。构建只处理普通文件，不能把输入或输出指向手机、主机分区或块设备。没有 ADB 操作。
- `downloads` 中提供更新程序使用的 zlib 和 mbedTLS 源码包。小企鹅 0.1.3 的 F-Droid 111 版本 APK、源代码归档、111/112 元数据节选位于 `Fcitx5`。上游见 [Fcitx5 for Android](https://github.com/fcitx5-android/fcitx5-android) 及 [F-Droid 的包页](https://f-droid.org/zh_Hans/packages/org.fcitx.fcitx5.android/)。该应用保持原签名和许可。只在 ARMv7 的系统包中放入 111，不能用 ARM64 的 112 代替。

在 `Source` 内运行，按本地路径替换四个参数。

```sh
python3 -B replay_lite.py /tmp/g5309w-rebuild /path/to/SM-G5309W-R11.2-Android11-LineageOS18.1-Magisk311.zip /path/to/cross /path/to/aapt2
```

## 生成与核验

1. 核验原包并取出 system 和 boot。用 `slim11.py` 检查 8 个应用的包名，删除各自的独占文件，保留共享库。读取 APK 哈希、权限、SELinux 标签，并校验相机、媒体和网络核心文件。固定分区尺寸，不重新分区。
2. `ime11.py` 和 `fcitx.py` 用完整签名的 APK 建立普通系统应用目录，按 Android 11 的目录结构放置 24 个 ARM32 库。保留 LatinIME。小企鹅不以系统平台密钥重新签名，也不添加特权权限。仅内置应用，不强行覆盖已有输入法选项。
3. 每次处理完运行只读 `e2fsck -fn`。离线镜像的未分配块被清零并逐块读取核对。报告中的空间为系统 ext4 的空闲块数乘 4096。
4. `ime_package.py` 构建独立 ARM 更新程序。使用模拟分区文件在主机和 QEMU 中执行检查、异常输入、完整刷写和回读测试。安装器遇到已经完全相同的 boot 会跳过写入，仍执行回读。
5. 复现脚本将 system、boot、安装器和最终 ZIP 与发布记录逐项比对。生成结果位于目标目录下 `build/r114/package`。检查发布文件可单独使用上级目录的 `verify.py`。

本包不含手机个人数据、用户签名密钥、网络密码、测试用授权脚本或自动刷写脚本。小企鹅有自己的配置和学习目录，刷机包只包含发行版随附的数据文件。

