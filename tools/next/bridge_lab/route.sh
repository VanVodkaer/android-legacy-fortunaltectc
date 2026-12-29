if [ -s "$ap/Route.apk" ]; then
    [ "$(getprop ro.product.device)" = ctcvirt64 ] || exit 92
    [ "$(uname -r)" = 3.10.28-ctc64-rev11-virt ] || exit 92
    [ "$(getprop ro.zygote)" = zygote64_32 ] || exit 92
    route_test(){
        echo "audio_hal=$(getprop init.svc.vendor.audio-hal)"
        echo "swcodec=$(getprop init.svc.media.swcodec)"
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

