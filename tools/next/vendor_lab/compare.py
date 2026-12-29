"""Offline ABI trials for known Android 12L image pairs. No code from an Android image runs on the host."""
from pathlib import Path
import argparse,sys,os,hashlib,json,tempfile,posixpath,re
from functools import lru_cache
from abi12 import Audit,digest
from raw_ext4 import Ext4
PHONE='c5104e5ca6e2cec9a8186483a0b377df04778d5978b2dd78370da3298e12b4dd'
DUAL='a1b2104d356f8e092bb72a77a5ef6aea8bc8cb4f834b4df0278e71173e62d350'
REF='0a918aa5ecdfb91c136fd54436de7ddd1e5a33815c43c782d9bec7135b46adb7'
LINK='/system/apex/com.android.runtime/bin/linker'
def check(x,msg):
    if not x:raise ValueError(msg)
def dump(f,d):
    with f.open('x',encoding='utf8') as fp:json.dump(d,fp,sort_keys=True,indent=2,ensure_ascii=False);fp.write('\n')
def read(f):return json.loads(f.read_bytes())
class Overlay:
    def __init__(self,board,dual,adds,board_linker):
        self.board=board
        self.dual=dual
        self.adds=set(adds)
        self.board_linker=board_linker
        self.extra={}
        for p in sorted(self.adds):
            check(p.startswith(('/system/lib/','/system/system_ext/lib/')) and p.endswith('.so') and board.exists(p),'library '+p)
            parent,name=posixpath.split(p)
            self.extra.setdefault(parent,{})[name]=board.ls(parent)[name]
    def vendor(self,p):return p=='/system/vendor' or p.startswith('/system/vendor/')
    def source(self,p):
        return self.board if self.vendor(p) or p in self.adds or (self.board_linker and p==LINK) else self.dual
    def exists(self,p):return p in self.extra or self.source(p).exists(p)
    def ls(self,p):
        orig=self.source(p)
        default=orig.ls(p) if orig.exists(p) else {}
        return {**default,**self.extra.get(p,{})}
    def read(self,p):return self.source(p).read(p)
    def cmd(self,s):
        check(s.startswith('stat '),'stat only')
        return self.source(s[5:]).cmd(s)

class Comparison(Audit):
    def __init__(self,dual,board,tmp,adds,link):
        super().__init__(dual.path,tmp)
        check(self.linker==LINK,'unexpected linker')
        self.im=Overlay(board,dual,adds,link)
        if link:
            b=board.read(self.linker); self.shims={}
            for entry,dep in re.findall(rb'(/(?:system/)?vendor/[\w.+/-]+\.so)\|([\w.+-]+\.so)',b):
                self.shims.setdefault(self.norm(entry.decode()),[]).append(dep.decode())
        if '/system/system_ext/lib' not in self.dirs and self.im.exists('/system/system_ext/lib'):
            self.dirs.insert(2,'/system/system_ext/lib')
    def measure(self,paths,ref):
        out={};objs=set();files=set();bad=[]
        for p in sorted(paths):
            q=self.audit(p)
            check('error' not in q and q['sha256']==ref['objects'][p]['sha256'],p)
            if any(q[k] for k in ('missing_files','missing_symbols','version_review')):bad.append(p)
            objs.update(q['closure']);files.update(q['missing_files'])
            out[p]=q
        sources={}
        for p in sorted(objs | {self.linker}):
            im=self.im.source(p)
            sources[p]=dict(origin='board' if im==self.im.board else 'dual',sha256=self.elf(p)[3],
                             size=int(im.ls(posixpath.dirname(p))[posixpath.basename(p)][3]))
        return dict(rows=out,roots=len(paths),review=bad,sources=sources,missing_files=sorted(files),
                    shims=self.shims,linker=self.linker,extra=sorted(self.im.adds),board_linker=self.im.board_linker)
def main(board,dual,ref,out):
    check(os.getuid()!=0 and not out.exists() and not out.is_symlink(),'new path as ordinary user')
    for f,h in [(board,PHONE),(dual,DUAL),(ref,REF)]:check(digest(f)==h,str(f))
    b=Ext4(board);v=Ext4(dual)
    a=read(ref)
    paths=sorted(a['objects'])
    check(len(paths)==135 and not a['review_count'] and a['image_sha256']==PHONE,'control')
    base=set(p for obj in a['objects'].values() for p in obj['closure'])
    defs=sorted(p for p in base if not p.startswith('/system/vendor/') and not v.exists(p))
    check(len(defs)==66,'dual image')
    out.mkdir()
    dump(out/'pair.json',dict(board=PHONE,dual=DUAL,ref=REF,roots=paths,absent=defs))
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        for n,adds,link in [('vendor',[],False),('dependencies',defs,False),('adapted',defs,True)]:
            instance=Comparison(v,b,tmp,adds,link)
            r=instance.measure(paths,a)
            dump(out/(n+'.json'),r)
            print(n,'objects',len(r['sources']),'need review',len(r['review']),'missing',len(r['missing_files']),
                  'mappings',len(r['shims']),'extra bytes',sum(r['sources'][p]['size'] for p in adds if p in r['sources']),flush=True)
            if r['review']:print('First cases',r['review'][:3],flush=True)
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('board','dual','ref','out'):parser.add_argument(name,type=Path)
    main(**vars(parser.parse_args()))

