#!/bin/bash
set -euo pipefail
WORK=${WORK:-$(cd "$(dirname "$0")/.." && pwd)}
TOP=${TOP:-$HOME/g5309w}
cd "$TOP"
export PATH="$TOP/cross/usr/bin:$PATH"
export LD_LIBRARY_PATH="$TOP/cross/usr/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-}"
Z="$TOP/refs/zlib"
MB="$TOP/refs/mbedtls"
B="$TOP/updater"
mkdir -p "$B"/{arm,host} "$WORK/work/installer" "$Z" "$MB"
for name in zlib mbedtls; do
    if [[ ! -e "$TOP/refs/$name/README.md" && ! -e "$TOP/refs/$name/README" ]]; then
        tar -xzf "$WORK/downloads/$name.tar.gz" -C "$TOP/refs/$name" --strip-components=1
    fi
done
cd "$B"
for arch in arm host; do
    if [[ $arch == arm ]]; then
        cc=(arm-linux-gnueabi-gcc --sysroot="$TOP/cross" -march=armv7-a -mfloat-abi=soft -marm)
    else
        cc=(gcc)
    fi
    common=(-O2 -ffunction-sections -fdata-sections -fstack-protector-strong -D_FORTIFY_SOURCE=2
        -D_FILE_OFFSET_BITS=64 -DNOCRYPT -I"$Z" -I"$Z/contrib/minizip" -I"$MB/include" -I"$B")
    link=(-Wl,--gc-sections,-z,noexecstack -static -s)
    app=("$WORK/tools/update.c" -Wall -Wextra -Werror)
    cd "$B/$arch"
    for src in "$Z"/{adler32,crc32,inflate,inftrees,inffast,zutil}.c "$Z"/contrib/minizip/{ioapi,unzip}.c "$MB"/library/{sha256,platform_util}.c; do
        obj="$(basename "$src" .c).o"
        if [[ ! -f "$obj" || "$src" -nt "$obj" ]]; then
            "${cc[@]}" "${common[@]}" -c "$src" -o "$obj"
        fi
    done
    for mode in release fixture; do
        extra=()
        [[ $mode != fixture ]] || extra=(-DFIXTURE)
        "${cc[@]}" "${common[@]}" "${app[@]}" "${extra[@]}" -DPROBE_ONLY sha256.o platform_util.o "${link[@]}" -o "probe-$mode"
        if [[ -e "$B/payload.h" ]]; then
            "${cc[@]}" "${common[@]}" "${app[@]}" "${extra[@]}" ./*.o "${link[@]}" -o "install-$mode"
        fi
    done
    file probe-release
done
cp "$B/arm/probe-release" "$WORK/work/installer/probe"
if [[ -e "$B/payload.h" ]]; then
    cp "$B/arm/install-release" "$WORK/work/installer/install"
fi
