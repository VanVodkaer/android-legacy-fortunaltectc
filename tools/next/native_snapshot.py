"""Export an auditable, offline ARM64 source delta. Does not read a phone."""
import argparse,hashlib,os,re,subprocess as sp,json,shutil
from pathlib import Path
def check(x,msg):
    if not x:raise ValueError(msg)
def sha(f):
    with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def paths(tree):
    for d,dirs,fn in os.walk(tree):
        for f in fn+dirs:
            path=Path(d)/f
            rel=path.relative_to(tree).as_posix()
            if path.is_symlink():
                check(path.resolve().is_relative_to(tree),'external symlink '+rel)
                yield rel,'->'+os.readlink(path)
            elif path.is_file() and rel!='.ctc-prepare':
                check(path.suffix not in ('.key','.pem','.keystore','.pyc','.p12','.o','.ko') and '.git' not in path.parts,rel)
                yield rel,sha(path)
def inventory(d):
    files=dict(paths(d))
    digest=hashlib.sha256(''.join(f'{v}  {k}\n' for k,v in sorted(files.items())).encode()).hexdigest()
    return files,digest
def main():
    p=argparse.ArgumentParser()
    p.add_argument("base",type=Path)
    p.add_argument("tree",type=Path)
    p.add_argument("out",type=Path)
    arg=p.parse_args()
    base,tree,out=[x.resolve() for x in [arg.base,arg.tree,arg.out]]
    out.mkdir()
    a,sa=inventory(base)
    b,sb=inventory(tree)
    changed={}
    with (out/'rev11-arm64.patch').open('xb') as dst:
        for k in sorted(set(a)|set(b)):
            if a.get(k)==b.get(k):continue
            check(not (a.get(k,'').startswith('->') or b.get(k,'').startswith('->')),k)
            n1='a/'+k if k in a else '/dev/null'
            n2='b/'+k if k in b else '/dev/null'
            check(re.fullmatch(r'[-+.a-zA-Z0-9_/]+',k),k)
            r=sp.run(['diff','--binary','-u','-L',n1,'-L',n2,base/k if k in a else '/dev/null',tree/k if k in b else '/dev/null'],stdout=sp.PIPE)
            check(r.returncode==1 and r.stdout.startswith(b'--- '),k)
            dst.write(r.stdout)
            changed[k]=[a.get(k),b.get(k)]
    meta={'algorithm':'sha256','base_files':len(a),'base':sa,'result_files':len(b),'result':sb,'changed':changed,
          'patch':sha(out/'rev11-arm64.patch')}
    (out/'source.json').write_text(json.dumps(meta,sort_keys=True,indent=2)+'\n')
    print('Changed',len(changed),'of',len(b),'files.',sb,flush=True)
    proc=sp.run(['tar','-C',base,'--exclude=./.ctc-prepare','--sort=name','--owner=0','--group=0','--numeric-owner','--mtime=@0','-I','xz -T2 -2','-cf',out/'ctc-baseline.tar.xz','.'])
    check(proc.returncode==0,'tar')
    print('Archive',sha(out/'ctc-baseline.tar.xz'),flush=True)
if __name__=='__main__':main()
