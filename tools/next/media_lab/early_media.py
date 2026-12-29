#!/usr/bin/env python3
"""Offline experiment on a temporary copy of the exact Android 11 system partition.
No Android device access, no adb, no actual audio devices. Only synthetic PCM and the
public Android MediaCodec API. Ordinary shell identity in an unconnected ARM VM.
"""
from pathlib import Path
import os,sys,tempfile,time,json,hashlib,subprocess as sp,shutil,selectors,re
import xml.etree.ElementTree as ET
from raw_ext4 import Ext4
source='b1f67c95a1eb0cbcd5b544968aee13326dfa2974990e764f4e0c27fd38772c42'
kernel='0cb809700430c9303ad6aedda9943c1c0c8a9885049f4c3e85cdca7780426031'
first='15c81e0c71cb47ad7773a4ec7682ac03cba307ee7bb498ad31ba3fadf18ac24f'
jar='9b8d04b31bfa61833a586dfe4c885365f191d9b634f78e7f975633dd35d05fba'
soft={
    'gralloc.default.so':'bdb4bae159d83582f88b6b72adf7d6cdc8ec83d582e03c095c429641a0a2c9cd',
    'libEGL_swiftshader.so':'fa2550d08be1d4fc62f25fded1fa4b917ec0b62d1c6cd4bb4830746c8b6c7505',
    'libGLESv1_CM_swiftshader.so':'d4ccffaa2911c5cab76970698e869313e23c19d1ff7579abfa3ffcdbf62549b4',
    'libGLESv2_swiftshader.so':'f93f66d812e20cb471cc91f2d82d7f2031087c1f671e8335f2668f7dceabeb43'}
init=b'''
on init && property:ro.hardware=ctcvirt
    restorecon_recursive /sys/devices/virtual/leds/lcd-backlight
    chown system system /sys/class/leds/lcd-backlight/brightness
    chmod 0660 /sys/class/leds/lcd-backlight/brightness

on property:ro.hardware=ctcvirt && property:init.svc.logd=running
    start ctc-media-log

service ctc-media-log /system/bin/sh -c "exec /system/bin/logcat -b main -b system -b crash -v brief '*:S' AndroidRuntime:E ActivityManager:W Watchdog:W SystemServer:I SurfaceFlinger:W MediaCodec:I ACodec:I CCodec:I Codec2Client:I MediaCodecList:I OMXClient:I ServiceManager:W AudioSystem:W AudioFlinger:E ResourceManagerService:W"
    class core
    disabled
    console console
    user shell
    group shell log
    seclabel u:r:shell:s0
    oneshot

on property:ro.hardware=ctcvirt && property:init.svc.media.swcodec=running
    start ctc-media-test

service ctc-media-test /system/bin/sh /system/etc/ctc-media.sh
    class late_start
    disabled
    console console
    user shell
    group shell log
    seclabel u:r:shell:s0
    oneshot
'''
script=b'''#!/system/bin/sh
set -e
test "$(getprop ro.hardware)" = ctcvirt
test "$(getprop ro.boot.serialno)" = CTCLAB
test "$(getprop ro.product.device)" = fortunaltectc
test "$(getprop ro.build.version.sdk)" = 30
test "$(id -u)" = 2000
test "$(getenforce)" = Enforcing
echo CTC_AUDIO_R_BEGIN
sleep 28
echo "CTC_MEDIA mode=$(getprop debug.stagefright.ccodec) sdk=$(getprop ro.build.version.sdk) arch=$(getprop ro.product.cpu.abi) selinux=$(getenforce)"
echo "CTC_MEDIA media=$(getprop init.svc.media) swcodec=$(getprop init.svc.media.swcodec) omx=$(getprop init.svc.vendor.media.omx)"
export CLASSPATH=/system/framework/ctc-media.jar
status=0
/system/bin/app_process /system/bin org.ctclab.interfacecheck.AudioStandalone || status=$?
echo "CTC_AUDIO_R_END=$status"
'''
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(v,m):
    if not v:raise RuntimeError(m)
