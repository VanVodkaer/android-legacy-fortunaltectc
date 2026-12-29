"""Publish reviewed source, paired virtual-only results and the desktop runtime."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from stage_windows import *
import re
top=here.parents[2]
home=top/'SM-G5309W-Lab'
c=home/'Android13-A53'
checker=b'@echo off\r\nsetlocal\r\ncd /d "%~dp0"\r\nchcp 65001 >nul\r\npython -IB -X utf8 verify_lab.py\r\npause\r\n'
def copy(p,f):
    check(p.is_file() and not p.is_symlink() and (f.is_relative_to(home) or f.is_relative_to(release)),'source or destination')
    f.parent.mkdir(parents=True,exist_ok=True)
    check(f.resolve()==f,'destination link')
    if f.exists():check(sha(f)==sha(p),'source drift '+str(p));return
    with p.open('rb') as src,f.open('xb') as dest:shutil.copyfileobj(src,dest,1024**2)
    check(sha(f)==sha(p),'readback '+str(p))
def manifest(folder):
    target=folder/'SHA256SUMS.txt'
    allfiles=sorted(p for p in folder.rglob('*') if p.is_file() and p!=target)
    check(all(p.resolve()==p and '__pycache__' not in p.parts for p in allfiles),'manifest')
    data=''.join(sha(p)+'  '+p.relative_to(folder).as_posix()+'\n' for p in allfiles)
    write(target,data.encode())
    print('Verified',folder.name,len(allfiles),sum(p.stat().st_size for p in allfiles),sha(target),flush=True)
def both(d):
    copy(here/'verify_lab.py',d/'verify_lab.py')
    write(d/'check.cmd',checker)
def publish_d():
    check((release/'Window/manifest.json').is_file(),'stage_windows.py release')
    for p in [release/'launch.cmd',*(release/'Window').glob('*')]:
        check(sha(p)==sha(lab/'window-smoke01'/p.relative_to(release)),'different from tested copy')
    both(release)
    s=release/'Source'
    tgz='android13-5.15-e6654bf2f6c2c3c7b6af8897baa2a86991d3b5ac.tar.gz'
    check(sha(lab/tgz)=='78385e6df3387955dacdea8f4f88523b43398b66ecadd0600f587565a14d51e0','ACK')
    copy(lab/tgz,s/tgz)
    for k in ('COPYING','LICENSES/preferred/GPL-2.0','LICENSES/exceptions/Linux-syscall-note'):
        copy(wsl/'k515/ack'/k,s/k)
    for k in ('kernel.sh','virt_gpu_pm.py','checkmatrix.py'):
        copy(here/k,s/k)
    for k in ('.config','virtgpu-s2idle.patch','requirements.json'):
        copy(wsl/'k515/out04'/k,s/('kernel.config' if k=='.config' else k))
    for k in ('sepolicy13.tar.gz','matrix-7.xml'):copy(lab/k,s/k)
    write(release/'先读我.txt',('Android 13 · Cortex-A53 双架构桌面实验\r\n\r\n'
        '限这台 Windows 电脑使用。保留 Ubuntu 中现有的 QEMU 环境。双击 launch.cmd 后选内存并开始，推荐 1.5 GiB。\r\n'
        '首次启动大约 4 至 6 分钟。虚拟共享存储可能超时一次，程序会等系统自动重试。每次启动都是新的空白数据盘。\r\n'
        '可用鼠标拖动，Esc 返回，F2 控制虚拟电源。关闭后临时数据不保留。没有真实设备透传、网卡或扬声器。\r\n'
        '不要将 Images 里的文件刷进手机。check.cmd 会核对本地文件。中文实验记录位于工作区 SM-G5309W-Lab 下的 Android13-A53 目录。\r\n'
        '公开内核源码及配置在 Source，编译时使用 Android clang r416183b1。源码存档采用 Apache 与 Linux 自身许可，请参见各文件的头部和许可说明。\r\n').encode('utf-8-sig'))
    manifest(release)
def publish_c(dest):
    check(not dest.exists() and dest.parent==home and dest.name.startswith('.android13-review-'),'review folder')
    dest.mkdir()
    both(dest)
    window(dest)
    for k in ('report01.json','smoke-normal01/result.json','smoke-cancel01/result.json','surface-test02/results.json','trial27/fields.json',
              'generic04/audit.json','vendor26/composer.json'):
        name={'report01.json':'results.json','smoke-normal01/result.json':'desktop.json','smoke-cancel01/result.json':'cancel.json',
              'surface-test02/results.json':'surface.json','generic04/audit.json':'policy.json'}.get(k,Path(k).name)
        copy(lab/k,dest/'Data'/name)
    copy(wsl/'composer13/reference01.json',dest/'Data/rgba.json')
    copy(wsl/'k515/out04/requirements.json',dest/'Data/requirements.json')
    copy(release/'SHA256SUMS.txt',dest/'Data/Runtime-SHA256.txt')
    for n in (1002,1015,1018,1021,1026,1030,1033,1037,1047,1053,1055,1058,1060,1061):
        copy(lab/'trial27'/('screen%d.png'%n),dest/'Screens'/('%d.png'%n))
    copy(lab/'smoke-normal01/frame-103.png',dest/'Screens/windows.png')
    for directory in (here,here/'composer'):
        for f in directory.iterdir():
            if not f.is_file() or f.suffix not in ('.py','.sh','.c','.cpp','.h','.java'):continue
            if f.stem in ('release','verify_lab','stage_windows'):continue
            copy(f,dest/'Source/series13'/f.relative_to(here))
    for f in ('guest_labels/genfs_contexts','key_labels/genfs_contexts','window/media_cache.py'):
        copy(here/f,dest/'Source/series13'/f)
    copy(here.parent/'virt_buffers.py',dest/'Source/virt_buffers.py')
    for f in ('Apache-2.0','COPYING','LICENSES/preferred/GPL-2.0','LICENSES/exceptions/Linux-syscall-note'):
        copy(home/'Native64-12L/Source'/f,dest/'Source'/f)
    for f in ('kernel.config','virtgpu-s2idle.patch'):copy(release/'Source'/f,dest/'Source'/f)
    for f in ['实验报告.html','技术记录.md']:copy(here/f,dest/f)
    check(not any(p.suffix in ('.zip','.apk','.bin','.ext4','.img','.exe') for p in dest.rglob('*')),'no device artifacts')
    for f in list((dest/'Data').glob('*.json'))+list((dest/'Source').rglob('*.py')):
        check(not re.search(rb'(?i)(/mnt/c/users/|[a-z]:[\\/]users[\\/]|/home/[^/]+/|-----BEGIN [^\n]*PRIVATE KEY)',f.read_bytes()),'paths '+f.name)
    manifest(dest)
def run():
    if sys.argv[1:] == ['runtime']:
        publish_d()
        return
    cmd,n=sys.argv[1:]
    check(re.fullmatch('[0-9]{2}',n),'id')
    draft=home/('.android13-review-'+n)
    if cmd=='stage':publish_c(draft)
    elif cmd=='publish':
        check(not c.exists() and not c.is_symlink() and draft.resolve()==draft,'new edition')
        subprocess.run([sys.executable,'-IB','-X','utf8',draft/'verify_lab.py'],check=True)
        draft.rename(c)
        print(c)
    else:raise ValueError(cmd)
if __name__=='__main__':run()

