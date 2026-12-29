# SPDX-License-Identifier: Apache-2.0
"""Consume the isolated trial's gzip stream, output only bounded platform diagnostics.
Temporary storage is tmpfs. Never mount or copy a device partition or personal directory.
"""
from pathlib import Path
import collections, gzip, hashlib, json, os, re, shutil, subprocess, sys, tempfile
import io
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from raw_ext4 import Ext4
from bootimage import require
SIZE=1610612736
def numeric_settings(raw,allowed):
    """Read the small numeric allowlist only, including Android 12 ABX v0."""
    if not raw.startswith(b'ABX\0'):
        for row in re.findall(r'<setting\s+[^>]{0,4096}/?>',raw.decode('utf8','replace')):
            key=re.search(r'\bname="([a-z_]+)"',row)
            value=re.search(r'\bvalue="(-?\d{1,9})"',row)
            if key and value and key[1] in allowed:yield key[1],int(value[1])
        return
    require(len(raw)<8388608,'settings length')
    source=io.BytesIO(raw[4:])
    strings=[]
    def read(n):
        b=source.read(n)
        require(len(b)==n,'truncated ABX')
        return b
    def u16():return int.from_bytes(read(2),'big')
    def text():return read(u16()).decode('utf-8','replace')
    def intern():
        i=u16()
        if i!=65535:
            require(i<len(strings),'ABX reference')
            return strings[i]
        v=text()
        if len(strings)<65535:strings.append(v)
        return v
    name=None
    row={}
    while source.tell()<len(raw)-4:
        tag=read(1)[0]
        kind,ev=tag>>4,tag&15
        if ev==15:
            field=intern()
            if kind==1:value=''
            elif kind==2:value=text()
            elif kind==3:value=intern()
            elif kind in (4,5):read(u16());value=''
            elif kind in (6,7,8,9):value=str(int.from_bytes(read(4 if kind<8 else 8),'big',signed=True))
            elif kind in (10,11):read(4 if kind==10 else 8);value=''
            elif kind in (12,13):value='1' if kind==12 else '0'
            else:raise ValueError('ABX type')
            if name=='setting' and field in ('name','value'):row[field]=value
            continue
        if name=='setting' and row.get('name') in allowed and re.fullmatch(r'-?\d{1,9}',row.get('value','')):
            yield row['name'],int(row['value'])
        row={};name=None
        if ev==0:continue
        if ev==1:break
        if ev==2:name=intern()
        elif ev==3:intern()
        elif 4<=ev<=10:text()
        else:raise ValueError('ABX event')
