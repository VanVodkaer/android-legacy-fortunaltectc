#!/system/bin/sh
umask 077
export PATH=/system/bin:/vendor/bin
cd /data/local/tmp || exit 1
filter() { /system/bin/grep "$@" 2>/dev/null; }
art_status() {
    timeout 6 logcat -b main -b system -d -v brief -t 12000 '*:W' \
      | filter -iE 'Could not create private region|[Jj][Ii][Tt].*(memfd|memory|fail|cannot|unable|error|code cache|capacity)|mspace_malloc|Failed to create (read write cache|read execute|dual data|dual code)|failed to madvise|memfd_create\(\) error|Could not reserve.*cache|Failed to (mmap|map file)|[Ss]topping failed external storage' \
      | filter -viE 'serial|token|secret|imei|imsi|passw|cookie|ssid|android_id|/data/user' | cut -c1-280 | tail -n 28
}
if [ "$1" = stats ]; then
    exec >ctc-stage-@RUN@.txt 2>&1
    sha256sum /vendor/etc/vintf/manifest.xml
    echo "gralloc=$(getprop ro.hardware.gralloc)"
    for item in /sys/class/lcd/panel/power_reduce /sys/class/lcd/panel/panel/auto_brightness /sys/class/graphics/fb0/rgb /sys/class/mdnie/mdnie/mode /sys/class/mdnie/mdnie/accessibility /sys/class/mdnie/mdnie/outdoor; do
        if [ -e "$item" ]; then echo "$item present"; else echo "$item absent"; fi
    done
    echo "CTC getline probe"
    printf 'red\nblue\ngreen\n' | /system/bin/grep blue
    echo "CTC getline rc=$?"
    for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30; do
        echo "CTC boot trial $i"
        art_status
        cat /proc/uptime
        for p in sys.boot_completed init.svc.zygote init.svc.surfaceflinger init.svc.bootanim init.svc.adbd sys.usb.state init.svc.mediaextractor init.svc.media.swcodec init.svc.vendor.media.omx init.svc.audioserver init.svc.cameraserver init.svc.vold; do
            echo "$p=$(getprop "$p")"
        done
        cat /proc/meminfo | filter -E 'MemFree|MemAvailable|SwapFree|SwapTotal'
        timeout 6 logcat -b main -b system -b crash -d -v brief -t 1200 '*:W' \
          | filter -iE 'minijail|seccomp|getmultiline|compile_filter|Fatal signal|Abort message|CANNOT LINK|failed to start|JNI DETECTED|system_server.*(crash|abort)|Caused by:|E/AndroidRuntime|E/SurfaceFlinger|F/libc|F/DEBUG.*(signal|#0[012])|E/Zygote|F/art|zygote.*failed|FATAL EXCEPTION|Watchdog|ANR in com.android|Failed to boot|RescueParty' \
          | filter -viE 'serial|token|secret|imei|imsi|passw|cookie|ssid|address|android_id|/data/user' | cut -c1-190 | tail -n 42
        timeout 6 logcat -b main -b system -d -v brief -t 2500 '*:I' \
          | filter -iE '[IEW]/(SystemServer|BootAnimation|WindowManager|ActivityManager|PackageManager|Zygote|SurfaceFlinger|Watchdog|Vold|installd|StorageManager|RescueParty).*(boot|stuck|freeze|timed out|failed|timeout|crash|AndroidRuntime|Starting service|display ready|RescueParty)' \
          | filter -viE 'serial|token|secret|imei|imsi|passw|cookie|ssid|address|android_id|/data/user' | cut -c1-175 | tail -n 12
        if [ "$i" = 5 ] || [ "$i" = 11 ] || [ "$i" = 18 ] || [ "$i" = 28 ]; then
            timeout 6 dumpsys window | filter -E 'mCurrentFocus=|mFocusedApp=|mBootAnimationStopped=|mDisplayEnabled=|mSystemBooted=' | head -n 6
            timeout 6 dumpsys power | filter -E 'mBootCompleted=|mWakefulness=|mSystemReady=' | head -n 5
            if [ "$i" = 11 ]; then
                timeout 8 screencap -p ctc-display-@RUN@.png
            fi
        fi
        if [ "$i" = 1 ] || [ "$i" = 2 ] || [ "$i" = 3 ] || [ "$i" = 5 ]; then
            timeout 6 logcat -b main -b system -d -v brief -t 12000 '*:W' \
              | filter -iE 'mm-camera.*(err|fail|invalid|not found|cannot|not able|unable|reject|unsupported|missing|not supported|timeout)|isp.*error|imglib.*error|start_session.*(-1|fail)|CTCGralloc|gralloc.ctc' \
              | filter -viE 'serial|token|secret|imei|imsi|passw|cookie|ssid|address|android_id|/data/user' | cut -c1-191 | tail -n 45
            timeout 5 logcat -b main -b system -d -v brief -t 3000 '*:W' \
              | filter -iE 'camera|CSIPHY|mm-isp|mm-sensor|QCamera|mm-qcamera|msm_sensor|actuator|mmcamera|CAM_(ERR|WARN)|flashlight|E/Gralloc|Adreno|EGL' \
              | filter -viE 'serial|token|secret|imei|imsi|passw|cookie|ssid|address|android_id|/data/user' | cut -c1-185 | tail -n 32
        fi
        sync
        [ "$(getprop sys.boot_completed)" = 1 ] && exit 0
        sleep 14
    done
    exit 0
