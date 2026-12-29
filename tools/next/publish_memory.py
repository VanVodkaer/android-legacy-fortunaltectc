"""Bundle verified VM-only images, diagnostics and source. No access to a connected device."""
from pathlib import Path
import sys,json,hashlib,shutil,tempfile,subprocess as sp
here=Path(__file__).resolve().parent
base=here.parents[1]
sys.path[:0]=[str(here),str(here.parent/'ctc115')]
from render import render,manifest
from memory_lab.archive import archive,put,read,sha,check,dump
from memory_lab.package import build
src=here/'memory_lab'
root=base/'SM-G5309W-Lab'
windows=base/'work/r12'
def stage(d,lab):
    m=lab/'display64/memory01'
    e=d/'Evidence'
    s=d/'Source'
    build(root/'Media-Compat',m/'ui02',m/'view-02',d)
    for f in (d/'Window').iterdir():
        check(sha(f)==sha(windows/'Ram02/Window'/f.name),f.name)
        if f.name!='viewer.py':check(sha(f)==sha(windows/'Ram01/Window'/f.name),f.name)
    for f in (m/'disks01').rglob('*'):
        if f.is_file():put(f,d/'TestOnly'/f.relative_to(m/'disks01'))
    for f in ('verify.py','replay.py'):put(src/f,d/f)
    for f in src.iterdir():
        if f.suffix in ['.py','.sh'] and f.name not in ('verify.py','replay.py'):put(f,s/'memory_lab'/f.name)
    for f in ['make_android_lab.py','run_android_lab.py']:put(here/f,s/f)
    for f in ['bootimage.py','raw_ext4.py']:put(here.parent/f,s/f)
    for f in (lab/'guest64a/recipe').iterdir():
        if f.is_file():put(f,s/'recipe'/f.name)
    for f in ('COPYING','LICENSES/preferred/GPL-2.0','LICENSES/exceptions/Linux-syscall-note'):
        put(lab/'guest64a/tree'/f,s/f)
    put(root/'Media-Compat/Source/Apache-2.0',s/'Apache-2.0')
    for mode,before in [('view',lab/'display64/out02/.config'),('test',lab/'guest64a/recipe/config')]:
        dest=e/'Kernel'/mode
        put(before,s/'baseline'/(mode+'.config'))
        p,q=[m/(mode+'-'+n) for n in ('01','02')]
        for f in ['.config','hashes.txt','delta.json','arch/arm64/boot/Image.gz','arch/arm64/boot/Image']:
            check(sha(p/f)==sha(q/f),f)
        put(p/'hashes.txt',dest/'first.txt')
        put(q/'hashes.txt',dest/'repeat.txt')
        put(p/'delta.json',dest/'delta.json')
        put(p/'.config',dest/'final.config')
    for i,t in [('01','first'),('02','repeat')]:put(m/('ui'+i)/'upgrade.json',e/'Desktop'/(t+'.json'))
    manifest(d)
    print('Verified source and VM package',d)
def inputs(d,lab,modes):
    m=lab/'display64/memory01'
    e=d/'Evidence'
    table={}
    for key,name,n in [('previous','base01','01'),('disabled','off01','01'),('legacy','lz01','01'),
                      ('untyped','lz02','01'),('stress','lz03','01'),('on1','lz03','02'),('off1','off01','02')]:
        enabled=name=='lz03'
        f=m/name
        rec=archive(f/('run'+n),f/'demo/guest.json',f/'setup.json',e/'Trials'/key,enabled,name=='base01',key=='stress')
        table[key]=dict(enabled=enabled,expect_failure=key=='stress',timing=rec['time_mode'])
    for mode in modes:
        p=m/mode
        key,order=mode.split('-')[:2]
        check(key in ['on','off'] and order.isdigit() and key+order not in table,'replay name')
        target=e/'Trials'/(key+order)
        parent=d/'TestOnly'/key
        rec=archive(p/'run',parent/'guest.json',parent/'setup.json',target,key=='on')
        check(rec==read(p/'proof/metrics.json'),'evidence')
        table[key+order]=dict(enabled=key=='on',expect_failure=False,timing=rec['time_mode'])
    dump(e/'trials.json',table)
    for n,k,items in [('01','typing',['language','key1','key2','key3','key4','candidate','committed']),('02','calculator',['initial','maximum'])]:
        f=windows/('ramSmoke'+n)
        put(f/'states.json',e/'Desktop'/(k+'.json'))
        for name in items:put(f/(name+'.png'),e/'Desktop'/(name+'.png'))
    manifest(d)
    verify(d)
def invoke(p,*args,cwd=None):
    sp.run([sys.executable,'-IB','-X','utf8',p,*args],cwd=cwd or p.parent,check=True)
def verify(d):
    invoke(d/'verify.py')
    invoke(d/'Source/memory_lab/window_status.py',d)
    for cmd in [['viewer.py','--check','maximum.png'],['check_ui.py','--gui','initial.png','maximum.png','candidate.png','committed.png']]:
        invoke(d/'Window'/cmd[0],cmd[1],*[d/'Evidence/Desktop'/n for n in cmd[2:]])
def finish(d,lab):
    put(lab/'display64/memory01/clean01/rebuilt.json',d/'Evidence/Kernel/rebuilt.json')
    check(sha(d/'Source/memory_lab/rebuild.py')==sha(src/'rebuild.py'),'source rebuild checks')
    shutil.copyfile(src/'verify.py',d/'verify.py')
    put(src/'guide.md',d/'实验报告.md')
    put(src/'build.md',d/'Source/README.md')
    md=(d/'实验报告.md').read_text(encoding='utf8')
    with tempfile.TemporaryDirectory(dir=root,prefix='render-ram-') as temp:
        p=Path(temp)
        shutil.copytree(d,p,dirs_exist_ok=True)
        render(md,p/'实验报告.html','在电脑上验证压缩内存、双位宽应用和小企鹅。真机继续使用 Android 11 HW1。',
            [('Android','12L / API 32'),('虚拟物理内存','1 GiB'),('zRAM 上限','384 MiB'),('写回磁盘','关闭')],
            'SM-G5309W   /   ARM64   /   MEMORY')
        put(p/'实验报告.html',d/'实验报告.html')
    manifest(d)
    verify(d)
    out=root/'ARM64-Lite'
    check(not out.exists(),'已有正式目录')
    shutil.copytree(d,out)
    verify(out)
    print(sha(out/'SHA256SUMS.txt'))
if __name__=='__main__':
    cmd=sys.argv[1]
    d=Path(sys.argv[2]).absolute()
    check(d.parent==windows and d.name.startswith('Ram'),'暂存位置不符')
    if cmd=='stage':stage(d,Path(sys.argv[3]))
    elif cmd=='inputs':inputs(d,Path(sys.argv[3]),sys.argv[4:])
    elif cmd=='verify':verify(d)
    elif cmd=='finish':finish(d,Path(sys.argv[3]))
    else:raise SystemExit('stage / inputs / verify / finish')

