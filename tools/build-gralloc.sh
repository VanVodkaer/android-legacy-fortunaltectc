#!/bin/bash
set -euo pipefail
cd "$TOP"
dir=build/gralloc-ctc
mkdir -p "$dir"
for lib in libc libdl; do
    debugfs -R "dump /system/apex/com.android.runtime/lib/bionic/$lib.so $dir/$lib.so" build/source.img 2>/dev/null
done
debugfs -R "dump /system/lib/liblog.so $dir/liblog.so" build/source.img 2>/dev/null
debugfs -R "dump /system/vendor/lib/hw/gralloc.msm8916.so $dir/qcom.so" build/source.img 2>/dev/null
test "$(sha256sum "$dir/qcom.so" | cut -d' ' -f1)" = 264ef8631a5f8dfaf1473fa59274f29913e93817fa7d4c1e86e1b6e24635a24b
arm-linux-gnueabi-readelf --dyn-syms -W "$dir/qcom.so" | grep 'gralloc_alloc_sizeEP14alloc_device_tiiiiPPK13native_handlePii$'
flags=(--sysroot="$TOP/cross" -O2 -std=gnu11 -Wall -Wextra -Werror -march=armv7-a -marm -mfloat-abi=soft)
arm-linux-gnueabi-gcc "${flags[@]}" -static "$WORK/tools/test-gralloc.c" -o "$dir/test"
qemu-arm-static "$dir/test"
opt=()
dst=gralloc.ctc.so
if [[ "${1:-}" == --trial ]]; then opt=(-DCTC_TRIAL -llog); dst=gralloc-trial.so; fi
arm-linux-gnueabi-gcc "${flags[@]}" -fvisibility=hidden -fstack-protector-strong -fPIC -shared -nostdlib \
    -Wl,--no-undefined,-z,now,-z,relro,-z,noexecstack,--hash-style=both,-soname,gralloc.ctc.so \
    -s -o "$dir/$dst" "$WORK/tools/ctc-gralloc.c" -L"$dir" "${opt[@]}" -ldl -lc
arm-linux-gnueabi-readelf --dyn-syms -W "$dir/$dst" | grep ' 176 OBJECT .* HMI$'
cp "$dir/$dst" "$WORK/work/$dst"
sha256sum "$WORK/work/$dst"
