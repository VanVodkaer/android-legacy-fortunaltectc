#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Recreate one known ARM32 VM case, on the host only, with signed-off input hashes."""
import os,sys,json,hashlib,shutil,subprocess as sp,tempfile,gzip,zipfile
from pathlib import Path
w=Path(__file__).resolve().parents[3]
sdk=Path.home()/'g5309w/lab/sysroot'
src=w/'SM-G5309W-Lab/Android12L-ARM32-R3'
sys.path[:0]=[str(src),str(Path(__file__).resolve().parent)]
import replay as r,ram_swap as z
from replay import sha,check
sys.path.insert(0,str(w/'tools'))
from raw_ext4 import Ext4
def env():
 os.environ.update(QEMU_SHARE_DIR=str(sdk/'usr/share/qemu'),LC_ALL='C.UTF-8',
        LD_LIBRARY_PATH=str(sdk/'usr/lib/x86_64-linux-gnu'),PATH=str(sdk/'usr/bin')+':/usr/bin:/bin:/usr/sbin:/sbin')
profiles={'base':(None,'run02','2fd166becd46709c7e7f8d74dc7a4d9b2c4a384eee16b6d8ad4d11f8462f35e0'),
 'unsupported':(None,'run03','bcb18d5a8cb17ebb052ba0bde68852c9847ada177fb5a86fa4c1b6811e547755'),
 'fixed':(None,'run04','dc9f1d85a2f3493e1f07073ebfdaf24f925a19f35615156937e9e04cec337830')}
profiles['fixed-rng']=profiles['fixed']
def review(label,folder):
 import re,results
 check(sha(src/'Source/armv7_lab/results.py')=='3e2b2d7bdd10751c38c5533e404eef49c473a3d16295494123223329fa40e633','validation source')
 place,tag,pin=profiles[label]
 tmp=folder
 output=tmp/tag
 original=r.read(src/'Evidence/guest.json')
 other=r.read(tmp/'guest.json')
 check(sha(tmp/'system.ext4')==pin==other['guest_system']==other['sha256']['system.ext4'],'guest checksum')
 runner='2f3fac6a00a0e7c265101aad105149013581d59204f6eea246d31d523ea68bc2' if label=='fixed-rng' else '6b8242917d57e763bf1f27e51137f5234e6a7fca6623b2d4cd0b86fc4bedf15a'
 check(sha(tmp/'run_android_lab.py')==other['sha256']['run_android_lab.py']==runner,'VM probe config')
 for n,h in original['sha256'].items():
  if n not in ('system.ext4','run_android_lab.py'):check(sha(tmp/n)==h==other['sha256'][n],n)
 test_name='c31-'+label
 check(test_name not in results.systems,'unique profile name')
 results.systems[test_name]=pin
 obs,audio=results.validate(output,test_name,True)
 check(audio==results.audio(output/'route.txt','isolated'),'single audio HAL')
 c=r.read(output/'checked.json')
 initial=(output/'c3-first.txt').read_text()
 check(c['c3-first.txt']==sha(output/'c3-first.txt') and c['properties']['ro.config.low_ram']=='true','fresh guest results')
 for flag in ['off_timeout=30000','initial_level=102','setup_complete=0','device_configured=0','low_ram=true','  mScreenOffTimeoutSetting=30000']:
  check(initial.splitlines().count(flag)==1,flag)
 def value(key):return int(re.search('^'+key+r':\s+(\d+) kB',initial,re.M)[1])
 log=(output/'console.log').read_text(errors='ignore')
 stat=dict(guest_sha256=pin,serial_sha256=obs['serial'],events=obs['events'],markers=obs['markers'],first_report_sha256=sha(output/'c3-first.txt'),
      initial_brightness=102,idle_timeout=30000,setup_complete=False,provisioned=False,guest_ram_mib=896,mem_kib=value('MemTotal'),swap_kib=value('SwapTotal'),
      free_swap_kib=value('SwapFree'),ram_property_rejected=log.count("Do not have permissions to set 'ro.config.zram."),
      old_node_error=log.count('Unable to open zram conf comp device /sys/block/zram0/max_comp_streams'),
      normal_swap=log.count('Adding 524284k swap on /dev/block/zram0.  Priority:32758'),
      display_size=c['display_size'],display_focus='WelcomeActivity' in (output/'display.txt').read_text(),
      verified_app32=True,verified_pinyin=True,selinux=c['properties']['selinux'],scope='ARMv7 virtual guest only, synthetic input, no network or USB, fresh data',
      launch_sec=float(re.search(r'\[\s*([\d.]+)\] CTC_BOOTCOMPLETE=1',log)[1]))
 check(stat['display_focus'] and stat['selinux']=='Enforcing','android setup')
 if label in ('fixed','fixed-rng'):
  # This isolated guest's test UID cannot read proc_swaps or proc_vm.
  # Keep init configuration separate from kernel and /proc/meminfo evidence.
  last=initial.split('CTC_FINAL_MEMORY\n',1)
  check(len(last)==2 and len(re.findall(r'^SwapTotal:',initial,re.M))==2,'two memory reports')
  def end_value(name):return int(re.search('^'+name+r':\s+(\d+) kB',last[1],re.M)[1])
  check(end_value('SwapTotal')==524284 and 0<=end_value('SwapFree')<524284,'post-app active swap')
  fs=Ext4(tmp/'system.ext4')
  check(fs.read(z.RC)==z.ACTION and fs.read(z.FSTAB)==z.CONF,'declared setup')
  check('swapon_all /system/etc/ctc.zram.fstab' in log and not any('ctc-zram.rc:' in l and 'failed' in l for l in log.splitlines()),'init actions')
  stat.update(final_swap_kib=524284,final_free_kib=end_value('SwapFree'),priority_logged=32758,
              init_configuration=dict(swappiness=100,page_cluster=0,zram_bytes=536870912),sysctl_readback=False)
 expect={'base':(0,2,0,0),'unsupported':(0,0,1,0),'fixed':(524284,0,0,1)}
 test=tuple(stat[q] for q in ('swap_kib','ram_property_rejected','old_node_error','normal_swap'))
 if label=='fixed-rng':
  stat['extra_virtual_device']='virtio-rng-device'
  expect[label]=expect['fixed']
 check(test==expect[label],(test,expect[label]))
 print(label,stat['mem_kib'],stat['swap_kib'],stat['launch_sec'],stat['display_focus'],obs['events'],flush=True)
 return stat,audio

