#!/bin/bash
# Read the HW1 and IO2 archives and run their existing compatibility suite on IO3.
set -euo pipefail
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
test "$(id -u)" != 0
cd "$1/Native64-IO2"
root="$2"
out="$3"
test -d "$root/build/tree" && test -s "$root/build.json" && test ! -e "$out"
mkdir "$out"
tc="$LAB/los19/prebuilts/gcc/linux-x86/aarch64/aarch64-linux-android-4.9"
export TC="$tc/bin"
a64="$root/build/out"
ref="$TOP/build/r115/primary05/out"
test -s "$ref/vmlinux"
grep -Fxq 'CONFIG_CTC_DT_SIMSLOT=y' "$a64/.config"
grep -Fxq 'CONFIG_EXT4_FS_POSIX_ACL=y' "$a64/.config"
grep -Fxq 'CONFIG_ARM64=y' "$a64/.config"
python3 -IBu Source/slot_lab/run_cases.py "$LAB" "$root/build/tree/drivers/misc/ctc_slot.c" Evidence/arm.config Evidence/ctc-rev11.dtb Evidence/profile.json "$out/cases"
s=Source/abi_rev11
python3 -IBu "$s/peripheral.py" "$out/layout" "$a64" "$tc"
python3 -IBu "$s/transport.py" "$out/wire" --a64 "$a64" --tc "$TC"
python3 -IBu "$s/abi.py" "$out/isp" --run --a64-out "$a64" --a64-cc "$TC/real-aarch64-linux-android-gcc" --a64-prefix "$TC/aarch64-linux-androidkernel-"
python3 -IBu "$s/board.py" Evidence/ctc-rev11.dtb "$ref/vmlinux" "$a64/vmlinux" "$out/board.json" --hw1-boot "$TOP/build/r115/full01/boot.img"

