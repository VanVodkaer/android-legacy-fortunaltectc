# 三星 SM-G5309W · Android 11

**这台手机已安装 R11.2 和简体中文 TWRP 3.7.0，可以直接使用。** 本次保留了应用、已连接的网络及用户数据。重复刷机没有必要。

> 本包只适用于中国电信版 SM-G5309W，板号 Rev11，启动固件 G5309WKEU1AOI1。这是个人使用的非官方 LineageOS 18.1 移植。其他 Grand Prime 即使处理器相同也不能混刷。

## 做过哪些实机测试

| 项目 | 结果 |
| --- | --- |
| 相机 | 修复了驱动拒绝旧版 ISP 指令、后摄预热后没有新画面的问题。前后摄在 640×480 和 1920×1080 下都有预览帧，电源菜单重启后再次打开也有画面更新。 |
| 相机应用 | Camera Go 预览约 14.4 帧/秒，系统相机约 15 帧/秒。测试时后摄很暗。没有拍照、录像或保存画面，尚未验证明亮环境下的画质、对焦与成片。 |
| 开机 | 在 TWRP 检查并清除本次测试产生的无参数恢复请求，普通重启和系统电源菜单重启均进入 Android。没有复测完全断电后的实体按键开机，历史故障的所有诱因仍未确定。 |
| 联网与时钟 | 系统通过小米 HTTP 与 HTTPS 检测并确认 Wi-Fi 可用。两个华为备用地址也分别返回 204。自动校时已取得 NTP 结果，当前为中国标准时间 UTC+8。 |
| Root 权限 | 使用 Magisk 31.1 在本机依次验证了拒绝、授权后获得 UID 0、撤权后再次拒绝。测试应用均已移除。ADB 仍使用普通 shell 身份并要求电脑授权。 |
| 安装范围 | 整包在这台手机的 TWRP 实刷成功，system、boot 单独回读后均与包中镜像一致，原有 Recovery 保持不变。 |

**暂未验证的部分**包括蓝牙搜索与配对、移动网络及通话、卫星定位和长时间负载。相机切流时仍有少量厂商驱动警告。遇到个别应用黑屏时，请先检查摄像头是否被遮挡、权限是否允许，退出占用摄像头的其他应用，再用系统相机前后切换对照。

## 怎么使用这一版

