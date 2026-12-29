#!/bin/bash
set -euo pipefail
WORK=${WORK:-$(cd "$(dirname "$0")/.." && pwd)}
TOP=${TOP:-$HOME/g5309w}
cd "$TOP"
mkdir -p kernel14 toolchain k14obj "$WORK/work/kernel" "$WORK/logs"
export PATH="$TOP/sysroot/usr/bin:$TOP/toolchain/bin:$PATH"
export LD_LIBRARY_PATH="$TOP/sysroot/usr/lib/x86_64-linux-gnu:$TOP/sysroot/usr/lib/x86_64-linux-gnu/android:${LD_LIBRARY_PATH:-}"
export BISON_PKGDATADIR="$TOP/sysroot/usr/share/bison"
export LC_ALL=C ARCH=arm SUBARCH=arm
export CROSS_COMPILE="$TOP/toolchain/bin/arm-linux-androidkernel-"
export KBUILD_BUILD_TIMESTAMP="Thu Jan 1 00:00:00 UTC 2026"
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=builder
cd kernel14
args=(O="$TOP/k14obj" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE"
      CONFIG_BUILD_ARM_APPENDED_DTB_IMAGE_NAMES=msm8916-sec-fortunactc-r11
      CC="$TOP/toolchain/bin/arm-linux-androideabi-gcc-4.9.x"
      HOSTCC="gcc -fcommon" HOSTCXX="g++ -fcommon"
      VARIANT_DEFCONFIG=msm8916_sec_fortuna_ctc_defconfig
      SELINUX_DEFCONFIG=selinux_defconfig LOCALVERSION=-g5309w)
make "${args[@]}" msm8916_sec_defconfig
make -j"${JOBS:-10}" "${args[@]}" zImage
