"""Construct a 12L virtual-HAL tree with an exact, auditable library inventory for 13."""
from pathlib import Path
from policy import ok,get,sha,work
from vendor_lab.tree import batch
from collections import deque
import json,re,os,subprocess as sp,shutil,stat
V12='a1b2104d356f8e092bb72a77a5ef6aea8bc8cb4f834b4df0278e71173e62d350'
BEFORE='160159c2c4ca706889068cd6283a9af345369e5733f205fef4bea3b17fcfc788'
C13='34d7ddd93dc0f6a86e8ca4a9a19cd29a5c6b562350990dc896f3d28577ed6543'
twelve=Path(os.environ['T64'])
thirteen=work/'ctc13-disk02/system.ext4'
def listing(image,dirs):
    rows=list(batch(image,['ls -p '+str(d) for d in dirs]))
    for base,data in zip(dirs,rows,strict=True):
        for line in data.splitlines():
            if not line:continue
            a=line.split('/')
            if a[5] in ('.','..','') or a[1]=='0':continue
            yield base+'/'+a[5],dict(mode=int(a[2],8),uid=int(a[3]),gid=int(a[4]),ino=int(a[1]))
def read_vendor(root):
    ok(twelve.is_file() and sha(twelve)==V12,'12L source')
    todo=['/system/vendor'];index={'vendor':dict(mode=0o40755,uid=0,gid=2000,ino=3821)}
    while todo:
        old,todo=todo,[]
        for name,meta in listing(twelve,old):
            short=name[8:]
            ok(short.startswith('vendor/') and '..' not in short.split('/') and not re.search(r'[\s"]',name),name)
            ok(short not in index,name)
            if stat.S_ISDIR(meta['mode']):todo.append(name)
            else:ok(stat.S_ISREG(meta['mode']) or stat.S_ISLNK(meta['mode']),'node '+name)
            index[short]=meta
    raw=list(batch(twelve,['stat <'+str(v['ino'])+'>' for v in index.values()]))
    more=[]
    for name,text in zip(index,raw,strict=True):
        ok('security.capability' not in text,'capability '+name)
        m=re.search(r'security\.selinux .*?= "(u:object_r:\w+:s0)',text)
        if m:index[name]['ctx']=m[1]
        elif 'security.selinux (' in text:more.append(name)
    for name,label in zip(more,batch(twelve,['ea_get -V <'+str(index[n]['ino'])+'> security.selinux' for n in more]),strict=True):
        index[name]['ctx']=label.rstrip('\0')
    p=sp.run(['debugfs','-R','rdump /system/vendor '+str(root),twelve],capture_output=True)
    # The unprivileged build never changes host ownership. fs_config restores numeric IDs in the image.
    err=[l for l in p.stderr.decode().splitlines()[1:] if not l.startswith(tuple(s+': Operation not permitted while changing ownership of '+str(root)+'/vendor' for s in ('rdump','dump_file')))]
    ok(not p.returncode and not err,err[:2])
    for k,v in index.items():
        f=root/k
        ok(stat.S_IFMT(f.lstat().st_mode)==stat.S_IFMT(v['mode']),k)
        if f.is_symlink():ok(not os.readlink(f).startswith('/') and '..' not in Path(os.readlink(f)).parts,'link '+k)
    dest=root/'vendor'
    old=dest/'etc/selinux'
    ok(old.resolve()==old and old.parent==dest/'etc','policy path')
    for f in old.iterdir():
        ok(f.is_file() and not f.is_symlink(),'unexpected label')
        f.unlink()
    # The VM has no flash or recovery partition.
    (dest/'etc/init/vendor_flash_recovery.rc').unlink()
    ref=Path(os.environ['R9'])/'disk03/surround_sound_configuration_5_0.xml'
    ok(sha(ref)=='327f45d1e95082b88cf6d2974bcc640e96aefbc14598863b1594b3a093c2ee28','audio')
    shutil.copyfile(ref,dest/'etc'/ref.name)
    return index
