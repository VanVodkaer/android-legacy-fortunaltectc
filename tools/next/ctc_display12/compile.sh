#!/bin/bash
# Build against the board's bionic and liblog, in a private, empty directory.
set -euo pipefail
umask 077
src=$(realpath "$(dirname "$0")")
: "$TOP12" "$ACT"
D="$PWD"
cd "$TOP12"
bin="$PWD/prebuilts/clang/host/linux-x86/clang-r416183b1/bin"
lib="$ACT/out/target/product/fortunaltectc/obj/SHARED_LIBRARIES"
cc=("$bin/clang" -target armv7a-linux-androideabi31 -march=armv7-a -marm -nostdlib -fpie -fstack-protector-strong -O2
  -isystem bionic/libc/include -isystem bionic/libc/kernel/uapi/asm-arm -isystem bionic/libc/kernel/uapi
  -isystem bionic/libc/kernel/android/uapi -isystem system/logging/liblog/include -isystem bionic/libc/private)
common=bionic/libc/arch-common/bionic
"${cc[@]}" -c "$common/crtbegin.c" -o "$D/start.o"
"${cc[@]}" -c "$common/crtend.S" -o "$D/end.o"
"${cc[@]}" -c -std=gnu11 -Wall -Wextra -Werror "$src/meter.c" -o "$D/meter.o"
"${cc[@]}" -pie -fuse-ld=lld -Wl,-z,relro,-z,now,-z,noexecstack,--no-undefined,--fatal-warnings -s -o "$D/meter" "$D/start.o" "$D/meter.o" "$lib/liblog_intermediates/liblog.so" "$lib/libc_intermediates/libc.so" "$D/end.o"
cd "$D"
gcc -O2 -std=gnu11 -Wall -Wextra -Werror -s "$src/frame.c" -o frame-host
arm-linux-gnueabi-gcc -static -march=armv7-a -O2 -std=gnu11 -Wall -Wextra -Werror -s "$src/frame.c" -o frame-arm
sha256sum meter frame-arm
readelf -W -d meter|grep NEEDED
