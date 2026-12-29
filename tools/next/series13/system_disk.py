"""Build a private, read-only QEMU system filesystem. The upstream download is input only."""
import os,hashlib,sys,subprocess as sp,json
from pathlib import Path
from policy import work,raw,ok,get,enforcing,sha,original_plat
block=4096
size=454956*block
path='/system/etc/selinux/plat_sepolicy.cil'
def test_props(src):
    b=get(src,'/system/build.prop')
    ok(hashlib.sha256(b).hexdigest()=='4da5f1b11efe5af5b98a12d2f71ef6a1a826e43af06f890239a4e483479ba1a6','build input')
    check=sp.check_output(['debugfs','-R','icheck 68622 68623',src],stderr=sp.DEVNULL)
    ok(check.split()[3:]==[b'68622',b'657',b'68623',b'657'],'build.prop data extents')
    keep=[l for l in b.splitlines() if l and not l.startswith(b'#')]
    prop={b'ro.product.locale':b'zh-CN',b'persist.sys.timezone':b'Asia/Shanghai',b'persist.sys.usb.config':b'none',
          b'logd.logpersistd.size':b'4',b'logd.logpersistd.rotate_kbytes':b'1024',b'logd.logpersistd':b'logcatd'}
    data=b'\n'.join([l for l in keep if l.split(b'=')[0] not in prop]+[a+b'='+v for a,v in prop.items()])+b'\n'
    ok(len(data)<len(b),'property space')
    return b,data.ljust(len(b),b'\n')
def prepare(out,policy):
    src=work/'google64/system.img'
    ok(src.is_file() and not src.is_symlink() and src.stat().st_size==1893466112,'AOSP system')
    ok(os.getuid()!=0 and out.resolve()==out and out.parent in (work,Path('/dev/shm')) and out.name.startswith('ctc13-disk') and not out.exists(),'new lab directory only')
    out.mkdir(mode=0o700)
    target=out/'system.ext4'
    props=None if out.name=='ctc13-disk01' else test_props(src)
    before=get(src,path)
    after=enforcing(before)
    ok(after==(policy/'plat_sepolicy.cil').read_bytes() and sha(policy/'plat_sepolicy.cil')==json.loads((policy/'audit.json').read_text())['platform']['after'],'compiled policy mismatch')
    first=before.index(b'(typepermissive su)')
    base=69848*block
    i=base+first
    ok(i//block==69908 and first%block==503,'unexpected placement')
    check=sp.check_output(['debugfs','-R','icheck 69908',src],stderr=sp.DEVNULL)
    ok(check.split()[3:]==[b'69908',b'1020'],'policy data block')
    h=hashlib.sha256();h2=hashlib.sha256();n=0
    # Construct a new raw ext4 file from just the filesystem payload, not a flash image.
    with src.open('rb') as f,target.open('xb') as g:
        while part:=f.read(8*1024**2):
            h.update(part)
            new=part[:max(0,size-n)]
            if props and n<=68622*block<n+len(part):
                at=68622*block-n
                ok(new[at:at+len(props[0])]==props[0],'properties extent')
                new=new[:at]+props[1]+new[at+len(props[0]):]
            if n<=i<n+len(part):
                k=i-n
                ok(part[k:k+19]==b'(typepermissive su)','unexpected policy data')
                new=new[:k]+after[first:first+19]+new[k+19:]
            h2.update(new);g.write(new)
            n+=len(part)
    ok(h.hexdigest()==raw and target.stat().st_size==size,'unrecognized input')
    ok(get(target,path)==after and sha(target)==h2.hexdigest(),'filesystem copy verification')
    sp.run(['e2fsck','-fn',target],check=True)
    info={'aosp':raw,'output':h2.hexdigest(),'bytes':size,'cil':[original_plat,sha(policy/'plat_sepolicy.cil')],'change':'enforce the su domain only','vm_only':True}
    if props:
        ok(get(target,'/system/build.prop')==props[1],'build properties')
        info.update(change='enforce su domain, zh-CN, local clock, no USB profile, VM logcat diagnostics',props=[hashlib.sha256(a).hexdigest() for a in props])
    (out/'system.json').write_text(json.dumps(info,indent=2)+'\n')
    target.chmod(0o444)
    print(info['output'])
if __name__=='__main__':prepare(Path(sys.argv[1]),work/sys.argv[2])

