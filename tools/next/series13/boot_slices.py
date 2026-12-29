"""Stage only boot class path inputs from the verified virtual Android 13 system for host dexpreopt."""
from pathlib import Path
import hashlib,os,json,re,subprocess as sp,zipfile,tempfile,io
from virt_tree import thirteen,C13
from policy import ok,get,sha
root=Path(os.environ['SC'])/'android13-art01'
stage=root/'slices'
cpfile=root/'bootclasspath.txt'
def ls(d):
    rows=sp.run(['debugfs','-R','ls -p '+d,thirteen],capture_output=True,check=True)
    ok(len(rows.stderr.splitlines())==1,d)
    return [x.split('/')[5] for x in rows.stdout.decode().splitlines() if x.startswith('/')]
def read():
    ok(sha(cpfile)=='5596633a8085d6633555064b151a91091e14519a7b7ec0449c022d5bc98f384a','boot paths')
    cp=[k.split()[2].split(':') for k in cpfile.read_text().splitlines()]
    ok(len(cp[0])==31 and cp[0][:12]==cp[1],'paths')
    return cp
def prepare():
    ok(sha(thirteen)==C13,'virtual disk version')
    cp,boot=read()
    stage.mkdir(exist_ok=False)
    files={}
    def store(k,v):
        ok(re.fullmatch(r'/[a-zA-Z0-9_./-]+',k) and '..' not in k and 0<len(v)<150*2**20,k)
        p=stage/k[1:]
        p.parent.mkdir(exist_ok=True,parents=True)
        with p.open('xb') as f:f.write(v)
        files[k]=[len(v),hashlib.sha256(v).hexdigest()]
    apices=ls('/system/apex')
    for mod in sorted({k.split('/')[2] for k in cp if k.startswith('/apex/')}):
        name,=[f for f in apices if f in (mod+'.apex',mod+'.capex')]
        b=io.BytesIO(get(thirteen,'/system/apex/'+name))
        if name.endswith('.capex'):
            with zipfile.ZipFile(b) as archive:b=io.BytesIO(archive.read('original_apex'))
        with tempfile.TemporaryDirectory(dir=root) as t:
            e=Path(t)/'apex.img'
            with zipfile.ZipFile(b) as z:e.write_bytes(z.read('apex_payload.img'))
            for k in cp:
                prefix='/apex/'+mod+'/'
                if k.startswith(prefix):store(k,get(e,k[len(prefix)-1:]))
    for k in cp+['/system_ext/framework/androidx.window.'+x+'.jar' for x in ('extensions','sidecar')]:
        if k not in files:store(k,get(thirteen,k))
    for abi in ['arm','arm64']:
        d='/system/framework/'+abi
        for fn in ls(d):
            if re.fullmatch(r'boot[-\w.]*\.(art|oat|vdex)',fn):
                key=d+'/'+fn
                raw=sp.check_output(['debugfs','-R','stat '+key,thirteen],stderr=sp.DEVNULL)
                actual=key
                if b'Type: symlink' in raw:
                    ok(fn.endswith('.vdex') and ('Fast link dest: "../'+fn+'"').encode() in raw,fn)
                    actual='/system/framework/'+fn
                store(key,get(thirteen,actual))
    (stage/'inputs.json').write_text(json.dumps(files,indent=1)+'\n')
    print('inputs',len(files),sum(k[0] for k in files.values()))
if __name__=='__main__':prepare()
