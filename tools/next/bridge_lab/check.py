"""Functional checks shared by fresh boots and archived R9 observations. Read-only."""
from pathlib import Path
from vendor_lab.proof import read,sha,check
from legacy_lab import checks as v,score
from bridge_lab.start import boot,modes,appsums,switch_apks,route_apks,session_apks,fixed,module_images
from bridge_lab.overlay import kernel,ipc_kernel,early
import re,math
levels={'normal':[216,315],'middle':[180,240],'light':[144,180],'apps':[216,315]}
def counts(path):
    a=v.counters(path)
    data=path.read_bytes()
    for k,token in {
       'font_statx':b'statx failed for ', 'font_render':b'E/OpenGLRenderer',
       'async_unavailable':b'ioctl 40046210',
       'audio_includes':b'failed to resolve XIncludes',
       'curve_category':b'Invalid device category ',
       'volume_tables':b'failed to set curve index',
       'audio_engine':b'Policy Engine configuration is partially invalid',
       'audio_mute':b'getMicMute: error -38 getting state from HAL',
       'ethernet_missing':b'No service published for: ethernet',
       'startup_failure':b'BOOT FAILURE starting ',
       'inert_health':b'org.lineageos.platform.internal.health.HealthInterfaceService',
       'conflicting_package':b'com.android.networkstack.permissionconfig already installed',
       'sensor_missing':b'No service published for: sensor',
       'boot_anr':b'ANR in ', 'fatal':b'Fatal signal ', 'wd':b'WATCHDOG KILLING SYSTEM PROCESS',
       'bd':b'Bad binder command', 'display_apps':b'Displayed org.ctclab.'
       }.items():
        a['count'][k]=data.count(token)
    return a
