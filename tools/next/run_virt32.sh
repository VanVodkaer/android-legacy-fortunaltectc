#!/bin/bash
# 1 GiB, virtual ARMv7 platform, no NIC/USB, read-only Android image.
set -eu -o pipefail
src=$(cd "$(dirname "$0")" && pwd)
mode="${1:-kernel}"
cd "$LAB/arm32"
d="$PWD/run-$mode"
args=()
case "$mode" in
kernel) ;;
control) system="$LAB/arm64/control/arm32/system.img";;
ctc|net|hal) system="${CONTROL_IMAGE:?}";;
*) exit 2;;
esac
if [ "$mode" != kernel ];then
    test -s "$system" -a -f "$system" -a ! -L "$system"
    case $(realpath "$system") in "$TOP"/*) ;; *)exit 3;; esac
    args=(-drive "file=$system,if=none,id=system,format=raw,readonly=on" -device virtio-blk-device,drive=system)
fi
img="$PWD/out-fixed/arch/arm/boot/zImage"
test -s "$img"
mkdir -p "$d"/root/{dev,proc,sys,g}
cd "$d"
opts=()
if [ "$mode" = hal ];then
    opts=(-DCTC_CHECK_VENDOR)
    b="$LAB/los19"
    dir="$b/out/soong/.intermediates/bionic/libc"
    a=android_arm_armv8-a
    start="$dir/crtbegin_dynamic/$a/crtbegin_dynamic.o"
    end="$dir/crtend_android/$a/obj/bionic/libc/arch-common/bionic/crtend.o"
    for lib in libc libdl;do
        debugfs -R "cat /system/apex/com.android.runtime/lib/bionic/$lib.so" "$system" >"$lib.so" 2>/dev/null
        readelf -h "$lib.so" | grep -q 'Machine: *ARM'
    done
    inc="$b/bionic/libc"
    "$b/prebuilts/clang/host/linux-x86/clang-r416183b1/bin/clang" \
        --target=armv7a-linux-androideabi30 -nostdlib -fPIE -pie -fuse-ld=lld -Os -Werror -Wall -Wextra \
        -isystem "$inc/include" -isystem "$inc/kernel/uapi" -isystem "$inc/kernel/uapi/asm-arm" \
        -isystem "$inc/kernel/android/uapi" -isystem "$b/bionic/libdl/include" \
        "$start" "$src/virt_hal.c" ./libdl.so ./libc.so "$end" -o root/ctc-hal
    file root/ctc-hal
fi
if [ "$mode" = net ];then
    mkdir -p root/ctc
    g++ -std=c++17 -O2 -Werror -Wall -Wextra "$src/CtcPolicyTest.cpp" -o host-test
    (ulimit -c 0;./host-test)
    opts=(-DCTC_TEST_NETWORK)
fi
arm-linux-gnueabi-gcc --sysroot="$TOP/cross" -march=armv7-a -marm -mfloat-abi=soft -O2 -static -s -Wall -Wextra -DCTC_ARM32_FD "${opts[@]}" "$src/virt_check.c" -o root/init
if [ "$mode" != kernel ] && [ "$mode" != hal ];then
    jdk="$LAB/los19/prebuilts/jdk/jdk11/linux-x86"
    "$jdk/bin/javac" --release 8 -g:none -d . "$src/CtcRuntime.java"
    "$jdk/bin/java" -cp "$WORK/work/sdk/tools/lib/d8.jar" com.android.tools.r8.D8 --min-api 30 --lib "$WORK/work/sdk/platform/android.jar" --output root/test.jar CtcRuntime.class
fi
if [ "$mode" = net ];then touch root/check-net; fi
file root/init
(cd root;find . -print0|LC_ALL=C sort -z|cpio --null -o --format=newc --owner=0:0 --reproducible|gzip -n -1 >../initramfs.gz)
python3 "$src/qemu_console.py" "${VM_LIMIT:-140}" qemu-system-arm -L "$LHOST/usr/share/qemu" \
    -nodefaults -no-user-config -nic none -display none -serial stdio -monitor none -no-reboot \
    -machine virt,gic-version=2,highmem=off -global virtio-mmio.force-legacy=true \
    -accel tcg,thread=multi -cpu "${VCPU:-max}" -m 1024M -smp 4 -kernel "$img" -initrd "$PWD/initramfs.gz" \
    "${args[@]}" -append "console=ttyAMA0,115200 rdinit=/init panic=2 loglevel=7" 2>&1|tee console.log
grep -Fq 'GUEST 3.10.28-ctc32-virt armv7l cpus=4' console.log
grep -Fq 'NATIVE word=32 binder=8 ok=1' console.log
grep -Fq 'LEGACY_NET loopback=ok tag=ok untag=ok stats_header=ok owner=ipv4,ipv6 quota2=ipv4,ipv6' console.log
if [ "$mode" != kernel ];then
    grep -Fq 'CTC_SHELL_STARTED' console.log
    grep -Fq 'ANDROID read_only=1 arch=32' console.log
    if [ "$mode" = hal ];then
        test "$(grep -c '^BIONIC_LOAD .* HMI=1 RIL_Init=0 OK' console.log)" = 8
        test "$(grep -c '^BIONIC_LOAD .* HMI=0 RIL_Init=1 OK' console.log)" = 2
        grep -Fq 'BIONIC_SUMMARY ok=12 total=12' console.log
        grep -Fq 'CAMERA_DAEMON_LINKER_LIST failed=0' console.log
    else
        grep -Fq 'ro.system.build.version.sdk=32' console.log
        grep -Fq 'bits=32 result=2096128 PASS' console.log
    fi
fi
grep -Fq 'RESULT PASS' console.log
grep -Fq 'MEMFD nr=385 modes=plain,sealed size=8192 two_views=ok future_write_seal=ok PASS' console.log
if [ "$mode" = net ];then
    grep -Fq 'ANDROID_RULES unprivileged=2 loopback=12 PASS' console.log
    test "$(grep -c '^POLICY .* PASS' console.log)" = 14
fi
echo "PASS armv7 $mode"

