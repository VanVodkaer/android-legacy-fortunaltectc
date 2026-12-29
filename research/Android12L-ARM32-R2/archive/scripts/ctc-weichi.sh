#!/system/bin/sh
# 仅在隔离的 QEMU ARMv7 虚拟机内对已知的签名 APK 执行验收。
set -eu
[ "$(getprop ro.hardware)" = ctcvirt ]
[ "$(getprop ro.boot.serialno)" = CTCLAB ]
[ "$(getprop ro.product.device)" = fortunaltectc ]
[ "$(getprop ro.zygote)" = zygote32 ]
[ "$(getprop sys.boot_completed)" = 1 ]
cd /data/local/tmp/ctc-lab
apk=/data/local/tmp/ctc-lab-apps/WeichiARMv7.apk
pkg=org.ctclab.bits.armv7
[ "$(sha256sum "$apk"|cut -d' ' -f1)" = 1accb5fb143c0c844370be29fa555725ac69a3b36ed0f1042af85ad7dc42b486 ]
sha256sum "$apk"
pm install -t --user 0 "$apk"
input keyevent KEYCODE_WAKEUP
am start -W --user 0 -n "$pkg/org.ctclab.bits.Main"
sleep 5
focused(){
    dumpsys window displays|grep 'mCurrentFocus='|grep -qF 'org.ctclab.bits.armv7/'
}
capture(){
    focused
    screencap -p >"$1.png"
    [ -s "$1.png" ]
    sha256sum "$1.png" >"$1.sha256"
    uiautomator dump --compressed "/data/local/tmp/ctc-lab/$1.xml"
    grep -q 'package="org.ctclab.bits.armv7"' "$1.xml"
    grep -q 'text="本机 ARMv7"' "$1.xml"
    focused
}
dumpsys package "$pkg" | grep -E 'primaryCpuAbi=|versionCode=|nativeLibraryDir=' |head -6
dumpsys activity processes "$pkg" |grep -E 'mRequiredAbi=|instructionSet='|head -6
capture weichi
grep -q 'text="0000 0001 0000 0000"' weichi.xml
echo 'WEICHI_NATIVE_INITIAL=4294967296'
bounds=$(sed -n 's/.*text="最大值"[^>]*bounds="\[\([0-9]*\),\([0-9]*\)\]\[\([0-9]*\),\([0-9]*\)\]".*/\1 \2 \3 \4/p' weichi.xml)
set -- $bounds
[ "$#" -eq 4 ]
[ "$1" -ge 1 ] && [ "$3" -le 540 ] && [ "$2" -ge 36 ] && [ "$4" -le 920 ] || exit 13
focused
input tap "$((($1+$3)/2))" "$((($2+$4)/2))"
sleep 2
capture maximum
grep -q 'text="FFFF FFFF FFFF FFFF"' maximum.xml
grep -q 'text="18446744073709551615"' maximum.xml
echo 'WEICHI_NATIVE_MAX=18446744073709551615'
am force-stop --user 0 "$pkg"
