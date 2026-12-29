"""Read-only ext4 regular-file inventory. Compare data, basic metadata and block sharing."""
import hashlib,re,sys,os,subprocess as sp,json
from collections import Counter
from pathlib import Path
from vendor_lab.compare import check,dump
def batch(image,commands):
    lines=('\n'.join(commands)+'\n').encode()
    out=sp.run(['debugfs','-f','-',image],input=lines,capture_output=True,check=True,
               env=dict(os.environ,LC_ALL='C'))
    check(not out.stderr.splitlines()[1:],out.stderr[-220:])
    result=out.stdout.decode().split('debugfs: ')
    check(len(result)==len(commands)+1,'debugfs output')
    for cmd,row in zip(commands,result[1:]):
        first,_,value=row.partition('\n')
        check(first==cmd,cmd)
        yield value.strip()
def inventory(image,track=None):
    check(image.is_file() and not image.is_symlink() and image.stat().st_size==1468006400,'A53 raw image')
    index={};dirs={2:''}
    while dirs:
        here=dirs;dirs={}
        commands=['ls -p <'+str(ino)+'>' for ino in here]
        for base,text in zip(here.values(),batch(image,commands)):
            for l in text.splitlines():
                if not l:continue
                data=l.split('/')
                if not data[1].isdigit() or not int(data[1]) or data[5] in ['.','..','']:continue
                ino=int(data[1]);mode=data[2];p=base+'/'+data[5]
                check(p not in index,p)
                if mode.startswith('04'):dirs[ino]=p
                index[p]=dict(ino=ino,mode=mode,uid=int(data[3]),gid=int(data[4]),size=int(data[6] or '0'))
    files=[p for p,s in index.items() if s['mode'].startswith('10')]
    owners={}; count=Counter();blocks=0
    commands=['blocks <'+str(index[p]['ino'])+'>' for p in files]
    # The physical block list includes extent-tree blocks and omits holes.
    # A single extent-tree block can mask a single sparse block in the size
    # check. Use libext2fs for *all* logical reads, even when the counts agree.
    for p,content in zip(files,batch(image,commands)):
        r=index[p]
        ids=[int(i) for i in content.split()]
        r['blocks']=len(ids)
        cmd=['debugfs','-R','cat <'+str(r['ino'])+'>',image]
        h=hashlib.sha256();size=0
        with sp.Popen(cmd,stdout=sp.PIPE,stderr=sp.PIPE,env=dict(os.environ,LC_ALL='C')) as proc:
            while True:
                buf=proc.stdout.read(524288)
                if not buf:break
                h.update(buf)
                size+=len(buf)
            errors=proc.stderr.read().splitlines()
            check(proc.wait()==0 and not errors[1:] and size==r['size'],p)
        r['sha256']=h.hexdigest()
        count.update(ids);blocks+=len(ids)
        if track and p in track:owners[p]=ids
    shared={p:sum(count[i]!=1 for i in ids) for p,ids in owners.items()}
    return index,dict(paths=len(index),files=len(files),blocks=blocks,shared=blocks-len(count),selected_shared=shared)
if __name__=='__main__':
    a,b=inventory(Path(sys.argv[1]),set(sys.argv[2:]))
    print(b)

