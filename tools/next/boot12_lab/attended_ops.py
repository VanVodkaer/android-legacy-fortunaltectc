"""Operator-only functions for the single signed-off SM-G5309W. No actions on import.
Loaded by the attended session runner, with serial and private workspace outside this file.
"""
from pathlib import Path
import time, json, re, hashlib, os

def session_id():
    seed=sh('cat /proc/sys/kernel/random/boot_id')
    require(re.fullmatch('[0-9a-f-]{36}',seed),'runtime identity')
    return hashlib.sha256(seed.encode()).hexdigest()[:24]

def tail_ok():
    cmd='( busybox dd if=/dev/block/mmcblk0p16 bs=2048 skip=3180 count=1 2>/dev/null | busybox tail -c +17; busybox dd if=/dev/block/mmcblk0p16 bs=2048 skip=3181 2>/dev/null )'
    require(sh(cmd+'|busybox wc -c')=='7118832','tail length')
    require(sh(cmd+'|busybox sha256sum').split()[0]=='4181d70b5d6f620f1b8344dcf2a1f66ec8e50da7d88f82527dd92cfb37693aa9','tail contents')

def hw_layout():
    cmd='for m in /sys/block/mmcblk0/mmcblk0p*;do i=$(cat $m/partition);echo "$i $(cat $m/start) $(cat $m/size) $(busybox sed -n \'s/^PARTNAME=//p\' $m/uevent)";done | busybox sort -n | busybox sha256sum'
    require(sh(cmd).split()[0]=='6b44673e2e6c4352badfa6f12ea65eb7191f6c93515fe94da66e29bc73a172a1','27 partitions')
    require(sh('cat /sys/block/mmcblk0/size /sys/block/mmcblk0/queue/logical_block_size').split()==['15269888','512'],'disk')
    require(sh('busybox readlink -f /dev/block/bootdevice/by-name/boot;busybox readlink -f /dev/block/bootdevice/by-name/recovery').split()==['/dev/block/mmcblk0p16','/dev/block/mmcblk0p17'],'aliases')
    require(sh('cat /proc/device-tree/model').rstrip('\x00')=='Samsung FORTUNA PROJECT Rev11','board')

def records():
    r=json.loads((L/'run39/result.json').read_text())
    require(r.get('passed') and r['protected'] and r['boot'] and r['ready'] and r['consumed'] and r['system_unchanged'] and
            r['restart_target']=='recovery' and r['screen']==[540,960] and 478<=r['window_seconds']<=485 and
            len(r['clean_without_repair'])==4 and all(r['clean_without_repair'].values()),'full virtual lifecycle')
    negatives=json.loads((L/'matrix26.json').read_text())
    require(len(negatives)==len(set(z['case'] for z in negatives))==13,'negative tests')
    board=json.loads((L/'pair04/board.json').read_text())
    require(board['boot']==trial and board['trial_extent']==X and board['hw1']==HW and board['system']==files['system.ext4'][2] and
            board['stage2']=='0e596e681474f225d0beb251f3f0f2cdcf173c62b0cd41d1966d4c649c0c67b4' and
            board['kernel']=='586813a5cc60f62c7f5137beb5ef8b2b9b4664a7b93555f784bb569f26a36aa5','pair')
    require(digest(L/'pair04/offline-only.bin')==trial and digest(stg/G)==go['package'] and digest(stg/R)==ret['package'],'paired files')
def image_set(armed):
    require(child()=='266642','owned trial children')
    expect=set(files)|({'armed'} if armed else set())
    require(set(sh('busybox ls -A '+A).split())==expect,'trial folder')
    notes=(ROOT/'ctc12-hw1-transfer01.txt').read_text().splitlines()
    for name,(f,size,h) in files.items():
        v=meta(A+'/'+name,'regular','8180',0,size)
        require(sum(row.endswith(' verified '+name+' '+v[7]+' '+h) for row in notes)==1,'phone SHA and inode '+name)
        require(int(v[2])*512>=size,'physical space '+name)
    require(int(sh('busybox df -k /data|busybox tail -1').split()[-3])>=900000,'space')
    if armed:
        meta(A+'/armed','regular','8180',0,len(token))
        require(rh(A+'/armed')==hashlib.sha256(token).hexdigest(),'session marker')
token=b'CTC12-ARM32-CTC-G5309W-HW1-SESSION-1\n'

def authorize_files(forward):
    device();twidentity();hw_layout();tail_ok()
    safe_temp()
    download()
    if forward:records();before()
    else:after()
    z,tag,proof=(G,'away',go) if forward else (R,'return',ret)
    dry=ROOT/('ctc12-dry-'+tag+'-'+session_id()+'.json')
    a=json.loads(dry.read_text())
    require(a=={'ok':True,'package':proof['package'],'updater':proof['updater'],'revision':'HW1','stage':tag},'read-only preflight')
    require(rh(T+'/'+z)==proof['package'] and rh(T+'/'+tag)==proof['updater'],'RAM files')
    return z,tag,proof

