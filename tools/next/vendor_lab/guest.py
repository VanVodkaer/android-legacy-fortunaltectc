"""Build a dedicated read-only mixed-ABI VM harness from the existing CTC Rev11 tests."""
from pathlib import Path
import sys,os,shutil,subprocess as sp,json,re,hashlib,tempfile,stat
from vendor_lab.compare import PHONE,DUAL,REF,LINK,read,check,digest,dump
src=Path(__file__).resolve().parents[1]
kernel_hash='5c3c5fd4e7c1183b65ef4193288552f2891e8d4180e6cca8e0b1c293fa25b611'
integrated='3da67b9e5f977b54b661a9aab3a8ce75b962574293825608a7137bab73102bda'
H={
'virt_check.c':'b2016afbc058910f11af1722e571c28ea151ea0f2ca444b4fb465cee5e518c8e',
'virt_rev11.h':'6c08947720d13116ffb5d8691f09f89eda3933fed38fb019fde01302f7bf517c',
'virt_hal.h':'543a9e203a235ddee9177c4b77dc333700e335fa5bbe6ddb2f8440896bb6fd44',
'qemu_console.py':'dc9ac1156ef899427fd729afc8a58fa18e15d00bef5df3a19eb3d68b2fcbb257'}
B={
'compat':'489c9e0e9945f54b4f69def60da0905feec25265e2f64d6d47c1d91b56b42e0f',
'pair32':'5c25209620e3350e9c8293eeabf933b3a5575d8bf4cc7ca8bdc94f67e2fcd96d',
'pair64':'eb6a48ebe13758132741e97ecd4223f2ae17b2beec11e3d61aa5092d2a6b4991',
'test.jar':'f2f139e8ed46dd732695fe5d981d5e4821ee8fa4cc78da3ffda51db505ce7c05',
'ctc-hal':'4f7192f9a7196c6fd7cbc146306e4bfce1e3f64fa7876fd4cdda18313b60344f'}
def edit(s,a,b):
    check(s.count(a)==1,a)
    return s.replace(a,b)
