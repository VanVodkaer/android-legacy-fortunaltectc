"""Export only aggregate boot events from disposable guests. No log archives or real devices."""
from pathlib import Path
import re,json,sys
from policy import work,sha,ok
def row(n):
    ok(re.fullmatch('[0-9]{2,3}',n),'test number')
    p=work/('trial'+n)
    ok(p.resolve()==p and p.is_dir(),'local directory')
    s=json.loads((p/'launch.json').read_text())
    result=json.loads((p/'result.json').read_text()) if (p/'result.json').exists() else {}
    k=(p/'console.log').read_text(errors='replace')
    if result:ok(sha(p/'console.log')==result['log'],'console digest')
    order=['logcat.'+str(i)+'.txt' for i in (3,2,1)]+['logcat.txt']
    text='\n'.join((p/f).read_text(errors='replace').replace('\0','') for f in order if (p/f).exists())
    observed=(p/'ui-events.txt').read_text(errors='replace') if (p/'ui-events.txt').exists() else ''
    def collect(expr):
        return sorted(set(re.findall(expr,text,re.M)+re.findall(expr,observed,re.M)))
    boot={x:int(v) for x,v in collect(r'\bboot_progress_([a-z_]+): (\d+)')}
    completed=re.search(r'\[\s*([\d.]+)\].*?processing action \(sys.boot_completed=1\)',k)
    anr=collect(r'^(..-.. ..:..:..\.\d+).*?am_anr\s*: \[\d+,\d+,([a-zA-Z0-9_.]+),')
    errors=collect(r'^(..-.. ..:..:..\.\d+).*?\b(am_crash\s*:|FATAL EXCEPTION|Fatal signal \d+)')
    vendor=json.loads((work/s['vendor']/'vendor.json').read_text())
    ok(vendor['vendor']==s['image'],'trial label')
    label=dict(name=p.name,mode=s['mem'],duration=result.get('seconds'),stop=result.get('reason'),vendor=s['vendor'],copy_s=s.get('prepare'),image=s['image'],kernel=s['kernel'],system=s['system'],ramdisk=s['ram'])
    data=dict(boot_ms=boot,boot_completed=float(completed.group(1)) if completed else None,
            anr=[x[1] for x in anr],exceptions=len(errors),gpu_suspend=k.count('retaining virtio-gpu state'),
            gpu_resume=k.count('resuming virtio-gpu state'),suspend_entry=k.count('PM: suspend entry'),
            suspend_exit=k.count('PM: suspend exit'),button_wakes=k.count('Resume caused by IRQ 49, GPIO Key Poweroff'),
            android_wakes=len(collect(r'^(..-.. ..:..:..\.\d+).*?PowerManagerService: Waking up from Asleep .*?WAKE_REASON_POWER_BUTTON')),
            zram='Adding 393212k swap on /dev/block/zram0' in k,panic='Kernel panic' in k,
            repeated_request=k.count('IDrmFactory/clearkey'),last_log_s=max([0]+[float(i) for i in re.findall(r'^\[\s*(\d+\.\d+)\]',k,re.M)]),
            boot_vendor_dexopt=sorted(set(re.findall(r'Running dexopt .+?on: /vendor/app/(\w+)/\w+\.apk',text))),
            runtime_probes=collect(r'\b(CTC_(?:PROBE_OK|DRAW_OK|INTERFACE)\s+[^\n\r]{1,230}$)'))
    storage=dict(
        quota='EXT4-fs (vdb):' in k and bool(re.search(r'EXT4-fs \(vdb\): mounted .*Quota mode: journalled',k)),
        app_quota='Found quota mount /dev/block/vdb at /data' in text,
        project_errors=text.count('Failed to set project id on '),
        storage_unavailable=text.count('Failed to find mounted volume for /storage/emulated/0/Android/data/org.fcitx.fcitx5.android/'),
        fcitx_dir_errors=text.count('Failed to ensure /storage/emulated/0/Android/data/org.fcitx.fcitx5.android/files'),
        root_errors=text.count('Failed to load some roots from org.fcitx.fcitx5.android.provider'),
        mount_errors=text.count('Failed to mount volume VolumeInfo{emulated;0}'),
        mounted='Mounted volume VolumeInfo{emulated;0}' in text,
        wakeup_label_errors=text.count('Error opening kernel wakelock stats for: wakeup2'),
        storage_events=[list(x) for x in re.findall(r'^..-.. (..:..:..\.\d+).*?StorageManagerService: (Mounting|Failed to mount|Mounted) volume VolumeInfo\{emulated;0\}',text,re.M)])
    cpu=[tuple(map(int,h)) for h in collect(r'CTC_COMPOSE cpu=(\d+) fallback=(\d+) layers=(\d+) us=(\d+)')]
    fallback=[(int(v),r) for v,r in collect(r'CTC_COMPOSE client=(\d+) reason=([a-z-]+) layers=')]
    graphics=dict(last_counter=max(cpu,default=None),peak_layers_logged=max((h[2] for h in cpu),default=0),
        fallback_counter=max([0,*[h[0] for h in fallback],*[h[1] for h in cpu]]),
        sampled_fallback_reasons=sorted(set(h[1] for h in fallback)),
        setup_rejections=text.count('present fence must be reliable'),bad_frame=text.count('CTC_COMPOSE frame unavailable'),
        buffer_fail=text.count('dequeueBuffer: createGraphicBuffer failed'),
        matrix_calls=text.count('CTC_MATRIX hint='),access=len(re.findall(r'comm="allocator.*?name="graphics"',k)))
    lmk=collect(r"lowmemorykiller: Kill '[^']+' \((\d+)\), uid \d+, oom_score_adj (-?\d+) to free")
    killed={int(pid):int(adj) for pid,adj in lmk}
    efault=[int(p) for p in re.findall(r'binder: (\d+):\d+ ioctl c0306201 [0-9a-f]+ returned -14',k)]
    pressure=dict(kills=len(lmk),minimum_adj=min(killed.values(),default=None),binder_efault=len(efault),
        same_pid_as_lmk=sum(p in killed for p in efault),unmatched_pids=len(set(efault)-set(killed)))
    return dict(**label,**data,storage=storage,graphics=graphics,pressure=pressure)
if __name__=='__main__':
    for a in sys.argv[1:]:print(json.dumps(row(a),ensure_ascii=False))

