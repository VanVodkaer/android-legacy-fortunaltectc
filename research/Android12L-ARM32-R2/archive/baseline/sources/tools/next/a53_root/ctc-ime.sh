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
    pm path "$p" | grep -qE 'package:/(system/)?product/app/Fcitx5/Fcitx5.apk'
fi
pm install -t --user 0 "$ap/TestInput.apk"
settings put secure show_ime_with_hard_keyboard 1
input keyevent KEYCODE_WAKEUP
ime enable --user 0 "$ime"
ime set --user 0 "$ime"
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
tries=4
while [ "$tries" -gt 0 ]; do
    focused && events | grep -E 'visible bottom=[3456][0-9]{2} width=540 arch=64' >/dev/null && break
    sleep 3
    tries=$((tries-1))
done
input_stats
snapshot keyboard
focused
input text nihao
sleep 2
input keyevent KEYCODE_SPACE
sleep 3
if ! events |grep -q PINYIN_COMMIT_OK;then
    echo "testing soft keys"
    k=$(events|sed -n 's/^visible bottom=\([3456][0-9][0-9]\) width=540 arch=64.*/\1/p'|tail -1)
    if [ -n "$k" ];then
        focused
        input keyevent KEYCODE_MOVE_END
        input keyevent 67 67 67 67 67 67 67
        top=$((k+66))
        tap() {
            y=$((top + (960-top)*(2*$2 + 1)/8))
            [ "$y" -le 926 ] || y=926
            input tap "$1" "$y"
        }
        tap 378 2
        tap 405 0
        tap 324 1
        tap 55 1
        tap 459 0
        tap 271 3
        sleep 4
    fi
fi
input_stats
snapshot chinese
events |grep -q 'PINYIN_COMMIT_OK'
echo CTC_IME_COMMITTED

