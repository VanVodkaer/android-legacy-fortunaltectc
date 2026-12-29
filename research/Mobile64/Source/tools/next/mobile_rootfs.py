"""Prepare a diskless ARM64 test appliance from locally built 12L binaries."""
import sys,os,shutil,subprocess as sp,json,struct,hashlib,gzip,re,tempfile
from pathlib import Path
from bootimage import parse_newc
lab=Path(os.environ['LAB']).resolve()
host=lab/'mobile64'
here=Path(__file__).resolve().parent
base=lab/'los19'
out=lab/'a53-product/out'
sysimg=out/'target/product/ctcvirt64/system'
runtime='apex/com.android.runtime/'
def sha(p):
    with p.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def make(tag,disk=False,tool=None,app=None,kernel=None):
    assert re.fullmatch('[a-z0-9-]+',tag)
    dst=host/tag
    art=tag.startswith('art') or app is not None
    assert app is None or disk
    dst.mkdir(exist_ok=False)
    fs=dst/'root'
    fs.mkdir()
    for sub in ('dev','sys','proc','data/local/tmp','system/bin','data/dalvik-cache/arm64','system/lib64','system/etc','linkerconfig'):
        (fs/sub).mkdir(exist_ok=True,parents=True)
    tools=lab/'sysroot'
    sp.run(['aarch64-linux-gnu-gcc','--sysroot='+str(tools),'-Wall','-Wextra','-Werror','-O2','-static','-s','-march=armv8-a',
        *(['-DCTC_MOBILE_ART'] if art else []),*(['-DCTC_READONLY_SYSTEM'] if disk else []),
        *(['-DCTC_UI'] if app else []),here/'mobile_init.c','-o',fs/'init'],check=True)
    libc=out/'soong/.intermediates/bionic/libc'
    abi='android_arm64_armv8-a_cortex-a53'
    first=libc/'crtbegin_dynamic'/abi/'crtbegin_dynamic.o'
    end=libc/'crtend_android'/abi/'obj/bionic/libc/arch-common/bionic/crtend.o'
    inc=base/'bionic/libc'
    sp.run([base/'prebuilts/clang/host/linux-x86/clang-r416183b1/bin/clang','--target=aarch64-linux-android32','-march=armv8-a',
        '-nostdlib','-fPIE','-pie','-Wl,-s','-fuse-ld=lld','-O2','-Werror','-Wall','-Wextra',
        '-isystem',inc/'include','-isystem',inc/'kernel/uapi','-isystem',inc/'kernel/uapi/asm-arm64','-isystem',inc/'kernel/android/uapi',
        first,here/'android64.c',sysimg/runtime/'lib64/bionic/libc.so',end,'-o',fs/'system/bin/ctc64'],check=True)
    if app: (fs/'lp64').touch()  # discarded before packaging
    else: shutil.copyfile(host/'probe/lp64',fs/'lp64')
    (fs/'lp64').chmod(0o755)
    directories=[runtime+'lib64/bionic','apex/com.android.art/lib64','apex/com.android.i18n/lib64',
                 'apex/com.android.os.statsd/lib64','apex/com.android.conscrypt/lib64','system/lib64','system/system_ext/lib64']
    search=':'.join('/'+k for k in directories)
    (fs/'linkerconfig/ld.config.txt').write_text('dir.guest = /system/bin\ndir.guest = /apex/com.android.art/bin\n[guest]\nnamespace.default.isolated = true\nnamespace.default.visible = true\nnamespace.default.search.paths = '+search+'\nnamespace.default.permitted.paths = '+search+'\n')
    imported={}
    def get(k):
        if k in imported:return
        assert not k.startswith('/') and '..' not in k
        data=sysimg/k.removeprefix('system/')
        if k.startswith('apex/'):data=sysimg/k
        assert data.is_file() and data.resolve().is_relative_to(sysimg),k
        target=fs/k
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(data,target)
        imported[k]=sha(target)
        if not data.read_bytes()[:4]==b'\x7fELF':return
        target.chmod(0o755)
        assert target.read_bytes()[:6]==b'\x7fELF\x02\x01' and target.read_bytes()[18:20]==b'\xb7\0',k
        dyn=sp.check_output(['readelf','-d',data],text=True)
        for n in re.findall(r'\(NEEDED\).*?\[(.*?)\]',dyn):
            for d in directories:
                rel=d+'/'+n
                candidate=sysimg/rel.removeprefix('system/')
                if candidate.is_file() and not candidate.is_symlink():
                    get(rel)
                    break
            else:raise ValueError((k,n))
    get(runtime+'bin/linker64')
    (fs/'system/bin/linker64').symlink_to('/apex/com.android.runtime/bin/linker64')
    get('system/bin/toybox')
    if art:
        get('apex/com.android.art/bin/dalvikvm64')
        (fs/'apex/com.android.art/etc').mkdir(exist_ok=True)
        shutil.copyfile(fs/'linkerconfig/ld.config.txt',fs/'apex/com.android.art/etc/ld.config.txt')
        get('system/lib64/libartpalette-system.so')
        get('apex/com.android.art/lib64/libandroidio.so')
        p='apex/com.android.art/'
        for n in ('libart.so','libopenjdk.so','libopenjdkjvm.so','libjavacore.so','libjavacoretests.so','libartbase.so','libart-compiler.so'):
            if (sysimg/p/'lib64'/n).is_file():get(p+'lib64/'+n)
        for n in ('core-oj','core-libart','okhttp','bouncycastle','apache-xml'):
            get(p+'javalib/'+n+'.jar')
        get('apex/com.android.i18n/javalib/core-icu4j.jar')
        get('apex/com.android.conscrypt/javalib/conscrypt.jar')
        for j in (sysimg/'apex/com.android.i18n/etc/icu').glob('icudt*l.dat'):get(j.relative_to(sysimg).as_posix())
        for k in ['apex/com.android.i18n/lib64/libicu_jni.so','apex/com.android.i18n/lib64/libicui18n.so','apex/com.android.i18n/lib64/libicuuc.so',
                  'apex/com.android.tzdata/etc/tz/tzdata']:
            if (sysimg/k).is_file():get(k)
        selected={Path(n).name for n in imported}
        namespaces={'com_android_art':('com.android.art',{'libjavacore.so','libopenjdk.so','libandroidio.so'}),
                    'com_android_i18n':('com.android.i18n',{'libicu_jni.so'}),
                    'com_android_conscrypt':('com.android.conscrypt',{'libjavacrypto.so'})}
        cfg=fs/'linkerconfig/ld.config.txt'
        parts=[cfg.read_text(),'additional.namespaces = '+','.join(namespaces)]
        for ns,(sub,local) in namespaces.items():
            key='namespace.'+ns
            parts.extend([key+'.visible = true',key+'.isolated = true',key+'.links = default',
                          key+'.search.paths = /apex/'+sub+'/lib64',key+'.permitted.paths = /apex/'+sub+'/lib64',
                          key+'.link.default.shared_libs = '+':'.join(sorted(k for k in selected-local if k.endswith('.so')))])
        cfg.write_text('\n'.join(parts)+'\n')
        shutil.copyfile(cfg,fs/'apex/com.android.art/etc/ld.config.txt')
        subset=[s for s in (sysimg/'etc/public.libraries.txt').read_text().splitlines() if s and s.split()[0] in selected]
        assert {'libc.so','liblog.so','libm.so'}.issubset(set(subset))
        (fs/'system/etc/public.libraries.txt').write_text('\n'.join(subset)+'\n')
        if app:
            import zipfile
            target=fs/'system/app/Weichi/Weichi.apk'
            target.parent.mkdir(parents=True)
            shutil.copyfile(app,target)
            with zipfile.ZipFile(app) as z:
                assert [n for n in z.namelist() if n.startswith('lib/')] == ['lib/arm64-v8a/libweichi.so']
                native=z.read('lib/arm64-v8a/libweichi.so')
                assert native[:6]==b'\x7fELF\x02\x01' and native[18:20]==b'\xb7\0'
            (fs/'system/lib64/libweichi.so').write_bytes(native)
            for q in ('lp64','system/bin/ctc64','system/bin/toybox'):
                (fs/q).unlink()
                imported.pop(q,None)
        else:shutil.copyfile(lab/'arm32/run-net/root/test.jar',fs/'classes.jar')
    paths=sorted(fs.rglob('*'))
    for f in paths:os.utime(f,(1767225600,1767225600),follow_symlinks=False)
    if disk:
        outdisk=dst/'guest.erofs'
        erofs=tool or base/'out/host/linux-x86/bin/mkfs.erofs'
        sp.run([erofs,'-d1','-zlz4hc,9','-T1767225600','-U84b8d504-3090-4e93-b8be-e94ac51a76b9',outdisk,fs],check=True)
        assert outdisk.stat().st_size%4096==0
        shutil.copyfile(kernel or lab/'guest64a/out/arch/arm64/boot/Image',dst/'Image')
        emu=host/'build-disk/qemu-a53-armv7'
        names=['guest.erofs','Image','root/init']
        if app:names.extend(['root/system/app/Weichi/Weichi.apk','root/system/lib64/libweichi.so'])
        else:names.extend(['root/system/bin/ctc64','root/lp64'])
        if emu.exists():
            shutil.copyfile(emu,dst/'qemu-a53-armv7')
            (dst/'qemu-a53-armv7').chmod(0o755)
            names.append('qemu-a53-armv7')
        meta={'tag':tag,'art':art,'app':bool(app),'system_elf':imported,'erofs':sha(erofs),
              'inputs':{n:sha(dst/n) for n in names},'bytes':outdisk.stat().st_size}
        (dst/'index.json').write_text(json.dumps(meta,indent=2,sort_keys=True)+'\n')
        print('EROFS',outdisk.stat().st_size,meta['inputs']['guest.erofs'],len(imported),'files')
        return
    listing=b''.join(os.fsencode(p.relative_to(fs))+b'\0' for p in paths)
    raw=sp.check_output(['cpio','--quiet','--null','-o','--format=newc','--owner=0:0','--reproducible'],cwd=fs,input=listing)
    entries={f.name:f for f in parse_newc(raw)}
    for n in ('init','system/bin/ctc64','system/bin/toybox','lp64',runtime+'bin/linker64'):
        assert entries[n].data==(fs/n).read_bytes()
    (dst/'root.gz').write_bytes(gzip.compress(raw,compresslevel=4,mtime=0))
    shutil.copyfile(lab/'guest64a/out/arch/arm64/boot/Image.gz',dst/'Image.gz')
    shutil.copyfile(host/'build-virt/qemu-a53-armv7',dst/'qemu-a53-armv7')
    (dst/'qemu-a53-armv7').chmod(0o755)
    sums={n:sha(dst/n) for n in ('root.gz','Image.gz','qemu-a53-armv7','root/init','root/system/bin/ctc64','root/lp64')}
    manifest={'art':art,'system_elf':imported,'inputs':sums,'bytes':len(raw),'tag':tag}
    (dst/'index.json').write_text(json.dumps(manifest,indent=2,sort_keys=True)+'\n')
    print('rootfs',len(raw),'compressed',(dst/'root.gz').stat().st_size,len(imported),'files')
if __name__=='__main__':make(sys.argv[1],disk='--disk' in sys.argv[2:])

