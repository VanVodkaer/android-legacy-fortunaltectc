#!/bin/bash
# Native Linux host build. This script never invokes adb or a device installer.
set -e
: "${LAB:?Set LAB to the directory containing the los19 source tree}"
test -d "$LAB/los19/build/soong"
if test "${CTC_BUILD_LOCK:-0}" = 0;then
    export CTC_BUILD_LOCK=1
    exec flock "$LAB/los-build.lock" bash "$0" "$@"
fi
cd "$LAB/los19"
# Old AOSP RenderScript Clang loads these ABI-v5 libraries via $ORIGIN.
# Resolve them within the same pinned host tree, without host-wide changes.
if [ "${CTC_CLANG_CHECKED:-0}" = 0 ];then
    dest=prebuilts/clang/host/linux-x86/clang-3289846
    mkdir -p out/{,soong/}host/linux-x86/lib64
    for lib in libncurses.so.5 libtinfo.so.5;do
        src=prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.17-4.8/sysroot/usr/lib/$lib
        test -s "$src"
        if [ ! -e "$dest/lib64/$lib" ];then ln -sr "$src" "$dest/lib64/$lib";fi
        cmp -s "$src" "$dest/lib64/$lib"
        for hostdir in out/{,soong/}host/linux-x86/lib64;do
            dst="$hostdir/$lib"
            if [ ! -e "$dst" ];then ln -sr "$src" "$dst";fi
            cmp -s "$src" "$dst"
        done
    done
    env -u LD_LIBRARY_PATH "$dest/bin/clang.real" --version |head -1
    export CTC_CLANG_CHECKED=1
fi
test -f prebuilts/gradle-plugin/Android.bp
if [ -d /mnt/c ] && mountpoint -q /mnt/c && [ "$(df --output=avail -BG /mnt/c | tail -1|tr -dc 0-9)" -lt 62 ];then
    echo "Low WSL host storage, stopped before starting the next build";exit 85
fi
export PATH=/usr/bin:/bin:/usr/sbin:/sbin:"$LAB/host/bin"
unset LD_LIBRARY_PATH PYTHONPATH LIBRARY_PATH BISON_PKGDATADIR PKG_CONFIG_PATH CC CXX
export LANG=C.UTF-8 LC_ALL=C.UTF-8
export BUILD_USERNAME=ctc BUILD_HOSTNAME=lab
export USE_CCACHE=0
export GOMAXPROCS=5
export ANDROID_BUILD_TOP=$PWD
export TARGET_PRODUCT=lineage_fortunaltectc TARGET_BUILD_VARIANT=userdebug TARGET_BUILD_TYPE=release
export LINEAGE_BUILD=fortunaltectc LINEAGE_BUILDTYPE=UNOFFICIAL
export OUT_DIR=out
ulimit -n 65536 2>/dev/null || true
echo "BUILD started $(date -u +%FT%TZ) $*"
exec nice -n 6 build/soong/soong_ui.bash --make-mode -j"${JOBS:-5}" "$@"