- 安装应用时选 `armeabi-v7a` 或含 ARM32 的通用版本。手机采用骁龙 410，当前内核和 Android 都运行在 32 位，无法运行仅有 `arm64-v8a` 的应用。
- **授权 Root** 时，打开 Magisk，进入「超级用户」，点加号，在列表里勾选要授权的应用。只给可信应用授权，用完后可以在同一页撤销。[Magisk 31 的授权变更](https://github.com/topjohnwu/Magisk/blob/master/docs/changes.md)要求预先选择应用。本机内核为 ARMv7 3.10.28，超出 [KernelSU 官方支持范围](https://github.com/tiann/KernelSU#compatibility)。
- 完整包的启动镜像已集成 Magisk。手机现有的管理器已完成设置。若以后清除了应用数据，可安装目录中的[原版管理器](Apps/Magisk-v31.1.apk)，按官方管理器提示修复运行环境并等待它正常重启。不要另外叠刷 Root 包。
- 系统默认时区为 `Asia/Shanghai`。联网检测优先使用 `connect.rom.miui.com`，备用为 `connectivitycheck.platform.hicloud.com`，路径均为 `/generate_204`。[阿里云 NTP](https://help.aliyun.com/zh/ecs/user-guide/alibaba-cloud-ntp-server/) 地址为 `ntp.aliyun.com`。时区与校时分开设置，首启脚本只补空缺的联网和校时地址，保留已有选择。空数据场景做了模拟验证。
- **建议只作测试机使用。** 安全补丁日期为 2021-12-05，使用测试密钥，数据分区未加密，[SELinux 宽容模式](https://source.android.com/docs/security/features/selinux?hl=zh-cn)下不会拦截策略拒绝的访问。避免放入支付、主账号、验证码和敏感数据。调试及恢复环境只连接可信电脑。

## 需要重装时

1. 确认手机和板号完全匹配，保留重要文件并充足电。推荐直接用内部存储 `Download/G5309W-R11.2/` 里已核验的文件，避免松动的线缆中断传输。电脑上核对 [SHA-256 清单](SHA256SUMS.txt) 后再复制。
2. 在本机专用 TWRP 的「安装」中，先选[只读检查包](Packages/SM-G5309W-R11-01-CHECK-ONLY.zip)。只有结果包含 `PASS  Read-only check` 才继续。检查失败请停下，保留日志。
3. 回到「安装」，只选择[完整系统包](Packages/SM-G5309W-R11.2-Android11-LineageOS18.1-Magisk311.zip)。它只写 system 和 boot，本次已在 Android 11 上验证保留数据重装。不要手动格式化、清除数据或重新分区。没有验证从原厂 Android 4.4 直接保留数据升级。
4. 等待 `PASS  System and Boot verified`，然后选择「重启」里的「系统」。只要仍有写入或校验进度，就不要断电、拔线或强制重启。若失败，留在 TWRP，保存日志，切勿反复重启。这些本地 ZIP 没有官方 OTA 整包签名。
5. 如果空闲时又自动进入 TWRP，先确认音量上键、Home 键和手机壳未卡住，再选择重启到系统。若仍反复出现，不要修改引导程序、FOTA、PIT、EFS 或基带。

## 可选文件

| 文件 | 使用条件 |
| --- | --- |
| [去掉启动镜像中的 Root](Packages/SM-G5309W-R11.2-BOOT-ONLY-NoRoot.zip) | 仅适用于本版原始 Magisk 启动镜像。保留管理器及应用数据。 |
| [恢复本版 Magisk](Packages/SM-G5309W-R11.2-BOOT-ONLY-Magisk311.zip) | 仅适用于上一个小包产生的无 Root 镜像。完整系统包已有 Root，无须再刷。 |
| [专用 TWRP 3.7.0](Recovery/SM-G5309W-R11-TWRP-3.7.0-port-TEST.tar.md5) | 已经装好。仅供恢复时使用，文件为 Odin AP 格式，不能作为系统 ZIP 安装。 |
| [三星 USB 驱动](PC/Samsung_USB_Driver.exe) | Windows 上已能连接该手机时无需重复安装。 |
| [USB 正常重启](PC/USB正常重启.cmd) | 仅在设备空闲、ADB 已授权且只有一部匹配的 USB 手机时使用。核对型号后会再次要求确认。 |
| [内核与移植源码](Source/SM-G5309W-R11.2-source.tar.gz) | 包括内核、板级配置、安装器、修改脚本与重建说明。另见 [Magisk v31.1 官方源代码](https://github.com/topjohnwu/Magisk/tree/v31.1)。 |

两个仅切换 boot 的小包相互对应，安装器会核对当前启动镜像的哈希。它们通过了 ARM 模拟测试，未在手机上额外来回刷写。若自行改过内核或更新了 Magisk，校验可能拒绝安装，请勿强行写入。

## 核验记录

[安装和分区回读](Verification/install.json) · [相机帧统计](Verification/preview.json) · [重启后检查](Verification/android.json) · [权限测试](Verification/root.txt) · [编译与测试](Verification/build.txt) · [文件校验值](SHA256SUMS.txt)

在本目录打开 PowerShell 可用以下命令核对完整包。请与清单中同名文件的校验值逐字比对。

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\Packages\SM-G5309W-R11.2-Android11-LineageOS18.1-Magisk311.zip
```

本次只提供本地实测版。旧版 R11、调试镜像和后续架构实验与本目录分开存放。请勿把临时调试镜像刷入日常使用的手机。

