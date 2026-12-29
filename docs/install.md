# C4.4 和 C4.4-HD1 安装与回退

本页针对 [三星 SM-G5309W](https://www.samsung.com.cn/support/model/SM-G5309ZWWCTC/) 的一台 Rev11 真机。手机上已经是 C4.4 时，无需为了校验或使用本仓库而重装。

## 先核对机型

在已授权 USB 调试的电脑上，可以用下面几条只读命令核对。

```bash
adb -d shell getprop ro.product.model
adb -d shell getprop ro.product.device
adb -d shell grep Revision /proc/cpuinfo
adb -d shell getprop ro.bootloader
adb -d shell getprop ro.ctc.channel
```

| 项目 | 本机读数 |
| --- | --- |
| 型号 | `SM-G5309W`，原厂系统可能写作 `G5309W` |
| 设备代号 | `fortunaltectc` |
| 主板版本 | `/proc/cpuinfo` 中的 `Revision` 为 `000b` |
| 引导固件 | `G5309WKEU1AOI1` |
| 安装后的系统标识 | 基础版 `12L-C4.4`，后摄修复版 `12L-C4.4-HD1` |

这里沿用[安装器](../legacy/hw1/HW1/full/update.c)的读法，十六进制 `000b` 对应十进制 11。实测 C4.3 的 `ro.revision` 返回 `0`，不要用它判断主板版本。

仅凭外观或「G530」几个字符无法判断兼容性。型号、主板或引导固件不符时，请在这里停止。缺少读数时先查清原因。此项目没有为其他变体提供通刷包。

## 选择文件

### C4.4-HD1 后摄修复版

整包为 `SM-G5309W-Rev11-Android12L-ARM32-C4.4-HD1-Lite-Magisk311.zip`，共 610,444,567 字节。SHA-256 为 `e54923e27e3aed7605ae7e06824c6fda4dea89836ff40da3f00c58c1fc481e0f`。在项目根目录执行下面的命令，把参数换成本地文件路径。

```bash
python scripts/verify.py --rom "SM-G5309W-Rev11-Android12L-ARM32-C4.4-HD1-Lite-Magisk311.zip"
```

相机修复在 system 中，需使用完整包。完整包会核对并按需写入 boot。两份 HD1 BootOnly 只适用于已匹配的 HD1 系统。详见[三份 ZIP 的清单](../research/Camera-HD1/verification/release-hd1.json)。同机从 C4.4 保留数据升级的[实测记录](../research/Camera-HD1/verification/install-hd1.json)可供对照。

### C4.4 基础版

| 文件名后缀 | 用途 | 写入范围 |
| --- | --- | --- |
| `C4.4-Lite-Magisk311.zip` | 完整系统，内置 Magisk 31.1 | system 和 boot |
| `C4.4-Lite-BootOnly-NoRoot.zip` | 为已匹配的 C4.4 切换到无 Root 的启动镜像 | boot |
| `C4.4-Lite-BootOnly-Magisk311.zip` | 为已匹配的 C4.4 恢复 Magisk 启动镜像 | boot |

启动包只切换启动镜像，不能单独安装系统，也不会清除用户分区中已有的管理器数据。上表的三个 ZIP 均不含基带、分区表、EFS 或 Recovery 更新。

完整包大小为 610,442,595 字节。请在项目根目录核对手头的 ZIP，按实际路径调整最后一个参数。

```bash
python scripts/verify.py --rom "SM-G5309W-Rev11-Android12L-ARM32-C4.4-Lite-Magisk311.zip"
```

完整包的 SHA-256 如下。两个启动包及每个 ZIP 的内部文件校验值见 [发布清单](../manifests/release-c4.4.json)。

```text
7aa82e8fc3f2b425b3f28f10871e9841a2bed2842fea4b34405860a64ff45d5c
```

## 使用中文 TWRP FB1

本次实测使用已经安装好的中文 TWRP 3.7.0 FB1。请提前保存个人文件和可用回退包，保持电量充足和接线稳定。刷机存在数据丢失或设备无法开机的风险。

1. 结束录制、通话和文件传输，把校验过的完整 ZIP 放进手机可读取的存储。电脑上另留上一版可启动的完整包。
2. 关机后同时按住音量上、Home 和电源键。三星标志出现后松开电源键，另两键保持到进入 Recovery。确认 System 未挂载。
3. 从匹配的 C4.3 升级至 C4.4，或从 C4.4 升级至 HD1 时，跳过清除步骤。**跨 Android 大版本安装会清除应用和设置。** 只有跨大版本且已保存资料时，才使用 TWRP 的恢复出厂设置清理应用数据和缓存。保留存放 ZIP 的内部存储，切勿误选「格式化 Data」或「清除内部存储」。可先阅读 [TWRP 对 data/media 的说明](https://twrp.me/faq/datamedia.html)。
4. 在「安装」里选完整 ZIP，等写入及回读校验成功后重启到系统。出现设备不匹配、挂载或写入错误时，留在 Recovery 查看提示。不要跳过校验或反复重启。
5. 首次设置后连接 Wi-Fi。在「设置 → 系统 → 语言和输入法 → 屏幕键盘」中启用并选中小企鹅输入法。桌面不显示它的图标。需要调试时再单独授权自己的电脑。

实机由 C4.3 通过差分更新到 C4.4，只写 system 的差异块。后续升级至 HD1 使用完整 ZIP，重写了整个 system，复用了校验匹配的 boot。两次都保留了应用和设置。**这些结果不能保证其他版本直接覆盖安装也能保留数据。** 项目里的试机脚本、旧增量包和虚拟机镜像不适用于这套安装步骤。

## 回退

从 HD1 回退到 C4.4 时，先保存个人文件、停止录像并核对上面的 C4.4 基础版完整包，使用中文 TWRP 刷入。BootOnly 无法撤销相机修复。回退后请避开旧版 Camera1 直连 MediaRecorder 的录像路径。

遇到回桌面或输入法重绘异常时，已授权 USB 调试的测试机可以暂时执行 `adb -d shell setprop debug.hwui.ctc_idle_trim false`。该开关仅阻止后续延迟回收，重启即恢复默认。停用期间重新打开应用查看差异。

- 回到 C4.3 时使用[上一版](../manifests/release-c4.3.json)的 `SM-G5309W-Rev11-Android12L-ARM32-C4.3-Lite-Magisk311.zip` 完整包，大小 610,542,750 字节，SHA-256 为 `d6f2ef7d66d89a110ea996251c550b7e1de769ed5a1491161b041da25e0d3815`。同样先运行 `scripts/verify.py --rom` 校验实际文件。切换 BootOnly 无法退回系统版本。
- 需要关闭 Root 时，先确认系统标识和当前 boot，再选用同版本的 NoRoot BootOnly 包。
- 需要退回 Android 11 时，使用已核对机型的 R11.4 Lite HW1 **完整包** 和原包说明，按跨版本处理应用数据。避免把 Android 11 的 boot 和 12L 的 system 混用。
- 无法正常启动时，优先检查能否进入原有 TWRP，核对报错和机型。此仓库不提供三星底层固件，也不需要修改分区表。

## 安装后自检

确认 `ro.ctc.channel` 对应所选版本，`ro.build.version.sdk` 为 `32`，系统提供 `armeabi-v7a` 和 `armeabi`。请用普通应用打开网页，确认 Home 只进入一个桌面，并尝试锁屏唤醒、拼音输入和重新连接 Wi-Fi。HD1 的后摄 Camera1 预览和录像列表应同时列出 1920×1080 与 1280×720。已知限制见 [测试记录](testing.md)。
