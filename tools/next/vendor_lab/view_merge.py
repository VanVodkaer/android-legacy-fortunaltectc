"""Bind a read-only integrated guest to the supplied desktop monitor for one functional run."""
from pathlib import Path
import json,sys,os,shutil
from vendor_lab.compare import check,read,digest,DUAL
from vendor_lab.guest import integrated
oldmeta='ad810860be9579e68a9fefeb63db5692a138dcc90289627c6e881d8f875f0c87'
interface='95c5ce65d7be18738b3da56b6875542585e4cf787993a64fa45fa292fbf219d1'
def prepare(machine,window,folder):
    check(os.getuid()!=0 and not (folder/'guest.json').exists() and not folder.is_symlink(),'private fresh test')
    check(digest(folder/'system.ext4')==integrated and digest(machine/'guest.json')==oldmeta,'reference')
    desc=read(machine/'guest.json')
    check(desc['sdk']==32 and desc['source']=='a53' and desc['sha256']['system.ext4']==desc['guest_system']==DUAL,'virtual only')
    for f in ['TestInput.apk','Weichi64.apk','first.gz']:
        check(not (folder/f).exists() and digest(machine/f)==desc['sha256'][f],f)
        shutil.copyfile(machine/f,folder/f)
    desc['source_system']=DUAL
    desc['guest_system']=desc['sha256']['system.ext4']=integrated
    file=folder/'guest.json'
    file.write_text(json.dumps(desc,indent=2,sort_keys=True)+'\n')
    check(digest(window/'guest.py')==interface,'controller')
    code=(window/'guest.py').read_text()
    check(code.count(oldmeta)==1,'controller settings')
    (folder/'guest.py').write_text(code.replace(oldmeta,digest(file)))
    print('New virtual manifest',digest(file))
if __name__=='__main__':prepare(*map(Path,sys.argv[1:]))