fi
exec >ctc-probe-@RUN@.txt 2>&1
echo "CTC Android 11 test @RUN@"
sleep 8
for second in 1 2 3 4 5 6 7 8 9 10; do
    [ "$(getprop init.svc.bootanim)" != running ] && break
    sleep 2
done
timeout 5 input keyevent KEYCODE_WAKEUP
sleep 2
for p in sys.boot_completed ro.build.version.release ro.build.version.sdk ro.build.version.security_patch ro.product.model ro.product.device ro.hardware ro.zygote ro.product.cpu.abilist init.svc.bootanim init.svc.zygote init.svc.surfaceflinger init.svc.adbd init.svc.audioserver init.svc.cameraserver init.svc.ril-daemon ro.adb.secure ro.ctc.board persist.radio.multisim.config gsm.sim.state ro.crypto.state; do
    echo "$p=$(getprop "$p")"
done
uname -a
getenforce
art_status
for p in dalvik.vm.usejit dalvik.vm.usejitprofiles dalvik.vm.jitmaxsize dalvik.vm.jitinitialsize dalvik.vm.heapgrowthlimit; do
    echo "$p=$(getprop "$p")"
done
for n in overcommit_memory overcommit_ratio max_map_count; do echo "$n=$(cat /proc/sys/vm/$n)"; done
cat /proc/uptime /sys/devices/system/cpu/online
for i in scaling_governor scaling_cur_freq scaling_max_freq; do
    f=/sys/devices/system/cpu/cpu0/cpufreq/$i
    [ ! -r "$f" ] || echo "$i=$(cat "$f")"
done
cat /proc/meminfo | filter -E '^SwapTotal|^SwapFree|^MemTotal|^MemAvailable'
echo "thermal-engine=$(getprop init.svc.vendor.thermal-engine)"
ps -A -o PID,NAME | filter -E 'graphics\.allocator|graphics\.composer|surfaceflinger|setupwizard|systemui$|com.android.settings$|bootanimation|camera.provider' | head -n 12
timeout 6 wm size
timeout 6 wm density
timeout 6 dumpsys battery | filter -E 'level:|status:|voltage:|temperature:|USB powered:|AC powered:'
timeout 6 dumpsys media.camera | filter -i -E 'Number of (normal |public |system )?camera devices|Camera ID:' | head -n 8
timeout 6 dumpsys sensorservice | filter -i -E 'accelerometer|proximity|magnetometer|gyroscope' | head -n 12
timeout 6 dumpsys display | filter -E 'mScreenState=|mDisplayReady|mScreenBrightness=' | head -n 8
timeout 6 dumpsys window | filter -E 'mCurrentFocus=|mFocusedApp=|mBootAnimationStopped=' | head -n 4
timeout 6 getevent -pl | filter -E 'name:|ABS_MT_POSITION_' | head -n 25
for p in init.svc.mediaextractor init.svc.media.swcodec init.svc.vendor.media.omx init.svc.media init.svc.wificond init.svc.vendor.camera-provider-2-4 init.svc.vendor.ril-daemon2 init.svc.vold init.svc.bootanim persist.sys.fuse; do
    echo "$p=$(getprop "$p")"
