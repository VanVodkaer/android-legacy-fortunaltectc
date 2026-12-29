#!/bin/bash
# Supplement the validated board kernel with an independent, off-screen VFB.
set -euo pipefail
d="$LAB/guest64"
b="$LAB/mainline-rev11"
mkdir -p "$d/out"
test ! -L "$d" -a ! -L "$d/out"
if [ ! -d "$d/tree" ];then
    test ! -e "$d/copying"
    cp -a --reflink=auto "$b/tree" "$d/copying"
    mv -T "$d/copying" "$d/tree"
fi
test ! "$d/tree" -ef "$b/tree"
python3 -B "$(dirname "$0")/vfb64.py"
if [ ! -s "$d/out/.config" ];then
    cp "$b/recipe/config" "$d/out/.config"
    "$d/tree/scripts/config" --file "$d/out/.config" --set-str LOCALVERSION '-ctc-a53-guest' \
        -d FRAMEBUFFER_CONSOLE -e UNIX98_PTYS -e RTC_DRV_PL031 -e RTC_HCTOSYS -e VIRTIO_CONSOLE \
        -e CGROUP_FREEZER -e MEMCG -e ANDROID_BINDERFS -e DM_VERITY -e DM_CRYPT -e INPUT_EVDEV \
        -e VIRTIO_INPUT -e INPUT_VIRTIO -e BPF_JIT -e DEVTMPFS -e TMPFS_XATTR -e FUSE_FS
fi
unset CTC_IIO_MOCK
export CTC_REPLAY="$d" ANDROID_PROFILE=0
bash "$(dirname "$0")/build_board64.sh"
grep -qx 'CONFIG_LOCALVERSION="-ctc-a53-guest"' "$d/out/.config"
grep -aq 'CTC_VFB ' "$d/out/arch/arm64/boot/Image"
if grep -aq 'CTC_I2C_MOCK' "$d/out/arch/arm64/boot/Image";then exit 5;fi

