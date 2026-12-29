"""TWRP-only, single recovery revision transition. Separate explicit actions.
No automatic reboot loops. Everything needed to write and read back lives in RAM.
"""
from phone_lite import *
from phone11 import hw
from watch_lite import details,watch
from recovery_trial import report as fb_report
import fb_job,pack_recovery_fb as pack
from pathlib import Path
import time,json,sys,re,subprocess
F=L/'fb'
require(is_ime and F==pack.D,'11.4 build context')
image=(F/'recovery.img').read_bytes()
curboot=getimage(rootname)
private=fb_job.folder
require(sha256(image)==fb_job.new_sha and sha256(recovery)==fb_job.old_sha and sha256(curboot)==fb_job.boot_sha and
   sha256((F/pack.file).read_bytes())=='2e3e8c9899b806ca0377f54905c5001f42b023ac62800b706369265fd592b566','expected package images')
def load(n):
    return json.loads((L/n).read_text(encoding='utf8'))
def expected(which):
    ready(expected_recovery=which)
    identify(rootname)
    require(s('getprop ro.boot.bootloader')=='G5309WKEU1AOI1','bootloader')
    require(not re.search(r'mmcblk0p17\s|by-name/recovery\s',s('cat /proc/mounts')),'recovery mounted')
    require(s("busybox readlink -f /tmp")=='/tmp','tmp')
    require(s("busybox readlink -f /dev/block/bootdevice/by-name/fota")=='/dev/block/mmcblk0p18','fota')
    require(s("busybox grep -E '^(I:Updater process ended|PASS  |Writing |Installing zip)' /tmp/recovery.log |busybox tail -2") in ('','I:Updater process ended with RC=0') or which==image,'unexpected concurrent operation')
def observe(old,label):
    start=time.monotonic()
    last=None
    first=False
    while time.monotonic()-start<360:
        try:
            state=p.raw('get-state',timeout=5)
            bid=bootid() if state in ('recovery','device') else None
        except (RuntimeError,subprocess.TimeoutExpired):state='offline';bid=None
        if last!=state:
            print(stamp(),round(time.monotonic()-start,2),state,flush=True)
            last=state
        if bid and bid!=old:
            if state=='device':
                print('Normal system, no automatic retry.',flush=True)
                return 3
            if not first:
                first=time.monotonic()
                try:fb_report(label+'-early')
                except (RuntimeError,subprocess.TimeoutExpired):pass
            if time.monotonic()-first>7:
                try:
                    if s('getprop ro.twrp.version')=='3.7.0_9-0':
                        fb_report(label)
                        return 0
                except (subprocess.TimeoutExpired,RuntimeError):pass
        time.sleep(1.5)
    raise TimeoutError('USB absent, inspect without reboot')
def enter():
    proof=load('installed.json')
    require(proof['rom']==new['rom'] and proof['system']==new['system'] and
       proof['boot']==sha256(curboot) and proof['recovery']==sha256(recovery),'observed prior')
    require(p.raw('get-state')=='device' and s('getprop sys.boot_completed')=='1' and s('getprop ro.ctc.revision')==rev,'current')
    hw()
    previous=bootid()
    require(previous==load('observed-start114.json')['complete']['id'] and load('ime-ondevice01.json')['committed']
       and load('preview-final01.json')['removed'],'completed R11.4 validation')
    require(s("dumpsys telephony.registry|grep 'mCallState=' |grep -cv 'mCallState=0' || true")=='0'
       and s("dumpsys media.camera|grep -c 'Device [01] is closed'")=='2' and s("dumpsys power|grep 'mWakefulness='")=='mWakefulness=Asleep','phone not idle')
    require(not (F/'entered.json').exists(),'no repeated entry')
    log('fb/entered.json',details('before-entering-recovery'))
    s('sync')
    print(stamp(),'Single controlled entry',flush=True)
    p.raw('reboot','recovery-test',timeout=13)
    return observe(previous,'prior')
