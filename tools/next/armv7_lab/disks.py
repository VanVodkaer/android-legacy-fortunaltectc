"""Validate a private rebuild without exporting the raw disk or changing its parent."""
from pathlib import Path
import os,sys,tempfile,subprocess as sp,hashlib,gzip,shutil,struct
from vendor_lab.proof import check,read,sha,dump
from vendor_lab.tree import inventory,batch
import re
from raw_ext4 import Ext4
from make_android_lab import diff_blocks
from dependencies import targets
import guest as g
from settings_lab.fix import old,new,path,compare
def free(im):
    s=im.cmd('stats').decode()
    check(re.search(r'Block size:\s+4096\b',s) and re.search(r'Block count:\s+358400\b',s)
          and 'shared_blocks' not in s and 'uninit_bg' in s,'R2 regular ext4')
    return int(re.search(r'Free blocks:\s+(\d+)',s)[1])
def confirm(image,base,profile,x,f,author):
    gone=set(targets) if profile=='isolated' else set()
    edited={path}|({g.post} if base=='guest' else set())|({g.manifest} if profile!='control' else set())
    y,stats=inventory(f,edited)
    a,b=Ext4(image),Ext4(f)
    check(not stats['shared'] and stats['selected_shared']==dict.fromkeys(edited,0),'shared')
    check(set(x)-set(y)==gone and not set(y)-set(x),'path list')
    keys=sorted(y)
    def attrs(img,idx):
        return list(batch(img,['ea_list <2>']+['ea_list <'+str(idx[p]['ino'])+'>' for p in keys]))
    origin=attrs(image,x)
    check(origin==attrs(f,y) and all('security.selinux' in s for s in origin),'security attributes')
    syms=[p for p in keys if x[p]['mode'].startswith('12')]
    cmds=['stat <'+str(x[p]['ino'])+'>' for p in syms]
    check(list(batch(image,cmds))==list(batch(f,cmds)),'symlinks')
    for p in keys:
        if p not in edited:check(x[p]==y[p],'unexpected change '+p)
        else:check(all(x[p][k]==y[p][k] for k in ('uid','gid','mode')) and x[p]['sha256']!=y[p]['sha256'],p)
    check(x[path]['sha256']==old and y[path]['sha256']==new,'provider')
    app=compare(a.read(path),b.read(path))
    if g.manifest in edited:check(b.read(g.manifest)==g.declarations(a.read(g.manifest)),'HAL set')
    if base=='board':
        from verify12 import files
        for p,h in files.items():check(y[p]['sha256']==h,p)
        check(g.post not in y and not any('ctcvirt' in q or 'ctc-lab' in q for q in y),'guest paths')
    else:
        check(b.read(g.post).count(b'CTC_LAB_ROUTE_RESULT')==1,'VM probe')
    return dict(changes={p:dict(before=x[p]['sha256'],after=y[p]['sha256']) for p in sorted(edited)},
                removed={p:x[p]['sha256'] for p in sorted(gone)},same_links=len(syms),same_attributes=len(origin),
                unchanged=stats['files']-len(edited),before_free_kib=free(a)*4,free_kib=free(b)*4,
                apk=app,system=sha(f),parent=sha(image),profile=profile,base=base,source=author,
                validation=stats,fsck=True)
def main(base,profile,dest):
    check(base in ('guest','board') and profile in g.profiles and not dest.exists() and dest.resolve()==dest,'outputs')
    image=g.a/'system.ext4' if base=='board' else g.r/'guest05/guest.ext4'
    dest.mkdir()
    with tempfile.TemporaryDirectory(dir='/dev/shm') as t:
        t=Path(t);f=t/'system.ext4'
        check(shutil.disk_usage(t).free>1792*1024**2,'space')
        sp.run(['e2fsck','-fn',image],check=True,stdout=sp.DEVNULL)
        shutil.copyfile(image,f)
        built=g.write(t,f,profile,base)
        x=read(g.stock/(base+'.json'))
        result=confirm(image,base,profile,x['rows'],f,built)
        check(result['system']==built['system'] and result['parent']==built['source'],'disk IDs')
        patch=t/'image.delta'
        n=diff_blocks(image,f,patch)
        check(0<n<512 and patch.stat().st_size==8+n*4100,'changed blocks')
        destfile=dest/'image.delta.gz'
        destfile.write_bytes(gzip.compress(patch.read_bytes(),compresslevel=9,mtime=0))
        result.update(blocks=n,patch=sha(destfile),patch_raw=sha(patch),size=destfile.stat().st_size)
        check(gzip.decompress(destfile.read_bytes())==patch.read_bytes(),'gzip')
        dump(dest/'audit.json',result)
        print('PASS',base,result['system'],'diff',n,'size',result['size'],'untouched',result['unchanged'],
              'net KiB',result['free_kib']-result['before_free_kib'])
if __name__=='__main__':main(sys.argv[1],sys.argv[2],Path(sys.argv[3]).absolute())