def build(t,prod,label):
    target=t/'system.ext4'
    k=t/'zImage'
    k.write_bytes(r.inflate(r.vm/'zImage.gz',r.verify.zk['virt']))
    r.materialize(t,'guest')
    for n in ('Route.apk','run_android_lab.py'):shutil.copyfile(r.vm/n,t/n)
    check(t.resolve()==t and t.stat().st_mode&0o077==0,'tmpfs')
    original=r.read(src/'Evidence/guest.json')
    cur=Ext4(target)
    board=Ext4(prod)
    pathlist=['/system/framework/'+n for n in ['framework.jar','framework-res.apk','services.jar']]+['/system/priv-app/SettingsProvider/SettingsProvider.apk','/system/product/overlay/NetworkStackOverlay.apk','/system/product/app/Fcitx5/Fcitx5.apk','/system/product/app/Camera2/Camera2.apk','/system/product/priv-app/SetupWizard/SetupWizard.apk','/system/system_ext/priv-app/LineageSetupWizard/LineageSetupWizard.apk','/system/system_ext/priv-app/SystemUI/SystemUI.apk','/system/system_ext/priv-app/TrebuchetQuickStep/TrebuchetQuickStep.apk','/system/bin/surfaceflinger','/system/bin/vold','/system/bin/init','/system/bin/app_process32','/system/vendor/odm/etc/build.prop','/system/vendor/bin/init.qcom.post_boot.sh','/system/lib/libinput.so','/system/lib/libgui.so','/system/lib/libui.so','/system/lib/libskia.so']
    def digest(o):return hashlib.sha256(o).hexdigest()
    def table(paths):
     info={}
     for path in paths:
      v,p=(digest(fs.read(path)) if fs.exists(path) else None for fs in [cur,board])
      info[path]={'vm':v,'board':p,'same':v==p and p is not None}
     return info
    pathlist=[p for p in pathlist if p not in ['/system/product/priv-app/SetupWizard/SetupWizard.apk','/system/system_ext/priv-app/TrebuchetQuickStep/TrebuchetQuickStep.apk','/system/lib/libskia.so']]
    pathlist.extend(['/system/system_ext/priv-app/TrebuchetQuickStepGo/TrebuchetQuickStepGo.apk','/system/bin/lmkd','/system/etc/init/bootstat.rc'])
    check(sha(target)==original['guest_system'] and sha(t/'zImage')==original['sha256']['zImage'],'guest references')
    for key,v in original['sha256'].items():check(sha(t/key)==v,key)
    fs=Ext4(target,readonly=False)
    ov='/system/product/overlay/'
    overlay=ov+'CtcTimeout.apk'
    check(not fs.exists(overlay) and digest(board.read(overlay))=='2a6812567b4184d8056ec6d108f201c289460f1b08abb96850ff16a2d23b889f','rro')
    fs.replace(overlay,board.read(overlay),template=ov+'NetworkStackOverlay.apk')
    check(fs.meta(overlay)==board.meta(overlay),'same overlay metadata')
    post='/system/etc/ctc-postboot.sh'
    start='echo CTC_LAB_PROBE_STARTED'
    mark="# Read only the disposable guest's fresh settings, before any wake or test setup.\n{\n  echo off_timeout=$(settings get system screen_off_timeout)\n  echo initial_level=$(settings get system screen_brightness)\n  echo setup_complete=$(settings get secure user_setup_complete)\n  echo device_configured=$(settings get global device_provisioned)\n  echo low_ram=$(getprop ro.config.low_ram)\n  echo zram_on=$(getprop ro.config.zram.enabled)\n  echo zram_size=$(getprop ro.config.zram.size)\n  cat /proc/meminfo | grep -E '^MemTotal:|^MemAvailable:|^SwapTotal:|^SwapFree:'\n  dumpsys power | grep -E 'mWakefulness=|Display Power: state=|mScreenOffTimeoutSetting='\n  df -k /data\n} >c3-first.txt\n"
    before=fs.read(post).decode()
    check(before.count(start)==1 and 'ctcvirt' in before and 'CTCLAB' in before,'virtual probe')
    fs.replace(post,before.replace(start,start+'\n'+mark).encode())
    k=t/'run_android_lab.py'
    script=k.read_text()
    for a,b in [("'-m','1024M'","'-m','896M'"),("names.append('route.txt')","names.extend(['route.txt','c3-first.txt'])")]:
     check(script.count(a)==1,a);script=script.replace(a,b)
    if label=='fixed-rng':
        check(script.count("'-m','896M'")==1,'virtual RAM setting')
        script=script.replace("'-m','896M'","'-m','896M','-device','virtio-rng-device'")
    k.write_text(script)
    new=json.loads(json.dumps(original))
    new['guest_system']=sha(target)
    new['sha256']['system.ext4']=new['guest_system']
    new['sha256']['run_android_lab.py']=sha(k)
    check(new['guest_system']==z.TEST,'baseline control digest')
    if label!='base':
        fs=Ext4(target,readonly=False)
        if label=='unsupported':
            # A negative control on a RAM disk. Only the optional field differs.
            z.CONF=z.CONF.replace(b',max_comp_streams=-1',b'')
        v=z.apply(fs)
        if label in ('fixed','fixed-rng'):
            post='/system/etc/ctc-postboot.sh'
            prev=fs.read(post)
            key=b'echo CTC_LAB_PROBE_FINISHED'
            check(prev.count(key)==1,'final memory sample')
            extra=b'''echo CTC_FINAL_MEMORY >>c3-first.txt
cat /proc/meminfo | grep -E '^MemTotal:|^SwapTotal:|^SwapFree:' >>c3-first.txt
sync
'''
            fs.replace(post,prev.replace(key,extra+key))
            # Observe the accessibility update before grabbing the final frame.
            # Retain both original UI and pixel-difference checks.
            target_script='/system/etc/ctc-weichi.sh'
            test=fs.read(target_script)
            grab=b'    screencap -p >"$1.png"\n    [ -s "$1.png" ]\n    sha256sum "$1.png" >"$1.sha256"\n'
            end=b"    focused\n}\n"
            check(test.count(grab)==1 and test.count(end)==1,'capture fixture')
            wait=b'''    if [ "$1" = maximum ]; then
        grep -q 'text="FFFF FFFF FFFF FFFF"' maximum.xml
        sleep 3
    fi
    focused
'''
            fs.replace(target_script,test.replace(grab,b'').replace(end,wait+grab+end))
            pathlist.extend([z.RC,z.FSTAB,overlay])
    cur=Ext4(target)
    pairs=table([p for p in pathlist if label!='base' or p!=z.ODM])
    home='/system/system_ext/priv-app/TrebuchetQuickStepGo/TrebuchetQuickStepGo.apk'
    check([n for n in pairs if not pairs[n]['same']]==[home],'only the fixed launcher may differ')
    check(pairs[home]['vm']=='7a6ebf5dd920bee907db436ac1e7d47a1f6b26c8c5f9816d8f06d81ecbf07052' and pairs[home]['board']=='7095f17de3a060f899617009ceb49ab4f3c67321c0f018e1d978c2f3f11a2702','known Go fix')
    new['guest_system']=new['sha256']['system.ext4']=sha(target)
    check(new['guest_system']==profiles[label][2],'exact image expected for '+label)
    (t/'guest.json').write_text(json.dumps(new,sort_keys=True,indent=2)+'\n')
    sp.run(['e2fsck','-fn',target],check=True,stdout=sp.DEVNULL)
    print('VM-only test',label,len(pairs),'matched files',new['guest_system'],flush=True)
    return pairs
