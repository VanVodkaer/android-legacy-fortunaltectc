#!/bin/bash
# Clean, separate build. The tarball provides the already configured 11.2 recovery
# sources. No Android or installed TWRP source, image or configuration is modified.
set -euo pipefail
: "${TOP:?}"
cd "$TOP"
here="$(cd "$(dirname "$0")";pwd)"
build="${FB_WORK:-$TOP/build/ctcfb}"
mkdir -p "$build"
test ! -L "$build"
if [ "${1:-}" != fixed ]; then
test "$(sha256sum k28tobj/.config |cut -d' ' -f1)" = e878ff2f825f74b9821073d18d7f3d0cecd14c241023c56f6b46a0b539837921
test "$(sha256sum kernel28t/drivers/video/msm/mdss/mdss_mdp_overlay.c|cut -d' ' -f1)" = dd9e9fcc2df8a619e898d1e72e49e3f1656c9cc03ed68e7b1c021530789ff642
test ! -e "$build/src" && test ! -e "$build/obj" || exit 89
cp -a --reflink=auto kernel28t "$build/src"
python3 -B "$here/recovery_fb.py" "$build/src" "$build"
mkdir -p "$build/obj"
cp k28tobj/.config "$build/obj/.config"
export CTC_PARENT_MOUNT_NS="$(readlink /proc/self/ns/mnt)"
exec unshare -rm --propagation private bash "$here/build_recovery_fb.sh" fixed
fi
test -n "${CTC_PARENT_MOUNT_NS:?}" && test "$(readlink /proc/self/ns/mnt)" != "$CTC_PARENT_MOUNT_NS"
case "$build:$TOP:$here" in /opt/*|*:/opt/*)exit 89;;esac
original="$build"
mount -t tmpfs -o mode=755,nodev,nosuid tmpfs /opt
mkdir /opt/ctc-recovery
mount --bind "$original" /opt/ctc-recovery
build=/opt/ctc-recovery
test "$build/src" -ef "$original/src"
export PATH="$TOP/sysroot/usr/bin:$TOP/toolchain/bin:$PATH"
export BISON_PKGDATADIR="$TOP/sysroot/usr/share/bison"
export LC_ALL=C ARCH=arm SUBARCH=arm
export CROSS_COMPILE="$TOP/toolchain/ctc/arm-linux-androidkernel-"
export KBUILD_BUILD_TIMESTAMP="Thu Jan 1 00:00:00 UTC 2026"
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=builder
cd "$build/src"
args=(O="$build/obj" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE"
      CC="$TOP/toolchain/bin/arm-linux-androideabi-gcc-4.9.x"
      HOSTCC="gcc -fcommon" HOSTCXX="g++ -fcommon"
      VARIANT_DEFCONFIG=msm8916_sec_fortuna_ctc_defconfig
      TIMA_DEFCONFIG=tima8916_defconfig SELINUX_DEFCONFIG=selinux_defconfig LOCALVERSION=-g5309w-r-twrp-fb)
make "${args[@]}" olddefconfig
cmp "$TOP/k28tobj/.config" "$build/obj/.config"
grep -qx CONFIG_MACH_FORTUNA_CTC=y "$build/obj/.config"
nice -n 10 make -j"${JOBS:-4}" "${args[@]}" zImage
cmp "$TOP/k28tobj/.config" "$build/obj/.config"
test -z "$(grep 'ctc_trial_' "$build/obj/System.map" || true)"
cp "$build/obj/arch/arm/boot/zImage" "$build/zImage"
cp "$build/obj/.config" "$build/config"
grep -aFq 'CTC fb0: ION frame submitted to MDSS' "$build/obj/vmlinux"
sha256sum "$build"/{config,zImage,rev11-mdss-fbdev.patch}

