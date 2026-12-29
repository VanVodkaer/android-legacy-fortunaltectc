"""Assemble an offline zRAM test guest from verified ARM64-View files. WSL only."""
from pathlib import Path
import sys,json,importlib.util,hashlib,shutil,struct,os,tempfile,subprocess as sp
root=Path(__file__).resolve().parent
lab=Path.home()/'g5309w/lab'
base=lab/'display64'
earlier=root.parents[1]/'ARM64-View'
kernel='fce3b364cf98c94663ba227ce162b63525adaa52345b3ddffe80b587b1541a24'
metadata='ad810860be9579e68a9fefeb63db5692a138dcc90289627c6e881d8f875f0c87'
patch_id='6d3e012af023a6e46c623ad0425cfae4128aacb569ac7ab32fd94a486ecafea0'
loader_id='9019ea6bc8e3dd8733ca45bde0be0798dff512dffcd25357383bba47f9b8a575'
def check(ok,why):
    if not ok:raise RuntimeError(why)
def sha(f):
    with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def known(f,h):return f.is_file() and not f.is_symlink() and sha(f)==h
def transform(src,out,patch,rec):
    check(known(src,rec['source_system']) and src.stat().st_size==1468006400,'R3 源系统盘不匹配')
    check(not out.exists() and not out.is_symlink() and known(patch,patch_id),'差分无效')
    b=patch.read_bytes()
    check(len(b)==4100*288+8 and b[:8]==b'CTCVM001','差分大小不符')
    with src.open('rb') as f,out.open('xb') as t:
        for offset in range(8,len(b),4100):
            block=4096*struct.unpack_from('<I',b,offset)[0]
            check(f.tell()<=block<1468006400,'区块超出范围')
            while f.tell()<block:
                data=f.read(min(524288,block-f.tell()))
                check(data,'源文件过短');t.write(data)
            t.write(b[offset+4:offset+4100]);f.seek(4096,1)
        shutil.copyfileobj(f,t,524288)
    check(known(out,rec['guest_system']),'复建结果不符')
    sp.run(['e2fsck','-fn',out],stdout=sp.DEVNULL,stderr=sp.PIPE,check=True)
def ensure():
    check(os.name=='posix' and os.getuid()!=0,'需要本机 WSL 普通用户')
    check(known(root/'guest.json',metadata) and known(root/'memory.delta',patch_id),'zRAM 实验组件不完整')
    check(known(root/'Image.gz',kernel) and known(earlier/'install.py',loader_id),'请保留相邻的 ARM64-View 文件夹')
    rec=json.loads((root/'guest.json').read_bytes())
    folder=base/'arm64-memory-cache'/rec['guest_system'][:16]
    if folder.is_dir() and not folder.is_symlink():
        check(known(folder/'guest.json',metadata) and all(known(folder/n,h) for n,h in rec['sha256'].items()),'现有缓存校验失败，没有覆盖')
        return folder
    check(not folder.exists() and not folder.is_symlink(),'缓存位置已占用')
    spec=importlib.util.spec_from_file_location('ctc_view_loader',earlier/'install.py')
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    orig=mod.ensure()
    folder.parent.mkdir(parents=True,exist_ok=True)
    check(shutil.disk_usage(folder.parent).free>6*2**30,'WSL 至少要留出 6 GiB 可用空间')
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        t=Path(tmp)/'new';t.mkdir(mode=0o700)
        transform(orig/'system.ext4',t/'system.ext4',root/'memory.delta',rec)
        for n,h in rec['sha256'].items():
            if n=='system.ext4':continue
            check(known(orig/n,h),n)
            shutil.copyfile(orig/n,t/n)
            check(known(t/n,h),n)
        shutil.copyfile(root/'guest.json',t/'guest.json')
        check(not folder.exists(),'缓存已经存在')
        t.rename(folder)
    return folder
if __name__=='__main__':print('PASS virtual zRAM desktop',sha(ensure()/'system.ext4'))
