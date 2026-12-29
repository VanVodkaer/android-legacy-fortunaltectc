"""Build a small, reversible VM-only desktop revision starting at the verified video desktop."""
from pathlib import Path
import sys,hashlib,json,shutil,subprocess as sp,os
from raw_ext4 import Ext4
from make_android_lab import diff_blocks
from run_android_lab import sha,check
from memory_lab.stage import ui,settings,change,replace,post

def build(old,initial,out,size):
    check(os.getuid()!=0 and sha(old/'guest.json')==ui and size in (256,384,512),'virtual R5')
    check(not out.exists() and not out.is_symlink(),'new location')
    base=initial/'system.ext4'
    rec=json.loads((old/'guest.json').read_bytes())
    check(rec['source']=='a53' and rec['sdk']==32 and rec['arch']=='arm64','A53')
    check(sha(base)==rec['source_system']=='c12bc15f6221855883a5cad1bbf2c7c243b85047bd52722e87ef8734fc28d991','R3')
    out.mkdir();new=out/'demo';new.mkdir()
    for leaf,digest in rec['sha256'].items():
        check(sha(old/leaf)==digest,leaf)
        sp.run(['cp','--sparse=always','--reflink=auto',old/leaf,new/leaf],check=True)
        check(sha(new/leaf)==digest,leaf)
    path=new/'system.ext4'
    fs=Ext4(path,readonly=False)
    settings(fs,size)
    original=fs.read(post).decode()
    tag='        echo CTC_DESKTOP_READY'
    mem=r'''        # One snapshot for the desktop viewer. No periodic sampling.
        awk '/^MemAvailable:/ {avail=$2} /^SwapTotal:/ {tot=$2} /^SwapFree:/ {left=$2}
             END {printf "CTC_RAM_KIB %d %d %d\n", tot, tot-left, avail}' /proc/meminfo
'''
    revised=replace(original,tag,mem+tag)
    sp.run(['bash','-n'],input=revised.encode(),check=True)
    change(fs,post,'991b661c8e8832ddbf8752f4542a4b35c51360ab85ce72503bd013aa1b6a59e9',revised.encode())
    sp.run(['e2fsck','-fn',path],stdout=sp.DEVNULL,check=True)
    rec['guest_system']=rec['sha256']['system.ext4']=sha(path)
    desc=new/'guest.json'
    desc.write_text(json.dumps(rec,indent=2,sort_keys=True)+'\n')
    patch=out/'memory.delta'
    blocks=diff_blocks(base,path,patch)
    info=dict(zram_mib=size,metadata=sha(desc),source=sha(base),system=sha(path),blocks=blocks,delta=sha(patch),edits=fs.edits)
    (out/'upgrade.json').write_text(json.dumps(info,sort_keys=True,indent=2)+'\n')
    print('PASS memory desktop',size,blocks,info['metadata'],info['delta'])
if __name__=='__main__':build(*map(Path,sys.argv[1:4]),int(sys.argv[4]))