def examine(im):
    fs=Ext4(im)
    stats=fs.cmd('stats').decode()
    def field(key):
        found=re.search('^'+re.escape(key)+r':\s+([^\n]+)',stats,re.M)
        return found[1].strip() if found else None
    require(field('Filesystem volume name')=='ctc12data' and field('Block count')=='393216' and field('Block size')=='4096','trial data only')
    changes={'observed_size':im.stat().st_size,'mounts':int(field('Mount count')),'data_state':field('Filesystem state'),
        'needs_recovery':'needs_recovery' in field('Filesystem features'),'free_blocks':int(field('Free blocks'))}
    folders=['/media/0','/media/0/Android','/media/0/Android/data','/media/0/Android/obb',
        '/system/users/0','/system_ce/0','/user/0','/user_de/0','/misc/bootstat','/dalvik-cache/arm']
    changes['locations']={p:fs.exists(p) for p in folders}
    changes['media_acl']={}
    for p in folders[:4]:
        if fs.exists(p):
            q=fs.cmd('stat '+p)
            changes['media_acl'][p]={'access':b'system.posix_acl_access' in q,'default':b'system.posix_acl_default' in q}
    def children(p):
        return fs.ls(p) if fs.exists(p) else {}
    metrics=sorted(k for k in children('/misc/bootstat') if re.fullmatch('[a-zA-Z0-9_.-]{1,74}',k))
    changes['bootstat']=metrics
    changes['framework_boot_record']=any(re.fullmatch(r'(factory_reset_|ota_)?boot_complete(_no_encryption)?',n) for n in metrics)
    user={}
    allowed=set(('screen_off_timeout','screen_brightness','screen_brightness_mode','device_provisioned',
                 'user_setup_complete','stay_on_while_plugged_in','adb_enabled','development_settings_enabled','boot_count'))
    for which in ['global','secure','system']:
        n='/system/users/0/settings_'+which+'.xml'
        if not fs.exists(n):continue
        raw=fs.read(n)
        try:user.update(dict(numeric_settings(raw,allowed)))
        except (ValueError,IndexError):user['unreadable_'+which]=True
    changes['settings']=user
    changes['rro_mapping']=any('CtcTimeout' in item for item in children('/resource-cache'))
    pkgpath='/system/packages.xml'
    if fs.exists(pkgpath):
        registry=fs.read(pkgpath)
        changes['packages']={k:k.encode() in registry for k in ('org.ctc.fortunaltectc.overlay.settingsprovider',
            'org.fcitx.fcitx5.android','org.lineageos.setupwizard','com.android.camera2','com.android.systemui','com.android.launcher3')}
    changes['anr_count']=len(children('/anr'))
    changes['tombstones']=sum(k.startswith('tombstone_') and not k.endswith('.pb') for k in children('/tombstones'))
    changes['bootstat_files']=len(children('/misc/bootstat'))
    patterns={
        'storage_failure':r'Failed to (?:setup|prepare|create) (?:user )?(?:storage|media)|prepareUserStorage.*(?:fail|exception)|failed to prepare storage for user',
        'posix_acl_error':r'(?:set|apply|prepare|default).{0,32}ACL.{0,64}(?:fail|unsupported|not supported)|Operation not supported.{0,40}acl',
        'unlock_user':r'UserController\.(?:finishUserUnlock|startUser)|finishUserUnlocked|onUserUnlocked|user unlocked',
        'brightness':r'BrightnessMapper|DisplayPowerController|setBrightness|configureDisplayLocked|LocalDisplayAdapter',
        'display_ready':r'finishBooting|enableScreenAfterBoot|performEnableScreen|setBootAnimation|onBootPhase',
        'setup_wizard':r'org\.lineageos\.setupwizard|LineageSetupWizard|SetupWizardActivity',
        'home':r'com\.android\.launcher3|TrebuchetQuickStep|LauncherActivity',
        'system_ui':r'com\.android\.systemui|SystemUIService',
        'media_provider':r'com\.android\.providers\.media|MediaProvider',
        'runtime_crash':r'FATAL EXCEPTION|Fatal signal|Abort message',
        'audio':r'audioserver|AudioFlinger|AudioPolicyManager|AudioService',
        'storage_service':r'com\.android\.externalstorage|StorageManagerService|vold',
        'recovery_timer':r'CTC_SESSION requesting recovery|CTC_SESSION isolated recovery',
        'dsi':r'mdss_dsi|hx8389|mdss_fb',
        'nits_mapping':r'requesting nits when no mapping exists',
        'native_brightness':r'LightsService|set_light_backlight|DisplayDeviceConfig',
        'setup_drawn':r'(?:Displayed |Fully drawn |windowsDrawn[: ]+)(?:[^\n]{0,45})(?:org\.lineageos\.setupwizard|com\.android\.provision)',
        'setup_focus':r'(?:mResumedActivity|mCurrentFocus|FocusedWindow|focus entered|Focus entering|topResumedActivity|mFocusedApp|am_on_resume_called|wm_on_resume_called)[^\n]{0,175}(?:org\.lineageos\.setupwizard|com\.android\.provision)',
        'setup_start':r'(?:START u0 |Start proc |wm_create_activity|am_proc_start)[^\n]{0,210}org\.lineageos\.setupwizard',
        'boot_finished':r'Finished booting|Boot is finished|BOOT_COMPLETED|boot_progress_enable_screen|SystemServer ready',
        'lights_on':r'Display 0 turned on|display state changed.*ON|Screen turned on|Screen on took',
        'lights_timeout':r'Going to sleep due to screen timeout|went to sleep because of timeout',
        'composer_error':r'(?:SurfaceFlinger|gralloc|HwcComposer|DisplayHardware|localdisplay|hwcomposer)[^\n]{0,78}(?:fail|err: |broken pipe)',
        'trace_pipe':r'Could not open [^\n]{0,180}trace_pipe',
        'wakeup_stats':r'(?:Neither|not found|could not read|Failed to read)[^\n]{0,160}(?:wakelocks|wakeup_sources)',
        'reboot_log':r'CTC_SESSION|Shutting down activity manager|PowerManagerService: Shutting',
        'boot_system_server_crash':r'FATAL EXCEPTION IN SYSTEM PROCESS',
        'radio_service_lookup':r'android.hardware.radio.V1_0.IRadio.getService',
    }
    tags=collections.Counter()
    counts=collections.Counter()
    diagnostics=[]
    def capture(blob,tag):
        if blob[:2]==b'\x1f\x8b':
            import io
            try:
                with gzip.GzipFile(fileobj=io.BytesIO(blob)) as stream:blob=stream.read(8*1024**2)
            except Exception:return
        for kind,exp in patterns.items():
            counts[kind]+=len(re.findall(exp,blob.decode('utf-8','replace'),re.I))
        if '_crash' in tag or 'anr' in tag or 'wtf' in tag or 'tombstone' in tag:
            logs=blob.decode('utf-8','replace')
            record={'tag':tag}
            record['notices']=[key for key in ('nits_mapping','trace_pipe','wakeup_stats','radio_service_lookup') if re.search(patterns[key],logs,re.I)]
            proc=re.search(r'(?m)^Process:\s+([a-zA-Z0-9._:]+)',logs)
            if proc and proc[1].startswith(('org.lineageos.','com.android.','system_server','android.')):record['platform_process']=proc[1][:80]
            classes=re.findall(r'\b(?:java|com\.android|android|org\.lineageos|dalvik)[.$\w]+(?:Exception|Error)\b',logs)
            frames=re.findall(r'\bat ((?:android|com\.android|org\.lineageos|java)[.$\w]{2,146})\(',logs)
            record['exceptions']=list(dict.fromkeys(classes))[:5]
            record['frames']=list(dict.fromkeys(frames))[:8]
            diagnostics.append(record)
    for root in ('/system/dropbox','/anr','/tombstones'):
        for i,(name,v) in enumerate(sorted(children(root).items())):
            if i>100 or not re.fullmatch(r'[A-Za-z0-9@_.+-]{1,165}',name) or '..' in name or not v[0].startswith('10'):continue
            if root=='/system/dropbox':
                tag=name.split('@',1)[0]
                if not re.fullmatch(r'(?:system|data|SYSTEM|SYSTEM_SERVER|SYSTEM_APP|storage|net|wtf|system_app|system_server)[_a-zA-Z0-9-]*',tag):continue
                tags[tag]+=1
            else:tag='anr' if root=='/anr' else 'tombstone'
            if name.endswith('.pb') or int(v[3])>20*1024**2:continue
            capture(fs.read(root+'/'+name),tag)
    changes['dropbox']=dict(tags)
    changes['platform_counts']=dict(counts)
    changes['diagnostics']=diagnostics[:25]
    return changes
