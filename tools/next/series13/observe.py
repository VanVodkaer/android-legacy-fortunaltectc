"""Filter diagnostic events on the disposable, networkless QEMU test fixture only."""
import re,sys,os,json,time,subprocess as sp
from pathlib import Path
from policy import work,ok
events=re.compile(
    r'\b(?:boot_progress_\w+|wm_boot_animation_done|wm_boot_completed|sf_stop_bootanim|wm_activity_launch_time|wm_on_resume_called|am_kill|am_anr|wm_activity_start|wm_activity_end)\s*:'
    r'|CtcAppCheck: CTC_PROBE_OK|CTC_INTERFACE |CTC_DRAW_OK|CTC_LAB_'
    r'|error opening kernel wakelock|EarlyBootEnded (failed|succeeded)|Successfully registered Keystore|VintfObject:|Build fingerprint is not consistent|Vendor interface is incompatible'
    r'|Display device added: DisplayDeviceInfo|QEMU Virtio Tablet.*mode [0-9]|OpenGL ES 3.1 Mesa|RenderEngine: renderer|StartAppWidgetService|OnBootPhase_1000_com.android.server.appwidget'
    r'|FATAL EXCEPTION|Fatal signal|ANR in |not responding\. Waited|lowmemorykiller: Kill |am_crash|Abort message:|Failed to parse /vendor/app'
    r'|(?:ActivityTaskManager: Displayed|ActivityManager: Start proc|ActivityTaskManager: START ).*(?:org.ctclab|com.android.launcher3|org.fcitx|com.android.settings)'
    r'|(?:^| )E ActivityManager: (?:Reason:|Load:|some avg10|full avg10|[0-9]+% TOTAL| +[0-9]+% [0-9]+/(?:kswapd|surfaceflinger|system_server|com.android.systemui))',re.I)
def snapshot(dest,data):
    ok(data.parent.parent==Path('/dev/shm') and data.name=='data.ext4' and data.is_file() and data==data.resolve(),'ephemeral data')
    ok(dest.resolve()==dest and dest.parent==work and re.fullmatch('trial[0-9]{2,3}',dest.name),'test folder')
    f=dest/'ui-events.txt'
    seen=set(f.read_text().splitlines() if f.is_file() else [])
    found=[]
    for k in ('.3','.2','.1',''):
        raw=sp.run(['debugfs','-R','cat /misc/logd/logcat'+k,data],capture_output=True,check=True).stdout
        if len(raw)>4*1024*1024:raise ValueError('log limit')
        for record in raw.split(b'\n')[:-1]:
            if not re.match(rb'^\d\d-\d\d \d\d:\d\d:\d\d\.\d{6} ',record) or b'\0' in record:continue
            line=record.decode('utf-8','replace')[:400]
            if line not in seen and events.search(line):
                found.append(line);seen.add(line)
    if found:
        with f.open('a') as out:out.write('\n'.join(found)+'\n')
    return len(found)
if __name__=='__main__':
    n,tmp=sys.argv[1:]
    ok(re.fullmatch('tmp[a-z0-9_]{8}',tmp),'virtual scratch')
    print(snapshot(work/('trial'+n),Path('/dev/shm')/tmp/'data.ext4'))

