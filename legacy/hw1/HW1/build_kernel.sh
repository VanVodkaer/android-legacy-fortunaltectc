#!/bin/bash
# 固定同一交叉工具链、配置和模块版本。只编译已经打过补丁的独立副本。
set -euo pipefail
D="$1"
OUT="$2"
CONF="$3"
test -s "$D/drivers/media/platform/msm/vidc/msm_vdec.c"
test "$(sha256sum "$CONF"|cut -d' ' -f1)" = 32624315ed1f23e854b90a8e635fbd8b59241f639b5d03fa7964e614cc66ba94
export PATH="$TOP/sysroot/usr/bin:$TOP/toolchain/bin:$PATH" BISON_PKGDATADIR="$TOP/sysroot/usr/share/bison"
export LC_ALL=C ARCH=arm SUBARCH=arm CROSS_COMPILE="$TOP/toolchain/ctc/arm-linux-androidkernel-"
export KBUILD_BUILD_TIMESTAMP="Thu Jan 1 00:00:00 UTC 2026"
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=builder
mkdir -p "$OUT"
# 3.10 会将 KBUILD_SRC 编入 __FILE__，固定相对路径可以防止主机目录进入镜像。
cd "$OUT"
if [ ! -e ../tree ]; then cp -a "$D" ../tree; D="$PWD/../tree"; fi
test ! -L ../tree
test "$(realpath ../tree)" = "$(realpath "$D")"
args=(KBUILD_SRC=../tree -f ../tree/Makefile ARCH=arm CROSS_COMPILE="$CROSS_COMPILE"
      KCFLAGS="-gno-record-gcc-switches -fdebug-prefix-map=$OUT=/usr/src/g5309w/out -fdebug-prefix-map=$TOP/toolchain=/usr/src/g5309w/toolchain"
      KAFLAGS="-fdebug-prefix-map=$OUT=/usr/src/g5309w/out -Wa,--debug-prefix-map,$OUT=/usr/src/g5309w/out"
      CC="$TOP/toolchain/bin/arm-linux-androideabi-gcc-4.9.x"
      HOSTCC="gcc -fcommon" HOSTCXX="g++ -fcommon"
      VARIANT_DEFCONFIG=msm8916_sec_fortuna_ctc_defconfig
      TIMA_DEFCONFIG=tima8916_defconfig SELINUX_DEFCONFIG=selinux_defconfig LOCALVERSION=-g5309w-r)
if ! test -f "$OUT/.config"; then
    cp "$CONF" "$OUT/.config"
    make "${args[@]}" olddefconfig
fi
nice -n 10 make -j"$JOBS" "${args[@]}" zImage
cmp "$CONF" "$OUT/.config"
sha256sum "$OUT"/{.config,arch/arm/boot/zImage}
cat "$OUT/include/config/kernel.release"
