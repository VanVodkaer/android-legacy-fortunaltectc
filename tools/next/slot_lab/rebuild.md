# IO2 编译与离线复核

普通核验直接在 Native64-IO2 目录运行 `python -IB -X utf8 check_io2.py`。使用 Python 3.11 或更高版本。它会重新计算压缩内核、编译产物、接口数据、设备树与模拟读数的摘要，并独立生成预期的 112 行文本对照。该步骤没有连接手机的代码路径。

## 从发布材料重建

Linux 普通用户、Bash、Python 3.11 以上、make、patch、xz、gcc、bc 以及 AOSP 的 GCC 4.9 交叉工具链。相邻 Native64-Rev11/Kernel 含有完整基线、板级补丁、配置和来历。Source/IO1 存放本轮实际使用的编译脚本及两项兼容层改动。入口 slot_kernel.py 校核源代码，自动叠加 IO2 改动并比对全部参考摘要。不要直接执行中间脚本。输出目录必须为全新的 Linux 本机路径。

```bash
export TOP="$HOME/g5309w"
export LAB="$TOP/lab"
tc="$LAB/los19/prebuilts/gcc/linux-x86/aarch64/aarch64-linux-android-4.9"
export TC="$tc/bin" JOBS=7
out="$HOME/io2-rebuilt"
python3 -IBu Source/slot_lab/slot_kernel.py ../Native64-Rev11/Kernel Source/IO1 "$out"
```

## 交叉验证

以下使用工作站原 Linux 环境保留的交叉编译器与 ARMv7 HW1 内核编译产物。卡槽模拟用静态链接的普通 Linux 程序和 qemu-user，提供单独的 GPIO 与 proc 函数，不依赖 Android 或真实号码。其余检查需要原编译目录中的命令记录、配置、链接结果，所以要在原绝对路径运行。

```bash
a64="$out/build/out"
ref="$TOP/build/r115/primary05/out"
python3 -IB Source/slot_lab/run_cases.py "$LAB" "$out/build/tree/drivers/misc/ctc_slot.c" Evidence/arm.config Evidence/ctc-rev11.dtb Evidence/profile.json "$out/cases"
s=Source/abi_rev11
python3 -IB "$s/peripheral.py" "$out/layout" "$a64" "$tc"
python3 -IB "$s/transport.py" "$out/wire" --a64 "$a64" --tc "$TC"
python3 -IB "$s/abi.py" "$out/isp" --run --a64-out "$a64" --a64-cc "$TC/real-aarch64-linux-android-gcc" --a64-prefix "$TC/aarch64-linux-androidkernel-"
python3 -IB "$s/board.py" Evidence/ctc-rev11.dtb "$ref/vmlinux" "$a64/vmlinux" "$out/board.json" --hw1-boot "$TOP/build/r115/full01/boot.img"
```

单独保留的 read_profile.py 是本机静态元数据采集脚本。上面的构建和复核均不调用它。模拟读脚覆盖低有效与板级标志并存、仅有一项或均未设置的情形。设备树和 GPIO 都需要真实内核注册时机正确，模拟接口无法验证总线或电气状态。内核和测试代码的授权说明见 COPYING 与各源文件。

