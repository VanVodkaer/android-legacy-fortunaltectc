"""Prepare a clean 12L ARMv7 kernel source with the verified HW1 driver and typed callbacks."""
from pathlib import Path
import sys,difflib,shutil,hashlib,json,subprocess as sp,tempfile
def h(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(x,m):
    if not x:raise ValueError(m)
def address_size(tree,dest):
    # The target uses Binder v8 wire fields on a 32-bit kernel. Keep the
    # complete expression in the wire type up to the local pointer boundary.
    old=dest/'binder-context.patch'
    check(h(old)=='9a230f6744baf44b2c5fd8e7d878c99f5de28baba4b935e6ef62436ecf2fe5f4','context base')
    doc=dest/'binder-context.json'
    meta=json.loads(doc.read_bytes())
    meta['base_diff_sha256']=h(old)
    with tempfile.TemporaryDirectory(dir=dest) as d:
        tmp=Path(d).resolve()
        for n,pair in meta['source'].items():
            check(n in ['drivers/staging/android/binder.c','drivers/staging/android/uapi/binder.h'] and h(tree/n)==pair['before'],n)
            (tmp/n).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(tree/n,tmp/n)
        sp.run(['patch','--batch','--forward','--fuzz=0','-p1','-d',tmp,'-i',old.resolve()],check=True)
        delta=b''
        for n,pair in meta['source'].items():
            check(h(tmp/n)==pair['after'],n)
            before=(tree/n).read_bytes()
            after=(tmp/n).read_bytes()
            if n.endswith('binder.c'):
                for tag,count in ((b'(u32 *)(parent_buffer + fda->parent_offset)',2),(b'(u8 *)(parent->buffer -',1)):
                    check(after.count(tag)==count,tag)
                    after=after.replace(tag,tag.replace(b'*)(',b'*)(uintptr_t)('))
            pair['after']=hashlib.sha256(after).hexdigest()
            delta+=b''.join(difflib.diff_bytes(difflib.unified_diff,before.splitlines(True),after.splitlines(True),('a/'+n).encode(),('b/'+n).encode()))
    old.write_bytes(delta)
    meta['diff_sha256']=h(old)
    doc.write_text(json.dumps(meta,indent=2,sort_keys=True)+'\n')
def create(base,lab,ops):
    src=base.resolve()
    check(src.name=='kernel11b' and src.is_dir() and not lab.exists(),str(lab))
    dest=lab/'sid32'
    dest.mkdir(parents=True)
    for k in ['binder-context.patch','binder-context.json','brightness.patch','vidc-priority.patch','vidc-priority.json']:
        shutil.copyfile(ops/k,dest/k)
    patch=dest/'vidc-priority.patch'
    check(h(patch)=='8950cabc547d53bed5559c33fb6f17cfe037ce79c59ecdc8a0ea7fcea4d0f565','HW1')
    tree=dest/'kernel'
    sp.run(['cp','-a','--reflink=auto',src,tree],check=True)
    sp.run(['patch','--batch','--forward','--binary','--fuzz=0','-p1','-d',tree,'-i',patch.resolve()],check=True)
    ref=json.loads((dest/'vidc-priority.json').read_bytes())
    for f,value in ref['after'].items():check(h(tree/f)==value,f)
    ledger={}
    delta=b''
    def edit(name,before,after,count):
        nonlocal delta
        p=tree/name
        check(h(p)==h(src/name) and not p.is_symlink() and p.resolve().is_relative_to(tree.resolve()),name)
        b=p.read_bytes()
        check(b.count(before)==count,(name,b.count(before)))
        t=b.replace(before,after)
        p.write_bytes(t)
        ledger[name]=[h(src/name),h(p)]
        delta+=b''.join(difflib.diff_bytes(difflib.unified_diff,b.splitlines(True),t.splitlines(True),('a/'+name).encode(),('b/'+name).encode()))
    edit('include/net/cfg80211.h',b'\t\t    void *data, int data_len);',b'\t\t    const void *data, int data_len);',1)
    edit('sound/soc/msm/Kconfig',b'\tdepends on MSM_QDSP6_APRV2\n',b'\tdepends on MSM_QDSP6_APRV2 || (MACH_FORTUNA_CTC && MSM_QDSP6_APRV3)\n',1)
    pm='drivers/power/qcom/msm-pm.c'
    check(h(src/pm)=='babdaf14b6d0e98f659e12a932fefef2951853f122719175aec610833349ad39',pm)
    edit(pm,b'for (j = 0; j < MSM_PC_NUM_COUNTERS; j++) {',b'for (j = 0; j < ARRAY_SIZE(counter_name); j++) {',1)
    address_size(tree,dest)
    for path,count in [('drivers/misc/sec_param.c',2),('drivers/misc/sec_misc.c',5),('drivers/soc/qcom/bam_dmux.c',1)]:
        edit(path,b'return snprintf(buf, sizeof(buf),',b'return scnprintf(buf, PAGE_SIZE,',count)
    (dest/'compat32.patch').write_bytes(delta)
    (dest/'compat32.json').write_text(json.dumps(ledger,indent=2,sort_keys=True)+'\n')
    print('Verified HW1; applied interface changes',len(ledger))
if __name__=='__main__':create(*(Path(v) for v in sys.argv[1:]))
