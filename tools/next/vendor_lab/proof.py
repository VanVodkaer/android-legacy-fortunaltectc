"""Extract public, machine-checkable facts from the local synthetic VM runs."""
from pathlib import Path
import hashlib,sys,os,json,re,struct,subprocess as sp
def sha(f):
    with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def read(f):return json.loads(f.read_bytes())
def dump(f,d):
    with f.open('x',encoding='utf8',newline='\n') as out:json.dump(d,out,ensure_ascii=False,sort_keys=True,indent=2);out.write('\n')
def check(v,what):
    if not v:raise ValueError(what)
def extract(raw):
    prefixes=('GUEST ','NATIVE word=','ZRAM synthetic_pages=','CROSS_DISKS ','CROSS_PROFILE ','BINDER_PAIR ','ANDROID read_only=',
       'BIONIC_LOAD ','BIONIC_SUMMARY ','EGL_LOAD ','EGL_DRIVER_TEST ','VENDOR_LINKER_LIST ','CAMERA_DAEMON_LINKER_LIST ',
       'ANDROID_ART ','RESULT ','TEST_LOAD ','LOAD_ERROR ','CANNOT LINK EXECUTABLE ','[host] virtual CPU halted')
    lines=raw.decode('utf8','replace').splitlines()
    out=[s for s in lines if s.startswith(prefixes)]
    lookups=[s.strip().split(' (0x')[0] for s in lines if '=> /apex/com.android.i18n/lib/libandroidicu.so' in s]
    out+=['I18N_PATH '+s for s in lookups]
    check(not any('Kernel panic' in s for s in lines),'kernel')
    return '\n'.join(out)+'\n'
expect={'vendor':(7,4),'dependencies':(9,8),'adapted':(12,8),'path-control':(12,6),'single':(12,8)}
def verify_text(profile,data):
    a,b=expect[profile]
    passed=a==12 and b==8
    lines=data.splitlines()
    for fixed in ['GUEST 3.10.28-ctc64-rev11-lab aarch64 cpus=4','NATIVE word=64 binder=8 ok=1',
        'NATIVE word=32 binder=8 ok=1','ZRAM synthetic_pages=512 bytes=2097152 PASS',
        'ANDROID read_only=1 arch=64 apex=/g/system/apex','BINDER_PAIR client=32 service=64 transactions=128 bytes=261390 PASS',
        'BINDER_PAIR client=64 service=32 transactions=128 bytes=261390 PASS',
        'ANDROID_ART vm=Dalvik version=2.1.0 os.arch=armv8l bits=32 result=2096128 PASS',
        'ANDROID_ART vm=Dalvik version=2.1.0 os.arch=aarch64 bits=64 result=2096128 PASS',
        'BIONIC_SUMMARY ok='+str(a)+' total=12','EGL_DRIVER_TEST failed=0','RESULT '+('PASS' if passed else 'FAILURE')]:
        check(lines.count(fixed)==1,(profile,fixed))
    check(len([s for s in lines if s.startswith('CROSS_PROFILE '+profile+' ')])==1,'mode')
    one=profile in ('single','path-control')
    check(('CROSS_DISKS single=/dev/vda mode=readonly' in lines)==one,profile)
    def filt(s):return [r for r in lines if r.startswith(s)]
    images=set(s.split()[1] for s in filt('TEST_LOAD '))
    check(len(images)==12 and len(filt('BIONIC_LOAD '))==a and len(filt('LOAD_ERROR '))==12-a,'samples')
    check({s.split()[1].rstrip(':') for s in filt('BIONIC_LOAD ')+filt('LOAD_ERROR ')}==images,'covered')
    egl={s.split()[1] for s in filt('EGL_LOAD ') if s.endswith(' OK')}
    check(len(egl)==7 and all(s.startswith('/vendor/lib/egl/') for s in egl),'EGL')
    services=filt('VENDOR_LINKER_LIST ')+filt('CAMERA_DAEMON_LINKER_LIST ')
    check(len(services)==8 and sum(s.endswith('failed=0') for s in services)==b and sum(s.endswith('failed=1') for s in services)==8-b,'service checks')
    if profile=='path-control':
        check(data.count('library "libandroidicu.so" not found')==2,'search-path control')
    if passed:
        check(len(filt('I18N_PATH '))==2 and len(filt('CANNOT LINK EXECUTABLE '))==0,'APEX search path')
        check(sum(' HMI=1 RIL_Init=0 OK' in s for s in lines)==8 and sum(' HMI=0 RIL_Init=1 OK' in s for s in lines)==2,'entry points')
    return dict(profile=profile,modules=a,programs=b,adreno=len(egl),single_disk=one,success=passed)
def save(d,out):
    from shutil import copyfile
    out.mkdir(parents=True)
    for name in ['boot.json','init.c']:copyfile(d/name,out/name)
    desc=read(out/'boot.json')
    check(desc['cpio']==sha(d/'initramfs.gz') and desc['source']==sha(out/'init.c') and desc['program']==sha(d/'root/init'),'boot')
    text=extract((d/'console.log').read_bytes())
    (out/'excerpt.txt').write_text(text,encoding='utf8',newline='\n')
    summary=verify_text(desc['profile'],text)
    dump(out/'case.json',dict(observed=summary,serial_sha256=sha(d/'console.log')))
    return summary
def desktop(d,out):
    check(os.name=='posix' and os.getuid()!=0,'WSL')
    out.mkdir(parents=True)
    from frame import png
    text=(d/'console.log').read_text(errors='replace')
    status=['CTC_BOOTCOMPLETE=1','CTC_DESKTOP_TOUCH_OK','CTC_DESKTOP_EXIT=0','CTC_LAB_PROBE_FINISHED']
    check(all(s in text for s in status) and not any(s in text for s in ['Kernel panic','FATAL EXCEPTION','CANNOT LINK EXECUTABLE',
          'Fatal signal','Mismatched fingerprints']),'desktop')
    identity={}
    for file in ['identity.txt','desktop.xml']:
        b=sp.check_output(['debugfs','-R','cat /local/tmp/ctc-lab/'+file,d/'data.ext4'],stderr=sp.DEVNULL)
        check(len(b)>512,file)
        (out/file).write_bytes(b)
        identity[file]=sha(out/file)
    for file,name in [('interactive','initial'),('last','maximum')]:
        raw=(d/(file+'.ppm')).read_bytes()
        (out/(name+'.png')).write_bytes(png(raw))
    log=d.with_suffix('.log').read_text()
    check('QMP absolute touch sent' in log and 'PASS DISPLAY 544 960' in log and sha(d/'last.ppm') in log,'display')
    (out/'states.txt').write_text(log)
    ram=list(map(int,re.search(r'CTC_RAM_KIB (\d+) (\d+) (\d+)',text).groups()))
    dump(out/'desktop.json',dict(markers=status,identity=identity,ram=ram,raw=sha(d/'last.ppm'),console=sha(d/'console.log'),
            page_warnings=text.count('page allocation failure:'),fresh=True))
if __name__=='__main__':
    if sys.argv[1]=='desktop':desktop(*map(Path,sys.argv[2:]))
    elif sys.argv[1]=='cases':
        dest=Path(sys.argv[2])
        for node in sys.argv[3:]:print(save(Path(node),dest/node))
    else:raise SystemExit('desktop or cases')

