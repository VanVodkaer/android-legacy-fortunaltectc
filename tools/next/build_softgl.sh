#!/bin/bash
# Reuse the generated 12L graph in a private mount namespace with a fresh,
# independent output tree. Never install these libraries into a phone build.
set -euo pipefail
cd "$LAB/los19"
f=out/soong/.intermediates/external/swiftshader/src
targets=()
for name in libEGL_swiftshader libGLESv1_CM_swiftshader libGLESv2_swiftshader;do
    targets+=("$f/$name/android_arm_armv8-a_shared/$name.so")
done
targets+=("out/target/product/fortunaltectc/obj/SHARED_LIBRARIES/gralloc.default_intermediates/gralloc.default.so")
nj=prebuilts/build-tools/linux-x86/bin/ninja
aux="$LAB/virtual32/soft-build"
if [ "${1:-}" != private ];then
    mkdir -p "$aux"/{out/soong/.bootstrap/bin,lib}
    test ! -L "$aux" -a ! -L "$aux/out"
    python3 -B "$(dirname "$0")/virt_buffers.py"
    for base in combined-lineage_fortunaltectc.ninja build-lineage_fortunaltectc{,-package}.ninja soong/build.ninja soong/.bootstrap/bin/{gotestmain,gotestrunner};do
        test -s "out/$base"
        if [ ! -e "$aux/out/$base" ] || [ "out/$base" -nt "$aux/out/$base" ];then
            cp -pL --reflink=auto "out/$base" "$aux/out/$base"
        fi
    done
    exec unshare -rm --propagation private bash "$0" private
fi
test "$(id -u)" = 0
mount --bind "$PWD" "$PWD"
mount -o remount,bind,ro "$PWD"
for name in gralloc.cpp framebuffer.cpp;do
    p=hardware/libhardware/modules/gralloc/"$name"
    mount --bind "$aux/layer/$p" "$PWD/$p"
    mount -o remount,bind,ro "$PWD/$p"
done
mount --bind "$aux/out" "$PWD/out"
# chdir again so the process's cwd points at the newly mounted tree.
# Check relative paths as well: Ninja and its child processes use both.
cd -P "$LAB"
cd -P "$LAB/los19"
test out -ef "$aux/out" && test "$PWD/out" -ef "$aux/out" || exit 6
grep -q 'usage &= ~GRALLOC_USAGE_HW_FB;' hardware/libhardware/modules/gralloc/gralloc.cpp
test -w out -a ! -w build/soong/soong_ui.bash
test "$(findmnt -n -o OPTIONS "$PWD" |cut -d, -f1)" = ro
ulimit -n 65536 2>/dev/null || true
export PATH="$PWD/prebuilts/build-tools/path/linux-x86":/usr/bin:/bin:/usr/sbin:/sbin:"$LAB/host/bin"
unset LD_LIBRARY_PATH PYTHONPATH LIBRARY_PATH BISON_PKGDATADIR PKG_CONFIG_PATH CC CXX
export LANG=C.UTF-8 LC_ALL=C.UTF-8
export OUT_DIR=out GOMAXPROCS=3 PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$PWD/out/temp"
mkdir -p "$TMPDIR"
echo "Independent offline SwiftShader intermediates $(date -u +%FT%TZ)"
nice -n 14 "$nj" -j"${SOFT_JOBS:-3}" -f out/combined-lineage_fortunaltectc.ninja "${targets[@]}"
for t in "${targets[@]}";do
    readelf -h "$t" |grep -q 'Machine: *ARM'
    cp "$t" "$aux/lib/"
done
(cd "$aux/lib";sha256sum lib*swiftshader.so gralloc.default.so)

