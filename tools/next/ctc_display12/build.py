# SPDX-License-Identifier: Apache-2.0
"""Offline only. Bind one checked boot to one isolated display diagnostic filesystem."""
from pathlib import Path
import os, sys, json, shutil, tempfile, zipfile, subprocess, gzip
T=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(T/n) for n in ['ctc_display12','ctc_trial12','ctc_audio12','ctc_storage12']]+[str(T.parent)]
from install import setup,light
from rebuild import (Ext4,sha,digest,check,ACL,TIMER,HW1,SYSTEM,OLD_BOOT,LIB,NEW_HAL,TABLE,evidence,
    first,verify_boot,read_image,FOOT,android_id,HDR,pad,parse)
import ram_swap as z
from options import s
PW=Path(os.environ['WP'])
JAR=PW/'SM-G5309W-R11.4-Lite-HW1/Packages/SM-G5309W-R11.4-Lite-HW1-Android11-LineageOS18.1-Magisk311.zip'
ORIG='1acb87df77ab6c0af71410eff861cebcd1edfe1624065fba6d05465aa448981f'
PREV='3d6a2cd0c41ead8d7f0f371bdcaef17a41fa3bcacf062b8ffdbaeb2ff0c3f568'
C31='e5b847772c7b6a2b1e4f628b327a581a22a28f37139a7b1f13f3012e23e76e0e'
def fresh(dest):
    check(dest.resolve()==dest and os.getuid()!=0 and not dest.exists() and not dest.is_symlink(),'new destination')
    dest.mkdir(mode=0o700)
def start(tmp,main,kit,work,artifacts,dest,mdp_repair=False):
    fresh(dest)
    source=tmp/'go02/system.ext4'
    old=tmp/'go02/trial.bin'
    product=tmp/'daily05/system.img'
    check(sha(source)==ORIG and sha(old)==PREV and sha(product)==C31,'matched reference and product')
    check(sha(JAR)=='60adcb9ae56b89558e8f326b5a10789863736b7a94be32e050ab6b211304484a','HW1 package')
    with zipfile.ZipFile(JAR) as o: hw=o.read('boot.img')
    check(digest(hw)==HW1 and len(hw)==6512656,'original HW1')
    candidate=dest/'system.ext4'
    with source.open('rb') as reader,candidate.open('xb') as writer:shutil.copyfileobj(reader,writer,2**20)
    fs=Ext4(candidate,readonly=False)
    ref=Ext4(source)
    daily=Ext4(product)
    # Carry the RAM-only swap settings of the tested product. Keep the exit timer and isolation.
    before=fs.read(z.ODM)
    check(digest(before)=='828cf93df118805369e75d6e718a7e9f714ca47d57c72039dfe8a2e13ae541dc','ODM')
    for entry in [b'ro.config.zram.enabled=true\n',b'ro.config.zram.size=512\n']:
        check(before.count(entry)==1,'zram source')
        before=before.replace(entry,b'')
    check(daily.read(z.ODM)==before and daily.read(z.RC)==z.ACTION and daily.read(z.FSTAB)==z.CONF,'runtime configuration')
    check(fs.read(z.SEED)==daily.read(z.SEED) and b'ro.config.low_ram=true\n' in fs.read('/system/build.prop'),'low-ram')
    check(fs.read('/system/vendor/bin/init.qcom.post_boot.sh')==daily.read('/system/vendor/bin/init.qcom.post_boot.sh'),'standard late script')
    for base in ['/system/etc/init','/system/etc/init/hw','/system/vendor/etc/init','/system/vendor/etc/init/hw']:
        for n in fs.ls(base):
            if n.endswith('.rc'):check(not any(x.lstrip().startswith(b'swapon_all') for x in fs.read(base+'/'+n).splitlines()),'no double swap')
    for p in [z.ODM,z.RC,z.FSTAB]:
        fs.replace(p,daily.read(p),template=None if p==z.ODM else z.SEED)
        check(fs.read(p)==daily.read(p) and fs.meta(p)==daily.meta(p),'C3.1 zram parity')
    setup(fs,artifacts)
    if mdp_repair:
        import mdp
        report=mdp.apply(fs)
        (dest/'capabilities.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    identical=[light,'/system/bin/surfaceflinger','/system/vendor/bin/hw/android.hardware.graphics.composer@2.1-service',
        '/system/bin/screencap','/system/framework/services.jar','/system/framework/framework.jar','/system/product/overlay/CtcTimeout.apk']
    for p in identical:check(fs.read(p)==ref.read(p)==daily.read(p),'same Android display component '+p)
    check(fs.read(TABLE)==ref.read(TABLE) and digest(fs.read(LIB))==NEW_HAL and
        digest(fs.read('/system/bin/init'))==TIMER and evidence(fs)==evidence(ref) and len(fs.edits)==(9 if mdp_repair else 7),'timer, isolation and read-only firmware')
    subprocess.run(['e2fsck','-fn',candidate],check=True,stdout=subprocess.DEVNULL)
    system=sha(candidate)
    verified=work/'pair04/offline-only.bin'
    check(sha(verified)==OLD_BOOT and sha(tmp/'base.ext4')==SYSTEM,'reference')
    with tempfile.TemporaryDirectory(dir='/dev/shm') as private:
        stage=first(main,kit,Path(private)/'stage',system).read_bytes()
        out=[]
        verify_boot(verified.read_bytes(),Ext4(tmp/'base.ext4').read(TABLE),fs.read(TABLE),stage,verified_output=out)
    hp,ps,cp,tp=read_image(old.read_bytes())
    header,parts,cmd,tail=read_image(out[0])
    check(digest(ps[0])==ACL and parts[0]==(work/'bkernel01/zImage').read_bytes() and parts[2:]==ps[2:] and
        cmd==cp and tp==tail==FOOT and not parts[2],'preserve board')
    slots=[ps[0],*parts[1:]]
    h=list(header)
    h[1]=len(slots[0])
    h[13]=android_id(slots)+header[13][20:]
    trial=HDR.pack(*h)+out[0][HDR.size:2048]+b''.join(pad(d) for d in slots)+tail
    h2,p2,c2,t2=read_image(trial)
    check(h2==tuple(h) and slots==p2 and cmd==c2 and tail==t2 and len(trial)==6481936<len(hw),'size and board')
    check({i for i in range(len(hp)) if h2[i]!=hp[i]}<={3,13},'header fields')
    def files(payload):return {n:d for n,_,d in parse(gzip.decompress(payload[1]))}
    check(files(p2)=={**files(ps),'init':stage} and stage.count(system.encode())==1 and
        files(ps)['init'].count(ORIG.encode())==1 and ORIG.encode() not in stage,'only matched first stage')
    with (dest/'trial.bin').open('xb') as f:f.write(trial)
    board=dict(api=32,cpu_bits=32,system=system,kernel=ACL,boot=digest(trial),dt=digest(p2[3]),
        hw1=HW1,trial_extent=digest(trial+hw[len(trial):]),boot_size=len(trial),timer=TIMER,
        readonly_firmware=['/firmware','/firmware-modem'],first_stage=digest(stage),edits=fs.edits,
        display_unchanged=identical,c31=C31,previous=ORIG)
    (dest/'board.json').write_text(json.dumps(board,sort_keys=True,indent=2)+'\n')
    print('Matched board, timer, system, boot',system,digest(trial),len(trial),flush=True)
    return hw,trial
