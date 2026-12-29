"""AArch32-only 12L cold boot with fixed known inputs on disposable offline storage."""
from pathlib import Path
import shutil,subprocess as sp,sys,tempfile,re,json,os,gzip,hashlib,importlib.util
from raw_ext4 import Ext4
from vendor_lab.proof import check,sha,read,dump
from settings_lab.fix import candidate,path,new
from delta import change
lab=Path(os.environ['LAB'])
r=lab/'ctc12r2'
area=lab/'armv7-r3'
a=r/'archive01/demo'
provider=lab/'abi-dual/settings/patch01/settings.gz'
guest='4117ddce15330cd4f121250e1ccdb154de815fe498a0277e00e861ecdbcfc494'
board='c5104e5ca6e2cec9a8186483a0b377df04778d5978b2dd78370da3298e12b4dd'
manifest='/system/vendor/etc/vintf/manifest.xml'
program='/system/vendor/bin/hw/android.hardware.audio.service'
post='/system/etc/ctc-postboot.sh'
vm='4e142a752851276a5c8884a95667c6417c001a634fa277e00c011465da79c4d2'
route='939115e7378af3ea25bb2bdb32081c8c051efb05eb2dcf9319ec29feb133c3d9'
original='e4084cc5f3593de07d5b6baa3f66b88061b9b9c89f1c5e0303318f1f7081374b'
stock=area/'inventory01'
profiles=('control','declaration','isolated')
def omit_unused(e,platform,idx):
    report=area/'link01'/(platform+'.json')
    check(sha(report)=={'board':'01e19de1998763f373b8a1daabb8ae11e683a66e79167f0d4651e9ebac94ae3b',
                         'guest':'98e30497d9ff4b13583af347ca49d094e1f96c90373c4b3d61834d1b443cbf6d'}[platform],'runtime dependencies')
    x=read(report)
    names={'/system/vendor/lib/hw/android.hardware.soundtrigger@2.'+str(i)+'-impl.so' for i in range(4)}
    check(set(x['files'])==names and x['elf']==1419 and x['scanned']==idx['counts']['files']
          and not x['external'] and not x['shared'] and x['image']==(board if platform=='board' else guest),'optional adapters')
    for n in sorted(names):
        check(hashlib.sha256(e.read(n)).hexdigest()==x['files'][n]==idx['rows'][n]['sha256'],n)
        e.remove(n)
        check(not e.exists(n),n)
    real='/system/vendor/lib/hw/audio.primary.msm8916.so'
    check((platform=='board')==(real in idx['rows'])==e.exists(real),'R2 guest uses the default primary')
    for n in (program,real if platform=='board' else '/system/vendor/lib/hw/audio.primary.default.so',
              '/system/vendor/lib/hw/audio.bluetooth.default.so','/system/lib/android.hardware.soundtrigger@2.3.so'):
        check(hashlib.sha256(e.read(n)).hexdigest()==idx['rows'][n]['sha256'],n)
def declarations(data):
    import xml.etree.ElementTree as ET
    check(hashlib.sha256(data).hexdigest()=='a720dbe747bcf54c17ce135036abd5e493936d46d8d5f788f8ee374e23bdf885','manifest')
    text=data.decode()
    selected=[s for s in re.findall(r'    <hal format="hidl">.*?</hal>\n',text,re.S) if '<name>android.hardware.soundtrigger</name>' in s]
    check(len(selected)==1 and selected[0].count('<name>')==2,'SoundTrigger')
    new=change(text,selected[0],'')
    def services(x):return [ET.tostring(t) for t in ET.fromstring(x) if t.findtext('name')!='android.hardware.soundtrigger']
    check(services(text)==services(new) and len(ET.fromstring(text))==len(ET.fromstring(new))+1,'one optional HAL')
    return new.encode()
