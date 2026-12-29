#!/usr/bin/env python3
"""Fetch and extract ARMv7 packages to an isolated Ubuntu sysroot.
No post-install scripts, mounts, chroots, root or outside source-code execution.
"""
import sys,os,re,lzma,json,hashlib,subprocess as sp
from pathlib import Path
here=Path(os.environ['LAB'])/'mobile64'
abi=os.environ.get('MOBILE_ARCH','armhf')
if abi not in ('armhf','arm64'):raise ValueError('ARM archives only')
if abi=='arm64':here=here/'guest'
if not here.exists():here.mkdir()
repo=here/'repo';root=here/'rootfs';pool=here/'pool'
for p in (repo,root,pool):p.mkdir(exist_ok=True)
def h(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
mirrors=['https://ports.ubuntu.com/ubuntu-ports','https://mirrors.ustc.edu.cn/ubuntu-ports','https://mirrors.tuna.tsinghua.edu.cn/ubuntu-ports']
def fetch(name,file,ok):
    if file.is_file() and ok(file):return
    if file.exists():raise ValueError('mismatch '+file.name)
    temp=file.with_suffix(file.suffix+'.tmp')
    for host in mirrors:
        status=sp.run(['curl','-fLsS','--proto','=https','--proto-redir','=https','--max-time','150','--connect-timeout','9',host+'/'+name,'-o',str(temp)])
        if status.returncode==0 and ok(temp):
            temp.replace(file)
            return
    raise ValueError('mirror or hash '+name)
def signed(p):
    return sp.run(['gpgv','--keyring','/usr/share/keyrings/ubuntu-archive-keyring.gpg',p],capture_output=True).returncode==0
def records(wanted):
    items={}
    for suite in ('noble',):
        r=repo/(suite+'.r')
        fetch('dists/'+suite+'/InRelease',r,signed)
        body=r.read_text()
        assert 'Codename: noble\n' in body
        for component in ['main','universe']:
            file=component+'/binary-'+abi+'/Packages.xz'
            match=re.search(r'(?m)^ ([0-9a-f]{64}) +(\d+) '+re.escape(file)+'$',body)
            assert match
            archive=repo/(component+'.xz')
            fetch('dists/'+suite+'/'+file,archive,lambda p:p.stat().st_size==int(match[2]) and h(p)==match[1])
            inside=None
            with lzma.open(archive,'rb') as f:
                for l in f:
                    if l.startswith(b'Package: '):
                        key=l[9:-1].decode()
                        inside=None
                        if key in wanted:
                            inside={}
                            items[key]=inside
                    if inside is None:continue
                    if l==b'\n':
                        inside=None
                        if len(items)==len(wanted):return items
                    elif not l.startswith(b' '):
                        k,v=l.split(b':',1)
                        if k in (b'Version',b'Filename',b'Size',b'Architecture',b'SHA256',b'Depends'):
                            inside[k.decode()]=v.strip().decode()
    return items
def archive(item):
    name=item['Filename']
    assert name.startswith('pool/') and '..' not in name and name.endswith('.deb') and item['Architecture'] in (abi,'all')
    dest=pool/Path(name).name
    fetch(name,dest,lambda p:p.stat().st_size==int(item['Size']) and h(p)==item['SHA256'])
    return dest
def main(names):
    required=set(names);items=records(required)
    if set(items)!=required:raise ValueError(required-set(items))
    manifest=here/('sources-'+abi+'.json')
    existing=json.loads(manifest.read_text()) if manifest.exists() else {}
    for name,item in items.items():
        deb=archive(item)
        sp.run(['dpkg-deb','-x',deb,root],check=True)
        print(name,item['Version'],item['Size'],flush=True)
        existing[name]=item
        manifest.write_text(json.dumps(existing,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':main(sys.argv[1:])

