# 编译与校验

目标为 `lineage_fortunaltectc-userdebug`，Android 12L C4.4 和 C4.4-HD1，ARMv7。以下命令从本仓库根目录运行，不调用 ADB 或向设备写分区。

| 想做什么 | 需要什么 |
| --- | --- |
| [核对源码或 ZIP](#核对源码或-zip) | Windows 或 Linux，Python 3.11+ 标准库 |
| [准备本地工具](#准备-linux-本地工具) | 可选，Ubuntu 24.04 x86-64 本地软件包和 dpkg-deb |
| [重建内核](#重建内核) | Linux、固定版本的上游内核与 ARM GCC 4.9 |
| [还原 Android 适配](#还原-android-适配) | 1,077 个项目的源码树、90 个外部文件 |
| [重建 C4.3 整包](#重建-c43-整包) | 上述环境、R2/R3 镜像输入、交叉工具链、Magisk、安装器依赖和 FB1 |
| [重建 C4.4 整包](#重建-c44-整包) | C4.3 完整包和无 Root 启动包、原版 Android 源码树、交叉工具链、安装器依赖和 FB1 |
| [重建 C4.4-HD1 整包](../research/Camera-HD1/README.md#离线复现) | C4.4 完整包和无 Root 启动包、相机适配源码、对应的 Android 源码树及同一套安装器依赖 |
| [重建中文 TWRP FB1](#重建中文-twrp-fb1) | 内核构建环境、ARM 测试工具和旧版 Recovery 输入 |

## 核对源码或 ZIP

```bash
python scripts/verify.py --snapshot
python -m unittest discover -s tests -p "test_*.py"
python scripts/verify.py --rom "/path/to/包名.zip"
```

`--snapshot` 要求当前代码与 [源码基线](../manifests/sources.sha256) 一致。修改代码后可先去掉它检查目录、语法、设备文件、内核与证书。涉及固定输入的校验仍然生效。`--rom` 支持 C4.3、C4.4 和 C4.4-HD1 的完整包及启动包，可传多次。每个 ZIP 先比对整体 SHA-256，再流式检查内部的安装器和镜像。

### 维护源码清单

如果只想核对下载的代码，请使用 `--snapshot`。维护者改动源码后，先检查改动范围并运行测试。确认变更符合预期后再更新清单。

```bash
python -B -m unittest discover -s tests -p "test_*.py"
python -B scripts/verify.py --write-snapshot
git diff -- manifests/sources.sha256
python -B scripts/verify.py --snapshot
```

清单覆盖 [校验脚本](../scripts/verify.py) 中 `SOURCE_DIRS` 指定的目录，按区分大小写的相对路径分段排序。Windows 和 Linux 都写入 UTF-8 与 LF。顶层说明和 `docs/` 下的使用指南由文档测试检查，不计入清单。上游源码、补丁和原始配置保留各自的字节格式，请勿批量转换换行或重新排版。

`--write-snapshot` 只更新本地源码清单，检查失败时保留旧清单。它不会更新上游提交、构建输入、发布 ZIP 或实机记录的校验值。改动固件逻辑后，需要另外构建并验证对应产物。将镜像、签名材料、设备日志和个人配置放在仓库外。

## 准备 Linux 本地工具

只校验源码或 ZIP 时直接跳过这一节。以下命令适用于 Ubuntu 24.04 x86-64 和 Linux 文件系统。Linux 上若没有 `python` 命令，请用 `python3`。

[工具包清单](../manifests/host-archives.json) 记录了原工作区 `debs` 和 `lab/debs` 两组共 86 条归档记录。可将本地已获得的同版本 Ubuntu 软件包按清单中的名称放在一个目录内，或保留两个子目录。脚本用 `dpkg-deb` 只解开数据，跳过软件包安装脚本。全程使用普通账户。

从空目录准备时，选择一个**尚不存在**的 `$W`，并在创建工具链和 Android 树之前运行以下命令。

```bash
export W="$HOME/g5309w"
python3 scripts/prepare_host.py "$W" --archives "$HOME/ctc-debs"
```

已有工作区时，跳过上一步，可单独核对原始工具和五个 Soong 命令链接。

```bash
export W="$HOME/g5309w"
python3 scripts/prepare_host.py "$W" --check
```

[准备脚本](../scripts/prepare_host.py) 逐项核对 `cross`、`sysroot`、`lab/sysroot` 三个目录中共 5,649 个文件和链接，再检查 `lab/host/bin`。此步骤只负责本地工具。还需按下文准备主机基础命令、内核编译器、Android 源码及相应输入。自行配置兼容工具的开发者可跳过完整环境还原。

## 重建内核

实测环境为 Ubuntu 24.04 x86-64、Python 3.12、GCC/G++、GNU make、binutils、bc、Bison、Flex、Perl、patch、tar、gzip、xz 和 util-linux。通过 Linux 普通用户的私有挂载命名空间固定编译路径。请使用支持大小写区分和符号链接的 Linux 文件系统，WSL 下把输出放在家目录或 `/dev/shm`。原始内核中有仅大小写不同的文件。

### 1. 准备输入

- [KitKat_kernel_fortunave3g 上游快照](https://github.com/alexax66/KitKat_kernel_fortunave3g/tree/7f7e8435a42012fcbe934defe2b914c8944d0fd4) 是内核源码起点。适配后的配置和设备树在 [kernel/board](../kernel/board)。
- ARM GCC 来自 [AOSP android-10.0.0_r47](https://android.googlesource.com/platform/prebuilts/gcc/linux-x86/arm/arm-linux-androideabi-4.9/+/refs/tags/android-10.0.0_r47/)。这是构建工具来源，目标系统仍为 12L。LineageOS 源树里的同名 GCC 与这里使用的文件不同。

下文约定 `$INPUTS` 为本地归档目录，`$W` 为 Linux 工具与源码目录。可修改变量指向已有文件。已有输入时跳过下载，输出请用新目录。

```bash
export INPUTS="$HOME/ctc-inputs"
export W="$HOME/g5309w"
export STOCK="$INPUTS/msm8916-kk-stock.tar.gz"
export GCC="$INPUTS/gcc4.9.tar.gz"
mkdir -p "$INPUTS" "$W"

curl -fL --no-clobber -o "$STOCK" \
  'https://codeload.github.com/alexax66/KitKat_kernel_fortunave3g/tar.gz/7f7e8435a42012fcbe934defe2b914c8944d0fd4'
curl -fL --no-clobber -o "$GCC" \
  'https://android.googlesource.com/platform/prebuilts/gcc/linux-x86/arm/arm-linux-androideabi-4.9/+archive/refs/tags/android-10.0.0_r47.tar.gz'

python3 scripts/verify.py --stock-kernel "$STOCK"
python3 scripts/prepare_toolchain.py "$GCC" "$W/toolchain"
```

GCC 压缩包的时间戳可能变化。准备脚本先按路径、文件内容、可执行位和链接目标校验 193 个条目，在新目录中放置 163 个常规文件与 30 条原始链接，再建立 12 个兼容工具名。原下载归档的哈希留在 [上游清单](../sources/upstream-archives.json)。

### 2. 编译 Rev11 内核

可先执行跨环境对照。它会完整编译并比较未压缩内核的内容、配置和符号表，测试结束后不输出镜像。

```bash
python3 scripts/build_kernel.py build "$STOCK" --toolchain "$W/toolchain" --check-only
```

发布构建使用更严格的整文件校验。

```bash
python3 scripts/build_kernel.py build "$STOCK" "$HOME/ctc-board" \
  --toolchain "$W/toolchain" -j 4
python3 tests/host.py --image "$HOME/ctc-board/Image"
```

默认需要 `/dev/shm` 至少有 3 GiB 可用空间。也可用 `--workdir` 指定另一个支持 Linux 权限的临时目录，构建路径须位于 `/opt` 之外。输出目录须尚未创建。编译完成后检查 [五项参考哈希](../kernel/board/12l-build.json)，保留 `zImage`、`Image`、`System.map`、`config` 和 `hashes.json`。

**编译路径会影响产物。** GCC 4.9 会把工具链的实际绝对路径写进 DWARF 调试信息。即使代码相同，GNU 链接器生成的 20 字节 Build ID 也可能改变，从而改变压缩镜像的 SHA-256。`--check-only` 单独核对 [GNU 注记的位置和前后内容](../kernel/board/payloads.json)，保留本地 Build ID 并报告它是否匹配。生成发布包时仍要求包括该标识在内的完整文件与参考值相同。跨主机复现相同字节还需要原发布环境的路径布局，仓库没有写入原电脑的账户路径。

如需查看历史完整内核树，可单独还原。可选 `common`、`r11.2`、`hw1` 或 `twrp`。下例只还原 R11.2 基线，12L 后续补丁由上面的 build 命令按顺序应用。

```bash
python3 scripts/build_kernel.py restore "$STOCK" "$HOME/kernel-r112" --variant r11.2
```

## 还原 Android 适配

[固定提交清单](../android/all-source-commits.xml) 使用 Android [Repo 清单格式](https://source.android.com/docs/setup/reference/repo)。通过 Repo 同步时选择该文件，保持原项目路径和 Git LFS 内容。将源码放在 `$W/lab/los19`，与本仓库分开。全量同步与编译的磁盘需求远高于下面的增量重建，现有工作区不必重复同步。

[设备清单](../android/source-index.json) 分为 `files` 和 `external`。仓库中有 88 份文本，另外 90 个文件需从有权使用的本地来源准备，包括 77 个共享库、7 份音频校准数据、Wi-Fi 配置、基础 zImage 和 dt.img 等。将这些文件按清单原相对路径放入 `$INPUTS/android-blobs`。外部文件不应由其他 G530 机型的同名文件代替。

```bash
export TREE="$W/lab/los19"

# 已适配的源码树可直接只读核对
python3 scripts/prepare_android.py "$TREE" --check-lfs

# 只在另一份干净的完整 Repo 检出上首次应用时使用
python3 scripts/prepare_android.py "$TREE" --blobs "$INPUTS/android-blobs" \
  --check-projects --check-lfs --apply
```

`--check-projects` 会读取 1,077 个 Git HEAD，只适用于保留 Git 元数据的完整检出。`--check-lfs` 核对 ARM 和 ARM64 的 WebView 实际内容。应用前先检查所有来源与目标，拒绝未知本地改动及符号链接。重复应用同一套文件不会再写入。

这是基线源码。后续 HAL1、USB、vold、init、netd 和桌面改动由分阶段构建脚本在独立目录处理。不要把 [差异预览](../android/patches/base-text.diff) 与文件覆盖层重复应用。

## 重建 C4.3 整包

完整 ZIP 的复现过程从固定的 R2 系统镜像和 R3 差分开始。构建器用本仓库里的源码重新编译内核和变更组件，重建系统镜像与两种启动镜像，最后运行安装器测试。仅有 Git 克隆时不能从零打出完整 ROM。

### 输入目录

按 [固定输入清单](../manifests/build-inputs.json) 的路径提供文件。归档、APK、专有组件和签名材料均在项目目录之外管理。

```text
$INPUTS/
├── SM-G5309W-Lab/
│   ├── Android12L-ARM32-R2/SM-G5309W-Rev11-Android12L-ARM32-R2-lab.tar.gz
│   └── Android12L-ARM32-R3/BoardOnly/image.delta.gz
├── SM-G5309W-R11.4-Lite-HW1/
│   ├── Apps/Magisk-v31.1.apk
│   ├── Packages/SM-G5309W-R11-01-CHECK-ONLY.zip
│   └── Source/downloads/
│       ├── mbedtls.tar.gz
│       └── zlib.tar.gz
└── SM-G5309W-TWRP-FB1/
    └── Packages/SM-G5309W-Rev11-TWRP-3.7.0-FB1.tar.md5

$W/
├── toolchain/
├── cross/
├── sysroot/
└── lab/
    ├── los19/
    ├── host/bin/
    ├── sysroot/
    ├── armv7-handoff/check-firmware01/audio.primary.msm8916.so
    ├── armv7-r3/image03/lab-only.boot.bin
    └── ctc12-tools/aapt2-8.7
```

- ARM 用户态测试和安装器用 `arm-linux-gnueabi-gcc`、armel 开发库和 `qemu-arm-static`。还需要设备树工具、cpio、OpenSSL、e2fsprogs、Python 的 Brotli 和 libfdt 等。版本可从 [本地工具说明](#准备-linux-本地工具) 核对。
- 构建脚本从 `cross/usr/bin`、`lab/sysroot/usr/bin` 与 `sysroot/usr/bin` 查找工具，并使用对应的本地共享库目录。为 Soong 准备 `lab/host/bin` 下的 bison、cpio、flex、m4 和 python。AAPT2 使用 8.7.3-12006047，其他 SDK 工具和 JDK 11 由锁定的 Android 树提供。
- 需要支持非特权用户命名空间与 OverlayFS 的 Linux 环境。脚本先检查 Linux 临时空间至少有 65 GiB。WSL 构建还会核对宿主磁盘余量，部分阶段要求挂载的 C 盘至少有 140 GiB 可用。请先确认不会占满宿主盘。

### 先做预检

第一条命令只读核对七个归档输入、三个工作区文件和上游内核包。第二条命令还检查 Android 适配文件、WebView、交叉工具链，并在临时目录中编译安装器依赖。可单独执行任意一条。

```bash
python3 scripts/verify.py --inputs "$INPUTS" --workspace "$W" --stock-kernel "$STOCK"
python3 tools/next/ctc_trial12/reproduce.py \
  --inputs "$INPUTS" --workspace "$W" --stock-kernel "$STOCK" --preflight-only
```

[安装器准备脚本](../scripts/prepare_installer.py) 从校验后的 zlib、Mbed TLS 源码编译主机和 ARM 两套对象与检查程序。启动包测试只从已核对的 FB1 归档中读取 `recovery.img` 作为模拟分区内容。没有保留旧工作目录的要求。只测试安装器时，参见 [安装器独立测试](testing.md#安装器独立测试)。

单独测试 [SystemUI](testing.md#systemui-独立测试) 时，仅需 R2、R3、已适配的 Android 源码和原开发签名环境。该测试不编译内核、USB 或相机。

### 开始构建

```bash
python3 tools/next/ctc_trial12/reproduce.py \
  --inputs "$INPUTS" --workspace "$W" --stock-kernel "$STOCK" \
  --output "$HOME/ctc-c43"
```

脚本以原始哈希作为验收条件。成功时只输出完整包、两个 BootOnly 包和 SHA256SUMS.txt。省略 `--output` 时只验证，临时目录会随进程正常退出而清理。如果要做功能修改，请为新版本建立独立的产物与测试记录，保留 C4.3 校验基线。

## 重建 C4.4 整包

C4.4 沿用 C4.3 的 boot、内核、系统应用和驱动。先按上节准备 Linux 环境及源码。下面的 `C43` 指向上节构建结果的同一目录，已有两个匹配的 ZIP 时也可单独指定位置。编译和打包全程离线，手机无需接线。

```bash
C43="$HOME/ctc-c43"
python3 scripts/build_memory.py \
  --workspace "$W" --inputs "$INPUTS" \
  --rom "$C43/SM-G5309W-Rev11-Android12L-ARM32-C4.3-Lite-Magisk311.zip" \
  --noroot "$C43/SM-G5309W-Rev11-Android12L-ARM32-C4.3-Lite-BootOnly-NoRoot.zip" \
  --output "$HOME/ctc-c44" --jobs 4
```

1. [入口](../scripts/build_memory.py) 核对两个 ZIP 以及每个成员，取出原始的 system 和两种 boot。Linux 工作区需留出 50 GiB，WSL 会额外检查 C 盘可用空间。
2. [构建脚本](../tools/next/ctc_memory12/build_hwui12.sh) 先重建原版 ARM32 `libhwui.so`，必须与 C4.3 文件完全一致。随后在只读 Android 目录上叠加 [窗口回收改动](../tools/next/ctc_memory12/trim44.py)，再次编译并核对哈希。复验相同构建结果时，可追加 `--compiled /path/to/libhwui.so` 指定完全匹配的编译输出，跳过 Android 编译，需 14 GiB 临时空间。
3. [镜像工具](../tools/next/ctc_memory12/driver44.py) 只编辑离线副本。新库较原文件多 2,804 字节，为保持原来的磁盘块数，工具仅重新压缩不参与运行的 `.gnu_debugdata`。它会核对解压后的调试符号、ARM 接口、依赖、原文件权限、SELinux 上下文及 ext4 一致性。编译输出和装入镜像的文件有[各自的摘要](../manifests/hwui-c4.4.json)。
4. 重新生成完整包和两个 BootOnly 包。验证 78 项安装器用例，再在临时文件上各做 10 项正向与反向差分测试。只有三个 ZIP 与[清单](../manifests/release-c4.4.json)完全相符时才会导出。差分工具和工作镜像随临时目录一起清理。

用 `python3 tests/test_idle_memory.py` 可独立运行状态机、窗口切换、源码校验和只读采样测试。C++ 部分需要支持 C++17 的 g++ 或 clang++。原理、开关与真机对照条件见 [运行内存](memory.md)。

## 重建中文 TWRP FB1

FB1 复用已验证的 R11.2 Recovery 用户空间与设备树。需要 [指定输入](../manifests/research-inputs.json) 中的 `R11.2-recovery.bin`，以及上一节的 `cross`、`sysroot` 和 `toolchain`。

```bash
python3 scripts/build_recovery.py "$STOCK" \
  "$INPUTS/SM-G5309W-TWRP-FB1/Source/inputs/R11.2-recovery.bin" \
  --workspace "$W" --output "$HOME/ctc-fb1" -j 4
```

若只需在不同路径的环境中对照内核，可把 `--output "$HOME/ctc-fb1"` 换成 `--check-only`。该模式执行两套显示测试和内核内容对照，随后直接退出。

发布流程只在临时目录里编译内核、生成并检查显示补丁、运行主机与 ARM 对照测试，并核对整个 `.tar.md5`。不会操作手机，也不需要把原厂 Recovery 或其他机型的 TWRP 直接刷入设备。