def run():
    require(os.getuid()!=0 and shutil.disk_usage('/dev/shm').free>2*1024**3,'temporary RAM scope')
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir='/dev/shm',prefix='ctc12-inspect-') as t:
        p=Path(t)/'test.ext4'
        with gzip.GzipFile(fileobj=sys.stdin.buffer,mode='rb') as source, p.open('xb') as out:
            for _ in range(SIZE//(1024**2)):
                buf=source.read(1024**2)
                require(len(buf)==1024**2,'truncated gzip stream')
                out.write(buf)
            require(source.read(1)==b'','unexpected size')
        fs=Ext4(p)
        head=fs.cmd('stats').decode()
        require('ctc12data' in head and p.is_file() and not p.is_symlink() and p.resolve().parent==Path(t),'private copy')
        replay='needs_recovery' in head
        if replay:
            q=subprocess.run(['e2fsck','-E','journal_only','-p',p],capture_output=True,timeout=50)
            require(q.returncode in (0,1),'temporary journal replay')
        q=subprocess.run(['e2fsck','-fn',p],capture_output=True,timeout=50)
        result=examine(p)
        result['temporary_journal_replay']=replay
        result['e2fsck_readonly']=q.returncode
    result.update(compressed_crc_checked=True,tmpfs_removed=True,source='isolated trial images only')
    print(json.dumps(result,sort_keys=True))
if __name__=='__main__':run()
