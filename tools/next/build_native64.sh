#!/bin/bash
set -euo pipefail
export LC_ALL=C
cd "$LAB/native64"
test -d tree && test -s "$1/.config"
out="$PWD/$1"
tc="$LAB/los19/prebuilts/gcc/linux-x86/aarch64/aarch64-linux-android-4.9/bin"
export PATH="$tc:$PATH" ARCH=arm64 SUBARCH=arm64 CROSS_COMPILE="$LAB/arm64/cross-bin/aarch64-linux-androidkernel-"
export KBUILD_BUILD_TIMESTAMP="Thu Jan 1 00:00:00 UTC 2026" KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=lab
params=(KBUILD_SRC=../tree -f ../tree/Makefile ARCH=arm64 CROSS_COMPILE="$CROSS_COMPILE"
    CC="$tc/real-aarch64-linux-android-gcc" HOSTCC="gcc -fcommon" HOSTCXX="g++ -fcommon"
    KCFLAGS="-idirafter ../tree/arch/arm/mach-msm/include -gno-record-gcc-switches -fdebug-prefix-map=$out=/usr/src/ctc/out -fdebug-prefix-map=$tc=/usr/src/ctc/cc"
    KAFLAGS="-fdebug-prefix-map=$out=/usr/src/ctc/out -Wa,--debug-prefix-map,$out=/usr/src/ctc/out"
    LOCALVERSION=-ctc64-rev11-lab)
if [ ! -s "$out/include/config/auto.conf" ] || [ "$out/.config" -nt "$out/include/config/auto.conf" ]; then
    (cd "$out"; make "${params[@]}" olddefconfig)
fi
python3 -B "$WORK/tools/next/native_profile.py" diff "$1"
shift
cd "$out"
nice -n 10 make -k -j"${JOBS:-7}" "${params[@]}" "$@"
if test -s vmlinux; then file vmlinux; sha256sum .config arch/arm64/boot/Image.gz; fi
