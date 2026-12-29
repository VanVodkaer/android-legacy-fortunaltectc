"""New 12L-ARMv7 demo from two separately verified offline ext4 copies."""
from pathlib import Path
import hashlib,json,shutil,os,subprocess as sp,sys
from make_android_lab import diff_blocks
from run_android_lab import sha,check
from raw_ext4 import Ext4
here=Path(__file__).resolve().parent
lab=Path(os.environ['LAB'])
work=Path(os.environ['WORK'])
root=lab/'ctc12r2'
def read(f):return json.loads(f.read_bytes())
def save(f,d):f.write_text(json.dumps(d,sort_keys=True,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
def alter(text,edits):
    for f,t in edits:
        check(f in text,f)
        text=text.replace(f,t)
    return text
def adapt(src,native,typing):
    guard=[(' = ctcvirt64 ]',' = fortunaltectc ]'),(' = zygote64_32 ]',' = zygote32 ]')]
    ime=alter((src/'ctc-ime.sh').read_text(),guard+[
        ('done\ninput_stats\nsnapshot keyboard','done\n[ "$tries" -gt 0 ]\n'+(here/'r2_keyboard.sh').read_text().strip()+'\ninput_stats\nsnapshot keyboard'),
        ('[ "$tries" -gt 0 ]\n    if [ "$retry"','[ "$tries" -gt 0 ]\n    await_keys\n    if [ "$retry"'),
        ('888','960'),('top=$((k+66))','top=$((k+54))'),
        ('64e31f0c90b56c5fe205bf6c87c10dfeb7e11ff424354f75f5218e49932fa4e2',typing),
        ('width=540 arch=64','width=540 arch=32'),('Fcitx 112','Fcitx 111')])
    ime=ime[:ime.index('if [ -f "$ap/Fcitx64.apk"')]+'path=$(pm path "$p")\necho "$path"\necho "$path" | grep -qE \'package:/(system/)?product/app/Fcitx5/Fcitx5.apk\'\n'+ime[ime.index('pm install -t --user 0 "$ap/TestInput.apk"'):]
    calc=alter((src/'ctc-weichi.sh').read_text(),guard+[
        ('Weichi64.apk','WeichiARMv7.apk'),('pkg=org.ctclab.bits\n','pkg=org.ctclab.bits.armv7\n'),
        ('b09f994527ef1c468aa3ed5e8594e000473ef44e6ae7ba04240cf2dfbc517bc0',native),
        ('"$pkg/.Main"','"$pkg/org.ctclab.bits.Main"'),('org.ctclab.bits/','org.ctclab.bits.armv7/'),
        ('package="org.ctclab.bits"','package="org.ctclab.bits.armv7"'),('原生 ARM64','本机 ARMv7'),('QEMU ARM64','QEMU ARMv7')])
    post=alter((src/'ctc-postboot.sh').read_text(),[('Weichi64.apk','WeichiARMv7.apk')])
    post=alter(post,[('    service check SurfaceFlinger\n','''    service check SurfaceFlinger
    service check battery
    service check batteryproperties
    service check connectivity
    pm path com.android.networkstack.permissionconfig
    pm path com.android.networkstack.inprocess
    pm path com.android.gallery3d
    pm path com.android.inputmethod.latin
    if pm list features |grep -qxF 'feature:org.lineageos.health';then
        echo ctc_optional_health=present
    else
        echo ctc_optional_health=absent
    fi
    cmd package query-activities --brief -a android.intent.action.SET_WALLPAPER
    echo "ctc_media_codec2=$(getprop debug.stagefright.ccodec)"
    echo "ctc_swcodec=$(getprop init.svc.media.swcodec)"
''')])
    return {'ctc-postboot.sh':post,'ctc-ime.sh':ime,'ctc-weichi.sh':calc}
def launcher():
    t=(here/'run_android_lab.py').read_text()
    t=alter(t,[("    lines=idpath.read_text().splitlines()", """    lines=idpath.read_text().splitlines()
    report='\\n'.join(lines)
    for required in ['ctc_optional_health=absent','/PlatformNetworkPermissionConfig/PlatformNetworkPermissionConfig.apk',
                     '/InProcessNetworkStack/InProcessNetworkStack.apk','com.android.gallery3d/',
                     'Service battery: found','Service connectivity: found']:
        check(required in report,'missing core function '+required)
    trace=(out/'console.log').read_text(errors='replace')
    for bad in ['BOOT FAILURE starting org.lineageos.platform.internal.health.HealthInterfaceService',
                'Failed to scan /system/priv-app/NetworkPermissionConfig:']:
        check(bad not in trace,bad)
    results['retained']=['Android Health','InProcessNetworkStack','PlatformNetworkPermissionConfig','Gallery2 SET_WALLPAPER']""")])
    return alter(t,[
        ("check('CTC_IME_COMMITTED' in inp","check('KEYS_PAINTED' in inp,'keyboard surface not painted')\n        check('CTC_IME_COMMITTED' in inp"),
        ('width=540 arch=64','width=540 arch=32'),('64-bit target not visible','32-bit target not visible'),
        ("for name in ('keyboard','chinese'):", "for name in ('keyboard','chinese','first','second'):\n            if name=='second' and not (out/'second.png').is_file():continue"),
        ('arm64-v8a','armeabi-v7a'),('instructionSet=arm64','instructionSet=arm'),
        ('versionCode=112','versionCode=111'),("'versionCode':112","'versionCode':111"),
        ("'application_bits':64","'application_bits':32"),('Weichi64.apk','WeichiARMv7.apk'),
        ('原生 ARM64','本机 ARMv7'),('package="org.ctclab.bits"','package="org.ctclab.bits.armv7"'),
        ("results['weichi64']","results['weichi32']"),
        ("check(arch64 and 'WeichiARMv7.apk'","check(not arch64 and 'WeichiARMv7.apk'"),
        ("check(arch64,'requires ARM64')","check(not arch64 and 'ime' in lab,'requires ARMv7 CTC with Fcitx5')"),
        ("(['TestInput.apk'] if 'ime' in lab else ['Fcitx64.apk','TestInput.apk'])","['TestInput.apk']"),
        ('ARM64 APK process','ARMv7 APK process'),('requires the ARM64 tool','requires the ARMv7 tool'),
        ('arm64 calculator','ARMv7 calculator'),('arm64 Fcitx5','ARMv7 Fcitx5'),('arm64 input method','ARMv7 input method'),
        ("check(machine in ('arm','arm64') and lab['sdk'] in (30,32)","check(machine=='arm' and lab['sdk']==32")])
def stage(before,dest):
    old=lab/'guest-tests/ctc13/demo'
    ref=read(old/'guest.json')
    system=before/'system/system.ext4'
    boot=before/'emulator/system.ext4'
    first=read(before/'system/image.json')
    second=read(before/'emulator/image.json')
    check(sha(system)==first['sha256'] and sha(boot)==second['sha256'],'R2 input')
    check(first['fcitx']==second['fcitx'] and first['source']==ref['sha256']['system.ext4'] and second['source']==ref['guest_system'],'12L origin')
    check(not dest.exists(),'new output only')
    dest.mkdir();out=dest/'demo';out.mkdir()
    scripts=dest/'scripts';scripts.mkdir()
    for n in ('first.gz','zImage','Probe32.apk','monitor_init.py'):
        check(sha(old/n)==ref['sha256'][n],n)
        shutil.copyfile(old/n,out/n)
    for src,n,sumval in [(lab/'mobile64/w04/armv7/WeichiARMv7.apk','WeichiARMv7.apk','1accb5fb143c0c844370be29fa555725ac69a3b36ed0f1042af85ad7dc42b486'),
        (work/'work/r12/typing32/probe.apk','TestInput.apk','5b01930c1f806d0765f0232cb71006cf1a1ae317f2c518c4c05447ac4a872212')]:
        check(sha(src)==sumval,n)
        shutil.copyfile(src,out/n)
    for f in ('WeichiARMv7.apk','TestInput.apk'):
        sp.run([lab/'los19/prebuilts/jdk/jdk11/linux-x86/bin/java','-jar',lab/'los19/prebuilts/sdk/tools/linux/lib/apksigner.jar','verify',out/f],check=True)
    (out/'run_android_lab.py').write_text(launcher())
    compile((out/'run_android_lab.py').read_bytes(),'new launcher','exec')
    for inp,target in [(system,out/'system.ext4'),(boot,dest/'guest.ext4')]:
        sp.run(['cp','--sparse=always','--reflink=auto',inp,target],check=True)
        check(sha(target)==sha(inp),str(target))
    testdisk=Ext4(dest/'guest.ext4',readonly=False)
    immutable=Ext4(out/'system.ext4')
    for n,s in adapt(here/'a53_root',sha(out/'WeichiARMv7.apk'),sha(out/'TestInput.apk')).items():
        p='/system/etc/'+n
        check(not immutable.exists(p),'test script in real image')
        sp.run(['bash','-n'],input=s.encode(),check=True)
        (scripts/n).write_text(s)
        testdisk.replace(p,s.encode(),None if n=='ctc-postboot.sh' else '/system/etc/ctc-postboot.sh')
        check(testdisk.read(p)==s.encode(),'script readback')
    sp.run(['e2fsck','-fn',testdisk.path],stdout=sp.DEVNULL,check=True)
    changes=read(old/'virtual-changes.json')
    changes['r2_scripts']=testdisk.edits
    save(out/'virtual-changes.json',changes)
    n=diff_blocks(out/'system.ext4',testdisk.path,out/'virtual.delta')
    save(out/'guest.json',dict(arch='arm',sdk=32,source='ctc',source_ramdisk=ref['source_ramdisk'],guest_system=sha(testdisk.path),
        sha256={p.name:sha(p) for p in sorted(out.iterdir()) if p.is_file()},ime=dict(preinstalled=True,versionCode=111,primaryCpuAbi='armeabi-v7a',sha256=first['fcitx']['apk'])))
    print('R2 ready',n,'blocks',sha(out/'guest.json'))
if __name__=='__main__':stage(root/sys.argv[1],root/sys.argv[2])
