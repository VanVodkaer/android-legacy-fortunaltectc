#!/system/bin/sh
# Fresh, disposable test disk. The two APKs are fixed, signed offline inputs.
set -eu
[ "$(getprop ro.hardware)" = ctcvirt ]
[ "$(getprop ro.boot.serialno)" = CTCLAB ]
[ "$(getprop ro.product.device)" = ctcvirt64 ]
[ "$(getprop ro.zygote)" = zygote64_32 ]
[ "$(getprop sys.boot_completed)" = 1 ]
cd /data/local/tmp/ctc-lab
ap=/data/local/tmp/ctc-lab-apps
p=org.fcitx.fcitx5.android
ime="$p/.input.FcitxInputMethodService"
testpkg=org.ctclab.typing
[ "$(sha256sum "$ap/TestInput.apk" |cut -d' ' -f1)" = 64e31f0c90b56c5fe205bf6c87c10dfeb7e11ff424354f75f5218e49932fa4e2 ]
if [ -f "$ap/Fcitx64.apk" ];then
    [ "$(sha256sum "$ap/Fcitx64.apk" |cut -d' ' -f1)" = 8e5de1036aea1f55895b39b4fc25a2d563e7b0663fa2708c86598f81768b106d ]
    pm install -t --user 0 "$ap/Fcitx64.apk"
else
    path=$(pm path "$p")
    echo "$path"
    echo "$path" | grep -qE 'package:/(system/)?product/app/Fcitx5/Fcitx5.apk'
fi
pm install -t --user 0 "$ap/TestInput.apk"
settings put secure show_ime_with_hard_keyboard 1
input keyevent KEYCODE_WAKEUP
ime enable --user 0 "$ime"
ime set --user 0 "$ime"
# Let the IME process initialize its dictionaries on the empty /data disk.
# This target has one TCG execution thread shared by four virtual CPUs.
sleep 14
echo "selected=$(settings get secure default_input_method)"
dumpsys package "$p" | grep -E 'versionCode=|primaryCpuAbi=|secondaryCpuAbi=|nativeLibraryDir=' |head -6
am start -W --user 0 -n "$testpkg/.TypeTest"
sleep 6
focused() {
    dumpsys window displays |grep 'mCurrentFocus=' |grep -qF 'org.ctclab.typing/org.ctclab.typing.TypeTest' &&
    dumpsys input_method |grep -E 'mCurId=|mCurMethodId=' |grep -qF "$p/"
}
events() { logcat -d -b main -v raw -s CTCInputTest:I; }
snapshot() {
    screencap -p >"$1.png" || echo capture-failed
    if [ -s "$1.png" ];then sha256sum "$1.png" >"$1.sha256"; fi
}
input_stats() {
    dumpsys input_method | grep -E 'mCurId=|mCurMethodId=|mInputShown=|mShowRequested=|mCurClient=' |head -7
    dumpsys window displays |grep -E 'mCurrentFocus|mFocusedApp'|head -3
    dumpsys activity processes "$p" |grep -Ei 'ProcessRecord|abi=|instructionSet|\.android|Process #|appZygote' |head -18
    ps -A -o PID,NAME,ARGS |grep 'org.fcitx.fcitx5.android' |head -4
    events |tail -24
}
tries=30
keyboard_top() {
    events | sed -n 's/^visible bottom=\([0-9]*\) width=540 arch=64.*/\1/p' | tail -1
}
while [ "$tries" -gt 0 ]; do
    k=$(keyboard_top)
    if focused;then
        case "$k" in
            [3456][0-9][0-9]) sleep 2; [ "$(keyboard_top)" = "$k" ] && break ;;
            36)
                # No usable inset yet. A cold InputMethodService can attach
                # before its input view has a size. Hide then re-open it.
                case "$tries" in
                    27|11)
                        echo "retry keyboard layout"
                        input keyevent KEYCODE_BACK
                        sleep 4
                        am start -W --user 0 -n "$testpkg/.TypeTest"
                        sleep 3
                        if [ "$(keyboard_top)" = 888 ];then input tap 210 269;fi
                        ;;
                    19)
                        echo "re-create local input test after cold initialization"
                        dumpsys window windows | grep -E 'Window #.*InputMethod|m.*Frame.*540' |head -12 || true
                        am force-stop --user 0 "$testpkg"
                        sleep 5
                        am start -W --user 0 -n "$testpkg/.TypeTest"
                        sleep 5
                        ;;
                esac ;;
            888) if [ "$tries" -eq 25 ] || [ "$tries" -eq 15 ] || [ "$tries" -eq 7 ]; then input tap 210 269; fi ;;
        esac
    fi
    sleep 3
    tries=$((tries-1))
done
input_stats
snapshot keyboard
focused
# This Fcitx version switches to a hardware keyboard as soon as a physical
# character key is pressed. Stay entirely in its touchscreen mode.
[ "$tries" -gt 0 ]
echo "keyboard top=$k"
top=$((k+66))
tap() {
    y=$((top + (888-top)*(2*$2 + 1)/8))
    [ "$y" -le 888 ] && [ "$y" -gt "$top" ]
    input tap "$1" "$y"
    sleep 1
}
type_nihao() {
    tap 378 2
    tap 405 0
    tap 324 1
    tap 55 1
    tap 459 0
    sleep 2
    snapshot "$1"
    tap 284 3
    sleep 4
}
# Fcitx 112 starts on English on a fresh /data disk. Switch via the globe
# before entering any sample text. Re-open just our empty field if the first
# key was ignored or a different input method had been active at startup.
tap 162 3
sleep 3
focused
type_nihao first
for retry in 1 2; do
    if events |grep -q PINYIN_COMMIT_OK;then break;fi
    echo "restarting the local test field after language selection, attempt $retry"
    events |tail -14
    focused
    am force-stop --user 0 "$testpkg"
    sleep 3
    am start -W --user 0 -n "$testpkg/.TypeTest"
    sleep 5
    tries=16
    while [ "$tries" -gt 0 ];do
        if focused && [ "$(keyboard_top)" = "$k" ];then sleep 2; [ "$(keyboard_top)" = "$k" ] && break;fi
        if [ "$tries" = 9 ] && focused;then input tap 211 271;fi
        sleep 3
        tries=$((tries-1))
    done
    [ "$tries" -gt 0 ]
    if [ "$retry" = 1 ];then tap 162 3; sleep 4;fi
    focused
    type_nihao second
done
input_stats
snapshot chinese
events |grep -q 'PINYIN_COMMIT_OK'
echo CTC_IME_COMMITTED