mount=r'''
    /* This process is PID 1 of a stand-alone QEMU machine with two read-only
       virtio disks. Never reference a device outside the guest. Select order
       from the images, not from a particular virtio-mmio probe order. */
    if (getpid()!=1 || !contains("/proc/cmdline","ctc_dual_harness=12"))die("guest only");
    const char *core="/dev/vda",*board="/dev/vdb";
    mounted(core,"/g","ext4",MS_RDONLY|MS_NODEV|MS_NOSUID,"noload");
    if(access("/g/system/apex/com.android.runtime/bin/linker64",R_OK)) {
        if(umount("/g"))die("identify guest disks");
        core="/dev/vdb";board="/dev/vda";
        mounted(core,"/g","ext4",MS_RDONLY|MS_NODEV|MS_NOSUID,"noload");
    }
    mounted(board,"/brd","ext4",MS_RDONLY|MS_NODEV|MS_NOSUID,"noload");
    if(access("/g/system/apex/com.android.runtime/bin/linker64",R_OK) ||
       access("/brd/system/vendor/lib/hw/camera.msm8916.so",R_OK) ||
       access("/brd/system/apex/com.android.runtime/bin/linker64",R_OK)==0)die("guest disk layout");
    mounted("/brd/system/vendor/lib","/g/system/vendor/lib",NULL,MS_BIND,NULL);
    mounted("/brd/system/vendor/bin","/g/system/vendor/bin",NULL,MS_BIND,NULL);
    printf("CROSS_DISKS dual=%s board=%s mode=readonly vendor=lib,bin\n",core,board);
'''
def generate(mode,extras):
    check(mode in ('vendor','dependencies','adapted','single','path-control'),'mode')
    for n,h in H.items():check(digest(src/n)==h,n)
    text=(src/'virt_check.c').read_text()
    first='    mounted("/dev/vda","/g","ext4",MS_RDONLY|MS_NODEV|MS_NOSUID,"noload");'
    if mode in ('single','path-control'):
        from vendor_lab.compose import programs,destination
        if mode=='single':
            # In this isolated test only, apply the same search namespace as
            # the preceding eight /vendor/bin programs to their passive copies.
            marker='               "dir.lab = /vendor/bin/\\n"'
            text=edit(text,marker,marker+'\n               "dir.lab = /system/vendor/lib/\\n"\n               "dir.lab = /vendor/lib/\\n"')
        text=edit(text,first,first+'\n    if(access("/dev/vdb",F_OK)==0)die("extra disk");\n    puts("CROSS_DISKS single=/dev/vda mode=readonly");')
        head=(src/'virt_hal.h').read_text()
        for name in programs:
            path='/vendor/bin/'+name
            new=destination('/system'+path).removeprefix('/system')
            check(path in head,path)
            head=head.replace(path,new)
        text=edit(text,'#include "virt_hal.h"',head)
    else:text=edit(text,first,mount)
    support=r'''
    if(access("/g/apex/com.android.runtime/bin/linker64",R_OK) ||
       access("/g/apex/com.android.runtime/bin/linker",R_OK))die("dual Android runtime");
'''
    if mode in ('dependencies','adapted'):
        # An isolated supplemental search location used only in the test namespace.
        check(len(extras)==66 and len(set(posix(p) for p in extras))==66,'same basenames')
        support+='    directory("/g/apex/ctc-test-libs");directory("/g/apex/ctc-test-libs/lib");\n'
        support+='    const char *needed[]={\n'+''.join('        "'+p+'",\n' for p in extras)+'    };\n'
        support+=r'''
    for (size_t k=0;k<sizeof(needed)/sizeof(*needed);k++) {
        char f[256],t[256];
        snprintf(f,sizeof(f),"/brd%s",needed[k]);
        snprintf(t,sizeof(t),"/g/apex/ctc-test-libs/lib/%s",strrchr(needed[k],'/')+1);
        int fd=open(t,O_CREAT|O_WRONLY|O_EXCL|O_CLOEXEC,0444);
        if(fd<0)die("lab mount point");
        close(fd);
        mounted(f,t,NULL,MS_BIND,NULL);
    }
'''
        text=edit(text,':/apex/com.android.media/$'+'{LIB}\\n"',':/apex/com.android.media/$'+'{LIB}:/apex/ctc-test-libs/$'+'{LIB}\\n"')
    if mode=='adapted':
        support+=r'''
    /* Both linkers are from the existing project builds. The 64-bit linker and
       all shared system files remain from the dual-architecture product. */
    mounted("/brd/system/apex/com.android.runtime/bin/linker",
            "/g/apex/com.android.runtime/bin/linker",NULL,MS_BIND,NULL);
'''
    support+='    puts("CROSS_PROFILE '+mode+' additional='+str(66 if mode in ('dependencies','adapted') else 0)+' board_linker='+str(int(mode in ('adapted','single','path-control')))+'");\n'
    text=edit(text,'    prepare_apex(apex);','    prepare_apex(apex);\n'+support)
    text=edit(text,'    r |= haltest(arch);','    if(arch!=64)die("expected dual userspace");\n    r |= haltest(32);')
    text=edit(text,'        r |= run(java,arch);','        r |= run(java,arch);\n        java[0]="/apex/com.android.art/bin/dalvikvm32";\n        r |= run(java,32);')
    return text
def posix(p):
    check(re.fullmatch(r'/system/(?:system_ext/)?lib/[A-Za-z0-9_@.+-]+\.so',p) and '..' not in p,p)
    return p.rsplit('/',1)[1]
