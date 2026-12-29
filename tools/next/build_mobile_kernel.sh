#!/bin/bash
# 仅用于模拟器的 AArch64 内核，不生成 Android 引导镜像。
set -euo pipefail
D="$LAB/mobile64/$1"
[[ "$1" =~ ^kern[0-9]+$ ]]
cd "$D/tree"
O="$D/out"
test -s drivers/android/ashmem.c
test -s drivers/android/Makefile
mkdir -p "$O"
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LC_ALL=C
export M4="$(command -v m4)"
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=ctc KBUILD_BUILD_HOST=lab
export KBUILD_BUILD_TIMESTAMP='Thu Jan 1 00:00:00 UTC 2026'
if [ -d "$LHOST/usr/include" ];then
    export HOSTCFLAGS="-I$LHOST/usr/include -I$LHOST/usr/include/x86_64-linux-gnu"
    export HOSTLDFLAGS="-L$LAB/host/lib -L$LHOST/usr/lib/x86_64-linux-gnu"
    export LIBRARY_PATH="$LAB/host/lib:$LHOST/usr/lib/x86_64-linux-gnu"
fi
kernel_step() { nice -n 16 make -j"${JOBS:-3}" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- O="$O" "$@"; }
if [ "${2:-}" = config ] || [ ! -f "$O/.config" ];then
    kernel_step tinyconfig
    scripts/config --file "$O/.config" --set-str LOCALVERSION '-ctc-mobile64' -d LOCALVERSION_AUTO \
      -e EXPERT -e KERNEL_GZIP -e SYSVIPC -e POSIX_TIMERS -e HIGH_RES_TIMERS -e FUTEX -e MULTIUSER \
      -e MEMBARRIER -e PRINTK -e BUG -d COREDUMP -e KALLSYMS -e IKCONFIG -e IKCONFIG_PROC \
      -e SYSCTL -e PROC_SYSCTL -e EPOLL -e SIGNALFD -e TIMERFD -e EVENTFD -e SHMEM -e MEMFD_CREATE \
      -e TTY -e SERIAL_AMBA_PL011 -e SERIAL_AMBA_PL011_CONSOLE -e UNICODE -e ARM_GIC -e ARM_PSCI_FW \
      -e ARCH_VIRT -e OF -e ARM64_4K_PAGES -e ARM64_VA_BITS_39 -e ARM64_PA_BITS_40 \
      -e BINFMT_ELF -e BINFMT_SCRIPT -e ELF_CORE -e ADVISE_SYSCALLS -e MADVISE \
      -e SLUB -e ARM_AMBA -e BLOCK -e BLK_DEV -e VIRTIO_MENU -e VIRTIO_MMIO -e VIRTIO_BLK -e VIRTIO \
      -e DEVTMPFS -e DEVTMPFS_MOUNT -e TMPFS -e TMPFS_POSIX_ACL -e SYSFS -e PROC_FS -e PROC_PAGE_MONITOR \
      -e FILE_LOCKING -e FSNOTIFY -e INOTIFY_USER -e MISC_FILESYSTEMS -e EROFS_FS -e EROFS_FS_ZIP \
      -e NET -e UNIX -e ANDROID_BINDER_IPC -e ANDROID_BINDERFS --set-str ANDROID_BINDER_DEVICES "binder,hwbinder,vndbinder" \
      -e SECURITY -e SECCOMP -e SECCOMP_FILTER -e STACKPROTECTOR -e STACKPROTECTOR_STRONG \
      -e HW_RANDOM -e HW_RANDOM_VIRTIO -e VM_EVENT_COUNTERS -d FTRACE -d FUNCTION_TRACER \
      -d SMP_HOTPLUG -d HOTPLUG_CPU -d NUMA -d DEBUG_INFO -d KVM -d ACPI -d MODULES -d NETDEVICES \
      -d KEYS -d INPUT -d VT -d DRM -d USB_SUPPORT -d SOUND -d COMPAT -d KASAN -d PCI \
      --set-val NR_CPUS 2 --set-val LOG_BUF_SHIFT 14
    kernel_step olddefconfig
fi
for key in SERIAL_AMBA_PL011_CONSOLE POSIX_TIMERS VIRTIO_BLK VIRTIO_MMIO DEVTMPFS_MOUNT \
    EROFS_FS EROFS_FS_ZIP SHMEM MEMFD_CREATE SYSFS PROC_FS TMPFS ANDROID_BINDER_IPC \
    TTY BINFMT_ELF FUTEX FILE_LOCKING EPOLL MULTIUSER SIGNALFD TIMERFD EVENTFD;do
    grep -qx "CONFIG_$key=y" "$O/.config" || { echo "missing $key";exit 3; }
done
if [ "${2:-}" != check ];then
    kernel_step Image
    cp "$O/.config" "$D/config"
    ls -l "$O/arch/arm64/boot/Image"
    sha256sum "$D/config" "$O/arch/arm64/boot/Image"
fi
