"""Do a single normal reboot after an independently verified, completed update.
Read only boot and display state after reboot. No recovery restarts or retries.
"""
from phone_lite import p,s,tag,new,info,getimage,rootname,validate,stamp,L,bootid,log,require,sha256,recovery,rev
import time,subprocess,re,json,sys

def details(phase):
    # No complete command line or unfiltered kernel log crosses USB.
    basic={}
    for n,c in [
        ('id','cat /proc/sys/kernel/random/boot_id'),
        ('up',"cat /proc/uptime | cut -d' ' -f1"),
        ('kernel','uname -r'),
        ('bootmode','getprop ro.bootmode'),
        ('android_reason','getprop ro.boot.bootreason'),
        ('system_reason','getprop sys.boot.reason'),
        ('reset','cat /proc/reset_reason'),
        ('debug_reset','cat /sys/module/sec_debug/parameters/reset_reason'),
        ('buttons','cat /sys/class/sec/sec_key/sec_key_pressed /sys/class/sec/sec_powerkey/sec_powerkey_pressed'),
        ('panel_bl','cat /sys/class/leds/lcd-backlight/brightness'),
        ('panel','cat /sys/class/lcd/panel/lcd_type'),
        ('bootstat',"head -6 /proc/boot_stat"),
        ('rtc','cat /sys/class/rtc/rtc0/date'),
        ('battery','cat /sys/class/power_supply/battery/capacity /sys/class/power_supply/battery/temp')]:
        try: basic[n]=s(c,5)[:496]
        except Exception:basic[n]=None
    basic['utc']=stamp()
    basic['phase']=phase
    try:
        basic['power']=s("dmesg | grep -iE 'pon_reason|power on reason|warm reset|key is (pressed|released)|power-off reason|pon.*reason|qpnp.*pon|power_on|restart_reason|boot reason|reset_reason|sec_debug_set_upload_cause' |grep -ivE 'audit|cmdline|command line|serial|uevent' |head -40",12).splitlines()
        basic['panel_log']=s("dmesg|grep -iE 'mdss_dsi.*(failed|bl_ctrl|bklt_dcs|panel|time.?out)|unexpected iommu page fault|mdp.*timed out'|tail -45",12).splitlines()
    except Exception: pass
    return basic

def watch(label,prev,seconds=900):
    start=time.monotonic()
    last=None
    events=[]
    seen=False
    out={'previous':prev,'events':events}
    def save():log('observed-'+label+'.json',out)
    while time.monotonic()-start<seconds:
        try:
            state=p.raw('get-state',timeout=4)
            if state in ('device','recovery'):
                ident=bootid()
                detail=' '.join(s('getprop ro.ctc.revision;getprop ro.ctc.recovery;getprop init.svc.zygote;getprop init.svc.bootanim;getprop sys.boot_completed',6).split())
            else:ident=detail=''
        except (RuntimeError,subprocess.TimeoutExpired,ValueError):
            state='offline';ident=detail=''
        if (state,ident,detail)!=last:
            last=(state,ident,detail)
            print(stamp(),round(time.monotonic()-start,1),state,ident,detail,flush=True)
            events.append([stamp(),round(time.monotonic()-start,1),*last])
            save()
        if state in ('device','recovery') and ident and ident!=prev:
            if not seen:
                out['early']=details(state)
                save()
                seen=True
            if state=='recovery':
                print('Another boot into recovery. No restart.',flush=True)
                return 3
            if detail.endswith(' 1'):
                out['complete']=details(state)
                save()
                require(out['complete']['id']==ident and s('getprop ro.ctc.revision')==rev,'system after reboot')
                return 0
        time.sleep(1.5)
    return 2
def main(label,action):
    require(re.fullmatch('[a-z0-9-]+',label) and not (L/('observed-'+label+'.json')).exists(),'unique label')
    record=json.loads((L/'installed.json').read_text())
    require(all(record[k]==new[k] for k in ['system','boot','rom']) and record['recovery']==sha256(recovery)
          and all(record[k] is False for k in ['boot_written','recovery_written','data_wipe']),'installation evidence')
    if action=='start':
        validate()
        require(record['id']==bootid() and s('cat '+tag+'/done')=='finished' and
            s('busybox tail -n 1 '+tag+'/install.log')=='CTC_LITE_OK','one completed run')
        require(not (L/'first-reboot.json').exists(),'already attempted')
        log('first-reboot.json',details('recovery-before'))
        prev=record['id']
        p.raw('reboot',timeout=14)
    elif action=='watch':prev=record['id']
    else:raise ValueError('action')
    return watch(label,prev)
if __name__=='__main__':sys.exit(main(*sys.argv[1:]))

