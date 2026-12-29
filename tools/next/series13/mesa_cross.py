"""Private Meson cross files for Android/Bionic from the existing AOSP build, no host install."""
from pathlib import Path
import subprocess as sp,os,sys,shutil
from policy import ok,sha
def env(k):return Path(os.environ[k])
SD=env('SD');CL=env('CL');AP=env('AP');ASP=env('ASP')
def cross(dest,bit):
    ok(bit in ('32','64') and dest.resolve()==dest and not dest.exists() and dest.parent==env('M13') and os.getuid()!=0,'target root')
    arch='arm64' if bit=='64' else 'arm'
    triple='aarch64-linux-android32' if bit=='64' else 'armv7a-linux-androideabi32'
    cpu='aarch64' if bit=='64' else 'arm'
    lib='lib64' if bit=='64' else 'lib'
    crt=ASP/'bionic/libc'
    inc=SD/'bionic/libc'
    variant='android_'+arch+'_armv8-a_cortex-a53'
    dest.mkdir();sysroot=dest/'sysroot'
    usr=sysroot/'usr';libs=usr/'lib';pc=dest/'pkgconfig'
    libs.mkdir(parents=True);pc.mkdir()
    def link(a,b):
        ok(a.is_file() or a.is_dir(),'missing '+str(a))
        b.symlink_to(a)
    link(inc/'include',usr/'include')
    for n in ['crtbegin_so','crtbegin_dynamic','crtend_so','crtend_android']:
        a=crt/n/variant
        f=a/(n+'.o')
        if not f.is_file():
            f=a/'obj/bionic/libc/arch-common/bionic'/('crtend.o' if n=='crtend_android' else n+'.o')
        link(f,libs/(n+'.o'))
    for n in ('libm','libc','libdl'):
        link(AP/'system/apex/com.android.runtime'/lib/'bionic'/(n+'.so'),libs/(n+'.so'))
    for n in ('c++','log','hardware','cutils','z','nativewindow','sync','backtrace','utils','android'):
        link(AP/'system'/lib/('lib'+n+'.so'),libs/('lib'+n+'.so'))
    link(crt/'libc_unwind_static'/(variant+'_static')/'libc_unwind_static.a',libs/'libunwind.a')
    cflags=['--target='+triple,'--sysroot='+str(sysroot),'-mcpu=cortex-a53','-fPIC','-fno-strict-aliasing',
            '-fno-omit-frame-pointer','-ffunction-sections','-fdata-sections','-DANDROID','-D__ANDROID_API__=32','-Wno-macro-redefined']
    if arch=='arm':cflags+=['-mfloat-abi=softfp','-mfpu=neon','-mthumb']
    for p in [inc/'kernel/uapi'/('asm-'+arch),inc/'kernel/uapi',inc/'kernel/android/uapi',inc/'kernel/android/scsi',
              SD/'system/logging/liblog/include',SD/'system/core/libcutils/include',
              SD/'system/core/libutils/include',SD/'system/libbase/include',SD/'hardware/libhardware/include',
              SD/'system/core/libsync/include',SD/'system/core/libsystem/include',SD/'frameworks/native/libs/nativewindow/include',
              SD/'frameworks/native/libs/nativebase/include',SD/'frameworks/native/libs/arect/include',
              SD/'frameworks/native/opengl/include',SD/'system/core/libbacktrace/include',
              SD/'system/unwinding/libbacktrace/include',SD/'external/zlib',SD/'system/media/audio/include']:
        if p.is_dir():cflags+=['-isystem',str(p)]
    cppflags=['-nostdinc++','-isystem',str(SD/'external/libcxx/include'),'-isystem',str(SD/'external/libcxxabi/include'),'-fno-exceptions']+cflags
    ldflags=['--target='+triple,'--sysroot='+str(sysroot),'-fuse-ld=lld','-L'+str(libs),'-Wl,--gc-sections','-Wl,-z,relro','-Wl,-z,now','-Wl,-z,noexecstack']
    def writepc(n,linkto,version):
        (pc/(n+'.pc')).write_text(f'Name: {n}\nDescription: Android {n}\nVersion: {version}\nLibs: -l{linkto}\n')
    for n in ('cutils','hardware','nativewindow','sync','backtrace','log','android'):
        writepc(n,n,'12.1')
    writepc('zlib','z','1.2.11')
    pkg=shutil.which('pkg-config')
    bins=dict(c='clang',cpp='clang++',ar='llvm-ar',ranlib='llvm-ranlib',strip='llvm-strip',nm='llvm-nm')
    path='\n'.join(f"{k} = '{CL}/bin/{v}'" for k,v in bins.items())
    contents=f"""[binaries]
{path}
pkg-config = '{pkg}'
[host_machine]
system = 'android'
cpu_family = '{cpu}'
cpu = 'cortex-a53'
endian = 'little'
[properties]
needs_exe_wrapper = true
pkg_config_libdir = '{pc}'
[built-in options]
c_args = {cflags!r}
cpp_args = {cppflags!r}
c_link_args = {ldflags!r}
cpp_link_args = {ldflags!r}
"""
    (dest/'android.ini').write_text(contents)
    for name,flags,source in [('clang',cflags,'#include <stdlib.h>\n#include <stdio.h>\nint main(){puts("OK");return 0;}'),
                              ('clang++',cppflags,'#include <vector>\n#include <iostream>\nint main(){std::vector<int> a{1,2};std::cout <<a.size();}')]:
        src=dest/('probe.'+('c' if name=='clang' else 'cpp'));out=dest/name
        src.write_text(source+'\n')
        sp.run([CL/'bin'/name,*flags,str(src),*ldflags,'-o',str(out)],check=True)
        sp.run(['file',out],check=True)
if __name__=='__main__':cross(env('M13')/('arm'+sys.argv[1]+'-'+sys.argv[2]),sys.argv[1])

