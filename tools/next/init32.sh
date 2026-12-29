#!/bin/bash
# Independent cold-start probe. Test system is read-only. Data/cache are optional
# empty temporary virtual disks. No real block device, network or USB forwarding.
set -euo pipefail
cd "$LAB/virtual32"
case "${1:-reference}" in
reference)
    ramdisk="$PWD/ref-r11-initrd.gz"
    system="$TOP/build/system.img"
    ;;
cross)
    ramdisk="$PWD/ref-r11-initrd.gz"
    system="$LAB/arm64/control/arm32/system.img"
    ;;
ctc)
    ramdisk="$LAB/los19/out/target/product/fortunaltectc/ramdisk.img"
    system="${CONTROL_IMAGE:?}"
    ;;
*) exit 2;;
esac
suffix=''
if [ "${OVERLAY:-0}" = 1 ];then
    test "${SCRATCH:-0}" = 1
    if [ "${REUSE_OVERLAY:-0}" != 1 ];then
        python3 "$WORK/tools/next/virt_overlay.py" "${1:-reference}"
    fi
    view="${1:-reference}"
    if [ "${ICOUNT:-0}" = 1 ];then view="$view-icount";fi
    system="$PWD/$view-emulator.raw"
    suffix='-overlay'
fi
test -s "$system" -a -f "$system" -a ! -L "$system"
test -s "$ramdisk"
case $(realpath "$system") in "$TOP"/*) ;; *)exit 3;; esac
image="$LAB/arm32/out/arch/arm/boot/zImage"
d="$PWD/probe-${1:-reference}$suffix"
if [ "${SCRATCH:-0}" = 1 ];then d="$d-scratch";fi
accel=(-accel tcg,thread=multi)
if [ "${ICOUNT:-0}" = 1 ];then
    d="$d-icount"
    accel=(-accel tcg,thread=single -icount shift=0,align=off,sleep=off -rtc clock=vm)
fi
mkdir -p "$d"/root/{debug_ramdisk,dev,mnt,proc,sys}
cd "$d"
if gzip -t "$ramdisk" 2>/dev/null;then
    gzip -dc "$ramdisk"|cpio --quiet -i --to-stdout init >root/init
else
    lz4 -dc "$ramdisk"|cpio --quiet -i --to-stdout init >root/init
fi
test -s root/init
chmod 0755 root/init
file root/init
echo '/dev/block/vda /system ext4 ro,barrier=1,noload wait,first_stage_mount' >root/fstab.ctcvirt
extras=()
if [ "${SCRATCH:-0}" = 1 ];then
    # QEMU assigns virtio-mmio devices from high to low. Linux probes the
    # three slots in the opposite order. Keep the first disk as /dev/block/vda.
    for n in cache data; do
        size=256M
        letter=c
        if [ "$n" = data ];then size=3G;letter=b;fi
        disc="$d/$n.empty.ext4"
        test ! -L "$disc"
        if [ ! -e "$disc" ];then
            truncate -s "$size" "$disc"
            mke2fs -q -F -t ext4 -L "$n" -b 4096 -m 0 \
                -O ^64bit,^metadata_csum,^metadata_csum_seed,^orphan_file "$disc"
        fi
        test -f "$disc" && test "$(blkid -p -s LABEL -o value "$disc")" = "$n"
        extras+=(-drive "file=$disc,if=none,id=$n,format=raw,snapshot=on" -device "virtio-blk-device,drive=$n")
        echo "/dev/block/vd$letter /$n ext4 noatime,nosuid,nodev,barrier=1 wait,first_stage_mount" >>root/fstab.ctcvirt
    done
fi
(cd root;find . -print0|LC_ALL=C sort -z|cpio --null -o --format=newc --owner=0:0 --reproducible|gzip -n -1 >../first.gz)
cmdline="console=ttyAMA0,115200 rdinit=/init panic=3 loglevel=7 androidboot.hardware=ctcvirt androidboot.console=ttyAMA0 androidboot.fstab_suffix=ctcvirt androidboot.boot_devices=virtio-mmio androidboot.serialno=CTCLAB"
cmdline="$cmdline video=vfb:540x960-32,bpp=32,memsize=8388608"
echo "Virtual ARMv7 first-stage init ${1:-reference}, no network, no writable backing files"
r=0
python3 "$WORK/tools/next/monitor_init.py" "${VM_LIMIT:-34}" qemu-system-arm -L "$LHOST/usr/share/qemu" \
    -nodefaults -no-user-config -nic none -display none -serial stdio -monitor none -no-reboot \
    -machine virt,gic-version=2,highmem=off -global virtio-mmio.force-legacy=true \
    "${accel[@]}" -cpu "${VCPU:-max}" -m 1024M -smp 4 -kernel "$image" -initrd "$PWD/first.gz" \
    "${extras[@]}" -drive "file=$system,if=none,id=system,format=raw,readonly=on" -device virtio-blk-device,drive=system \
    -append "$cmdline" >console.log 2>&1 || r=$?
echo "exit $r"
grep -aE 'init:|Kernel panic|[Ff]ailed|[Ff]atal|reboot:|firmware/android|SELinux:|SELinux policy|qemu-system|CTC_BOOTCOMPLETE|\[host\]' console.log |tail -14|cut -c1-175 || true
exit "$r"

