#!/system/bin/sh
# Global defaults, run once per data volume. Never replace a user's selection.
PATH=/system/bin:/system/xbin
export PATH
read_value() {
    /system/bin/settings get global "$1" 2>/dev/null
}
default_setting() {
    old="$(read_value "$1")" || return 1
    case "$old" in
        null|'')
            /system/bin/settings put global "$1" "$2" >/dev/null 2>&1 || return 1
            [ "$(read_value "$1")" = "$2" ] || return 1
            ;;
        *) ;;
    esac
}
i=0
while [ "$i" -lt 90 ]; do
    v="$(read_value ctc_regional_defaults)"
    case "$v" in
        1) /system/bin/log -t CTCRegion 'v1 already applied'; exit 0 ;;
        null) break ;;
    esac
    i=$((i + 1))
    sleep 2
done
[ "$v" = null ] || exit 1
default_setting captive_portal_http_url http://connect.rom.miui.com/generate_204 || exit 2
default_setting captive_portal_https_url https://connect.rom.miui.com/generate_204 || exit 3
default_setting captive_portal_fallback_url http://connectivitycheck.platform.hicloud.com/generate_204 || exit 4
default_setting captive_portal_other_fallback_urls https://connectivitycheck.platform.hicloud.com/generate_204 || exit 5
default_setting ntp_server ntp.aliyun.com || exit 6
/system/bin/settings put global ctc_regional_defaults 1 >/dev/null 2>&1 || exit 7
[ "$(read_value ctc_regional_defaults)" = 1 ] || exit 8
/system/bin/log -t CTCRegion 'v1 applied, existing choices retained'
exit 0
