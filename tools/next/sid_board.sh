#!/bin/bash
# Standalone R12 development kernel. The R11.2 kernel and all published files are inputs only.
set -euo pipefail
: "${TOP:?}" "${LAB:?}" "${WORK:?}"
d="$LAB/sid32"
here="$(dirname "$(realpath "$0")")"
if [ "${1:-}" != inside-fixed-build ];then
mkdir -p "$d"/{out-fixed,board-fixed}
test ! -L "$d" -a ! -L "$d/out-fixed"
if [ ! -d "$d/kernel" ];then
    test ! -e "$d/kernel-copy"
    cp -a --reflink=auto "$TOP/kernel11b" "$d/kernel-copy"
    mv -T "$d/kernel-copy" "$d/kernel"
fi
test ! "$d/kernel" -ef "$TOP/kernel11b"
if [ "${FROM_PATCH:-0}" = 0 ];then
    python3 -B "$here/binder_sid.py" board
    cp "$LAB/mainline-rev11/brightness/brightness-3.10-source-only.patch" "$d/brightness.patch"
else
    patch --batch --fuzz=0 -p1 -d "$d/kernel" -i "$d/binder-context.patch"
fi
cd "$d/kernel"
panel=drivers/video/msm/mdss/mdss_hx8389c_qHD_dsi_panel.c
if cmp -s "$panel" "$TOP/kernel11b/$panel";then
    patch --batch --fuzz=0 -p1 -i "$d/brightness.patch"
fi
grep -q 'case 83 : backlightlevel = 68' "$panel"
grep -q 'case 224 : backlightlevel = 220' "$panel"
grep -q 'BR_TRANSACTION_SEC_CTX' drivers/staging/android/binder.c
cd /
# GCC 4.9 embeds absolute filenames in assertions. A private /opt mount
# makes those paths reproducible and independent of the Linux account name.
export CTC_PARENT_MOUNT_NS="$(readlink /proc/self/ns/mnt)"
exec unshare -rm --propagation private bash "$here/sid_board.sh" inside-fixed-build
fi
test "$(id -u)" = 0
test -n "${CTC_PARENT_MOUNT_NS:?}" && test "$(readlink /proc/self/ns/mnt)" != "$CTC_PARENT_MOUNT_NS" || exit 2
case "$d:$TOP:$here" in /opt/*|*:/opt/*) echo 'Use a build location outside /opt';exit 3;; esac
source_path="$d"
mount -t tmpfs -o mode=755,nosuid,nodev tmpfs /opt
mkdir /opt/ctc12
mount --bind "$source_path" /opt/ctc12
d=/opt/ctc12
cd -P "$d/kernel"
test . -ef "$source_path/kernel"
export PATH="$TOP/sysroot/usr/bin:$TOP/toolchain/bin:$PATH"
if [ -d "$TOP/sysroot/usr/share/bison" ];then export BISON_PKGDATADIR="$TOP/sysroot/usr/share/bison";fi
export LC_ALL=C ARCH=arm SUBARCH=arm
export CROSS_COMPILE="$TOP/toolchain/ctc/arm-linux-androidkernel-"
export KBUILD_BUILD_TIMESTAMP='Thu Jan 1 00:00:00 UTC 2026'
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=builder
OUT="$d/out-fixed"
args=(O="$OUT" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE"
      CC="$TOP/toolchain/bin/arm-linux-androideabi-gcc-4.9.x"
      HOSTCC="gcc -fcommon" HOSTCXX="g++ -fcommon"
      VARIANT_DEFCONFIG=msm8916_sec_fortuna_ctc_defconfig
      TIMA_DEFCONFIG=tima8916_defconfig SELINUX_DEFCONFIG=selinux_defconfig LOCALVERSION=-g5309w-r)
if [ ! -s "$OUT/.config" ];then
    cp "${CTC_INPUT_CONFIG:-$TOP/k11bobj/.config}" "$OUT/.config"
    make "${args[@]}" olddefconfig
fi
nice -n 12 make -j"${JOBS:-4}" "${args[@]}" zImage
cmp -s "${CTC_INPUT_CONFIG:-$TOP/k11bobj/.config}" "$OUT/.config"
for opt in SECURITY_SELINUX ANDROID_BINDER_IPC NETFILTER_XT_MATCH_QTAGUID;do
    grep -qx "CONFIG_$opt=y" "$OUT/.config" || { echo "Required option $opt missing";exit 2; }
done
grep -qx '3.10.28-g5309w-r' "$OUT/include/config/kernel.release"
grep -aq 'BR_TRANSACTION_SEC_CTX' "$OUT/vmlinux"
if grep -qa 'CTC_VFB ' "$OUT/vmlinux";then exit 3;fi
cp "$OUT/arch/arm/boot/zImage" "$d/board-fixed/zImage"
cp "$OUT/.config" "$d/board-fixed/config"
cd "$d/board-fixed"
sha256sum zImage config

