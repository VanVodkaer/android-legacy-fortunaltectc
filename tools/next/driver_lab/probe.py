"""Build a non-interactive Bionic module metadata reader for the private QEMU experiment."""
from pathlib import Path
import os,re,shutil,sys,subprocess as sp
from vendor_lab.proof import check,sha,dump,read
from raw_ext4 import Ext4
from legacy_lab.checks import ion_system
lab=Path(os.environ['LAB'])
outdir=lab/'abi-dual/driver'
here=Path(__file__).resolve().parent
def compile_test(d,service=False):
    check(os.getuid()!=0 and d.resolve()==d and d.parent==outdir and re.fullmatch(r'probe\d\d',d.name) and not d.exists(),'fresh')
    src=lab/'los19'
    first=here.parent/'virt_hal.c'
    check(sha(first)=='b365f49f0ea8468eabf1c3dc8106330b5e38ca1885405a296be62c66fd26d23b','loader')
    d.mkdir()
    f=first.read_text()
    f=f[f.index('#include <dlfcn.h>'):]
    key='int main(int argc, char **argv) {'
    hook='    /* Independent child for each library.'
    check(f.count(key)==f.count(hook)==1,'insertion')
    f=f.replace(key,'#include "details.h"\n'+key).replace(hook,'    if(hmi) report_module(argv[1],handle);\n'+hook)
    if service:f=(here/'enumerate.c').read_text()
    (d/'probe.c').write_text(f)
    shutil.copyfile(here/'details.h',d/'details.h')
    img=lab/'abi-dual/older/trial07/system.ext4'
    check(img.resolve()==img and sha(img)==ion_system,'system')
    disk=Ext4(img)
    for n in ('libc.so','libdl.so'):(d/n).write_bytes(disk.read('/system/apex/com.android.runtime/lib/bionic/'+n))
    b=src/'out/soong/.intermediates/bionic/libc'
    a='android_arm_armv8-a'
    start=b/'crtbegin_dynamic'/a/'crtbegin_dynamic.o'
    end=b/'crtend_android'/a/'obj/bionic/libc/arch-common/bionic/crtend.o'
    clang=src/'prebuilts/clang/host/linux-x86/clang-r416183b1/bin/clang'
    dirs=['bionic/libc/include','bionic/libc/kernel/uapi','bionic/libc/kernel/uapi/asm-arm',
          'bionic/libc/kernel/android/uapi','bionic/libdl/include','hardware/libhardware/include',
          'system/core/libcutils/include','system/core/libsystem/include','system/media/camera/include',
          'system/core/libutils/include','system/core/libprocessgroup/include']
    args=[clang,'--target=armv7a-linux-androideabi30','-nostdlib','-fPIE','-pie','-fuse-ld=lld','-Os','-Werror','-Wall','-Wextra']
    for dirname in dirs:args+=['-isystem',src/dirname]
    extra=[]
    if service:
        hw=d/'libhardware.so'
        hw.write_bytes(disk.read('/system/lib/libhardware.so'))
        check(sha(hw)=='e451cad7a5c1240cecca636abb5505f540b6f9607ef9b5b06f1a9c6474fb9657','libhardware')
        extra=['./libhardware.so']
    sp.run([*args,start,'probe.c',*extra,'./libdl.so','./libc.so',end,'-o','ctc-hal'],check=True,cwd=d)
    p=d/'ctc-hal'
    h=p.read_bytes()
    check(h[:5]==b'\x7fELF\x01' and int.from_bytes(h[18:20],'little')==40 and b'/system/bin/linker\0' in h,'ARM32')
    dump(d/'hashes.json',{p.name:sha(p) for p in (p,d/'libc.so',d/'libdl.so',start,end,d/'probe.c',d/'details.h',*(d/n for n in extra))})
    print('ARMv7 metadata reader ready',len(h),sha(p))
if __name__=='__main__':compile_test(Path(sys.argv[1]).absolute(),'--service' in sys.argv[2:])

