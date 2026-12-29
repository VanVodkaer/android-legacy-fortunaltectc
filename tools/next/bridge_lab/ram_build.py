"""Build in a private tmpfs directory. Save only verified outputs in the WSL project."""
import os,sys,hashlib,tempfile,shutil,json,re,subprocess as sp
from pathlib import Path
from vendor_lab.proof import check,sha,read
from bridge_lab.build import run
def build(label,keep_full):
    here=Path(__file__).resolve().parent
    root=Path(os.environ['LAB'])/'abi-dual/bridge'
    lab=Path(os.environ['WORK'])/'SM-G5309W-Lab'
    parent=lab/'Native64-12L'
    tmp=Path('/dev/shm')
    check(os.getuid()!=0 and root.resolve()==Path.cwd()==root and re.fullmatch(r'(board|media)[0-9]{2}',label),'stage')
    check(tmp.resolve()==tmp and tmp.is_dir() and not (root/label).exists(),'fresh')
    mode='board' if label.startswith('board') else 'media'
    minfree=(4200 if mode=='board' else 1550)*1024**2
    check(shutil.disk_usage(tmp).free>minfree,'tmpfs room')
    dest=root/label
    check(not dest.is_symlink() and dest.resolve()==dest and not dest.exists(),dest)
    with tempfile.TemporaryDirectory(dir=tmp) as t:
        t=Path(t)
        k=t/'compile'
        run(mode,parent,root/'kernel03',k)
        out=k/'build/out'
        sums=read(k/'dispatch.json')['sha256']
        for name in ('vmlinux','System.map','arch/arm64/boot/Image','arch/arm64/boot/Image.gz'):
            check(sha(out/name)==sums[Path(name).name],name)
        if mode=='board':
            cmd=parent/'Source/legacy_lab/board_tests.sh'
            check(sha(cmd)==sha(here.parent/'legacy_lab/board_tests.sh'),'board validation')
            sp.run(['bash',cmd,lab,k,t/'suite'],check=True)
        def save(a,b):
            check(a.resolve()==a and a.is_file() and a.is_relative_to(t) and b.resolve()==b and b.is_relative_to(dest),a.name)
            b.parent.mkdir(exist_ok=True,parents=True)
            with a.open('rb') as src,b.open('xb') as f:shutil.copyfileobj(src,f,1024**2)
            check(sha(a)==sha(b),b.name)
        for f in ('build.json','dispatch.json','recipe/compile.sh'):save(k/f,dest/f)
        files=['.config','System.map','arch/arm64/boot/Image.gz']
        if keep_full:files+=['arch/arm64/boot/Image','vmlinux']
        for name in files:save(out/name,dest/'build/out'/name)
        if mode=='board':
            for f in (t/'suite').rglob('*'):
                if f.is_file() and f.suffix in ('.txt','.json','.csv') and not f.is_symlink():save(f,dest/f.relative_to(t))
        print('Verified',mode,sums['Image.gz'],flush=True)
if __name__=='__main__':build(sys.argv[1],'--full' in sys.argv[2:])

