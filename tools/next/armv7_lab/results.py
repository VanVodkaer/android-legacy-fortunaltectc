"""Cold boot, UI, audio and error checks for the offline 32-bit QEMU guest."""
from pathlib import Path
from hashlib import sha256
import re,sys,math,json
from delta import check,sha
systems=dict(r2='4117ddce15330cd4f121250e1ccdb154de815fe498a0277e00e861ecdbcfc494',
    control='c802a518a2c83576557fedac8bd0c68f327e25c94d1a70a128f6b27157b4d2f3',
    declaration='bb4a7173fa3d8f0b4445a3b422ed0e01bd83c76ac8d9560866235d31846122e3',
    isolated='e92517dbbe2108509ad0af83303c308f137bc48247932f601a5ba08f13a29fb5')
route='939115e7378af3ea25bb2bdb32081c8c051efb05eb2dcf9319ec29feb133c3d9'
settings='9dea454533e6e9ffbe71d16f6e21ca22db09653948b90ef8a3982d24011c259f'
flags={
'statx':'statx failed','notify':'ioctl 40046210','curves':'failed to set curve index',
'popup':'Exception caught from HAL, rebooting HAL','load':"couldn't load sound trigger module",
'unavailable':'Failed to add a SoundTriggerModule instance','hw19':'getProperties_2_3 (code -19)',
'start_hal':"init: starting service 'vendor.audio-hal'...",'start_server':"init: starting service 'audioserver'...",
'mic':'getMicMute: error -38','avc':'avc: denied','fatal':'Fatal signal ','uncaught':'FATAL EXCEPTION',
'panic':'Kernel panic','anr':'ANR in ','watchdog':'WATCHDOG KILLING SYSTEM PROCESS','service_failure':'BOOT FAILURE starting ',
'vold_warning':'vdc volume earlyBootEnded','binder_fault':'Bad binder command','oops':'Oops:',
'no_trigger_service':'Could not register Soundtrigger API','ethernet':'No service published for: ethernet'}
markers=['CTC_BOOTCOMPLETE=1','CTC_LAB_PROBE_STARTED','CTC_LAB_ID_READY','CTC_LAB_APK=32','CTC_LAB_PROBE_FINISHED','[host] end local boot, probe result 0']
def read(f):return json.loads(f.read_bytes())
def findings(path):
    x=path.read_bytes()
    c={k:x.count(v.encode()) for k,v in flags.items()}
    for n,label in [('kill_hal','vendor.audio-hal'),('exit_server','audioserver')]:
        c[n]=len(re.findall(b"init: Service '"+label.encode()+rb"' \(pid [0-9]+\) (?:received signal|exited with status)",x))
    return dict(events=c,markers={k:x.count(k.encode()) for k in [*markers,'CTC_LAB_ROUTE_RESULT=0',
           'CTC_LAB_UI_CYCLE','CTC_LAB_FCITX_STATUS=0','CTC_LAB_WEICHI_STATUS=0']},serial=sha(path))
