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
if [ -s "$ap/Route.apk" ]; then
    [ "$(getprop ro.product.device)" = ctcvirt64 ] || exit 92
    [ "$(uname -r)" = 3.10.28-ctc64-rev11-virt ] || exit 92
    [ "$(getprop ro.zygote)" = zygote64_32 ] || exit 92
    route_test(){
        echo "audio_hal=$(getprop init.svc.vendor.audio-hal)"
        echo "swcodec=$(getprop init.svc.media.swcodec)"
        echo "ENUM_PLATFORM $(getprop ro.board.platform)"
        echo "ENUM_GLOBAL $(getprop ro.hardware.sensors)"
        echo "ENUM_VENDOR $(getprop ro.hardware.sensors.vendor)"
        sha256sum /system/bin/ctc-enum /vendor/lib/hw/sensors.msm8916.so /vendor/lib/hw/sensors.vendor.msm8916.so
        /system/bin/ctc-enum
        echo "ENUM_RC $?"
        sha256sum "$ap/Route.apk"
        pm install -t --user 0 "$ap/Route.apk" || return 38
        for abi in arm64-v8a armeabi-v7a
        do
            echo "START $abi"
            am instrument --abi "$abi" -w -r org.ctclab.route/.Route || return 39
            echo "DONE $abi"
        done
        echo FINISHED
    }
    route_test >route.txt 2>&1
    result=$?
    echo "CTC_LAB_ROUTE_RESULT=$result"
    sync
    echo CTC_LAB_PROBE_FINISHED
    exit "$result"
fi

if [ -f "$ap/Desktop" ];then
    (
        set -e
        [ "$(getprop ro.hardware)" = ctcvirt ]
        [ "$(getprop ro.boot.serialno)" = CTCLAB ]
        [ "$(getprop ro.product.device)" = ctcvirt64 ]
        [ "$(getprop ro.zygote)" = zygote64_32 ]
        [ "$(getprop ro.build.version.sdk)" = 32 ]
        echo CTC_DESKTOP_CONFIG
        for key in ro.system.build.fingerprint ro.vendor.build.fingerprint ro.product.build.fingerprint ro.system_ext.build.fingerprint;do
            test "$(getprop "$key")" = "CTC-Lab/lineage_ctcvirt64/ctcvirt64:12/SQ3A.220705.004/ctcvirt64.r3.20261227:userdebug/test-keys"
        done
        mode=$(cat "$ap/Desktop")
        wm size 540x960 >resolution.txt
        wm size >>resolution.txt
        if [ "$mode" = test ]; then
            dumpsys input >desktop-input.txt 2>&1 || true
        fi
        case "$mode" in
            calculator|test)
                apk="$ap/Weichi64.apk"
                test "$(sha256sum "$apk" |cut -d' ' -f1)" = b09f994527ef1c468aa3ed5e8594e000473ef44e6ae7ba04240cf2dfbc517bc0
                pm install -t --user 0 "$apk" >desktop.txt
                am start -W --user 0 -n org.ctclab.bits/.Main >>desktop.txt
                await_foreground 'org.ctclab.bits/' || exit 24
                ;;
            typing)
                apk="$ap/TestInput.apk"
                test "$(sha256sum "$apk" |cut -d' ' -f1)" = 64e31f0c90b56c5fe205bf6c87c10dfeb7e11ff424354f75f5218e49932fa4e2
                pm install -t --user 0 "$apk" >desktop.txt
                settings put secure show_ime_with_hard_keyboard 1
                ime enable --user 0 org.fcitx.fcitx5.android/.input.FcitxInputMethodService >>desktop.txt
                ime set --user 0 org.fcitx.fcitx5.android/.input.FcitxInputMethodService >>desktop.txt
                sleep 16
                am start -W --user 0 -n org.ctclab.typing/.TypeTest >>desktop.txt
                await_foreground 'org.ctclab.typing/' || exit 24
                # The first IME can report an inset while its window is still
                # blank. A cold boot has no previous dictionaries or settings.
                # Examine only our blank disposable input demo. Never send Back
                # or switch a language before handing control to the user.
                keys_present() {
                    f=.ctc-lab-keys
                    screencap >"$f" || return 1
                    case $(stat -c %s "$f") in
                        2073616) w=540 ;;
                        2088976) w=544 ;;
                        *) return 1 ;;
                    esac
                    sample=$(od -A n -v -t u1 -j "$((16+642*w*4))" -N "$((w*48))" "$f" | awk '
                        {for(i=1;i<=NF;i++) {if(n%4==0){if($i<103) dark++; if($i>193) light++} n++}}
                        END {print dark+0,light+0}')
                    set -- $sample
                    echo "key row dark=$1 light=$2" >>desktop.txt
                    [ "$1" -gt 3800 ] && [ "$2" -gt 220 ]
                }
                echo CTC_DESKTOP_WAIT_IME
                n=0
                while [ "$n" -lt 15 ];do
                    if keys_present;then
                        sleep 6
                        if keys_present;then break;fi
                    fi
                    if [ "$n" = 4 ] || [ "$n" = 9 ];then
                        echo CTC_DESKTOP_REOPEN
                        am force-stop --user 0 org.ctclab.typing
                        sleep 3
                        am start -W --user 0 -n org.ctclab.typing/.TypeTest >>desktop.txt
                        await_foreground 'org.ctclab.typing/' || exit 24
                    fi
                    sleep 3
                    n=$((n+1))
                done
                rm -f .ctc-lab-keys
                [ "$n" -lt 15 ] || exit 25
                echo CTC_DESKTOP_KEYS_PAINTED
                ;;
            setup)
                await_foreground 'org.lineageos.setupwizard/' || exit 24
                ;;
            *) exit 23 ;;
        esac
        sleep 5
        sync
        # One snapshot for the desktop viewer. No periodic sampling.
        awk '/^MemAvailable:/ {avail=$2} /^SwapTotal:/ {tot=$2} /^SwapFree:/ {left=$2}
             END {printf "CTC_RAM_KIB %d %d %d\n", tot, tot-left, avail}' /proc/meminfo
        echo CTC_DESKTOP_READY
        if [ "$mode" = test ];then
            sleep 12
            count=0
            while [ "$count" -lt 6 ];do
                uiautomator dump --compressed "/data/local/tmp/ctc-lab/desktop.xml" >>desktop.txt 2>&1 || true
                if grep -q 'text="18446744073709551615"' desktop.xml &&
                   grep -q 'text="FFFF FFFF FFFF FFFF"' desktop.xml &&
                   grep -q 'text="原生 ARM64"' desktop.xml;then
                    sync
                    echo CTC_DESKTOP_TOUCH_OK
                    exit 0
                fi
                count=$((count+1))
                sleep 5
            done
            exit 29
        fi
    )
    ret=$?
    echo "CTC_DESKTOP_EXIT=$ret"
    sync
    echo CTC_LAB_PROBE_FINISHED
    exit "$ret"
fi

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
if [ -f /data/local/tmp/ctc-lab-apps/Weichi64.apk ] && [ -f /system/etc/ctc-weichi.sh ];then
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

