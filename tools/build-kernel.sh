#!/bin/bash
set -euo pipefail
WORK=${WORK:-$(cd "$(dirname "$0")/.." && pwd)}
TOP=${TOP:-$HOME/g5309w}
cd "$TOP"
mkdir -p kernel18 toolchain kobj "$WORK/work/kernel" "$WORK/logs"
export PATH="$TOP/sysroot/usr/bin:$TOP/toolchain/bin:$PATH"
export LD_LIBRARY_PATH="$TOP/sysroot/usr/lib/x86_64-linux-gnu:$TOP/sysroot/usr/lib/x86_64-linux-gnu/android:${LD_LIBRARY_PATH:-}"
export BISON_PKGDATADIR="$TOP/sysroot/usr/share/bison"
export LC_ALL=C ARCH=arm SUBARCH=arm
export CROSS_COMPILE="$TOP/toolchain/bin/arm-linux-androidkernel-"
export KBUILD_BUILD_TIMESTAMP="Thu Jan 1 00:00:00 UTC 2026"
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=builder
if [[ ! -e toolchain/bin/arm-linux-androideabi-gcc-4.9.x ]]; then
    tar xzf "$WORK/downloads/gcc4.9.tar.gz" -C toolchain
fi
if [[ ! -e kernel18/Makefile ]]; then
    tar xzf "$WORK/downloads/msm8916-18.1.tar.gz" -C kernel18 --strip-components=1
fi
cd kernel18
if [[ ! -f .ctc-imported ]]; then
    # The J5 flash implementation isn't compiled by CONFIG_SEC_FORTUNA_PROJECT.
    git apply --whitespace=nowarn --exclude='drivers/media/platform/msm/camera_v2_j5/*' "$WORK"/sources/ctc-patches/452d*.patch
    for sha in 0f980 ce884 e65e33; do
        git apply --whitespace=nowarn "$WORK"/sources/ctc-patches/"$sha"*.patch
    done
    # Drop the single reversed ADC sample for 70 C. Interpolate from 65 C to
    # 75 C, retaining the more conservative temperature in this range.
    sed -i '/{26714, 700},/d' drivers/battery/fortuna_battery_data.h
    # Match the other variants on this kernel. Do not log resets to PARAM.
    sed -i 's/^CONFIG_RESTART_REASON_SEC_PARAM=y/# CONFIG_RESTART_REASON_SEC_PARAM is not set/' arch/arm/configs/msm8916_sec_fortuna_ctc_defconfig
    touch .ctc-imported
fi
python3 "$WORK/tools/port_kernel.py"
args=(O="$TOP/kobj" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE"
      CONFIG_BUILD_ARM_APPENDED_DTB_IMAGE_NAMES=msm8916-sec-fortunactc-r11
      CC="$TOP/toolchain/bin/arm-linux-androideabi-gcc-4.9.x"
      HOSTCC="gcc -fcommon" HOSTCXX="g++ -fcommon"
      VARIANT_DEFCONFIG=msm8916_sec_fortuna_ctc_defconfig
      SELINUX_DEFCONFIG=selinux_defconfig LOCALVERSION=-g5309w)
make "${args[@]}" msm8916_sec_defconfig
make -j"${JOBS:-10}" "${args[@]}" zImage dtbs
cp "$TOP/kobj/.config" "$WORK/work/kernel/config"
cp "$TOP/kobj/arch/arm/boot/zImage" "$WORK/work/kernel/zImage"
cp "$TOP/kobj/arch/arm/boot/dts/msm8916-sec-fortunactc-r11.dtb" "$WORK/work/kernel/"
sha256sum "$WORK"/work/kernel/*
