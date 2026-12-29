# 本机复现媒体实验

## 离线复核

在 Media-Compat 目录执行。仅用 Python 3.11 或更高版本的标准库，不依赖 ADB、网络、管理员权限或虚拟系统。

```powershell
python -IB -X utf8 verify_media.py
python -IB -X utf8 Window/viewer.py --check Evidence/Desktop/maximum.png
python -IB -X utf8 Window/check_ui.py --gui Evidence/Desktop/maximum.png Evidence/Desktop/candidate.png Evidence/Desktop/committed.png
```

第二条、第三条需要 Windows 的 Tk。它们在隐藏窗口里检查 PNG 显示、六种倍率和指针坐标转换。测试结束时自行退出。校验清单适合排查损坏、错版和缺件，不能证明文件的发布者身份。

## 重跑 Android

从 WSL 在 Media-Compat 目录执行，每次使用全新的本机 Linux 输出目录。脚本只支持这台工作站保存的开发树及工具链，不能从 Windows 命令行原生启动 ARM 系统。一次运行可能要十几分钟，需数 GiB 可用临时空间。

```bash
python3 -IBu replay_media.py r-minimal "$HOME/verify-r-minimal"
python3 -IBu replay_media.py s32 "$HOME/verify-s32-video"
python3 -IBu replay_media.py s64 "$HOME/verify-s64-video"
```

- r-baseline、r-normal、r-opus、r-minimal 是 Android 11 不同配置的复测。复用 g5309w/build/r114 的系统镜像、虚拟 ARM32 内核和通用虚拟硬件适配文件。虚拟机使用空白数据盘，没有用户分区内容。基线和完全开放通用组件两组中包含预期的失败。
- s32-csd 用旧测试 APK 检查组合和拆分的 Opus 初始化数据。s32 使用新测试 APK 加入视频与双声道测试。复用 lab/ctc12r2/guest03 与 ion02 内核。
- s64 用全新的可丢弃副本，从 lab/display64/r3-04/demo 开始，合入四个匹配的系统库，再分别启动两种位宽的测试进程。它使用为媒体测试准备的虚拟内核、控制脚本和临时测试 APK。桌面可交互副本不含这些自动测试流程。报告中的第二次冷启动采用 QEMU 的单线程指令计时模式，默认复测采用多线程模式。模拟时间不能用于衡量真机性能。

测试脚本依赖原有的 g5309w/lab/sysroot 工具、QEMU 固件、已校验实验镜像和 e2fsprogs。入口拒绝已存在的输出目录。首次构建时应保留宿主与 WSL 各自的磁盘余量。出现配置或校验不匹配，请停止该份副本的测试，不要把测试文件写到手机上。

## 复建图形和服务库

使用 WSL 普通用户在 Media-Compat 执行，依赖现有的 Android 12L 源码、Clang 工具链、已编译对象和响应文件。命令行规则取自该产品的 Kati 与 Soong 构建图，脚本会确认摘要。编译输出写入独立目录。生成器会为输入创建临时符号链接，并为编译器的输出及依赖文件创建独立位置。

```bash
export LAB="$HOME/g5309w/lab"
export PYTHONPATH="$PWD/Source"
export PATH="$LAB/sysroot/usr/bin:$LAB/../cross/usr/bin:$PATH"
export LD_LIBRARY_PATH="$LAB/../cross/usr/lib/x86_64-linux-gnu:$LAB/sysroot/usr/lib/x86_64-linux-gnu"
o="$HOME/ctc-graphics-verify"
mkdir "$o"
python3 -IB Source/yuv_lab/rebuild.py "$LAB" Source/Rules/gralloc "$o/baseline" base
python3 -IB Source/yuv_lab/rebuild.py "$LAB" Source/Rules/gralloc "$o/graphics" yuv
python3 -IB Source/yuv_lab/build_hidl.py "$LAB" Source/Rules/hidl "$o/hidl-baseline" base
python3 -IB Source/yuv_lab/build_hidl.py "$LAB" Source/Rules/hidl "$o/hidl" strict
python3 -IB Source/yuv_lab/layout_test.py "$LAB" "$o/graphics/src" "$o/layout"
python3 -B Source/yuv_lab/build_guest.py "$LAB/display64/r3-04/demo" "$o/graphics" "$o/desktop" "$o/hidl"
cmp "$o/desktop/yuv.delta" Window/yuv.delta
cmp "$o/desktop/demo/guest.json" Window/guest.json
```

原始系统使用 Android 12L 的 libhidlbase。复建只改动标准产品选项对应的编译宏 ENFORCE_VINTF_MANIFEST，重编 ServiceManagement.cpp 再重链接系统的 32 位和 64 位库。没有改动 HIDL 源码、编解码器超时设置或 APEX。启用严格检查依赖本虚拟产品特有的设备和框架清单，不宜直接套到真机的旧版 HAL。

## 代码出处与边界

Android 平台来源包括 [硬件接口清单](https://source.android.com/docs/core/architecture/vintf/objects)、[HIDL 源文件](https://raw.githubusercontent.com/LineageOS/android_system_libhidl/lineage-19.1/transport/ServiceManagement.cpp)、[Android 11 Codec2](https://raw.githubusercontent.com/LineageOS/android_frameworks_av/lineage-18.1/media/codec2/sfplugin/Codec2InfoBuilder.cpp)、[Android 12L Codec2](https://raw.githubusercontent.com/LineageOS/android_frameworks_av/lineage-19.1/media/codec2/sfplugin/Codec2InfoBuilder.cpp)、[XML 解析](https://raw.githubusercontent.com/LineageOS/android_frameworks_av/lineage-18.1/media/libstagefright/xmlparser/MediaCodecsXmlParser.cpp)和 [CCodec](https://raw.githubusercontent.com/LineageOS/android_frameworks_av/lineage-19.1/media/codec2/sfplugin/CCodec.cpp)。适用授权见各源码头、[Android 平台授权](Apache-2.0)与 [Linux 内核授权](COPYING)。

gralloc 目录是这份虚拟机实际使用的图形适配源码，yuv_lab 目录包含增量改动和双位宽测试。libhidl 保留对应的原始源码和编译配置。phone_probe、dual_probe 与 media_lab 保存实验代码。测试程序的 Windows 构建脚本沿用原开发树相对位置 tools/next 和 work/sdk。两个测试 APK 包含同一份本地合成运动视频，构建时使用临时签名，不保存私钥，重签后完整 APK 的摘要会改变。重跑脚本只接受这里已经核实的测试件。

本实验未接触语音通话、私有图片、账号或摄像头，不播放音乐，也不读取麦克风。手机上的实测记录与电脑的验证范围请分别查看。

