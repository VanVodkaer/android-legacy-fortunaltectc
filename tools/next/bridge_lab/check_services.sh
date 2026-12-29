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

