"""One-shot, operator-controlled Rev11 FB1 boot trial. No recovery, system or data partition flashing."""
from pathlib import Path
import sys,re,time,subprocess,json,zipfile
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here.parent),str(here.parent/'ctc11b')]
from phone11 import p,s,hw,ready,readback,W,stamp,require,sha256,read_image
from check_phone import filehash
L=W/'r115'
FB=(W/'r114/fb/recovery.img').read_bytes()
def load(n):return json.loads((L/n).read_text(encoding='utf8'))
def write(n,r):
    with (L/n).open('x',encoding='utf8') as f:json.dump(dict(utc=stamp(),**r),f,indent=2)
rom='b1f67c95a1eb0cbcd5b544968aee13326dfa2974990e764f4e0c27fd38772c42'
fb='5dae41ee7ecd3838fab280219dc22c2832a924552285de26bb081a6f8d920779'
SHA=['0fff5baefe8059d465075182f20b183ea56e750dbbbb415f0d3197a8ce599580',
     '1e5f0b3ab787936d43b7d952a78f6c714a91693edf069e8964850429dc7291d6']
ZIP=['e1fc36fb1d30c889a70dd547bc070e2532bf908d67c4c23adc59c2c442556f80',
     '733424935fd9438cac6237589640ecc40acb08c4b8c083016b83c540b386dceb']
expected=load('audit01.json')
require(sha256(FB)==fb and expected['kernel']=='1781465282cd9a3800f3c944a5fe8126852de04627e27e15c371501648eec397','local')
names=['HW1-RestoreLite','HW1-Install']
apps=[];images=[];binary=[]
for j,n in enumerate(names):
    info=load(n+'.json')
    name='SM-G5309W-R11.4-Lite-'+n+'-BootOnly.zip'
    app=L/name
    require(info['tests']==20 and filehash(app)==ZIP[j]==info['sha256'] and info['zip']==name and
        info['system']==rom and info['fb1']==fb and info['from']==SHA[1-j] and info['to']==SHA[j],'identity')
    with zipfile.ZipFile(app) as z:
        require(z.testzip() is None and len(z.namelist())==3,'zip')
        x=z.read('boot.img');bin=z.read('META-INF/com/google/android/update-binary')
        require(sha256(x)==SHA[j] and sha256(bin)==info['installer'],'contents')
        images.append(x);apps.append(app);binary.append(bin)
require(read_image(images[0])[1][3]==read_image(images[1])[1][3] and
    sha256(read_image(images[1])[1][0])==expected['kernel'],'board')
def bid():
    a=s('cat /proc/sys/kernel/random/boot_id',timeout=7)
    require(re.fullmatch(r'[a-f0-9-]{36}',a),'boot id')
    return a
def keys():
    require(s('cat /sys/class/sec/sec_key/sec_key_pressed /sys/class/sec/sec_powerkey/sec_powerkey_pressed').split()==['0','0'],'hardware key down')
def local():
    print('Verified pair',*(x.name for x in apps),flush=True)
def prep():
    require(p.raw('get-state')=='device' and s('id -u')=='2000','Android ADB')
    hw()
    require(s('getprop ro.ctc.revision;getprop sys.boot_completed;uname -m;getprop ro.zygote').splitlines()==['11.4-Lite','1','armv7l','zygote32'],'baseline')
    require(s("dumpsys telephony.registry|grep 'mCallState='|grep -cv 'mCallState=0' || true")=='0' and
        s("dumpsys media.camera|grep -c 'Device [01] is closed'")=='2' and
        s("ps -A -o NAME,ARGS|grep -c '^app_process.*com.genymobile.scrcpy.Server' || true")=='0','phone in use')
    keys()
    state=s("dumpsys power |grep -E 'mLastUserActivityTime=|mWakefulness='|head -2")
    idle=re.search(r'\((\d+) ms ago\)',state)
    require('mWakefulness=Asleep' in state or (idle and int(idle[1])>180000),'recent activity')
    require(int(s('df -k /data|tail -1').split()[3])>600000,'space')
    require('USB powered: true' in s('dumpsys battery'),'USB power')
    print('Android ready',state.splitlines()[0],flush=True)
