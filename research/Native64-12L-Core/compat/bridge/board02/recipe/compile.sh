#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Build in a NEW Linux directory. This script only compiles an unwrapped kernel.
set -eu -o pipefail
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
: "${TC:?Set TC to the bin directory of Android AArch64 GCC 4.9}"
src=$(cd "$2" && pwd -P)
extra=$(cd "$(dirname "$0")" && pwd -P)
tc=$(cd "$TC" && pwd -P)
toolroot=$(cd "$tc/.." && pwd -P)
test -x "$tc/real-aarch64-linux-android-gcc"
test $# -eq 2
[[ "$1" == /* && "$1" != *' '* && "$tc" != *' '* ]]
(cd "$src"; sha256sum --quiet -c inputs.sha256)
mkdir -- "$1"
cd "$1"
echo "Rebuild directory: $PWD"
mkdir tree cross-bin out
tar --no-same-owner -xJf "$src/ctc-baseline.tar.xz" -C tree
patch --quiet --forward --binary --batch --fuzz=0 -p1 -d tree < "$src/rev11-arm64.patch"
python3 -I -B - "$src" <<'PY'
import sys, json
from pathlib import Path
src=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(src))
from native_snapshot import inventory,check
info=json.loads((src/'source.json').read_bytes())
files,h=inventory(Path('tree').resolve())
check(len(files)==info['result_files'] and h==info['result'],'Patched source differs')
print('Source verified',len(files),h)
PY
patch --quiet --forward --binary --batch --fuzz=0 -p1 -d tree < "$extra/io1.patch"
python3 -I -B - "$extra" <<'PY'
import hashlib,json,sys
from pathlib import Path
edits=json.loads((Path(sys.argv[1])/'edits.json').read_text())
if sorted(edits)!=['drivers/video/fbmem.c','sound/core/control_compat.c']:raise ValueError('unexpected files')
for f,r in edits.items():
    if hashlib.sha256((Path('tree')/f).read_bytes()).hexdigest()!=r['output']:raise ValueError('revision '+f)
PY
python3 -IB "$extra/slot_kernel.py" apply tree
patch --batch --binary --forward --fuzz=0 -p1 -d tree < "$extra/mmap-abi.diff"
patch --batch --binary --forward --fuzz=0 -p1 -d tree < "$extra/abi-calls.diff"
patch --batch --binary --forward --fuzz=0 -p1 -d tree < "$extra/binder-context.diff"
patch --batch --binary --forward --fuzz=0 -p1 -d tree < "$extra/clock-abi.diff"
patch --batch --binary --forward --fuzz=0 -p1 -d tree < "$extra/time64-compat.diff"
patch --batch --binary --forward --fuzz=0 -p1 -d tree < "$extra/statx.diff"
patch --batch --binary --forward --fuzz=0 -p1 -d tree < "$extra/async.diff"
for t in "$tc"/aarch64-linux-androidkernel-*; do
    if [[ $(basename "$t") != aarch64-linux-androidkernel-gcc ]]; then
        ln -s "$t" "cross-bin/$(basename "$t")"
    fi
done
ln -s "$tc/real-aarch64-linux-android-gcc" cross-bin/aarch64-linux-androidkernel-gcc
cp "$src/rev11.config" out/.config
bash tree/scripts/config --file out/.config -d FB_VIRTUAL -e NETFILTER_XT_MATCH_POLICY -e EXT4_FS_POSIX_ACL -e TMPFS_POSIX_ACL
export PATH="$tc:$PATH" ARCH=arm64 SUBARCH=arm64 CROSS_COMPILE="$PWD/cross-bin/aarch64-linux-androidkernel-"
export KBUILD_BUILD_TIMESTAMP="Thu Jan 1 00:00:00 UTC 2026" KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=lab
cd out
out=$PWD
treeroot=$(cd ../tree && pwd -P)
params=(KBUILD_SRC=../tree -f ../tree/Makefile ARCH=arm64 CROSS_COMPILE="$CROSS_COMPILE"
    CC="$tc/real-aarch64-linux-android-gcc" HOSTCC="gcc -fcommon" HOSTCXX="g++ -fcommon"
    KCFLAGS="-idirafter ../tree/arch/arm/mach-msm/include -gno-record-gcc-switches -fno-canonical-system-headers -fdebug-prefix-map=$out=/usr/src/ctc/out -fdebug-prefix-map=$toolroot=/usr/src/ctc/gcc -fdebug-prefix-map=$treeroot=/usr/src/ctc/tree"
    KAFLAGS="-fdebug-prefix-map=$out=/usr/src/ctc/out -Wa,--debug-prefix-map,$out=/usr/src/ctc/out"
    LOCALVERSION=-ctc64-rev11-io3)
make "${params[@]}" olddefconfig
grep -Fxq 'CONFIG_CTC_DT_SIMSLOT=y' .config
grep -Fxq '# CONFIG_CHECK_SIMSLOT_COUNT is not set' .config
python3 -I -B - "$src" <<'PY'
import json,re,sys
from pathlib import Path
want=json.loads((Path(sys.argv[1])/'wanted.json').read_bytes())
config=dict(re.findall('^CONFIG_(\\w+)=(.+)$',Path('.config').read_text(),re.M))
bad=[(k,v,config.get(k)) for k,v in want.items() if config.get(k,'n')!=v]
if bad:raise SystemExit('Config mismatch '+repr(bad))
print('Profile verified',len(want))
PY
nice -n 14 make -j"${JOBS:-5}" "${params[@]}" Image.gz
file vmlinux
sha256sum .config vmlinux arch/arm64/boot/Image arch/arm64/boot/Image.gz
test -s arch/arm64/boot/Image.gz
echo "Verified. For engineering checks only. No boot image generated."
