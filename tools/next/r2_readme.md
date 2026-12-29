# SM-G5309W Rev11 · Android 12L ARM32 R2

**仅供电脑离线实验。请勿把这里的 boot、系统镜像或虚拟内核写进手机。** 这份归档没有 TWRP 安装器。手机的日用版本保留 Android 11 HW1 和 Magisk。

## 系统和板级内核

基线为同目录旧版 Android12L 的 ARM32 实验归档，完整包 SHA-256 为 `fddedc6a5821a55253af78ce65ae4a5d34c399758c3d9e7c93ca71021adaa499`。本版沿用 Android 12L API 32 的 32 位运行环境。主镜像 1,468,006,400 字节，结束时文件系统空闲约 218.78 MiB。这里的空闲量属于系统分区，不能直接算进用户数据空间。

* 去除主题选择器、动态壁纸选择器和启动时已被跳过的重复网络权限包。保留与 InProcessNetworkStack 匹配的平台签名权限包。Gallery2 继续处理静态壁纸。系统、电话、短信、双卡组件、相机、WebView、蓝牙和拉丁键盘等 93 个既有 APK 逐一核对原摘要。
* 这块板没有提供 Lineage 可选的充电策略接口。撤下不适用的可选功能声明，避免开机时对空接口调用。系统自带的 Health 服务文件、设备清单及电池接口仍然保留。
* 加入 F-Droid 小企鹅输入法 0.1.3-0-g048f581c，版本码 111，ARMv7 原包和 24 个配套库。以普通预装应用提供，保留原签名。实验启动脚本仅在虚拟分区切换输入法。真实系统盘没有这些脚本。原始 APK、源码和元数据位于 Fcitx5。
* board/boot.img 使用 Rev11 手机的 3.10.28 系列板级内核。沿用上一版 Android 12L ramdisk、fstab、QCDT、命令行和尾标。加上高通视频控制修复、无线接口参数类型、声卡依赖、系统节点输出长度、电源计数项范围及 32 位 Binder 指针转换调整。内核配置逐字节相同。kernel-r2/warnings.txt 记录 8 条剩余编译告警，涉及编译辅助程序、Kconfig、ARM 回溯和未使用的触控函数。
* demo/zImage 属于 QEMU 设备。虚拟机运行时从只读的 demo/system.ext4 加上 demo/virtual.delta 生成临时副本。实际验证涵盖全新数据分区开机、桌面服务、虚拟显示密度、系统时钟图标、ARMv7 本地库、触屏拼音和计算应用。模拟硬件没有此机的相机、基带、触摸控制器或 Adreno，因此不代表这些硬件在 12L 可用。板级 boot 也没有在手机上开机。
* verification 记录 135 个本地入口的依赖检查、17 项服务检查、WebView 核验、内核复建和虚拟运行。separate-vm.json 单独记录同源的通用 64 位测试内核运行这套 32 位用户空间的结果。12 个动态库加载和 7 个服务程序的链接检查通过，不代表这些服务已驱动真实外设。32 位用户空间不能安装仅支持 arm64-v8a 的应用。

## 在电脑复测

先核对归档整体 SHA-256，再在空目录内解压。可在 Windows 或 Linux 用附带的 verify_r2.py 离线读取归档。校验器不会安装程序、连接 ADB 或执行归档成员。SHA-256 用于检测内容变化，无法单独证明发布者身份。

在 Linux x86-64 安装 Python 3.11 或更高版本、QEMU ARM 系统模拟器、e2fsprogs。保留至少 6 GiB 空闲空间。进入解压目录，使用普通用户运行。请为每次运行使用新的输出目录。

```sh
sha256sum -c SHA256SUMS
python3 -IB demo/run_android_lab.py checked-copy --prepare-only
python3 -IB demo/run_android_lab.py new-run --apps --ui-cycle --ime --weichi --limit 4800
```

虚拟机为四核、1 GiB、540 × 960，使用临时数据和缓存盘，没有网络、主机 USB 直通或真实手机连接。软件模拟启动可能需要十几到几十分钟。查看 new-run/checked.json、identity.txt、console.log 和各 PNG。系统保留原有的 debug.stagefright.ccodec=0，另行对照的临时设置没有写入本归档。

## 从旧版复建

baseline/sources 包含 Android 基线提交、源码修改、LFS 列表和复建工具。baseline/kernel 中含原始内核源码归档、虚拟机内核和旧版补丁。kernel-r2 下提供完整的四组板级变更。抽取的独立板级编译脚本基于旧版脚本生成，直接应用 R2 补丁。其余 Python 逻辑和应用源代码放在 tools 目录。测试应用的私人签名材料未打包，重新签名会改变应用摘要。

以下内核编译使用 Android ARM GCC 4.9.x 工具链和常规内核构建依赖，需允许普通用户创建隔离的构建命名空间。路径不要包含逗号。用实际工具链目录替换 /path/to/toolchain。

```sh
JOBS=6 python3 -IB kernel-r2/rebuild_r2.py baseline/kernel/SM-G5309W-R11.2-source.tar.gz /path/to/toolchain kernel-r2 checked-board.json
```

以下脚本另需旧版 ARM32 实验包的解压目录及约 7 GiB 空间。会核对旧版的三份输入、重新生成系统盘和虚拟差分、按原始头格式构造板级 boot，然后逐一比较摘要。不会改动旧版文件或物理设备。已使用 e2fsprogs 1.47.0 验证。

```sh
python3 -IB replay_r2_images.py /path/to/Android12L-R1 rebuilt
```

可查阅[小企鹅原始发行页](https://f-droid.org/zh_Hans/packages/org.fcitx.fcitx5.android/)、[Android 网络服务源码](https://android.googlesource.com/platform/packages/modules/NetworkStack/+/adfbdeedd0072d9a544d079faecc9f65de3d219d/Android.bp)和[Android CPU 架构说明](https://developer.android.com/ndk/guides/abis)。
