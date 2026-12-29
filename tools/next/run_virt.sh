#!/bin/bash
# Runs a read-only virtual guest, with no phone, no network and no USB forwarding.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
case "${1:-kernel}" in kernel|arm32|arm64) target=${1:-kernel};;*)exit 2;;esac
case "${2:-java}" in java|native) mode=${2:-java};;*)exit 2;;esac
cd "$LAB/arm64"
d="$PWD/virt-$target-$mode"
img="$PWD/linux/arch/arm64/boot/Image"
machine="virt,gic-version=2"
flags="console=ttyAMA0 earlycon=pl011,0x09000000 panic=2 rdinit=/init loglevel=5"
compat=()
expected="6.18.71-ctc-a53-lab"
build_flags=()
if [ "${BOARD64:-0}" = 1 ];then
    test "${OEM:-0}" = 0
    d="$LAB/mainline-rev11/virt-$target-$mode"
    img="$LAB/mainline-rev11/out/arch/arm64/boot/Image"
    expected="6.18.71-ctc-rev11-lab"
    build_flags=(-DCTC_BOARD64_CHECK)
    if [ "${IIO_MOCK:-0}" = 1 ];then
        test "$target" = kernel
        d="$d-mock"
        flags="${flags%loglevel=5}loglevel=7"
        build_flags+=(-DCTC_IIO_MOCK)
    fi
    if [ "${QUOTA_TEST:-0}" = 1 ];then
        test "$target" != kernel
        build_flags+=(-DCTC_CHECK_QUOTA)
    fi
fi
if [ "${OEM:-0}" = 1 ] || [ "${OEM:-0}" = 2 ];then
    img="$PWD/out-virt310/arch/arm64/boot/Image"
    d="$PWD/oem-$target-$mode"
    machine="virt,gic-version=2,highmem=off"
    flags="console=ttyAMA0,115200 earlyprintk=pl011,0x9000000 rdinit=/init panic=2 loglevel=6"
    compat=(-global virtio-mmio.force-legacy=true)
    expected="3.10.28-ctc64-lab"
    if [ "$OEM" = 2 ];then
        img="$PWD/out-generic310/arch/arm64/boot/Image"
        d="$PWD/generic310-$target-$mode"
    fi
fi
ccflags=()
if [ -n "${REV11_RUNTIME:-}" ];then
    test "${OEM:-0}" = 2 -a "${BOARD64:-0}" = 0
    [[ "$REV11_RUNTIME" =~ ^generic[0-9]+$ && "${RUN_ID:-0}" =~ ^[0-9]+$ ]]
    img="$LAB/native64/$REV11_RUNTIME/arch/arm64/boot/Image"
    cfg="$LAB/native64/$REV11_RUNTIME/.config"
    grep -qx 'CONFIG_ARCH_VEXPRESS=y' "$cfg"
    grep -qx '# CONFIG_ARCH_MSM is not set' "$cfg"
    expected="3.10.28-ctc64-rev11-lab"
    flags="$flags ctc_qemu_check=rev11"
    d="$LAB/native64/qemu-$REV11_RUNTIME-$RUN_ID-$target-$mode"
    build_flags+=(-DCTC_REV11_RUNTIME)
    ccflags+=(-DCTC_REV11_RUNTIME)
