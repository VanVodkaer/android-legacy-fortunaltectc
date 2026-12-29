"""Store the Rev11 board build separately from the tested phone packages."""
from pathlib import Path
import sys,shutil,json,subprocess as sp
here=Path(__file__).resolve().parent
base=here.parents[1]
src=here/'slot_lab'
sys.path.insert(0,str(here.parent/'ctc115'))
from render import render,manifest,sha,check
def verify(d):
    sp.run([sys.executable,'-IB','-X','utf8','check_io2.py'],cwd=d,check=True)
    print(sha(d/'SHA256SUMS.txt'))
def stage(lab,d):
    d.mkdir()
    first=lab/'native64/slot01'
    second=lab/'native64/slot02'
    old=base/'SM-G5309W-Lab/Native64-Rev11/Kernel'
    def put(f,n):
        p=d/n
        check(not p.exists() and not f.is_symlink(),str(f))
        p.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(f,p)
        check(sha(f)==sha(p),n)
    def both(f,t):
        check(sha(first/f)==sha(second/f),str(f))
        put(first/f,t)
    put(src/'check_io2.py','check_io2.py')
    for n in ['run_cases.py','ctc_slot.c','slot_kernel.py','slot_cases.c']:put(src/n,'Source/slot_lab/'+n)
    put(src/'profile.py','Source/slot_lab/read_profile.py')
    put(src/'rebuild.md','Source/README.md')
    for n in ['abi.py','board.py','isp.c','mdp.c','media.py','peripheral.py','stub.c','transport.c','transport.py']:
        put(here/'abi_rev11'/n,'Source/abi_rev11/'+n)
    for n in ['compile.sh','edits.json','io1.patch']:
        put(lab/'native64/io02/recipe'/n,'Source/IO1/'+n)
    put(old/'COPYING','Source/COPYING')
    both('build.json','Source/slot_lab/reference.json')
    both('build/out/arch/arm64/boot/Image.gz','BoardOnly/Rev11-IO2-kernel.gz')
    (d/'BoardOnly/说明.txt').write_text('仅限离线核对。没有引导头、配套初始化文件或设备树，不得刷入手机。\n',encoding='utf8')
    for slot,label in [(first,'first'),(second,'second')]:
        put(slot/'build.json','Evidence/'+label+'.json')
        log=slot.with_suffix('.log').read_text(encoding='utf8',errors='replace')
        check(log.count('warning:')==5 and 'PASS board-only IO2 ' in log,label)
        summary=[r for r in log.splitlines() if 'warning:' in r or r.startswith(('DT slot code','Source verified','Profile verified'))]
        (d/('Evidence/'+label+'.txt')).write_text('\n'.join(summary+log.splitlines()[-9:])+'\n',encoding='utf8')
    both('build/out/.config','Evidence/io2.config')
    put(lab.parent/'build/r115/primary05/out/.config','Evidence/arm.config')
    put(base/'work/compat/ctc-rev11.dtb','Evidence/ctc-rev11.dtb')
    put(base/'work/r12/slot-live01.json','Evidence/profile.json')
    for n in ('arm.txt','aarch64.txt','cases.json'):both('cases01/'+n,'Evidence/'+n)
    for f,n in [('board-io2.json','board.json'),('isp/abi.json','abi.json'),('wire/vectors.json','wire.json'),('layout/report.json','layout.json'),('test.log','suite.txt')]:
        both('suite02/'+f,'Evidence/'+n)
    for f in (first/'suite02').glob('*/*.vector'):both(f.relative_to(first),'Evidence/Vectors/'+f.name)
    check(len(list((d/'Evidence/Vectors').glob('*.vector')))==14,'vectors')
    put(src/'io2_guide.md','实验报告.md')
    (d/'SHA256SUMS.txt').touch()
    render((d/'实验报告.md').read_text(encoding='utf8'),d/'实验报告.html','仅在电脑上编译和模拟接口。实机系统与双卡配置保持原样。',
           [('板级配置','Rev11'),('静态匹配','276 / 352'),('卡槽输入','每端 112 组'),('实板 64 位启动','待验证')],'SM-G5309W   /   ARM64   /   IO2')
    manifest(d)
    verify(d)
if __name__=='__main__':
    if sys.argv[1]=='publish':
        d=Path(sys.argv[2]).absolute()
        out=base/'SM-G5309W-Lab/Native64-IO2'
        check(not out.exists(),'published')
        verify(d)
        shutil.copytree(d,out)
        verify(out)
    else:stage(*map(Path,sys.argv[1:]))