def write(temp,f,mode,platform='guest'):
    check(mode in profiles and platform in ('guest','board'),'test')
    check(sha(f)==(board if platform=='board' else guest),'parent')
    source=stock/(platform+'.json')
    check(sha(source)=={'board':'36c47dee0ba0f4f1d1e0d30896bd7d7b31feee5690e1a2806309865e05a5b758',
                       'guest':'e31faf21da1305989cd583a366f3a917893f7f0f0ec7f75ba7a44628b212af8f'}[platform],'baseline audit')
    idx=read(source)
    check(not any(idx['counts']['selected_shared'].values()) and not any('sound_trigger.primary.' in n for n in idx['rows']),'assets')
    candidate(temp,f,gzip.decompress(provider.read_bytes()),227428)
    e=Ext4(f,readonly=False)
    if mode!='control':e.replace(manifest,declarations(e.read(manifest)))
    if mode=='isolated':omit_unused(e,platform,idx)
    if platform=='guest':
        s=e.read(post)
        check(hashlib.sha256(s).hexdigest()=='10f83a1a7e39867c80067c86bcb899a604927f8681e5fe2a3977ba4b8d8f391d','probe')
        key='sync\necho CTC_LAB_PROBE_FINISHED\n'
        script=(Path(__file__).parent/'route.sh').read_text()
        if mode=='isolated':
            script=change(script,'        service check media.audio_policy',
                '        echo "audio_pid=$(pidof android.hardware.audio.service)"\n'
                '        echo "audioserver_pid=$(pidof audioserver)"\n        service check media.audio_policy')
        s=change(s.decode(),key,script+'\n'+key)
        sp.run(['bash','-n'],input=s.encode(),check=True)
        e.replace(post,s.encode())
    sp.run(['e2fsck','-fn',f],stdout=sp.DEVNULL,check=True)
    check(hashlib.sha256(Ext4(f).read(path)).hexdigest()==new,'settings')
    return dict(edited=e.edits,apk=new,system=sha(f),profile=mode,source=guest if platform=='guest' else board)
def driver():
    x=(a/'run_android_lab.py')
    check(sha(x)==original,'runner')
    s=x.read_text()
    key="    names=['identity.txt','issues.txt','display.txt','display.png','display.sha256']"
    s=change(s,key,key+"\n    names.append('route.txt')")
    key="            if a.ui_cycle:(drop/'UiCycle').write_text('1\\n')"
    s=change(s,key,"            shutil.copyfile(home/'Route.apk',drop/'Route.apk')\n            (drop/'Route.apk').chmod(0o644)\n"+key)
    return s
def run(case,idx,full=False):
    check(os.getuid()!=0 and re.fullmatch('[0-9]{2}',idx) and case in profiles,'workload')
    d=area/(case+idx)
    check(not d.exists() and not d.is_symlink() and d.resolve()==d,'output')
    x=r/'guest05/guest.ext4'
    check(sha(x)==guest and sha(a/'monitor_init.py')=='675c99e4130925cc7c059f7876d9d1ec2cc487e8cb9cfa38d38781f9f9e3d72a','base')
    check(shutil.disk_usage('/dev/shm').free>=2048*1024**2,'memory')
    d.mkdir()
    with tempfile.TemporaryDirectory(dir='/dev/shm') as td:
        t=Path(td);f=t/'system.ext4'
        shutil.copyfile(x,f)
        result=write(t,f,case)
        meta=read(a/'guest.json')
        check(meta['guest_system']==guest and meta['arch']=='arm' and meta['sha256']['system.ext4']==board,'target')
        for n in ['monitor_init.py','first.gz','TestInput.apk','WeichiARMv7.apk','Probe32.apk']:
            check(sha(a/n)==meta['sha256'][n],n)
            shutil.copyfile(a/n,t/n)
        shutil.copyfile(area/'virt02/zImage',t/'zImage')
        shutil.copyfile(area/'audio01/out/Route.apk',t/'Route.apk')
        check(sha(t/'zImage')==vm and sha(t/'Route.apk')==route,'VM inputs')
        (t/'run_android_lab.py').write_text(driver())
        meta['sha256']={p.name:sha(p) for p in t.iterdir()}
        meta['guest_system']=result['system']
        dump(t/'guest.json',meta);dump(d/'guest.json',meta);dump(d/'changes.json',result)
        env=dict(os.environ,QEMU_SHARE_DIR=os.environ['LHOST']+'/usr/share/qemu')
        flags=['--ui-cycle','--weichi','--ime'] if full else []
        print('Start ARMv7 guest',case,idx,'full',full,flush=True)
        sp.run([sys.executable,'-IBu',t/'run_android_lab.py',d/'run','--limit','2200','--multi','--apps',*flags],env=env,check=True)
        raw=(d/'run/console.log').read_bytes()
        check(not any(t in raw for t in (b'FATAL EXCEPTION',b'Fatal signal ',b'statx failed for ',b'ioctl 40046210',
              b'Kernel panic',b'ANR in ')),'guest faults')
        print('Finished',case,'volume index errors',raw.count(b'failed to set curve index'))
if __name__=='__main__':run(sys.argv[1],sys.argv[2],'--full' in sys.argv)

