"""Rebuild only a virtual /vendor image and first-stage RAM filesystem. No block devices."""
import json,stat,os,re,sys,subprocess as sp,gzip,shutil,tempfile,xml.etree.ElementTree as ET
from pathlib import Path
from policy import ok,host,work,get,sha,unpack
from virt_tree import thirteen,C13,BEFORE,resolve
from bootimage import parse_newc,emit_newc
from vendor_lab.tree import batch
seed=Path(os.environ['SC'])/'tree13-05'
initial=Path(os.environ['MG'])/'first.gz'
kernel=Path(os.environ['MM'])/'view-02/arch/arm64/boot/Image'
kh='76ba955609a8af33a8b79daca7bc7421d03c811bdeb2a425d6ba5d1ad61a6eba'
if os.environ.get('CTC_ACK')=='1':
    kernel=Path(os.environ['SC'])/'k515/out02/arch/arm64/boot/Image'
    kh='36ae8fa39da04da439c93e6a112d8de5e3a1ee76ecc991f3a2d1ca3649e1dd8c'
if os.environ.get('CTC_ACK')=='2':
    kernel=Path(os.environ['SC'])/'k515/out03/arch/arm64/boot/Image'
    kh='9f8a170bddd9dc40bedc60d04c031645ccdee2e518893b929a9ebb6bf961f4a8'
if os.environ.get('CTC_ACK')=='3':
    kernel=Path(os.environ['SC'])/'k515/out04/arch/arm64/boot/Image'
    kh='8eb2619418d527c6ddf10747cfedf16700cd805725b5b740a09ad6c68e9ec53e'
ram='310ae0af857bd632f87d98ddf1da6e9d337a55e80ca5dadff9f8880fd52ec971'
mesa=os.environ.get('CTC_MESA','')
reference=os.environ.get('CTC_REFERENCE','1')=='1'
def reference_hal(v,meta):
    from service_build import name,target,src,tree,area
    digest='d0eecf34bef23311097046229ac83b0fab19e00d8afb7585e825e32662469763'
    a=area/'objVM13-01'/target/name
    b=area/'objVM13-02'/target/name
    ok(sha(a)==sha(b)==digest,'reference build')
    old='android.hardware.keymaster@4.0-service'
    for f in [v/'bin/hw'/old,v/('etc/init/'+old+'.rc')]:f.unlink()
    shutil.copyfile(a,v/'bin/hw'/name)
    meta['vendor/bin/hw/'+name]=dict(mode=0o100755,uid=0,gid=2000,ctx='u:object_r:hal_keymint_default_exec:s0')
    shutil.copyfile(tree/src/(name+'.rc'),v/('etc/init/'+name+'.rc'))
    manifest=v/'etc/vintf/manifest.xml'
    dev=ET.parse(manifest)
    root=dev.getroot()
    old_hal=[e for e in root.findall('hal') if e.findtext('name')=='android.hardware.keymaster']
    ok(len(old_hal)==1,'single legacy interface')
    root.remove(old_hal[0])
    dev.write(manifest,encoding='utf-8')
    for kind in ('keymint','secureclock','sharedsecret'):
        xml='android.hardware.security.'+kind+'-service.xml'
        shutil.copyfile(tree/src/xml,v/'etc/vintf/manifest'/xml)
    # Use the official reference server as-is, never advertise a hardware-backed keystore.