def stage():
    expected(recovery)
    prev=load('panel-prior.json')
    require(prev['id']==bootid() and prev['id']!=load('fb/entered.json')['id'],'fresh TWRP')
    require(s('uname -r')=='3.10.28-g5309w-r-twrp' and not p.exists(private),'wrong kernel or job exists')
    require(int(s("busybox df -k /tmp |busybox tail -1").split()[-3])>=65000,'RAM space')
    require(s('cat /sys/class/sec/sec_key/sec_key_pressed /sys/class/sec/sec_powerkey/sec_powerkey_pressed').split()==['0','0'],'key down')
    require(load('fb/packed.json')['new']==sha256(image),'target hash')
    job=fb_job.job(len(curboot))
    (F/'install-local.sh').write_bytes(job.encode())
    s('mkdir -m 700 '+private)
    for src,n in [(W/'recovery.img','old.img'),(F/'recovery.img','new.img'),(F/'install-local.sh','run.sh')]:
        dst=private+'/'+n
        require(not p.exists(dst),'tmp exists')
        p.raw('push',str(src),dst,timeout=80)
        require(p.sha(dst)==filehash(src),'staging hash')
        s('chmod 600 '+dst)
    s('cd '+private+' && /sbin/sh -n run.sh')
    log('fb/staged.json',dict(id=bootid(),old=sha256(recovery),new=sha256(image),job=sha256(job.encode()),utc=stamp()))
    print(stamp(),'staged in RAM and verified',flush=True)
def commit():
    expected(recovery)
    record=load('fb/staged.json')
    require(bootid()==record['id'] and not (F/'commit.json').exists() and not p.exists(private+'/result'),'one job')
    for n,h in [('old.img',sha256(recovery)),('new.img',sha256(image)),('run.sh',sha256(fb_job.job(len(curboot)).encode()))]:
        require(p.sha(private+'/'+n)==h,'staged inputs')
    log('fb/commit.json',dict(id=bootid(),utc=stamp()))
    print(stamp(),'starting one RAM job, recovery only',flush=True)
    s('cd '+private+' || exit 1; /sbin/busybox nohup /sbin/busybox setsid /sbin/sh ./run.sh </dev/null >./result 2>&1 & echo PID=$!; busybox sleep 1')
    verify()
def verify():
    require(bootid()==load('fb/commit.json')['id'],'same recovery')
    for i in range(40):
        if p.exists(private+'/done'):break
        time.sleep(1)
    result=s('cat '+private+'/result')
    print(result[-480:],flush=True)
    require('INPUTS_OK' in result and 'RECOVERY_FB1_READBACK_OK' in result and result.endswith('UNCHANGED_BOOT') and
      'FAILED' not in result and p.exists(private+'/done'),'inspect before any reboot')
    expected(image)
    log('fb/verified.json',dict(id=bootid(),utc=stamp(),recovery=sha256(image),boot=sha256(curboot),bytes=len(image)))
    print(stamp(),'independent readback OK',flush=True)
def trial():
    expected(image)
    prior=load('fb/verified.json')
    require(bootid()==prior['id'] and prior['recovery']==sha256(image) and not (F/'trial.json').exists(),'one visit after verification')
    log('fb/trial.json',dict(id=bootid(),utc=stamp()))
    s('sync')
    p.raw('reboot','recovery-test',timeout=15)
    return observe(prior['id'],'updated')
def test(label):
    require(re.fullmatch('[a-z0-9-]+',label),'test label')
    expected(image)
    require(s('uname -r')=='3.10.28-g5309w-r-twrp-fb' and bootid()!=load('fb/trial.json')['id'],'new kernel')
    require(p.sha(check)==files['check'][1] and s('busybox readlink -f '+check)==check,'read-only ZIP')
    output=s('/sbin/twrp install '+check,80)
    require('PASS  Read-only check. No partitions written.' in output,'check failed')
    time.sleep(2)
    fb_report(label)
    status=load('panel-'+label+'.json')
    evidence=s("dmesg|busybox grep -E 'CTC fb0:|failed to call cmd_dma_tx|overlay.*failed|Unexpected IOMMU|timed out|Kernel panic|WARNING: CPU'|busybox tail -30")
    (F/('test-'+label+'.log')).write_text(evidence+'\n',encoding='utf8')
    log('fb/test-'+label+'.json',dict(id=bootid(),utc=stamp(),check=True,kernel=s('uname -r'),
         mdss=status['interrupt'],on=status['on'],brightness=status['panel_bl'],faults=status['total_faults'],timeouts=status['dsi_tx_failed'],
         submitted='CTC fb0: ION frame submitted to MDSS' in evidence))
    print(evidence[-430:],flush=True)
def normal():
    expected(image)
    previous=bootid()
    require(previous!=load('fb/trial.json')['id'] and not (F/'returned.json').exists(),'single normal return')
    log('fb/returned.json',dict(id=previous,utc=stamp()))
    s('sync')
    p.raw('reboot',timeout=14)
    return watch('afterfb',previous)
if __name__=='__main__':
    actions={'enter':enter,'stage':stage,'commit':commit,'verify':verify,'trial':trial,'test':test,'normal':normal}
    sys.exit(actions[sys.argv[1]](*sys.argv[2:]))

