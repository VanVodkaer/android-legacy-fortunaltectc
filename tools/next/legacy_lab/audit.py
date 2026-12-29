"""Read-only, logical ext4 comparison including uids, modes, xattrs and all regular files."""
import sys,json,subprocess as sp,hashlib
from pathlib import Path
from vendor_lab.tree import inventory,batch
from vendor_lab.proof import check,sha,read,dump
def audit(a,b,trial,output):
    meta=read(trial)
    check(sha(a)==meta.get('direct_parent',meta['parent']) and sha(b)==meta['system'],'images')
    for f in (a,b):sp.run(['e2fsck','-fn',f],stdout=sp.DEVNULL,check=True)
    changed={x['file']:x for x in meta['edits']}
    check(len(changed)==len(meta['edits']) and len(changed) in [1,8,9,10],'edits')
    x,xs=inventory(a,changed)
    y,ys=inventory(b,changed)
    check(x.keys()==y.keys(),'paths')
    check(xs['selected_shared']==ys['selected_shared']==dict.fromkeys(changed,0),'shared extents for edited files')
    keys=sorted(x)
    cmds=['ea_list <2>']+['ea_list <'+str(x[p]['ino'])+'>' for p in keys]
    attrs=list(batch(a,cmds))
    check(attrs==list(batch(b,cmds)),'extended attributes')
    ncontexts=sum('security.selinux' in s for s in attrs)
    for i,p in enumerate(keys,1):
        u,v=x[p],y[p]
        check({k:u[k] for k in ['ino','mode','gid','uid']}=={k:v[k] for k in ['ino','mode','gid','uid']},p)
        if p in changed:
            row=changed[p]
            check(row['old']==u['sha256']!=v['sha256']==row['new'] and v['size']==row['size'],p)
            check(row['context'] in attrs[i],p)
            check(all(str(v[k])==row[k] for k in ('mode','uid','gid')),p)
        else:check(u==v,p)
    syms=[p for p in keys if x[p]['mode'].startswith('12')]
    stats=['stat <'+str(x[p]['ino'])+'>' for p in syms]
    check(list(batch(a,stats))==list(batch(b,stats)),'symlink metadata')
    record=dict(before=xs,after=ys,unchanged=ys['files']-len(changed),edited=sorted(changed),
        symlinks_checked=len(syms),context_count=ncontexts,ea_checked=len(attrs),
        xattrs_sha256=hashlib.sha256(json.dumps(attrs,separators=(',',':')).encode()).hexdigest(),
        parent=sha(a),final=sha(b),e2fsck=True)
    print(ys['files'],record['unchanged'],ncontexts)
    dump(output,record)
if __name__=='__main__':audit(*map(Path,sys.argv[1:]))

