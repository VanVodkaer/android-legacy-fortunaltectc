#!/usr/bin/env bash
# Android 13 virtual kernel only. No physical device paths, host installation or cross-device boot images.
set -euo pipefail
: "${K13:?}" "${LHOST:?}" "${CL:?}" "${F13:?}" "${Z13:?}"
cd "$K13/ack"
[[ "$(id -u)" != 0 && -f arch/arm64/configs/gki_defconfig && ! -e .config && "$1" =~ ^[0-9]{2}$ ]]
out="$K13/out$1"
export M4="$LHOST/usr/bin/m4" ARCH=arm64 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=qemu KBUILD_BUILD_TIMESTAMP='Thu Jan 1 00:00:00 UTC 2026' KBUILD_BUILD_VERSION=1 LLVM=1 LLVM_IAS=1
export HOSTCFLAGS="-I$LHOST/usr/include -I$LHOST/usr/include/x86_64-linux-gnu"
export HOSTLDLIBS="-L$LHOST/usr/lib/x86_64-linux-gnu"
export PATH="$CL/bin:$PATH"
make_k(){ make -s O="$out" LLVM=1 LLVM_IAS=1 HOSTCFLAGS="$HOSTCFLAGS" HOSTLDLIBS="$HOSTLDLIBS" "$@"; }
[[ "$out" = "$(realpath -m "$out")" ]]
if [[ "${2-}" != resume ]];then
    mkdir "$out"
    make_k gki_defconfig
    cp "$out/.config" "$out/from-gki"
    scripts/config --file "$out/.config" --disable LOCALVERSION_AUTO --set-str LOCALVERSION '-ctc-virt13' \
      --disable DEBUG_INFO --disable DEBUG_INFO_BTF --disable LTO_CLANG_FULL --enable LTO_CLANG_THIN \
      --enable VIRTIO_MENU --enable VIRTIO --enable VIRTIO_MMIO --enable VIRTIO_BLK --enable VIRTIO_INPUT \
      --enable VIRTIO_CONSOLE --enable INPUT_EVDEV --enable DRM --enable DRM_VIRTIO_GPU \
      --enable FB --enable VT --enable VT_CONSOLE --enable VT_HW_CONSOLE_BINDING --enable FB_MODE_HELPERS \
      --enable FRAMEBUFFER_CONSOLE --enable FRAMEBUFFER_CONSOLE_DETECT_PRIMARY --disable FRAMEBUFFER_CONSOLE_DEFERRED_TAKEOVER \
      --enable DRM_FBDEV_EMULATION --set-val DRM_FBDEV_OVERALLOC 200 --enable DRM_KMS_HELPER \
      --enable ZRAM --enable ZSMALLOC --disable ZRAM_DEF_COMP_LZORLE --enable ZRAM_DEF_COMP_LZ4 \
      --enable RTC_DRV_PL031 --enable SERIAL_AMBA_PL011_CONSOLE --enable HW_RANDOM_VIRTIO \
      --enable COMPAT --enable IKCONFIG --enable IKCONFIG_PROC --enable ASHMEM --enable ANDROID_BINDERFS
    make_k olddefconfig
fi
python3 -B "$Z13/checkmatrix.py" "$F13/matrix-7.xml" "$out/.config" 5.15.194 |tee "$out/requirements.json"
for c in VIRTIO_BLK VIRTIO_MMIO VIRTIO_INPUT VT VT_CONSOLE FRAMEBUFFER_CONSOLE DRM_VIRTIO_GPU DRM_FBDEV_EMULATION DRM_KMS_HELPER ZRAM ZRAM_DEF_COMP_LZ4 COMPAT CFI_CLANG SHADOW_CALL_STACK SECURITY_SELINUX ASHMEM ANDROID_BINDERFS;do
    grep -qx "CONFIG_$c=y" "$out/.config" || { echo "missing $c";exit 1; }
done
make_k -j6 Image
cd "$out"
sha256sum .config arch/arm64/boot/Image > hashes.txt
cat hashes.txt

