# SPDX-License-Identifier: Apache-2.0
"""Build reversible boot options tied to exactly one C3 filesystem."""
import os, sys, json, shutil, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from package import ROOTBOOT, PLAIN, release, tools
sys.path.insert(0,str(tools/'ctc115'))
import slots as s
def build(sysfile,normal,target):
    ROM,rev,ARCHIVE=release(sysfile)
    s.check(os.getuid()!=0 and target.resolve()==target and not target.exists(),'new output')
    s.check(s.sha(s.H/'slots.py')=='2722fca4889b755143b9d18724a722d169e8eab0728c63c63c2ff23cd311d5f5','guards')
    s.check(s.sha(s.H/'slot.inc')=='1881d1244415279c978c429bcae4672509d47964bf862e3b328ff90b77406699','boot updater')
    s.check(s.sha(sysfile)==ROM and s.sha(s.FB)==s.fb_sha,'exact system and TWRP')
    s.SYS=sysfile
    s.sys_sha=ROM
    manager=(normal/'manager.img').read_bytes()
    plain=(normal/'plain.img').read_bytes()
    s.check(s.sha256(plain)==PLAIN and s.sha256(manager)==ROOTBOOT,'matching pair')
    target.mkdir(mode=0o700)
    for tag,prev,after in [('NoRoot',manager,plain),('Magisk311',plain,manager)]:
        dest=target/tag
        dest.mkdir()
        (dest/'boot.img').write_bytes(after)
        code=s.source(True).replace('R11.4 Lite / HW1 VIDC','12L '+rev+' / '+tag).replace('R11.4 Lite system','12L '+rev+' system')
        s.check('12L '+rev+' / '+tag in code and '12L '+rev+' system' in code,'target label')
        updater=s.pkg.compile_updater(dest,code,s.header(prev,after))
        path=s.pkg.archive(dest,ARCHIVE+'-BootOnly-'+tag+'.zip',updater,False)
        count=s.checks(dest,path,prev,after)
        s.check(count==20 and s.sha(sysfile)==ROM,'guard tests')
        result=dict(zip=path.name,sha256=s.sha(path),bytes=path.stat().st_size,installer=s.sha256(updater),system=ROM,
            previous=s.sha256(prev),boot=s.sha256(after),tests=count,mode=tag,changes=['boot'])
        (dest/'report.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
        print('PASS',tag,count)
if __name__=='__main__':build(*map(Path,sys.argv[1:]))
