#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Isolated QEMU ARM64 experiment.  No flashable image or physical device handling.
set -euo pipefail
test "$(id -u)" -ne 0
test "$#" -eq 3
type="$1"
original="$(realpath "$2")"
dir="$(realpath -m "$3")"
test ! -e "$dir" && test ! -L "$dir" || exit 2
case "$type" in
    test) expected=0cdac3d94a32cf8ca33338d7d0dd635701104e91e15e2ad926ed74556ba74af4 ;;
    view) expected=f00fce941dea78400e98bd32015745bded9eb33b593fb02ca98ec0194892ebac ;;
    *) exit 3 ;;
esac
test "$(sha256sum "$original"|cut -d' ' -f1)" = "$expected"
test -n "$LAB";test -n "$LHOST"
cd "$LAB/guest64a/tree"
test -s drivers/android/ashmem.c
test -s drivers/block/zram/Kconfig
test -s "$LAB/guest64a/recipe/guest64.json"
mkdir "$dir"
cp "$original" "$dir/.config"
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LC_ALL=C
export M4="$(command -v m4)"
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=lab
export KBUILD_BUILD_TIMESTAMP='Thu Jan 1 00:00:00 UTC 2026'
export HOSTCFLAGS="-I$LHOST/usr/include -I$LHOST/usr/include/x86_64-linux-gnu"
export HOSTLDFLAGS="-L$LAB/host/lib -L$LHOST/usr/lib/x86_64-linux-gnu"
export LIBRARY_PATH="$LAB/host/lib:$LHOST/usr/lib/x86_64-linux-gnu"
scripts/config --file "$dir/.config" -e ZRAM -e ZRAM_BACKEND_LZ4 -e ZRAM_DEF_COMP_LZ4 \
    -d ZRAM_BACKEND_LZO -d ZRAM_WRITEBACK -d ZRAM_MEMORY_TRACKING \
    -d ZRAM_MULTI_COMP -d ZRAM_TRACK_ENTRY_ACTIME
kernel_make() { nice -n 16 make -j"$JOBS" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- O="$dir" "$@"; }
kernel_make olddefconfig
for item in SWAP PSI ZSMALLOC ZRAM ZRAM_BACKEND_LZ4 ZRAM_DEF_COMP_LZ4 LZ4_COMPRESS ANDROID_BINDER_IPC SECURITY_SELINUX COMPAT;do
    grep -qx "CONFIG_$item=y" "$dir/.config" || { echo "Missing $item";exit 8; }
done
grep -qx 'CONFIG_ZRAM_DEF_COMP="lz4"' "$dir/.config"
! grep -qx 'CONFIG_ZRAM_WRITEBACK=y' "$dir/.config" || exit 9
python3 -IB - "$original" "$dir/.config" <<'PY'
from pathlib import Path
import sys,re,json
def config(p):
    return dict(l.rstrip().split('=',1) for l in Path(p).read_text().splitlines() if l.startswith('CONFIG_'))
a,b=map(config,sys.argv[1:])
delta={k:(a.get(k),b.get(k)) for k in sorted(a.keys()|b.keys()) if a.get(k)!=b.get(k)}
print('Options',delta)
if any(not re.fullmatch('CONFIG_(ZRAM(_.*)?|ZSMALLOC|LZ4_COMPRESS|ZPOOL|ZS_HANDLE_SIZE|ZSMALLOC_CHAIN_SIZE)',k) or v[0] is not None for k,v in delta.items()):
    raise ValueError('unrelated config change')
Path(sys.argv[2]).with_name('delta.json').write_text(json.dumps(delta,sort_keys=True,indent=2)+'\n')
PY
kernel_make Image Image.gz
cd "$dir"
sha256sum .config arch/arm64/boot/Image arch/arm64/boot/Image.gz |tee hashes.txt
echo "PASS isolated $type zram"

