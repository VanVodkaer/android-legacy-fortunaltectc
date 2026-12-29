#!/bin/bash
# Build the runtime libraries and optionally init for the virtual test using the
# already generated product graph. All outputs are a private copy-on-write view.
set -euo pipefail
: "${LAB:?}"
d="$LAB/compat32"
sourcebase=$LAB/los19
if [ "${1:-}" != inner ];then
    mkdir -p "$d"/{lib,base,upper,work}
    for f in lib base upper work source;do test ! -L "$d/$f";done
    test ! -L "$d"
    test -s "$d/source/art/libartbase/base/memfd.cc"
    test -z "$(ls -A "$d/base")"
    cd /
    export CTC_PARENT_MOUNT_NS="$(readlink /proc/self/ns/mnt)"
    exec unshare -rm --propagation private bash "$(realpath "$0")" inner
fi
test "$(id -u)" = 0 && test "$(readlink /proc/self/ns/mnt)" != "${CTC_PARENT_MOUNT_NS:?}" || exit 2
mount --bind "$sourcebase" "$d/base"
mount -o remount,bind,ro "$d/base"
mount -t overlay -o "ro,userxattr,lowerdir=$d/source:$d/base" overlay "$sourcebase"
mount -t overlay -o "userxattr,lowerdir=$d/base/out,upperdir=$d/upper,workdir=$d/work" overlay "$sourcebase/out"
cd -P "$sourcebase"
test ! out -ef "$d/base/out"
test -w out && test ! -w "$d/base/out" && test ! -w build/soong/soong_ui.bash
test "$(findmnt -n -o FSTYPE "$PWD/out")" = overlay
test "$(findmnt -n -o OPTIONS "$PWD" |cut -d, -f1)" = ro
grep -q HasCtcMemfdBackport art/libartbase/base/memfd.cc
grep -q ProcessGroupControllerName system/core/libprocessgroup/processgroup.cpp
j=prebuilts/build-tools/linux-x86/bin/ninja
n=out/combined-lineage_fortunaltectc.ninja
m=out/soong/.intermediates
targets=("$m/art/libartbase/libartbase/android_arm_armv8-a_shared_apex31/libartbase.so"
         "$m/system/core/libprocessgroup/libprocessgroup/android_arm_armv8-a_shared/libprocessgroup.so"
         "$m/system/core/libprocessgroup/setup/libprocessgroup_setup/android_arm_armv8-a_shared/libprocessgroup_setup.so")
if [ "${CTC_SCHED_PROFILE:-0}" = 1 ]; then
    targets+=("$m/system/core/init/init_second_stage/android_arm_armv8-a/init")
fi
if [ "${CTC_SYSTEMUI:-0}" = 1 ]; then
    targets=("$m/frameworks/base/packages/SystemUI/SystemUI/android_common/SystemUI.apk")
    export JAVA_TOOL_OPTIONS="-XX:ActiveProcessorCount=2"
fi
for f in "${targets[@]}";do test -f "$d/base/$f";done
ulimit -n 65536 2>/dev/null || true
export JAVA_HOME="$PWD/prebuilts/jdk/jdk11/linux-x86"
export PATH="$JAVA_HOME/bin":"$PWD/prebuilts/build-tools/path/linux-x86":/usr/bin:/bin:/usr/sbin:/sbin:"$LAB/host/bin"
unset LD_LIBRARY_PATH PYTHONPATH LIBRARY_PATH BISON_PKGDATADIR PKG_CONFIG_PATH CC CXX
export LANG=C.UTF-8 LC_ALL=C.UTF-8
export OUT_DIR=out GOMAXPROCS=2 PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$PWD/out/temp"
mkdir -p "$TMPDIR"
nice -n 13 "$j" -n -j2 -f "$n" "${targets[@]}" >"$d/plan"
head -3 "$d/plan" |cut -c1-144
tail -2 "$d/plan"|cut -c1-144
if [ "${CTC_DRYRUN:-0}" = 1 ]; then exit 0;fi
test "$(wc -l < "$d/plan")" -lt 240 || exit 3
nice -n 13 "$j" -j"${CTC_JOBS:-2}" -f "$n" "${targets[@]}"
for f in "${targets[@]}";do
    dest="$d/upper/${f#out/}"
    cmp "$f" "$dest"
    test ! "$f" -ef "$d/base/$f"
    if cmp -s "$f" "$d/base/$f";then echo "No change: $f";exit 5;fi
    cp "$f" "$d/lib/"
done
ls -l "$d/lib"

