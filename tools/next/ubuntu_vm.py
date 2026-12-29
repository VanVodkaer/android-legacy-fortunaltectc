"""Isolated host tools and corresponding sources for the offline dual-ARM tests."""
from pathlib import Path
import sys, os, re, json, tarfile, lzma, subprocess as sp
import arm32_packages as pkg
base=Path(os.environ['LAB'])/'mobile64'
def index(path,kind):
    r=base/'repo/noble.r'
    pkg.fetch('dists/noble/InRelease',r,pkg.signed)
    assert 'Codename: noble\n' in r.read_text()
    m=re.search(r'(?m)^ ([0-9a-f]{64}) +(\d+) '+re.escape(path)+'$',r.read_text())
    assert m
    dst=base/('repo/'+kind+'.xz')
    pkg.fetch('dists/noble/'+path,dst,lambda f: f.stat().st_size==int(m[2]) and pkg.h(f)==m[1])
    return dst
def srcs(names):
    src=base/'sources'
    src.mkdir(exist_ok=True)
    items=set()
    for cat in ('main','universe'):
        f=index(cat+'/source/Sources.xz',cat+'-sources')
        raw=lzma.decompress(f.read_bytes())
        for name in names:
            if name in items:continue
            key=('Package: '+name+'\n').encode()
            if not raw.startswith(key) and b'\n'+key not in raw:continue
            idx=0 if raw.startswith(key) else raw.index(b'\n'+key)+1
            entry=raw[idx:raw.index(b'\n\n',idx)].decode()
            d=re.search(r'(?m)^Directory: (pool/[\w\-+./]+)$',entry)[1]
            assert '..' not in d
            files=re.findall(r'(?m)^ ([0-9a-f]{64}) +(\d+) +([a-zA-Z0-9_+.-]+)$',entry)
            assert len(files)>=2,name
            dest=src/name
            dest.mkdir(exist_ok=True)
            (dest/'Sources.entry').write_text(entry+'\n')
            for digest,size,filename in files:
                assert Path(filename).name==filename and not filename.startswith('.')
                pkg.fetch(d+'/'+filename,dest/filename,lambda p: p.stat().st_size==int(size) and pkg.h(p)==digest)
                print(name,filename,size,digest[:12],flush=True)
            items.add(name)
        if items==set(names):return
    raise ValueError(set(names)-items)
def host(names):
    pkg.abi='amd64'
    pkg.here=base/'host'
    pkg.repo=pkg.here/'repo';pkg.pool=pkg.here/'pool';pkg.root=pkg.here/'rootfs'
    for p in (pkg.repo,pkg.pool,pkg.root):p.mkdir(exist_ok=True,parents=True)
    if not (pkg.repo/'noble.r').exists():
        (pkg.repo/'noble.r').write_bytes((base/'repo/noble.r').read_bytes())
    pkg.main(names)
if __name__=='__main__':
    pkg.mirrors=['https://archive.ubuntu.com/ubuntu','https://mirrors.ustc.edu.cn/ubuntu','https://mirrors.tuna.tsinghua.edu.cn/ubuntu','https://mirrors.aliyun.com/ubuntu']
    assert len(sys.argv)>2 and all(re.fullmatch(r'[a-z0-9][a-z0-9+.-]+',p) for p in sys.argv[2:])
    {'src':srcs,'host':host}[sys.argv[1]](sys.argv[2:])

