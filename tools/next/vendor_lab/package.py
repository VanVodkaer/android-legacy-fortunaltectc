from pathlib import Path
import sys,shutil,json,hashlib
def check(v,m):
    if not v:raise ValueError(m)
def sha(f):
    with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def put(f,t):
    check(f.is_file() and not f.is_symlink() and not t.exists() and not t.is_symlink(),f)
    t.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(f,t)
    check(sha(f)==sha(t),f)
def build(prev,trial,source,out):
    check(sha(prev/'Window/install.py')=='175a8245aadeb6399113bca727868a344ddb037eb869f7e2479f665c09959674','R6')
    check(sha(trial/'guest.json')=='74e969f748a2792d223f08b56a1ae9e2bec59e619a56558ddb6f049632d134ec','integrated')
    check(sha(trial/'integrated.delta')=='5a0337e302c8bcc9c33161f744d2ba84a181f5b8d5a8dc6298c5b0a52a52a23f','test disk')
    out.mkdir()
    w=out/'Window';w.mkdir()
    put(prev/'launch.cmd',out/'launch.cmd')
    for n in ['bridge.py','check_ui.py','frame.py','smoke.py']:put(prev/'Window'/n,w/n)
    for n in ['guest.json','guest.py','integrated.delta']:put(trial/n,w/n)
    put(source/'install.py',w/'install.py')
    def sub(n,changes):
        code=(prev/'Window'/n).read_text(encoding='utf8')
        for a,b in changes:
            check(code.count(a)==1,(n,a))
            code=code.replace(a,b)
        compile(code,n,'exec')
        (w/n).write_text(code,encoding='utf8',newline='\n')
    sub('viewer.py',[('ARM64 低内存实验','ARM64 驱动兼容性实验'),('ARM64   /   LZ4','CTC   /   ARM64 + ARMv7'),
        ('CTC     /     ARM64      +      ARMv7','CTC    /    32 位驱动加载实验'),('4 核   /   1 GiB   ·   384 MiB zRAM','4 核   /   1 GiB   ·   仅电脑运行')])
    sub('backend.py',[('from install import ensure,check','from install import ensure,restore,check'),
        ('    d=ensure()','    src=ensure()'),('        vm=Guest(d,here/','        d=restore(src,Path(temp)/"disk")\n        vm=Guest(d,earlier/'),
        ('>4*2**30','>5*2**30'),('4 GiB 运行空间','5 GiB 运行空间')])
    print('PASS desktop',out.name)
if __name__=='__main__':
    source=Path(__file__).resolve().parent
    build(Path(sys.argv[1]),Path(sys.argv[2]),source,Path(sys.argv[3]))