def mark():
    authorize_files(True);image_set(False)
    path=ROOT/'ctc12-armed.txt'
    if not path.exists():path.write_bytes(token)
    require(path.read_bytes()==token,'token bytes')
    put(path,A+'/armed',hashlib.sha256(token).hexdigest())
    ok('busybox chmod 600 '+A+'/armed;busybox sync',80)
    image_set(True);print('One start prepared, boot unchanged')

def hashcmd(i,n):
    return '(busybox dd if=/dev/block/mmcblk0p%d bs=2048 count=%d 2>/dev/null;busybox dd if=/dev/block/mmcblk0p%d bs=16 skip=%d count=1 2>/dev/null)|busybox sha256sum|busybox cut -d" " -f1'%(i,n//2048,i,n//16-1)
def local_command(forward):
    z,tag,proof=(G,'away',go) if forward else (R,'return',ret)
    old,new=(HW,X) if forward else (X,HW)
    start=T+'/'+z
    checks=lambda path,d: 'test "$(busybox sha256sum '+path+' | busybox cut -d" " -f1)" = '+d+'\n'
    body='#!/sbin/sh\nset -eu\ncd '+T+'\n'
    body+=checks(start,proof['package'])+checks(S,ret['package'])
    if forward:body+=checks(A+'/armed',hashlib.sha256(token).hexdigest())
    match=lambda c,d:'test "$( '+c+')" = '+d+'\n'
    fb=match(hashcmd(17,12806160),go['recovery'])
    body+=match(hashcmd(16,6512656),old)+fb
    body+='echo INPUTS_OK\n/sbin/twrp install '+start+'\nbusybox sync\n'
    body+=match(hashcmd(16,6512656),new)+fb
    body+='echo CTC12_VERIFIED_'+tag+'\n'
    return body.encode('ascii')

def prepare_command(forward):
    z,tag,proof=authorize_files(forward)
    if forward:image_set(True)
    h=local_command(forward)
    src=ROOT/('ctc12-'+tag+'-local.sh')
    if not src.exists():src.write_bytes(h)
    require(src.read_bytes()==h,'local script')
    script=T+'/run-'+tag
    if sh('[ -f '+script+' ] && echo here')!='here':put(src,script,hashlib.sha256(h).hexdigest())
    require(rh(script)==hashlib.sha256(h).hexdigest(),'task integrity')
    ok('busybox chmod 700 '+script+';/sbin/sh -n '+script)
    print('Phone command syntax and inputs verified. No flash.')

def observe_transaction(forward):
    tag='away' if forward else 'return'
    log=T+'/result-'+tag
    deadline=time.monotonic()+420
    last=''
    while time.monotonic()<deadline:
        status=sh('busybox tail -c 3000 '+log).strip()
        brief=' '.join(s for s in status.splitlines() if re.search('INPUTS_OK|VERIFIED_|^.*PASS +Boot written|Reading the complete system|^.*Writing verified',s))
        if brief!=last:print(brief[-205:],flush=True);last=brief
        if status.endswith('CTC12_VERIFIED_'+tag):break
        if re.search(r'(?i)failed|error installing|E\d{3} ',status):raise RuntimeError('TWRP reported a failure. Keep Recovery open.')
        time.sleep(2)
    require(status.endswith('CTC12_VERIFIED_'+tag) and 'INPUTS_OK' in status,'incomplete, remain in TWRP')
    (after if forward else before)()
    tail_ok();twidentity();download()
    if forward:image_set(True)
    whole=rh('/dev/block/mmcblk0p16')
    record=dict(readback_verified=True,tail_verified=True,backup_recovery_same=True,boot_digest=whole,phase=tag)
    (ROOT/('ctc12-'+tag+'-verified.json')).write_text(json.dumps(record,indent=2))
    print('Verified full slot',whole,'TWRP and preserved suffix.')
def commit(forward):
    z,tag,proof=authorize_files(forward)
    if forward:image_set(True)
    script=T+'/run-'+tag
    require(rh(script)==hashlib.sha256(local_command(forward)).hexdigest(),'task')
    log=T+'/result-'+tag
    ok('test ! -e '+log+';test ! -L '+log+'; /sbin/sh -n '+script)
    ticket=ROOT/('ctc12-'+tag+'-'+session_id()+'.sent')
    with ticket.open('x') as f:f.write(proof['package'])
    print('FB1 boot-only job. No reboot.',flush=True)
    status=sh('cd '+T+' || exit 1; /sbin/busybox nohup /sbin/busybox setsid /sbin/sh '+script+
              ' </dev/null >'+log+' 2>&1 & echo PID=$!; busybox sleep 1')
    require('PID=' in status,'check manually')
    observe_transaction(forward)

