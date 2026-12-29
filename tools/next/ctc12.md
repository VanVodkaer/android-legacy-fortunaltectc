# SM-G5309W · Android 12L 板级适配

**仅供电脑上的离线 QEMU 实验。请勿刷入手机。** 这个版本面向 Rev11 现有的 32 位启动方式。手机日常系统仍为单独留存的 Android 11 R11.4 Lite。

[系统首屏](Verification/run/display.png)　[32 位应用实测](Verification/run/app32.png)　[硬件库检查](Verification/driver-tests.json)　[系统核验](Verification/image.json)

## 已验证

| 项目 | 检查结果 |
| --- | --- |
| Android | LineageOS 19.1，Android 12L，API 32。ARMv7 应用、32 位 Zygote 和 64 位 Binder 协议。无 GApps。 |
| 镜像 | 系统分区长度 1,468,006,400 字节，ext4 校验通过，内部剩余约 244 MiB。板级启动镜像约 6.66 MiB。 |
| 完整开机 | 4 核、1 GiB 内存的虚拟机进入中文初始界面，系统服务就绪。SELinux 为 Enforcing。模拟屏幕为 540 × 960。 |
| 应用 | 独立签名的无权限测试应用在前台绘制，JNI 返回 32 位指针、计算结果 2,096,128。屏幕像素、焦点及文件哈希均有校验。 |
| 界面切换 | 显示密度在 240 和 252 之间往返，时钟图标隐藏后恢复，SystemUI 保持同一进程。 |
| 兼容性 | 135 个厂商入口，455 个不同 ELF 对象，依赖核对无待查条目。12 个关键旧库在三种测试内核上分别加载，均通过。相机守护程序可解析依赖。 |
| 网络与时间 | 3.10 虚拟机验证本地 IPv4 和 IPv6、流量标记、计数和配额。上海时区、小米主地址、华为备用地址和阿里云 NTP 均在内部设置中核验。虚拟机没有外网。 |
| 源码 | 基础清单固定 1,077 个仓库的提交。177 个变更文件通过空目录重放、已有修改冲突和重复应用检查。板级内核与虚拟内核均已从留档材料独立复现。 |

## 板级适配

板级版本保留电话、双卡和原 32 位厂商接口，使用单一相机应用并精简附加应用。移植覆盖 Binder 安全上下文、旧内核的进程组、CPU 调度、流量统计、亮度映射及 SystemUI 的界面重建处理。相机和定位相关的属性权限限定在对应服务。系统保留 WebView，程序文件和原生库都做了完整性校验。

在 QEMU 中，虚拟磁盘使用独立副本。虚拟机运行时额外应用差异文件以适配虚拟总线、软件绘制和无基带环境。显示配置只属于虚拟机。板级系统镜像未加入这些虚拟显示服务的额外权限。模拟器中加载过 ARM32 旧库的两个 AArch64 内核仍然使用 32 位用户空间。

**还缺真实硬件试机。** 没有验证 Android 12L 的冷启动、触摸、蜂窝、双卡、相机取景、通话、无线和休眠恢复。库加载成功只能说明程序可装载。没有测试重分区，也未制作自动写入手机的安装程序。实验构建使用开发密钥，不能处理重要账户和支付。

## 如何复跑

在 Linux x86-64 上准备 Python 3.11 以上、QEMU ARM 系统模拟器、e2fsprogs 和至少 6 GiB 可用工作空间。使用空目录解压本页末尾的归档，进入解压目录。以下命令没有手机连接要求，不使用 ADB。虚拟机仅有本地串口输出，不提供网络或 USB 直通。

```sh
sha256sum -c SHA256SUMS
python3 -B demo/run_android_lab.py checked-copy --prepare-only
python3 -B demo/run_android_lab.py test-run --apps --ui-cycle --limit 4800
```

启动时会构造临时的系统副本、数据盘和缓存盘。运行完成后查看 test-run 目录内的 checked.json、display.png 和 app32.png。再次运行请指定其他输出目录。默认测试采用软件模拟，第一次启动会比较慢。

## 构建资料

- `demo` 存放经过实测的运行脚本、原始系统分区、差异文件、虚拟内核与测试 APK。重建后的虚拟磁盘哈希须与 guest.json 匹配。
- `board/boot.img` 供检查板级布局，禁止直接刷入。板级和模拟内核分开保存。重编脚本、原内核源码、配置和补丁位于 `kernel`。
- `sources` 含完整提交清单、项目增量、WebView 原始文件指针和哈希、测试应用源码及辅助程序。框架和厂商项目需从对应上游按清单取得。未附整个 Android 仓库或签名私钥。
- `verification` 保存精简后的实验结果，包括相机和其他硬件库的装载记录。图像全部来自空白虚拟机。

参考 [LineageOS 19.1](https://github.com/LineageOS/android/tree/lineage-19.1)、[MSM8916 设备项目清单](https://github.com/Gabboxl/local_manifests/blob/master/msm8916_s.xml) 和 [Android Common 的 Binder 安全上下文支持](https://android.googlesource.com/kernel/common/+/35a60552944778e3b7010844d6ac41b0f0784ea2)。

