"""Build fresh offline Android test manifests from R9. Does not modify the source disks."""
from pathlib import Path
import os,re,sys,tempfile,shutil,subprocess as sp,gzip,hashlib,json
from vendor_lab.proof import check,read,sha,dump
from settings_lab.fix import path,name,old,new,length,candidate,compare
from bridge_lab.overlay import apply,copy_base,base
from bridge_lab.start import modes,module_images,boot,system
from raw_ext4 import Ext4
lab=Path(os.environ['LAB'])
area=lab/'abi-dual'
r=area/'bridge';o=area/'older';x=area/'driver';s=area/'settings'
stock=o/'trial07/system.ext4'
branches={'apps':(None,base)}
branches.update({k:(r/'variants02'/k,modes[k]) for k in ['middle','normal','light']})
branches.update({k:(x/a/k,module_images[k]) for k,a in [('plain','set01'),('alias','set02')]})
def signer(folder):
    src=lab/'los19'
    cmd=[src/'prebuilts/jdk/jdk11/linux-x86/bin/java','-jar',src/'prebuilts/sdk/tools/linux/lib/apksigner.jar','verify','--verbose','--print-certs']
    rows={}
    for i,h in [('09',new),('10',old),('11',new)]:
        f=o/('obj'+i)/'finished'/name
        check(f.resolve()==f and sha(f)==h,'independent APK')
        out=sp.check_output([*cmd,f],text=True)
        cert=re.findall(r'^Signer #1 certificate SHA-256 digest: ([0-9a-f]{64})$',out,re.M)
        check(cert==['c8a2e9bccf597c2fb6dc66bee293fc13f2fc47ec77bc6b2b0d52c11f51192ab8'] and
            'Verified using v3 scheme (APK Signature Scheme v3): true' in out,'development signature')
        rows[i]=dict(apk=h,cert=cert[0],verified=True,v3=True,build=read(o/('obj'+i)/'buildinfo.json'))
    data=(o/'obj09/finished'/name).read_bytes()
    stats=compare(Ext4(stock).read(path),data)
    dump(folder/'signatures.json',dict(inputs=rows,contents=stats))
    (folder/'settings.gz').write_bytes(gzip.compress(data,compresslevel=9,mtime=0))
    return data
def build(d):
    check(d.resolve()==d and d.parent==s and not d.exists() and not d.is_symlink() and re.fullmatch('patch[0-9]{2}',d.name),'output')
    check(sha(s/'check01.json')=='4ae0e9aa1cfef067a05401004f8a9d08e69b14cceb143fdfd96530189ff8887b' and
          read(s/'check01.json')['counts']['selected_shared']=={path:0},'no shared blocks')
    check(shutil.disk_usage('/dev/shm').free>=3200*1024**2,'temporary memory')
    d.mkdir()
    data=signer(d)
    with tempfile.TemporaryDirectory(dir='/dev/shm') as td:
        t=Path(td);standard=t/'system.ext4'
        copy_base(t,stock,standard,r/'disk03')
        table={}
        for key,(variant,h) in branches.items():
            with tempfile.TemporaryDirectory(dir=t) as ht:
                cur=Path(ht)/'system.ext4'
                shutil.copyfile(standard,cur)
                if variant:apply(t,cur,variant,base,h)
                check(sha(cur)==h,'prior')
                # Also confirm the declared list of block numbers. There is no change in layout.
                check([int(v) for v in Ext4(cur).cmd('blocks '+path).split()]==list(range(299746,300033)),'layout')
                candidate(t,cur,data,299746)
                current=sha(cur)
                rec=dict(parent=system,init=boot,base=h,system=current,apk=new,old=old,bytes=length,offset_block=299746)
                dump(d/(key+'.json'),rec)
                table[key]=current
                print(key,current,flush=True)
        check(sha(standard)==base,'unchanged')
        dump(d/'systems.json',table)
if __name__=='__main__':build(s/sys.argv[1])

