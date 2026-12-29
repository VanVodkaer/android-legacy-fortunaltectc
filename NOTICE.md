# 上游来源与许可

本项目整理 SM-G5309W 的设备适配和历史构建工具。各部分沿用文件头、SPDX 标记和相应上游的许可。未给整个仓库另行指定统一许可证。缺少明确许可的部分，在对外分发前请核对来源及授权范围。

## Android 与设备

- [Android Open Source Project](https://source.android.com/docs/setup/about/licenses) 和 [LineageOS](https://github.com/LineageOS) 提供系统基础。准确的仓库名与提交见 [Android 清单](android/all-source-commits.xml)。设备公共层还使用了 [Gabboxl 的 msm8916-common](https://github.com/Gabboxl/android_device_samsung_msm8916-common) 和 [gprimelte-common](https://github.com/Gabboxl/android_device_samsung_gprimelte-common)。
- [Linux 基线](https://github.com/alexax66/KitKat_kernel_fortunave3g/tree/7f7e8435a42012fcbe934defe2b914c8944d0fd4) 来自 alexax66 维护的三星 Grand Prime 内核树。Rev11 分支改动、生成配置和补丁在 [kernel](kernel)。见 [Linux COPYING](kernel/COPYING) 与 [GPL 2.0](licenses/GPL-2.0.txt)。部分无线驱动另附自身许可，请保留原文件头。
- [TWRP](https://twrp.me/) 与 [fortuna3g 发布目录](https://dl.twrp.me/fortuna3g/) 是早期移植的参考。FB1 包含本机显示适配，使用已保存的 R11.2 用户空间作为输入。原始其他机型镜像不能直接当作 FB1 使用。中文资源和对应声明见 [sources/twrp-zh](sources/twrp-zh)。
- [lk2nd](https://github.com/msm8916-mainline/lk2nd) 仅用于历史引导研究，见 [来源和提交](research/Boot64-R11/Source/source.json) 与 [许可文件](licenses/Boot64-R11)。虚拟环境相关声明见 [Linux UAPI](licenses/Android12L-ARM32-R3)、[Android 13 虚拟内核](licenses/Android13-A53) 与 [QEMU](licenses/Mobile64/QEMU)。这些实验没有替换 C4.3 的三星底层固件。

## 组件与公开证书

- 完整包使用 [Magisk 31.1](https://github.com/topjohnwu/Magisk/releases/tag/v31.1) 和 [Fcitx5 for Android](https://github.com/fcitx5-android/fcitx5-android)。仓库保留适配和集成代码，未将这两个应用的 APK 作为源码提交。
- 系统信任库来自 [AOSP CA 目录](https://android.googlesource.com/platform/system/ca-certificates/+/b9d89dc5ddd1e24ed687939e8253732534bb84a2/files/) 与 [Conscrypt CA 目录](https://android.googlesource.com/platform/external/conscrypt/+/5cf7a620f867e90ff22a5f0c0ec93cccc655e30d/apex/ca-certificates/files/)，两处 Git 树均为 `551f5b8594cfa8c34a514f62384cc66c19f02c6f`。[roots43](tools/next/ctc_display12/roots43) 保存公开证书，不含私人签名材料或手机用户证书。
- 其他组件声明见 [Apache 2.0](licenses/Apache-2.0.txt)、[ADB NOTICE](licenses/ADB-NOTICE.txt)、[mbed TLS](licenses/mbedTLS.txt) 和 [zlib](licenses/zlib.txt)。历史版本引用的工具链见 [上游归档索引](sources/upstream-archives.json)。

## 分发边界

厂商驱动、固件、设备校准数据、签名密钥、ADB 授权、用户分区和已打包的系统镜像均不在 Git 源码中。文件路径和校验值用于核对已有输入。源码与二进制包的分发条件需要分别核对。

如果准备公开镜像，请先检查实际打包的每个组件、对应源码、许可证和声明文件，特别是厂商二进制的再分发条件。此项目未获三星或上述上游组织的官方认证。
