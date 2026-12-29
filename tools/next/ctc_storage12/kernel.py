# SPDX-License-Identifier: GPL-2.0-only
"""Build only offline regression kernels in temporary directories and verify every config change."""
from pathlib import Path
import os,hashlib,sys,shutil,tempfile,subprocess as sp,difflib,json,re
from types import ModuleType

HERE=Path(__file__).resolve().parent
SRC=HERE.parent/'armv7_lab'
HIST={
    'board':('bkernel01','brecipe01','7249fdff0e11acd02b64ca31f634d16a9ac00b38ac6ec1c520d247ab6abe3344'),
    'virt':('vkernel02','vrecipe02','34262fdbc7bfcf5e8185f06df3ab507c931f2adb3810a9239a4e0b598e9ff6af')
}
PIN='daf54282819de224111d71e18d52c499e518a8e5004efa42b9dbccf2ff651ceb'
def check(ok,s):
    if not ok:raise ValueError(s)
def sha(f):
    with f.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def options(data):
    out={}
    for line in data.splitlines():
        m=re.fullmatch(r'(CONFIG_[A-Z0-9_]+)=(.*)',line)
        n=re.fullmatch(r'# (CONFIG_[A-Z0-9_]+) is not set',line)
        if m:out[m[1]]=m[2]
        if n:out[n[1]]='n'
    return out
def update_config(file,mode):
    plan={'virt':{'EXT4_FS_POSIX_ACL':('CONFIG_EXT4_FS_POSIX_ACL=y','# CONFIG_EXT4_FS_POSIX_ACL is not set')},
          'board':{a:('# CONFIG_'+a+' is not set','CONFIG_'+a+'=y') for a in ('EXT4_FS_POSIX_ACL','FS_POSIX_ACL')}}
    c=file.read_text()
    for key,(a,b) in plan[mode].items():
        check(c.splitlines().count(a)==1 and b not in c.splitlines(),key)
        c=c.replace(a+'\n',b+'\n')
    file.write_text(c)
def run(mode,archive,tool,work,target):
    check(mode in HIST and not target.exists() and target.resolve()==target and os.getuid()!=0,'mode/scratch')
    old,recipe,expect=HIST[mode]
    meta=work/old/'build.json'
    check(sha(meta)==expect and sha(SRC/'build.py')==PIN,'existing kernel recipe')
    history=json.loads(meta.read_text())
    for f in ('config','zImage','System.map'):
        check(sha(work/old/f)==history['hashes'][f],f)
    sys.path.insert(0,str(SRC))
    # Reuse the pinned recipe. Insert only a config hook after the original sources
    # and every input hash have already been validated. The originals remain unchanged.
    code=(SRC/'build.py').read_text()
    line='        for n in patches:apply(tree,recipe/n)'
    check(code.count(line)==1,'recipe anchor')
    m=ModuleType('run_isolated_kernel')
    m.update_config=update_config
    exec(compile(code.replace(line,line+'\n        update_config(cfg,mode)'),str(SRC/'build.py'),'exec'),m.__dict__)
    check(dict(m.patches,**history['patches'])==history['patches'],'patches')
    m.patches=history['patches']
    m.build(mode,archive,tool,work/recipe,target)
    before=work/old/'config'
    after=target/'config'
    left,right=options(before.read_text()),options(after.read_text())
    diff={k:[left.get(k),right.get(k)] for k in sorted(set(left)|set(right)) if left.get(k)!=right.get(k)}
    names=['CONFIG_EXT4_FS_POSIX_ACL']
    if mode=='board':names.append('CONFIG_FS_POSIX_ACL')
    check(diff=={n:(['n','y'] if mode=='board' else ['y','n']) for n in names},diff)
    info=json.loads((target/'build.json').read_text())
    syms=set(s.split()[-1] for s in (target/'System.map').read_text().splitlines() if s)
    check(('ext4_acl_default_xattr_handler' in syms or 'ext4_xattr_acl_default_handler' in syms)==(mode=='board'),'ext4 ACL symbols')
    check(info['test']['msm']==history['test']['msm'] and info['test']['checked']==history['test']['checked'],'protocol')
    check(sha(meta)==expect and sha(SRC/'build.py')==PIN,'source preserved')
    detail=dict(profile=mode,config_delta=diff,old_kernel=history['hashes']['zImage'],new_kernel=sha(target/'zImage'),
                old_size=(work/old/'zImage').stat().st_size,new_size=(target/'zImage').stat().st_size,
                old_config=sha(before),new_config=sha(after),dispatch_checked=len(info['test']['checked']),
                ext4_symbols=sorted(s for s in syms if 'acl' in s and s.startswith('ext4_')),
                drivers=info['test']['msm'],upstream_recipe=PIN,recovery=False,phone=False)
    (target/'config.patch').write_text(''.join(difflib.unified_diff(before.read_text().splitlines(True),after.read_text().splitlines(True),'a/board/config' if mode=='board' else 'a/virtual/config','b/board/config' if mode=='board' else 'b/virtual/config')))
    (target/'report.json').write_text(json.dumps(detail,indent=2,sort_keys=True)+'\n')
    print('PASS - planned options only:',diff,detail['new_size']-detail['old_size'],'bytes')
if __name__=='__main__':
    check(len(sys.argv)==6,'mode, archive, cross tools, inputs, output')
    run(sys.argv[1],*[Path(x).absolute() for x in sys.argv[2:]])