done
timeout 6 sm list-volumes all | filter '^emulated' | cut -c1-60
echo "debug.sf.latch_unsignaled=$(getprop debug.sf.latch_unsignaled)"
echo "debug.sf.disable_backpressure=$(getprop debug.sf.disable_backpressure)"
echo "debug.sf.enable_gl_backpressure=$(getprop debug.sf.enable_gl_backpressure)"
echo "debug.hwui.use_partial_updates=$(getprop debug.hwui.use_partial_updates)"
timeout 6 dumpsys media.camera | filter -Ei 'Camera [01] |device [01] |facing:|camera [01]:|CONNECTION ERROR|Camera facing|Camera orientation|Device [01] is|version [0-9]|rejected' | cut -c1-148 | head -n 16
timeout 5 dumpsys wifi | filter -E '^Wi-Fi is (enabled|disabled)' | head -n 1
timeout 5 dumpsys bluetooth_manager | filter -E '^[ ]+(state:|enabled:)' | head -n 2
for n in wlan0 rmnet0; do [ -d /sys/class/net/$n ] && echo "$n present"; done
timeout 6 dumpsys SurfaceFlinger | filter -iE '^GLES:|^RenderEngine|^HWC|active config|gl_renderer' | head -n 6
timeout 5 cat /proc/mounts | filter -E '^/dev/fuse |sdcardfs| /storage/emulated' | cut -c1-120 | head -n 6
if [ -r /sdcard/Download/G5309W-R11-TEST/SM-G5309W-R11-01-CHECK-ONLY.zip ]; then
    timeout 5 sha256sum /sdcard/Download/G5309W-R11-TEST/SM-G5309W-R11-01-CHECK-ONLY.zip
else
    echo "No shell access to staged file"
fi
timeout 6 logcat -b main -b system -b crash -d -v brief -t 2600 '*:W' \
  | filter -iE 'mm-camera|mmcamera|Camera[0-9]|QCamera|cameraservice|gralloc|egl_adreno|failed to mount|MediaProvider|vold |FUSE|SurfaceFlinger|BufferQueue|Window Session|Fatal signal|Abort message|FATAL EXCEPTION|[Ww]atchdog|E/AndroidRuntime' \
  | filter -viE 'serial|token|secret|imei|imsi|passw|cookie|ssid|address|android_id|/data/user' | cut -c1-180 | tail -n 50
fresh_wake() {
    if [ "$(cat /sys/class/leds/lcd-backlight/brightness)" != 0 ]; then
        timeout 5 input keyevent KEYCODE_SLEEP
        sleep 2
    fi
    timeout 5 input keyevent KEYCODE_WAKEUP
    sleep 2
}
focus_window() {
    timeout 5 dumpsys window | filter 'mCurrentFocus=' | head -n 1
}
fresh_wake
echo "welcome_panel=$(cat /sys/class/leds/lcd-backlight/brightness)"
timeout 19 screencap -p ctc-test-@RUN@.png
echo "screencap=$?"
echo "welcome_after=$(cat /sys/class/leds/lcd-backlight/brightness)"
focus_window
report_panel() {
    echo "panel_level=$(cat /sys/class/leds/lcd-backlight/brightness) max=$(cat /sys/class/leds/lcd-backlight/max_brightness)"
    echo "panel_setting=$(timeout 4 settings get system screen_brightness)"
    echo "panel_float=$(timeout 4 settings get system screen_brightness_float)"
    echo "panel_mode=$(timeout 4 settings get system screen_brightness_mode)"
    timeout 5 dumpsys display | filter -E 'mScreenState=|mDisplayReadyLocked=|mScreenBrightness=|mScreenOnBlockedBecauseOf' | head -n 7
}
report_panel
if [ "@TEST_LIGHT@" = 1 ] && [ "$(timeout 4 settings get system screen_brightness)" = 102 ] &&
   [ "$(timeout 4 settings get system screen_brightness_mode)" = 0 ] &&
   [ "$(cat /sys/class/leds/lcd-backlight/brightness)" = 102 ] &&
   [ "$(timeout 4 settings get system screen_brightness_float)" = null ]; then
    echo "Testing brightness update and restore"
    trap 'timeout 5 settings put system screen_brightness 102' EXIT
    timeout 5 settings put system screen_brightness 103
    sleep 2
    report_panel
    if timeout 5 settings put system screen_brightness 102; then trap - EXIT; fi
    sleep 2
    report_panel