def read_elf(p):
    with p.open('rb') as f:h=f.read(20)
    if not h.startswith(b'\x7fELF'):return None
    ok(h[4] in (1,2) and h[5]==1 and h[18]=={1:40,2:183}[h[4]],'ARM only '+p.name)
    bit='lib64' if h[4]==2 else 'lib'
    txt=sp.check_output(['readelf','-dW',p],text=True)
    needed=re.findall(r'\(NEEDED\)\s+Shared library: \[([^\]]+)\]',txt)
    ok(not any('/' in k or not k.endswith('.so') for k in needed),'library names')
    return bit,needed
def resolve(root,extra=None):
    apex='/system_ext/apex/com.android.vndk.v32'
    llndk=set(get(thirteen,apex+'/etc/llndk.libraries.32.txt').decode().splitlines())
    private=set(get(thirteen,apex+'/etc/vndkprivate.libraries.32.txt').decode().splitlines())
    refs={k:set(Path(a).name for a,_ in listing(thirteen,[apex+'/'+k])) for k in ['lib','lib64']}
    pub={k:llndk|(v-private) for k,v in refs.items()}
    refs12={k:set(Path(a).name for a,_ in listing(twelve,['/system/'+k])) for k in refs}
    sub={Path(a).name for a,_ in listing(twelve,['/system/system_ext'])}
    ext12={k:set(Path(a).name for a,_ in listing(twelve,['/system/system_ext/'+k])) if k in sub else set() for k in refs}
    vendor=root/'vendor'
    todo=deque(sorted(p for p in vendor.rglob('*') if not p.is_symlink() and p.is_file()))
    edges={};absent={};taken={};external={k:set() for k in pub}
    def need(bit,lib,user):
        if lib in pub[bit]:
            external[bit].add(lib)
            return
        p=vendor/bit/lib
        if p.exists():return
        folder='/system/' if lib in refs12[bit] else '/system/system_ext/'
        if lib not in refs12[bit] and lib not in ext12[bit]:
            absent.setdefault(bit+'/'+lib,[]).append(user)
            return
        b=get(twelve,folder+bit+'/'+lib)
        ok(b.startswith(b'\x7fELF') and b[4]==(2 if bit=='lib64' else 1),'ABI '+lib)
        with p.open('xb') as f:f.write(b)
        taken[bit+'/'+lib]=dict(first=user,source=folder+bit+'/'+lib,bytes=len(b),sha256=sha(p))
        todo.append(p)
    for k in (extra or []):
        bit,n=k.split('/')
        need(bit,n,'dynamic HAL')
    while todo:
        p=todo.popleft()
        a=read_elf(p)
        if not a:continue
        bit,dep=a
        rel=p.relative_to(vendor).as_posix()
        edges[rel]=dep
        for n in dep:need(bit,n,rel)
    info=dict(base=V12,system=C13,needed=edges,extra=taken,
              unresolved=absent,platform={k:sorted(v) for k,v in external.items()})
    print('ELF',len(edges),'copies',len(taken),'bytes',sum(v['bytes'] for v in taken.values()),'unresolved',len(absent),list(absent)[:8])
    return info
def base_tree(dest):
    ok(os.getuid()!=0 and dest.resolve()==dest and dest.parent==Path(os.environ['SC']) and not dest.exists(),'new work')
    dest.mkdir(mode=0o700)
    index=read_vendor(dest)
    deps=resolve(dest)
    for k,v in [('meta',index),('deps',deps)]:
        (dest/(k+'.json')).write_text(json.dumps(v,sort_keys=True,indent=2)+'\n')
    print('HAL labels',sum('ctx' in v for k,v in index.items() if k.startswith('vendor/bin/hw/')))
if __name__=='__main__':base_tree(Path(os.environ['SC'])/('tree13-'+os.sys.argv[1]))

