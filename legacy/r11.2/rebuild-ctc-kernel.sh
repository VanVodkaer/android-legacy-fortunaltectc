#!/bin/bash
# Compile the source bundle on a Linux filesystem. Does not access a phone.
set -euo pipefail
export LC_ALL=C ARCH=arm SUBARCH=arm
cd "$(dirname "$0")"
here=$PWD
toolchain=${1:-$HOME/g5309w/toolchain}
toolchain=$(realpath "$toolchain")
cc="$toolchain/bin/arm-linux-androideabi-gcc-4.9.x"
test -x "$cc"
case "${2:-android}" in
    android) obj=k11bobj; cfg=config; expected=zImage.sha256; release=-g5309w-r ;;
    recovery) obj=k28tobj; cfg=twrp.config; expected=twrp-zImage.sha256; release=-g5309w-r-twrp ;;
    *) echo "target must be android or recovery" >&2; exit 2 ;;
esac
mkdir -p "$obj" local-cross
for t in "$toolchain"/bin/arm-linux-androidkernel-*; do
    ln -sfn "$t" local-cross/"$(basename "$t")"
done
ln -sfn "$cc" local-cross/arm-linux-androidkernel-gcc
export CROSS_COMPILE="$here/local-cross/arm-linux-androidkernel-"
export PATH="$toolchain/bin:$PATH"
export KBUILD_BUILD_TIMESTAMP="Thu Jan 1 00:00:00 UTC 2026"
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=builder
cp "board/$cfg" "$obj/.config"
if [[ "$obj" == k28tobj ]]; then
    python3 port/prepare-recovery-kernel.py
    cd kernel28t
else
    if [[ ! -e kernel11b ]]; then
        cp -a kernel28r kernel11b
        cp -a r11.2/overlay/. kernel11b/
    fi
    cd kernel11b
fi
args=(O="$here/$obj" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE" CC="$cc"
      HOSTCC="gcc -fcommon" HOSTCXX="g++ -fcommon"
      VARIANT_DEFCONFIG=msm8916_sec_fortuna_ctc_defconfig
      TIMA_DEFCONFIG=tima8916_defconfig SELINUX_DEFCONFIG=selinux_defconfig LOCALVERSION="$release")
make "${args[@]}" olddefconfig
make -j"${JOBS:-8}" "${args[@]}" zImage
cd "$here"
cmp "$obj/.config" "board/$cfg"
test -z "$(grep 'ctc_trial_' "$obj/System.map" || true)"
sha256sum "$obj/arch/arm/boot/zImage"
cat "board/$expected"