def observe(ident,which):
    start=time.monotonic();last=None;events=[]
    for unused in range(230):
        if time.monotonic()-start>370:break
        try:
            st=p.raw('get-state',timeout=5)
            new=bid() if st in ('device','recovery') else ''
            detail=s('getprop ro.ctc.revision;getprop ro.twrp.version;getprop init.svc.zygote;getprop sys.boot_completed',8).split() if new else []
        except (RuntimeError,subprocess.TimeoutExpired):st,new,detail='offline','',[]
        cur=(st,new,detail)
        if cur!=last:
            last=cur
            sec=round(time.monotonic()-start,1)
            print(stamp(),sec,st,detail,flush=True)
            events.append([sec,st,detail])
        if new and new!=ident and (st=='recovery' and '3.7.0_9-0' in detail or st=='device' and '1' in detail):
            write(which+'.json',dict(id=new,events=events,state=st))
            return
        time.sleep(1.7)
    raise RuntimeError('Await USB/boot. No further automatic action.')
def enter():
    require(not (L/'enter.json').exists(),'already entered')
    prep()
    previous=bid()
    require(previous==json.loads((W/'r114/observed-afterfb.json').read_bytes())['complete']['id'],'unexpected intervening boot')
    require(load('full.json')['tests']>=38,'full installation tests')
    s('sync');time.sleep(2);keys();require(bid()==previous,'changed boot')
    require(s("dumpsys power|grep 'mWakefulness='")=='mWakefulness=Asleep','wait for idle display')
    require('mCallState=0' in s("dumpsys telephony.registry|grep 'mCallState='") and
            s("dumpsys telephony.registry|grep 'mCallState='|grep -cv 'mCallState=0' || true")=='0','phone busy')
    require(s("ps -A -o NAME,ARGS|grep -c '^app_process.*com.genymobile.scrcpy.Server' || true")=='0','scrcpy active')
    write('enter.json',dict(id=previous))
    p.raw('reboot','recovery-test',timeout=14)
    observe(previous,'arrival')
def check(j):
    ready(allow_our_request=False,expected_recovery=FB)
    require(s('uname -r')=='3.10.28-g5309w-r-twrp-fb' and s('getprop ro.boot.bootloader')=='G5309WKEU1AOI1','FB1')
    require(s('busybox readlink -f /tmp')=='/tmp' and s('busybox readlink -f /dev/block/bootdevice/by-name/fota')=='/dev/block/mmcblk0p18','paths')
    require(not re.search(r'mmcblk0p(?:16|17|24)\s|by-name/(?:boot|system|recovery)\s| /(system|system_root) ',s('cat /proc/mounts')),'unexpected mount')
    require(s("busybox grep ' /data ' /proc/mounts").startswith('/dev/block/bootdevice/by-name/userdata /data ext4 rw,'),'userdata')
    require(s('busybox readlink -f /data/media/0/Download')=='/data/media/0/Download','Download storage')
    require(s(readback(16,images[j]))==SHA[j],'unexpected boot contents')
    keys()
    print('Loaded FB1, boot',SHA[j][:12],flush=True)
def current():
    if p.raw('get-state')=='device':prep();return
    require(p.raw('get-state')=='recovery','device offline')
    i=0 if s(readback(16,images[0]))==SHA[0] else 1
    check(i)
sd='/data/media/0/Download/'+apps[0].name
ram='/tmp/ctc-hw1-'+ZIP[1][:12]
def path(j):return ram+'/'+apps[j].name
def put(a,b,h):
    require(s('if [ -L '+b+' ];then echo link;else echo ok;fi')=='ok','symlink')
    if not p.exists(b):p.raw('push',str(a),b,timeout=100)
    require(p.sha(b)==h and s('busybox readlink -f '+b)==b,'file')
