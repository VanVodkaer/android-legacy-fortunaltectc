"""Portable checks for synthetic Android 12L boots. Only reads named artifacts."""
from pathlib import Path
import re,hashlib,json,struct,zlib,xml.etree.ElementTree as ET
from vendor_lab.proof import sha,read,dump,check
from legacy_lab.start import appsums,mediasums,system,boot,switch_images,switch_apks
stable='7d686a2055020d8135d5cacca6fe6d9fe499a06116757c0cdc0158c35491ac01'
media='f9814b4712cf44b463d4096e9351f1ee385e20f277c6986dcaa1fa7432823653'
kernel='c578ce1e8a64d996c6cc5192c9efaf713526f89d7e23efe077f1065934d0c59f'
config='8757de5ba1a7d057131667f45f7f6af8bfc3e79a1896baf04601d8399b7720fb'
ion_kernel='8a7bb478d2f91abe9685b11f3b5fe5e9d4a96f898896b6fd405ac0ca380ba952'
ion_config='a39425d1e6ae0350a6b03f2c8fa47387db60c986569a225047acdbba466434fd'
ion_system='2447ed6537018dfb610b22f7cded5ad2b3ac4710326afc982e46d1baf0b1a530'
ion_media='4e650f78e0580de7119cc78f6d36fb794ba92af63ec3f91942aee2128689f1ee'
cache_system='f8602ecd23639d7db4ce2b24b0241007e8e9fa8e1df5818bf3b5000f162ee3ac'
cache_media='e6150b58728b324ac8caa0591008befd69693ff2840b030f7ffe4b332708fa05'
def text(f):return f.read_text(encoding='utf8')
def process_counts(log):
    raw=log.read_bytes().decode('utf8','replace')
    am=re.findall(r'ActivityManager\s*\(\s*\d+\): Killing (\d+):[^\n]*?\(adj (-?\d+)\): (.*)',raw)
    kernel=re.findall(r"lowmemorykiller: Killing '[^']*' \((\d+)\), adj (-?\d+)",raw)
    reclaimed=sorted([int(p) for p,a,*r in am if int(a)>=900 and not r[0].startswith('stop ')])
    lmk=sorted([int(p) for p,a in kernel if int(a)>=900])
    return dict(log=sha(log),framework=reclaimed,kernel=lmk,cache_unique=len(set(reclaimed+lmk)),
            all_kernel=len(kernel),am_requests=len(am),app_starts=len(re.findall(r'ActivityManager\s*\(\s*\d+\): Start proc ',raw)))
def counters(log):
    raw=log.read_bytes()
    bad={'panic':b'Kernel panic','java_fatal':b'FATAL EXCEPTION','native_fatal':b'Fatal signal ',
         'runtime_fatal':b'received fatal signal','acl':b'Failed to set default ACL',
         'userdata':b'prepareUserData failed for user','oom':b'Out of memory: Killed process',
         'pages':b'page allocation failure:','domain':b'personality-8','binder_context':b'getpidcon(pid=',
         'codec':b'Codec reported err','system_server_crash':b'*** FATAL EXCEPTION IN SYSTEM PROCESS'}
    result={k:raw.count(v) for k,v in bad.items()}
    more={'avc':b'avc: denied','binder_16':b'ioctl 40046210','duplicate':b'already installed.  Skipping duplicate.',
          'lmk':b'lowmemorykiller: Killing','trace':b'Error opening trace file','zram':b'Adding 393212k swap on /dev/block/zram0',
          'no_ion':b'No ion heap of name system exists','ion':b'CTC_VIRT_ION system heap ready, mask=1',
          'bpf_missing':b'getNextMapKey failed: ENOSYS','cache_tune':b'CTC_CACHE_TEST pages4K',
          'charging_hal_missing':b'BOOT FAILURE starting org.lineageos.platform.internal.health.HealthInterfaceService',
          'open_ion_denied':b'open /dev/ion failed: Permission denied'}
    adj=[int(t) for t in re.findall(rb"lowmemorykiller: Killing [^\n]*?adj (-?\d+),",raw)]
    limits=[int(t) for t in re.findall(rb'cache \d+kB is below limit (\d+)kB for oom_score_adj \d+',raw)]
    markers=[t.decode() for t in re.findall(rb'(?m)^CTC_(?:BOOTCOMPLETE=1|LAB_[A-Z0-9_]+(?:=[0-9]+)?)',raw)]
    return dict(sha256=sha(log),errors=result,markers=markers,count={k:raw.count(v) for k,v in more.items()},
                lmk_adjustments=adj,thresholds_kib=limits,closed=b'[host] end local boot, probe result 0' in raw)
