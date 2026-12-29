# SPDX-License-Identifier: Apache-2.0
"""Inspect the private loop data image. No raw rows or frame payloads leave RAM."""
from pathlib import Path
import sys,re
T=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(T/'ctc_display12'),str(T/'ctc_trial12')]
from install import logfile
import inspect_session as base
original=base.examine
limits={
 'start':[3600,1],
 'time':[3600,1,2,2,2,2,2,2],
 'led':[3600,255,255,460,460,460],
 'ram':[2097152]*3,
 'phase':[19],
 'power':[2,2],
 'display':[2,1000,1,1000,1,1,2,1],
 'lights':[2,255],
 'window':[4,2048,2048],
 'gpu':[2,1,8192,8192,65535,65535],
 'frame':[960,960,5,255,255,255,518400,518400],
 'pipe':[255],
 'errors':[100000]*13,
 'result':[4,255],
 'done':[3600],
}
def decode(raw):
    records=[]
    dropped=0
    if len(raw)>65536:raise ValueError('size limit')
    for line in raw.split(b'\n'):
        if not line:continue
        if len(line)>149 or not re.fullmatch(rb'[a-z]{3,8}(?: -?[0-9]{1,7}){1,13}',line):
            dropped+=1
            continue
        tag,*fields=line.split()
        tag=tag.decode('ascii')
        values=list(map(int,fields))
        bounds=limits.get(tag,[])
        if len(values)!=len(bounds) or any(v>m or v<(-255 if tag=='led' else -1) for v,m in zip(values,bounds)):
            dropped+=1
            continue
        if tag=='frame':
            w,h,fmt,lo,hi,avg,n,k=values
            if {w,h}!={540,960} or not (1<=fmt<=5 and 0<=lo<=avg<=hi and 0<=k<=n):
                dropped+=1
                continue
        records.append([tag,*values])
    return dict(records=records,rejected=dropped,count=len(records))
def driver_counts(fs):
    """Count only predefined display symptoms, without exporting any log lines."""
    import gzip,io
    tests={
      'light_ready':r'Light HAL Ready',
      'backlight_open_error':r'(?:failed|error|cannot|unable).{0,72}(lcd-backlight|backlight/brightness|backlight/max_brightness)',
      'lamp_denied':r'avc:.{0,36}denied.{0,430}(?:sysfs_leds|lcd-backlight|hal_light|backlight|hw_light)',
      'composer_denied':r'avc:.{0,36}denied.{0,430}(?:hal_graphics_composer|/dev/graphics|kgsl|sysfs_graphics|mdss|/fb0|graphics_device)',
      'graphics_alloc_denied':r'avc:.{0,36}denied.{0,430}(?:gpu_device|graphics_allocator|ion_device|dma_heap|gralloc)',
      'panel_state_error':r'panel is in bad state|ioctl FBIOBLANK failed|FBIOBLANK failed to|failed to (?:set )?power mode',
      'fb_update_error':r'FBUpdate draw failed|MDPComp draw failed|display ?commit fail|Ctrl failed to init fbnum|Invalid FB for the display',
      'overlay_error':r'(?:overlay|mdpctrl|MDPComp|mdss).{0,110}(?:failed|error|invalid|timeout)',
      'gralloc_error':r'(?:gralloc|mapper@|allocbuffer|allocateBuffers).{0,88}(?:error|denied|fail|invalid|timeout)',
      'render_error':r'EGL_BAD_|failed to (?:present|validate|acquire|latch|swap|create layer|initialize egl)|GPU fault',
      'fence_error':r'(?:sync |retire |acquire |release )?fence.{0,48}(?:timed? ?out|invalid|never signaled|wait failed)',
      'panel_on':r'Turning screen on|display state changed to.*ON|setPowerMode.{0,48}(?:NORMAL|on|mode 2)',
      'panel_off':r'Turning screen off|display state changed to.*OFF|setPowerMode.{0,48}(?:OFF|mode 0)',
      'fw_wake':r'Waking up from|Started waking up',
      'fw_sleep':r'Going to sleep due|Started going to sleep',
      'window_draw':r'Displayed (?:org\.lineageos\.setupwizard|com\.android\.setupwizard)|setupwizard.{0,120}DRAWN',
      'window_timeout':r'(?:screen on|windows drawn|keyguard drawn|transition|drawn state).{0,60}(?:time.?out|timed out)',
      'hwcomposer_ready':r'composer@2.1.{0,60}(?:IComposer/default|successfully|registered)|hwcomposer.{0,90}started',
      'lights_missing':r'(?:cannot find|could not find|failed to get|not available).{0,110}(?:android.hardware.light|ILight/default|backlight)',
      'setup_crash':r'(?:am_crash|FATAL EXCEPTION|ANR in|force finishing).{0,110}setupwizard',
    }
    nums={key:0 for key in tests}
    root='/system/dropbox'
    used=0
    if fs.exists(root):
        for name,v in sorted(fs.ls(root).items())[:65]:
            if not re.fullmatch(r'(?:system_server_wtf|system_app_anr|system_app_crash|SYSTEM_BOOT|SYSTEM_TOMBSTONE|system_server_crash)@[0-9]{1,20}\.(?:txt|dat)(?:\.gz)?',name):continue
            if not v[0].startswith('10') or int(v[3])>4*1024**2:continue
            b=fs.read(root+'/'+name)
            if b.startswith(b'\x1f\x8b'):
                try:
                    with gzip.GzipFile(fileobj=io.BytesIO(b)) as g:b=g.read(2*1024**2)
                except (OSError,EOFError):continue
            raw=b[:2*1024**2].decode('utf-8','ignore')
            for key,exp in tests.items():nums[key]+=sum(1 for _ in re.finditer(exp,raw,re.I))
            used+=1
    return dict(inspected=used,counters=nums)

def examine(im):
    result=original(im)
    fs=base.Ext4(im)
    clean={'records':[],'count':0,'rejected':0}
    if fs.exists(logfile):
        try:
            info=fs.meta(logfile)
            if info[:3]!=('100600','2000','2000') or info[3]!=b'u:object_r:shell_data_file:s0\0':
                raise ValueError('metadata')
            size=fs.ls('/local/tmp')['ctc-screen-e1.txt'][-1]
            if not (0<int(size)<=65536):raise ValueError('recorded size')
            clean=decode(fs.read(logfile))
            clean['metadata_ok']=True
        except (OSError,ValueError,KeyError,IndexError):
            clean['metadata_ok']=False
    result['panel']=clean
    result['driver_counts']=driver_counts(fs)
    # Platform records already reduced to counts by the original checker.
    result.pop('diagnostics',None)
    return result
if __name__=='__main__':
    base.examine=examine
    base.run()
