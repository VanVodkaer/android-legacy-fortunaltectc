"""在 Windows 原生文件系统验证实验归档后再改名，避免跨系统读回大文件失败。"""
import hashlib, pathlib, shutil, re, sys, os
from pathlib import Path
def sha(p):
    with p.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def publish(base,version,section,expected):
    if os.name!='nt' or not re.fullmatch(r'(a53|ctc)\d+-\d+',version):raise ValueError('profile')
    if section not in ('Android12L','Android12L-ARM64','Android12L-ARM64-R2'):raise ValueError('section')
    dest=Path(__file__).resolve().parents[2]/'SM-G5309W-Lab'
    src=Path(base)/version/'publish'
    stage=dest/('.'+section+'-staging')
    out=dest/section
    assert dest.is_dir() and src.is_dir() and not out.exists() and not stage.is_symlink()
    files={f.relative_to(src):f for f in src.rglob('*') if f.is_file()}
    arc,=[f for f in files if str(f).endswith('.tar.gz')]
    assert len(files)>5 and Path('实验报告.md') in files and sha(files[arc])==expected
    assert all(f.relative_to(stage) in files for f in stage.rglob('*') if f.is_file())
    for n,p in files.items():
        target=stage/n
        assert not p.is_symlink() and not target.is_symlink() and target.resolve().is_relative_to(stage.resolve())
        target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists():
            with p.open('rb') as r,target.open('xb') as w:shutil.copyfileobj(r,w,1024*1024)
        if sha(target)!=(expected if n==arc else sha(p)):raise ValueError(n)
    stage.rename(out)
    print(out.name,len(files),'verified')
if __name__=='__main__':publish(*sys.argv[1:])
