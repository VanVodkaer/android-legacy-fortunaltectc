"""Offline loader. The only extracted payloads are known-size, hash-checked files."""
from pathlib import Path
import shutil,hashlib,json,os,struct,subprocess as sp,tarfile,tempfile,sys
root=Path(__file__).resolve().parent
lab=Path.home()/'g5309w/lab'
base=lab/'display64'
archive_sha='69317bec3d7cc1a3c76921400ea36b8a482227177fd36399165603198d966686'
metadata='ea2fe04c5cdf056f105b539058236d78a162a504b37042ac272784e9394bf29d'
overlay='76cdc8dc3b2417e280411d285b999440b4f42ae27c81a7179f332b0af955618c'
kernel='9bb64a9421ccfa4a6b6ee1a4c2031a08393bece1bbbc4caf51b4b59e50903bc1'
def check(t,m):
    if not t:raise RuntimeError(m)
def sha(p):
    with p.open('rb') as f:
        h=hashlib.sha256()
        for block in iter(lambda:f.read(524288),b''):h.update(block)
        return h.hexdigest()
def ok(p,d):
    return p.is_file() and not p.is_symlink() and sha(p)==d
def verify(d,rec):
    return ok(d/'guest.json',metadata) and all(ok(d/n,h) for n,h in rec['sha256'].items())
def delta(system,patch,expect):
    check(ok(patch,overlay),'桌面差分不正确')
    check(system.stat().st_size==1468006400,'系统文件容量错误')
    data=patch.read_bytes()
    check(data[:8]==b'CTCVM001' and (len(data)-8)==4100*20,'差分结构错误')
    previous=-1
    with system.open('r+b') as out:
        for pos in range(8,len(data),4100):
            n=struct.unpack_from('<I',data,pos)[0]
            check(previous<n<358400,'差分偏移错误')
            previous=n
            out.seek(4096*n)
            out.write(data[pos+4:pos+4100])
        out.flush()
    check(sha(system)==expect,'系统重建不一致')
def unpack(arc,d,rec):
    # No extraction of source code, directory entries, links or unrelated paths.
    check(ok(arc,archive_sha),'ARM64 R2 归档不存在或校验失败，请保留相邻的 R2 目录')
    need={**rec['sha256'],'system.ext4':rec['source_system']}
    with tarfile.open(arc,'r|gz') as tar:
        for m in tar:
            if m.name not in {'demo/'+n for n in need}:continue
            name=m.name[5:]
            check(m.isreg() and not m.issparse() and 0<m.size<=1468006400 and not (d/name).exists(),name)
            with tar.extractfile(m) as src,(d/name).open('xb') as dest:
                shutil.copyfileobj(src,dest,512*1024)
            check(ok(d/name,need.pop(name)),'R2 输入文件失败 '+name)
    check(not need,'归档缺少演示文件')
    shutil.copyfile(root/'guest.json',d/'guest.json')
    delta(d/'system.ext4',root/'desktop.delta',rec['guest_system'])
    check(verify(d,rec),'重建文件摘要不一致')
    sp.run(['e2fsck','-fn',d/'system.ext4'],check=True,stdout=sp.DEVNULL,stderr=sp.PIPE)
def ensure(force=False):
    check(os.name=='posix' and os.getuid()!=0,'请作为普通 WSL 用户运行')
    check(ok(root/'guest.json',metadata) and ok(root/'Image.gz',kernel) and ok(root/'desktop.delta',overlay),'桌面组件不完整')
    rec=json.loads((root/'guest.json').read_bytes())
    cache=base/'arm64-r3-cache'/rec['guest_system'][:16]
    if not force:
        for d in (cache,base/'r3-04/demo'):
            if d.is_dir() and not d.is_symlink() and verify(d,rec):return d
    check(not cache.is_symlink() and not cache.exists(),'目标缓存已经存在，未覆盖')
    cache.parent.mkdir(parents=True,exist_ok=True)
    check(shutil.disk_usage(cache.parent).free>5*2**30,'WSL 可用空间不足')
    arc=root.parent/'Android12L-ARM64-R2/CTC-cortex-A53-Android12L-ARM64-lab.tar.gz'
    with tempfile.TemporaryDirectory(dir=cache.parent) as tmp:
        d=Path(tmp)/'stage'
        d.mkdir(mode=0o700)
        unpack(arc,d,rec)
        check(not cache.exists(),'已有可用缓存')
        d.rename(cache)
    return cache
if __name__=='__main__':
    d=ensure(sys.argv[1:]==['--verify-from-archive'])
    print('PASS offline display image',sha(d/'system.ext4'))
