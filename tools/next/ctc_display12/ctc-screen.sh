#!/system/bin/sh
# Fixed diagnostics, no parameters. This image has its own blank /data and no radio.
umask 077
export PATH=/system/bin
[ "$#" -eq 0 ] || exit 40
[ "$(getprop ro.hardware)" = qcom ] || exit 41
[ "$(getprop ro.product.system.device)" = fortunaltectc ] || exit 42
[ "$(getprop ro.build.version.sdk)" = 32 ] || exit 43
[ "$(getprop ro.zygote)" = zygote32 ] || exit 44
[ "$(getprop ro.radio.noril)" = true ] || exit 45
[ "$(id -u)" = 2000 ] || exit 46
[ -x /system/bin/ctc-gray ] || exit 47
file=/data/local/tmp/ctc-screen-e1.txt
[ ! -e "$file" ] && [ ! -L "$file" ] || exit 48
set -C
exec 3>"$file" || exit 49
set +C
exec >&3 2>/dev/null
# One format throughout. Tags are fixed and all payloads are decimal integers.
tick() {
    read up rest </proc/uptime
    ticksec=$((${up%%.*}+0))
}
service_state() {
    case "$(getprop init.svc."$1")" in
        running) echo 1;;
        restarting) echo 2;;
        stopped) echo 0;;
        *) echo -1;;
    esac
}
led() {
    timeout -k 2 4 logcat -b main -d -v raw -s CtcPanel:I |
    awk '/^led [0-9]+ -?[0-9]+ -?[0-9]+ [0-9]+$/ && NF==5 && $2>=0 && $2<=3600 && $3>=-255 && $3<=255 && $4>=-255 && $4<=255 && $5<=460 {
       s=$2; led=$3; maximum=$4; n=$5; seen=1; if(led==0) dark++; if(led>0) lit++
    } END {if(seen) printf "led %d %d %d %d %d %d\n",s,led,maximum,n,dark,lit; else print "led -1 -1 -1 -1 0 0"}'
}
base() {
    tick
    ready=0
    [ "$(getprop sys.boot_completed)" = 1 ] && ready=1
    echo "time $ticksec $ready $(service_state surfaceflinger) $(service_state vendor.hwcomposer-2-1) $(service_state light-hal-2-0) $(service_state bootanim) $(service_state zygote) $(service_state ctc-led-read)"
    awk '/^MemAvailable:/ {m=$2} /^SwapTotal:/ {t=$2} /^SwapFree:/ {f=$2} END {printf "ram %d %d %d\n",m,t,f}' /proc/meminfo
    led
}
stats() {
    timeout -k 2 7 dumpsys -t 5 power |
    awk 'BEGIN {w=-1;d=-1}/mWakefulness=/ {w=($0~/=Awake/ ? 1 : ($0~/=Asleep/ ? 0 : 2))}
      /Display Power: state=/ {d=($0~/=ON/ ? 1 : ($0~/=OFF/ ? 0 : 2))}
      END {printf "power %d %d\n",w,d}'
    timeout -k 2 8 dumpsys -t 6 display |
    awk -F= 'BEGIN {s=-1;b=-1;r=-1;f=-1;d=-1;u=-1;a=-1;o=-1}
       /mScreenState=/ {s=($2=="ON" ? 1 : ($2=="OFF" ? 0 : 2))}
       /mScreenBrightness=/ && $2~/^[0-9.]+$/ {b=int($2*1000+0.5)}
       /mScreenReady=/ {r=($2=="true")}
       /mColorFadeLevel=/ {f=int($2*1000+0.5)}
       /mDisplayReadyLocked=/ {d=($2=="true")}
       /mBacklightAdapter=/ {u=($0~/useSurfaceControl=true/)}
       /mBrightnessReason=/ {a=($2~/manual/ ? 1 : ($2~/automatic/ ? 2 : 0))}
       /mPendingScreenOnUnblocker=/ {o=($2!="null")}
       END {printf "display %d %d %d %d %d %d %d %d\n",s,b,r,f,d,u,a,o}'
    timeout -k 2 5 dumpsys -t 4 lights |
    awk 'BEGIN {b=-1;h=-1}
      /Service: hidl/ {h=1} /Service: aidl/ {h=2}
      /Light id=0 / && /color=[a-fA-F0-9]+$/ {n=tolower(substr($0,length($0)-1));b=(index("0123456789abcdef",substr(n,1,1))-1)*16+index("0123456789abcdef",substr(n,2,1))-1}
      END {printf "lights %d %d\n",h,b}'
    timeout -k 2 6 dumpsys -t 5 window windows |
    awk 'BEGIN {w=-1}
      /mCurrentFocus=/ {w=($0~/=null/ ? 0 : ($0~/[Ss]etup[Ww]izard|WelcomeActivity/ ? 1 : ($0~/launcher|Launcher|trebuchet/ ? 2 : ($0~/systemui|SystemUI|StatusBar/ ? 3 : 4))))}
      /isOnScreen=true/ {s++} /isVisible=true/ {v++}
      END {printf "window %d %d %d\n",w,s,v}'
    timeout -k 2 8 dumpsys -t 6 SurfaceFlinger |
    awk 'BEGIN {g=0;p=-1}
      /^GLES:/ {g=($0~/Adreno/ ? 1 : 2)}
      /Power mode:/ {p=($0~/Power mode: On/ ? 1 : 0)}
      /composition type=DEVICE/ {h++} /composition type=CLIENT/ {c++}
      /[Ss]etup[Ww]izard|WelcomeActivity/ {u++} /[Bb]oot[Aa]nimation/ {a++}
      END {printf "gpu %d %d %d %d %d %d\n",g,p,h,c,u,a}'
}
errors() {
    timeout -k 2 6 logcat -b main -b system -b crash -d -v brief -t 2000 |
    awk '{x=tolower($0)}
     /Light HAL Ready/ {r++}
     /Failed to open.*(backlight|brightness)/ {f++}
     x~/avc:.*denied/ && x~/sysfs_leds|hal_light|backlight|brightness/ {l++}
     x~/avc:.*denied/ && x~/graphics|composer|mdss|kgsl|gralloc|surfaceflinger/ {g++}
     x~/^e\/.*(hwc|hwcomposer|composer|gralloc|mdss|overlay|kgsl|egl|gpu|adreno)/ {h++}
     x~/^e\/.*(display|surfaceflinger|surfacecontrol|fence)/ {s++}
     x~/^e\/.*(light|brightness)/ {b++}
     x~/^e\/.*(power|input|windowmanager)/ {w++}
     x~/timed out.*(display|screen|frame|fence|composer)/ {d++}
     x~/^e\/.*(fatal exception|fatal signal)/ {j++}
     x~/displayed.*(setupwizard|welcomeactivity)/ {y++}
     x~/setpowermode/ {p++}
     x~/failed.*(buffer|present|validate|composition|overlay)/ {v++}
     END {printf "errors %d %d %d %d %d %d %d %d %d %d %d %d %d\n",r,f,l,g,h,s,b,w,d,j,y,p,v}'
}
sample() {
    echo "phase $1"
    base
    stats
    errors
    # No intermediate file and no encoded or raw pixels in the output.
    timeout -k 2 9 screencap | /system/bin/ctc-gray
    ret=$?
    echo "pipe $ret"
    led
}
tick
en=0
[ "$(getenforce)" = Enforcing ] && en=1
echo "start $ticksec $en"
i=0
while [ "$i" -lt 85 ]; do
    base
    [ "$ready" -eq 1 ] && break
    [ "$((i%5))" -ne 1 ] || errors
    i=$((i+1))
    sleep 7
done
[ "$ready" -eq 1 ] || exit 50
sample 0
# Standard device controls only. Initial observation precedes any adjustment.
timeout -k 2 8 settings put system screen_off_timeout 300000
echo "result 1 $?"
timeout -k 2 8 input keyevent 224
echo "result 2 $?"
sleep 3
sample 1
timeout -k 2 8 cmd display set-brightness 0.57
echo "result 3 $?"
sleep 4
sample 2
timeout -k 2 8 cmd display set-brightness 0.71
echo "result 4 $?"
sleep 4
sample 3
i=4
while [ "$i" -lt 20 ]; do
    sleep 14
    sample "$i"
    i=$((i+1))
done
tick
echo "done $ticksec"