def audio(f,mode):
    s=f.read_text(encoding='utf8')
    items=s.splitlines()
    for key in ['swcodec=running','Service media.audio_policy: found','Service media.audio_flinger: found',
                'package:/system/system_ext/priv-app/LineageSettingsProvider/LineageSettingsProvider.apk','Success',
                'START armeabi-v7a','DONE armeabi-v7a','INSTRUMENTATION_RESULT: summary=success',
                'INSTRUMENTATION_CODE: -1','FINISHED']:
        check(items.count(key)==1,key)
    check(items[-1]=='FINISHED' and s.count(settings+'  /system/system_ext/')==1 and
          s.count(route+'  /data/local/tmp/')==1 and 'FAILURE' not in s,'probe')
    if mode=='isolated':
        for pid in ('audio_pid','audioserver_pid'):
            check(re.search('^'+pid+'=[1-9][0-9]*$',s,re.M),pid)
    lines=[n.removeprefix('INSTRUMENTATION_STATUS: route=') for n in items if n.startswith('INSTRUMENTATION_STATUS: route=')]
    check(len(lines)==9 and lines[:2]==['BEGIN bits=32 sdk=32','OUTPUT built_in=true'] and
          lines[-1]=='END bits=32 curves=4 tracks=2','test count')
    result={};tracks=[]
    for l,(kind,lo,hi) in zip(lines[2:6],[('media',0,25),('ring',0,7),('alarm',1,7),('notification',0,7)],strict=True):
        a=f'CURVE name={kind} min={lo} max={hi} up={hi-lo} monotonic=true db='
        check(l.startswith(a),kind)
        seq=list(map(float,l[len(a):].split(',')))
        check(len(seq)==1+hi-lo and seq[-1]==0 and all(i<j and math.isfinite(j) for i,j in zip(seq,seq[1:]))
              and (seq[0]==-math.inf if lo==0 else math.isfinite(seq[0])),kind)
        result[kind]=dict(lo=lo,hi=hi,steps=hi-lo,db=l[len(a):])
    for l,(rate,ch) in zip(lines[6:8],[(48000,2),(44100,1)],strict=True):
        m=re.fullmatch('TRACK rate=(\\d+) channels=(\\d+) written=(\\d+) head=(\\d+) device=2 up=(\\d+) monotonic=true minbuf=(\\d+)',l)
        check(m,l)
        v=[int(t) for t in m.groups()]
        check(v[:3]==[rate,ch,rate*3] and rate//2<=v[3]<=v[2] and v[4]>0 and v[5]>0,'audio')
        tracks.append(v)
    return dict(curves=result,tracks=tracks,hash=sha(f))
def payload(full,has_route):
    files=['app32.txt','app32.png','app32.sha256','identity.txt','display.png','display.txt','display.sha256']
    if full:
        files+=['ime.txt','weichi.txt','weichi.xml','maximum.xml']
        files+=[k+'.'+ext for k in ('weichi','maximum','keyboard','chinese','first') for ext in ('png','sha256')]
    if has_route:files.append('route.txt')
    return files
def validate(parent,mode,full):
    c=read(parent/'checked.json')
    check(c['system']==systems[mode] and c['display_size']==[540,960] and c['time_mode'] in ['icount','multi'],'image')
    props={'sys.boot_completed':'1','ro.hardware':'ctcvirt','ro.build.version.sdk':'32','ro.product.device':'fortunaltectc',
       'ro.product.cpu.abilist':'armeabi-v7a,armeabi','ro.product.cpu.abilist64':'','ro.zygote':'zygote32',
       'init.svc.surfaceflinger':'running','init.svc.zygote':'running','init.svc.netd':'running','ro.ctc.board':'G5309W-A12L-AOI1',
       'ctc_swcodec':'running','kernel':'3.10.28-ctc32-virt','machine':'armv7l','selinux':'Enforcing'}
    ids=(parent/'identity.txt').read_text(encoding='utf8').splitlines()
    for n,v in props.items():check(c['properties'].get(n)==v and ids.count(n+'='+v)==1,n)
    check(c['visible']['app32']['colors']>100 and c['visible']['display']['colors']>50,'visible')
    a=c['applications']['org.ctclab.test32']
    check(a['pointer_bits']==32 and a['abi']=='armeabi-v7a' and a['checksum']==2096128 and a['screen']==c['app32.png'],'NDK')
    r=mode!='r2'
    for n in payload(full,r):check(c[n]==sha(parent/n),n)
    if full:
        check(c['ui_cycle']['clock_visibility_restored'] and c['ui_cycle']['density']==[240,252,240] and
              int(c['ui_cycle']['stable_systemui_pid'])>0,'UI')
        check(c['fcitx']==dict(abi='armeabi-v7a',application_bits=32,pinyin=True,preinstalled=True,versionCode=111),'IME')
        check(c['weichi32']['cases']==2 and c['weichi32']['max']==str(2**64-1),'integer')
    obs=findings(parent/'console.log') if (parent/'console.log').is_file() else read(parent/'findings.json')
    count=obs['events'];marks=obs['markers']
    check(obs['serial']==c['serial_sha256'] and all(marks[k]==1 for k in markers),'finished')
    check(all(not count[k] for k in ['fatal','uncaught','panic','anr','watchdog','service_failure','binder_fault','oops']),'crash')
    if full:check(all(marks[k]==1 for k in ['CTC_LAB_UI_CYCLE','CTC_LAB_WEICHI_STATUS=0','CTC_LAB_FCITX_STATUS=0']),'UI results')
    if r:
        check(marks['CTC_LAB_ROUTE_RESULT=0']==1 and not count['statx'] and not count['notify'],'new kernel')
    else:check(count['statx']==768 and count['notify']==260,'recorded baseline')
    if mode in ('control','r2'):
        check([count[k] for k in ['start_hal','start_server','kill_hal','exit_server','hw19','popup','curves','load']]==
               [2,2,1,1,1,1,74,2],'baseline restart')
    else:
        check([count[k] for k in ['start_hal','start_server','kill_hal','exit_server','hw19','popup','curves']]==
               [1,1,0,0,0,0,0],'restart')
        check(count['load']==(4 if mode=='declaration' else 0),'adapters')
    return obs,audio(parent/'route.txt',mode) if r else None
if __name__=='__main__':
    x,r=validate(Path(sys.argv[1]),sys.argv[2],'--full' in sys.argv)
    print('PASS',sys.argv[2],x['events'])

