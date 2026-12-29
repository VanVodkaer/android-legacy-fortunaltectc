#!/bin/bash
# 仅构建 QEMU 显示测试内核。采用主线 DRM 的 virtio-gpu 帧缓冲。
set -euo pipefail
D="$1"
O="$2"
cd "$D/tree"
test -s drivers/android/ashmem.c
test -s "$D/recipe/config"
mkdir -p "$O"
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LC_ALL=C
export M4="$(command -v m4)"
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=lab
export KBUILD_BUILD_TIMESTAMP='Thu Jan 1 00:00:00 UTC 2026'
if [ -d "$LHOST/usr/include" ];then
    export HOSTCFLAGS="-I$LHOST/usr/include -I$LHOST/usr/include/x86_64-linux-gnu"
    export HOSTLDFLAGS="-L$LAB/host/lib -L$LHOST/usr/lib/x86_64-linux-gnu"
    export LIBRARY_PATH="$LAB/host/lib:$LHOST/usr/lib/x86_64-linux-gnu"
fi
kernel_step() { nice -n 14 make -j"$JOBS" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- O="$O" "$@"; }
if [ ! -f "$O/.config" ];then
    cp "$D/recipe/config" "$O/.config"
    scripts/config --file "$O/.config" --set-str LOCALVERSION '-ctc-display64' \
       -e DRM_VIRTIO_GPU -e DRM_FBDEV_EMULATION -e DRM_CLIENT_DEFAULT_FBDEV \
       -e FB -e VIRTIO_INPUT -e INPUT_EVDEV -e FRAMEBUFFER_CONSOLE -d FB_VIRTUAL \
       -d FRAMEBUFFER_CONSOLE_DEFERRED_TAKEOVER -d LOGO \
       --set-val DRM_FBDEV_OVERALLOC 200
fi
kernel_step olddefconfig
for opt in DRM_VIRTIO_GPU DRM_FBDEV_EMULATION ANDROID_BINDER_IPC COMPAT SECURITY_SELINUX VIRTIO_INPUT FRAMEBUFFER_CONSOLE;do
    grep -qx "CONFIG_$opt=y" "$O/.config" || { echo "Missing: $opt"; exit 3; }
done
grep -qx "CONFIG_DRM_FBDEV_OVERALLOC=200" "$O/.config"
kernel_step Image Image.gz
sha256sum "$O/.config" "$O/arch/arm64/boot/Image" "$O/arch/arm64/boot/Image.gz"
