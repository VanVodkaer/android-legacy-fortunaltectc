from pathlib import Path
import json,hashlib,sys
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'ctc115'))
from render import render,check,sha
def native(path):
    def read(p):return json.loads((path/p).read_bytes())
    build=read('Evidence/build.json')
    cca=build['cc_commit']
    image=build['independent']
    count=read('Kernel/source.json')['result_files']
    kb=read('Evidence/board.json')
    check(kb['compiled_arm64']==275 and not kb['lost'] and build['primary']==image,'measurements')
    text=f"""# Galaxy Grand Prime　原生 ARM64 移植记录

## 手机能装 64 位应用了吗

**当前真机还不能直接安装仅含 arm64-v8a 原生库的应用。** 手机在用已验证的 Android 11 HW1，现有系统报告 armv7l、zygote32 和 armeabi-v7a / armeabi。这里提供可复建的 AArch64 板级内核和测试结果。没有打包可刷镜像，不能给 Odin、TWRP 或任何手机分区写入这些文件。

| 层次 | 本次已验证 | 还缺什么 |
|---|---|---|
| 处理器 | 骁龙 410 的 Cortex-A53 实现支持 64 位指令 | 不能据此确定厂商引导交接 |
| 原厂引导 | 型号 SM-G5309W，设备树 CTC Rev11，G5309WKEU1AOI1，真机运行 32 位内核 | 同款同版能从上电进入 AArch64 的公开依据或受支持的开发启动路径 |
| 板级内核 | Linux 3.10.28，真实 AArch64 指令，支持 AArch32 进程。两次从源码重建的裸内核和调试文件逐字节一致 | 实板启动，四核、电源、显示、射频和外设实测 |
| 运行时 | 同一源码另用 virt 通用机型配置，执行 32 位与 64 位进程、Android ART、Binder 双向通信和压缩内存测试 | 完整的三星 64 位 Android 用户空间、厂商服务与启动验证 |

[高通的处理器资料](https://www.qualcomm.com/news/releases/2013/12/qualcomm-technologies-introduces-snapdragon-410-chipset-integrated-4g-lte)确认 64 位能力。[Arm 执行状态资料](https://documentation-service.arm.com/static/67ac57fb091bfc3e0a9479cc)和 [Linux 启动规范](https://docs.kernel.org/arch/arm64/booting.html)说明应用能用的执行状态和内核入口条件。32 位内核不能直接创建 AArch64 应用进程，改机型属性或增加 ABI 字符串也无法改变这点。

[Linux 上游同系列开发记录](https://lists.infradead.org/pipermail/linux-arm-kernel/2023-June/844708.html)明确讨论了 SM-G357FZ 和 SM-G530Y 的旧固件限制。型号与手上这台不同，因此只作为风险线索。另查了 [三星国行支持页](https://www.samsung.com.cn/support/model/SM-G5309ZWWCTC/) 与 [电信版固件版本索引](https://samfw.com/firmware/SM-G5309W/CTC)。索引中的 G5309WKES1AQA1 仍标为 Android 4.4.4。没有找到证明它提供 AArch64 引导的资料，未更换手机固件。

## 板级适配

| 项目 | 工作与证据 |
|---|---|
| 实机身份 | [98 项硬件属性](Evidence/live-board.json) 与 [Rev11 设备树](Evidence/ctc-rev11.dtb) 逐项相同。设备树在已回读的 HW1 启动镜像内偏移 6,356,992 字节。实际内存两段各 512 MiB，模板中的内存大小待引导填写 |
| 启动与显示 | 核对 Rev11 后再预留开机画面范围 0x83200000 至 0x8419FFFF。适配保留页的释放时机、显示指令和 32 位色表接口。板级模板不能作为完整的可启动镜像 |
| 相机 | 修正三星帧号、连续寄存器命令、多平面缓冲入队和时间字段转换。测试返回值和字节序，保留内核已经复制的参数，只转换所需嵌套用户字段 |
| 总线与电源 | 适配实际使用的 Adhoc 总线客户端表项和指针宽度，保留调频、热管理、电池、传感器和充电相关模块。静态匹配覆盖不代表测过耗电 |
| Android 接口 | 包含旧应用兼容、Binder v8、Ashmem、ZRAM、系统调用过滤、USB、图形及媒体驱动。保留 SELinux 的内核支持，板级实验配置没有打开 SELinux 开发模式。未在实板加载新策略 |

对 [已安装的 32 位内核与候选 64 位内核](Evidence/board.json) 的编译符号表进行对照。893 个设备树节点里，352 个启用且带 compatible。按此规则，32 位内核匹配 274 个，64 位内核匹配 275 个，原有记录没有丢失，多出的一个是 gen-vkeys。CPU、内存和部分总线有自己的绑定方式。此检查无法判断驱动能否探测、初始化或产出正确的数据。

## 接口检查

| 实验 | 结果 | 可复查资料 |
|---|---|---|
| 相机和显示 | 跨架构比对由 102/126 提高到 126/126，覆盖尺寸、偏移和控制命令。该数字只代表纳入测试的字段及命令 | [早期结果](Evidence/abi-before.json) · [最终结果](Evidence/abi.json) |
| 同输入逐字节比对 | 相机 256 组共 75,776 字节，显示 9 组共 72 字节，32 位与 64 位结果相同。另测了 8 组不可表示的时间值 | [相机](Tests/abi_rev11/isp.c) · [显示](Tests/abi_rev11/mdp.c) |
| 总线分配 | 从最终源码提取分配函数，两种指针宽度都完成 251 个客户端、5 次扩容迁移、83 个编号复用。内存分配器为测试替身 | [代码](Tests/abi_rev11/bus.py) · [结果](Evidence/bus.json) |
| Binder | 4 个独立虚机测试中分别双向运行，每个方向各 128 次往返、261,390 字节，逐条比较。使用独立进程和合成消息 | [测试程序](Tests/virt_binder_pair.c) · [启动日志](Evidence/guest.log) |
| 系统调用过滤 | 两种进程各在独立子进程启用标准过滤，允许 getpid，拒绝测试用 getppid，退出后不影响其他程序 | [用例](Tests/virt_rev11.h) |
| 压缩内存 | 512 页合成数据共 2 MiB，以不同顺序读回一致。仅验证压缩块设备，未测真实应用换页性能 | [用例](Tests/virt_rev11.h) |

## 同一源码的运行测试

以下测试在 QEMU 的四核 Cortex-A53、1 GiB 内存、通用 virt 平台运行。该配置启用 ARCH_VEXPRESS，关闭 ARCH_MSM。没有连接手机，未转发 USB，也没有外部网络。测试将系统镜像只读挂载，单独启动 ART。这里没有启动完整 Android 桌面。

| 使用的系统文件 | Java 结果 | 其余验证 |
|---|---|---|
| [Android 11 ARMv7，真机同版](Evidence/android11-arm.log) | 2096128 | SHA-256 和手机 system 回读相同，12/12 厂商库可加载，相机服务依赖可解析 |
| [Android 12L ARMv7](Evidence/android12l-arm.log) | 2096128 | 12/12 厂商库可加载，检查了相机守护进程依赖 |
| [Android 12L AArch64](Evidence/android12l-arm64.log) | 2096128 | 64 位 ART 和 32 位兼容进程，在同一虚拟内核运行 |

这里的 12 项检查只加载库并检查硬件模块或入口符号。没有在虚拟机使用真实传感器，没有验证音质、通话、定位、蓝牙扫描、相机画质或视频硬解。手机运行中的 HW1 另有实测记录。

## 离线重建和校验

- [源码基线](Kernel/ctc-baseline.tar.xz) 加 [99 个文件的补丁](Kernel/rev11-arm64.patch)，得到 {count:,} 个文件和符号链接的可核验源码树。[差异与摘要](Kernel/source.json) · [配置](Kernel/rev11.config) · [170 项配置要求](Kernel/wanted.json) · [构建脚本](Kernel/rebuild_rev11.sh)
- [构建记录](Evidence/build.json) 记录全部系统镜像与编译器摘要。两次独立 Linux 目录编译，第二次同时移动了交叉工具链。干净编译保留 3 条主机工具警告和 2 条旧网络代码未使用原子操作返回值的警告。没有关闭这些检查。
- [复查说明](复查说明.md) · [离线校验器](verify_board.py) · [内核许可](Kernel/COPYING) · [Android 参考内核](https://github.com/Gabboxl/android_kernel_samsung_msm8916/tree/01ac00cf92d6b93124bf130c00d3dafc2a091513) · [AArch64 GCC 4.9](https://github.com/LineageOS/android_prebuilts_gcc_linux-x86_aarch64_aarch64-linux-android-4.9/tree/{cca})

| 输出 | SHA-256 |
|---|---|
| 配置 | {image['config']} |
| 含调试信息的 vmlinux | {image['full_elf']} |
| 原始 AArch64 Image | {image['image']} |
| 仅压缩的内核 | {image['gzip']} |

用 Python 3.11 或更高版本在本目录执行校验。默认只读，Windows 和 Linux 都可用。

~~~text
python -IB -X utf8 verify_board.py
~~~

Linux 主机有 qemu-system-aarch64 时，可加 --vm 重新运行通用客体的双向通信、过滤、压缩内存和本地环回测试。此选项只用目录里的通用内核和内存盘。完整 ART 复核另需对应的 Android 测试镜像。
"""
    guide=f"""# Rev11 原生 ARM64 工程复查

本目录只供离线工程核验。BoardOnly 中的文件是 gzip 压缩的裸内核，不含 Android 引导头、引导 RAM 盘或已验证的 AArch64 固件路径。所有文件均不用于手机刷写。实机仍使用 R11.4 Lite HW1。

## 快速复核

- Python 3.11 以上运行 python -IB -X utf8 verify_board.py。程序从两个去掉调试信息的 ELF 重新解析设备树匹配，并检查 98 项已保存的设备属性、配置、构建及接口结果。此操作不调用 ADB。
- Ubuntu 24.04 和 QEMU 8.2 可运行 python3 -IB verify_board.py --vm。只使用 VirtOnly 下的通用内核和 initramfs。QEMU_SHARE_DIR 可指向本地 qemu 数据目录。上限 90 秒，客体停机后退出。脚本不加载任何外部磁盘、宿主设备或网络。
- 完整性以 SHA256SUMS.txt 为准。摘要用于检测文件损坏，不能证明官方签名。

## 用源码重建三星板级内核

核验机使用 Ubuntu 24.04 x86_64、GNU make 4.3、GCC 13.3、GNU patch 2.7.6、tar、xz、Python 3.12、常规内核依赖和 Android AArch64 GCC 4.9。可使用已有工具链或以下公开版本。

https://github.com/LineageOS/android_prebuilts_gcc_linux-x86_aarch64_aarch64-linux-android-4.9/tree/{cca}

在 Linux 原生文件系统操作，工具链根目录应包含 bin、lib 和 libexec。将 TC 设置为其 bin 的绝对路径，其中 real-aarch64-linux-android-gcc 的本次 SHA-256 为 {build['cc']}。命令中的路径为示例。目标目录必须尚不存在。

~~~sh
export TC="$HOME/android-4.9/bin"
export JOBS=6
bash Kernel/rebuild_rev11.sh "$HOME/rev11-build-01"
~~~

脚本先核对输入摘要和源码总摘要，再按原配置编译，最后比对 .config、Image 和 Image.gz。全量 vmlinux 的摘要记录在 Evidence/build.json。使用不同时代的工具链、不同宿主工具或换行格式都可能影响结果。手动下载时需保持补丁原始字节，包括少数 CRLF 文件。

## 设备树与实际代码

- Tests/abi_rev11/board.py 只读取设备树和 ELF。示例命令如下。它比对真实驱动匹配表，不能代替真机探测。可选参数 --hw1-boot 只接受已记录摘要的 HW1 启动镜像，离线核对设备树嵌入位置。

~~~sh
python3 -IB Tests/abi_rev11/board.py Evidence/ctc-rev11.dtb Evidence/hw1.sym Evidence/rev11.sym report.json
~~~

- Tests/abi_rev11/phone_board.py 是原始采集程序，独立复核不运行它。它只采集白名单内硬件属性，结果见 Evidence/live-board.json。为保护隐私，未保存手机的通用设备树转储和序列号。
- Tests/abi_rev11/abi.py 从两套真实内核构建输出的 .cmd 读取编译参数，直接导入同一源文件与内联转换函数，在 qemu-arm-static 和 qemu-aarch64-static 运行独立测试程序。需要原 HW1 的 32 位内核源码及实际编译目录，参照相邻 HW1 版本的 Source/HW1说明.md。用 --arm-out、--arm-cc、--arm-prefix 与 --a64-out、--a64-cc、--a64-prefix 指定两边的真实构建目录、编译器和 binutils 前缀，并用 --run 和新的结果目录运行。独立校验器自带已记录的双份二进制向量。
- Tests/abi_rev11/bus.py 使用最终源码、arm-linux-gnueabi-gcc 和 aarch64-linux-gnu-gcc。顺序参数为打好补丁的源码树、两个对应 sysroot 和新的 JSON 输出文件。使用本地实现的内存分配测试替身，不访问硬件。

## 运行时实验范围

Tests 中的 run_virt.sh、virt_check.c 等是保留的原实验室工程脚本，依赖本地 LAB、TOP、WORK、LHOST 及 Android 构建输出。只有 verify_board.py --vm 是自包含数据的重放命令。原实验室用同一份源码和 VirtOnly/guest.config 做通用机型的第二种编译，使用 4 核、1 GiB、无网络设备的 virt 客体。运行时的三份系统镜像摘要见 Evidence/build.json，位于现有 Android 11 HW1 和 Android 12L 两个研究工程内，未在此重复存放。应用层测试分别传入相应 ARM32 或 ARM64 文件系统。ARM32 使用 30 和 32 两个 API，ART 根据包内 core-icu4j.jar 的真实位置选启动类路径。

## 来源

Kernel/ctc-baseline.tar.xz 是本项目 R11.2 系列的本机 3.10.28 内核基线。补丁包括 HW1 硬解改动和本轮 AArch64 板级适配。驱动兼容参考 Gabboxl/android_kernel_samsung_msm8916 的 01ac00cf92d6b93124bf130c00d3dafc2a091513 版本，Kernel/Upstream 保存各轮对照哈希。以最终补丁和源码总摘要为完整复建输入。内核遵循 Kernel/COPYING 和各文件授权说明。"""
    (path/'复查说明.md').write_text(guide,encoding='utf8')
    (path/'实验报告.md').write_text(text,encoding='utf8')
    render(text,path/'实验报告.html','SM-G5309W · 可复现板级内核和独立测试。当前没有可供本机安装的 64 位系统包。',[('硬件属性','98 / 98'),('保留原有匹配','274 / 274'),('相机与显示','126 / 126'),('独立构建','两次相同')],'工程实验　/　CTC REV11　/　请勿刷入')