fi
if [ -n "${CONTROL_IMAGE:-}" ];then
    test -f "$CONTROL_IMAGE" -a ! -L "$CONTROL_IMAGE"
    case $(realpath "$CONTROL_IMAGE") in "$TOP"/*) ;; *)exit 3;; esac
    d="$d-ctc"
fi
if [ "${VENDOR32_CHECK:-0}" = 1 ];then
    test "$target" = arm32 -a -n "${CONTROL_IMAGE:-}"
    d="$d-hal${VENDOR_SDK:-32}"
    build_flags+=(-DCTC_CHECK_VENDOR)
fi
if [ -n "${REV11_RUNTIME:-}" ];then test ! -e "$d"; fi
mkdir -p "$d"/root/{dev,proc,sys,g}
boot=()
if [ "$target" != kernel ];then
    system_image=${CONTROL_IMAGE:-$PWD/control/$target/system.img}
    test -f "$system_image"
    boot=(-drive "if=none,id=system,format=raw,readonly=on,file=$system_image" -device virtio-blk-device,drive=system)
fi
cd "$d"
if [ -n "${REV11_RUNTIME:-}" ];then
    uapi="$LAB/native64/tree/drivers/staging/android/uapi"
    aarch64-linux-gnu-gcc --sysroot="$LHOST" -march=armv8-a -O2 -Wall -Wextra -Werror -static -s -I"$uapi" "$src/virt_binder_pair.c" -o root/pair64
    arm-linux-gnueabi-gcc --sysroot="$TOP/cross" -march=armv7-a -marm -mfloat-abi=soft -O2 -Wall -Wextra -Werror -static -s -I"$uapi" "$src/virt_binder_pair.c" -o root/pair32
fi
if [ "${VENDOR32_CHECK:-0}" = 1 ];then
    cp "$LAB/arm32/run-hal/root/ctc-hal" root/ctc-hal
    readelf -h root/ctc-hal |grep -q 'Machine: *ARM'
fi
aarch64-linux-gnu-gcc --sysroot="$LHOST" -march=armv8-a -Wall -Wextra -O2 -static -s "${build_flags[@]}" "$src/virt_check.c" -o root/init
if [ "${BOARD64:-0}" = 1 ];then
    aarch64-linux-gnu-gcc --sysroot="$LHOST" -march=armv8-a -Wall -Wextra -Werror -O2 -static -s \
        -I"$LAB/mainline-rev11" "$src/check_panel.c" -o root/ctc-panel-test
fi
arm-linux-gnueabi-gcc --sysroot="$TOP/cross" -DCOMPAT_CHECK "${ccflags[@]}" -march=armv7-a -marm -mfloat-abi=soft -Wall -Wextra -O2 -static -s "$src/virt_check.c" -o root/compat
if [ "$mode" = java ] && [ "$target" != kernel ];then
    jdk="$LAB/los19/prebuilts/jdk/jdk11/linux-x86"
    "$jdk/bin/javac" --release 8 -g:none -d . "$src/CtcRuntime.java"
    "$jdk/bin/java" -cp "$WORK/work/sdk/tools/lib/d8.jar" com.android.tools.r8.D8 --min-api 30 --lib "$WORK/work/sdk/platform/android.jar" --output root/test.jar CtcRuntime.class
fi
file root/{init,compat}
(cd root;find . -print0|LC_ALL=C sort -z |cpio --null -o --format=newc --owner=0:0 --reproducible |gzip -n -1 >../initramfs.gz)
python3 "$src/qemu_console.py" "${VM_LIMIT:-200}" qemu-system-aarch64 -L "$LHOST/usr/share/qemu" \
    -nodefaults -no-user-config -no-reboot -nic none -display none -serial stdio -monitor none \
    -machine "$machine" "${compat[@]}" -accel tcg,thread=multi -cpu cortex-a53 -smp 4 -m 1024M \
    -kernel "$img" -initrd "$d/initramfs.gz" "${boot[@]}" \
    -append "$flags" 2>&1 |tee "$d/console.log"
grep -Fq "GUEST $expected aarch64 cpus=4" console.log
grep -Fq 'NATIVE word=64 binder=8 ok=1' console.log
grep -Fq 'NATIVE word=32 binder=8 ok=1' console.log
if [ -n "${REV11_RUNTIME:-}" ];then
    grep -Fq 'FILTER word=32 getpid=allowed getppid=EPERM PASS' console.log
    grep -Fq 'FILTER word=64 getpid=allowed getppid=EPERM PASS' console.log
    grep -Fq 'ZRAM synthetic_pages=512 bytes=2097152 PASS' console.log
    grep -Fq 'BINDER_PAIR client=32 service=64 transactions=128' console.log
    grep -Fq 'BINDER_PAIR client=64 service=32 transactions=128' console.log
fi
if [ "${BOARD64:-0}" = 1 ];then
    grep -Fq 'PANEL_SEQUENCE_OK on=26 off=2 errors=28 brightness=256' console.log
    test "$(grep -c '^REGISTERED .*=[1]' console.log)" = 3
    if [ "${IIO_MOCK:-0}" = 1 ];then
        grep -Fq 'CTC_I2C_MOCK ID=0x41 accepted, ID=0x34 rejected, invalid writes=0' console.log
        grep -Fq 'IIO_K2HH raw=3 scale=3 rate=100 PASS' console.log
    fi
    if [ "${QUOTA_TEST:-0}" = 1 ];then
        grep -Fq 'ipv4 before=8192 after=8161 diff=31 removed=1' console.log
        grep -Fq 'ipv6 before=8192 after=8141 diff=51 removed=1' console.log
    fi
fi
if [ "$target" != kernel ];then
    bits="${target#arm}"
    grep -Fq 'CTC_SHELL_STARTED' console.log
    grep -Fq "ro.system.build.version.sdk=${VENDOR_SDK:-32}" console.log
    grep -Fq "ANDROID read_only=1 arch=$bits" console.log
    if [ "$mode" = java ];then grep -Fq "bits=$bits result=2096128 PASS" console.log;fi
fi
if [ "${VENDOR32_CHECK:-0}" = 1 ];then
    grep -Fq 'BIONIC_SUMMARY ok=12 total=12' console.log
    grep -Fq 'CAMERA_DAEMON_LINKER_LIST failed=0' console.log
    test "$(grep -c '^BIONIC_LOAD .* HMI=1 RIL_Init=0 OK' console.log)" = 8
    test "$(grep -c '^BIONIC_LOAD .* HMI=0 RIL_Init=1 OK' console.log)" = 2
fi
if [ "${OEM:-0}" = 2 ];then
    grep -Fq 'LEGACY_NET loopback=ok tag=ok untag=ok stats_header=ok owner=ipv4,ipv6 quota2=ipv4,ipv6' console.log
fi
grep -Fq 'RESULT PASS' console.log
echo "PASS $target $mode"

