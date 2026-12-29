"""Construct the three Android first-stage bindings on an offline device-tree copy."""
from disks import *
import re
root='/firmware/android'
fstab=root+'/fstab'
table=(
    ('system','/dev/block/loop5','ro,barrier=1,noload'),
    ('data','/dev/block/loop6','noatime,nosuid,nodev,barrier=1'),
    ('cache','/dev/block/loop7','noatime,nosuid,nodev,barrier=1'),
)
def view(p):
    data=sp.check_output(['dtc','-q','-q','-q','-I','dtb','-O','dts','-s',p],text=True)
    check(data.count('/dts-v1/;')==1 and 'compatible = ' in data,'tree syntax')
    return data
def outside(text):
    # Drop only the subtree which is expected to change.
    a,n=re.subn(r'(?ms)^\t\t\tfstab \{\n.*?^\t\t\t\};\n','',text)
    check(n==1,'one Android fstab')
    return a
def get(p,sub,k):
    return sp.check_output(['fdtget','-t','s',p,sub,k],text=True).rstrip('\n')
def put(p,sub,k,v):
    sp.run(['fdtput','-p','-t','s',p,sub,k,v],check=True)
def configure(p,kind):
    check(p.parent.parent==W and p.name=='layout.dtb' and p.is_file() and not p.is_symlink() and
          p.stat().st_nlink==1 and 4096<=p.stat().st_size<=4*1024**2 and kind in ('vm','offline'),'fixture only')
    if kind=='vm':
        check(get(p,'/','compatible')=='linux,dummy-virt','virt')
        check('android,firmware' not in view(p),'firmware already provided')
        put(p,root,'compatible','android,firmware')
        put(p,fstab,'compatible','android,fstab')
    else:
        check(get(p,fstab+'/system','dev')=='/dev/block/platform/soc.0/7824900.sdhci/by-name/system','unexpected source')
        check(get(p,fstab+'/system','type')=='ext4' and get(p,fstab+'/system','fsmgr_flags')=='wait','unexpected protection')
        check(get(p,fstab+'/system','mnt_flags')=='ro,barrier=1,discard','source flags')
    check(get(p,root,'compatible')=='android,firmware' and get(p,fstab,'compatible')=='android,fstab','Android tree')
    before=outside(view(p))
    for name,dev,flags in table:
        path=fstab+'/'+name
        props=dict(compatible='android,'+name,dev=dev,type='ext4',status='ok',
                   mnt_flags=flags,fsmgr_flags='wait,first_stage_mount')
        for k,v in props.items():put(p,path,k,v)
        for k,v in props.items():check(get(p,path,k)==v,'fstab value')
        check(set(sp.check_output(['fdtget','-p',p,path],text=True).split())==set(props),'properties')
    check(set(sp.check_output(['fdtget','-l',p,fstab],text=True).split())==set(x[0] for x in table),'fstab set')
    check(outside(view(p))==before,'non-filesystem hardware configuration changed')
    return dict(kind=kind,sha256=sha(p),size=p.stat().st_size,
                unmodified=hashlib.sha256(before.encode()).hexdigest(),mapping=table)

