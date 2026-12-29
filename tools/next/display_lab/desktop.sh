# The caller already checked the hardware, VM serial and boot state.
# Input is accepted only from three named files on a new guest data disk.
ap=/data/local/tmp/ctc-lab-apps
if [ -f "$ap/Desktop" ];then
    (
        set -e
        [ "$(getprop ro.hardware)" = ctcvirt ]
        [ "$(getprop ro.boot.serialno)" = CTCLAB ]
        [ "$(getprop ro.product.device)" = ctcvirt64 ]
        [ "$(getprop ro.zygote)" = zygote64_32 ]
        [ "$(getprop ro.build.version.sdk)" = 32 ]
        echo CTC_DESKTOP_CONFIG
        for key in ro.system.build.fingerprint ro.vendor.build.fingerprint ro.product.build.fingerprint ro.system_ext.build.fingerprint;do
            test "$(getprop "$key")" = "CTC-Lab/lineage_ctcvirt64/ctcvirt64:12/SQ3A.220705.004/ctcvirt64.r3.20261227:userdebug/test-keys"
        done
        mode=$(cat "$ap/Desktop")
        wm size 540x960 >resolution.txt
        wm size >>resolution.txt
        if [ "$mode" = test ]; then
            dumpsys input >desktop-input.txt 2>&1 || true
        fi
        case "$mode" in
            calculator|test)
                apk="$ap/Weichi64.apk"
                test "$(sha256sum "$apk" |cut -d' ' -f1)" = b09f994527ef1c468aa3ed5e8594e000473ef44e6ae7ba04240cf2dfbc517bc0
                pm install -t --user 0 "$apk" >desktop.txt
                am start -W --user 0 -n org.ctclab.bits/.Main >>desktop.txt
                await_foreground 'org.ctclab.bits/' || exit 24
                ;;
            typing)
                apk="$ap/TestInput.apk"
                test "$(sha256sum "$apk" |cut -d' ' -f1)" = 64e31f0c90b56c5fe205bf6c87c10dfeb7e11ff424354f75f5218e49932fa4e2
                pm install -t --user 0 "$apk" >desktop.txt
                settings put secure show_ime_with_hard_keyboard 1
                ime enable --user 0 org.fcitx.fcitx5.android/.input.FcitxInputMethodService >>desktop.txt
                ime set --user 0 org.fcitx.fcitx5.android/.input.FcitxInputMethodService >>desktop.txt
                sleep 16
                am start -W --user 0 -n org.ctclab.typing/.TypeTest >>desktop.txt
                await_foreground 'org.ctclab.typing/' || exit 24
                # The first IME can report an inset while its window is still
                # blank. A cold boot has no previous dictionaries or settings.
                # Examine only our blank disposable input demo. Never send Back
                # or switch a language before handing control to the user.
                keys_present() {
                    f=.ctc-lab-keys
                    screencap >"$f" || return 1
                    case $(stat -c %s "$f") in
                        2073616) w=540 ;;
                        2088976) w=544 ;;
                        *) return 1 ;;
                    esac
                    sample=$(od -A n -v -t u1 -j "$((16+642*w*4))" -N "$((w*48))" "$f" | awk '
                        {for(i=1;i<=NF;i++) {if(n%4==0){if($i<103) dark++; if($i>193) light++} n++}}
                        END {print dark+0,light+0}')
                    set -- $sample
                    echo "key row dark=$1 light=$2" >>desktop.txt
                    [ "$1" -gt 3800 ] && [ "$2" -gt 220 ]
                }
                echo CTC_DESKTOP_WAIT_IME
                n=0
                while [ "$n" -lt 15 ];do
                    if keys_present;then
                        sleep 6
                        if keys_present;then break;fi
                    fi
                    if [ "$n" = 4 ] || [ "$n" = 9 ];then
                        echo CTC_DESKTOP_REOPEN
                        am force-stop --user 0 org.ctclab.typing
                        sleep 3
                        am start -W --user 0 -n org.ctclab.typing/.TypeTest >>desktop.txt
                        await_foreground 'org.ctclab.typing/' || exit 24
                    fi
                    sleep 3
                    n=$((n+1))
                done
                rm -f .ctc-lab-keys
                [ "$n" -lt 15 ] || exit 25
                echo CTC_DESKTOP_KEYS_PAINTED
                ;;
            setup)
                await_foreground 'org.lineageos.setupwizard/' || exit 24
                ;;
            *) exit 23 ;;
        esac
        sleep 5
        sync
        echo CTC_DESKTOP_READY
        if [ "$mode" = test ];then
            sleep 12
            count=0
            while [ "$count" -lt 6 ];do
                uiautomator dump --compressed "/data/local/tmp/ctc-lab/desktop.xml" >>desktop.txt 2>&1 || true
                if grep -q 'text="18446744073709551615"' desktop.xml &&
                   grep -q 'text="FFFF FFFF FFFF FFFF"' desktop.xml &&
                   grep -q 'text="原生 ARM64"' desktop.xml;then
                    sync
                    echo CTC_DESKTOP_TOUCH_OK
                    exit 0
                fi
                count=$((count+1))
                sleep 5
            done
            exit 29
        fi
    )
    ret=$?
    echo "CTC_DESKTOP_EXIT=$ret"
    sync
    echo CTC_LAB_PROBE_FINISHED
    exit "$ret"
fi
