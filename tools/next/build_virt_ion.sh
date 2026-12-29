#!/bin/bash
# Independent copy, VM only. The base ARM test kernel is never overwritten.
set -euo pipefail
N=$(dirname "$(realpath "$0")")
root="$LAB/ctc12r2/$1"
[[ "$1" =~ ^ion[0-9]{2}$ ]]
d="$root/arm32"
if [ ! -d "$d" ]; then
    mkdir -p "$d"
    cp -a --reflink=auto "$LAB/arm32/kernel" "$d/kernel"
    cp "$LAB/arm32/config.virt" "$d/config.virt"
    p="$d/kernel/drivers/staging/android/ion"
    cp "$N/virt_ion.c" "$p/virt_ion.c"
    echo 'obj-$(CONFIG_ARCH_VIRT) += virt_ion.o' >>"$p/Makefile"
    bash "$d/kernel/scripts/config" --file "$d/config.virt" -e ION -d ION_TEST
    mkdir -p "$d/out-fixed"
    cp "$d/config.virt" "$d/out-fixed/.config"
    export LC_ALL=C
    export PATH="$TOP/sysroot/usr/bin:$TOP/toolchain/bin:$PATH"
    make -s -C "$d/kernel" O="$d/out-fixed" ARCH=arm \
        CROSS_COMPILE="$TOP/toolchain/ctc/arm-linux-androidkernel-" CC="$TOP/toolchain/bin/arm-linux-androideabi-gcc-4.9.x" \
        HOSTCC='gcc -fcommon' HOSTCXX='g++ -fcommon' LOCALVERSION=-ctc32-virt olddefconfig
    cp "$d/out-fixed/.config" "$d/config.virt"
fi
test ! -L "$d" && test ! "$d/kernel" -ef "$LAB/arm32/kernel"
cmp -s "$N/virt_ion.c" "$d/kernel/drivers/staging/android/ion/virt_ion.c" || cp "$N/virt_ion.c" "$d/kernel/drivers/staging/android/ion/virt_ion.c"
grep -qx 'CONFIG_ARCH_VIRT=y' "$d/config.virt"
grep -qx 'CONFIG_DMA_SHARED_BUFFER=y' "$d/config.virt"
grep -qx 'CONFIG_ION=y' "$d/config.virt"
LAB="$root" JOBS=6 bash "$N/build_v32.sh"
grep -aq CTC_VIRT_ION "$d/out-fixed/vmlinux"
