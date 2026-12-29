# 从 R11.2 内核源码复现中文 TWRP FB1

`SM-G5309W-R11.2-source.tar.gz` 保留了准备好的 Linux 3.10.28 内核树、两个配置和之前的 Recovery 适配脚本。内核遵循 GPL-2.0。FB1 的实质修改记录在 `rev11-mdss-fbdev.patch`，补丁生成器为 `tools/ctc11lite/recovery_fb.py`。原 TWRP 用户空间二进制来自上一版的移植包，已有内存盘、设备树和启动参数沿用自 `inputs/R11.2-recovery.bin`。该文件只作构建输入。用户空间没有重新编译。

在 Ubuntu 24.04 x86-64 的 Linux 文件系统内操作。复现环境使用 Python 3.12、主机 GCC 与 GNU Make、Python 支持的 tar 数据过滤、可用的普通用户挂载命名空间、ARM Android GCC 4.9.x 和 ARM GNU EABI 交叉编译器。测试需 qemu-arm-static。工具链独立放在本地目录中，不联网运行以下步骤。

工具根目录保留这三个子目录。

- `toolchain/bin/arm-linux-androideabi-gcc-4.9.x` 及同版链接器等，`toolchain/ctc/arm-linux-androidkernel-*` 提供指向对应二进制的兼容名称。
- `sysroot/usr/bin` 与 `sysroot/usr/share/bison` 存放构建用的 Flex 和 Bison。
- `cross/usr/bin/arm-linux-gnueabi-gcc` 以及 ARM 静态 C 库、配套汇编器及链接器。

在本目录运行以下命令。两个路径按机器调整。第二个目录必须尚未创建。

```sh
JOBS=4 python3 -B replay_fb.py /path/to/tools-root /path/to/new-build
```

脚本核对原包与配置，提取所需源码，在隔离目录生成 Recovery 专用内核树。为固定编译路径，脚本只在独立挂载命名空间内将产物目录映射到 `/opt/ctc-recovery`。它不会写入主机的 /opt、手机或已有的刷机文件。最后重新生成显示驱动补丁和内核，比较主机与 ARM 各 36 个分支测试结果，再重新打包。输出在新目录的 `build/ctcfb` 下。

本次独立复现产出的 `recovery.img` 与 `.tar.md5` 均和已发布版本逐字节相同。可用上级目录的 `verify.py` 检查归档。源码包未包含预装工具链。

参考 [Team Win 的 fortuna3g 发布目录](https://dl.twrp.me/fortuna3g/)、归档内的基础内核来源与适配记录。原始 fortuna3g 镜像不能直接用于这台 G5309W。

