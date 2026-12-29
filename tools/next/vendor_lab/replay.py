"""Replay a single-drive Bionic and ART check. Requires the local Ubuntu WSL project."""
from pathlib import Path
import sys,os,gzip,tempfile,subprocess as sp,shutil
home=Path(__file__).resolve().parent
sys.path[:0]=[str(home),str(home/'Window'),str(home/'Source')]
from install import ensure,restore,lab,image,base
from vendor_lab.proof import verify_text,check,sha,extract,read,dump
from verify import verify_files
def run(dest):
    check(os.name=='posix' and os.getuid()!=0,'仅限普通 Linux 用户')
    check(not dest.exists() and not dest.is_symlink() and dest.parent.is_dir() and dest.resolve().is_relative_to(Path.home().resolve())
        and not (set(str(dest))&set(' ,\n')),'请在 WSL 主目录中使用全新的目录，路径不含空格、逗号或换行')
    verify_files(home)
    sdk=lab/'sysroot'
    check((sdk/'usr/bin/qemu-system-aarch64').is_file(),'需要本机的 QEMU 实验环境')
    k=home.parent/'Native64-Rev11/VirtOnly/guest.gz'
    check(sha(k)=='b6c4f6d8cf975f52132583817af53385bdacfb704a1c91a18a70d13615eda20e','需要保留相邻 Native64-Rev11')
    p=home/'TestOnly/initramfs.gz'
    meta=read(home/'Evidence/Runtime/vm06/boot.json')
    check(meta['cpio']==sha(p) and meta['dual']==image and meta['profile']=='single' and not meta['board'],'单盘')
    tool=home/'Source/qemu_console.py'
    check(sha(tool)==meta['files']['qemu_console.py'],'虚拟机控制程序校验')
    env=dict(os.environ,LD_LIBRARY_PATH=str(sdk/'usr/lib/x86_64-linux-gnu'),PATH=str(sdk/'usr/bin')+':/usr/bin:/bin:/usr/sbin:/sbin')
    original=ensure()
    dest.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        box=Path(tmp)
        disk=restore(original,box/'vm')/'system.ext4'
        kernel=box/'Image'
        kernel.write_bytes(gzip.decompress(k.read_bytes()))
        check(sha(kernel)==meta['image'] and sha(disk)==image,'仅允许项目内核')
        flags='console=ttyAMA0,115200 earlyprintk=pl011,0x9000000 rdinit=/init panic=2 loglevel=7 ctc_qemu_check=rev11 ctc_dual_harness=12'
        args=[sys.executable,'-IB',tool,'360','qemu-system-aarch64','-L',sdk/'usr/share/qemu','-nodefaults',
             '-no-user-config','-no-reboot','-nic','none','-display','none','-serial','stdio','-monitor','none',
             '-machine','virt,gic-version=2,highmem=off','-global','virtio-mmio.force-legacy=true',
             '-accel','tcg,thread=multi','-cpu','cortex-a53','-smp','4','-m','1024M','-kernel',kernel,'-initrd',p,
             '-drive','if=none,id=single,format=raw,readonly=on,file='+str(disk),'-device','virtio-blk-device,drive=single',
             '-append',flags]
        with (dest/'console.log').open('xb') as f:
            sp.run(args,env=env,stdin=sp.DEVNULL,stdout=f,stderr=sp.STDOUT,check=True)
    out=extract((dest/'console.log').read_bytes())
    (dest/'excerpt.txt').write_text(out)
    status=verify_text('single',out)
    dump(dest/'case.json',dict(observed=status,serial_sha256=sha(dest/'console.log')))
    print('单盘复测通过。12 个模块和 7 个图形库加载，8 个服务样本依赖解析，双架构 ART 计算和 Binder 双向测试完成。')
    print('本次没有启动真实硬件服务。记录保存在',dest)
if __name__=='__main__':run(Path(sys.argv[1]).absolute())