def main(label,prepare):
    check(label in profiles and os.getuid()!=0 and sys.platform=='linux','normal Linux user only')
    check(Path(__file__).resolve().parent==w/'tools/next/ctc_trial12','use the in-tree script in tools/next/ctc_trial12')
    check(shutil.disk_usage('/dev/shm').free>3800*2**20,'need 3.8 GiB in private tmpfs')
    package=w/'SM-G5309W-12L-C3-Lab'
    archive=package/'Packages'/'SM-G5309W-Rev11-Android12L-ARM32-C3.3-Lite-Magisk311.zip'
    check(sha(archive)=='b7fad07a1b12d31dfa453be7734e1245847cfa085314e5dd813158898feb1980','C3.3 source')
    check(sha(sdk/'usr/bin/qemu-system-arm')=='d032c2074bb22a4a24346168c0bfab7596b16b53c5ebf0fe6fe24be5acd8f7e3','tested QEMU')
    env()
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir='/dev/shm') as md:
        t=Path(md)
        prod=t/'board.raw'
        with zipfile.ZipFile(archive) as arch, arch.open('system.img') as rfile, prod.open('xb') as dst:
            shutil.copyfileobj(rfile,dst,1024*1024)
        check(sha(prod)=='64e6b0206f17f58fa4724a5daa45a4dcd10a2f687d9210ce0d0f26846144f284','C3.3')
        build(t,prod,label)
        prod.unlink()
        if prepare:return
        output=t/profiles[label][1]
        # This only affects disposable guest APK directory permissions. The outer
        # tmpfs directory remains 0700, and no network or host device is exposed.
        sp.run([sys.executable,'-IBu',t/'run_android_lab.py',output,'--limit','2160','--multi','--apps',
                '--ui-cycle','--weichi','--ime'],check=True,umask=0o022)
        stat,audio=review(label,t)
        print('PASS',label,stat['swap_kib'],'KiB swap. Virtual only.')
if __name__=='__main__':
    check(len(sys.argv) in (2,3) and (len(sys.argv)==2 or sys.argv[-1]=='--prepare-only'),'base|unsupported|fixed|fixed-rng [--prepare-only]')
    main(sys.argv[1],len(sys.argv)==3)
