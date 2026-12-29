#!/system/bin/sh
# Only on the disposable, networkless QEMU system. No inputs or links to phones.
[ "$(getprop ro.hardware)" = "ctcvirt" ] || exit 6
[ "$(getprop ro.boot.serialno)" = "CTCLAB" ] || exit 6
[ "$(getprop sys.boot_completed)" = "1" ] || exit 6
dir=/data/local/tmp/ctc-lab
mkdir -p "$dir" || exit 5
cd "$dir" || exit 5
echo CTC_LAB_PROBE_STARTED
{
    for p in sys.boot_completed ro.hardware ro.build.version.release ro.build.version.sdk \
        ro.product.device ro.product.cpu.abilist ro.product.cpu.abilist64 ro.product.cpu.abilist32 \
        ro.zygote init.svc.zygote init.svc.zygote_secondary init.svc.surfaceflinger \
        init.svc.netd init.svc.bpfloader ro.ctc.revision ro.ctc.board \
        persist.sys.timezone persist.sys.locale dalvik.vm.usejit dalvik.vm.usejitprofiles \
        ro.product.first_api_level ro.config.low_ram ro.config.per_app_memcg ro.hardware.egl
    do
        echo "$p=$(getprop "$p")"
    done
    echo "selinux=$(getenforce)"
    echo "kernel=$(uname -r)"
    echo "machine=$(uname -m)"
    echo "memory=$(head -1 /proc/meminfo)"
    echo "cpuacct=$(grep ':cpuacct:' /proc/self/cgroup | cut -d: -f3)"
    echo "cgroup2=$(grep '^0::' /proc/self/cgroup | cut -d: -f3)"
    if [ -r /proc/cgroups ]; then
        echo "controllers=$(awk '$2>0 && $4==1 {print $1}' /proc/cgroups | tr '\n' ' ')"
    fi
    case "$(uname -r)" in
        3.10.28-ctc32-virt)
            echo "acct_owner=$(stat -c %u/%g/%a /acct)"
            echo "shell_group=$(stat -c %u/%g/%a /acct/uid_2000)"
            echo "cpu_group=$(grep ':cpu:' /proc/self/cgroup | cut -d: -f3)"
            echo "rt_period=$(cat /dev/cpuctl/cpu.rt_period_us)"
            echo "rt_global=$(cat /dev/cpuctl/cpu.rt_runtime_us)"
            for cpu_group in foreground top-app system system-background background rt camera-daemon; do
                echo "rt_$cpu_group=$(cat /dev/cpuctl/$cpu_group/cpu.rt_runtime_us)"
            done
            ;;
    esac
    for p in captive_portal_http_url captive_portal_https_url captive_portal_fallback_url \
        captive_portal_other_fallback_urls ntp_server auto_time auto_time_zone
    do
        echo "global.$p=$(settings get global "$p")"
    done
    wm size
    wm density
    pm path com.android.settings
    pm path com.android.webview
    pm path com.android.launcher3
    service check activity
    service check package
    service check window
    service check display
    service check SurfaceFlinger
    service check battery
    service check batteryproperties
    service check connectivity
    pm path com.android.networkstack.permissionconfig
    pm path com.android.networkstack.inprocess
    pm path com.android.gallery3d
    pm path com.android.inputmethod.latin
    if pm list features |grep -qxF 'feature:org.lineageos.health';then
        echo ctc_optional_health=present
    else
        echo ctc_optional_health=absent
    fi
    cmd package query-activities --brief -a android.intent.action.SET_WALLPAPER
    echo "ctc_media_codec2=$(getprop debug.stagefright.ccodec)"
    echo "ctc_swcodec=$(getprop init.svc.media.swcodec)"
} >identity.txt 2>issues.txt
snapshot_window() {
    # Record the virtual display state rather than treating Activity launch as
    # evidence that a frame is visible. The directory only exists on the guest.
    dumpsys power | grep -E 'mWakefulness|mIsPowered|mWakeLockSummary|mDisplayReady|mScreenBrightness|mBootCompleted|Display Power' >"$1-power.txt"
    dumpsys window displays | grep -E 'mCurrentFocus|mFocusedApp|DisplayFrames|mDisplayEnabled|mWindowsFreezingScreen|mLastWakeUpReason' >"$1-window.txt"
    dumpsys display | grep -E 'DisplayDeviceInfo|Display Power|mScreenState|mPowerRequest|mScreenBrightness|mDisplayReady|mDisplayState' >"$1-display.txt"
    dumpsys SurfaceFlinger --list >"$1-layers.txt"
    dumpsys SurfaceFlinger >"$1-flinger.txt"
    dumpsys window policy >"$1-policy.txt"
    sync
}
await_foreground() {
    # During first-boot package scans the activity can finish drawing long
    # before WindowManager hands it focus. Wait for a real window.
    local left=18
    while [ "$left" -gt 0 ]; do
        if dumpsys window displays | grep -F 'mCurrentFocus=Window{' | grep -Fq "$1"; then
            sleep 2
            return 0
        fi
        left=$((left-1))
        sleep 2
    done
    echo "Window still pending for $1" >&2
    return 1
}
echo CTC_LAB_ID_READY
# The virtual CPU can take minutes to render the initial setup screen. Keep
# only the temporary lab screen awake for the foreground visibility check.
settings put system screen_off_timeout 600000 2>>issues.txt
input keyevent KEYCODE_WAKEUP 2>>issues.txt
sleep 6
await_foreground '' 2>>issues.txt
snapshot_window home 2>>issues.txt
dumpsys window displays 2>>issues.txt | grep -E 'mCurrentFocus|mFocusedApp|DisplayFrames' | head -5 >display.txt
# Take one synthetic guest screen before launching any app.
screencap -p >display.png 2>>issues.txt
if [ -s display.png ];then sha256sum display.png >display.sha256; fi
sync
if [ -f /data/local/tmp/ctc-lab-apps/UiCycle ]; then
    # Exercise a configuration change and the clock visibility listener on
    # a fresh VM. Do not accept a restarted SystemUI as a passing result.
    echo CTC_LAB_UI_CYCLE
    {
        echo "before=$(pidof com.android.systemui)"
        icons=$(settings get secure icon_blacklist)
        echo "old=$icons"
        wm density 252
        sleep 6
        wm density
        settings put secure icon_blacklist clock
        sleep 3
        echo "active=$(settings get secure icon_blacklist)"
        echo "mid=$(pidof com.android.systemui)"
        wm density reset
        sleep 6
        wm density
        if [ "$icons" = null ]; then
            settings delete secure icon_blacklist
        else
            settings put secure icon_blacklist "$icons"
        fi
        sleep 3
        echo "restored=$(settings get secure icon_blacklist)"
        echo "after=$(pidof com.android.systemui)"
    } >ui-cycle.txt 2>>issues.txt
    sync