def picture(d,name):
    f=d/(name+'.png')
    check(text(d/(name+'.sha256')).strip().split()==[sha(f),f.name],f.name)
    data=f.read_bytes()
    check(data[:8]==b'\x89PNG\r\n\x1a\n' and len(data)<5000000,f.name)
    p=8;chunks=[]
    while p<len(data):
        size,t=struct.unpack_from('>I4s',data,p)
        b=data[p+8:p+8+size]
        check(len(b)==size and zlib.crc32(t+b)==struct.unpack_from('>I',data,p+8+size)[0],'CRC')
        if t==b'IHDR':check(p==8 and struct.unpack('>IIBBBBB',b)==(540,960,8,6,0,0,0),name)
        if t==b'IDAT':chunks.append(b)
        p+=size+12
        if t==b'IEND':break
    raw=zlib.decompress(b''.join(chunks))
    check(p==len(data) and t==b'IEND' and len(raw)==960*2161 and max(raw[::2161])<=4 and len(set(raw))>30,'PNG')
    return sha(f)
def apps(d):
    for bits,a in [(32,'armeabi-v7a'),(64,'arm64-v8a')]:
        rows=text(d/f'app{bits}.txt')
        for v in ['Status: ok',f'primaryCpuAbi={a}',f'CTC_PROBE_OK bits={bits} native={bits} sum=2096128 sdk=32 abi={a}',
                  f'CTC_DRAW_OK bits={bits} hw=true size=540x852']:
            check(v in rows,v)
    w=text(d/'weichi.txt')
    for v in ('primaryCpuAbi=arm64-v8a','WEICHI_NATIVE_INITIAL=4294967296','WEICHI_NATIVE_MAX=18446744073709551615'):check(v in w,v)
    for name,numbers in [('weichi',{'4294967296'}),('maximum',{'18446744073709551615','FFFF FFFF FFFF FFFF'})]:
        values={n.get('text') for n in ET.parse(d/(name+'.xml')).iter()}
        check(numbers|{'原生 ARM64'}<=values,name)
    ime=text(d/'ime.txt')
    for v in ['selected=org.fcitx.fcitx5.android/.input.FcitxInputMethodService','versionCode=112','primaryCpuAbi=arm64-v8a',
              'edit length=2 composing=false ok=true','PINYIN_COMMIT_OK','CTC_IME_COMMITTED']:check(v in ime,v)
    imgs=[picture(d,n) for n in ('app32','app64','weichi','maximum','keyboard','chinese')]
    check(len(set(imgs))==6,'独立画面')
def codecs(d):
    data=text(d/'codec.txt')
    check(mediasums['Audio.apk'] in data and 'swcodec=running' in data and data.endswith('CTC_MEDIA_TEST_END\n'),'音视频执行流程')
    check('FAILED' not in data and data.count('INSTRUMENTATION_RESULT: summary=completed')==2,'音视频异常')
    parts=data.split('INSTRUMENTATION_STATUS: row=BEGIN ')
    check(len(parts)==3,'两个进程')
    for bit,part in zip((64,32),parts[1:]):
        check(part.startswith('sdk=32 device=ctcvirt64 bits='+str(bit)+'\n'),'ABI')
        for s in ['COMPLETE bits='+str(bit)+' unavailable=0','mime=audio/mp4a-latm encoder=c2.android.aac.encoder',
                  'decoder=c2.android.aac.decoder decoded=24 decoded_bytes=49152','decoder=c2.android.opus.decoder decoded=25 decoded_bytes=47376',
                  'chart YUV420 size=320x240 encoder=c2.android.avc.encoder decoder=c2.android.avc.decoder encoded=12 decoded=12 exact_ts=12 samples=144 maxerr=1',
                  'avc VIDEO size=320x240 encoder=c2.android.avc.encoder count=12','decoder=c2.android.avc.decoder decoded=12 decoded_bytes=1382400','luma_in_range=12']:
            check(s in part,(bit,s))
        rows=[s for s in part.splitlines() if 'row=stereo SIGNAL ' in s]
        check(len(rows)==2 and 'mime=audio/opus ' in rows[1] and 'mime=audio/mp4a-latm ' in rows[0],'立体声')
        for line in rows:
            z=dict(t.split('=',1) for t in line.split() if '=' in t)
            check(min(float(z[k]) for k in ('L','R'))>.99 and float(z['cross'])<.03 and int(z['compared'])>=39936,'左右声道')
    mem=text(d/'memory.txt')
    check('sample=boot' in mem and 'sample=end' in mem and 'SwapTotal:' in mem and 'MemFree:' in mem,'内存采样')
