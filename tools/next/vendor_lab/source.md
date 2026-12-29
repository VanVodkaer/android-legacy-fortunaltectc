# 混合架构虚拟机的核验与复测

所有路径都指向普通文件。没有分区写入命令，禁止把设备节点当作输入或输出。这里包含相邻实验的增量和验证工具，编译树、QEMU 及工具链在电脑原有 WSL 工程中。它不能独立移到一台空电脑上运行。仅供本地研究，发布或转用厂商文件前须自行确认授权。

## 核对记录

在本目录的上级 Native64-Mix 打开终端，使用 Python 3.11 或更高版本。

```powershell
python -IB -X utf8 verify.py
```

脚本核对相邻基线、校验清单、三轮依赖分析、六组虚拟机对照、两次整合及桌面和媒体结果。校验文件与重新运行实验分开执行。

## 从相邻版本恢复一张只读测试盘

在本机 Ubuntu WSL 普通用户下进入 Native64-Mix。保留 ARM64-Lite、ARM64-View、Android12L-ARM64-R2 和 Native64-Rev11 以及主目录下的 g5309w/lab 工程。每次运行 replay.py 请使用全新的结果目录。

```bash
python3 -IB Window/install.py
python3 -IBu replay.py "$HOME/ctc-mix-replay-01"
```

前者临时重建系统盘、运行只读的 e2fsck 检查并退出。后者从相邻版本读取已校验的 ARM64 通用虚拟机内核，配合 TestOnly/initramfs.gz 和新合成的只读盘启动，保留控制台记录、摘录及结果 JSON。无权访问物理设备的要求通过不传入设备、不启用网卡和不加载用户 QEMU 配置实现。测试固定输入，不提供任意外部程序运行功能。

- ARM32 板级基线取自 Android12L-ARM32-R2，ABI 索引是该版本的 Verification/abi.json。
- 双架构盘来自 ARM64-Lite。Window/integrated.delta 的 5064 个 4096 字节数据块各有一个 4 字节索引。前 8 字节是格式标记。恢复器要求递增、不越界、无截断、无多余尾部，并对整个盘计算 SHA-256。
- 独立两次恢复对应的整合盘摘要均为 `3da67b9e5f977b54b661a9aab3a8ce75b962574293825608a7137bab73102bda`。实际盘容量是 1468006400 字节。
- 本机电脑的桌面测试通过上级 launch.cmd 运行。桌面用 6.18.71 和 SwiftShader，运行时与厂商库测试用 3.10.28。硬件服务本身没有在这台电脑上执行。

## 从原始参考盘重新选择文件

下面给出原有 WSL 构建环境中使用的命令，只有保留两份解包后的源盘时才需要。先在 Native64-Mix 中设置变量。结果目录必须是新建的。原有工程需要 Python 3.12、e2fsprogs、文件系统工具和本机的 Python 依赖。

```bash
export LAB="$HOME/g5309w/lab"
export PYTHONPATH="$PWD/Source"
P="$LAB/ctc12r2/archive01/demo/system.ext4"
D="$LAB/display64/memory01/ui01/demo/system.ext4"
A="$PWD/../Android12L-ARM32-R2/Verification/abi.json"
OUT=$(mktemp -d "$HOME/ctc-mix-XXXXXXXX")
python3 -B Source/vendor_lab/compare.py "$P" "$D" "$A" "$OUT/analysis"
python3 -B Source/vendor_lab/compose.py "$P" "$D" "$OUT/analysis/adapted.json" "$OUT/product"
sha256sum "$OUT/product/system.ext4"
```

vendor_lab/compare.py 从 135 个程序和模块出发。只挂入厂商目录时遍历 383 个对象，加入 66 个缺失路径后为 451 个，采用同源 32 位链接器原有的 7 条兼容映射后为 455 个。缺失文件按引用闭包统计，跟直接缺失的库名数量不同。

vendor_lab/compose.py 只取 27 个动态测试入口的闭包。其中 100 个板级对象共 19350696 字节，包含新增依赖里的 18 个文件。为保留原电话实现，libril.so 和 librilutils.so 继续使用原件。新增 98 个普通文件，另替换 32 位 linker，删除独立音乐播放器 APK。8 个服务样本重命名为 ctc32-*.elf，模式 0644，无服务注册。64 位链接器不变。

vendor_lab/tree.py 对普通文件重算摘要。改动前 3153 个，改动后 3250 个，3151 个内容保持。会检查共享数据块，遇到目标占用共享块即终止。保留了共用数据块的日历。最后检查 ext4、生成差分并逐字节比较恢复盘。Evidence/first.json 和 repeat.json 保存来源、目标、摘要、分配情况和文件变更。

## 如何解读结果

vendor_lab/guest.py、virt_check.c、virt_hal.c 等描述对照试验。各轮生成的入口源码在 Evidence/Runtime 下。vendor_lab/proof.py 检查独立模块测试、服务依赖、双位宽 ART、Binder 双向事务的返回值和标记。只有 replay.py 运行本版本的单盘复测。

vendor_lab/metrics.py 为媒体检查替换一次测试脚本。TestOnly/Media 内的差分基于整合盘，不能直接用于基线。memory_lab/stats.py 提取各个采样点。采样最低值不代表整个运行期间的最低值，未读回的内核参数不能作为性能结论。先前各版报告和相邻的授权文件请一并保留。

