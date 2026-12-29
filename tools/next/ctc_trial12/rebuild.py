# SPDX-License-Identifier: Apache-2.0
"""Build a temporary, time-limited isolated test in private directories, no USB."""
from pathlib import Path
import sys, os, tempfile, json, shutil, subprocess, zipfile, argparse
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/d) for d in ['ctc_audio12','ctc_storage12']]
from check_pair import (Ext4, read_image, pad, android_id, HDR, FOOT, parse, OLD_BOOT,
    verify_boot, first, digest, sha, check, TABLE, LIB, NEW_HAL, SYSTEM, evidence, gzip)
from fit_check import check_one

TRIAL2='b431060224e5783d4b3eb54fccc148e1e9ac7fd30912b4308dd3f93c147abba3'
BOOT2='69261c9b9398b36e53f2f3f4d642ecc43c6b3eb3f8ddeb7136730788188504fd'
ACL='6933566619708a9e866438aeb0e1f389c0ee1af2ad4cd128be25eebead579295'
RRO='2a6812567b4184d8056ec6d108f201c289460f1b08abb96850ff16a2d23b889f'
TARGET='6c7350c87406a68524b8bbde14540c079f65ce19be95c06b3b00498654083e26'
TIMER='0e596e681474f225d0beb251f3f0f2cdcf173c62b0cd41d1966d4c649c0c67b4'
HW1='1e5f0b3ab787936d43b7d952a78f6c714a91693edf069e8964850429dc7291d6'
def session(tmp,main,kit,work,app,kernel,jar,dest):
    check(os.getuid()!=0 and dest.resolve()==dest and not dest.exists(),'fresh destination')
    dest.mkdir(mode=0o700)
    actual=tmp/'sound.ext4'
    boot2=tmp/'pair05.bin'
    verified=work/'pair04/offline-only.bin'
    original=work/'bkernel01/zImage'
    check(sha(actual)==TRIAL2 and sha(boot2)==BOOT2 and sha(tmp/'base.ext4')==SYSTEM,'verified inputs')
    check(sha(verified)==OLD_BOOT and sha(kernel)==ACL and sha(app)==RRO,'components')
    check(sha(jar)=='60adcb9ae56b89558e8f326b5a10789863736b7a94be32e050ab6b211304484a','baseline archive')
    with zipfile.ZipFile(jar) as z:hw=z.read('boot.img')
    check(digest(hw)==HW1 and len(hw)==6512656,'HW1')
    check(check_one(boot2.read_bytes(),kernel.read_bytes(),original.read_bytes())['new']==
          '6d45c5a69e7d2ad3cc79274ff7928d939951257ce40704ecbe48c54535978bf7','independent fit')
    src=Ext4(actual)
    ov='/system/product/overlay/'
    name=ov+'CtcTimeout.apk'
    apk='/system/priv-app/SettingsProvider/SettingsProvider.apk'
    check(not src.exists(name) and not src.exists(ov+'config/config.xml') and digest(src.read(apk))==TARGET,'product')
    disk=dest/'system.ext4'
    with actual.open('rb') as r,disk.open('xb') as o:shutil.copyfileobj(r,o,2**20)
    fs=Ext4(disk,readonly=False)
    template=ov+'NetworkStackOverlay.apk'
    fs.replace(name,app.read_bytes(),template=template)
    check(fs.meta(name)==src.meta(template) and digest(fs.read(name))==RRO and fs.meta(name)[:3]==('100644','0','0'),'RRO')
    check(fs.read(TABLE)==src.read(TABLE) and digest(fs.read(apk))==TARGET and
          digest(fs.read(LIB))==NEW_HAL and digest(fs.read('/system/bin/init'))==TIMER and
          evidence(fs)==evidence(src) and len(fs.edits)==1,'unchanged firmware and timer')
    subprocess.run(['e2fsck','-fn',disk],check=True,stdout=subprocess.DEVNULL)
    system=sha(disk)
    with tempfile.TemporaryDirectory(dir='/dev/shm') as private:
        stage=first(main,kit,Path(private)/'stage',system).read_bytes()
        out=[]
        verify_boot(verified.read_bytes(),Ext4(tmp/'base.ext4').read(TABLE),fs.read(TABLE),stage,verified_output=out)
    header,parts,cmd,tail=read_image(out[0])
    check(parts[0]==original.read_bytes() and tail==FOOT and not parts[2],'part identity')
    slots=[kernel.read_bytes(),*parts[1:]]
    h=list(header)
    h[1]=len(slots[0])
    h[13]=android_id(slots)+header[13][20:]
    trial=HDR.pack(*h)+out[0][HDR.size:2048]+b''.join(pad(d) for d in slots)+tail
    h2,p2,c2,t2=read_image(trial)
    hp,ps,cp,tp=read_image(boot2.read_bytes())
    check(h2==tuple(h) and p2==slots and cmd==c2==cp and tp==t2==tail and
          ps[2:]==p2[2:] and len(trial)<len(hw) and len(trial)>6400000,'fit')
    check({i for i in range(len(hp)) if h2[i]!=hp[i]}<={1,3,13},'header changes')
    def files(payload):return {n:d for n,_,d in parse(gzip.decompress(payload[1]))}
    check(files(p2)=={**files(ps),'init':stage} and stage.count(system.encode())==1,'session data')
    check(TRIAL2.encode() not in stage and files(ps)['init']!=stage and files(ps)['init'].count(TRIAL2.encode())==1,'old init')
    target=dest/'trial.bin'
    with target.open('xb') as f:f.write(trial)
    board=dict(cpu_bits=32,api=32,system=system,kernel=ACL,boot=sha(target),
       dt=digest(p2[3]),hw1=HW1,trial_extent=digest(trial+hw[len(trial):]),boot_size=len(trial),preserves_hw1_tail=len(hw)-len(trial),
       overlay=RRO,settings_provider=TARGET,timer=TIMER,first_stage=digest(stage),second_stage_unchanged=True,
       target_ms=30000,edits=fs.edits,readonly_firmware=['/firmware','/firmware-modem'])
    (dest/'board.json').write_text(json.dumps(board,indent=2,sort_keys=True)+'\n')
    print('system',system,'boot',board['boot_size'],board['boot'],'extent',board['trial_extent'])
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('tmp','main','kit','work','app','kernel','jar','dest'):p.add_argument(n,type=Path)
    session(**vars(p.parse_args()))
