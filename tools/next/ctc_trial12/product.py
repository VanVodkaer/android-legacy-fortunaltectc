# SPDX-License-Identifier: Apache-2.0
"""Assemble and audit the regular CTC 12L filesystem. No device access."""
from pathlib import Path
import os, re, hashlib, sys, json, subprocess as sp, shutil
base=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(base),str(base.parent),str(base/'ctc_audio12')]
from raw_ext4 import Ext4
from verify12 import propcheck,rescheck,files,FSTAB,SYSTEM
from check_pair import check,sha,digest,LIB,NEW_HAL
R3='6e5cc77779ac1d768e9d6b921bee1b9ded8ebbc606ad390f73e0aea1a477954e'
INIT='88442e1ccc769c7bce91e28d39e6e3c219458fff05bd2886552818aefadbbecc'
RRO='2a6812567b4184d8056ec6d108f201c289460f1b08abb96850ff16a2d23b889f'
APK='/system/priv-app/SettingsProvider/SettingsProvider.apk'
APKDIGEST='6c7350c87406a68524b8bbde14540c079f65ce19be95c06b3b00498654083e26'
KEY='/system/product/app/Fcitx5/Fcitx5.apk'
CAM='/system/product/app/Camera2/Camera2.apk'
def evidence(fs):
    links={}
    for name in ('mba.mbn','modem.mdt','modem.b00'):
        p='/system/etc/firmware/'+name
        q=fs.cmd('stat '+p).decode()
        target='/firmware-modem/image/'+name
        check('Type: symlink' in q and 'Fast link dest: "'+target+'"' in q,name)
        links[name]=target
    check('Type: directory' in fs.cmd('stat /firmware-modem').decode(),'mount point')
    rc=fs.read('/system/vendor/etc/init/hw/init.qcom.rc')
    check(b'write /sys/kernel/boot_adsp/boot 1' in rc and b'service vendor.rmt_storage ' in rc,'normal radio and ADSP')
    check('ro.radio.noril' not in vals(fs,'/system/build.prop'),'regular telephony')
    return links
def vals(fs,n):
    return {k.split('=')[0]:k.split('=',1)[1] for k in fs.read(n).decode().splitlines() if not k.startswith('#') and '=' in k}
