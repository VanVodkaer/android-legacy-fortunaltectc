"""Auditable single-file edits to the working 12L tree. Original files are retained for diff."""
from pathlib import Path
from contextlib import contextmanager
import json,sys,os,shutil,hashlib,difflib
lab=Path(os.environ['LAB'])
root=lab/'los19'
saved=lab/'android12-mods'
initial=saved/'base'
def path(name):
    p=root/name
    assert p.resolve().is_relative_to(root) and not p.is_symlink(),p
    return p
def save(name,text):
    p=path(name)
    b=initial/name
    b.parent.mkdir(parents=True,exist_ok=True)
    p.parent.mkdir(parents=True,exist_ok=True)
    if not b.exists():
        if p.is_file():shutil.copy2(p,b)
        else:b.write_bytes(b'')
    if not p.is_file() or p.read_text()!=text:p.write_text(text)
def read(name):return path(name).read_text()
def replace(name,old,new):
    s=read(name)
    if s.count(new)==1 and (old not in s or old in new):return
    assert s.count(old)==1,(name,old[:80],s.count(old))
    save(name,s.replace(old,new))
def export():
    patch=[];hashes={}
    for f in sorted(initial.rglob('*')):
        if not f.is_file():continue
        n=f.relative_to(initial).as_posix()
        cur=path(n)
        if cur.read_bytes()==f.read_bytes():continue
        before=f.read_text().splitlines(keepends=True)
        after=cur.read_text().splitlines(keepends=True)
        delta=list(difflib.unified_diff(before,after,'a/'+n if before else '/dev/null','b/'+n))
        for row in delta:
            patch.append(row)
            if not row.endswith('\n'):patch.append('\n\\ No newline at end of file\n')
        hashes[n]=[hashlib.sha256(p.read_bytes()).hexdigest() for p in (f,cur)]
    (saved/'ctc12.patch').write_text(''.join(patch))
    (saved/'edits.json').write_text(json.dumps(hashes,indent=2)+'\n')
    print('Android 12L modified files',len(hashes))
def display():
    lib='hardware/qcom-caf/msm8916/display/libhwcomposer/'
    assert 'libcutils' in read(lib+'../common.mk')
    replace(lib+'hwc_vsync.cpp','#include <bfqio/bfqio.h>','#include <cutils/iosched_policy.h>')
    replace(lib+'hwc_vsync.cpp','    android_set_rt_ioprio(0, 1);','''    // Android 12L exposes the I/O scheduler in libcutils. Rev11 uses deadline.
    if (android_set_ioprio(0, IoSchedClass_RT, 1) != 0) {
        ALOGW("hwc_vsync I/O priority request was not applied");
    }''')
    replace(lib+'Android.mk','libbinder libmedia libbfqio\n','libbinder libmedia\n')
def boot():
    d='device/samsung/fortunaltectc/'
    assert hashlib.sha256(path(d+'prebuilt/dt.img').read_bytes()).hexdigest()=='76f92de7d50d0b707777a232f7f1a4eb0df7eaaee2261b27faf8b21f0fa93baa'
    assert hashlib.sha256(path(d+'prebuilt/zImage').read_bytes()).hexdigest()=='34567f040fac9e57a529cd813628d331cf6c76d17d15d2eaab7f284bbb86520d'
    replace(d+'BoardConfig.mk','TARGET_SCREEN_DENSITY := 240\n','''TARGET_SCREEN_DENSITY := 240
# This board has a checked single-revision QCDT. Keep the separate recovery intact.
BOARD_CUSTOM_BOOTIMG_MK := device/samsung/fortunaltectc/boot.mk
BOARD_KERNEL_PREBUILT_DT := device/samsung/fortunaltectc/prebuilt/dt.img
BOARD_MKBOOTIMG_ARGS += --kernel_offset 0x00008000 --ramdisk_offset 0x02000000 --tags_offset 0x01e00000
TARGET_NO_RECOVERY := true
''')
    save(d+'boot.mk','''# SM-G5309W, offline experimental boot image only.
$(INSTALLED_DTIMAGE_TARGET): $(BOARD_KERNEL_PREBUILT_DT) | $(ACP)
	$(transform-prebuilt-to-target)

.PHONY: dtimage
dtimage: $(INSTALLED_DTIMAGE_TARGET)

$(INSTALLED_BOOTIMAGE_TARGET): $(MKBOOTIMG) $(INSTALLED_KERNEL_TARGET) $(INTERNAL_BOOTIMAGE_FILES) $(BOOTIMAGE_EXTRA_DEPS)
	$(call pretty,"Rev11 Android 12L lab image: $@")
	$(hide) $(MKBOOTIMG) --kernel $(INSTALLED_KERNEL_TARGET) $(INTERNAL_BOOTIMAGE_ARGS) $(INTERNAL_MKBOOTIMG_VERSION_ARGS) $(BOARD_MKBOOTIMG_ARGS) --output $@
	$(hide) echo -n "SEANDROIDENFORCE" >> $@
	$(hide) $(call assert-max-image-size,$@,$(BOARD_BOOTIMAGE_PARTITION_SIZE),raw)
''')
def camera_service():
    # Lineage 19.1 frameworks/av builds a separate cameraserver. Its 2.4 provider
    # explicitly supports HAL1. The old combo switch adds an incompatible second
    # service owner in mediaserver, which the platform SELinux policy rejects.
    p='hardware/interfaces/camera/provider/2.4/default/'
    assert 'CAMERA_DEVICE_API_VERSION_1_0' in read(p+'LegacyCameraProviderImpl_2_4.cpp')
    assert 'android.hardware.camera.device@1.0' in read(p+'Android.bp')
    assert 'CameraService::instantiate()' in read('frameworks/av/camera/cameraserver/main_cameraserver.cpp')
    assert 'CameraService::instantiate()' not in read('frameworks/av/media/mediaserver/main_mediaserver.cpp')
    d='device/samsung/msm8916-common/'
    replace(d+'BoardConfigCommon.mk','TARGET_HAS_LEGACY_CAMERA_HAL1 := true',
            '# Keep cameraserver as sole service owner. Provider 2.4 opens the HAL1 hardware.\nTARGET_HAS_LEGACY_CAMERA_HAL1 := false')
    for f in (path(d+'sepolicy/vendor')).iterdir():
        if f.is_file() and b'\r' in f.read_bytes():
            n=f.relative_to(root).as_posix()
            save(n,read(n).rstrip()+'\n')
            f.write_bytes(f.read_bytes().replace(b'\r\n',b'\n'))
if __name__=='__main__':
    if 'display' in sys.argv:display()
    if 'boot' in sys.argv:boot()
    if 'camera' in sys.argv:camera_service()
    export()

