#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""SM-G5309W C4.3 / C4.4 · 重装后可选。默认只读，显式 --apply 才写三个动画比例并预编译四个应用。"""
import argparse, hashlib, re, shutil, subprocess as sp, sys

APPS = {
    "com.android.launcher3": ("桌面", "system_ext/priv-app/TrebuchetQuickStepGo/TrebuchetQuickStepGo.apk"),
    "com.android.settings": ("设置", "system_ext/priv-app/Settings/Settings.apk"),
    "com.android.systemui": ("系统界面", "system_ext/priv-app/SystemUI/SystemUI.apk"),
    "com.android.camera2": ("相机", "product/app/Camera2/Camera2.apk"),
}
SCALES = ("window_animation_scale", "transition_animation_scale", "animator_duration_scale")
IDENTITY = ["SM-G5309W", "fortunaltectc", "G5309WKEU1AOI1", "12L-C4.3", "32", "armv7l", "1", "1", "0"]
QUERY = ("getprop ro.product.model;getprop ro.product.device;getprop ro.bootloader;getprop ro.ctc.channel;"
         "getprop ro.build.version.sdk;uname -m;getprop sys.boot_completed;settings get secure user_setup_complete;"
         "am get-current-user;cat /proc/sys/kernel/random/boot_id")

def check(ok, why):
    if not ok:
        raise ValueError(why)

def identity(data):
    rows=data.splitlines()
    check(rows[:-1] in (IDENTITY, IDENTITY[:3]+['12L-C4.4']+IDENTITY[4:]) and re.fullmatch("[0-9a-f-]{36}",rows[-1]),
          "仅用于已完成首次设置的本机 C4.3 / C4.4 机主账户。")
    return hashlib.sha256(data.encode()).digest()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply",action="store_true",help="把动画调到 0.5 倍，预编译桌面、设置、系统界面和相机")
    opts=parser.parse_args()
    adb=shutil.which("adb")
    check(adb,"需要 Android 平台工具中的 adb。")
    def shell(cmd, timeout=25):
        r=sp.run([adb,"-d","shell",cmd],stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.PIPE,timeout=timeout)
        check(r.returncode==0, "ADB 命令未完成，请检查接线和 USB 调试授权。")
        return r.stdout.decode("utf8","replace").replace("\r","").strip()
    session=identity(shell(QUERY))
    def same():
        check(identity(shell(QUERY))==session, "手机已重启或连接改变。")
    def status(pkg):
        check(shell("pm path "+pkg)=="package:/system/"+APPS[pkg][1],"系统应用位置与原版不符。")
        out=shell("dumpsys package "+pkg+" | grep -F '[status=' | head -3")
        values=re.findall(r"\[status=([a-z-]+)\]",out)
        check(len(values)==1,"无法确认编译状态。")
        return values[0]
    def summary():
        a=[shell("settings get global "+s) for s in SCALES]
        check(all(re.fullmatch(r"(?:[0-9]+(?:\.[0-9]+)?|null)",v) for v in a),"动画设置格式异常。")
        b={k:status(k) for k in APPS}
        print("动画比例", " / ".join(a))
        print("预编译状态", "　".join(APPS[k][0]+" "+v for k,v in b.items()))
        return a,b
    def ready():
        same()
        info=shell("dumpsys battery | grep -E '^ *(level|temperature):'")
        match=dict(re.findall(r"(?m)^ *(level|temperature): (-?\d+)$",info))
        check(int(match.get("level",0))>=35 and 50<int(match.get("temperature",999))<385,"电量不足或温度不宜继续编译。")
        free=shell("df -k /data | tail -1 | awk '{print $4}'")
        check(free.isdigit() and int(free)>256*1024,"请先腾出至少 256 MiB 用户空间。")
    a,b=summary()
    if not opts.apply:
        print("只读预览完成。需要重用本机的性能设置时，在命令后加 --apply。")
        return
    for k,mode in b.items():
        if mode in ("speed","everything"):
            continue
        ready()
        print("正在预编译", APPS[k][0],flush=True)
        check(shell("cmd package compile -m speed "+k,180)=="Success" and status(k)=="speed",
              "本次编译未完成。完成的项目会保留，稍后可重试。")
    for key,old in zip(SCALES,a):
        if old=="0.5":continue
        ready()
        check(shell("settings get global "+key)==old,"检测到设置被修改，已停止。")
        shell("settings put global "+key+" 0.5")
    same()
    a,b=summary()
    check(a==["0.5"]*3 and all(v in ("speed","everything") for v in b.values()),"最终设置尚未全部确认。")
    print("已核对本机设置。无需重启。")

if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,sp.TimeoutExpired) as exc:
        print("停止处理。",str(exc) if isinstance(exc,ValueError) else "无法完成 ADB 读取或编译。")
        sys.exit(1)
