#!/usr/bin/env python3
"""Offline replay for the Core lab in this computer's existing Ubuntu environment."""
from pathlib import Path
import os,sys,shutil,gzip,importlib.util,argparse,tempfile
home=Path(__file__).resolve().parent
sys.path.insert(0,str(home))
import verify_core as v
from vendor_lab.proof import check,read,dump,sha
from bridge_lab import cases,overlay
from bridge_lab.start import launch,modes,appsums,switch_apks,mediasums,route_apks,session_apks,fixed,module_images
from settings_lab import fix
from legacy_lab import abi_probe,checks
virt=home/'VirtOnly'
old=v.ref/'VirtOnly'
def load(label,f):
    spec=importlib.util.spec_from_file_location(label,f)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
def inputs():
    prev=home.parent/'Native64-Mix'
    loader=prev/'Window/install.py'
    check(prev.resolve()==prev and loader.resolve()==loader and sha(prev/'SHA256SUMS.txt')=='eb78ba9826974974d1a8330c73a4878aa6842429fed85e5311f5ecad2739eeca' and
        sha(loader)=='92f2bb03646d94f14d8262c88d5636902089728ae18a088d44fbab97cb55e0be','相邻 R7')
    return load('r7',loader),load('r8',v.ref/'replay.py')
def hardware(t,k,d,dest,mode):
    abi_probe.base=t/'abi-dual'
    out=d.parent/'abi00'
    out.mkdir()
    shutil.copyfile(virt/('modules.gz' if mode=='modules' else 'initramfs.gz'),out/'initramfs.gz')
    label='modules' if mode=='modules' else 'both'
    proof=home/'Evidence/ABI'/label
    check(sha(out/'initramfs.gz')==read(proof/'config.json')['boot'],'探针')
    try:abi_probe.start(out,k,d)
    finally:
        for n in ('console.log','config.json','excerpt.txt'):
            f=out/n
            if f.is_file():shutil.copyfile(f,dest/n)
    raw=(dest/'console.log').read_text(encoding='utf8',errors='replace')
    from bridge_lab.abi import stats
    stats(raw,True)
    extra=[s for s in raw.splitlines() if s.startswith(('CTC_IPC ','STAT_TEST '))]
    with (dest/'excerpt.txt').open('a',encoding='utf8') as f:f.write('\n'.join(extra)+'\n')
    check(sha(dest/'excerpt.txt')==sha(proof/'excerpt.txt') and sha(dest/'config.json')==sha(proof/'config.json'),'功能对照')
    check(cases.verify_probe((dest/'excerpt.txt').read_text(encoding='utf8'),True)==extra,'探针计数')
    m=read(out/'passed.json')
    m.update(excerpt=sha(dest/'excerpt.txt'),stats=extra)
    dump(dest/'passes.json',m)
    if mode=='modules':
        (dest/'details.txt').write_text(cases.inspect(raw),encoding='utf8')
        check(sha(dest/'details.txt')==sha(proof/'details.txt'),'模块')
        print('旧版模块描述表一致。独立环境没有板型属性，上层返回 0 项，厂商枚举 2 项。没有采样。')
    print('两种位宽的 statx、Binder、ION、时钟、ART 和库依赖均与存档一致。')
