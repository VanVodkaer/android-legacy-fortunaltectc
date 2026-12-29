#!/bin/bash
# Build only the standalone Linux ARM64 experiment. Never packs a phone boot image.
set -euo pipefail
D="${CTC_REPLAY:-$LAB/mainline-rev11}"
cd "$D/tree"
O="$D/out"
test -s drivers/gpu/drm/panel/panel-samsung-ctc-rev11.c
mkdir -p "$O"
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LC_ALL=C
export M4="$(command -v m4)"
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=lab
export KBUILD_BUILD_TIMESTAMP='Thu Jan 1 00:00:00 UTC 2026'
if [ -d "${LHOST:-}/usr/include" ] && [ -n "${LHOST:-}" ];then
    export HOSTCFLAGS="-I$LHOST/usr/include -I$LHOST/usr/include/x86_64-linux-gnu"
    export HOSTLDFLAGS="-L$LAB/host/lib -L$LHOST/usr/lib/x86_64-linux-gnu"
    export LIBRARY_PATH="$LAB/host/lib:$LHOST/usr/lib/x86_64-linux-gnu"
fi
kernel_step() { nice -n 15 make -j"${JOBS:-3}" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- O="$O" "$@"; }
if [ "${1:-}" = config ] || [ ! -f "$O/.config" ];then
    cp "$LAB/arm64/linux/.config" "$O/.config"
    scripts/config --file "$O/.config" --set-str LOCALVERSION '-ctc-rev11-lab' \
        -e DRM -e DRM_MSM -e DRM_MSM_MDP5 -e DRM_MSM_DSI -e DRM_MSM_DSI_28NM_PHY \
        -e BACKLIGHT_CLASS_DEVICE -e DRM_PANEL_SAMSUNG_CTC_REV11 -e DRM_FBDEV_EMULATION \
        -d DRM_MSM_DSI_20NM_PHY -d DRM_MSM_DSI_28NM_8960_PHY -d DRM_MSM_DSI_14NM_PHY \
        -d DRM_MSM_DSI_10NM_PHY -d DRM_MSM_DSI_7NM_PHY -d DRM_MSM_MDP4 -d DRM_MSM_HDMI \
        -d DRM_MSM_DP -d DRM_MSM_DPU -e IIO -e IIO_BUFFER -e IIO_TRIGGER \
        -e IIO_ST_ACCEL_3AXIS -e IIO_ST_ACCEL_I2C_3AXIS
    kernel_step olddefconfig
fi
if [ "${ANDROID_PROFILE:-0}" = 1 ];then
    python3 -B "$WORK/tools/next/android64_config.py"
fi
for opt in ARCH_QCOM DRM_MSM DRM_MSM_MDP5 DRM_MSM_DSI DRM_MSM_DSI_28NM_PHY DRM_PANEL_SAMSUNG_CTC_REV11 IIO_ST_ACCEL_3AXIS IIO_ST_ACCEL_I2C_3AXIS TOUCHSCREEN_ZINITIX I2C_QUP PINCTRL_MSM8916 MMC_SDHCI_MSM ANDROID_BINDER_IPC COMPAT SECURITY_SELINUX;do
    grep -qx "CONFIG_$opt=y" "$O/.config" || { echo "Missing: $opt"; exit 3; }
done
if test -f drivers/android/ashmem.c; then kernel_step drivers/android/ashmem.o; fi
kernel_step qcom/msm8916-samsung-fortunaltectc.dtb
kernel_step drivers/gpu/drm/panel/panel-samsung-ctc-rev11.o drivers/iio/accel/st_accel_i2c.o drivers/iio/accel/st_accel_core.o
kernel_step Image.gz
cd "$O"
sha256sum .config arch/arm64/boot/{Image,Image.gz,dts/qcom/msm8916-samsung-fortunaltectc.dtb}

