#!/bin/bash
set -euo pipefail
WORK="${WORK:-$(cd "$(dirname "$0")/.." && pwd)}"
TOP="${TOP:-$HOME/g5309w}"
export PATH="$TOP/cross/usr/bin:$TOP/sysroot/usr/bin:$PATH"
export LD_LIBRARY_PATH="$TOP/cross/usr/lib/x86_64-linux-gnu:$TOP/sysroot/usr/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-}"
cd "$TOP"
mkdir -p build "$WORK/work"
src="$WORK/tools/ctc-recovery-start.c"
flags=(-Wall -Wextra -Werror -Os -fstack-protector-strong -D_FORTIFY_SOURCE=2)
cc=(arm-linux-gnueabi-gcc --sysroot="$TOP/cross" -march=armv7-a -mfloat-abi=soft -marm
    -ffunction-sections -fdata-sections -static -s -Wl,--gc-sections,-z,noexecstack)
gcc "${flags[@]}" -DCTC_FIXTURE "$src" -o build/ctc-panel-host
build/ctc-panel-host
"${cc[@]}" "${flags[@]}" -DCTC_FIXTURE "$src" -o build/ctc-panel-test
qemu-arm-static build/ctc-panel-test
"${cc[@]}" "${flags[@]}" "$src" -o build/ctc-start
cp build/ctc-start "$WORK/work/ctc-start"
sha256sum "$WORK/work/ctc-start"
