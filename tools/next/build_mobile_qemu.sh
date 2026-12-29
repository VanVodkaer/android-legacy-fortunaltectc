#!/bin/bash
# Offline ARMv7 user-space QEMU with a single AArch64 virt machine.
set -eu -o pipefail
cd "$LAB/mobile64"
base=$PWD
src="$base/qemu-8.2.2"
tool="$base/host/rootfs"
libs="$base/rootfs"
lib="$libs/usr/lib/arm-linux-gnueabihf"
export LD_LIBRARY_PATH="$tool/usr/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH"
export PATH="$tool/usr/bin:$PATH"
export PYTHONPATH="$tool/usr/lib/python3/dist-packages"
for wheel in "$tool"/usr/share/python-wheels/*.whl; do export PYTHONPATH="$PYTHONPATH:$wheel";done
export PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1
export PKG_CONFIG_SYSROOT_DIR="$libs" PKG_CONFIG_LIBDIR="$lib/pkgconfig:$libs/usr/share/pkgconfig" PKG_CONFIG_PATH=
export PKG_CONFIG="$(command -v pkg-config)"
export SOURCE_DATE_EPOCH=1767225600 LC_ALL=C.UTF-8
test -s "$src/subprojects/keycodemapdb/README"
if grep -qx 'if unpack_edk2_blobs' "$src/pc-bios/meson.build"; then
    tar -xOf "$base"/sources/qemu/*debian.tar.xz debian/patches/skip-unpack-edk2-blobs.patch |
        patch --batch --fuzz=0 -p1 -d "$src"
fi
grep -qx 'if unpack_edk2_blobs and false' "$src/pc-bios/meson.build"
test -s "$tool/usr/share/python-wheels/pip-24.0-py3-none-any.whl"
test -s "$lib/libfdt.a"
# Make the architecture-specific static libraries visible to Meson's
# find_library(), which looks in the cross GCC's own search paths.
for a in "$lib"/*.a; do
    to="$tool/usr/arm-linux-gnueabihf/lib/$(basename "$a")"
    if [ ! -e "$to" ]; then ln -s "$a" "$to"; fi
done
dev=ctcmobile
build=build-virt
conf=CONFIG_ARM_VIRT=y
if [ "${CTC_DISK:-0}" = 1 ];then
    dev=ctcdisk
    build=build-disk
    conf="$conf
CONFIG_VIRTIO_BLK=y"
fi
cfile="$src/configs/devices/aarch64-softmmu/$dev.mak"
if [ ! -e "$cfile" ];then printf '%s\n' "$conf" > "$cfile"; fi
test "$(cat "$cfile")" = "$conf"
mkdir -p "$base/$build"
cd "$base/$build"
if [ ! -f build.ninja ] || [ "${1:-}" = configure ];then
    "$src/configure" --target-list=aarch64-softmmu --cross-prefix=arm-linux-gnueabihf- \
      --cpu=arm --static --disable-download --disable-install-blobs --disable-docs --disable-tools --disable-werror \
      --without-default-features --without-default-devices --with-devices-aarch64="$dev" \
      --enable-tcg --disable-guest-agent --disable-modules --disable-plugins \
      --enable-fdt=system --disable-debug-info --disable-pie --disable-strip \
      --extra-cflags="--sysroot=$tool -isystem $libs/usr/include -isystem $libs/usr/include/arm-linux-gnueabihf -O2 -ffunction-sections -fdata-sections -ffile-prefix-map=$base=/build/ctc-virt -fno-ident" \
      --extra-ldflags="--sysroot=$tool -L$lib -Wl,--gc-sections"
fi
nice -n 12 ninja -j"${JOBS:-4}" qemu-system-aarch64
arm-linux-gnueabihf-strip -o qemu-a53-armv7 qemu-system-aarch64
file qemu-a53-armv7
readelf -h qemu-a53-armv7 |grep -E 'Class:|Machine:'
readelf -d qemu-a53-armv7 |grep -F 'There is no dynamic section'
sha256sum qemu-a53-armv7

