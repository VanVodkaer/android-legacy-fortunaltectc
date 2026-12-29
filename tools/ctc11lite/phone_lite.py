"""SM-G5309W Rev11, TWRP-only in-place R11.2 -> 11.3-Lite. Explicit steps.
Transfers are finished and checked locally before TWRP may write anything.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ctc11b'))
from stage11 import *
import hashlib,subprocess,os
rev=os.getenv('CTC_LITE_BUILD','11.3-Lite')
require(rev in ('11.3-Lite','11.4-Lite'),'known revision')
is_ime=rev=='11.4-Lite'
L=ROOT/('work/r114' if is_ime else 'work/r11lite')
new=json.loads((L/'tested.json').read_text())
lite_hash='4fc120c9f7bbb0904a9dc0055ad986ed41a6fffb6f919b8a60e8537376efd1b4'
prev_hash=lite_hash if is_ime else info['system']
require(new['tests']>=38 and new['boot_match_skips_write'] and new['boot']==info['boot'] and
        new['system']==('b1f67c95a1eb0cbcd5b544968aee13326dfa2974990e764f4e0c27fd38772c42' if is_ime else lite_hash) and
        new['rom']==('77bad748bad3bc4d503186e32bd7111893b5b9316507be328e9d084d5449e945' if is_ime else 'a5076bdc4a2741825ff9dd18e528ecb4bae0096e3f27807fde2889c7766fc6e2'),'unexpected payload')
name=new['zip']
require(re.fullmatch('[a-zA-Z0-9.-]+',name),'filename')
src=L/name
folder='/data/media/0/Download/G5309W-R'+rev
remote=folder+'/'+name
check=SD+'/'+CHECK.name
tag='/tmp/ctc-lite-'+new['rom'][:14]
def bootid():
    n=s('cat /proc/sys/kernel/random/boot_id')
    require(re.fullmatch('[0-9a-f-]{36}',n),'boot id')
    return n
def log(n,o):
    (L/n).write_text(json.dumps(o,indent=2,sort_keys=True,ensure_ascii=False)+'\n',encoding='utf-8')
def validate():
    ready()
    identify(rootname)
    require(not re.search(r'mmcblk0p24\s|by-name/system\s| /(system|system_root) ',s('cat /proc/mounts')),'mounted system')
    require(s("busybox grep ' /data ' /proc/mounts").startswith('/dev/block/bootdevice/by-name/userdata /data ext4 rw,'),'userdata')
    require(s('busybox readlink -f /data/media/0/Download')=='/data/media/0/Download','download link')
    require(s('getprop ro.boot.bootloader')=='G5309WKEU1AOI1','bootloader')
def capture():
    validate()
    report={'utc':stamp(),'id':bootid(),'twrp':s('getprop ro.twrp.version'),'boot':info['boot'],
      'reason':s('cat /proc/reset_reason'),'reset_value':s('cat /sys/module/sec_debug/parameters/reset_reason'),
      'uptime':s('cat /proc/uptime').split()[0],
      'blank':s('cat /sys/class/leds/lcd-backlight/brightness'),
      'keys':s('cat /sys/class/sec/sec_key/sec_key_pressed /sys/class/sec/sec_powerkey/sec_powerkey_pressed').splitlines(),
      'pmic_rtc':s('cat /sys/class/rtc/rtc0/date'),'key_pending':False,
      'empty_request':True,'cache_commands':False,
      'free_KiB':int(s('busybox df -k /data |busybox tail -n 1').split()[-3]),
      'twrp_backlight_events':s("busybox grep -e '^I:TWFunc::Set_Brightness:' /tmp/recovery.log |busybox tail -10").splitlines(),
      'startup':s('busybox head -6 /proc/boot_stat').splitlines()}
    for f in ['boot_reason','system_boot_reason','last_boot_time_utc','boot_complete']:
        report[f]=int(s('busybox stat -t /data/misc/bootstat/'+f).split()[12])
    file='arrival-'+report['id']+'.json'
    if not (L/file).exists():log(file,report)
    print(stamp(),'observed TWRP',report['id'],report['free_KiB'],'KiB available',flush=True)
def source():
    require(src.stat().st_size==new['bytes'] and filehash(src)==new['rom'],'local hash')
    with zipfile.ZipFile(src) as z:
        require(z.getinfo('system.img').file_size==1468006400 and sha256(z.read('boot.img'))==new['boot'] and
            sha256(z.read('META-INF/com/google/android/update-binary'))==new['installer'],'local ZIP')
def upload():
    source()
    capture()
    require(p.sha(check)==files['check'][1] and s('busybox readlink -f '+check)==check,'probe')
    require(int(s('busybox df -k /data |busybox tail -n 1').split()[-3])>1250000,'storage')
    if not p.exists(folder):
        s('mkdir '+folder+' && busybox chown 1023:1023 '+folder+' && chmod 775 '+folder)
    require(s('busybox readlink -f '+folder)==folder,'staging directory')
    if not p.exists(remote):
        tmp=folder+'/.lite-'+secrets.token_hex(8)+'.part'
        require(not p.exists(tmp),'temporary name')
        print(stamp(),'transfer',src.stat().st_size,flush=True)
        p.raw('push',str(src),tmp,timeout=480)
        require(p.sha(tmp)==new['rom'],'transfer failed')
        s('test ! -e '+remote+' && busybox chown 1023:1023 '+tmp+' && chmod 664 '+tmp+' && busybox mv '+tmp+' '+remote+' && busybox sync')
    else:require(p.sha(remote)==new['rom'],'unexpected copy on device')
    require(s('busybox readlink -f '+remote)==remote and int(s('busybox ls -ldn '+remote).split()[4])==new['bytes'],'remote path')
    log('staged.json',dict(utc=stamp(),id=bootid(),rom=new['rom'],path=remote))
    print(stamp(),'Verified phone transfer',new['rom'],flush=True)
def probe():
    validate()
    require(p.sha(check)==files['check'][1] and s('busybox readlink -f '+check)==check,'probe mismatch')
    output=s('/sbin/twrp install '+check,100)
    evidence=s('busybox tail -n 70 /tmp/recovery.log')
    mark='PASS  Read-only check. No partitions written.'
    require(mark in output and mark in evidence and 'Updater process ended with RC=0' in evidence,'read-only checks')
    log('probe.json',dict(id=bootid(),utc=stamp(),check=files['check'][1],result=mark))
    print(stamp(),mark,flush=True)
def verify():
    result=s('cat '+tag+'/install.log')
    evidence=s("busybox grep -E 'R11.[34]-Lite-Android11|Updater process|PASS  |Checking (system|boot).img|Writing (system|boot).img|Reading back|Boot matches|Partition map|Battery  |Unmounting System' /tmp/recovery.log | busybox tail -n 28")
    (L/'install.log').write_text(result+'\n=== recovery ===\n'+evidence+'\n',encoding='utf-8')
    require('PASS  System and Boot verified. Data untouched.' in result and result.endswith('CTC_LITE_OK'),'local install result')
    require('Boot matches, no boot write needed.' in result and 'Writing system.img' in result and 'Writing boot.img' not in result,'unexpected write')
    require('I:Updater process ended with RC=0' in evidence and 'PASS  System and Boot verified. Data untouched.' in evidence,'TWRP status')
    validate()
    print(stamp(),'TWRP verified, boot not written. Starting full independent readback.',flush=True)
    h=p.sha('/dev/block/mmcblk0p24')
    require(h==new['system'],'installed system is not identical')
    log('installed.json',dict(utc=stamp(),id=bootid(),rom=new['rom'],system=h,boot=info['boot'],
            recovery=sha256(recovery),boot_written=False,recovery_written=False,data_wipe=False))
    print(stamp(),'verified installed system bytes:',h,flush=True)
def wait():
    latest=''
    for tick in range(320):
        try:
            out=s('busybox tail -n 3 '+tag+'/install.log',30)
            if latest!=out:
                print(stamp(),out.replace('\n',' ')[-170:],flush=True);latest=out
            if p.exists(tag+'/done') or 'CTC_LITE_OK' in out:break
        except (subprocess.TimeoutExpired,RuntimeError):
            if tick>310:raise
        time.sleep(3)
    else:raise TimeoutError('inspect local installation status')
    verify()
def install():
    validate();source()
    for n in ('staged','probe'):
        r=json.loads((L/(n+'.json')).read_text())
        require(r['id']==bootid(),'different TWRP session')
    require(r['check']==files['check'][1],'wrong probe')
    before=json.loads((ROOT/('work/r11lite/installed.json' if is_ime else 'logs/readback-11b-pre-slim-26.json')).read_text())
    require(before['system']==prev_hash and before['boot']==info['boot'] and not p.exists(tag),'expected prior image and a fresh run')
    if is_ime:
        proof=json.loads((ROOT/'work/r11lite/ime-touch03.json').read_text())
        require(proof['committed'] and proof['removed'] and proof['revision']=='11.3-Lite','IME trial')
    require(s('busybox readlink -f '+remote)==remote,'payload path')
    require((L/('arrival-'+bootid()+'.json')).is_file(),'missing boot diagnosis')
    s('mkdir -m 700 '+tag)
    job=f'''#!/sbin/sh
set -eu
cd {tag}
export PATH=/sbin:/system/bin
trap 'echo finished > done' EXIT
test "$(busybox sha256sum {remote}|busybox cut -d' ' -f1)" = {new['rom']}
echo CTC_LITE_ZIP_LOCAL_OK
test "$(busybox sha256sum /dev/block/mmcblk0p24|busybox cut -d' ' -f1)" = {prev_hash}
echo CTC_LITE_PRIOR_OK
test "$( {readback(16,getimage(rootname))})" = {info['boot']}
test "$( {readback(17,recovery)})" = {sha256(recovery)}
/sbin/twrp install {remote}
busybox sync
test "$( {readback(16,getimage(rootname))})" = {info['boot']}
test "$( {readback(17,recovery)})" = {sha256(recovery)}
echo CTC_LITE_OK
'''
    local=L/'install-once.sh';local.write_bytes(job.encode())
    p.raw('push',str(local),tag+'/run.sh')
    require(p.sha(tag+'/run.sh')==sha256(job.encode()),'job hash')
    s('cd '+tag+' && /sbin/sh -n ./run.sh')
    print(stamp(),'starting verified local job. No reboot.',flush=True)
    s('cd '+tag+' || exit 1; /sbin/busybox nohup /sbin/busybox setsid /sbin/sh ./run.sh </dev/null >./install.log 2>&1 & echo PID=$!; busybox sleep 1')
    wait()
if __name__=='__main__':
    ops={'capture':capture,'upload':upload,'probe':probe,'install':install,'status':wait,'verify':verify}
    require(len(sys.argv)==2 and sys.argv[1] in ops,'step required')
    ops[sys.argv[1]]()