def job(j):
    return f"""#!/sbin/sh
set -eu
cd {ram}
test "$(busybox sha256sum {path(j)}|busybox cut -d' ' -f1)" = {ZIP[j]}
test "$(busybox sha256sum {sd}|busybox cut -d' ' -f1)" = {ZIP[0]}
test "$( {readback(16,images[1-j])})" = {SHA[1-j]}
test "$( {readback(17,FB)})" = {fb}
echo INPUTS_OK
/sbin/twrp install {path(j)}
busybox sync
test "$( {readback(16,images[j])})" = {SHA[j]}
test "$( {readback(17,FB)})" = {fb}
echo HW1_VERIFIED
"""
def stage(j):
    check(1-j)
    if j==1:require(load('arrival.json')['id']==bid(),'arrival')
    if not p.exists(ram):s('busybox mkdir -m 700 '+ram)
    require(s('busybox readlink -f '+ram)==ram and not p.exists(ram+'/result-'+str(j)),'used')
    put(apps[0],sd,ZIP[0])
    put(apps[j],path(j),ZIP[j])
    exe=ram+'/verify-'+str(j)
    script=ram+'/run-'+str(j)
    for target,payload in [(exe,binary[j]),(script,job(j).encode())]:
        herepath=L/target.rsplit('/',1)[1]
        herepath.write_bytes(payload)
        put(herepath,target,sha256(payload))
    s('busybox chmod 700 '+exe+'; /sbin/sh -n '+script)
    print(stamp(),'Starting read-only check',flush=True)
    output=s(exe+' --check-target '+path(j),370)
    require('PASS  Read-only inspection. No writes.' in output,'check')
    print(stamp(),'Device preflight passed, no writes to boot.',flush=True)
    write('dry-'+str(j)+'.json',dict(id=bid(),passed=True,zip=ZIP[j],from_boot=SHA[1-j],system=rom,fb1=fb))
def commit(j):
    check(1-j)
    dry=load('dry-'+str(j)+'.json')
    require(dry['id']==bid() and dry['passed'] and dry['zip']==ZIP[j],'preflight')
    task=ram+'/run-'+str(j)
    result=ram+'/result-'+str(j)
    require(p.sha(task)==sha256(job(j).encode()) and p.sha(path(j))==ZIP[j] and p.sha(sd)==ZIP[0] and not p.exists(result),'checks')
    write('commit-'+str(j)+'.json',dict(id=bid()))
    print(stamp(),'Local transaction started. No reboot.',flush=True)
    s('cd '+ram+' || exit 1; /sbin/busybox nohup /sbin/busybox setsid /sbin/sh '+task+' </dev/null >'+result+' 2>&1 & echo PID=$!; busybox sleep 1')
    verify(j)
def verify(j):
    require(load('commit-'+str(j)+'.json')['id']==bid(),'same TWRP')
    result=ram+'/result-'+str(j)
    stop=time.monotonic()+400
    status=''
    while time.monotonic()<stop:
        a=s('busybox tail -c 3000 '+result)
        if a!=status:
            print(stamp(),a[-210:],flush=True);status=a
        if 'HW1_VERIFIED' in a:break
        if re.search(r'(?i)(failed|E[0-9][0-9]  |error installing)',a):break
        time.sleep(2)
    require(a.endswith('HW1_VERIFIED') and 'INPUTS_OK' in a,'inspect in TWRP')
    check(j)
    require(p.sha(sd)==ZIP[0],'rollback retained')
    write('verified-'+str(j)+'.json',dict(id=bid(),boot=SHA[j],fb1=fb,rollback=ZIP[0]))
def normal(j):
    check(j)
    previous=bid()
    require(load('verified-'+str(j)+'.json')['id']==previous and p.sha(sd)==ZIP[0],'verified boot')
    write('normal-'+str(j)+'.json',dict(id=previous))
    s('sync');p.raw('reboot',timeout=14)
    observe(previous,'returned-'+str(j))
if __name__=='__main__':
    op=sys.argv[1]
    steps={'local':local,'current':current,'enter':enter,'stage':stage,'commit':commit,'verify':verify,'normal':normal}
    if op in ('local','current','enter'):steps[op]()
    else:
        require(len(sys.argv)==3 and sys.argv[2] in ('1','0'),'explicit direction')
        steps[op](int(sys.argv[2]))
