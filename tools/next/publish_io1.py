"""Collect IO1 kernel, tests and no-device checks from the Linux lab."""
from pathlib import Path
import sys,shutil,subprocess as sp,json,hashlib,os
here=Path(__file__).resolve().parent
base=here.parents[1]
src=here/'abi_rev11'
sys.path.insert(0,str(here.parent/'ctc115'))
from render import render,sha,check,manifest
name='Native64-IO1'
def prepare(wsl,d):
    d.mkdir()
    def put(f,n):
        t=d/n
        t.parent.mkdir(exist_ok=True,parents=True)
        check(not t.exists(),n)
        shutil.copyfile(f,t)
        check(sha(f)==sha(t),n)
    for n in ('check_release.py','abi.py','media.py','peripheral.py','board.py','isp.c','mdp.c','transport.py','transport.c','stub.c','io_revision.py'):
        put(src/n,n if n=='check_release.py' else 'Source/'+n)
    put(src/'io_source.md','Source/README.md')
    for item in ['io1.patch','io1.sha256','edits.json']:
        put(wsl/'io01/recipe'/item,'Source/'+item)
    put(wsl/'publish01/Kernel/COPYING','Source/COPYING')
    put(wsl/'io01/build/out/arch/arm64/boot/Image.gz','BoardOnly/Rev11-IO1-kernel.gz')
    (d/'BoardOnly/说明.txt').write_text('实验内核，无法直接开机。没有启动镜像头、初始化文件或配套设备树。禁止刷机。\n',encoding='utf8')
    for a,b,n in [('dev03','dev06','original'),('dev04','dev05','io1')]:
        check(sha(wsl/a/'report.json')==sha(wsl/b/'report.json'),a)
        put(wsl/a/'report.json','Evidence/'+n+'.json')
    for f in ['board.json','abi.json','isp32.vector','isp64.vector','mdp32.vector','mdp64.vector']:
        check(sha(wsl/'regio01'/f)==sha(wsl/'regio02'/f),f)
        put(wsl/'regio01'/f,'Evidence/'+f)
    for r,n in [('wire06','original'),('wire05','io1')]:
        put(wsl/r/'vectors.json','Evidence/'+n+'-vectors.json')
        for f in (wsl/r).glob('*.vector'):
            if n=='io1':check(sha(f)==sha(wsl/'wire07'/f.name),f)
            put(f,'Evidence/'+n+'/'+f.name)
    check(sha(wsl/'wire05/vectors.json')==sha(wsl/'wire07/vectors.json'),'repeat')
    summary={}
    for k,n in [('first','io01'),('second','io02')]:
        log=(wsl/(n+'.log')).read_text(errors='replace')
        check(log.endswith('IO1 finished. Laboratory build only. No mobile device connection.\n'),n)
        got={line.split()[-1].split('/')[-1]:line.split()[0] for line in log.splitlines() if len(line.split())==2 and len(line.split()[0])==64}
        got['warning_count']=log.count('warning:')
        check(got['warning_count']==5 and got['Image.gz']==sha(d/'BoardOnly/Rev11-IO1-kernel.gz') and got['.config']=='d7268b8d92462a92bfc501d4a469d141dd1d7acd105845d21d91dce86cfe9829',n)
        summary[k]=got
        (d/('Evidence/'+k+'.txt')).write_text('\n'.join([line for line in log.splitlines() if 'warning:' in line or line.startswith(('Source verified','Profile verified'))]+log.splitlines()[-10:])+'\n',encoding='utf8')
    summary['kernel']='3.10.28-ctc64-rev11-io1'
    summary['compiler']='Android GCC 4.9, two independent roots'
    summary['input_manifest']=sha(wsl/'publish01/Kernel/inputs.sha256')
    summary['board_runtime']=False
    (d/'Evidence/build.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
    put(src/'io_doc.md','实验报告.md')
    md=(src/'io_doc.md').read_text(encoding='utf8')
    (d/'SHA256SUMS.txt').touch()
    render(md,d/'实验报告.html','独立编译与数据转换验证。仅在电脑运行，手机系统未变。',[('驱动接口','1,055 / 1,055'),('数据转换','1,280 / 1,280'),('相机和显示回归','126 / 126'),('实板 ARM64 引导','尚未验证')],'SM-G5309W   /   ARM64   /   IO1')
    manifest(d)
    sp.run([sys.executable,'-IB','-X','utf8','check_release.py'],cwd=d,check=True)
    print(sha(d/'SHA256SUMS.txt'))
if __name__=='__main__':
    if sys.argv[1]=='publish':
        out=base/'SM-G5309W-Lab'/name
        check(not out.exists(),'existing release')
        source=Path(sys.argv[2])
        sp.run([sys.executable,'-IB','-X','utf8','check_release.py'],cwd=source,check=True)
        shutil.copytree(source,out)
        sp.run([sys.executable,'-IB','-X','utf8','check_release.py'],cwd=out,check=True)
    else:prepare(*map(Path,sys.argv[1:3]))
