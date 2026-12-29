# SPDX-License-Identifier: Apache-2.0
"""Fetch a pinned copy of the AOSP root CA bundle. Verify both source trees and all Git blob IDs."""
from pathlib import Path
import base64,concurrent.futures as futures,hashlib,json,re,subprocess as sp,sys
AOSP='https://android.googlesource.com/platform/'
CERT='system/ca-certificates/+/b9d89dc5ddd1e24ed687939e8253732534bb84a2/files/'
CONSCRYPT='external/conscrypt/+/5cf7a620f867e90ff22a5f0c0ec93cccc655e30d/apex/ca-certificates/files/'
TREE='551f5b8594cfa8c34a514f62384cc66c19f02c6f'
def need(v,what):
    if not v:raise RuntimeError(what)
def fetch(u):
    return sp.check_output(['curl','--proto','=https','-fsS','--max-time','40','--retry','2',AOSP+u],stderr=sp.PIPE)
def git_id(typ,data):
    return hashlib.sha1(typ.encode()+b' '+str(len(data)).encode()+b'\0'+data).hexdigest()
def listing(src):
    d=json.loads(fetch(src+'?format=JSON')[4:])
    need(d['id']==TREE and len(d['entries'])==120,'tree mismatch')
    files={}
    g=b''
    for e in d['entries']:
        n=e['name']
        need(e['mode']==33188 and e['type']=='blob' and re.fullmatch(r'[0-9a-f]{8}\.[0-9]+',n) and n not in files,'unsafe entry')
        files[n]=e['id']
        g+=b'100644 '+n.encode()+b'\0'+bytes.fromhex(e['id'])
    need(git_id('tree',g)==TREE,'manifest')
    return files
def main(out):
    files=listing(CERT)
    need(files==listing(CONSCRYPT),'Conscrypt/system disagreement')
    out.mkdir(exist_ok=True,parents=True)
    need(not out.is_symlink() and {f.name for f in out.iterdir()}<=files.keys(),'dirty cache')
    def one(name):
        x=out/name
        if x.is_symlink():raise RuntimeError('symlink')
        if not x.exists():
            for source in (CERT,CONSCRYPT):
                try:data=base64.b64decode(fetch(source+name+'?format=TEXT').strip(),validate=True)
                except sp.CalledProcessError:continue
                need(git_id('blob',data)==files[name],'blob mismatch')
                with x.open('xb') as file:file.write(data)
                break
        need(git_id('blob',x.read_bytes())==files[name],name)
    with futures.ThreadPoolExecutor(max_workers=5) as t:list(t.map(one,files))
    print('AOSP verified',len(files),TREE)
if __name__=='__main__': main(Path(sys.argv[1]))
