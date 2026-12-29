# 哪个版本适合这台手机

真机当前运行 32 位 Android 11，支持 **armeabi-v7a** 和旧版 armeabi。挑下载文件时，优先选 **armeabi-v7a**。如果只有 universal，先用这里的工具确认它包含 32 位 ARM 库。只有 arm64-v8a 的应用，当前手机系统不能直接运行。

## 在电脑上检查

双击本目录里的 **launch.cmd**，点击“选择安装包”。也可以把一个 APK 拖到 launch.cmd 上。文件选择框支持 Ctrl 多选，用来一起核对同一版本的主包与分包。工具不连接 ADB，也不要求手机在线。

- 第一行是真机结论。下面三行仅展示电脑实验环境能接受的 API 级别和应用架构。显示“匹配”仅说明通过初筛。最后一行用于 Android 13 虚拟机的 API 33 和双架构比较，不会把所选文件装进虚拟机。
- Android 11 的 API 是 30。看 **最低 API**，应小于或等于 30。目标 API 可以更高。例如小企鹅 111 面向 API 36，最低仅要求 23，已在这台手机上试过中文输入。
- 若有两个版本，通过检查后优先选择适合当前处理器的单架构包。这样通常能缩小下载文件，但实际安装占用还取决于系统如何存储和提取原生库。
- “未见架构限制”表示没有在标准目录发现 .so。应用仍可能下载代码、使用特殊设备功能或依赖其他服务。
- “需核对安装包”常见于缺少主包、主包要求分包、不同版本混用，或原生库目录与 ELF 头不一致。请从开发者的同一次发布中选择完整配套文件。

## 本地样本的结果

| 文件 | 最低 API | 原生库目录 | 真机初筛 |
|---|---:|---|---|
@@TABLE@@

位尺的 ARMv7 版本机可直接运行。Lab32 是仅为特定演示制作的实验版，速度慢且占用更大。小企鹅 111 和 112 的版本号接近，两者在本机的适用情况却不同。

## 能检查哪些信息

工具读取二进制 AndroidManifest.xml、标准 lib 目录和原生库头，不加载库，不发起网络请求。支持 APK 以及以普通 ZIP 封装的 APKS、XAPK、APKM。后一类按分包并集显示支持的架构。遇到多个安装方案、特殊封装、密度或功能分包时，不能据此确认最终安装组合。容器中的 APK 依次读入内存，较大文件使用系统临时目录，关闭后自动清理。

不读取 AAB，不核实签名有效性、来源、授权、所需硬件、图形能力、剩余内存、系统服务依赖或安全性。部分 APK 使用动态代码、运行时下载和非标准库目录。**结果不能保证能安装、启动或流畅运行。**

使用 Python 3.11 或更高版本，图形界面依赖随标准 Windows 版 Python 安装的 Tk。在本目录运行命令可获得文本或 JSON，末尾可跟同一个应用的多个分包路径。

```
python -IB -X utf8 inspect_apk.py --text "../Mobile64/APK/WeichiARMv7.apk"
python -IB -X utf8 inspect_apk.py --json "../Mobile64/APK/Weichi64.apk"
python -IB -X utf8 self_test.py
```

## 校验依据

24 个结构样例覆盖两种清单字符串编码、32/64 位 ARM、不同最低版本、主包与分包组合等。另用 Android SDK 里的 aapt 对照 8 份本地 APK 的包名、最低 API、目标 API 和库目录。自检只复查当前仍然存在的本地样本。

[本地对照记录](Evidence/aapt.json) · [文件校验值](SHA256SUMS.txt) · [Android 官方 ABI 说明](https://developer.android.com/ndk/guides/abis) · [Android 系统版本声明](https://developer.android.com/guide/topics/manifest/uses-sdk-element)