def software_display(v):
    ok(re.fullmatch('[0-9]{2}',mesa),'Mesa build ID')
    graphics=Path(os.environ['SC'])/'mesa-host01'
    for bit,lib in [('32','lib'),('64','lib64')]:
        local=graphics/('arm'+bit+'-01')
        root=local/('out'+mesa)/'vendor'/lib
        dev=v/lib
        old=sorted((dev/'egl').glob('lib*_swiftshader.so'))
        ok(len(old)==3 and all(f.is_file() and not f.is_symlink() for f in old),'guest graphics only')
        for f in old:f.unlink()
        (dev/'dri').mkdir()
        for name in ('libEGL_ctc.so','libGLESv1_CM_ctc.so','libGLESv2_ctc.so','libglapi.so','libdrm.so','dri/kms_swrast_dri.so'):
            src=local/'local/lib/libdrm.so' if name=='libdrm.so' else root/name
            into=dev/'egl'/name if name.endswith('_ctc.so') else dev/name
            ok(src.is_file() and src.resolve()==src and not into.exists(),name)
            tags=sp.check_output(['readelf','-d',src],text=True)
            ok('RUNPATH' not in tags and 'RPATH' not in tags and 'TEXTREL' not in tags,'dynamic paths')
            with src.open('rb') as f:ok(f.read(5)==b'\x7fELF'+bytes([1 if bit=='32' else 2]),'renderer ABI')
            shutil.copyfile(src,into)
def initramfs(vendor,out):
    ok(sha(initial)==ram and sha(kernel)==kh,'boot inputs')
    entries=parse_newc(gzip.decompress(initial.read_bytes()))
    entry=next(e for e in entries if e.name=='fstab.ctcvirt')
    ok(entry.data.splitlines()[:3]==(vendor/'etc/fstab.ctcvirt').read_bytes().splitlines()[:3],'first mounts')
    if os.environ.get('CTC_QUOTA')=='1':
        rows=entry.data.splitlines()
        ok(len(rows)>=3 and rows[1].split()==[b'/dev/block/vdb',b'/data',b'ext4',b'noatime,nosuid,nodev,barrier=1',b'wait,first_stage_mount'],'data fstab')
        rows[1]=rows[1].rstrip()+b',quota'
        entry.data=b'\n'.join(rows)+b'\n'
        (out.parent/'data-mode.txt').write_text('ext4-project-quota\n')
    entry.data=entry.data.rstrip()+b'\n/dev/block/vdd  /vendor  ext4  ro,barrier=1,noload              wait,first_stage_mount\n'
    (vendor/'etc/fstab.ctcvirt').write_bytes(entry.data+b'/dev/block/zram0 none swap defaults zramsize=402653184,max_comp_streams=-1\n')
    out.write_bytes(gzip.compress(emit_newc(entries),compresslevel=9,mtime=0))
def labels(base,v,policy,meta):
    s=v/'etc/selinux'
    ok(not list(s.iterdir()),'empty policy destination')
    audit=json.loads((policy/'audit.json').read_text())
    ok(audit['neverallow'] and audit['permissive']==[],'policy validation')
    for n,h in audit['sha256'].items():
        ok(sha(policy/n)==h,n)
    for n in ('plat_sepolicy_vers.txt','plat_pub_versioned.cil','vendor_sepolicy.cil'):
        shutil.copyfile(policy/n,s/n)
    src=base/'rules';src.mkdir()
    unpack(src)
    fc=(src/'vendor/file_contexts').read_text().strip()+'\n'
    extras=['/dev/block/zram0    u:object_r:swap_block_device:s0',
            '/dev/ttyAMA0    u:object_r:console_device:s0']
    if mesa:
        extras+=[r'/vendor/lib(64)?/dri(/kms_swrast_dri\.so)?    u:object_r:same_process_hal_file:s0',
                 r'/vendor/lib(64)?/lib(glapi|drm)\.so    u:object_r:same_process_hal_file:s0']
    for f in sorted((v/'bin/hw').iterdir()):
        k=f.relative_to(base).as_posix()
        ctx=meta[k]['ctx']
        ok(re.fullmatch('u:object_r:[a-z0-9_]+_exec:s0',ctx),ctx)
        if not any(re.fullmatch(t.split()[0],'/'+k) for t in fc.splitlines() if t.startswith('/')):
            extras.append('/'+k.replace('.','\\.')+'    '+ctx)
    fc+='\n'.join(extras)+'\n'
    plain=base/'plain'
    plain.write_text(fc)
    sp.run([host/'fc_sort','-i',plain,'-o',s/'vendor_file_contexts'],check=True)
    shutil.copyfile(src/'vendor/vndservice_contexts',s/'vndservice_contexts')
    # Only standard app domains and public service names. No private seapp extensions.
    for typ in ['hwservice','property','seapp','service']:(s/('vendor_'+typ+'_contexts')).write_text('\n')
    (s/'vendor_mac_permissions.xml').write_text('<?xml version="1.0" encoding="utf-8"?>\n<policy/>\n')
    for args,n in [([], 'vendor_file_contexts'),(['-v'],'vndservice_contexts')]:
        sp.run([host/'checkfc',*args,policy/'boot.bin',s/n],check=True)
    all_fc=base/'fc'
    all_fc.write_bytes(get(thirteen,'/system/etc/selinux/plat_file_contexts')+b'\n'+(s/'vendor_file_contexts').read_bytes())
    sp.run([host/'checkfc',policy/'boot.bin',all_fc],check=True)
    print('HAL labels added',len(extras))
    return all_fc
