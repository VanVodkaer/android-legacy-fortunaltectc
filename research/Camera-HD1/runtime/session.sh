#!/system/bin/sh
# SPDX-License-Identifier: Apache-2.0
# One foreground, time-limited test. No boot scripts, SELinux policy changes
# or partition updates. The two lower files are only ever read.
set -eu
umask 077

fail() { echo "HD1 refused $1" >&2; exit 1; }
case "$1" in /data/local/tmp/ctc-hd1-[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]) stage="$1";; *) fail path;; esac
test "$2" = live-pair || fail mode
test "$(id -u)" = 0 || fail root
test "$(readlink -f "$stage")" = "$stage" || fail stage
test ! -e "$stage/end" || fail stale
test "$(getprop ro.product.model)" = SM-G5309W || fail model
test "$(getprop ro.product.device)" = fortunaltectc || fail device
test "$(getprop ro.build.version.sdk)" = 32 || fail sdk
test "$(getprop ro.bootloader)" = G5309WKEU1AOI1 || fail bootloader
test "$(getprop sys.boot_completed)" = 1 || fail booting
test "$(getenforce)" = Enforcing || fail labels
service=vendor.camera-provider-2-4
bin=android.hardware.camera.provider@2.4-service
test "$(getprop init.svc.$service)" = running || fail service
pid=$(pidof "$bin") || fail provider
case "$pid" in ''|*[!0-9]*) fail provider-pid;; esac
test -r "/proc/$pid/maps" || fail provider-maps
base=$(readlink -f /vendor/lib)
case "$base" in /system/vendor/lib|/vendor/lib) :;; *) fail layout;; esac
wrapper="$base/hw/camera.msm8916.so"
adapter="$base/camera.device@1.0-impl.so"
w0=ebeed25480268a44adb25f8abfe869ebce31540bdfa2ee768999b42e6dbde923
a0=3d6f7e2a11addae40d8f1e2025f7c79760be51c369276406cf48151c96ccc38f
w1=ec7dd9739744d8a62426555754f6a5b97e0bb9f48e41c6aa802bf3bc588d2a24
a1=16548312b7a6c3238aceac98a13bd2b62944da096be63438ca1c07c83f03db16
check() {
    local sum
    sum=$(sha256sum "$1") || return 1
    test "${sum%% *}" = "$2"
}
mounted() { awk -v p="$1" '$5==p {yes=1} END {exit !yes}' /proc/self/mountinfo; }
test "$(readlink -f "$wrapper")" = "$wrapper" || fail wrapper
test "$(readlink -f "$adapter")" = "$adapter" || fail adapter
check "$wrapper" "$w0" && check "$adapter" "$a0" || fail base
check "$base/hw/camera.vendor.msm8916.so" f0562ec34aca02887d3b58675d1bedb1591a62594ccf4f535b6d014849cb7ca5 || fail blob
check "$base/libOmxVenc.so" 03dbdd466548a6861d5bdbcead30c22c8b6f10c8333586af8b72d982bcfe309d || fail encoder
check /system/lib/libstagefright.so 8b055a20d4751352840e026b5d18933910d1db753a390ee3bb6878c57165002e || fail framework
check "$stage/w.so" "$w1" && check "$stage/a.so" "$a1" || fail payload
! mounted "$wrapper" || fail existing-w
! mounted "$adapter" || fail existing-a
ram="$stage/ram"
test ! -e "$ram" || fail existing-ram
mkdir -m 0700 "$ram"
hw=0
ha=0
mem=0
changed=0
detach() {
    if mounted "$1"; then
        check "$1" "$2" || return 1
        test "$(stat -c '%d:%i' "$1")" = "$(stat -c '%d:%i' "$3")" || return 1
        # The process still maps this exact RAM file. Detach only its bind,
        # then replace the process so no reference to the upper inode survives.
        umount -l "$1" || return 1
    fi
    ! mounted "$1"
}
restart_camera() {
    local prev count cur
    prev=$(pidof "$bin") || prev=0
    setprop ctl.restart "$service" || return 1
    count=0
    while test "$count" -lt 18; do
        sleep 1
        cur=$(pidof "$bin") || cur=0
        if test "$cur" != 0 && test "$cur" != "$prev" &&
           test "$(getprop init.svc.$service)" = running &&
           test -r "/proc/$cur/maps" &&
           grep -q 'camera.device@1.0-impl.so' "/proc/$cur/maps" &&
           grep -q 'camera.msm8916.so' "/proc/$cur/maps"; then
            echo "provider $prev -> $cur"
            return 0
        fi
        count=$((count+1))
    done
    return 1
}
cleanup() {
    result=$?
    trap - EXIT
    trap '' HUP TERM INT PIPE
    set +e
    echo HD1_RESTORING
    restored=1
    if test "$hw" = 1; then detach "$wrapper" "$w1" "$ram/camera.msm8916.so" || restored=0; fi
    if test "$ha" = 1; then detach "$adapter" "$a1" "$ram/camera.device@1.0-impl.so" || restored=0; fi
    check "$wrapper" "$w0" && check "$adapter" "$a0" || restored=0
    if test "$changed" = 1 && test "$restored" = 1; then
        restart_camera || restored=0
    fi
    if test "$mem" = 1 && mounted "$ram"; then umount "$ram" || restored=0; fi
    rmdir "$ram" || restored=0
    if test "$restored" != 1; then echo HD1_CHECK_RESTORE; exit 75; fi
    echo HD1_BASE_FILES_RESTORED
    exit "$result"
}
exec > "$stage/session.log" 2>&1
echo HD1_PREFLIGHT_OK
trap cleanup EXIT
trap 'exit 70' HUP TERM INT
mem=1
mount -t tmpfs -o size=1m,mode=0700,nosuid,nodev tmpfs "$ram" || fail ram
mounted "$ram" || fail no-ram
prepare() {
    local ctx
    ctx=$(ls -Zd "$1" | awk '{print $1}')
    case "$ctx" in u:object_r:vendor_file:s0|u:object_r:vendor_hal_file:s0|u:object_r:vendor_camera_file:s0) :;; *) fail context;; esac
    cat "$2" > "$3"
    chown 0:0 "$3"
    chmod 0644 "$3"
    chcon "$ctx" "$3" || fail context-copy
    test "$(ls -Zd "$3" | awk '{print $1}')" = "$ctx" || fail context-view
    check "$3" "$4" || fail ram-hash
}
prepare "$wrapper" "$stage/w.so" "$ram/camera.msm8916.so" "$w1"
prepare "$adapter" "$stage/a.so" "$ram/camera.device@1.0-impl.so" "$a1"
test "$(pidof "$bin")" = "$pid" || fail provider-changed
test ! -e "$stage/end" || fail cancelled
# The metadata guard goes in first and comes off last.
ha=1
changed=1
mount -o bind "$ram/camera.device@1.0-impl.so" "$adapter" || fail bind-provider
check "$adapter" "$a1" || fail view-provider
hw=1
mount -o bind "$ram/camera.msm8916.so" "$wrapper" || fail bind-wrapper
check "$wrapper" "$w1" || fail view-wrapper
restart_camera || fail restart
running=$(pidof "$bin") || fail hot-provider
check "/proc/$running/root$wrapper" "$w1" && check "/proc/$running/root$adapter" "$a1" || fail namespace
echo HD1_PAIR_READY
count=0
while test ! -e "$stage/end" && test "$count" -lt 420; do
    sleep 1
    count=$((count+1))
    if test $((count%5)) -eq 0; then
        test "$(pidof "$bin")" = "$running" || fail provider-died
    fi
done
