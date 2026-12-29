#!/bin/bash
set -euo pipefail
cd "$TOP"
export PATH="$TOP/sysroot/usr/bin:$TOP/toolchain/bin:$PATH" BISON_PKGDATADIR="$TOP/sysroot/usr/share/bison"
export LC_ALL=C ARCH=arm SUBARCH=arm
export CROSS_COMPILE="$TOP/toolchain/ctc/arm-linux-androidkernel-"
export KBUILD_BUILD_TIMESTAMP="Thu Jan 1 00:00:00 UTC 2026"
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=builder
OUT="$TOP/k11bobj"
DST="$WORK/work/r12/ctc11"
mkdir -p "$OUT" "$DST"
python3 "$WORK/tools/ctc11b/kernel.py"
cd kernel11b
args=(O="$OUT" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE"
      CC="$TOP/toolchain/bin/arm-linux-androideabi-gcc-4.9.x"
      HOSTCC="gcc -fcommon" HOSTCXX="g++ -fcommon"
      VARIANT_DEFCONFIG=msm8916_sec_fortuna_ctc_defconfig
      TIMA_DEFCONFIG=tima8916_defconfig SELINUX_DEFCONFIG=selinux_defconfig LOCALVERSION=-g5309w-r)
if ! test -f "$OUT/.config"; then
    cp "$WORK/work/ctc11/config" "$OUT/.config"
    make "${args[@]}" olddefconfig
fi
make -j10 "${args[@]}" zImage
cp "$OUT/arch/arm/boot/zImage" "$DST/zImage"
cp "$OUT/.config" "$DST/config"
sha256sum "$DST/zImage"
diff -u "$WORK/work/ctc11/config" "$DST/config" | head -n 48 || true
