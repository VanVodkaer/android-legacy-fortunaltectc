"""Cross-compile the actual gralloc YUV lock and layout operations for two userspace ABIs."""
from pathlib import Path
import os,sys,hashlib,subprocess as sp,json,shutil,re
here=Path(__file__).resolve().parent
def extract(p,start,end):
    text=p.read_text()
    left=text.index(start)
    right=text.index(end,left)+len(end)
    return text[left:right]+'\n'
def main(lab,src,out):
    out.mkdir()
    android=lab/'los19'
    common=android/'system/core'
    declaration=extract(common/'libcutils/include/cutils/native_handle.h','typedef struct native_handle\n{','} native_handle_t;')
    declaration+=extract(common/'libsystem/include/system/graphics.h','struct android_ycbcr {','\n};')
    (out/'native_decl.h').write_text(declaration)
    priv=extract(src/'gralloc_priv.h','#ifdef __cplusplus\nstruct private_handle_t :','\n};')
    (out/'private_decl.h').write_text(priv)
    core=extract(src/'gralloc.cpp','static_assert(sizeof(private_handle_t)','\n}')
    (out/'lock_decl.h').write_text(core)
    clang=android/'prebuilts/clang/host/linux-x86/clang-r416183b1/bin/clang++'
    record={}
    for prefix,plat,arch in [(lab.parent/'cross','arm-linux-gnueabi','arm'),(lab/'sysroot','aarch64-linux-gnu','aarch64')]:
        cc=prefix/'usr/bin'/(plat+'-gcc')
        qemu=lab.parent/'cross/usr/bin'/('qemu-'+arch+'-static')
        obj=out/(arch+'.o');binfile=out/arch
        args=['-march=armv7-a','-mfloat-abi=soft'] if arch=='arm' else ['-march=armv8-a']
        sp.run([clang,'--target='+plat,*args,'-std=c++14','-O2','-fno-exceptions','-fno-rtti','-Wall',
                '-I',src,'-I',out,'-isystem',prefix/'usr'/plat/'include','-c',here/'layout_test.cpp','-o',obj],check=True)
        sp.run([cc,'-static',obj,'-o',binfile],check=True)
        r=sp.run([qemu,binfile],stdout=sp.PIPE,stderr=sp.PIPE,timeout=40)
        print(r.stderr.decode().strip(),flush=True)
        if r.returncode:raise ValueError(arch)
        values={k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',r.stderr.decode())}
        if not len(r.stdout)==values['valid']*32 or values['valid']<5000:raise ValueError(values)
        record[arch]=dict(**values,bytes=len(r.stdout),sha256=hashlib.sha256(r.stdout).hexdigest())
        (out/(arch+'.bin')).write_bytes(r.stdout)
    if (out/'arm.bin').read_bytes()!=(out/'aarch64.bin').read_bytes():raise ValueError('layout mismatch')
    (out/'layout.json').write_text(json.dumps(record,sort_keys=True,indent=2)+'\n')
    print('PASS 32/64',len(r.stdout),'bytes')
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
