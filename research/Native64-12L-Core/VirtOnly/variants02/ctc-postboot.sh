#!/system/bin/sh
# Only on the disposable, networkless QEMU system. No inputs or links to phones.
[ "$(getprop ro.hardware)" = "ctcvirt" ] || exit 6
[ "$(getprop ro.boot.serialno)" = "CTCLAB" ] || exit 6
[ "$(getprop sys.boot_completed)" = "1" ] || exit 6
dir=/data/local/tmp/ctc-lab
mkdir -p "$dir" || exit 5
cd "$dir" || exit 5
echo CTC_LAB_PROBE_STARTED

memory_status() {
    {
        echo "sample=$1"
        cat /proc/uptime
        grep -E '^(MemTotal|MemFree|MemAvailable|Cached|Active|Inactive|Active\(anon\)|Inactive\(anon\)|AnonPages|SwapTotal|SwapFree|SwapCached|Slab|Shmem|Dirty|Zram):' /proc/meminfo
        grep -E '^(pswpin|pswpout|pgmajfault|oom_kill|workingset_refault_file|allocstall_dma|kswapd_low_wmark_hit_quickly|pgsteal_direct|pgsteal_kswapd|pgscan_kswapd|pgscan_direct) ' /proc/vmstat || true
        val=$(cat /proc/sys/vm/watermark_scale_factor 2>/dev/null) && echo "watermark $val" || true
        echo end
    } >>memory.txt 2>/dev/null
    return 0
}
memory_status boot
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
    service check netstats
    service check input
    echo "swcodec=$(getprop init.svc.media.swcodec)"
    service check media.audio_policy
    service check media.audio_flinger
    service check media.camera
    pm path com.android.networkstack.permissionconfig
    pm path com.android.networkstack.inprocess
    pm path com.android.gallery3d
    pm path com.android.inputmethod.latin
    pm path org.fcitx.fcitx5.android
    pm path com.android.bluetooth
    pm path com.android.camera2
    if pm list features | grep -qxF 'feature:org.lineageos.health';then
        echo ctc_optional_health=present
    else
        echo ctc_optional_health=absent
    fi
    dumpsys battery | grep -E '^(Current Battery Service state|  (present|status|level|scale):)'
    stat -c "font_bytes=%s" /system/fonts/Roboto-Regular.ttf
    cmd package query-activities --brief -a android.intent.action.SET_WALLPAPER | grep -F 'com.android.gallery3d/'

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

memory_status ready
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
# The caller already checked the hardware, VM serial and boot state.
# Input is accepted only from three named files on a new guest data disk.
ap=/data/local/tmp/ctc-lab-apps
# Running in the private, disposable Emulator only, after the home capture.
[ "$(getprop ro.product.device)" = ctcvirt64 ] || exit 92
[ "$(uname -r)" = 3.10.28-ctc64-rev11-virt ] || exit 92
[ "$(getprop ro.zygote)" = zygote64_32 ] || exit 92
[ -s "$ap/Audio.apk" ] || exit 93
echo CTC_LAB_SWITCH_BEGIN
visit() {
    local wave="$1" label="$2" comp="$3" pkg="$4" before after top
    before=$(pidof "$pkg" 2>/dev/null || true)
    echo "OPEN $wave $label pkg=$pkg before=$before"
    am start -W --user 0 -f 0x10200000 -n "$comp" || return 30
    await_foreground "$pkg" || return 31
    after=$(pidof "$pkg" 2>/dev/null || true)
    top=$(dumpsys window displays | grep -F 'mCurrentFocus=Window{' | head -1)
    case "$top" in
        *"$pkg"*) ;;
        *) echo "UNEXPECTED $label"; return 32 ;;
    esac
    case "$after" in
        ''|*' '*) echo "PID unavailable for $label"; return 33 ;;
    esac
    echo "ACTIVE $wave $label pid=$after"
    memory_status "$wave-$label"
}
round_trip() {
    visit "$1" probe32 org.ctclab.test32/org.ctclab.probe.ProbeActivity org.ctclab.test32 || return $?
    visit "$1" probe64 org.ctclab.test64/org.ctclab.probe.ProbeActivity org.ctclab.test64 || return $?
    visit "$1" bits org.ctclab.bits/.Main org.ctclab.bits || return $?
    visit "$1" input org.ctclab.typing/.TypeTest org.ctclab.typing || return $?
    visit "$1" image32 org.ctclab.image32/org.ctclab.probe.ImageActivity org.ctclab.image32 || return $?
    visit "$1" image64 org.ctclab.image64/org.ctclab.probe.ImageActivity org.ctclab.image64 || return $?
}
run_switch() {
    settings put system screen_off_timeout 1800000
    input keyevent KEYCODE_WAKEUP
    for apk in Probe32.apk Probe64.apk Weichi64.apk TestInput.apk Image32.apk Image64.apk Audio.apk
    do
        echo "PACKAGE $apk"
        pm install -t --user 0 "$ap/$apk" || return 28
    done
    echo "SYSUI $(pidof com.android.systemui)"
    memory_status installed
    round_trip first || return $?
    echo "COLD_COMPLETE"
    {
        echo "swcodec=$(getprop init.svc.media.swcodec)"
        sha256sum "$ap/Audio.apk"
    } >codec.txt
    for abi in arm64-v8a armeabi-v7a
    do
        echo "PROCESS $abi" >>codec.txt
        am instrument --abi "$abi" -w -r org.ctclab.interfacecheck/.Probe >>codec.txt 2>&1 || return 35
        memory_status "$abi"
        echo "DONE $abi" >>codec.txt
        round_trip "$abi" || return $?
    done
    echo CTC_MEDIA_TEST_END >>codec.txt
    echo "SYSUI $(pidof com.android.systemui)"
    echo SWITCH_OK
}
run_switch >switch.txt 2>&1
result=$?
echo "CTC_LAB_SWITCH_RESULT=$result"
echo "CTC_LAB_CODEC_RESULT=$result"
memory_status end
sync
echo CTC_LAB_PROBE_FINISHED
exit "$result"