def switch_stats(d):
    data=text(d/'switch.txt')
    check(data.strip().endswith('SWITCH_OK') and set(re.findall(r'(?m)^PACKAGE (\S+)$',data))==set(switch_apks)
          and data.count('PACKAGE ')==7,'切换负载')
    ui=re.findall(r'(?m)^SYSUI (\d+)$',data)
    check(len(ui)==2 and ui[0]==ui[1],'SystemUI 重启')
    activity=re.findall(r'(?ms)^OPEN (\S+) (\S+) pkg=(\S+) before=([0-9 ]*)\n(.*?)^ACTIVE (\S+) (\S+) pid=(\d+)$',data)
    labels=['probe32','probe64','bits','input','image32','image64']
    names=['test32','test64','bits','typing','image32','image64']
    rounds=['first','arm64-v8a','armeabi-v7a']
    check(len(activity)==18,'启动记录')
    history={};entries=[]
    for i,(wave,label,pkg,prev,launch,end,app,pid) in enumerate(activity):
        check(wave==end==rounds[i//6] and label==app==labels[i%6],'顺序')
        check('Status: ok' in launch and 'Error:' not in launch and 'GrantPermissionsActivity' not in launch
              and pkg=='org.ctclab.'+names[i%6],'启动失败')
        ms=re.search(r'(?m)^WaitTime: (\d+)',launch)
        state=re.search(r'(?m)^LaunchState: (\S+)',launch)
        check(ms is not None,'系统等待计时')
        kept=None
        if i>=6:
            kept=history[label]==pid and prev.strip()==pid and (not state or state[1]!='COLD')
        history[label]=pid
        entries.append(dict(wave=wave,app=label,package=pkg,prior=prev.strip(),pid=pid,
                            kept=kept,wait_ms=int(ms[1]),state=state[1] if state else 'UNSPECIFIED'))
    return dict(rows=entries,checks=12,kept=sum(int(e['kept']) for e in entries[6:]),systemui=ui[0])
def verify_boot(d,kind,ion=False,variant=None):
    check(kind in ['android','apps','media','switch'],'run type')
    cfg=read(d/'config.json')
    b=read(d/'boot.json')
    c=counters(d/'console.log') if (d/'console.log').is_file() else read(d/'observations.json')
    sys_image=(ion_media if kind=='media' else ion_system) if ion else (media if kind=='media' else stable)
    check(cfg['system']==(variant or sys_image) and cfg['image']==(ion_kernel if ion else kernel)
          and cfg['init']==boot and cfg['config']==(ion_config if ion else config),'来宾版本')
    check(c['count']['ion']==int(ion) and (not ion or not (c['count']['no_ion'] or c['count']['open_ion_denied'])),'共享内存')
    check(cfg.get('apps',{})=={'apps':appsums,'media':mediasums,'android':{},'switch':switch_apks}[kind] and cfg['capture'] and cfg['multi'],'冷启动配置')
    check(b['log']==c['sha256'] and b['rc']==0 and not b.get('missing') and not b.get('fatal') and not b['panic'] and
        all(b[s] for s in ('boot','mounted','started','finished')),'开机未完成')
    check(c['closed'] and not any(c['errors'].values()),c['errors'])
    req={'CTC_BOOTCOMPLETE=1','CTC_LAB_PROBE_STARTED','CTC_LAB_ID_READY','CTC_LAB_PROBE_FINISHED'}
    if kind=='apps':req.update(['CTC_LAB_APK=32','CTC_LAB_APK=64','CTC_LAB_FCITX_STATUS=0','CTC_LAB_WEICHI_STATUS=0'])
    if kind in ('media','switch'):req.add('CTC_LAB_CODEC_RESULT=0')
    if kind=='switch':req.add('CTC_LAB_SWITCH_RESULT=0')
    check(req<=set(c['markers']) and c['count']['zram']==1,'开机记录')
    ident=set(text(d/'identity.txt').splitlines())
    expected={'sys.boot_completed=1','ro.hardware=ctcvirt','ro.build.version.sdk=32','ro.product.device=ctcvirt64',
              'ro.product.cpu.abilist=arm64-v8a,armeabi-v7a,armeabi','ro.zygote=zygote64_32','selinux=Enforcing',
              'ro.config.low_ram=true','ro.ctc.board=VIRTUAL-A53','persist.sys.timezone=Asia/Shanghai','machine=aarch64',
              'kernel=3.10.28-ctc64-rev11-virt','Physical size: 540x960','global.ntp_server=ntp.aliyun.com',
              'global.captive_portal_https_url=https://connect.rom.miui.com/generate_204'}
    expected.update('init.svc.'+k+'=running' for k in ('zygote','zygote_secondary','netd','surfaceflinger'))
    check(expected<=ident,expected-ident)
    check('w=540 h=960' in text(d/'display.txt'),'窗口')
    picture(d,'display')
    if kind=='apps':apps(d)
    if kind in ('media','switch'):codecs(d)
    if kind=='switch':switch_stats(d)
    return c

