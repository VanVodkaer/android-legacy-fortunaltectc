#!/bin/bash
# Build only the Android 12L camera and framework dependencies for the ARMv7 phone in a private, read-only source view.
set -euo pipefail
: "${LAB:?Set LAB to the parent of los19}"
a="${CTC_CAM_WORK:?Choose a new local Linux work directory}"
test "$(realpath -m "$a")" = "$a"
test "$a" != "$LAB/los19"
test "$a" != /
if [ "${1:-}" != private ]; then
    if [ "${CTC_BUILD_LOCK:-0}" != 1 ];then
        export CTC_BUILD_LOCK=1
        exec flock "$LAB/los-build.lock" bash "$0" "$@"
    fi
    test -d "$a/port1/frameworks/base" && test -d "$a/port1/frameworks/av"
    test ! -e "$a/port1/out" || test -d "$a/port1/out"
    mkdir -p -m 700 "$a/out" "$a/view" "$a/port1/out"
    test ! -L "$a/port1" && test ! -L "$a/port1/out"
    test -z "$(find "$a/port1" \( -name '*.rej' -o -type l \) -print -quit)"
    test ! -L "$a" && test ! -L "$a/out" && test ! -L "$a/view"
    test -z "$(ls -A "$a/view")"
    if mountpoint -q /mnt/c && [ "$(df --output=avail -BG /mnt/c |tail -1|tr -dc 0-9)" -lt 140 ];then exit 85;fi
    exec unshare -rm --propagation private bash "$0" private
fi
shift
test "$(id -u)" = 0
mount -t overlay -o "ro,userxattr,lowerdir=$a/port1:$LAB/los19" overlay "$a/view"
mount --bind "$a/out" "$a/view/out"
cd /
cd -P "$a/view"
test "$PWD/out" -ef "$a/out"
test out -ef "$a/out"
test ! out -ef "$LAB/los19/out"
test -w out && test ! -w build/soong/soong_ui.bash
test "$(findmnt -n -o OPTIONS "$PWD" |cut -d, -f1)" = ro
test -f frameworks/av/services/camera/libcameraservice/device1/CameraHardwareInterface.cpp
test -f frameworks/base/core/java/android/hardware/camera2/legacy/LegacyCameraDevice.java
cmp "$a/port1/frameworks/av/camera/aidl/android/hardware/ICameraService.aidl" frameworks/av/camera/aidl/android/hardware/ICameraService.aidl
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
export USE_CCACHE=0 GOMAXPROCS=4 ANDROID_BUILD_TOP=$PWD
export TARGET_PRODUCT=lineage_fortunaltectc TARGET_BUILD_VARIANT=userdebug TARGET_BUILD_TYPE=release
export LINEAGE_BUILD=fortunaltectc LINEAGE_BUILDTYPE=UNOFFICIAL
export OUT_DIR=out
ulimit -n 65536 2>/dev/null || true
echo "Camera build started $(date -u +%FT%TZ)"
exec nice -n 8 build/soong/soong_ui.bash --make-mode -j"${JOBS:-5}" libcamera_client libcameraservice cameraserver libstagefright libmediaplayerservice mediaserver libandroid_runtime framework-minus-apex \
    android.hardware.bluetooth@1.0-impl hwcomposer.msm8916 checkseapp host_init_verifier property_info_checker \
    dexpreopt_bootjar.boot_arm out/target/product/fortunaltectc/system/framework/arm/boot-framework.oat
