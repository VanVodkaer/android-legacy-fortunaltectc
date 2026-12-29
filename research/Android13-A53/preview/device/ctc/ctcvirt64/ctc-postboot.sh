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
        persist.sys.timezone persist.sys.locale
    do
        echo "$p=$(getprop "$p")"
    done
    echo "selinux=$(getenforce)"
    echo "kernel=$(uname -r)"
    echo "machine=$(uname -m)"
    echo "memory=$(head -1 /proc/meminfo)"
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
} >identity.txt 2>issues.txt
sleep 5
dumpsys window displays 2>>issues.txt | grep -E 'mCurrentFocus|mFocusedApp|DisplayFrames' | head -5 >display.txt
# Take one synthetic guest screen, without launching any app or camera.
screencap -p >display.png 2>>issues.txt
if [ -s display.png ];then sha256sum display.png >display.sha256; fi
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
            logcat -d -b main -v raw -s CtcAppCheck:I
            dumpsys window displays | grep -E 'mCurrentFocus|mFocusedApp' | head -3
            dumpsys package "$pkg" | grep -E 'primaryCpuAbi=|secondaryCpuAbi=|userId=' | head -4
            screencap -p >"app$bits.png"
            if [ -s "app$bits.png" ];then sha256sum "app$bits.png" >"app$bits.sha256"; fi
        } >"app$bits.txt" 2>&1
    done
fi
sync
echo CTC_LAB_PROBE_FINISHED