def vm_source(system,t,j,gfx,variant,out):
    check(system.is_file() and not system.is_symlink() and system.stat().st_size==1468006400 and sha(system)==source,'HW1 image required')
    check(j.is_file() and sha(j) in (jar,'8890966c9139c0ed885b5a2a86752b354f557f2754a2152e4fb25291203a450c',
          '5a57e9d1d90f3f504d06d3010f09998cccf99c4b7cd4bd0768acc71f6980a717',
          '22e3d31d76ec75df6e5553c34ee71c4a11d0e612c7e92c3ee15108e00cf7a5c2'),'probe')
    check(variant in ['baseline','normal','opus','audio','minimal'],'scenario')
    img=t/'test.ext4'
    check(not img.exists() and not img.is_symlink(),'temporary file')
    sp.run(['cp','--reflink=auto','--sparse=always',system,img],check=True)
    check(sha(img)==source,'copy')
    d=Ext4(img,readonly=False)
    # The first stage uses exactly these preformatted virtio volumes.
    # Describe them to the second stage as well, as on the reference VM.
    table=b'/dev/block/vda /system ext4 ro,barrier=1,noload wait,first_stage_mount\n'
    for letter,mount in [('b','data'),('c','cache')]:
        table+=('/dev/block/vd%s /%s ext4 noatime,nosuid,nodev,barrier=1 wait,first_stage_mount\n'%(letter,mount)).encode()
    vendor_init=b'# Virtual disks are all prepared before SELinux and the second-stage init.\non fs\n    mount_all /vendor/etc/fstab.ctcvirt\n\n'
    check(hashlib.sha256(table).hexdigest()=='bc5e04cadf5f8f9cc5c788b4c1da31e1ddfbe74ad7614f5bfb9fc5d78194538f','fstab')
    d.replace('/system/vendor/etc/fstab.ctcvirt',table,'/system/vendor/etc/fstab.qcom')
    d.replace('/system/vendor/etc/init/hw/init.ctcvirt.rc',vendor_init,'/system/vendor/etc/init/hw/init.qcom.rc')
    # Match the existing ctcvirt panel and the standard confined HAL domains
    # for these two display services. No changes to policy or enforcement.
    p='/system/vendor/etc/selinux/vendor_file_contexts'
    rules=d.read(p)
    d.replace(p,rules+b'\n/sys/devices/virtual/leds/lcd-backlight(/.*)? u:object_r:sysfs_leds:s0\n')
    for n,role in [('android.hardware.light@2.0-service.msm8916','hal_light_default_exec'),
                   ('vendor.lineage.livedisplay@2.0-service.samsung-qcom','hal_lineage_livedisplay_qti_exec')]:
        path='/system/vendor/bin/hw/'+n
        tag=('u:object_r:'+role+':s0').encode()
        check(tag in rules and d.meta(path)[-1]==b'u:object_r:vendor_file:s0\0',n)
        data=d.read(path)
        (t/'context').write_bytes(tag+b'\0')
        d.modify(['ea_set -f '+str(t/'context')+' '+path+' security.selinux'])
        check(d.meta(path)[-1]==tag+b'\0' and d.read(path)==data,n)
        d.edits.append(dict(file=path,identical_content=True,label=tag.decode()))
    # QEMU has no APQ/MSM display or sound hardware. Scope the fallback
    # devices to the scratch disk. Never use these EGL/HALs on the phone.
    for name,h in soft.items():
        p=gfx/name
        check(sha(p)==h,name)
        if name.startswith('gralloc'):d.replace('/system/vendor/lib/hw/'+name,p.read_bytes())
        else:d.replace('/system/vendor/lib/egl/'+name,p.read_bytes(),'/system/vendor/lib/egl/libEGL_adreno.so')
    for n in ['hwcomposer.msm8916.so','gralloc.msm8916.so','audio.primary.msm8916.so']:d.remove('/system/vendor/lib/hw/'+n)
    d.replace('/system/etc/ctc-media.sh',script,'/system/etc/hosts')
    d.replace('/system/etc/init/ctc-media.rc',init,'/system/etc/init/mediaserver.rc')
    d.replace('/system/framework/ctc-media.jar',j.read_bytes(),'/system/framework/framework.jar')
    props={'ro.hardware.egl':'swiftshader','ro.hardware.gralloc':'default','debug.renderengine.backend':'gles',
           'ro.hwui.use_vulkan':'false','ro.hw_timeout_multiplier':'16','debug.sf.nobootanimation':'1'}
    for p in ['/system/vendor/build.prop','/system/build.prop']:
        raw=d.read(p)
        content=[l for l in raw.decode().splitlines() if l.partition('=')[0] not in props]
        if p=='/system/build.prop':
            key='debug.stagefright.ccodec=0'
            check(content.count(key)==1,'old ccodec mode')
            content[content.index(key)]='debug.stagefright.ccodec='+dict(baseline='0',normal='4',opus='4',audio='1',minimal='4')[variant]
            content+=['# Virtual ARM laboratory']+[k+'='+v for k,v in props.items()]
        d.replace(p,('\n'.join(content)+'\n').encode())
    if variant=='minimal':
        from media_lab.opus_only import install
        install(d,30,out)
    if variant in ('opus','audio'):
        path='/system/vendor/etc/media_codecs_google_audio.xml'
        b=d.read(path)
        head=b'<MediaCodec name="OMX.google.opus.decoder" type="audio/opus"'
        check(b.count(head+b'>')==1,'existing codec declaration')
        xml=b.replace(head+b'>',head+b' rank="1024">')
        ET.fromstring(xml)
        d.replace(path,xml)
    sp.run(['e2fsck','-fn',img],check=True,stdout=sp.DEVNULL)
    desc={'guest':'ctcvirt','variant':variant,'sdk':30,'mode':'early-services',
          'system':source,'staged':sha(img),'kernel':kernel,'first':first,'probe':sha(j),'edits':d.edits}
    (out/'stage.json').write_text(json.dumps(desc,indent=2,sort_keys=True)+'\n')
    return img
