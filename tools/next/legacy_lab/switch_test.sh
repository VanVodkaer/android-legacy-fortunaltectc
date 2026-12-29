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
    echo "PROFILE $(getprop sys.lmk.minfree_levels)"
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