def assemble(parent,lib,overlay,tool,out,*,ram=False,display=False,rev11_io=False):
    check(not display or ram,'board display edition requires low-RAM settings')
    check(not rev11_io or display,'Rev11 driver pack needs MDP and zRAM')
    rev='12L-C3.3' if rev11_io else '12L-C3.2' if display else ('12L-C3.1' if ram else '12L-C3')
    check(os.getuid()!=0 and not out.exists() and out.resolve()==out,'unprivileged, new folder')
    check(sha(parent)==R3 and sha(lib)==NEW_HAL and sha(overlay)==RRO,'pinned input')
    out.mkdir(mode=0o700)
    dst=out/'system.img'
    with parent.open('rb') as a,dst.open('xb') as b:shutil.copyfileobj(a,b,2**20)
    source=Ext4(parent)
    fs=Ext4(dst,readonly=False)
    check(sha(dst)==R3 and dst.stat().st_size==SYSTEM,'exact partition length')
    check(all(digest(fs.read(n))==h for n,h in files.items()),'R3 vendor inputs')
    check(digest(fs.read('/system/bin/init'))==INIT and b'CTC_SESSION' not in fs.read('/system/bin/init'),'stock second stage')
    propcheck(fs)
    ov='/system/product/overlay/'
    check(not fs.exists(ov+'config/config.xml') and digest(fs.read(APK))==APKDIGEST,'overlay target')
    fs.replace(ov+'CtcTimeout.apk',overlay.read_bytes(),template=ov+'NetworkStackOverlay.apk')
    fs.replace(LIB,lib.read_bytes())
    # Use the normal authenticated ADB configuration of the userdebug build.
    # Keep the standard setup wizard and key confirmation. No adb_keys installed.
    for n in ['/system/build.prop','/system/vendor/build.prop']:
        p=fs.read(n)
        check(p.count(b'persist.sys.usb.config=none\n')==1,'USB property')
        p=p.replace(b'persist.sys.usb.config=none\n',b'persist.sys.usb.config=adb\n')
        if n=='/system/build.prop':
            check(p.count(b'ro.build.shutdown_timeout=0\n')==1,'shutdown')
            p=p.replace(b'ro.build.shutdown_timeout=0\n',b'ro.build.shutdown_timeout=15\n')
            check(b'ro.radio.noril=' not in p and b'ro.ctc.channel=' not in p,'standard radios')
            p=p.rstrip()+b'\nro.ctc.channel='+rev.encode('ascii')+b'\n'
        fs.replace(n,p)
    check(len(fs.edits)==4 and digest(fs.read(APK))==APKDIGEST and digest(fs.read(ov+'CtcTimeout.apk'))==RRO,'edits')
    check(fs.meta(ov+'CtcTimeout.apk')==fs.meta(ov+'NetworkStackOverlay.apk') and fs.meta(LIB)==source.meta(LIB),'labels')
    check(all(digest(fs.read(n))==h for n,h in files.items()) and digest(fs.read(LIB))==NEW_HAL,'verified hardware binaries')
    memory=None
    if ram:
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        import ram_swap
        memory=ram_swap.apply(fs)
        check(len(fs.edits)==7,'exact product edits')
        for s in ('/system/etc/selinux/plat_sepolicy.cil','/system/vendor/etc/selinux/precompiled_sepolicy',
                  '/system/vendor/etc/selinux/vendor_sepolicy.cil','/system/etc/selinux/plat_property_contexts',
                  '/system/vendor/etc/selinux/vendor_property_contexts','/system/vendor/bin/init.qcom.post_boot.sh'):
            check(fs.read(s)==source.read(s),'unchanged '+s)
    if display:
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ctc_display12'))
        import mdp
        calibration=mdp.apply(fs)
        check(len(fs.edits)==9 and fs.read(mdp.POLICY)==source.read(mdp.POLICY),'targeted screen change')
        for trial_path in ('/system/etc/init/ctc-display.rc','/system/etc/ctc-screen.sh','/system/bin/ctc-gray','/system/vendor/bin/hw/ctc-led-read'):
            check(not fs.exists(trial_path),'no diagnostic components')
    if rev11_io:
        import rev11
        devices=rev11.apply(fs,tool)
        check(len(fs.edits)==12,'power, home selection and Go fix only')
    system=vals(fs,'/system/build.prop')
    check(system['ro.ctc.channel']==rev,'product revision')
    check(system['ro.adb.secure']==system['ro.secure']=='1' and not fs.exists('/system/etc/security/adb_keys'),'debug authentication')
    check(system['ro.build.shutdown_timeout']=='15' and system['persist.sys.timezone']=='Asia/Shanghai','power and region')
    table=fs.read(FSTAB).decode()
    mounts=[q.split() for q in table.splitlines() if q.startswith('/')]
    check('loop' not in table and {q[1] for q in mounts if q[3].startswith('ro,')}=={'/system','/firmware','/firmware-modem'},'native partitions')
    check(all(any(q[0]=='/dev/block/bootdevice/by-name/'+dev and q[1]==where and q[2]=='ext4'
             for q in mounts) for dev,where in [('system','/system'),('userdata','/data'),('cache','/cache')]),'storage')
    rc=fs.read('/system/vendor/etc/init/hw/init.qcom.rc')+fs.read('/system/vendor/etc/init/rild.rc')
    services=['vendor.ril-daemon','vendor.ril-daemon2','vendor.qmuxd','vendor.hciattach','wcnss-service','vendor.config_bt_addr']
    check(all(('service '+s+' ').encode() in rc for s in services),'radio services')
    check(not fs.exists('/system/priv-app/FMRadio/FMRadio.apk') and not fs.exists('/system/app/GcamGo/GcamGo.apk'),'Lite selection')
    apps={p:digest(fs.read(p)) for p in [KEY,CAM]}
    check(len(fs.read(KEY))>40_000_000 and apps=={p:digest(source.read(p)) for p in apps},'keyboard and camera')
    board=propcheck(fs)
    region=rescheck(fs,tool)
    check(sha(parent)==R3,'input changed')
    sp.run(['e2fsck','-fn',dst],check=True,stdout=sp.DEVNULL)
    details=fs.cmd('stats').decode()
    free=int(re.search(r'Free blocks:\s+(\d+)',details)[1])*4096
    check(free>100*2**20,'filesystem headroom')
    report=dict(source=R3,system=sha(dst),size_bytes=dst.stat().st_size,free_bytes=free,overlay=RRO,
        services=services,apps=apps,boot_timeout=False,second_stage=INIT,hardware=files,dependencies=evidence(fs),
        audio=NEW_HAL,edits=fs.edits,props=board,region=region)
    if ram:report.update(memory=memory,channel=rev)
    if display:report.update(display=calibration)
    if rev11_io:report.update(devices=devices)
    (out/'system.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(report['system'],free)
if __name__=='__main__':
    check(len(sys.argv)>=6 and sys.argv[6:] in ([],['--ram'],['--ram','--rev11-mdp'],['--ram','--rev11-mdp','--rev11-io']),'arguments')
    assemble(*[Path(q) for q in sys.argv[1:6]],ram=len(sys.argv)>=7,display=len(sys.argv)>=8,rev11_io=len(sys.argv)==9)
