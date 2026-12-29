"""Local WSL virtual tests only. No attached devices, accounts, network or Android tools on the host."""
from pathlib import Path
import os,sys,tempfile,shutil,subprocess as sp,importlib.util,argparse
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(here/'Source')]
from verify import verify_files,check,sha,read
from memory_lab.archive import archive,put
from run_android_lab import materialize
def replay(profile,out,prepare=False,multi=False):
    check(os.name=='posix' and os.getuid()!=0,'仅供本机 WSL 普通用户运行')
    lab=Path.home()/'g5309w/lab'
    sd=lab/'sysroot'
    check((sd/'usr/bin/qemu-system-aarch64').is_file(),'缺少本机 WSL 实验环境')
    check(out.parent.is_dir() and not out.exists() and not out.is_symlink() and out.resolve().is_relative_to(Path.home().resolve())
          and not (set(str(out))&set(' ,\n')),'请在 Linux 主目录中指定新的输出目录，路径中不能有空格、逗号或换行符')
    check(shutil.disk_usage(out.parent).free>6*2**30,'请给 WSL 留出 6 GiB 可用空间')
    verify_files(here)
    installer=here.parent/'ARM64-View/install.py'
    check(sha(installer)=='9019ea6bc8e3dd8733ca45bde0be0798dff512dffcd25357383bba47f9b8a575','请保留相邻的 ARM64-View')
    os.environ.update(LAB=str(lab),QEMU_SHARE_DIR=str(sd/'usr/share/qemu'),PATH=str(sd/'usr/bin')+':/usr/bin:/bin:/usr/sbin:/sbin',
                      LD_LIBRARY_PATH=str(sd/'usr/lib/x86_64-linux-gnu'))
    spec=importlib.util.spec_from_file_location('ctc_view',installer)
    loader=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loader)
    base=loader.ensure()
    in_dir=here/'TestOnly'/profile
    desc=read(in_dir/'delta.json')
    g=read(in_dir/'guest.json')
    check(g['source']=='a53' and g['arch']=='arm64' and g['sdk']==32,'仅供虚拟系统使用')
    check(sha(base/'system.ext4')==desc['source'] and sha(in_dir/'system.delta')==desc['patch'] and
          desc['system']==g['guest_system']==g['sha256']['system.ext4'],'对照磁盘损坏')
    out.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=out) as holder:
        machine=Path(holder)
        materialize(base/'system.ext4',in_dir/'system.delta',machine/'system.ext4',desc['system'])
        put(in_dir/'guest.json',machine/'guest.json')
        for n,h in g['sha256'].items():
            if n=='system.ext4':continue
            check(n in ('first.gz','monitor_init.py','run_android_lab.py','Image.gz','Audio.apk'),'虚拟机镜像有误')
            put((base if n=='first.gz' else here/'TestOnly/shared')/n,machine/n)
            check(sha(machine/n)==h,n)
        args=[sys.executable,'-IBu',machine/'run_android_lab.py',out/'run','--limit','3200']
        if prepare:args+=['--prepare-only']
        if multi:args+=['--multi']
        sp.run(args,check=True)
        if prepare:
            print('已重建并检查只读实验盘',profile,desc['system'])
            return
        stats=archive(out/'run',machine/'guest.json',in_dir/'setup.json',out/'proof',profile=='on')
        print('本轮双位宽音视频通过。以下指标单位为 KiB，统计时点见 proof/memory.txt。')
        print('末次可用',stats['available_kib'],'压缩池',stats['pool'],'分配警告',stats['page_warnings'])
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile',choices=['off','on'])
    parser.add_argument('out',type=Path)
    parser.add_argument('--prepare-only',action='store_true',help='只重建和校验虚拟盘')
    parser.add_argument('--multi',action='store_true',help='采用宿主机墙钟，后台负载可能令虚拟服务超时')
    p=parser.parse_args()
    replay(p.profile,p.out.absolute(),p.prepare_only,p.multi)

