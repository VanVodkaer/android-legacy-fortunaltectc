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
if [ -n "${CONTROL_IMAGE:-}" ];then
    test -f "$CONTROL_IMAGE" && test "${CONTROL_IMAGE:0:1}" = /
    d="$d-ctc"
fi
mkdir -p "$d"/root/{dev,proc,sys,g}
boot=()
if [ "$target" != kernel ];then
    system_image=${CONTROL_IMAGE:-$PWD/control/$target/system.img}
    test -f "$system_image"
    boot=(-drive "if=none,id=system,format=raw,readonly=on,file=$system_image" -device virtio-blk-device,drive=system)
fi
cd "$d"
aarch64-linux-gnu-gcc --sysroot="$LHOST" -march=armv8-a -Wall -Wextra -O2 -static -s "$src/virt_check.c" -o root/init
arm-linux-gnueabi-gcc --sysroot="$TOP/cross" -DCOMPAT_CHECK -march=armv7-a -marm -mfloat-abi=soft -Wall -Wextra -O2 -static -s "$src/virt_check.c" -o root/compat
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
if [ "$target" != kernel ];then
    bits="${target#arm}"
    grep -Fq 'CTC_SHELL_STARTED' console.log
    grep -Fq 'ro.system.build.version.sdk=32' console.log
    grep -Fq "ANDROID read_only=1 arch=$bits" console.log
    if [ "$mode" = java ];then grep -Fq "bits=$bits result=2096128 PASS" console.log;fi
fi
if [ "${OEM:-0}" = 2 ];then
    grep -Fq 'LEGACY_NET loopback=ok tag=ok untag=ok stats_header=ok owner=ipv4,ipv6 quota2=ipv4,ipv6' console.log
fi
grep -Fq 'RESULT PASS' console.log
echo "PASS $target $mode"

