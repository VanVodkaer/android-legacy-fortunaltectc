#!/bin/bash
# Standalone TWRP target. Never replace the Android kernel or its config.
set -euo pipefail
: "${TOP:?}" "${WORK:?}"
cd "$TOP"
test -x toolchain/ctc/arm-linux-androidkernel-gcc
export PATH="$TOP/sysroot/usr/bin:$TOP/toolchain/bin:$PATH"
export BISON_PKGDATADIR="$TOP/sysroot/usr/share/bison"
export LC_ALL=C ARCH=arm SUBARCH=arm
export CROSS_COMPILE="$TOP/toolchain/ctc/arm-linux-androidkernel-"
export KBUILD_BUILD_TIMESTAMP="Thu Jan 1 00:00:00 UTC 2026"
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=builder
obj="$TOP/k28tobj"
dest="$WORK/work/ctcrecovery"
mkdir -p "$obj" "$dest"
android="$WORK/work/ctc11"
cmp k28robj/.config "$android/config"
cmp k28robj/arch/arm/boot/zImage "$android/zImage"
# TWRP expects its native recovery shell and the AOSP mtp_usb interface.
# Keep the Samsung application-processor configuration for normal Android.
sed -e 's/^CONFIG_USB_ANDROID_SAMSUNG_MTP=y$/# CONFIG_USB_ANDROID_SAMSUNG_MTP is not set/' \
    -e 's/^CONFIG_SEC_RESTRICT_FORK=y$/# CONFIG_SEC_RESTRICT_FORK is not set/' \
    "$android/config" > "$obj/ctc-recovery.config"
cp "$obj/ctc-recovery.config" "$obj/.config"
python3 "$WORK/tools/prepare-recovery-kernel.py"
cd kernel28t
args=(O="$obj" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE"
      CC="$TOP/toolchain/bin/arm-linux-androideabi-gcc-4.9.x"
      HOSTCC="gcc -fcommon" HOSTCXX="g++ -fcommon"
      VARIANT_DEFCONFIG=msm8916_sec_fortuna_ctc_defconfig
      TIMA_DEFCONFIG=tima8916_defconfig SELINUX_DEFCONFIG=selinux_defconfig LOCALVERSION=-g5309w-r-twrp)
make "${args[@]}" olddefconfig
diff -u "$obj/ctc-recovery.config" "$obj/.config"
grep -qx 'CONFIG_MACH_FORTUNA_CTC=y' "$obj/.config"
make -j"${JOBS:-10}" "${args[@]}" zImage
test -z "$(grep 'ctc_trial_' "$obj/System.map" || true)"
cmp "$TOP/k28robj/.config" "$android/config"
cmp "$TOP/k28robj/arch/arm/boot/zImage" "$android/zImage"
cp "$obj/.config" "$dest/config"
cp "$obj/arch/arm/boot/zImage" "$dest/zImage"
sha256sum "$dest"/{config,zImage}

