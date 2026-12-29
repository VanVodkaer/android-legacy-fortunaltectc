"""Build the independent mixed-ABI lab release without touching older releases."""
from pathlib import Path
import sys,tempfile,shutil,subprocess as sp,json
here=Path(__file__).resolve().parent
base=here.parents[1];win=base/'work/r12';labroot=base/'SM-G5309W-Lab'
src=here/'vendor_lab'
sys.path[:0]=[str(here),str(here.parent/'ctc115')]
from vendor_lab.package import build,put,sha,check
from memory_lab.archive import archive,dump,read
from render import render,manifest
def stage(d,lab):
    q=lab/'abi-dual'
    test=q/'measure01'
    e=d/'Evidence'
    s=d/'Source'
    prev=win/'Ram04'
    build(prev,q/'merged02',src,d)
    for f in (d/'Window').iterdir():
        check(sha(f)==sha(win/'Mix01/Window'/f.name),f.name)
    for f in ['verify.py','replay.py']:put(src/f,d/f)
    for f in sorted(src.iterdir()):
        if f.suffix=='.py' and f.name not in ('verify.py','replay.py'):put(f,s/'vendor_lab'/f.name)
    for f in ['archive.py','stats.py']:put(here/'memory_lab'/f,s/'memory_lab'/f)
    for f in ['abi12.py','make_android_lab.py','run_android_lab.py','virt_check.c','virt_hal.c','virt_hal.h','virt_binder_pair.c',
              'CtcRuntime.java','virt_rev11.h','qemu_console.py']:put(here/f,s/f)
    for f in ['raw_ext4.py','bootimage.py']:put(here.parent/f,s/f)
    for f in ['Apache-2.0','COPYING','LICENSES/preferred/GPL-2.0','LICENSES/exceptions/Linux-syscall-note']:
        put(prev/'Source'/f,s/f)
    for f in (q/'study01').glob('*.json'):put(f,e/'Dependencies'/f.name)
    for n,m in [('first','02'),('repeat','03')]:put(q/('merged'+m)/'composite.json',e/(n+'.json'))
    for run in (q/'proof01').iterdir():
        dest=e/('Desktop' if run.name=='Desktop' else 'Runtime/'+run.name)
        for f in run.iterdir():put(f,dest/f.name)
    put(q/'vm06/initramfs.gz',d/'TestOnly/initramfs.gz')
    for f in ['guest.json','run_android_lab.py']:put(test/'demo'/f,d/'TestOnly/Media'/f)
    for f in ['setup.json','test.delta']:put(test/f,d/'TestOnly/Media'/f)
    manifest(d)
    code="""import sys
from pathlib import Path
d=Path.cwd()
sys.path.insert(0,str(d))
import verify as v
print(v.verify_files(d))
v.integrated(d,v.source(d))
v.runtime(d)
print('PASS mixed product')
"""
    sp.run([sys.executable,'-IB','-X','utf8','-c',code],cwd=d,check=True)
def collect(d,lab,cases):
    q=lab/'abi-dual'
    t=q/'measure01'
    smoke=win/'mixSmoke01'
    e=d/'Evidence'
    for f in ['language','key1','key2','key3','key4','candidate','committed']:
        put(smoke/(f+'.png'),e/'Desktop'/(f+'.png'))
    put(smoke/'states.json',e/'Desktop/typing.json')
    for cid in cases:
        name=t/cid
        md=archive(name,t/'demo/guest.json',t/'setup.json',e/'Media'/cid,True)
        check(md['passed_media'],cid)
    dump(e/'Media/cases.json',cases)
    manifest(d)
    verify(d)
def verify(d):
    for args in [[d/'verify.py'],[d/'Window/viewer.py','--check',d/'Evidence/Desktop/maximum.png'],
                 [d/'Window/check_ui.py','--gui',*[d/('Evidence/Desktop/'+n+'.png') for n in ['initial','maximum','language','candidate','committed']]]]:
        sp.run([sys.executable,'-IB','-X','utf8',*args],cwd=d,check=True)
def finish(d):
    for f in (d/'Window').iterdir():
        check(sha(f)==sha(win/'Mix01/Window'/f.name),'window changed')
    for n in ['guest.py','guest.json','install.py','Image.gz']:
        check(sha(win/'Ram04/Window'/n)==sha(labroot/'ARM64-Lite/Window'/n),n)
    put(src/'guide.md',d/'实验报告.md')
    put(src/'source.md',d/'Source/README.md')
    with tempfile.TemporaryDirectory(dir=labroot,prefix='render-mix-') as holder:
        p=Path(holder)
        shutil.copytree(d,p,dirs_exist_ok=True)
        render((d/'实验报告.md').read_text(encoding='utf8'),p/'实验报告.html',
             '将老手机的 32 位库放入双架构系统，在电脑上验证依赖和程序入口。仅供离线实验，禁止刷机。',
             [('Android','12L / 双架构'),('驱动模块','12 / 12'),('图形库','7 / 7'),('服务依赖','8 / 8')],
             'CTC   /   REV 11   /   ARM64   +   ARMv7')
        put(p/'实验报告.html',d/'实验报告.html')
    manifest(d)
    verify(d)
    out=labroot/'Native64-Mix'
    check(not out.exists(),'已有版本')
    shutil.copytree(d,out);verify(out)
    print('Release',sha(out/'SHA256SUMS.txt'))
if __name__=='__main__':
    op=sys.argv[1];d=Path(sys.argv[2]).absolute()
    check(d.parent==win and d.name.startswith('Mix'),'staging path')
    if op=='stage':stage(d,Path(sys.argv[3]))
    elif op=='collect':collect(d,Path(sys.argv[3]),sys.argv[4:])
    elif op=='verify':verify(d)
    elif op=='finish':finish(d)
    else:raise SystemExit('stage / collect / verify / finish')