fi
echo "bootanim_end=$(getprop init.svc.bootanim)"
timeout 5 logcat -b main -d -v brief -t 10000 -s CTCGralloc:W | tail -n 16
report_frames() {
    timeout 6 logcat -b main -b system -d -v brief -t 13500 '*:W' | filter -iE 'dequeueBuffer|switching to fallback|BufferQueue|ReliableSurface|OpenGLRenderer|E/SurfaceFlinger|W/SurfaceFlinger|qdhwcomposer|[Ff]ence.*(timed out|timeout)|HwComposer.*fail|hwc.*[[:space:]]error' | filter -viE 'serial|token|secret|imei|imsi|passw|cookie|ssid|address|android_id|/data/user' | cut -c1-170 | tail -n 27
    timeout 7 dumpsys SurfaceFlinger | filter -iE 'missed frame count|^Display [0-9]+ \(|^  [0-9]+ Hardware Composer|mPropagateBackpressure|^[ ]*(activeBuffer|queued-frames)|^[ ]+BufferQueueLayer|hwc present|refresh-rate|HWC.*enabled' | head -n 24 | cut -c1-120
}
report_frames
if [ "@TEST_UI@" = 1 ]; then
    fresh_wake
    focus_window
    timeout 18 am start -W --user 0 -a android.settings.DISPLAY_SETTINGS | filter -E '^Status:|^Activity:|^WaitTime:|^TotalTime:|^Error:'
    sleep 1
    for i in 1 2 3 4; do
        ui="$(focus_window)"
        [ -n "$ui" ] || ui="$(timeout 5 dumpsys window | filter 'mCurrentFocus=' | head -n 1)"
        case "$ui" in *com.android.settings/*) break;; esac
        fresh_wake
    done
    echo "display_test=$ui"
    case "$ui" in
        *com.android.settings/*)
            timeout 5 input swipe 243 760 243 466 420
            sleep 2
            echo "settings_panel=$(cat /sys/class/leds/lcd-backlight/brightness)"
            timeout 20 screencap -p ctc-settings-@RUN@.png
            echo "settings_screencap=$?"
            timeout 6 input keyevent KEYCODE_BACK
            sleep 2
            focus_window
            report_panel
            report_frames
            if [ "@TEST_WAKE@" = 1 ]; then
                echo "begin_sleep_wake"
                timeout 5 input keyevent KEYCODE_SLEEP
                sleep 5
                report_panel
                timeout 5 input keyevent KEYCODE_WAKEUP
                sleep 3
                timeout 15 screencap -p ctc-wake-@RUN@.png
                echo "wake_screencap=$?"
                focus_window
                report_panel
                report_frames
            fi
            ;;
    esac
fi
if [ "@TEST_SOAK@" = 1 ]; then
    for n in 1 2 3 4 5 6; do
        echo "Storage pass $n"
        cat /proc/uptime
        cat /proc/meminfo | filter -E '^(MemFree|MemAvailable|SwapFree|Committed_AS|CommitLimit):'
        ps -A -o PID,VSZ,RSS,NAME | filter -E '(providers.media.module|rs.media.module|system_server|com.android.systemui|org.lineageos.setupwizard)$' | head -n 7
        timeout 8 sha256sum /sdcard/Download/G5309W-R11-TEST/SM-G5309W-R11-01-CHECK-ONLY.zip
        timeout 6 sm list-volumes all | filter '^emulated' | cut -c1-60
        art_status
        timeout 4 input keyevent KEYCODE_WAKEUP
        sleep 16
    done
    timeout 5 input keyevent KEYCODE_WAKEUP
    sleep 2
    timeout 6 dumpsys window | filter 'mCurrentFocus=' | head -n 1
    report_frames
fi
timeout 6 logcat -b crash -d -v brief -t 300 | filter -E 'Fatal signal|FATAL EXCEPTION|[Cc]aused by:|Abort message|E/AndroidRuntime.*Unable to start' | filter -viE 'serial|token|secret|imei|imsi|passw|cookie|ssid|address|android_id|/data/user' | cut -c1-170 | tail -n 20
cat /proc/uptime
sync