def run(vm,log):
    buf=b'';limit=time.monotonic()+770
    with sp.Popen(vm,stdout=sp.PIPE,stderr=sp.STDOUT,stdin=sp.DEVNULL) as p,log.open('xb') as f:
        sel=selectors.DefaultSelector();sel.register(p.stdout,selectors.EVENT_READ)
        try:
            while time.monotonic()<limit:
                if not sel.select(timeout=.25):continue
                b=os.read(p.stdout.fileno(),65536)
                if not b:break
                b=b.replace(b'\r',b'').replace(b'\0',b'')
                f.write(b);f.flush()
                buf=buf[-32768:]+b
                if b'CTC_AUDIO_R_END=' in buf or b'Kernel panic' in buf or b'System halted' in buf or b'Service \'ctc-media-test\' (pid' in buf:break
        finally:
            if p.poll() is None:p.terminate()
            try:p.wait(timeout=6)
            except sp.TimeoutExpired:p.kill();p.wait()
    payload=log.read_bytes()
    filtered='\n'.join(l.decode(errors='replace') for l in payload.splitlines() if l.startswith((b'CTC_MEDIA',b'CTC_AUDIO_R')))
    print(filtered)
    (log.parent/'audio.txt').write_text(filtered+'\n')
    check('CTC_AUDIO_R_END=0' in filtered and 'CTC_MEDIA COMPLETE unavailable=' in filtered,'early service trace')
def main(dest,variant,probe):
    lab=Path(os.environ['LAB']).resolve()
    dest=dest.absolute();dest.mkdir()
    ram=lab/'guest-tests/r11a/demo/first.gz'
    imgz=lab/'ctc12r2/ion02/arm32/out-fixed/arch/arm/boot/zImage'
    check(sha(ram)==first and sha(imgz)==kernel,'ARM lab only')
    system=lab.parent/'build/r114/system.img'
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        t=Path(tmp)
        disk=vm_source(system,t,probe,lab/'virtual32/soft-build/lib',variant,dest)
        args=['qemu-system-arm','-L',str(lab/'sysroot/usr/share/qemu'),'-nodefaults','-no-user-config',
            '-nic','none','-display','none','-serial','stdio','-monitor','none','-no-reboot',
            '-machine','virt,gic-version=2,highmem=off','-cpu','max','-smp','4','-m','1024M',
            '-kernel',str(imgz),'-initrd',str(ram),'-global','virtio-mmio.force-legacy=true',
            '-accel','tcg,thread=single','-icount','shift=0,align=off,sleep=off','-rtc','clock=vm']
        for name,mb in [('cache',256),('data',3072)]:
            d=t/(name+'.ext4')
            with d.open('xb') as f:f.truncate(mb*1024*1024)
            sp.run(['mke2fs','-q','-F','-t','ext4','-L',name,'-b','4096','-m','0','-O','^64bit,^metadata_csum,^metadata_csum_seed,^orphan_file',d],check=True)
            args+=['-drive','file='+str(d)+',if=none,id='+name+',format=raw','-device','virtio-blk-device,drive='+name]
        args+=['-drive','file='+str(disk)+',if=none,id=system,format=raw,readonly=on','-device','virtio-blk-device,drive=system']
        args+=['-append','console=ttyAMA0,115200 rdinit=/init panic=3 loglevel=7 androidboot.hardware=ctcvirt androidboot.console=ttyAMA0 androidboot.fstab_suffix=ctcvirt androidboot.boot_devices=virtio-mmio androidboot.serialno=CTCLAB video=vfb:540x960-32,bpp=32,memsize=8388608']
        run(args,dest/'console.log')
    check(sha(system)==source,'host image')
if __name__=='__main__':main(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]))
