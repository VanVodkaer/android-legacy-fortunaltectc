"""Reconstruct one read-only Android 12L vendor-integration lab in an ephemeral WSL folder."""
from pathlib import Path
import os,tempfile,importlib.util,struct,json,subprocess as sp,shutil,hashlib
here=Path(__file__).resolve().parent
earlier=here.parents[1]/'ARM64-Lite/Window'
lab=Path.home()/'g5309w/lab'
base=lab/'display64'
base_loader='175a8245aadeb6399113bca727868a344ddb037eb869f7e2479f665c09959674'
image='3da67b9e5f977b54b661a9aab3a8ce75b962574293825608a7137bab73102bda'
baseline='a1b2104d356f8e092bb72a77a5ef6aea8bc8cb4f834b4df0278e71173e62d350'
delta='5a0337e302c8bcc9c33161f744d2ba84a181f5b8d5a8dc6298c5b0a52a52a23f'
meta='74e969f748a2792d223f08b56a1ae9e2bec59e619a56558ddb6f049632d134ec'
def check(v,m):
    if not v:raise ValueError(m)
def sha(f):
    with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def valid(p,h):
    return p.is_file() and not p.is_symlink() and sha(p)==h
def ensure():
    check(os.name=='posix' and os.getuid()!=0,'仅在本机普通 WSL 用户环境下运行')
    check(valid(earlier/'install.py',base_loader),'请保留相邻的 ARM64-Lite 文件夹。')
    check(valid(here/'guest.json',meta) and valid(here/'integrated.delta',delta),'混合架构实验资料不完整。')
    spec=importlib.util.spec_from_file_location('ctc_lz4_loader',earlier/'install.py')
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    src=m.ensure()
    check(valid(src/'system.ext4',baseline),'实验盘基线不符')
    return src
def restore(src,out):
    check(not out.exists() and not out.is_symlink() and out.parent.is_dir(),'需要新的临时目录')
    check(shutil.disk_usage(out.parent).free>=5*2**30,'WSL 至少需要 5 GiB 运行空间')
    check(valid(src/'system.ext4',baseline) and valid(here/'guest.json',meta) and valid(here/'integrated.delta',delta),'参考文件无效')
    root=src/'system.ext4'
    check(root.stat().st_size==1468006400,'基线容量不符')
    rec=json.loads((here/'guest.json').read_bytes())
    check(rec['source_system']==baseline and rec['guest_system']==rec['sha256']['system.ext4']==image,'描述文件不符')
    out.mkdir(mode=0o700)
    with root.open('rb') as a,(here/'integrated.delta').open('rb') as p,(out/'system.ext4').open('xb') as b:
        check(p.read(8)==b'CTCVM001','差分文件损坏')
        for n in range(5064):
            block=struct.unpack('<I',p.read(4))[0]*4096
            check(a.tell()<=block<1468006400,'差分顺序或位置异常')
            while a.tell()<block:
                t=a.read(min(524288,block-a.tell()))
                check(t,'基线文件长度不符')
                b.write(t)
            r=p.read(4096)
            check(len(r)==4096,'数据区块不完整')
            b.write(r)
            a.seek(4096,1)
        check(not p.read(1),'差分尾部异常')
        shutil.copyfileobj(a,b,524288)
    check(valid(out/'system.ext4',image),'镜像复建失败')
    sp.run(['e2fsck','-fn',out/'system.ext4'],stdout=sp.DEVNULL,stderr=sp.PIPE,check=True)
    for f in ['first.gz','TestInput.apk','Weichi64.apk']:
        check(valid(src/f,rec['sha256'][f]),f)
        shutil.copyfile(src/f,out/f)
    shutil.copyfile(here/'guest.json',out/'guest.json')
    return out
if __name__=='__main__':
    origin=ensure()
    with tempfile.TemporaryDirectory(dir=base) as temp:
        d=restore(origin,Path(temp)/'vm')
        print('PASS 1,400 MiB',sha(d/'system.ext4'))

