"""Generate a private upgrade of the offline ARM64-View guest. No physical device access."""
from pathlib import Path
import json,hashlib,shutil,subprocess as sp,sys,os
from raw_ext4 import Ext4
from make_android_lab import diff_blocks
from run_android_lab import sha,check
base_metadata='ea2fe04c5cdf056f105b539058236d78a162a504b37042ac272784e9394bf29d'
def build(src,lib,out,hidl=None):
    check(os.getuid()!=0 and sha(src/'guest.json')==base_metadata,'R3 only')
    rec=json.loads((src/'guest.json').read_bytes())
    check(rec['arch']=='arm64' and rec['sdk']==32 and rec['source']=='a53','virtual R3')
    info=json.loads((lib/'build.json').read_bytes())
    check(info['mode']=='yuv' and not out.exists() and not out.is_symlink(),'new destination only')
    out.mkdir()
    dst=out/'demo';dst.mkdir()
    for leaf,h in rec['sha256'].items():
        check(sha(src/leaf)==h,leaf)
        sp.run(['cp','--reflink=auto','--sparse=always',src/leaf,dst/leaf],check=True)
        check(sha(dst/leaf)==h,leaf)
    p=dst/'system.ext4';d=Ext4(p,readonly=False)
    for part,bits in [('lib','32'),('lib64','64')]:
        f='/system/vendor/'+part+'/hw/gralloc.default.so'
        local=lib/part/'gralloc.default.so'
        pair=info['results'][bits]
        check(hashlib.sha256(d.read(f)).hexdigest()==pair['before'] and sha(local)==pair['after'],part)
        d.replace(f,local.read_bytes())
        check(d.read(f)==local.read_bytes(),part)
    if hidl is not None:
        from yuv_lab.hidl_pair import update
        update(d,hidl)
    sp.run(['e2fsck','-fn',p],stdout=sp.DEVNULL,check=True)
    rec['source_system']=rec['guest_system']
    rec['guest_system']=rec['sha256']['system.ext4']=sha(p)
    desc=dst/'guest.json'
    desc.write_text(json.dumps(rec,indent=2,sort_keys=True)+'\n')
    patch=out/'yuv.delta'
    n=diff_blocks(src/'system.ext4',p,patch)
    record=dict(source=rec['source_system'],system=rec['guest_system'],edits=d.edits,metadata=sha(desc),
                blocks=n,delta=sha(patch))
    (out/'upgrade.json').write_text(json.dumps(record,sort_keys=True,indent=2)+'\n')
    print(sha(desc),sha(p),sha(patch),n)
if __name__=='__main__':build(*map(Path,sys.argv[1:]))
