# IO1 复建说明

Linux 主机需要 Python 3.11 以上、GNU Make、GCC、patch、xz、适配 Android 的 AArch64 GCC 4.9。使用普通用户，在 Linux 文件系统内用新目录编译。所有操作都只针对本地研究副本。无需连接手机。

本次采用与 Native64-Rev11 相同的完整基线和配置。请保持这两个发布目录相邻。从本文件所在目录执行以下命令，替换交叉编译器路径即可。TC 中应存在 real-aarch64-linux-android-gcc 及 aarch64-linux-androidkernel-* 工具。

```bash
export TC="$HOME/g5309w/lab/los19/prebuilts/gcc/linux-x86/aarch64/aarch64-linux-android-4.9/bin"
export JOBS=4
python3 -IB io_revision.py ../../Native64-Rev11/Kernel "$HOME/io1-rebuild"
```

脚本校验上一版的源码、配置和构建脚本，先重建原始 Rev11 的源码树，再精确应用 io1.patch。构建结束自动比对三项摘要。不会生成刷机镜像。io_revision.py 的 --generate-from 仅供首次生成差分的开发过程使用，复建不需要这个参数。

## 实验室数据重跑

本节需要维护者的 Linux 构建目录，已经编出的 ARMv7 HW1 内核、工具链、原始 .o.cmd、ARM64 编译结果，以及 qemu-arm-static 和 qemu-aarch64-static。移动已编译的目录会使原有绝对路径失效。普通用户可直接运行上级 check_release.py 验证存档，无需额外编译。

```bash
export TOP="$HOME/g5309w"
export LAB="$TOP/lab"
a64="$LAB/native64/io01/build/out"
tc="$LAB/native64/cc03"
python3 -IB peripheral.py layout-out "$a64" "$tc"
python3 -IB transport.py wire-out --a64 "$a64" --tc "$tc/bin"
python3 -IB abi.py original-check --run --a64-out "$a64" --a64-cc "$tc/bin/real-aarch64-linux-android-gcc" --a64-prefix "$tc/bin/aarch64-linux-androidkernel-"
python3 -IB board.py ../../Native64-Rev11/Evidence/ctc-rev11.dtb "$TOP/build/r115/primary05/out/vmlinux" "$a64/vmlinux" board-io1.json
```

对照组使用旧实验的 replica03/out 目录，运行 peripheral.py 时仅传入输出目录。transport.py 另指定 --baseline --a64 "$LAB/native64/replica03/out"。两个版本共享同一份 ARMv7 输出。已保存的脚本不依赖板子的设备节点。源代码遵循随附的 GPL-2.0 许可，内核完整基线和上一版差分位于相邻的 Native64-Rev11/Kernel 目录。
