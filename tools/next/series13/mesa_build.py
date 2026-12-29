"""Android Softpipe cross builds for offline guest graphics. No LLVM JIT or native host rendering."""
from mesa_cross import *
import re
host=env('M13')
for k in ('PKG_CONFIG_PATH','PKG_CONFIG_SYSROOT_DIR','PKG_CONFIG_LIBDIR','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH','CPATH','LIBRARY_PATH'):
    os.environ.pop(k,None)
os.environ['M4']=str(SD/'prebuilts/build-tools/linux-x86/bin/m4')
os.environ['BISON_PKGDATADIR']=str(host/'sys/usr/share/bison')
os.environ['LC_ALL']='C.UTF-8'
os.environ['SOURCE_DATE_EPOCH']='1767225600'
tree=host/'mesa-src01'
def project():
    if not tree.exists():
        src=SD/'external/mesa3d'
        ok((src/'VERSION').read_text().strip()=='20.3.4' and not src.is_symlink(),'source revision')
        shutil.copytree(src,tree,symlinks=True,ignore=shutil.ignore_patterns('.git','__pycache__'))
    ok(tree.resolve()==tree and (tree/'VERSION').is_file(),'private mesa tree')
    opts=tree/'meson_options.txt'
    original=opts.read_text()
    if "max : 28," in original:
        ok(original.count('max : 28,')==1 and "'platform-sdk-version'" in original,'Android SDK option')
        opts.write_text(original.replace('max : 28,','max : 32,'))
    config=tree/'meson.build'
    text=config.read_text()
    fix=text.replace("system_has_kms_drm = ['openbsd'","system_has_kms_drm = ['android', 'openbsd'")
    # Our clang emits emutls per DSO. Mesa's shared dispatch module must own the per-thread key.
    fix=fix.replace("if not ['windows', 'freebsd', 'openbsd'].contains(host_machine.system()) and (not with_platform_android", "if not ['android', 'windows', 'freebsd', 'openbsd'].contains(host_machine.system()) and (not with_platform_android")
    if "      dependency('log')," not in fix:
        fix=fix.replace("      dependency('cutils'),","      dependency('log'),\n      dependency('cutils'),")
    if fix!=text:config.write_text(fix)
def drm(b,n):
    r=host/('arm'+b+'-01')
    opts=['-D'+s+'=false' for s in ('libkms','intel','radeon','amdgpu','nouveau','vmwgfx','omap','exynos','freedreno','tegra','vc4','etnaviv','cairo-tests','man-pages','valgrind','udev')]
    sp.run(['meson','setup','drm'+n,SD/'external/libdrm','--prefix='+str(r/'local'),'--cross-file='+str(r/'android.ini'),'--wrap-mode=nodownload','--libdir=lib','--buildtype=release','-Ddefault_library=static',*opts],cwd=r,check=True)
    sp.run(['nice','-n','12','ninja','-C','drm'+n,'-j6','install'],cwd=r,check=True)
def configure(b,n):
    project()
    r=host/('arm'+b+'-01')
    pc=r/'local/lib/pkgconfig/libdrm.pc'
    if not (r/'pkgconfig'/pc.name).exists():shutil.copyfile(pc,r/'pkgconfig'/pc.name)
    lib='lib64' if b=='64' else 'lib'
    options=['--wrap-mode=nodownload','--cross-file='+str(r/'android.ini'),'--prefix=/vendor','--libdir='+lib,
             '--buildtype=release','-Doptimization=s','-Db_ndebug=true','-Dplatforms=android','-Dplatform-sdk-version=32',
             '-Dgallium-drivers=swrast','-Dvulkan-drivers=','-Ddri-drivers=','-Dglx=disabled','-Dgbm=disabled',
             '-Dllvm=disabled','-Dopengl=true','-Dgles1=enabled','-Dgles2=enabled','-Degl=enabled','-Dshared-glapi=enabled',
             '-Dgallium-va=disabled','-Dgallium-vdpau=disabled','-Dgallium-xvmc=disabled','-Dgallium-xa=disabled',
             '-Dlibunwind=disabled','-Dvalgrind=disabled','-Dlmsensors=disabled','-Dbuild-tests=false','-Dzstd=disabled',
             '-Dshader-cache=disabled','-Degl-lib-suffix=_ctc','-Dgles-lib-suffix=_ctc','-Ddri-drivers-path=/vendor/'+lib+'/dri']
    sp.run(['meson','setup','mesa'+n,tree,*options],cwd=r,check=True)
def build(b,n):
    r=host/('arm'+b+'-01')
    project()
    sp.run(['nice','-n','12','ninja','-C','mesa'+n,'-k','6','-j','7'],cwd=r,check=True)
if __name__=='__main__':
    action,b,n=sys.argv[1:]
    ok(os.getuid()!=0 and b in ('32','64') and re.fullmatch('[0-9]{2}',n),'build parameters')
    {'drm':drm,'configure':configure,'build':build}[action](b,n)

