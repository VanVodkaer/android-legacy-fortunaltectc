"""Prepare exact temporary regular files for the second supervised sound test. No USB."""
from check_pair import *
import tarfile,zipfile
import roundtrip as r
from disks import W,D,env

def jar():
    return env('WP')/'SM-G5309W-R11.4-Lite-HW1/Packages/SM-G5309W-R11.4-Lite-HW1-Android11-LineageOS18.1-Magisk311.zip'

def prepare():
    check(os.getuid()!=0 and D.resolve()==D and D==Path(os.environ['CTC_LEGACY_LAB'])/'boot12_lab/audio-trial02','scratch')
    image=env('IMG')
    old=W/'pair04/offline-only.bin'
    audit=json.loads((W/'board-pass01/pair.json').read_text())
    row=audit['verified']
    check(audit['runs']==2 and audit['matched'] and audit['mount_negative_cases']==14 and audit['baseline']==SYSTEM and
          row['system']=='b431060224e5783d4b3eb54fccc148e1e9ac7fd30912b4308dd3f93c147abba3' and
          row['boot']['sha256']=='69261c9b9398b36e53f2f3f4d642ecc43c6b3eb3f8ddeb7136730788188504fd','offline checks')
    check(sha(old)==OLD_BOOT and sha(image)==SYSTEM and sha(jar())=='60adcb9ae56b89558e8f326b5a10789863736b7a94be32e050ab6b211304484a','inputs')
    info=json.loads((D.parent/'layout02/layout.json').read_text())
    for name in ['data','cache']:
        p=D/'layout02'/(name+'.ext4')
        check(sha(p)==info[name]['sha256'] and p.stat().st_size==info[name]['bytes'],'blank')
    target=D/'system.ext4'
    boot=D/'pair05.bin'
    check(not boot.exists() and not target.exists(),'new target')
    kit=env('ACT')
    orig=Ext4(image)
    old_fs=orig.read(TABLE)
    fstab,negative=check_mounts(old_fs,(kit/'startup'/AP/'system/vendor/etc/fstab.qcom').read_bytes())
    check(negative==14 and digest(orig.read(LIB))==DIAGNOSED,'conditions')
    validate_mounts(fstab)
    lib=(W/'check-firmware01'/SONAME).read_bytes()
    check(digest(lib)==NEW_HAL,'HAL')
    with tempfile.TemporaryDirectory(dir='/dev/shm') as td:
        tmp=Path(td)
        disk=tmp/'checked.ext4'
        with image.open('rb') as inp,disk.open('xb') as out:
            shutil.copyfileobj(inp,out,2**20)
        check(sha(disk)==SYSTEM,'scratch disk')
        fs=Ext4(disk,readonly=False)
        fs.replace(TABLE,fstab)
        fs.replace(LIB,lib)
        check(evidence(fs)==audit['dependencies'] and fs.edits==row['edits'] and fs.read(TABLE)==fstab and fs.read(LIB)==lib,'scope')
        stage2=digest(fs.read('/system/bin/init'))
        check(stage2=='0e596e681474f225d0beb251f3f0f2cdcf173c62b0cd41d1966d4c649c0c67b4','timer')
        subprocess.run(['e2fsck','-fn',disk],check=True,stdout=subprocess.DEVNULL)
        check(sha(disk)==row['system'],'pair system')
        stage=first(env('TOP12'),kit,tmp/'stage',row['system'])
        check(sha(stage)==row['first_stage'],'boot program')
        payload=[]
        check(verify_boot(old.read_bytes(),old_fs,fstab,stage.read_bytes(),verified_output=payload)==row['boot'],'boot')
        with zipfile.ZipFile(jar()) as z:hw=z.read('boot.img')
        trial=payload[0]
        check(digest(hw)==r.hw_digest and len(hw)==6512656 and len(trial)==6481936,'extents')
        extent=trial+hw[len(trial):]
        with disk.open('rb') as inp,target.open('xb') as out:shutil.copyfileobj(inp,out,2**20)
        with boot.open('xb') as out:out.write(trial)
        check(sha(target)==row['system'] and sha(boot)==row['boot']['sha256'],'staged')
        board=dict(system=sha(target),kernel=row['boot']['kernel'],boot=sha(boot),trial_extent=digest(extent),stage2=stage2,hw1=digest(hw),
                   readonly=['/firmware','/firmware-modem'],boot_size=len(trial),preserves_hw1_tail=len(hw)-len(trial),cpu_bits=32)
        (D/'board.json').write_text(json.dumps(board,indent=2)+'\n')
        print('Verified',board['trial_extent'])
if __name__=='__main__':prepare()
