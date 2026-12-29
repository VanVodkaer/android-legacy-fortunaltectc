"""Generate a one-write, detached TWRP job. Test the same transaction on private files."""
import sys,hashlib,os,subprocess,tempfile
from pathlib import Path
old_sha='f4ffd5e37e233f7efa956baaf1ee2d79572b32269d8977c82101a113486756c6'
new_sha='5dae41ee7ecd3838fab280219dc22c2832a924552285de26bb081a6f8d920779'
boot_sha='0fff5baefe8059d465075182f20b183ea56e750dbbbb415f0d3197a8ce599580'
size_old=12810256
size_new=12806160
folder='/tmp/ctc-fb1-'+new_sha[:14]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def job(boot_size,fixture=False):
    assert 5000000<boot_size<8000000 and boot_size%2048==16
    dest='./target' if fixture else '/dev/block/mmcblk0p17'
    osboot='./boot' if fixture else '/dev/block/mmcblk0p16'
    def read(name,n):
        assert n%2048==16
        return (f'( busybox dd if={name} bs=2048 count={n//2048} 2>/dev/null; '
            f'busybox dd if={name} bs=16 skip={n//16-1} count=1 2>/dev/null ) '
            '| busybox sha256sum | busybox cut -d" " -f1')
    header='''#!/bin/sh
set -eu
busybox() { command "$@"; }
test -f target && test ! -L target && test -f boot && test ! -L boot || exit 27
''' if fixture else f'''#!/sbin/sh
set -eu
export PATH=/sbin:/system/bin
cd {folder}
test "$(getprop ro.ctc.recovery)" = rev11
test "$(getprop ro.bootloader)" = G5309WKEU1AOI1
test "$(busybox readlink -f /dev/block/bootdevice/by-name/recovery)" = /dev/block/mmcblk0p17
test "$(busybox readlink -f /dev/block/bootdevice/by-name/boot)" = /dev/block/mmcblk0p16
test -b {dest}
test "$(cat /sys/class/block/mmcblk0p17/dev)" = 179:17
test "$(cat /sys/class/block/mmcblk0p17/size)" = 30720
busybox grep -qx 'PARTNAME=recovery' /sys/class/block/mmcblk0p17/uevent
test "$(cat /sys/class/power_supply/battery/capacity)" -ge 60
test "$(cat /sys/class/power_supply/battery/temp)" -le 420
'''
    return header+f'''trap 'echo done > ./done' EXIT
test "$(busybox sha256sum old.img | busybox cut -d' ' -f1)" = {old_sha}
test "$(busybox sha256sum new.img | busybox cut -d' ' -f1)" = {new_sha}
test "$( {read(osboot,boot_size)})" = {boot_sha}
test "$( {read(dest,size_old)})" = {old_sha}
echo INPUTS_OK
if busybox dd if=./new.img of={dest} bs=4096 conv=notrunc,fsync && test "$( {read(dest,size_new)})" = {new_sha};then
    echo RECOVERY_FB1_READBACK_OK
else
    echo WRITING_OR_READING_FAILED
    busybox dd if=./old.img of={dest} bs=4096 conv=notrunc,fsync
    test "$( {read(dest,size_old)})" = {old_sha}
    echo PREVIOUS_RECOVERY_RESTORED
    exit 50
fi
test "$( {read(osboot,boot_size)})" = {boot_sha}
echo UNCHANGED_BOOT
'''
def fixture():
    root=Path(__file__).resolve().parents[2]
    b=(root/'work/r12/root-ispd-m311.img').read_bytes()
    new=(root/'work/r114/fb/recovery.img').read_bytes()
    old=(root/'work/recovery.img').read_bytes()
    assert len(new)==size_new and len(old)==size_old
    script=job(len(b),True)
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);before=old+bytes([23])*(15728640-len(old))
        for mode in ('wrong-source','wrong-active','wrong-fallback','wrong-boot','wrong-readback','ok'):
            flags={k:bytes([int(mode==k)]) for k in ['wrong-source','wrong-active','wrong-fallback','wrong-boot']}
            source=before if mode!='wrong-active' else bytes([0])+before[1:]
            boot=b if mode!='wrong-boot' else bytes([0])+b[1:]
            (d/'target').write_bytes(source)
            (d/'new.img').write_bytes(new+flags[mode] if mode=='wrong-source' else new)
            (d/'old.img').write_bytes(old+flags[mode] if mode=='wrong-fallback' else old)
            (d/'boot').write_bytes(boot)
            run=script
            if mode=='wrong-readback':
                run=script.replace('bs=4096 conv=notrunc,fsync &&','bs=4096 conv=notrunc,fsync && printf X | busybox dd of=./target conv=notrunc &&',1)
            output=subprocess.run(['sh','-c',run],cwd=d,capture_output=True,text=True)
            ok=mode=='ok'
            assert (output.returncode==0)==ok and ('UNCHANGED_BOOT' in output.stdout)==ok,output
            assert (d/'target').read_bytes()==(new+before[len(new):] if ok else source) and (d/'boot').read_bytes()==boot
            if mode=='wrong-readback':assert 'PREVIOUS_RECOVERY_RESTORED' in output.stdout and output.returncode==50
            if mode.startswith('wrong-') and mode!='wrong-readback':assert 'INPUTS_OK' not in output.stdout
            print(mode,'PASS')
if __name__=='__main__':fixture()

