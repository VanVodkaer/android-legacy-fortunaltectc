#!/bin/bash
# Baseline firmware ABI build, for hardware bring-up and log access only.
set -euo pipefail
cd "$TOP"
mkdir -p kernel28 k28obj
if ! test -e kernel28/Makefile; then
    tar xzf "$WORK/downloads/msm8916-kk-stock.tar.gz" -C kernel28 --strip-components=1
fi
cd kernel28
# The match table retained by the device driver references these helpers
# after the init section is freed. Keep both in permanent text.
sed -i 's/static inline int __init mpm_irq_domain_/static inline int mpm_irq_domain_/' drivers/soc/qcom/mpm-of.c
export PATH="$TOP/sysroot/usr/bin:$TOP/toolchain/bin:$PATH"
export BISON_PKGDATADIR="$TOP/sysroot/usr/share/bison"
export LC_ALL=C ARCH=arm SUBARCH=arm
export CROSS_COMPILE="$TOP/toolchain/bin/arm-linux-androidkernel-"
export KBUILD_BUILD_TIMESTAMP="Thu Jan 1 00:00:00 UTC 2026"
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=builder
if ! test -e .ctc-prepare; then
    sed -i -E '/^#define TOUCH_(ONESHOT|FORCE)_UPGRADE/s/1$/0/' drivers/input/touchscreen/zinitix/zinitix_bt541_ts.c
    sed -i '/{26714, 700},/d' drivers/battery/fortuna_battery_data.h
    sed -i 's/CONFIG_KERNEL_LZ4=y/CONFIG_KERNEL_XZ=y/' arch/arm/configs/msm8916_sec_defconfig
    sed -e 's/MACH_FORTUNAVE3G_EUR/MACH_FORTUNA_CTC/' \
        -e 's/CONFIG_TOUCHSCREEN_IST30XX=y/# CONFIG_TOUCHSCREEN_IST30XX is not set/' \
        -e 's/SENSORS_K303C/SENSORS_K2HH/' \
        arch/arm/configs/msm8916_sec_fortunave3g_eur_defconfig > arch/arm/configs/msm8916_sec_fortuna_ctc_defconfig
    cat >>arch/arm/configs/msm8916_sec_fortuna_ctc_defconfig <<'EOF'

CONFIG_PSTORE=y
CONFIG_PSTORE_RAM=y
CONFIG_PSTORE_CONSOLE=y
CONFIG_RD_GZIP=y
CONFIG_RD_LZMA=y
CONFIG_RD_XZ=y
# CONFIG_RESTART_REASON_SEC_PARAM is not set
EOF
    touch .ctc-prepare
fi
args=(O="$TOP/k28obj" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE"
      CC="$TOP/toolchain/bin/arm-linux-androideabi-gcc-4.9.x"
      HOSTCC="gcc -fcommon" HOSTCXX="g++ -fcommon"
      VARIANT_DEFCONFIG=msm8916_sec_fortuna_ctc_defconfig
      TIMA_DEFCONFIG=tima8916_defconfig SELINUX_DEFCONFIG=selinux_defconfig LOCALVERSION=-g5309w-ctc)
if ! test -f "$TOP/k28obj/.config"; then
    make "${args[@]}" msm8916_sec_defconfig
fi
make -j10 "${args[@]}" zImage
sha256sum "$TOP/k28obj/arch/arm/boot/zImage"
