#!/bin/bash
set -euo pipefail
cd "$TOP"
mkdir -p k28robj toolchain/ctc
for t in "$TOP"/toolchain/bin/arm-linux-androidkernel-*; do
    if [[ ! -e toolchain/ctc/"$(basename "$t")" ]]; then ln -s "$t" toolchain/ctc/; fi
done
ln -sfn "$TOP/toolchain/bin/arm-linux-androideabi-gcc-4.9.x" toolchain/ctc/arm-linux-androidkernel-gcc
python3 "$WORK/tools/compat_android.py"
cd kernel28r
export PATH="$TOP/sysroot/usr/bin:$TOP/toolchain/bin:$PATH"
export BISON_PKGDATADIR="$TOP/sysroot/usr/share/bison"
export LC_ALL=C ARCH=arm SUBARCH=arm
export CROSS_COMPILE="$TOP/toolchain/ctc/arm-linux-androidkernel-"
export KBUILD_BUILD_TIMESTAMP="Thu Jan 1 00:00:00 UTC 2026"
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=builder
args=(O="$TOP/k28robj" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE"
      CC="$TOP/toolchain/bin/arm-linux-androideabi-gcc-4.9.x"
      HOSTCC="gcc -fcommon" HOSTCXX="g++ -fcommon"
      VARIANT_DEFCONFIG=msm8916_sec_fortuna_ctc_defconfig
      TIMA_DEFCONFIG=tima8916_defconfig SELINUX_DEFCONFIG=selinux_defconfig LOCALVERSION=-g5309w-r)
if ! test -f "$TOP/k28robj/.config" || [[ "$TOP/k28robj/.config" -ot arch/arm/configs/msm8916_sec_fortuna_ctc_defconfig ]]; then
    make "${args[@]}" msm8916_sec_defconfig
fi
make -k -j10 "${args[@]}" zImage
sha256sum "$TOP/k28robj/arch/arm/boot/zImage"
