#!/bin/bash
# Experimental dual-ABI virtual product. Source is read-only. Private build tree.
set -euo pipefail
: "${LAB:?Set LAB to workspace containing los19}"
a="$LAB/a53-product"
prepare=prepare_a53.py
if [ "${CTC_GRAPHICS_POLICY:-}" = 32 ];then
    a="$LAB/emulator-policy32"
    prepare=prepare_gfx_policy.py
    case "$*" in 'selinux_policy'|'private selinux_policy'|'view-check'|'private view-check') ;; *)exit 4;;esac
fi
if [ "${1:-}" != private ]; then
    if [ "${CTC_BUILD_LOCK:-0}" != 1 ];then
        export CTC_BUILD_LOCK=1
        exec flock "$LAB/los-build.lock" bash "$0" "$@"
    fi
    python3 -B "$(dirname "$0")/$prepare"
    mkdir -p "$a"/{view,out}
    test ! -L "$a" && test ! -L "$a/out" && test ! -L "$a/view"
    test -z "$(ls -A "$a/view")"
    floor=65
    if [ -e "$a/out/soong/soong.variables" ];then floor=36;fi
    if mountpoint -q /mnt/c && [ "$(df --output=avail -BG /mnt/c |tail -1|tr -dc 0-9)" -lt "$floor" ];then
        echo "Insufficient free host storage";exit 85
    fi
    exec unshare -rm --propagation private bash "$0" private "$@"
fi
shift
test "$(id -u)" = 0
mount -t overlay -o "ro,userxattr,lowerdir=$a/overlay:$LAB/los19" overlay "$a/view"
mount --bind "$a/out" "$a/view/out"
cd /
cd -P "$a/view"
test "$PWD/out" -ef "$a/out"
test out -ef "$a/out"
test ! out -ef "$LAB/los19/out"
test -w out && test ! -w build/soong/soong_ui.bash
test "$(findmnt -n -o OPTIONS "$PWD" |cut -d, -f1)" = ro
if [ "${CTC_GRAPHICS_POLICY:-}" = 32 ];then
    test -s device/samsung/fortunaltectc/lineage_ctcvirt32.mk
    test -s device/ctc/virt-screen/sepolicy/surfaceflinger.te
else
    test -s device/ctc/ctcvirt64/manifest.xml
fi
echo 'Independent out verified'
if [ "${1:-}" = view-check ];then exit 0;fi
dest=prebuilts/clang/host/linux-x86/clang-3289846
mkdir -p out/{,soong/}host/linux-x86/lib64
for lib in libncurses.so.5 libtinfo.so.5;do
    src=prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.17-4.8/sysroot/usr/lib/$lib
    cmp -s "$src" "$dest/lib64/$lib"
    for hostdir in out/{,soong/}host/linux-x86/lib64;do
        dst="$hostdir/$lib"
        if [ ! -e "$dst" ];then ln -sr "$src" "$dst";fi
        cmp -s "$src" "$dst"
    done
done
export PATH=/usr/bin:/bin:/usr/sbin:/sbin:"$LAB/host/bin"
unset LD_LIBRARY_PATH PYTHONPATH LIBRARY_PATH BISON_PKGDATADIR PKG_CONFIG_PATH CC CXX
export LANG=C.UTF-8 LC_ALL=C.UTF-8
export BUILD_USERNAME=ctc BUILD_HOSTNAME=lab
export USE_CCACHE=0 GOMAXPROCS=5 ANDROID_BUILD_TOP=$PWD
export TARGET_PRODUCT=lineage_ctcvirt64 TARGET_BUILD_VARIANT=userdebug TARGET_BUILD_TYPE=release
export LINEAGE_BUILD=ctcvirt64 LINEAGE_BUILDTYPE=UNOFFICIAL
if [ "${CTC_GRAPHICS_POLICY:-}" = 32 ];then
    export TARGET_PRODUCT=lineage_ctcvirt32 LINEAGE_BUILD=fortunaltectc
fi
export OUT_DIR=out
ulimit -n 65536 2>/dev/null || true
echo "Virtual product $TARGET_PRODUCT $(date -u +%FT%TZ) $*"
exec nice -n 9 build/soong/soong_ui.bash --make-mode -j"${JOBS:-5}" "$@"

