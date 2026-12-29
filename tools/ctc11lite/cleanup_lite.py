"""Remove ONLY the four byte-matched, locally archived installation ZIPs."""
from phone_lite import *
from pathlib import Path
import json,sys,time
from phone11 import hw
books=[
("11-TEST","SM-G5309W-R11-Android11-LineageOS18.1-TEST.zip","output",561861375,"2ec2e6138c52b778b10741d4cd9ac9a659810e8d0a64b1b3b97d51c4ea42b952"),
("11.2","SM-G5309W-R11.2-Android11-LineageOS18.1-Magisk311.zip","SM-G5309W-R11.2/Packages",561898391,"5f577a6470e6f1f358ef7d6b00201ef08e9b4f625e4cfe072ebb8d81551bbff1"),
("11.3-Lite","SM-G5309W-R11.3-Lite-Android11-LineageOS18.1-Magisk311.zip","work/r11lite",529228323,"a5076bdc4a2741825ff9dd18e528ecb4bae0096e3f27807fde2889c7766fc6e2"),
("11.4-Lite","SM-G5309W-R11.4-Lite-Android11-LineageOS18.1-Magisk311.zip","SM-G5309W-R11.4-Lite/Packages",576412935,"77bad748bad3bc4d503186e32bd7111893b5b9316507be328e9d084d5449e945")]
def load(n):
    return json.loads((L/n).read_text(encoding='utf8'))
def auth():
    require(is_ime and p.raw('get-state')=='device' and s('id -u')=='2000' and s('getprop ro.ctc.revision')=='11.4-Lite'
        and s('getprop sys.boot_completed')=='1' and s("am get-current-user")=='0','running system')
    hw()
    require(s("readlink -f /sdcard/Download")=='/storage/emulated/0/Download','download path')
    proof=load('installed.json')
    require(proof['rom']==new['rom'] and proof['system']==new['system'] and proof['boot']==new['boot']
        and load('ime-ondevice01.json')['committed'] and load('preview-final01.json')['removed'],'installed and tested')
def free():
    return int(s("df -k /data|tail -1").split()[3])
def items():
    for ver,fn,local,size,h in books:
        path=ROOT/local/fn
        require(path.is_file() and not path.is_symlink() and path.stat().st_size==size and filehash(path)==h,'local '+fn)
        target='/storage/emulated/0/Download/G5309W-R'+ver+'/'+fn
        yield dict(target=target,local=local+'/'+fn,size=size,sha256=h)
def checks(e):
    t=e['target']
    return (f"test -f '{t}' && test ! -L '{t}' && test \"$(readlink -f '{t}')\" = '{t}' && "
            f"test \"$(stat -c %s '{t}')\" = '{e['size']}' && test \"$(sha256sum '{t}')\" = '{e['sha256']}  {t}'")
def preflight():
    auth()
    require(not (L/'clean-start.json').exists(),'already started')
    entries=list(items())
    r=dict(utc=stamp(),id=bootid(),before=free(),entries=entries)
    for e in entries:
        print(stamp(),'match',e['local'],flush=True)
        require(s(checks(e)+' && echo YES || echo NO',timeout=165)=='YES','phone check')
    log('clean-verified.json',r)
    print(stamp(),sum(e['size'] for e in entries),'bytes verified on both sides',flush=True)
def clear():
    auth()
    r=load('clean-verified.json')
    require(r['id']==bootid() and r['entries']==list(items()),'check manifest')
    started=L/'clean-start.json'
    if not started.exists():log(started.name,r)
    require(load(started.name)==r,'previous attempt binding')
    for i,e in enumerate(r['entries']):
        proof='clean-removed-'+str(i)+'.json'
        t=e['target']
        if (L/proof).is_file():
            require(load(proof)['entry']==e and s(f"test ! -e '{t}' && echo ABSENT")=='ABSENT','unexpected new file')
            continue
        require(bootid()==r['id'] and s("id -u")=='2000','connection')
        print(stamp(),'recheck before removal',e['local'],flush=True)
        require(s(checks(e)+f" && rm '{t}' && test ! -e '{t}' && echo DONE || echo STOP",timeout=170)=='DONE','removal stopped')
        log(proof,dict(utc=stamp(),entry=e))
    s('sync')
    time.sleep(2)
    for e in r['entries']:require(s("test ! -e '"+e['target']+"' && echo YES")=='YES','post-check')
    r.update(utc_after=stamp(),after=free())
    r['delta_KiB']=r['after']-r['before']
    log('clean-done.json',r)
    print(stamp(),'free KiB',r['before'],r['after'],r['delta_KiB'],flush=True)
if __name__=='__main__':{'confirm':preflight,'clear':clear}[sys.argv[1]]()