fi
if [ -f /data/local/tmp/ctc-lab-apps/Probe32.apk ]; then
    # The two unprivileged test apps are preloaded only onto a disposable
    # virtual data image when explicitly selected by the offline lab runner.
    for bits in 32 64
    do
        apk=/data/local/tmp/ctc-lab-apps/Probe$bits.apk
        [ -f "$apk" ] || continue
        echo "CTC_LAB_APK=$bits"
        pkg=org.ctclab.test$bits
        {
            pm install -t --user 0 "$apk" || continue
            input keyevent KEYCODE_WAKEUP
            am start -W --user 0 -n "$pkg/org.ctclab.probe.ProbeActivity"
            sleep 4
            await_foreground "$pkg" 2>>issues.txt
            logcat -d -b main -v raw -s CtcAppCheck:I
            snapshot_window "probe$bits"
            dumpsys window displays | grep -E 'mCurrentFocus|mFocusedApp' | head -3
            dumpsys package "$pkg" | grep -E 'primaryCpuAbi=|secondaryCpuAbi=|userId=' | head -4
            screencap -p >"app$bits.png"
            if [ -s "app$bits.png" ];then sha256sum "app$bits.png" >"app$bits.sha256"; fi
        } >"app$bits.txt" 2>&1
    done
fi
if [ -f /data/local/tmp/ctc-lab-apps/WeichiARMv7.apk ] && [ -f /system/etc/ctc-weichi.sh ];then
    echo CTC_LAB_WEICHI
    /system/bin/sh /system/etc/ctc-weichi.sh >weichi.txt 2>&1
    echo "CTC_LAB_WEICHI_STATUS=$?"
fi
if [ -f /data/local/tmp/ctc-lab-apps/TestInput.apk ] && [ -f /system/etc/ctc-ime.sh ];then
    echo CTC_LAB_FCITX
    /system/bin/sh /system/etc/ctc-ime.sh >ime.txt 2>&1
    echo "CTC_LAB_FCITX_STATUS=$?"
fi
sync
echo CTC_LAB_PROBE_FINISHED

