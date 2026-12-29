# 源码导航

## 从哪里开始

维护 C4.4 先看 [整包入口](../scripts/build_memory.py)、[C4.3 基线](../tools/next/ctc_trial12/reproduce.py) 和 [编译说明](build.md)。HD1 在此基础上加入[相机适配和独立封装](../research/Camera-HD1/README.md#离线复现)。`tools/next` 沿用历史目录名，里面有当前 12L 代码，也有研究项目。下表按实际用途列出入口。

| 任务 | 文件 |
| --- | --- |
| 型号、产品定义和默认语言 | [设备目录](../android/overlay/device/samsung/fortunaltectc) · [产品定义](../android/overlay/device/samsung/fortunaltectc/lineage_fortunaltectc.mk) |
| 小米和华为探测地址、授时 | [首次配置脚本](../android/overlay/device/samsung/fortunaltectc/regional/ctc-regional.sh) · [默认资源](../android/overlay/frameworks/base/packages/SettingsProvider/res/values/regional_defaults.xml) |
| 系统镜像与启动镜像 | [product.py](../tools/next/ctc_trial12/product.py) · [normal_boot.py](../tools/next/ctc_trial12/normal_boot.py) |
| USB 调试 | [USB 构建脚本](../tools/next/ctc_display12/build_usb12.sh) · [旧内核同步传输](../tools/next/ctc_display12/sync35.py) |
| 无线、蓝牙和板级初始化 | [driver36.py](../tools/next/ctc_display12/driver36.py) · [driver37.py](../tools/next/ctc_display12/driver37.py) · [driver38.py](../tools/next/ctc_display12/driver38.py) |
| 相机和音频 | [HAL1 补丁](../tools/next/ctc_display12/hal1-19.1.patch) · [相机构建](../tools/next/ctc_display12/build_cam12.sh) · [音频补丁](../android/patches/audio-hal.patch) |
| 显示、息屏与桌面 | [MDP](../tools/next/ctc_display12/mdp.py) · [超时覆盖层](../tools/next/ctc_trial12/timeout) · [资源编译](../tools/next/ctc_trial12/build_timeout.sh) · [SystemUI](../tools/next/ctc_display12/quick_header.py) · [Trebuchet Go](../tools/next/ctc_display12/home_go.py) |
| 存储与温控服务 | [vold 配额适配](../tools/next/ctc_display12/quota41.py) · [init 套接字兼容](../tools/next/ctc_display12/sockets42.py) |
| ZIP、启动包与差分验证 | [安装器](../scripts/prepare_installer.py) · [package.py](../tools/next/ctc_trial12/package.py) · [options.py](../tools/next/ctc_trial12/options.py) · [extent.py](../tools/next/ctc_display12/extent.py) |
| 中文 TWRP | [FB1 构建入口](../scripts/build_recovery.py) · [显示补丁](../recovery/rev11-mdss-fbdev.patch) · [中文资源](../sources/twrp-zh/zh_CN.xml) |

### C4.4 图形内存回收

| 位置 | 用途 |
| --- | --- |
| [IdleState.h](../tools/next/ctc_memory12/IdleState.h) · [CtcIdle.inc](../tools/next/ctc_memory12/CtcIdle.inc) | 维护每个进程的可用绘图窗口数，在渲染线程延迟释放闲置的 GL 资源 |
| [trim44.py](../tools/next/ctc_memory12/trim44.py) · [build_hwui12.sh](../tools/next/ctc_memory12/build_hwui12.sh) | 核对 Android 12L 源码，重编原库及修改版，保留原工作树 |
| [driver44.py](../tools/next/ctc_memory12/driver44.py) · [变动清单](../manifests/hwui-c4.4.json) | 在 C4.3 系统镜像副本上更新图形库与版本号，检查 ELF 及 ext4 |
| [测试](../tests/test_idle_memory.py) · [采样器](../tools/next/ctc_memory12/measure.py) | 复验窗口状态、异常输入及采样范围，查看[真机对照记录](memory.md) |

### C4.3 新增改动

1. [net43.py](../tools/next/ctc_display12/net43.py) 生成 netd 的源文件改动，判断条件集中在 [CtcWifiRoute.h](../tools/next/ctc_display12/CtcWifiRoute.h)。旧内核返回 `ENETUNREACH` 后，仅对本机 wlan0 接口、对应路由表和当前 IPv4 子网的可达网关重试一次。没有常驻修路由进程。另见 [补丁预览](../android/patches/netd-wlan0.patch) 和 [路由测试](../tools/next/ctc_display12/net43_test.cpp)。
2. [hide_ime43.sh](../tools/next/ctc_display12/hide_ime43.sh) 基于原 TrebuchetOverlay 生成 [桌面过滤资源](../android/launcher/res/values/config.xml)，保留小企鹅输入法的系统设置入口。
3. [ca43.py](../tools/next/ctc_display12/ca43.py) 验证系统根证书，使用 [roots43](../tools/next/ctc_display12/roots43) 的 120 份 AOSP 公开证书。[fetch_ca43.py](../tools/next/ctc_display12/fetch_ca43.py) 单独提供来源比对，正常重建直接读取仓库文件。
4. [driver43.py](../tools/next/ctc_display12/driver43.py) 把上述内容写入本地镜像文件并核对元数据。实际试机用到的普通应用源码见 [网络探测](../tools/next/ctc_display12/wificheck)、[WebView](../tools/next/ctc_display12/webcheck) 和 [输入法检查](../tools/next/ctc_display12/ime_probe)。

## 内核与 Android 的关系

[Linux 源码索引](../kernel/overlay.json) 固定原始压缩包、修改前后的文件哈希和可执行位。还原时逐层核对整棵树。原始目录中大小写有意义，完整内核请在 Linux 文件系统内展开。

```text
KitKat_kernel_fortunave3g @ 7f7e8435
└── kernel/common                       636 个文件
    ├── variants/twrp                    2 个文件 → FB1 显示补丁
    └── variants/r11.2                   6 个文件
        ├── variants/hw1                 2 个文件 → Android 11 硬解版
        └── kernel/patches + 12l.config  → C4.3 / C4.4 ARMv7
```

12L 构建从 R11.2 基线依次应用 VIDC、32 位兼容、Binder、VFS、通知与亮度改动。文件系统 ACL 选项已合入 [最终配置](../kernel/board/12l.config)。FB1 使用独立的 [Recovery 配置](../recovery/config)。旧分支的 `*.sha256` 是当时产物的记录。

[Android 源码清单](../android/all-source-commits.xml) 固定 1,077 个上游项目，保留 Repo 的链接与复制规则。仓库保存本项目的适配源码与修改后的文本文件，不重复存放整棵上游 Android 树。[基础差异](../android/patches/base-text.diff) 仅展示 53 个既有文本文件的修改。新增文件、二进制输入及完整前后哈希以 [source-index.json](../android/source-index.json) 为准。

## 历史版本和实验

| 位置 | 用途 |
| --- | --- |
| [legacy/c4.3](../legacy/c4.3) | 原交付版的启动包脚本、SystemUI 构建脚本和两份旧版电脑工具。新入口改用已校验的 FB1 归档，固定 DEX 数据排列顺序 |
| [legacy/c4.2](../legacy/c4.2) | C4.2 对应的打包、复现与检查脚本。和 C4.3 完全相同的文件共用一份 |
| [legacy/r11.2](../legacy/r11.2) | 早期 Android 11、Recovery 和安装器代码，附 [23 项系统改动](../legacy/r11.2/system-edits.json) |
| [legacy/prototypes](../legacy/prototypes) · [legacy/research](../legacy/research) | 早期设备验证、内存和媒体实验、窗口程序的历史改动 |
| [legacy/camera](../legacy/camera) | 早期相机队列与图像处理测试。见 [还原和运行](testing.md#早期相机驱动测试) |
| [research/Camera-HD1](../research/Camera-HD1/README.md) | C4.4 后摄修复，含 HAL1 句柄适配、预览尺寸、原生测试、独立相机工具、封装脚本、九段实拍统计和整包安装记录 |
| [legacy/hw1](../legacy/hw1) | 11 代精简版及 VIDC 硬解版，保留完整安装和恢复逻辑 |
| [tools/ctc11b](../tools/ctc11b) · [tools/ctc11lite](../tools/ctc11lite) · [tools/ctc115](../tools/ctc115) | 旧版构建、测试和启动镜像切换工具 |
| [research/Android12L](../research/Android12L) · [research/Android12L-Isolated](../research/Android12L-Isolated) | 早期 12L 基线和隔离试机研究 |
| [research/Boot64-R11](../research/Boot64-R11) · [research/Native64-Rev11](../research/Native64-Rev11) | 启动交接能力查询和 ARM64 兼容性实验 |
| [research/Android13-A53](../research/Android13-A53) · [tools/next/series13](../tools/next/series13) | 桌面实验环境，不能作为这台手机的升级包 |
| [sources](../sources) · [licenses](../licenses) | 早期设备树参考、版本标识和第三方许可 |

早期测试驱动保留了原来的目录约定。部分历史真机脚本会写入设备或重启，使用前请检查其目标和前提。原来硬编码单台 USB 序列号的脚本已改为显式读取 `CTC_ADB_SERIAL`，未指定时会退出。旧桌面环境的专用路径改由 `CTC_LEGACY_LAB`、`CTC_LAB13_OUTPUT` 和 `CTC_WSL_SETTINGS` 提供。正常的源码核对与离线构建无需设置这些变量。

### 还原早期内核分支

这三个目录是早期移植的对照版本。分支名跟随当时使用的 LineageOS 源码，和当前 12L 的构建分开。归档文件名和 SHA-256 见 [上游清单](../sources/upstream-archives.json)。[还原清单](../legacy/kernels/trees.json) 另外记录了每棵源码树的文件数与校验值，包含实验脚本创建的准备标记和源文件副本。

| 目录 | 上游提交 | 归档 | 已还原条目 |
| --- | --- | --- | --- |
| `kernel14` | [fortunaltectc-dev · e65e33d](https://github.com/fortunaltectc-dev/android_kernel_samsung_msm8916/commit/e65e33de170a12e022c4bdc50d2e3e7281d7f118) | `msm8916-ctc14.tar.gz` | 49,418 |
| `kernel17` | [Galaxy-MSM8916 · 2c1ef8b](https://github.com/Galaxy-MSM8916/android_kernel_samsung_msm8916/commit/2c1ef8b1a50c7a67403a786b9056d3cd60bb5c7d) | `msm8916-17.1.tar.gz` | 50,360 |
| `kernel18` | [Gabboxl · 01ac00c](https://github.com/Gabboxl/android_kernel_samsung_msm8916/commit/01ac00cf92d6b93124bf130c00d3dafc2a091513) | `msm8916-18.1.tar.gz` | 50,079 |

准备上述归档并放在 `$INPUTS`，在 Linux 下使用 Python 3.11+、GNU tar、sed 和 Git。下面的命令在临时目录还原并核对源码，不编译内核，也不连接手机。

```bash
for branch in kernel14 kernel17 kernel18; do
  python3 scripts/restore_legacy_kernel.py "$branch" "$INPUTS" || break
done
```

只需要其中一棵时，可以只准备对应归档。加上新的输出目录可保留还原的源码，可运行 `python3 scripts/restore_legacy_kernel.py kernel18 "$INPUTS" "$HOME/ctc-kernel18"`。

- `kernel14` 使用 [对照分支补丁](../legacy/kernels/ctc14.patch)，涉及 5 个文件。
- `kernel17` 与归档内容一致。
- `kernel18` 相对归档修改 13 个文件，另增 17 个文件。还原时按照 [原顺序](../tools/build-kernel.sh) 应用设备补丁和 [移植脚本](../tools/port_kernel.py)。原实验目录的默认调频策略和脚本最后版本有两行差别，另用 [历史配置补丁](../legacy/kernels/18-interactive.patch) 恢复。

以上代码仅用于历史对照。构建 C4.3 和 C4.4 的共用内核时，应使用 [Rev11 构建流程](build.md#重建内核)。

### 还原 ARM64 实验源码

`Native64-Rev11` 和 R11.2 使用同一份内核基线。历史归档排除了空的准备标记文件，剩下 46,328 个条目。无需另存一整套内核。按 [编译说明](build.md#重建内核) 准备 `$STOCK` 后，在 Linux 中使用一个新目录。

```bash
python3 scripts/restore_arm64.py "$STOCK" "$HOME/ctc-rev11-arm64-source"
```

[还原脚本](../scripts/restore_arm64.py) 先核对基线，再应用 [实验补丁](../research/Native64-Rev11/Kernel/rev11-arm64.patch)，对照 [原清单](../research/Native64-Rev11/Kernel/source.json) 验证 74 处文件修改、25 个新文件及整棵树的校验值。对应配置保存在 [rev11.config](../research/Native64-Rev11/Kernel/rev11.config)。该命令只生成源码目录，未解决三星引导固件的 64 位交接问题。

### 还原交付时的文件名

历史发布目录中同一源文件可能出现多次。[目录映射](../manifests/layouts.json) 记录 1,054 个路径，共用 788 份内容。部分历史批处理在仓库中以后缀 `.cmd.in` 保存，导出时还原原名。导出只写入新的本地目录，不运行其中的代码。

```bash
python scripts/export_sources.py c4.3 ../sources-c43
python scripts/export_sources.py c4.2 ../sources-c42
python scripts/export_sources.py fb1 ../sources-fb1
python scripts/export_sources.py hw1 ../sources-hw1
python scripts/export_sources.py lab ../sources-lab
python scripts/export_sources.py a53 ../sources-a53
```

`lab` 对应设备实验集，`a53` 对应独立的 Android 13 桌面实验目录。后者保留了框架兼容性矩阵、虚拟内核配置、窗口程序和上游许可。可由单元测试读取其 [286 项配置要求](../research/Android13-A53/Source/requirements.json) 做核对。这些配置只适用于虚拟环境。

这里恢复的是对应交付目录内的代码、配置、公开证书及部分许可文件。历史脚本可能依赖当时的镜像、目录和编译器。部分原厂配置、Recovery 输入、工具与上游压缩包的文件名、大小和 SHA-256 见 [实验依赖清单](../manifests/research-inputs.json)。完整发布 ZIP、厂商二进制、临时构建、日志和手机个人数据都不随导出生成。维护当前版本请使用仓库根目录的 [构建流程](build.md)。


### 对照早期实验改动

[四组补丁](../legacy/research/revisions) 保存了早期窗口、媒体、图形和运行环境实验中的源码差异。[索引](../legacy/research/revisions/index.json) 记录每个基准文件、改动前后校验值及相同内容在不同阶段使用的名字。共 82 个路径，包含 55 份不同的源码。其中 56 个路径来自 16 个早期实验目录，另外 26 个来自 Linux 实验目录，保留了 `lab/` 前缀。这里只收录有变化的文件，不能独立作为可运行的系统。

已安装 Git 时可以导出这些文件。脚本在临时目录应用补丁并检查输出，不会修改本仓库，也不执行历史代码。

```bash
python scripts/export_sources.py revisions ../sources-revisions
```
