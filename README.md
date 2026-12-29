# android-legacy-fortunaltectc

> 给三星 Galaxy Grand Prime（SM-G5309W）适配的 Android 12L，基于 LineageOS 19.1。

想让这台老三星还能连上 Wi-Fi、打中文、装几个常用的 App，就有了这个项目。这里整理了从 Android 11 到 12L 的设备适配、内核、中文 TWRP 和刷机包制作工具。

[安装与回退](docs/install.md) · [编译与校验](docs/build.md) · [真机测试](docs/testing.md) · [源码导航](docs/source-map.md)

如果你也在折腾这台手机，欢迎点个 Star ⭐

## 📱 功能特性

- **精简系统**　保留 Trebuchet Go、系统相机和基础组件，移除简易相机和 FM 收音机。
- **内存优化**　设置、搜索、小企鹅和桌面的绘图窗口全部收起一段时间后，会释放各自闲置的图形资源。短时间切回会取消回收。
- **后摄录像**　HD1 修复了 Camera1 直录时的媒体服务崩溃，后摄可选 720p 和 1080p。Camera2 仍未列出 1920×1080。
- **中文输入**　内置小企鹅输入法，默认隐藏桌面和应用列表图标，可从「设置 → 系统 → 语言和输入法 → 屏幕键盘」打开。
- **网络适配**　修复部分 Wi-Fi 已连接却打不开网页的问题。联网检测使用小米，备用地址使用华为，默认上海时区、阿里授时。
- **系统证书**　更新为 AOSP 的 120 张系统根证书，保留用户证书。
- **Root**　完整包内置 Magisk 31.1，另有匹配同版系统的无 Root 启动包。

## ⚙️ 支持情况

| 项目 | 当前版本 |
| --- | --- |
| 机型 | SM-G5309W · `fortunaltectc` · Rev11 |
| 引导版本 | `G5309WKEU1AOI1` |
| 系统 | Android 12L · API 32 · C4.4-HD1 Lite |
| 内核 | Linux 3.10.28-g5309w-r · ARM 32 位 |
| Recovery | 中文 TWRP 3.7.0 FB1 |

**只在上表这一种硬件组合上验证过。** 其他 G530 机型请勿混刷。安装应用时请选择 `armeabi-v7a` 或支持它的通用包，纯 `arm64-v8a` 应用无法运行。

C4.4 已在真机上验证更新开机、普通重启、Wi-Fi 自动联网、桌面和拼音输入。相机、蓝牙和音视频的测试范围见 [实机记录](docs/testing.md)。

[后摄高清录像版 HD1](research/Camera-HD1/README.md) 已从 C4.4 保留数据安装，首次启动和普通重启均通过。[分区回读和相机库核对结果](research/Camera-HD1/verification/install-hd1.json)与交付镜像一致。之前临时加载同一对库时，后摄 720p 和 1080p 无声短测均约 29.99 帧/秒。安装后未重新录像，长时间录制仍待验证。

这台手机有 1 GiB 内存，系统可管理约 881 MiB。用过设置搜索和小企鹅后回到桌面，三个应用可回收约 **14.6 MiB** 图形内存。回收后再打开设置，这台手机多用了约 0.2 秒。具体场景、开关与限制见 [内存实测](docs/memory.md)。

## 📦 快速开始

1. 获取源码，准备 Python 3.11 或更高版本。Linux 下若只有 `python3`，请用它代替下文的 `python`。

   ```bash
   git clone https://github.com/VanVodkaer/android-legacy-fortunaltectc.git
   cd android-legacy-fortunaltectc
   ```

2. 在仓库根目录核对源码，无需连接手机。

   ```bash
   python scripts/verify.py --snapshot
   ```

3. 检查 ZIP 和包内各文件。下方两条命令分别对应 HD1 后摄修复版和 C4.4 基础版，按手头的版本选一条。校验 C4.3 时换成对应的文件名。

   ```bash
   python scripts/verify.py --rom "SM-G5309W-Rev11-Android12L-ARM32-C4.4-HD1-Lite-Magisk311.zip"
   python scripts/verify.py --rom "SM-G5309W-Rev11-Android12L-ARM32-C4.4-Lite-Magisk311.zip"
   ```

仓库只存放源码、补丁和校验信息。重建完整包还需要本地镜像、厂商组件和 Linux 构建环境，详见 [编译说明](docs/build.md)。已有安装包请先看 [安装与回退](docs/install.md)。

## 🛠️ 项目结构

| 目录 | 内容 |
| --- | --- |
| [android](android) | 设备树、系统改动、桌面资源和上游提交清单 |
| [kernel](kernel) | 三星 3.10 内核改动、Rev11 配置和分版本补丁 |
| [recovery](recovery) | 中文 TWRP FB1 的显示修复与测试 |
| [research/Camera-HD1](research/Camera-HD1/README.md) | 后摄录像适配、独立诊断工具和 HD1 封装流程 |
| [manifests](manifests) · [sources](sources) | 构建输入、系统镜像校验值、实机记录与上游来源 |
| [tools](tools) | 驱动适配、镜像处理、打包和真机调试工具 |
| [scripts](scripts) · [tests](tests) | 源码还原、构建、校验和离线测试 |
| [legacy](legacy) · [research](research) | Android 11 历史实现和 ARM64 等实验代码 |

重建系统从 [C4.4 基础包](scripts/build_memory.py) 开始，再按 [HD1 构建步骤](research/Camera-HD1/README.md) 加入相机修复，核对[发布清单](research/Camera-HD1/verification/release-hd1.json)。其他文件和依赖关系见 [源码导航](docs/source-map.md)。实验目录里的镜像制作脚本不适合直接刷机。

## 📄 许可与说明

本项目使用旧内核、厂商驱动和开发测试密钥。系统证书更新不会提高 Android 安全补丁级别，建议只用作测试机。

本项目在 **OpenAI Codex** 的协助下完成。

感谢 LineageOS、AOSP、TWRP、Magisk、小企鹅输入法及相关设备维护者。上游来源和各部分许可见 [NOTICE](NOTICE.md)。