def pair(hw,trial,dest,mdp_repair=False):
    version='C5' if mdp_repair else 'C4'
    fresh(dest)
    s.FB=PW/'work/r114/fb/recovery.img'
    check(sha(s.H/'slots.py')=='2722fca4889b755143b9d18724a722d169e8eab0728c63c63c2ff23cd311d5f5','verified updater')
    check(sha(s.H/'slot.inc')=='1881d1244415279c978c429bcae4672509d47964bf862e3b328ff90b77406699','target guards')
    check(sha(s.FB)==s.fb_sha and digest(hw)==HW1 and len(trial)==6481936,'identity')
    n=len(trial)
    data=dict(extent=n,fb1=s.fb_sha,hw1_image=HW1,hw1_unchanged_tail=digest(hw[n:]),
        staged_image=digest(trial+hw[n:]),system=s.sys_sha)
    with tempfile.TemporaryDirectory(dir=dest) as md:
        root=Path(md)
        s.SYS=root/'system.img'
        with zipfile.ZipFile(JAR) as zf,zf.open('system.img') as src,s.SYS.open('xb') as o:
            shutil.copyfileobj(src,o,2**20)
        check(sha(s.SYS)==s.sys_sha,'exact baseline system')
        for label,prev,after in [('return',trial,hw[:n]),('trial',hw[:n],trial)]:
            stage=root/label
            stage.mkdir()
            (stage/'boot.img').write_bytes(after)
            code=s.source(label=='trial').replace('R11.4 Lite / '+('HW1 VIDC' if label=='trial' else 'Restore R11.4 Lite'),'12L '+version+' / display '+label)
            check('12L '+version+' / display '+label in code and 'R11.4 Lite system' in code,'label')
            exe=s.pkg.compile_updater(stage,code,s.header(prev,after))
            path=s.pkg.archive(stage,'CTC-12L-'+version+'-'+label+'.zip',exe,False)
            k=s.checks(stage,path,prev,after)
            check(k==20 and sha(s.SYS)==s.sys_sha,'updater trials')
            data[label]=dict(name=path.name,before=digest(prev),after=digest(after),package=sha(path),
                source=digest(code.encode()),updater=digest(exe),bytes=path.stat().st_size,checks=k)
            path.replace(dest/path.name)
            print('Passed',label,k,data[label]['package'],flush=True)
    (dest/'pair.json').write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
    print('report',sha(dest/'pair.json'))
if __name__=='__main__':
    check(len(sys.argv)==3 or sys.argv[3:]==['--rev11-mdp'],'argument')
    fix=len(sys.argv)==4
    root=Path(os.environ['TEMP56'])
    hw,trial=start(root/'tmp12',Path(os.environ['TOP12']),Path(os.environ['ACT']),
        Path(os.environ['L12']),root/'display-p2',root/sys.argv[1],fix)
    pair(hw,trial,root/sys.argv[2],fix)
