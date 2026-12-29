"""Keep only identical, complete OAT/VDEX pairs produced by two clean offline boots."""
import json,sys,re,shutil
from pathlib import Path
from policy import work,sha,ok
def compare(a,b,n):
    ok(a!=b and all(re.fullmatch('[0-9]{2}',k) for k in (a,b,n)),'run names')
    source=[work/('art'+i) for i in (a,b)]
    dest=work/('prepared'+n)
    ok(not dest.exists() and dest.resolve()==dest and all(p.resolve()==p for p in source),'new output only')
    left,right=[json.loads((p/'index.json').read_text()) for p in source]
    ok(42==len(left) and left.keys()==right.keys(),'same 21 preinstalls')
    result={'inputs':[sha(p/'index.json') for p in source],'matches':{},'differences':{}}
    for path in sorted(left):
        ok(re.fullmatch(r'/dalvik-cache/arm(?:64)?/(?:apex|vendor|system)@[a-zA-Z0-9.@_-]+\.apk@classes\.v?dex',path),'unexpected path')
        for root,ref in zip(source,[left,right]):
            f=root/path[1:]
            ok(f.resolve()==f and f.is_file() and sha(f)==ref[path]['sha256'] and f.stat().st_size==ref[path]['size'],'changed file')
        if left[path]!=right[path]:
            result['differences'][path]=[k for k in left[path] if left[path][k]!=right[path][k]]
    dest.mkdir()
    for path in sorted(left):
        base=path.rsplit('.',1)[0]
        pair=(base+'.dex',base+'.vdex')
        ok(all(p in left for p in pair),'missing partner')
        if any(p in result['differences'] for p in pair):continue
        f=dest/path[1:];f.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source[0]/path[1:],f)
        ok(sha(f)==left[path]['sha256'],'copy')
        result['matches'][path]=left[path]
    result.update(pairs=len(result['matches'])//2,bytes=sum(x['size'] for x in result['matches'].values()))
    (dest/'index.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print('exact pairs',result['pairs'],'of 21',result['bytes'],'bytes',sha(dest/'index.json'))
if __name__=='__main__':compare(*sys.argv[1:])