def validate(root,mode,ipc=True,prior=False,repaired=False):
    check(mode in modes or mode in ('plain','alias','sessions','select'),'mode')
    apps=mode=='apps'
    route=mode in ('route','before','alias','plain','sessions','select')
    cfg=read(root/'config.json')
    b=read(root/'boot.json')
    full=(root/'console.log').is_file()
    obs=counts(root/'console.log') if full else read(root/'observations.json')
    z=obs['count']
    if repaired:
        check(ipc and not prior and mode not in ('before','select'),'provider branch')
        expected=fixed[{'route':'apps','sessions':'alias'}.get(mode,mode)]
    elif prior:expected={'apps':early,'middle':'ef3ab81e611941285f98f00f1ca03190a65bd67bb7c969c7ffbc32eb0035089d'}[mode]
    else:expected={**modes,**module_images}[mode]
    check(cfg['image']==(ipc_kernel if ipc else kernel) and cfg['config']==v.ion_config and
          cfg['system']==expected and cfg['init']==boot,'product')
    check(cfg['capture'] and cfg['multi'] and cfg['apps']==(appsums if apps else session_apks if mode=='sessions' else route_apks if route else switch_apks),'inputs')
    check(b['log']==obs['sha256'] and b['rc']==0 and not any(b.get(k) for k in ('missing','test_failure','fatal','panic'))
          and all(b[k] for k in ('mounted','started','boot','finished')),'status')
    check(obs['closed'] and not any(obs['errors'].values()),obs['errors'])
    check(z['ion']==1 and z['zram']==1,'ION and zRAM')
    for key in ('font_statx','startup_failure','inert_health','conflicting_package','duplicate','no_ion',
                'open_ion_denied','charging_hal_missing','fatal','wd','bd'):
        check(z[key]==0,(key,z[key]))
    check(z['binder_16']==z['async_unavailable'] and ((z['async_unavailable']==0)==ipc),'Binder setting')
    req={'CTC_BOOTCOMPLETE=1','CTC_LAB_PROBE_STARTED','CTC_LAB_ID_READY','CTC_LAB_PROBE_FINISHED'}
    if apps:req.update(('CTC_LAB_APK=32','CTC_LAB_APK=64','CTC_LAB_FCITX_STATUS=0','CTC_LAB_WEICHI_STATUS=0'))
    elif route:req.add('CTC_LAB_ROUTE_RESULT=0')
    else:req.update(('CTC_LAB_SWITCH_RESULT=0','CTC_LAB_CODEC_RESULT=0'))
    check(req<=set(obs['markers']),req-set(obs['markers']))
    raw=v.text(root/'identity.txt')
    ident=set(raw.splitlines())
    required={'sys.boot_completed=1','ro.hardware=ctcvirt','ro.build.version.sdk=32','ro.product.device=ctcvirt64',
              'ro.product.cpu.abilist=arm64-v8a,armeabi-v7a,armeabi','ro.zygote=zygote64_32','selinux=Enforcing',
              'ro.config.low_ram=true','ro.ctc.board=VIRTUAL-A53','persist.sys.timezone=Asia/Shanghai','machine=aarch64',
              'kernel=3.10.28-ctc64-rev11-virt','Physical size: 540x960','global.ntp_server=ntp.aliyun.com',
              'global.captive_portal_https_url=https://connect.rom.miui.com/generate_204','ctc_optional_health=absent',
              'package:/system/priv-app/PlatformNetworkPermissionConfig/PlatformNetworkPermissionConfig.apk',
              'package:/system/priv-app/InProcessNetworkStack/InProcessNetworkStack.apk','font_bytes=2372548'}
    required.update('init.svc.'+k+'=running' for k in ('zygote','zygote_secondary','netd','surfaceflinger'))
    required.update('Service '+k+': found' for k in ('activity','package','window','display','SurfaceFlinger',
                                      'battery','batteryproperties','connectivity','netstats','input'))
    required.update(('package:/system/product/app/LatinIME/LatinIME.apk','package:/system/product/app/Fcitx5/Fcitx5.apk',
      'package:/system/app/Bluetooth/Bluetooth.apk','package:/system/product/app/Camera2/Camera2.apk',
      'package:/system/product/app/Gallery2/Gallery2.apk','Service media.camera: found'))
    if not prior:required.update(('Service media.audio_flinger: found','Service media.audio_policy: found','swcodec=running'))
    check(required<=ident,required-ident)
    if prior or mode=='before':
        check(z['audio_includes'] and z['curve_category'] and z['audio_engine'],'audio control')
    else:
        for k in ('audio_includes','curve_category','audio_engine','volume_tables'):check(z[k]==0,(k,z[k]))
    check('w=540 h=960' in v.text(root/'display.txt'),'display')
    v.picture(root,'display')
    check(set(obs['thresholds_kib'])<={m*1024 for m in [72,90,108,126,*levels.get(mode,levels['normal'])]},'thresholds')
    counts_by_pid=v.process_counts(root/'console.log') if full else read(root/'processes.json')
    check(counts_by_pid['log']==obs['sha256'] and z['lmk']==counts_by_pid['all_kernel']==len(obs['lmk_adjustments'])
          and len(counts_by_pid['kernel'])==sum(k>=900 for k in obs['lmk_adjustments'])
          and counts_by_pid['cache_unique']==len(set(counts_by_pid['kernel']+counts_by_pid['framework'])),'cached pids')
    rows=None
    if apps:v.apps(root)
    elif route:
        rows=routes(root,mode!='before',mode=='sessions')
        if mode in ('alias','plain','sessions','select'):
            rows['sensors']=sensors(root,mode in ('alias','sessions'))
    else:
        v.codecs(root)
        rows=v.switch_stats(root)
        check(len(score.samples(root))==24,'samples')
    return obs,counts_by_pid,rows
