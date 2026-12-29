#!/bin/bash
# Build an ARM64 kernel from the released Samsung base in an independent tree.
set -euo pipefail
: "${LAB:?}"; : "${TOP:?}"
export LC_ALL=C
cd "$LAB/arm64"
if ! test -d samsung;then cp -a "$TOP/kernel11b" samsung;fi
out="$PWD/out-oem"
if [ "${VIRTUAL_TEST:-0}" = 1 ];then out="$PWD/out-virt310";fi
if [ "${VIRTUAL_TEST:-0}" = 2 ];then out="$PWD/out-generic310";fi
tc="$LAB/los19/prebuilts/gcc/linux-x86/aarch64/aarch64-linux-android-4.9/bin"
mkdir -p "$out" cross-bin
for t in "$tc"/aarch64-linux-androidkernel-*;do ln -sfn "$t" "cross-bin/$(basename "$t")";done
ln -sfn "$tc/real-aarch64-linux-android-gcc" cross-bin/aarch64-linux-androidkernel-gcc
export PATH="$tc:$PATH" ARCH=arm64 SUBARCH=arm64 CROSS_COMPILE="$PWD/cross-bin/aarch64-linux-androidkernel-"
export KBUILD_BUILD_TIMESTAMP="Thu Jan 1 00:00:00 UTC 2026"
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=lab
cd samsung
args=(O="$out" ARCH=arm64 CROSS_COMPILE="$CROSS_COMPILE"
    CC="$tc/real-aarch64-linux-android-gcc" HOSTCC="gcc -fcommon" HOSTCXX="g++ -fcommon"
    LOCALVERSION=-ctc64-lab)
if ! test -f "$out/.config";then
    if [ "${VIRTUAL_TEST:-0}" = 2 ];then
        cp arch/arm64/configs/defconfig "$out/.config"
        scripts/config --file "$out/.config" -d ARCH_XGENE -e OF -e CONFIGFS_FS -e CGROUPS \
            -e STAGING -e ANDROID -e ANDROID_BINDER_IPC -d ANDROID_BINDER_IPC_32BIT \
            --set-str ANDROID_BINDER_DEVICES binder,hwbinder,vndbinder \
            -e ASHMEM -e UNIX -e IPC_NS -e PID_NS -e TMPFS_XATTR -e EXT4_FS_SECURITY \
            -e BLK_DEV_INITRD -e RD_GZIP -e AUDIT -e SECURITY -e SECURITY_NETWORK \
            -e SECURITY_SELINUX -e SECURITYFS -e EARLY_PRINTK -e DEVTMPFS_MOUNT \
            -e FUTEX -e BINFMT_SCRIPT -e SERIAL_AMBA_PL011_CONSOLE --set-val NR_CPUS 4
    else
        cp arch/arm64/configs/msm_defconfig "$out/.config"
    fi
fi
if [ ! -e "$out/include/config/auto.conf" ] || [ "$out/.config" -nt "$out/include/config/auto.conf" ];then make "${args[@]}" olddefconfig;fi
make -k -j"${JOBS:-8}" "${args[@]}" Image.gz
file "$out/vmlinux"
sha256sum "$out/.config" "$out/arch/arm64/boot/Image.gz"

