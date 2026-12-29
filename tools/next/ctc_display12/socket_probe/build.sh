#!/bin/bash
# Use the existing target's C++ runtime and headers. Never run init or the thermal daemon.
set -euo pipefail
d="${CTC_CAM_WORK:?}"; t="${TOP12:?}"; probe="$(dirname "$(realpath "$0")")"
b="$d/out/soong/.intermediates/bionic/libc"
clang="$t/prebuilts/clang/host/linux-x86/clang-r416183b1"
p="$d/socket42"
mkdir -m700 "$p"
cd "$p"
for mode in 0 1; do
    src="$t/system/core/init/service_utils.cpp"
    dig=6a12e9e78d225d816ee5804e34fa8777b8abea7c9cebc23fd0a7d2286d3f4859
    if [ "$mode" = 1 ]; then
        src="$d/port1/system/core/init/service_utils.cpp"
        dig=a93cbb194d05e24b308587261c8a2af526f39b1f936d86421d90cff33b312375
    fi
    test "$(sha256sum < "$src" |cut -c1-64)" = "$dig"
    sed -n '/^void Descriptor::Publish() const {$/,/^}$/p' "$src" > "body$mode.inc"
    test "$(grep -c '^void Descriptor::Publish' "body$mode.inc")" = 1
    sed "/^\/\/ PUBLISH_FROM_SYSTEM_CORE_INIT/r body$mode.inc" "$probe/runner.cpp" > "runner$mode.cpp"
    "$clang/bin/clang++" --target=armv7a-linux-androideabi32 -march=armv8-a -mthumb -fPIC -pie \
        -DEXPECT_LEGACY=$mode -std=c++17 -fno-exceptions -fno-rtti -Os \
        -fuse-ld=lld -nostdlib -nostdlib++ -nostdinc++ -isystem "$t/external/libcxx/include" \
        -isystem "$t/bionic/libc/include" -isystem "$t/bionic/libc/kernel/uapi/asm-arm" \
        -isystem "$t/bionic/libc/kernel/uapi" -isystem "$t/bionic/libc/kernel/android/uapi" \
        -isystem "$t/system/core/libcutils/include" -isystem "$t/system/core/libcutils/include_outside_system" \
        -Wl,-z,relro,-z,now,-z,noexecstack,--no-undefined,-s,--dynamic-linker,/system/bin/linker \
        "$b/crtbegin_dynamic/android_arm_armv8-a/crtbegin_dynamic.o" "runner$mode.cpp" \
        "$d/out/target/product/fortunaltectc/system/lib/libc++.so" \
        "$clang/lib64/clang/12.0.7/lib/linux/libclang_rt.builtins-arm-android.a" \
        "$b/libc/android_arm_armv8-a_shared/libc.so" \
        "$b/crtend_android/android_arm_armv8-a/obj/bionic/libc/arch-common/bionic/crtend.o" -o "control$mode"
    sha256sum "control$mode"
done
