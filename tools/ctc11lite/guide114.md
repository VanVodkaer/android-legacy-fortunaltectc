# 三星 SM-G5309W · 轻量中文版

这台手机已装好 **R11.4 Lite**。中文输入、系统相机和 Magisk 都保留在手机上，日常使用无需再刷。

> 仅限电信版 SM-G5309W、Rev11 主板、G5309WKEU1AOI1 启动固件。基于非官方 LineageOS 18.1，Android 11，API 30，ARMv7。其他型号即使也用骁龙 410，仍不能混刷。

## 中文输入

直接点键盘输入 `nihao`，按空格可选中“你好”。这台手机延用了原来的输入法选择。若清空数据后只有英文键盘，请打开「小企鹅输入法」，按引导启用、选择小企鹅并添加「拼音」。也可在设置的「系统 → 语言和输入法 → 屏幕键盘」里管理键盘。

- 使用 [F-Droid 小企鹅输入法](https://f-droid.org/zh_Hans/packages/org.fcitx.fcitx5.android/) 的 0.1.3 版，版本号 111，适配 `armeabi-v7a`。内含简体中文词库、拼音引擎和 24 个 ARM32 动态库，不需要下载词库才能拼音打字。
- ROM 保存的是签名完整的 APK，路径为 `/system/product/app/Fcitx5/Fcitx5.apk`。原有的 F-Droid 同版应用仍由 Android 当作系统应用的更新使用，两份 APK 哈希一致。没有删除原应用、学习记录或个人词库，也没有把你的词库写进系统包。
- 保留原生 LatinIME 作为备用。未自动修改其他设备或其他用户的输入法偏好。

## 哪些内容做了精简

从原有 102 个预装应用中移除 8 个，加上小企鹅后为 95 个。按镜像内独立 APK 目录统计，和 Android 包管理器列出的含框架、资源覆盖层的总数量口径不同。

| 调整 | 内容 |
| --- | --- |
| 移除 | 相机精简版 Camera Go、FM 电台、系统跟踪应用、安卓彩蛋、互动屏保、照片屏保、附加壁纸、缺少适配更新源的 OTA 客户端 |
| 保留 | Snap 系统相机、相册、电话、短信、联系人、紧急呼叫、设置、桌面、文件、下载、WebView、浏览器、原生输入法、备份还原、日历、音乐、录音机、网络与定位服务 |
| 体积 | 精简先释放约 47.58 MiB 系统分区空间。小企鹅、词库和独立原生库占约 48.79 MiB。最终系统分区空闲约 266.88 MiB，比 R11.2 少 1.21 MiB。 |
| 刷机包 | 整包 576,412,935 字节，约 549.71 MiB，比 R11.2 大 13.84 MiB。原有系统分区大小没改，系统分区空闲不能加到用户存储里。整包可保存在电脑，平时无需放在手机上。 |

## 真机验证

| 项目 | 结果 |
| --- | --- |
| 安装 | 独立读回全部 1,468,006,400 字节的系统分区，和包内镜像一致。启动分区已匹配，安装器跳过写入。保留原数据、应用和设置。 |
| 启动与屏幕 | 从 TWRP 普通重启约 58 秒后进入 Android。显示服务正常，未发现先前的显示内存或背光指令报错。曾出现开机自动进入 Recovery，冷启动的触发条件尚未确认。 |
| 输入 | 系统已识别小企鹅和 LatinIME。保留小企鹅为默认，实机点按软键盘的拼音和空格键，测试框收到“你好”。临时测试软件已移除。 |
| 相机 | 默认相机为 Snap。前后摄在 640×480 与 1920×1080 下都收到了图像数据和显示更新。前摄约 30 帧/秒，后摄约 16.6 帧/秒。后摄测试画面很暗，尚未确认正常光照下的画质、对焦和录像。只记录帧数与亮度统计。 |
| 联网与时间 | 小米为主、华为为备用的 HTTP 和 HTTPS 地址保留。手机使用电脑的 USB 联网通道分别测得 204，HTTPS 证书校验通过。复测时已保存的 Wi-Fi 未出现在扫描结果中，未能复测手机自身的 Wi-Fi 自动判定及 NTP 取时。使用 `ntp.aliyun.com`，时区 `Asia/Shanghai`。断电后的硬件时钟曾出现 1972 年，离线冷启动后请留意日期。 |
| 权限 | Magisk 31.1 和 MagiskSU 已装好，ADB 保留认证及普通 shell 身份。未改变已有授权。蓝牙搜索与配对、蜂窝通话、卫星定位尚未验收。 |

## 文件与恢复

- [Android 11 整包](Packages/SM-G5309W-R11.4-Lite-Android11-LineageOS18.1-Magisk311.zip) 包含 system 与带 Magisk 的 boot。完整 SHA-256 为 `77bad748bad3bc4d503186e32bd7111893b5b9316507be328e9d084d5449e945`。
- [只读检查包](Packages/SM-G5309W-R11-01-CHECK-ONLY.zip) 只做机型、主板、分区和电量等前置检查，不安装系统。检查失败时停止操作。
- [去掉启动镜像中的 Magisk](Packages/SM-G5309W-R11.2-BOOT-ONLY-NoRoot.zip) 与 [恢复 Magisk](Packages/SM-G5309W-R11.2-BOOT-ONLY-Magisk311.zip) 都只用于本机 R11 系列。沿用 R11.2 文件名，因为启动镜像字节完全相同。单刷 boot 不会主动卸载管理应用。
- [Magisk 管理器](Apps/Magisk-v31.1.apk) 和 [三星 USB 驱动](PC/Samsung_USB_Driver.exe) 已留在电脑。正常使用不用重复安装。官方说明见 [Magisk 31.1](https://github.com/topjohnwu/Magisk/releases/tag/v31.1) 和 [KernelSU 的适配条件](https://github.com/tiann/KernelSU#compatibility)。
- [校验清单](SHA256SUMS.txt) 覆盖此目录的交付文件。可在该目录运行 `python -I -B verify.py` 做离线校验，也可在 PowerShell 使用 `Get-FileHash` 核对单个文件。
- [升级与试机记录](Verification/installation.json)、[相机统计](Verification/preview.json)、[中文输入](Verification/keyboard.json)、[精简清单](Verification/system.json)、[制作说明](Source/制作说明.md) 均可离线查看。

重复安装会覆盖 system，boot 不同也会被替换。只有确需恢复时，才将整包和检查包复制到手机并核对哈希。保持电量充足、供电稳定，在本机配套的中文 TWRP 内先运行检查包，再安装整包。看到 `PASS  System and Boot verified. Data untouched.` 后才重启系统。从本机已验证的 11.3 过渡版升级无需双清。其他系统的直接升级没有验证。

若只见 Logo 后黑屏，请先查看电脑的 `adb devices`。显示 `recovery` 代表恢复环境仍在运行。确认没有安装、写入、备份或还原任务后，优先选 TWRP 里的「重启 → 系统」，或用 [USB 正常重启工具](PC/USB正常重启.cmd) 发出一次普通重启。不要连按电源键、随意清空分区或反复重刷。

## 使用边界

当前系统只能直接安装 ARM32 或带 ARM32 的通用应用。CPU 支持 AArch64，但本包的 Android 和内核仍为 32 位。64 位软件模拟、Android 12L 和显示修复版 Recovery 均独立验证，不会由此 ZIP 写入。

这是旧机实验系统。安全补丁为 2021-12-05，采用测试密钥，SELinux 为 Permissive，数据分区未加密。建议用于离线测试或备用，避免登录重要账户、支付或保存敏感信息。有需要时只向可信应用授予 Root，用完后在 Magisk 里撤销。

