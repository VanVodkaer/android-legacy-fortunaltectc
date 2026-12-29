#!/bin/bash
# Build only the offline ARM virtual test kernel. Never targets a connected device.
set -euo pipefail
: "${LAB:?}" "${TOP:?}"
d="$LAB/arm32"
here="$(dirname "$(realpath "$0")")"
if [ "${1:-}" != inner ];then
    test -d "$d/kernel" && test ! -L "$d/kernel"
    test -s "$d/config.virt" && test ! -L "$d/out-fixed"
    mkdir -p "$d/out-fixed"
    cd /
    export CTC_PARENT_MOUNT_NS="$(readlink /proc/self/ns/mnt)"
    exec unshare -rm --propagation private bash "$here/build_v32.sh" inner
fi
test "$(id -u)" = 0 && test "$(readlink /proc/self/ns/mnt)" != "${CTC_PARENT_MOUNT_NS:?}" || exit 5
case "$d:$TOP:$here" in /opt/*|*:/opt/*) exit 2;; esac
src=$d
mount -t tmpfs -o mode=755,nosuid,nodev tmpfs /opt
mkdir /opt/ctc-virt32
mount --bind "$src" /opt/ctc-virt32
d=/opt/ctc-virt32
cd -P "$d/kernel"
test . -ef "$src/kernel"
export PATH="$TOP/sysroot/usr/bin:$TOP/toolchain/bin:$PATH"
if [ -d "$TOP/sysroot/usr/share/bison" ];then export BISON_PKGDATADIR="$TOP/sysroot/usr/share/bison";fi
export LC_ALL=C ARCH=arm SUBARCH=arm CROSS_COMPILE="$TOP/toolchain/ctc/arm-linux-androidkernel-"
export KBUILD_BUILD_TIMESTAMP='Thu Jan 1 00:00:00 UTC 2026' KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=lab
o=$d/out-fixed
a=(O="$o" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE" CC="$TOP/toolchain/bin/arm-linux-androideabi-gcc-4.9.x"
   HOSTCC="gcc -fcommon" HOSTCXX="g++ -fcommon" LOCALVERSION=-ctc32-virt)
if ! cmp -s "$d/config.virt" "$o/.config";then
    cp "$d/config.virt" "$o/.config"
    make "${a[@]}" olddefconfig
fi
nice -n 15 make -j"${JOBS:-4}" "${a[@]}" zImage
cmp "$d/config.virt" "$o/.config"
grep -qx '# CONFIG_SDCARD_FS is not set' "$o/.config"
grep -qx '# CONFIG_CPUSETS is not set' "$o/.config"
grep -qx '# CONFIG_CFS_BANDWIDTH is not set' "$o/.config"
grep -qx 'CONFIG_RT_GROUP_SCHED=y' "$o/.config"
for n in ARCH_VIRT SECURITY_SELINUX ANDROID_BINDER_IPC FB_VIRTUAL NETFILTER_XT_MATCH_QTAGUID FUSE_FS;do
    grep -qx "CONFIG_$n=y" "$o/.config"
done
grep -qx '3.10.28-ctc32-virt' "$o/include/config/kernel.release"
grep -aq 'BR_TRANSACTION_SEC_CTX' "$o/vmlinux"
grep -aq 'CTC_VFB ' "$o/vmlinux"
if grep -qaF "$src/" "$o/vmlinux";then echo "Build path in output";exit 3;fi
cd "$o"
sha256sum arch/arm/boot/zImage .config