def install(base,v):
    effects=Path(os.environ['SD'])/'frameworks/av/media/libeffects/data/audio_effects.xml'
    ok(sha(effects)=='26b54895f82ece727f871568e6099a6e890e63125e3549b1eb61e91e6f4c2c9b','12L audio effects source')
    names=[k.attrib['path'] for k in ET.parse(effects).getroot().iter() if 'path' in k.attrib]
    ok(len(names)==7 and all((v/lib/'soundfx'/f).is_file() for lib in ('lib','lib64') for f in names),'effect libraries')
    shutil.copyfile(effects,v/'etc/audio_effects.xml')
    # Omit obsolete optional ClearKey 1.4 HIDL test service. Its private 12L type is absent from 13.
    for k in ('bin/hw/android.hardware.drm@1.4-service.clearkey','etc/init/android.hardware.drm@1.4-service.clearkey.rc',
              'etc/vintf/manifest/manifest_android.hardware.drm@1.4-service.clearkey.xml'):(v/k).unlink()
    add=['ro.zygote=zygote64_32','ro.vndk.version=32','ro.hardware.egl=swiftshader','ro.hardware.gralloc=default',
         'ro.sf.lcd_density=240','ro.apex.updatable=true','ro.config.low_ram=true',
         'ro.hwui.use_vulkan=false']
    p=v/'build.prop'
    if mesa:
        software_display(v)
        add[2]='ro.hardware.egl=ctc'
    # Preserve the 12L product's explicit "unspecified" vendor patch field.
    # The product had it in system/build.prop, which isn't part of the GSI.
    # Never infer an OEM patch level from the platform build or current date.
    declared=[l for l in get(Path(os.environ['T64']),'/system/build.prop').decode().splitlines()
              if l.startswith('ro.vendor.build.security_patch=')]
    ok(declared==['ro.vendor.build.security_patch='],'12L virtual product security metadata')
    add.extend(declared)
    if os.environ.get('CTC_NATURAL')=='1':
        add.extend(['persist.sys.sf.native_mode=0','persist.sys.sf.color_saturation=1.0'])
    if os.environ.get('CTC_SMALL_LCD')=='1':
        add[add.index('ro.sf.lcd_density=240')]='ro.sf.lcd_density=160'
    if os.environ.get('CTC_SOFT_TIMEOUT')=='1':
        # For slow TCG guests only, as specified in android.os.Build.
        add.append('ro.hw_timeout_multiplier=4')
    if os.environ.get('CTC_NAV')=='1':
        # QEMU has no physical Android home, overview or back keys.
        add.append('qemu.hw.mainkeys=0')
    if os.environ.get('CTC_HEAP')=='1':
        mk=Path(os.environ['SD'])/'frameworks/native/build/phone-xhdpi-1024-dalvik-heap.mk'
        entries=re.findall(r'(?m)^\s*(dalvik\.vm\.heap\w+)\?=([0-9.km]+)',mk.read_text())
        ok(len(entries)==6 and len(dict(entries))==6,'1 GiB AOSP profile')
        add.extend(k+'='+v for k,v in entries)
    props=p.read_text().replace('persist.sys.usb.config=none\n','').rstrip()+'\n'+'\n'.join(add)+'\n'
    p.write_text(props)
    for other in v.glob('*/etc/build.prop'):
        ok(not other.is_symlink() and other.resolve().is_relative_to(v),'vendor props')
        other.write_text(other.read_text().replace('persist.sys.usb.config=none\n',''))
    manifest=v/'etc/vintf/manifest.xml'
    doc=ET.parse(manifest)
    # The base legacy manifest retains two aliases of the omitted 1.4 test service.
    # Leave the genuine default factory and the framework compatibility matrix unchanged.
    if os.environ.get('CTC_GUEST_MEDIA')=='1':
        default=v/'bin/hw/android.hardware.drm@1.0-service'
        ok(default.is_file() and (v/'etc/init'/ (default.name+'.rc')).is_file(),'default media service')
        ok(not (v/'bin/hw/android.hardware.drm@1.4-service.clearkey').exists(),'optional media service')
        media=[h for h in doc.getroot().findall('hal') if h.findtext('name')=='android.hardware.drm']
        ok(len(media)==1,'unambiguous media declarations')
        hal=media[0]
        stale={'@1.2::ICryptoFactory/clearkey','@1.2::IDrmFactory/clearkey'}
        required={'@1.0::ICryptoFactory/default','@1.0::IDrmFactory/default'}
        ok(set(n.text for n in hal.findall('fqname'))==stale|required,'known media inventory')
        for label in list(hal.findall('fqname')):
            if label.text in stale:hal.remove(label)
        ok(set(n.text for n in hal.findall('fqname'))==required,'default factories intact')
    sel=doc.getroot().find('sepolicy/version')
    ok(sel is not None and sel.text=='32.0','VINTF policy')
    sel.text='33.0'
    if os.environ.get('CTC_KERNEL_FCM')=='7':
        from checkmatrix import check
        ok(kernel.parent.name=='boot' and kernel.parents[3].name.startswith('out'),'Android common kernel')
        build=kernel.parents[3]
        info=check(work/'matrix-7.xml',build/'.config',(5,15,194))
        ok((build/'include/config/kernel.release').read_text().strip()=='5.15.194-ctc-virt13','ACK release')
        ok(info['requirements']==286 and not info['mismatches'] and sha(kernel)==kh,'FCM requirements')
        ok(doc.getroot().find('kernel') is None,'existing kernel tag')
        ET.SubElement(doc.getroot(),'kernel',{'target-level':'7'})
    doc.write(manifest,encoding='utf-8')
    (base/'vendor-properties.txt').write_text('\n'.join(add)+'\n')
