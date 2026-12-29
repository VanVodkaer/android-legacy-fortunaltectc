#!/usr/bin/env python3
"""Materialise the exact, public LineageOS WebView LFS objects for this pinned checkout."""
import hashlib,json,os,re,subprocess as sp,sys,tempfile,zipfile
from pathlib import Path
from urllib.parse import urlsplit
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def pull(lab,abi):
    assert abi in ('arm','arm64')
    folder=Path('external/chromium-webview/prebuilt')/abi
    repo='LineageOS/android_external_chromium-webview_prebuilt_'+abi
    prefix='https://review.lineageos.org/'+repo+'.git/info/lfs'
    base=lab/'los19'/folder
    assert ('url = "'+prefix+'"') in (base/'.lfsconfig').read_text()
    archive=lab/'android12-mods/lfs'/abi
    archive.mkdir(parents=True,exist_ok=True)
    dst=base/'webview.apk'
    pointer=archive/'webview.apk.pointer'
    assert dst.is_file() and not dst.is_symlink()
    if dst.stat().st_size < 300:
        b=dst.read_bytes()
        assert not pointer.exists() or pointer.read_bytes()==b
        pointer.write_bytes(b)
    m=re.fullmatch(r'version https://git-lfs.github.com/spec/v1\noid sha256:([0-9a-f]{64})\nsize ([0-9]+)\n?',pointer.read_text())
    assert m
    h,n=m[1],int(m[2])
    assert 10_000_000<n<450_000_000
    if dst.stat().st_size==n and sha(dst)==h:
        print(abi,'validated already');return
    assert dst.read_bytes()==pointer.read_bytes()
    cfg=json.loads((lab/'checkout'/('external@chromium-webview@prebuilt@'+abi+'.json')).read_text())
    assert cfg['name']==repo and len(cfg['sha'])==40
    spec={'operation':'download','transfers':['basic'],'objects':[{'oid':h,'size':n}]}
    mime='application/vnd.git-lfs+json'
    command=['curl','--proto','=https','--proto-redir','=https','--connect-timeout','15','-fSs','--retry','2']
    if not os.environ.get('CTC_MIRROR'):
        r=sp.run(command+['--max-time','65','-H','Accept: '+mime,'-H','Content-Type: '+mime,
                 '--data-binary','@-',prefix+'/objects/batch'],input=json.dumps(spec).encode(),stdout=sp.PIPE,check=True)
        o=json.loads(r.stdout)['objects'][0]
        assert o['oid']==h and int(o['size'])==n
        if 'error' in o:sys.exit('LineageOS LFS object unavailable '+str(o['error'].get('code')))
        action=o['actions']['download']
        url=action['href']
        host=urlsplit(url)
        print(abi,'LineageOS download host',host.hostname,'size',n,flush=True)
        assert host.scheme=='https' and not host.username and (host.hostname.endswith('.lineageos.org')
            or host.hostname=='02e8220d630bcced078978aeedad418f.r2.cloudflarestorage.com')
    else:
        url='https://media.githubusercontent.com/media/'+repo+'/'+cfg['sha']+'/webview.apk'
    with tempfile.TemporaryDirectory(dir=archive) as tmp:
        p=Path(tmp)/'webview.apk'
        r=sp.run(command+['--max-time','800','--max-filesize',str(n),'-L','-o',p,'--url',url])
        if r.returncode:sys.exit(f'download failed {abi}, curl {r.returncode}')
        assert p.stat().st_size==n and sha(p)==h
        with zipfile.ZipFile(p) as z:
            assert z.testzip() is None and 'AndroidManifest.xml' in z.namelist()
        if not os.environ.get('CTC_STAGE_ONLY'):
            assert dst.read_bytes()==pointer.read_bytes()
            p.replace(dst)
        else:p.replace(archive/'webview.apk')
    (archive/'verified.json').write_text(json.dumps({'path':str(folder/'webview.apk'),'repository':repo,'commit':cfg['sha'],'bytes':n,'sha256':h},indent=2)+'\n')
    print(abi,n,h,'OK',flush=True)
if __name__=='__main__':
    for abi in sys.argv[1:]:pull(Path(os.environ['LAB']).resolve(),abi)

