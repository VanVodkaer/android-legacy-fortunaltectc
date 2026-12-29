# Measuring the bottom inset is insufficient while the input method is cold.
# Look for bright glyphs on a dark keyboard row of the disposable 540x960 VM.
# screencap emits four 32-bit header fields followed by packed RGBA rows.
keys_painted() {
    local scratch=.ctc-virtual-keyboard-raw
    screencap >"$scratch" || return 1
    if [ "$(stat -c %s "$scratch")" != 2073616 ];then
        echo "unexpected raw frame size"
        return 1
    fi
    local sample=$(od -A n -v -t u1 -j 1663216 -N 10800 "$scratch" | awk '
      { for (i=1;i<=NF;i++) { if ((n%4)==0) { if ($i<120) dark++; if ($i>195) light++ } n++ } }
      END { print n+0, dark+0, light+0 }')
    set -- $sample
    echo "key-row bytes=$1 dark=$2 light=$3"
    [ "$1" -eq 10800 ] && [ "$2" -gt 1500 ] && [ "$3" -gt 60 ]
}
await_keys() {
    local tries_left=18
    while [ "$tries_left" -gt 0 ]; do
        if focused && [ "$(keyboard_top)" = "$k" ] && keys_painted;then
            echo KEYS_PAINTED
            return 0
        fi
        if [ "$tries_left" -eq 11 ] && focused;then
            echo "Reopen local field after cold keyboard layout"
            am force-stop --user 0 "$testpkg"
            sleep 4
            am start -W --user 0 -n "$testpkg/.TypeTest"
            sleep 4
        fi
        tries_left=$((tries_left-1))
        sleep 3
    done
    return 1
}
await_keys
