if [ -f /data/local/tmp/ctc-lab-apps/Route.apk ]; then
    [ "$(getprop ro.hardware)" = ctcvirt ] || exit 96
    [ "$(uname -r)" = 3.10.28-ctc32-virt ] || exit 96
    verify_outputs(){
        echo "audio_hal=$(getprop init.svc.vendor.audio-hal)"
        echo "swcodec=$(getprop init.svc.media.swcodec)"
        service check media.audio_policy
        service check media.audio_flinger
        pm path org.lineageos.lineagesettings
        sha256sum /system/system_ext/priv-app/LineageSettingsProvider/LineageSettingsProvider.apk
        p=/data/local/tmp/ctc-lab-apps/Route.apk
        sha256sum "$p"
        pm install -t --user 0 "$p" || return 38
        echo "START armeabi-v7a"
        am instrument --abi armeabi-v7a -w -r org.ctclab.route/.Route || return 39
        echo "DONE armeabi-v7a"
        echo FINISHED
    }
    verify_outputs >route.txt 2>&1
    echo "CTC_LAB_ROUTE_RESULT=$?"
fi