def build(mode,trial,helpers,dest):
    check(os.getuid()!=0 and not dest.exists() and not dest.is_symlink(),'new unprivileged Linux directory')
    meta=read(trial/'pair.json')
    check((meta['dual'],meta['board'],meta['ref'])==(DUAL,PHONE,REF),'pair')
    code=generate(mode,meta['absent'])
    dest.mkdir();tree=dest/'root';tree.mkdir()
    for n in ('dev','g','brd','proc','sys'):(tree/n).mkdir()
    for n,h in B.items():
        check(digest(helpers/n)==h,n)
        shutil.copyfile(helpers/n,tree/n)
        (tree/n).chmod(0o644 if n=='test.jar' else 0o755)
    (dest/'init.c').write_text(code)
    sp.run(['aarch64-linux-gnu-gcc','--sysroot='+os.environ['LHOST'],'-march=armv8-a','-Wall','-Wextra','-Werror','-O2',
        '-static','-s','-DCTC_CHECK_VENDOR','-DCTC_REV11_RUNTIME','-I'+str(src),dest/'init.c','-o',tree/'init'],check=True)
    check((tree/'init').read_bytes()[18:20]==b'\xb7\x00','ARM64')
    for p in [tree,*tree.rglob('*')]:
        if p.is_dir():p.chmod(0o755)
        os.utime(p,(0,0))
    with (dest/'initramfs.gz').open('xb') as f:
        sp.run(['bash','-euo','pipefail','-c','find . -print0 | LC_ALL=C sort -z | cpio --null -o --format=newc --owner=0:0 --reproducible | gzip -n -1'],cwd=tree,check=True,stdout=f)
    one=mode in ('single','path-control')
    desc=dict(profile=mode,board=None if one else PHONE,dual=integrated if one else DUAL,image=kernel_hash,program=digest(tree/'init'),source=digest(dest/'init.c'),
              cpio=digest(dest/'initramfs.gz'),helpers=B,files=H)
    dump(dest/'boot.json',desc)
    return desc
def run(dest,board,dual,kernel):
    d=read(dest/'boot.json')
    disks=[(dual,'single',integrated)] if d['profile'] in ('single','path-control') else [(dual,'dual',DUAL),(board,'board',PHONE)]
    for f,h in [(f,h) for f,n,h in disks]+[(kernel,kernel_hash),(src/'qemu_console.py',H['qemu_console.py']),(dest/'initramfs.gz',d['cpio'])]:
        check(f.is_file() and not f.is_symlink() and ',' not in str(f) and digest(f)==h,f)
    flags='console=ttyAMA0,115200 earlyprintk=pl011,0x9000000 rdinit=/init panic=2 loglevel=7 ctc_qemu_check=rev11 ctc_dual_harness=12'
    args=[sys.executable,'-IB',src/'qemu_console.py','360','qemu-system-aarch64','-L',Path(os.environ['LHOST'])/'usr/share/qemu',
         '-nodefaults','-no-user-config','-no-reboot','-nic','none','-display','none','-serial','stdio','-monitor','none',
         '-machine','virt,gic-version=2,highmem=off','-global','virtio-mmio.force-legacy=true',
         '-accel','tcg,thread=multi','-cpu','cortex-a53','-smp','4','-m','1024M','-kernel',kernel,'-initrd',dest/'initramfs.gz']
    for f,name,h in disks:
        args+=['-drive','if=none,id='+name+',format=raw,readonly=on,file='+str(f),'-device','virtio-blk-device,drive='+name]
    args+=['-append',flags]
    with (dest/'console.log').open('xb') as file:
        status=sp.run(args,stdin=sp.DEVNULL,stderr=sp.STDOUT,stdout=file).returncode
    lines=(dest/'console.log').read_bytes().decode('utf8','replace').splitlines()
    print('\n'.join(t for t in lines if t.startswith(('CROSS_','BIONIC_SUMMARY','CTC_RUNTIME','RESULT ','EGL_DRIVER_TEST'))))
    print('VM exit',status)
    return status
if __name__=='__main__':
    profile=sys.argv[1];folder,target,*inputs=map(Path,sys.argv[2:])
    lab=Path(os.environ['LAB'])
    build(profile,folder,lab/'native64/qemu-generic10-13-arm32-java-ctc-hal32/root',target)
    raise SystemExit(run(target,*inputs,lab/'native64/generic10/arch/arm64/boot/Image'))