def android(t,k,d,dest,mode):
    switch=mode in ('normal','middle','light')
    session=mode=='sessions'
    route=mode in ('before','route','plain','alias','sessions')
    target={'route':'apps','sessions':'alias'}.get(mode,mode)
    f=virt/('disk02' if mode=='before' else 'disk03')
    overlay.apply(t,d/'system.ext4',f,checks.ion_system,overlay.missing if mode=='before' else overlay.base)
    if switch:
        f=virt/'variants02'/mode
        overlay.apply(t,d/'system.ext4',f,overlay.base,modes[mode])
    if target in ('plain','alias'):
        f=virt/'Sensors'/target
        overlay.apply(t,d/'system.ext4',f,overlay.base,module_images[target])
    expected={**modes,**module_images}[target]
    meta=f/'trial.json'
    if mode!='before':
        meta=virt/'Settings'/(target+'.json')
        fix.update(t,d/'system.ext4',expected,read(meta),virt/'Settings/settings.gz')
        expected=fixed[target]
    shutil.copyfile(meta,d/'trial.json')
    check(sha(d/'system.ext4')==expected,'实验盘')
    for apk,h in (switch_apks if switch else session_apks if session else route_apks if route else appsums).items():
        p=virt/'Settings'/apk if session else virt/apk if route else old/'Apps'/apk
        check(sha(p)==h and p.resolve()==p,apk)
        folder=t/('abi-dual/measure01/demo' if apk in mediasums else 'app-tests/verified' if apk.startswith('Probe') else 'abi-dual/merged02')
        folder.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,folder/apk)
    result=dest/'result'
    print('开始全新 Android 12L 冷启动，最长 35 分钟。可查看 result/console.log。')
    rc=launch(d,k,result,2100,multi=True,capture=True,trial=True,apps=mode=='apps',switch=switch,route=route,session=session)
    check(rc==0,'启动或测试失败 '+str(rc))
    a,p,z=cases.report(result,mode,repaired=mode!='before')
    dump(result/'observations.json',a)
    dump(result/'processes.json',p)
    if switch:
        dump(result/'visits.json',z)
        print('原进程保留',z['kept'],'/ 12。安装后计数',cases.score.after(cases.score.samples(result)))
    if route:
        dump(result/'routes.json',z)
        if 'sensors' in z:print('传感器描述项，上层',z['sensors']['wrapper'],'个，厂商层',z['sensors']['vendor'],'个。')
        if session:print('两种位宽分别通过 32 轮读游标和迁移交错测试。')
        print('负对照成功复现，只剩 0 档。' if mode=='before' else '32 位和 64 位的四类音量曲线与两条静音音轨通过。')
    print('来宾测试完成。',mode)
def run(mode,dest,ram):
    check(os.name=='posix' and os.getuid()!=0,'请使用本机普通 WSL 用户')
    check(dest.resolve()==dest and not dest.exists() and not dest.is_symlink() and dest.parent.is_dir() and
          dest.is_relative_to(Path.home().resolve()) and not set(str(dest))&set(' ,\r\n'),'输出目录必须是用户主目录下不存在的新路径')
    print('正在核对离线记录。不会连接手机。')
    v.files();v.kernels();v.probes();v.images()
    r7,r8=inputs()
    sdk=r7.lab/'sysroot'
    check((sdk/'usr/bin/qemu-system-aarch64').is_file(),'本机实验环境')
    origin=r7.ensure()
    scratch=Path('/dev/shm') if ram else dest.parent
    check(scratch.is_dir() and scratch.resolve()==scratch and shutil.disk_usage(scratch).free>=2*1024**3,'工作区至少需要 2 GiB 空余')
    dest.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=scratch) as td:
        t=Path(td)
        os.environ.update(LAB=str(t),LHOST=str(sdk),LD_LIBRARY_PATH=str(sdk/'usr/lib/x86_64-linux-gnu'),
            PATH=str(sdk/'usr/bin')+':/usr/bin:/bin:/usr/sbin:/sbin',LC_ALL='C.UTF-8')
        k=t/'kernel'
        img=k/'arch/arm64/boot/Image'
        img.parent.mkdir(parents=True)
        img.write_bytes(gzip.decompress((virt/'kernel.gz').read_bytes()))
        shutil.copyfile(home/'Kernel/ion.config',k/'.config')
        check(sha(img)==overlay.ipc_kernel and sha(k/'.config')==checks.ion_config,'虚拟机专用内核')
        d=t/'abi-dual/older/trial03'
        d.mkdir(parents=True)
        prior=r7.restore(origin,t/'previous')
        r8.reconstruct(t,prior/'system.ext4',d/'system.ext4',old/'patch.delta',old/'trial.json')
        for source in (prior/'first.gz',old/'trial.json'):shutil.copyfile(source,d/source.name)
        check(sha(d/'system.ext4')==checks.ion_system and sha(d/'first.gz')==checks.boot,'标准盘')
        print('复建完成。4 核虚拟 A53，1 GiB 内存，系统盘只读，无网卡或 USB。')
        if mode in ('abi','modules'):hardware(t,k,d,dest,mode)
        else:android(t,k,d,dest,mode)
    print('结果目录',dest)
if __name__=='__main__':
    p=argparse.ArgumentParser(description='只在本机 WSL 离线运行固定实验')
    p.add_argument('--mode',choices=['abi','modules','plain','alias','sessions',*modes],default='abi')
    p.add_argument('--ram-work',action='store_true',help='在 /dev/shm 建临时盘，建议保留 4 GiB 可用内存')
    p.add_argument('destination',type=Path,nargs='?')
    a=p.parse_args()
    d=(a.destination or Path.home()/('ctc-core-'+a.mode+'-'+os.urandom(4).hex())).expanduser().absolute()
    run(a.mode,d,a.ram_work)

