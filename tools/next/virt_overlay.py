"""Make a throwaway *emulator* copy. Neither source images nor physical disks are written."""
import os,sys,subprocess as sp, tempfile,re,hashlib,json
from pathlib import Path
from check_graphics import check_graphics
lab=Path(os.environ['LAB']).resolve()
work=Path(__file__).resolve().parent
vd=lab/'virtual32'
mode=sys.argv[1]
assert mode in ('reference','ctc')
src=lab.parent/'build/system.img' if mode=='reference' else vd/'ctc-system.raw'
assert not src.is_symlink() and src.is_file() and src.resolve().is_relative_to(lab.parent)
assert vd.is_dir() and not vd.is_symlink()
variant=mode+('-icount' if os.environ.get('ICOUNT')=='1' else '')
out=vd/(variant+'-emulator.raw')
assert out!=src and not out.is_symlink()
changes={}
def run(*args):
    p=sp.run(args,stderr=sp.PIPE,stdout=sp.PIPE)
    if p.returncode:raise RuntimeError((args,p.stderr[:400],p.stdout[:400]))
    return p.stdout
with tempfile.TemporaryDirectory(prefix='vmfiles-',dir=vd) as tmp:
    tmp=Path(tmp)
    img=tmp/'emulator.raw'
    run('cp','--reflink=auto','--sparse=always',src,img)
    def dbg(command,write=False):
        return run('debugfs',*(['-w'] if write else []),'-R',command,img)
    def attr(name):
        target=tmp/'readback.selinux'
        target.write_bytes(b'')
        dbg('ea_get -f '+str(target)+' '+name+' security.selinux')
        text=target.read_bytes().rstrip(b'\0').decode()
        return re.fullmatch(r'u:object_r:([\w-]+):s0',text).group(1)
    def install(name,data,label='system_file',mode=0o644):
        assert name.startswith('/system/') and not any(c.isspace() for c in name)
        if b'Inode:' in dbg('stat '+name):
            dbg('rm '+name,True)
        (tmp/'file').write_bytes(data)
        (tmp/'xattr').write_bytes(('u:object_r:'+label+':s0\0').encode())
        dbg('write '+str(tmp/'file')+' '+name,True)
        dbg('sif '+name+' mode '+oct(0o100000|mode).replace('0o','0'),True)
        dbg('ea_set -f '+str(tmp/'xattr')+' '+name+' security.selinux',True)
        st=dbg('stat '+name)
        assert b'Inode:' in st and attr(name)==label and ('0%o'%mode).encode() in st,(name,st[:520])
        assert dbg('cat '+name)==data,name
        changes[name]={'sha256':hashlib.sha256(data).hexdigest(),'size':len(data),'selinux':label,'mode':oct(mode)}
    fstab=b'/dev/block/vda /system ext4 ro,barrier=1,noload wait,first_stage_mount\n'
    for drive,mount in (('b','data'),('c','cache')):
        fstab+=('/dev/block/vd%s /%s ext4 noatime,nosuid,nodev,barrier=1 wait,first_stage_mount\n'%(drive,mount)).encode()
    install('/system/vendor/etc/fstab.ctcvirt',fstab,'vendor_configs_file')
    init_rc=(Path(__file__).resolve().parent/'a53_root/init.ctcvirt.rc').read_bytes()
    install('/system/vendor/etc/init/hw/init.ctcvirt.rc',init_rc,'vendor_configs_file')
    if mode=='ctc':
        # QEMU virt has no Samsung modem. Retain the RIL binaries, policies,
        # permissions and the device build's autostart on the original disk.
        # Starting the vendor daemon with no transport caused repeat crashes.
        rild='/system/vendor/etc/init/rild.rc'
        current=dbg('cat '+rild)
        assert current.startswith(b'service vendor.ril-daemon /vendor/bin/hw/rild\n')
        assert current.count(b'    class main\n')==1 and b'disabled' not in current
        install(rild,current.replace(b'    class main\n',b'    class main\n    disabled\n'),attr(rild))
    if os.environ.get('LAB_VM_RUNTIME')=='1':
        assert mode=='ctc' and os.environ.get('LAB_VM_INTERPRET')!='1'
        for f in ('lib/libprocessgroup.so','lib/libprocessgroup_setup.so','apex/com.android.art/lib/libartbase.so'):
            p='/system/'+f
            payload=(lab/'compat32/lib'/Path(p).name).read_bytes()
            old=dbg('cat '+p)
            assert old==(lab/'los19/out/target/product/fortunaltectc'/p.lstrip('/')).read_bytes()
            assert payload[:6]==old[:6] and old[:4]==b'\x7fELF' and old!=payload
            assert attr(p)=='system_lib_file'
            install(p,payload,attr(p),0o755)
    if os.environ.get('LAB_VM_SCHED')=='1':
        assert mode=='ctc' and os.environ.get('LAB_VM_RUNTIME')=='1'
        for n,f in [('bin/init','lib/init'),('etc/init/hw/init.rc','profiles/system/core/rootdir/init.ctc.rc'),
                    ('etc/task_profiles.json','profiles/system/core/libprocessgroup/profiles/task_profiles.ctc.json')]:
            p='/system/'+n
            data=(lab/'compat32'/f).read_bytes()
            base=dbg('cat '+p)
            assert base!=data and base==(lab/'los19/out/target/product/fortunaltectc'/p.lstrip('/')).read_bytes()
            if n=='bin/init':
                assert data[:6]==base[:6] and data.startswith(b'\x7fELF') and attr(p)=='init_exec'
            install(p,data,attr(p),0o755 if n=='bin/init' else 0o644)
    if os.environ.get('LAB_VM_UI')=='1':
        assert mode=='ctc'
        name='/system/system_ext/priv-app/SystemUI/SystemUI.apk'
        base=lab/'los19/out/target/product/fortunaltectc'/name.lstrip('/')
        rebuilt=lab/'compat32/lib/SystemUI.apk'
        assert dbg('cat '+name)==base.read_bytes() and base.read_bytes()!=rebuilt.read_bytes()
        jdk=lab/'los19/prebuilts/jdk/jdk11/linux-x86/bin/java'
        verifier=lab/'los19/prebuilts/sdk/tools/linux/lib/apksigner.jar'
        def cert(file):
            output=run(jdk,'-Xmx200m','-jar',verifier,'verify','--print-certs',file)
            return re.search(rb'certificate SHA-256 digest: ([0-9a-f]{64})',output)[1]
        assert cert(base)==cert(rebuilt) and attr(name)=='system_file'
        install(name,rebuilt.read_bytes(),attr(name))
    if mode=='ctc' and os.environ.get('SOFTGL')=='1':
        # Only the disposable disk receives the virtual product policy.
        b=lab/'emulator-policy32/out/target/product/fortunaltectc/system'
        s=lab/'los19/out/target/product/fortunaltectc/system'
        analyzer=lab/'los19/out/host/linux-x86/bin/sepolicy-analyze'
        if not analyzer.exists():analyzer=lab/'los19/out/soong/host/linux-x86/bin/sepolicy-analyze'
        vp='vendor/etc/selinux/precompiled_sepolicy'
        vc='vendor/etc/selinux/vendor_sepolicy.cil'
        assert b.is_dir() and b!=s and (b/vp).read_bytes()!=(s/vp).read_bytes()
        for product in [s,b]:
            assert not run(analyzer,product/vp,'permissive').strip()
            check_graphics(analyzer,product/vp,product==b)
        for subdir in ['etc/selinux','vendor/etc/selinux','system_ext/etc/selinux','product/etc/selinux']:
            for source in sorted((s/subdir).glob('*')):
                if not source.is_file():continue
                f=source.relative_to(s)
                virt=b/f
                if f.suffix not in ('.sha256','.cil') and str(f)!=vp:
                    if virt.is_file() and f.name.endswith('_contexts'):
                        assert source.read_bytes()==virt.read_bytes(),f
                    continue
                assert virt.is_file() and not virt.is_symlink(),f
                name='/system/'+str(f)
                original=dbg('cat '+name)
                assert original==source.read_bytes(),f
                if virt.read_bytes()!=original:
                    install(name,virt.read_bytes(),attr(name))
        assert '/system/'+vp in changes and '/system/'+vc in changes
    if os.environ.get('LAB_VM_BOARD_PROPS')=='1':
        assert mode=='ctc'
        pc='/system/vendor/etc/selinux/vendor_property_contexts'
        original=dbg('cat '+pc)
        candidate=(lab/'compat32/board/vendor_property_contexts').read_bytes()
        assert candidate.startswith(original.rstrip()) and b'persist.soc_camera.flicker ' not in original
        install(pc,candidate,attr(pc))
        baseprop='/system/vendor/build.prop'
        content=dbg('cat '+baseprop)
        assert b'\nro.product.first_api_level=' not in content
        install(baseprop,content+b'\n'+(lab/'compat32/board/add-props').read_bytes(),attr(baseprop))
    # The virtual VFB has a memory-backed LED and a timed output. Use the
    # standard light domain, and label only its own virtual LED.
    fc='/system/vendor/etc/selinux/vendor_file_contexts'
    rules=dbg('cat '+fc)
    led_rule=b'/sys/devices/virtual/leds/lcd-backlight(/.*)? u:object_r:sysfs_leds:s0\n'
    if b'/sys/devices/virtual/leds/lcd-backlight' not in rules:
        install(fc,rules+b'\n'+led_rule,'vendor_configs_file')
    domains={'android.hardware.light@2.0-service.msm8916':'hal_light_default_exec',
             'vendor.lineage.touch@1.0-service.samsungfake':'hal_lineage_touch_default_exec'}
    if mode=='reference':
        domains['vendor.lineage.livedisplay@2.0-service.samsung-qcom']='hal_lineage_livedisplay_qti_exec'
    for name,domain in domains.items():
        service='/system/vendor/bin/hw/'+name
        assert b'Inode:' in dbg('stat '+service),service
        tag=('u:object_r:'+domain+':s0').encode()
        def get_label():
            path=tmp/'readback.selinux'
            path.write_bytes(b'')
            dbg('ea_get -f '+str(path)+' '+service+' security.selinux')
            return path.read_bytes().rstrip(b'\0')
        old=get_label()
        if tag not in old:
            assert mode=='reference' and old==b'u:object_r:vendor_file:s0',(service,old)
            (tmp/'attr').write_bytes(tag+b'\0')
            dbg('ea_set -f '+str(tmp/'attr')+' '+service+' security.selinux',True)
            assert tag==get_label(),(service,tag,get_label())
            changes[service]={'selinux':tag.decode(),'content_unchanged':True}
    if os.environ.get('SOFTGL')=='1':
        g=(vd/'soft-build/lib/gralloc.default.so').read_bytes()
        assert g[:6]==b'\x7fELF\x01\x01' and g[18:20]==b'\x28\x00'
        install('/system/vendor/lib/hw/gralloc.default.so',g,'same_process_hal_file')
        for name in ('libEGL_swiftshader.so','libGLESv1_CM_swiftshader.so','libGLESv2_swiftshader.so'):
            payload=(vd/'soft-build/lib'/name).read_bytes()
            assert payload[:6]==b'\x7fELF\x01\x01' and payload[18:20]==b'\x28\x00'
            install('/system/vendor/lib/egl/'+name,payload,'same_process_hal_file')
        # No KGSL device exists on the emulated ARM virt board. Only in this copy,
        # let HwcLoader fall back to libhardware's framebuffer adapter.
        assert b'Inode:' in dbg('stat /system/vendor/lib/hw/audio.primary.default.so')
        for name in ('hwcomposer.msm8916.so','gralloc.msm8916.so','audio.primary.msm8916.so'):
            p='/system/vendor/lib/hw/'+name
            assert b'Inode:' in dbg('stat '+p)
            dbg('rm '+p,True)
            assert b'Inode:' not in dbg('stat '+p)
            changes[p]='omitted in virtual machine'
        props={'ro.hardware.egl':'swiftshader','ro.hardware.gralloc':'default',
               'debug.renderengine.backend':'gles','ro.hwui.use_vulkan':'false',
               'ro.hw_timeout_multiplier':'16','debug.sf.nobootanimation':'1'}
        if os.environ.get('LAB_VM_INTERPRET')=='1':
            props.update({'dalvik.vm.usejit':'false','dalvik.vm.usejitprofiles':'false'})
        for p,label in [('/system/vendor/build.prop','vendor_file'),('/system/build.prop','system_file')]:
            original=dbg('cat '+p).decode()
            lines=original.splitlines()
            lines=[l for l in lines if l.partition('=')[0] not in props]
            if p=='/system/build.prop':
                lines+=['# Virtual machine only']+[k+'='+v for k,v in props.items()]
            if lines!=original.splitlines():install(p,('\n'.join(lines)+'\n').encode(),label)
    # Use a logging-only foreground process on /dev/console in an isolated
    # no-network QEMU session. No shell command is accepted over this port.
    rc=b'''
on init && property:ro.hardware=ctcvirt
    restorecon_recursive /sys/devices/virtual/leds/lcd-backlight
    chown system system /sys/class/leds/lcd-backlight/brightness
    chmod 0660 /sys/class/leds/lcd-backlight/brightness
    chown system system /sys/class/timed_output/vibrator/enable
    chmod 0660 /sys/class/timed_output/vibrator/enable

on property:ro.hardware=ctcvirt && property:init.svc.logd=running
    start ctc-virt-log

service ctc-virt-log /system/bin/sh -c "exec /system/bin/logcat -b main -b system -b crash -v brief '*:E' Zygote:I SurfaceFlinger:I EGL:I ActivityManager:I SystemServer:I SystemServerTiming:I ActivityTaskManager:I PackageManager:I Watchdog:I AndroidRuntime:I BootReceiver:I"
    class core
    disabled
    console console
    user shell
    group shell log readproc
    seclabel u:r:shell:s0
    oneshot

on property:ro.hardware=ctcvirt && property:sys.boot_completed=1
    write /dev/kmsg "CTC_BOOTCOMPLETE=1\\n"
'''
    if os.environ.get('CTC_CAPTURE')=='1':
        # The monitor belongs only to the disposable guest copy.
        guest=(work/'a53_root/ctc-monitor.rc').read_bytes()
        if os.environ.get('LAB_VM_WARNINGS')=='1':
            guest=guest.replace(b"'*:E'",b"'*:W'")
        rc=rc[:rc.index(b'on property:ro.hardware=ctcvirt')]+guest
        install('/system/etc/ctc-postboot.sh',(work/'a53_root/ctc-postboot.sh').read_bytes())
    install('/system/etc/init/ctc-virt.rc',rc)
    run('e2fsck','-f','-n',img)
    img.replace(out)
(vd/(variant+'-emulator-edits.json')).write_text(json.dumps(changes,indent=2)+'\n')
print('Prepared emulator copy:',out.name,out.stat().st_size)

