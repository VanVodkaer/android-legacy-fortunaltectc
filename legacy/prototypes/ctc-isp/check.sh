set -eu
cd ~/g5309w
export TMPDIR="$PWD/build/ctc-isp"
for k in kernel28r kernel18 kernel28; do
  obj=k28robj
  toolchain/bin/arm-linux-androideabi-gcc-4.9.x -nostdinc -isystem "$PWD/toolchain/lib/gcc/arm-linux-androideabi/4.9.x/include" -I"$k/arch/arm/include" -I"$obj/arch/arm/include/generated" -I"$k/include" -I"$obj/include" -I"$k/arch/arm/include/uapi" -I"$obj/arch/arm/include/generated/uapi" -I"$k/include/uapi" -I"$obj/include/generated/uapi" -include "$k/include/linux/kconfig.h" -D__KERNEL__ -mlittle-endian -I"$k/arch/arm/mach-msm/include" -Os -mabi=aapcs-linux -marm -D__LINUX_ARM_ARCH__=7 -march=armv7-a -msoft-float -Uarm -S "$TMPDIR/abi.c" -o "$TMPDIR/$k.s"
  python3 -B - "$TMPDIR/$k.s" <<'PY' > "$TMPDIR/$k.txt"
import sys, re, pathlib
s=pathlib.Path(sys.argv[1]).read_text()
a=sorted(re.findall(r'^((?:size|offset|command|value)_\w+):\s*\.word\s*(-?\d+)',s,re.M))
assert len(a)>12,len(a)
for key,val in a:
    print(key, ('0x%08x' % (int(val)&0xffffffff) if key.startswith('command_') else val))
PY
done
