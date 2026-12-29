#!/usr/bin/env python3
"""Offline, fixed Android experiment. Use only inside this computer's Ubuntu WSL environment."""
import os,sys,tempfile,subprocess as sp,hashlib,struct,shutil,gzip,importlib.util,argparse
from pathlib import Path
home=Path(__file__).resolve().parent
sys.path[:0]=[str(home),str(home/'Source')]
from verify import verify_files
from vendor_lab.proof import check,sha,read,dump
from legacy_lab import checks
from legacy_lab.start import launch,appsums,mediasums,switch_images,switch_apks
def reconstruct(temp,original,out,patch,record):
    meta=read(record)
    check(not out.is_symlink() and not out.exists() and not original.is_symlink() and original.is_file(),'工作盘')
    check(meta['patch']==sha(patch) and sha(original)==meta.get('direct_parent',meta['parent']),'输入盘哈希')
    size=1468006400
    check(original.stat().st_size==size,'盘大小')
    # Only the private, newly reconstructed R7 copy (or its direct child) may
    # be changed. Keep disk usage bounded to a single 1400 MiB image.
    check(temp.resolve()==temp and original in (temp/'previous/system.ext4',
          temp/'abi-dual/older/trial03/system.ext4',temp/'abi-dual/older/trial05/system.ext4',
          temp/'abi-dual/older/trial09/system.ext4') and original.resolve()==original and
          out.resolve()==out and out.parent.is_relative_to(temp) and original.stat().st_nlink==1,'临时盘范围')
    original.rename(out)
    with patch.open('rb') as p,out.open('r+b') as b:
        check(p.read(8)==b'CTCVM001','增量格式')
        for _ in range(meta['blocks']):
            off=struct.unpack('<I',p.read(4))[0]*4096
            check(b.tell()<=off<size,'区块顺序')
            b.seek(off)
            r=p.read(4096)
            check(len(r)==4096,'增量读取')
            b.write(r)
        check(not p.read(1),'增量长度')
    check(sha(out)==meta['system'],'系统盘校验')
    sp.run(['e2fsck','-fn',out],stdout=sp.DEVNULL,stderr=sp.PIPE,check=True)
