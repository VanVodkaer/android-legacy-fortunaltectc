#!/bin/bash
# Android 12L on Rev11-derived virtual ARM64 only. No physical I/O.
set -euo pipefail
export LC_ALL=C
cd "$LAB/abi-dual/older"
base="$LAB/native64"
recipe="$LAB/arm32/recipe/arm32-virt.patch"
if ! test -d tree; then
    echo "0e6cd98a9dc006b37e405433d766b4fe0b26d9e8f42e4659dfdebffcde5d37e9  $recipe" | sha256sum -c -
    echo "c5a39097103247fa047a2079def69ba5680c165e5fd4ee0b8f9ca14616433f22  $base/tree/drivers/video/vfb.c" | sha256sum -c -
    cp -a --reflink=auto "$base/tree" tree
    sed -n '122,133p;454,493p' "$recipe" |sed 's/CONFIG_ARCH_VIRT/CONFIG_ARCH_VEXPRESS/g' > virt-display.diff
    patch --batch --fuzz=0 -d tree -p1 <virt-display.diff
fi
[[ "$1" =~ ^build[0-9]{2}$ ]]
out="$PWD/$1"
if ! test -d "$out"; then
    echo "7bbc1ee059da4f264e45ce19fb76f2a7100438ed88a3d405d6c37baa43421c31  $base/generic10/.config"|sha256sum -c -
    mkdir "$out"
    cp "$base/generic10/.config" "$out/.config"
    bash tree/scripts/config --file "$out/.config" -d DEBUG_INFO -e MD -e BLK_DEV_DM -e BLK_DEV_LOOP \
      -e FB_VIRTUAL -e RTC_CLASS -e RTC_DRV_PL031 -e RTC_HCTOSYS -e CGROUP_CPUACCT -e CGROUP_FREEZER \
      -e CGROUP_DEBUG -e ANDROID_LOW_MEMORY_KILLER -e ANDROID_LOW_MEMORY_KILLER_AUTODETECT_OOM_ADJ_VALUES \
      -e NETFILTER_XT_MATCH_POLICY -e NET_NS -e RT_GROUP_SCHED -e ANDROID_INTF_ALARM_DEV -e DUMMY \
      -e HW_RANDOM -e HW_RANDOM_VIRTIO -e EXT4_FS_POSIX_ACL -e TMPFS_POSIX_ACL \
      --set-val ARCH_MMAP_RND_BITS 24 --set-val ARCH_MMAP_RND_COMPAT_BITS 16
fi
tc="$LAB/los19/prebuilts/gcc/linux-x86/aarch64/aarch64-linux-android-4.9/bin"
export PATH="$tc:$PATH" ARCH=arm64 SUBARCH=arm64 CROSS_COMPILE="$LAB/arm64/cross-bin/aarch64-linux-androidkernel-"
export KBUILD_BUILD_TIMESTAMP="Thu Jan 1 00:00:00 UTC 2026" KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=lab
params=(KBUILD_SRC=../tree -f ../tree/Makefile ARCH=arm64 CROSS_COMPILE="$CROSS_COMPILE"
    CC="$tc/real-aarch64-linux-android-gcc" HOSTCC="gcc -fcommon" HOSTCXX="g++ -fcommon"
    KCFLAGS="-idirafter ../tree/arch/arm/mach-msm/include -gno-record-gcc-switches -fdebug-prefix-map=$out=/usr/src/ctc/out -fdebug-prefix-map=$tc=/usr/src/ctc/cc"
    KAFLAGS="-fdebug-prefix-map=$out=/usr/src/ctc/out -Wa,--debug-prefix-map,$out=/usr/src/ctc/out"
    LOCALVERSION=-ctc64-rev11-virt)
cd "$out"
if [ ! -s include/config/auto.conf ] || [ .config -nt include/config/auto.conf ]; then
    make "${params[@]}" olddefconfig
fi
for sym in ARCH_VEXPRESS ARM64 COMPAT SECCOMP_FILTER SECURITY_SELINUX VIRTIO_BLK MD BLK_DEV_DM FB_VIRTUAL RTC_DRV_PL031 ANDROID_PARANOID_NETWORK NETFILTER_XT_MATCH_QTAGUID NETFILTER_XT_MATCH_QUOTA2 NETFILTER_XT_MATCH_POLICY IP_NF_FILTER IP6_NF_FILTER IP_NF_TARGET_REJECT IP6_NF_TARGET_REJECT RT_GROUP_SCHED; do
    grep -Fxq "CONFIG_$sym=y" .config || { echo "missing $sym"; exit 3; }
done
for sym in FS_POSIX_ACL EXT4_FS_POSIX_ACL TMPFS_POSIX_ACL HW_RANDOM_VIRTIO DUMMY; do
    grep -Fxq "CONFIG_$sym=y" .config || { echo "missing $sym"; exit 3; }
done
grep -Fxq 'CONFIG_ARCH_MMAP_RND_BITS=24' .config
grep -Fxq 'CONFIG_ARCH_MMAP_RND_COMPAT_BITS=16' .config
grep -Fxq '# CONFIG_ARCH_MSM is not set' .config
nice -n 14 make -k -j"${JOBS:-7}" "${params[@]}" Image Image.gz
file vmlinux
sha256sum .config arch/arm64/boot/Image arch/arm64/boot/Image.gz