def routes(root,positive=True,session=False):
    data=v.text(root/'route.txt')
    check(data.rstrip().endswith('FINISHED') and (session_apks if session else route_apks)['Route.apk'] in data and 'swcodec=running' in data,'route run')
    check('INSTRUMENTATION_FAILED' not in data and data.count('INSTRUMENTATION_RESULT: summary=')==2,'instrumentation')
    check(data.count('INSTRUMENTATION_STATUS: route=BEGIN')==2,'ABI count')
    def parse(line):
        return dict(p.split('=',1) for p in line.split() if '=' in p)
    results={}
    for bits,abi in [(64,'arm64-v8a'),(32,'armeabi-v7a')]:
        part=data.split('START '+abi+'\n')[1].split('DONE '+abi+'\n')[0]
        if session:
            check(part.count('INSTRUMENTATION_STATUS: sessions=')==1 and
                f'INSTRUMENTATION_STATUS: sessions=bits={bits} rounds=32 old_closed=32 old_read=0 fixed_read=32 old_files_moved=1 wrong_values=0\n' in part,'database')
        lines=re.findall(r'(?m)^INSTRUMENTATION_STATUS: route=(.+)$',part)
        check(lines[0]==f'BEGIN bits={bits} sdk=32','target process')
        row={'speaker':lines[1]=='OUTPUT built_in=true','curves':{},'tracks':[]}
        for line in lines[2:]:
            r=parse(line)
            if line.startswith('CURVE '):
                lo,hi=int(r['min']),int(r['max'])
                values=list(map(float,r['db'].split(',')))
                check(len(values)==hi-lo+1 and r['name'] not in row['curves'],'curve length')
                steps=sum(int(a<b) for a,b in zip(values,values[1:]))
                monotone=all(a<=b for a,b in zip(values,values[1:]))
                valid=(monotone and steps>=2 and all(math.isfinite(x) for x in values[1:]))
                check(steps==int(r['up']) and monotone==(r['monotonic']=='true'),'curve')
                row['curves'][r['name']]=dict(lo=lo,hi=hi,steps=steps,valid=valid,db=r['db'])
            if line.startswith('TRACK '):
                z={k:int(r[k]) for k in ['rate','channels','written','head','device','up','minbuf']}
                z['valid']=(z['written']==z['rate']*3 and z['written']>=z['head']>=z['rate']//2 and
                   z['up']>0 and z['minbuf']>0 and z['device']==2 and r['monotonic']=='true')
                row['tracks'].append(z)
        check(list(row['curves'])==['media','ring','alarm','notification'] and row['speaker'],'speaker and curve names')
        check(len(row['tracks'])==2 and [(t['rate'],t['channels']) for t in row['tracks'] if t['valid']]==[(48000,2),(44100,1)],'playback head')
        if positive:
            check(all(c['valid'] for c in row['curves'].values()),'speaker curves')
            check([(q['lo'],q['hi'],q['steps']) for q in row['curves'].values()]==[(0,15,15),(0,7,7),(1,7,6),(0,7,7)],'volume steps')
            check(lines[-1]==f'END bits={bits} curves=4 tracks=2' and 'INSTRUMENTATION_RESULT: summary=success' in part,'totals')
        else:
            check(all(not c['valid'] and c['lo']==c['hi']==c['steps']==0 and c['db']=='0.00' for c in row['curves'].values()),'negative control')
            check(lines[-1]==f'END bits={bits} curves=0 tracks=2' and 'INSTRUMENTATION_RESULT: summary=incomplete' in part,'negative totals')
        results[str(bits)]=row
    check(results['32']['curves']==results['64']['curves'],'ABI parity')
    return results
def sensors(root,alias):
    data=v.text(root/'route.txt')
    lines=[line.strip() for line in data.splitlines() if line.startswith(('ENUM_','DRIVER_','SENSOR_META '))]
    check(all(data.count(s)==1 for s in [
       '16a5fda6e2b058a2e7d4be7c596c7f6683778aa4a1acc20e313fc81f68dbe859  /system/bin/ctc-enum',
       '3930ad3d055dc8cd30dcb26456876cab845de86413f578b4b72ee160836d9a59  /vendor/lib/hw/sensors.msm8916.so',
       '0504fef1b4b813b8dc560243f6eeb9d9e4b53a57207782ac7ad511617d5d540c  /vendor/lib/hw/sensors.vendor.msm8916.so']),'HAL integrity')
    expected=['ENUM_PLATFORM ctcvirt','ENUM_GLOBAL','ENUM_VENDOR','ENUM_START bits=32 board=ctcvirt selector=absent']
    if alias:expected.extend(['ENUM_PATH /system/vendor/lib/hw/sensors.vendor.msm8916.so','ENUM_LOOKUP status=0 vendor_match=1'])
    else:expected.append('ENUM_LOOKUP status=-2 vendor_match=0')
    for part,count in [('sensors.msm8916.so',2 if alias else 0),('sensors.vendor.msm8916.so',2)]:
        expected.extend([f'DRIVER_META file={part} tag=1 class=sensors api=1 hal=0 methods=1 bits=32',
            f'DRIVER_LIST file={part} count={count} descriptor_bytes=68'])
        if count:
            expected.extend(['SENSOR_META index=0 type=1 handle=0 delay=10000 name=K2HH Acceleration',
                'SENSOR_META index=1 type=8 handle=3 delay=0 name=GP2A002 Proximity Sensor'])
    check(lines==expected+['ENUM_END failure=0','ENUM_RC 0'],'sensor descriptions')
    return dict(alias=alias,wrapper=2 if alias else 0,vendor=2,devices=['K2HH','GP2A002'])