def run(dest,mode,ram_work=False):
    tuned=mode in ('cache-apps','cache-media','cache-switch')
    mode=mode.removeprefix('cache-')
    variant=None
    check(os.name=='posix' and os.getuid()!=0,'请以普通用户在本机 Ubuntu WSL 中运行')
    check(not dest.exists() and not dest.is_symlink() and dest.parent.is_dir() and dest.resolve()==dest
          and dest.is_relative_to(Path.home().resolve()) and not set(str(dest))&set(' ,\r\n'),'请使用 WSL 主目录下不存在的新目录，路径不含空格、逗号或换行')
    verify_files(home)
    prev=home.parent/'Native64-Mix'
    loader=prev/'Window/install.py'
    check(sha(prev/'SHA256SUMS.txt')=='eb78ba9826974974d1a8330c73a4878aa6842429fed85e5311f5ecad2739eeca'
          and not loader.is_symlink() and sha(loader)=='92f2bb03646d94f14d8262c88d5636902089728ae18a088d44fbab97cb55e0be','相邻 R7')
    spec=importlib.util.spec_from_file_location('r7',loader)
    r7=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(r7)
    sdk=r7.lab/'sysroot'
    check((sdk/'usr/bin/qemu-system-aarch64').is_file(),'本机实验环境')
    check(shutil.disk_usage(dest.parent).free>=4*1024**3,'至少 4 GiB 可用空间')
    v=home/'VirtOnly'
    print('正在核验归档和上一版 12L 虚拟盘。')
    original=r7.ensure()
    dest.mkdir(mode=0o700)
    scratch=Path('/dev/shm') if ram_work else dest
    if ram_work:
        check(scratch.is_dir() and scratch.resolve()==scratch and shutil.disk_usage(scratch).free>2*1024**3,
              '内存临时目录至少需要 2 GiB 空余')
    with tempfile.TemporaryDirectory(dir=scratch) as req:
        temp=Path(req)
        k=temp/'kernel'
        img=k/'arch/arm64/boot/Image'
        img.parent.mkdir(parents=True)
        img.write_bytes(gzip.decompress((v/'ion-kernel.gz').read_bytes()))
        shutil.copyfile(home/'Kernel/ion.config',k/'.config')
        check(sha(img)==checks.ion_kernel and sha(k/'.config')==checks.ion_config,'虚拟机内核')
        os.environ.update(LAB=str(temp),LHOST=str(sdk),LD_LIBRARY_PATH=str(sdk/'usr/lib/x86_64-linux-gnu'),
            PATH=str(sdk/'usr/bin')+':/usr/bin:/bin:/usr/sbin:/sbin',LC_ALL='C.UTF-8')
        o=temp/'abi-dual/older'
        stock=o/'trial03'
        stock.mkdir(parents=True)
        old=r7.restore(original,temp/'previous')
        reconstruct(temp,old/'system.ext4',stock/'system.ext4',v/'patch.delta',v/'trial.json')
        shutil.copyfile(old/'first.gz',stock/'first.gz')
        shutil.copyfile(v/'trial.json',stock/'trial.json')
        check(sha(stock/'system.ext4')==checks.ion_system and sha(stock/'first.gz')==checks.boot,'Android 12L 标准实验盘')
        if mode=='media':
            measured=o/'trial05'
            measured.mkdir()
            reconstruct(temp,stock/'system.ext4',measured/'system.ext4',v/'media.delta',v/'media.json')
            shutil.copyfile(stock/'first.gz',measured/'first.gz')
            shutil.copyfile(v/'media.json',measured/'trial.json')
            stock=measured
        if tuned:
            alt=o/('trial10' if mode=='media' else 'trial09')
            alt.mkdir()
            tag='cache-'+('media' if mode=='media' else 'apps')
            variant=checks.cache_media if mode=='media' else checks.cache_system
            reconstruct(temp,stock/'system.ext4',alt/'system.ext4',v/(tag+'.delta'),v/(tag+'.json'))
            shutil.copyfile(stock/'first.gz',alt/'first.gz')
            shutil.copyfile(v/(tag+'.json'),alt/'trial.json')
            check(sha(alt/'system.ext4')==variant,'缓存对照盘')
            stock=alt
        if mode=='switch':
            alt=o/('trial12' if tuned else 'trial11')
            alt.mkdir()
            tag='cache-switch' if tuned else 'switch'
            variant=switch_images[int(tuned)]
            reconstruct(temp,stock/'system.ext4',alt/'system.ext4',v/(tag+'.delta'),v/(tag+'.json'))
            shutil.copyfile(stock/'first.gz',alt/'first.gz')
            shutil.copyfile(v/(tag+'.json'),alt/'trial.json')
            check(sha(alt/'system.ext4')==variant,'应用切换盘')
            stock=alt
        print('系统盘复建与只读文件系统检查通过。虚拟机使用 4 核、1 GiB 内存，不接入网络或 USB。')
        if mode=='abi':
            from legacy_lab import abi_probe
            abi_probe.base=temp/'abi-dual'
            res=o/'abi00'
            res.mkdir()
            shutil.copyfile(v/'initramfs.gz',res/'initramfs.gz')
            check(sha(res/'initramfs.gz')=='0062002cfc3799a9810e7ccd62d3f487a77661b1c7663bcd1db192136ca3b033','探针')
            try:abi_probe.start(res,k,stock)
            finally:
                for f in res.iterdir():
                    if f.name in ('console.log','config.json','excerpt.txt','passed.json'):shutil.copyfile(f,dest/f.name)
            check(sha(dest/'excerpt.txt')==sha(home/'Evidence/ABI/ion/excerpt.txt'),'重放结果')
            print('通过。两种位宽的共享内存、时钟、Binder、ART 和依赖检查与存档一致。')
        else:
            for apk,h in (switch_apks if mode=='switch' else appsums if mode=='apps' else mediasums if mode=='media' else {}).items():
                f=v/'Apps'/apk
                check(sha(f)==h and not f.is_symlink(),apk)
                folder=temp/('abi-dual/measure01/demo' if apk in mediasums else
                             'app-tests/verified' if apk.startswith('Probe') else 'abi-dual/merged02')
                folder.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(f,folder/apk)
            print('开始全新冷启动，单次上限 35 分钟。可在输出目录内阅读 console.log。')
            report=dest/'result'
            rc=launch(stock,k,report,2100,multi=True,capture=True,trial=True,apps=mode=='apps',media=mode=='media',switch=mode=='switch')
            check(rc==0,'启动或探针返回 '+str(rc))
            observations=checks.verify_boot(report,mode,ion=True,variant=variant)
            dump(report/'observations.json',observations)
            dump(report/'processes.json',checks.process_counts(report/'console.log'))
            if mode=='switch':
                s=checks.switch_stats(report)
                dump(report/'visits.json',s)
                print('切回应用时仍沿用原进程的次数',s['kept'],'/ 12')
            print('本次独立复测通过。',mode)
    print('可查看记录',dest)
if __name__=='__main__':
    p=argparse.ArgumentParser(description='SM-G5309W 工程验证，只运行电脑端固定虚拟实验。')
    p.add_argument('--mode',choices=['abi','android','apps','media','cache-apps','cache-media','switch','cache-switch'],default='abi')
    p.add_argument('destination',type=Path,nargs='?')
    p.add_argument('--ram-work',action='store_true',help='将临时系统盘放入 WSL /dev/shm，建议留 4 GiB 可用内存')
    args=p.parse_args()
    target=(args.destination or Path.home()/('ctc-12L-'+args.mode+'-'+os.urandom(4).hex())).expanduser().absolute()
    run(target,args.mode,args.ram_work)

