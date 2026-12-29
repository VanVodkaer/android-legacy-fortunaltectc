"""Deterministic, read-back-checked offline release helpers. Archives use regular files only."""
from pathlib import Path
from datetime import datetime,timezone
import os,json,re,hashlib,tempfile,shutil,tarfile,gzip,subprocess as sp,stat
lab=Path(os.environ['LAB']).resolve()
work=Path(os.environ['WORK']).resolve()
notes=work/'SM-G5309W-Lab'
here=Path(__file__).resolve().parent
def check(cond,why):
    if not cond:raise ValueError(why)
def dig(stream):return hashlib.file_digest(stream,'sha256').hexdigest()
def sha(path):
    with path.open('rb') as f:return dig(f)
def write(path,text):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(text,encoding='utf-8',newline='\n')
def jread(path):return json.loads(path.read_text())
def jsave(path,data):write(path,json.dumps(data,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
def copy(a,b):
    check(a.is_file() and not a.is_symlink(),a)
    b.parent.mkdir(parents=True,exist_ok=True)
    check(not b.is_symlink() and a.resolve()!=b.resolve(),b)
    shutil.copyfile(a,b)
    if a.suffix=='.sh':b.chmod(0o755)
    check(sha(a)==sha(b),a)
def validate_path(n):
    p=Path(n)
    check(n and p.as_posix()==n and not p.is_absolute() and '..' not in p.parts and
          not any(':' in item or '\\' in item or '\n' in item or '\r' in item for item in p.parts),n)
def pack(tree,dst,level=5):
    members=sorted(p for p in tree.rglob('*') if p.is_file())
    registry={}
    for f in members:
        check(f.resolve().is_relative_to(tree.resolve()) and not f.is_symlink(),f)
        name=f.relative_to(tree).as_posix()
        validate_path(name)
        check(not f.name.endswith(('.pem','.p12','.key','.pk8','.jks','.pyc','.pfx')) and
              not any(s in f.parts for s in ('.git','.repo','.ssh','__pycache__')),name)
        check(name not in registry and name!='SHA256SUMS',name)
        if f.stat().st_size<10000000 and f.suffix.lower() in {'.log','.json','.txt','.sh','.py','.md','.csv','.xml','.config','.diff','.patch'}:
            b=f.read_bytes()
            if name in ('verification/run/weichi.xml','verification/run/maximum.xml'):
                # UIAutomator records the password flag for every ordinary
                # label. Only accept non-password nodes of this local test.
                from xml.etree import ElementTree as ET
                tree_xml=ET.fromstring(b)
                nodes=tree_xml.findall('.//node')
                check(tree_xml.tag=='hierarchy' and len(nodes)>10 and
                      all(n.get('package')=='org.ctclab.bits' and n.get('password')=='false' for n in nodes),name)
                check(b.count(b' password="false"')==len(nodes),name)
                b=b.replace(b' password="false"',b'')
            check(not any(x in b for x in (b'PRIVATE KEY-----',b'/mnt/c/Users/',b'\\\\Users\\\\',b'/home/',b'psk=',b'password=')),name)
        registry[name]=sha(f)
    sums=tree/'SHA256SUMS'
    write(sums,''.join(h+'  '+n+'\n' for n,h in registry.items()))
    members.append(sums)
    registry[sums.name]=sha(sums)
    dst.parent.mkdir(parents=True,exist_ok=True)
    with dst.open('wb') as raw,gzip.GzipFile(filename='',fileobj=raw,mode='wb',mtime=0,compresslevel=level) as gz,tarfile.open(fileobj=gz,mode='w|',format=tarfile.PAX_FORMAT) as t:
        for f in members:
            info=tarfile.TarInfo(f.relative_to(tree).as_posix())
            info.size=f.stat().st_size
            info.mtime=0
            info.mode=0o755 if stat.S_IMODE(f.stat().st_mode)&0o111 or f.suffix=='.sh' else 0o644
            with f.open('rb') as stream:t.addfile(info,stream)
    verify(dst,registry)
    return sha(dst)
def verify(archive,registry=None):
    seen={}
    with tarfile.open(archive,'r|gz') as t:
        for i in t:
            validate_path(i.name)
            check(i.name not in seen and i.isfile(),i.name)
            with t.extractfile(i) as stream:
                if i.name=='SHA256SUMS':
                    content=stream.read()
                    listing={n:h for h,n in (s.split('  ',1) for s in content.decode().splitlines())}
                    seen[i.name]=hashlib.sha256(content).hexdigest()
                else:
                    h=hashlib.sha256()
                    for b in iter(lambda:stream.read(2**20),b''):h.update(b)
                    seen[i.name]=h.hexdigest()
    if registry is not None:check(registry==seen,'source and archive disagree')
    check('SHA256SUMS' in seen and listing=={k:v for k,v in seen.items() if k!='SHA256SUMS'},'bad checksums')
    print(archive.name,len(seen),'entries',archive.stat().st_size,'bytes. Full archive readback passed.',flush=True)
    return seen
def publish(stage,section):
    check(notes.is_dir() and section in ['Board64','Android12L','Android12L-ARM64'],section)
    dst=notes/section
    check(not dst.exists(),'preserve published version: '+str(dst))
    check((stage/'实验报告.md').is_file() and any(stage.glob('*.tar.gz')),'no report or tarball')
    tmp=notes/('.'+section+'-staging')
    check(not tmp.exists(),'previous unfinished staging folder: '+str(tmp))
    for f in sorted(stage.rglob('*')):
        if f.is_file():copy(f,tmp/f.relative_to(stage))
    tmp.rename(dst)
    print('Copied and verified',dst.name)
def summary_lines(source,pattern):
    text=source.read_text(errors='replace')
    rows=[l.strip() for l in text.splitlines() if re.match(pattern,l)]
    return rows
if __name__=='__main__':
    import sys
    for arg in sys.argv[1:]:verify(Path(arg))