def vendor_image(dest,policy):
    ok(os.getuid()!=0 and dest.resolve()==dest and dest.parent==work and not dest.exists() and re.fullmatch('vendor[0-9]{2,3}',dest.name),'lab destination')
    dest.mkdir()
    meta=json.loads((seed/'meta.json').read_text());deps=json.loads((seed/'deps.json').read_text())
    ok(not deps['unresolved'] and deps['system'] in (BEFORE,C13),'missing dependency')
    with tempfile.TemporaryDirectory(dir='/dev/shm') as temp:
        base=Path(temp);v=base/'vendor'
        shutil.copytree(seed/'vendor',v,symlinks=True)
        install(base,v)
        if reference:
            reference_hal(v,meta)
            for k,d in deps['extra'].items():
                path=v/k
                ok(path.resolve()==path and path.is_relative_to(v) and sha(path)==d['sha256'],'copied dependency')
                path.unlink()
            new=resolve(base)
            ok(not new['unresolved'],'HAL dependency')
            (dest/'deps.json').write_text(json.dumps(new,sort_keys=True,indent=2)+'\n')
        if os.environ.get('CTC_COMPOSER'):
            from composer.inject import install as add_composer
            add_composer(v,dest,os.environ['CTC_COMPOSER'])
        if os.environ.get('CTC_APPS')=='1':
            from guest_apps import install_apps
            install_apps(v,dest)
            if os.environ.get('CTC_PREOPT'):
                from install_preopt import install as add_preopt
                add_preopt(v,dest,os.environ['CTC_PREOPT'])
        initramfs(v,dest/'first.gz')
        all_fc=labels(base,v,policy,meta)
        info={};rules=['/ 0 0 0755','lost+found 0 0 0700','vendor/lost+found 0 0 0700']
        for p in [v,*sorted(v.rglob('*'))]:
            n=p.relative_to(base).as_posix()
            a=meta.get(n) or dict(mode=0o40755 if p.is_dir() else 0o100644,uid=0,gid=0)
            ok(stat.S_IFMT(p.lstat().st_mode)==stat.S_IFMT(a['mode']),n)
            mode=stat.S_IMODE(a['mode'])
            ok((mode&0o7000)==0,n)
            rules.append('%s %d %d %04o'%(n,a['uid'],a['gid'],mode))
            info[n]=dict(uid=a['uid'],gid=a['gid'],mode=mode,data=os.readlink(p) if p.is_symlink() else sha(p) if p.is_file() else None)
        conf=base/'fs_config'
        conf.write_text('\n'.join(rules)+'\n')
        disk=base/'vendor.ext4'
        env=dict(os.environ,MKE2FS_CONFIG=str(host/'mke2fs.conf'),E2FSPROGS_FAKE_TIME='1767225600',LC_ALL='C')
        sp.run([host/'mke2fs','-q','-F','-t','ext4','-b','4096','-I','256','-L','vendor','-m','0','-O','^has_journal',
                '-U','913edbc8-3c87-4a00-bcf6-d42fc4b66414','-E','hash_seed=cfce7d7d-e65d-40e2-abad-5698517138f8',
                disk,'32768' if (v/'app/Panel/Panel.apk').exists() else '28672'],check=True,env=env)
        sp.run([host/'e2fsdroid','-e','-T','1767225600','-C',conf,'-S',all_fc,'-a','/vendor','-f',v,disk],check=True,env=env)
        sp.run(['e2fsck','-fn',disk],check=True,stdout=sp.DEVNULL)
        files=sorted(p.name for p in (v/'bin/hw').iterdir())
        for k,tag in zip(files,batch(disk,['ea_get -V /bin/hw/'+p+' security.selinux' for p in files]),strict=True):
            want=meta['vendor/bin/hw/'+k]['ctx']
            ok(tag.rstrip('\0')==want,(k,want,tag))
        print('verified',len(files),'HAL execution labels')
        if mesa:
            for lib in ('lib','lib64'):
                for path in ('libdrm.so','libglapi.so','egl/libEGL_ctc.so','dri/kms_swrast_dri.so'):
                    label=next(batch(disk,['ea_get -V /'+lib+'/'+path+' security.selinux']))
                    ok(label.rstrip('\0')=='u:object_r:same_process_hal_file:s0',path)
        if os.environ.get('CTC_COMPOSER'):
            from composer.inject import postcheck
            postcheck(disk,dest)
        shutil.copyfile(disk,dest/'vendor.ext4')
        ok(sha(dest/'vendor.ext4')==sha(disk),'copy')
        for n in ('vendor-properties.txt','fs_config'):shutil.copyfile(base/n,dest/n)
        desc=dict(system=C13,kernel=kh,ramdisk=sha(dest/'first.gz'),vendor=sha(disk),policy=sha(policy/'audit.json'),mesa=mesa,reference=reference,files=info)
        (dest/'vendor.json').write_text(json.dumps(desc,indent=2,sort_keys=True)+'\n')
        print(desc['vendor'],len(info))
if __name__=='__main__':vendor_image(work/('vendor'+sys.argv[1]),work/sys.argv[2])

