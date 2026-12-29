"""One manual warm recovery visit from the tested 11.3 system.
Capture the first display and power logs, with no BCB edits or automatic retry.
"""
from phone_lite import *
from phone11 import hw
from watch_lite import details
import time,re,subprocess
def report(label):
    require(p.raw('get-state')=='recovery' and s('getprop ro.ctc.recovery')=='rev11','TWRP only')
    filt="dmesg | busybox grep -iE 'power on reason|smem.*reason|warm reset|pon.*reason|cold boot|Key is (pressed|released)|qpnp.*pon|reset.reason|power_on|MDSS|MDP3|dsi|panel|display|hx8389c|IOMMU|msm_fb|fb0:|cont_splash|regulator.*(lcd|disp)|lcd_id|restart_reason|reboot.reason' |busybox grep -viE 'cmdline|command line|serial|password|audit|addr.*mac|access token|imei|EFS|androidboot'|busybox head -n 800"
    entry=s(filt,14)
    (L/('display-'+label+'.log')).write_text(entry+'\n',encoding='utf8')
    state=details('warm-recovery-'+label)
    state['interrupt']=s("busybox grep -E 'MDSS|msm_iommu_(nonsecure|secure)_irq' /proc/interrupts |busybox cut -c1-74")
    state['total_faults']=entry.lower().count('unexpected iommu page fault')
    state['dsi_tx_failed']=entry.lower().count('failed to call cmd_dma_tx')
    state['on']=s('cat /sys/class/graphics/fb0/show_blank_event')
    log('panel-'+label+'.json',state)
    print(stamp(),state['id'],state['up'],state['panel_bl'],state['on'],'iommu',state['total_faults'],'dsi',state['dsi_tx_failed'],flush=True)
def start():
    require(is_ime and not (L/'entry-once.json').exists() and not (L/'installed.json').exists(),'one attempt from 11.3')
    require(p.raw('get-state')=='device' and s('getprop sys.boot_completed')=='1' and s('getprop ro.ctc.revision')=='11.3-Lite','tested phone only')
    hw();source()
    prior=json.loads((ROOT/'work/r11lite/installed.json').read_text())
    r=json.loads((ROOT/'work/r11lite/observed-start01.json').read_text())
    require(prior['system']==prev_hash and prior['boot']==new['boot'] and r['complete']['id']==bootid(),'unexpected boot')
    require(s('settings get secure default_input_method')=='org.fcitx.fcitx5.android/.input.FcitxInputMethodService','current selection')
    require(s("dumpsys media.camera|grep -c 'Device [01] is closed'")=='2','camera')
    require(s("dumpsys power |grep 'mWakefulness='")=='mWakefulness=Asleep','phone in use')
    require(s("dumpsys telephony.registry|grep 'mCallState='|grep -cv 'mCallState=0' || true")=='0','call')
    previous=details('before-warm-request')
    require(previous['id']==bootid(),'boot')
    log('entry-once.json',previous)
    s('sync')
    print(stamp(),'Starting one warm recovery visit',flush=True)
    p.raw('reboot','recovery-test',timeout=12)
    now=time.monotonic();last=None
    while time.monotonic()-now<360:
        try:
            mode=p.raw('get-state',timeout=4)
            current=bootid() if mode in ('recovery','device') else None
        except (RuntimeError,subprocess.TimeoutExpired):mode='offline';current=None
        if mode!=last:
            print(stamp(),round(time.monotonic()-now,1),mode,flush=True)
            last=mode
        if current and current!=previous['id']:
            if mode!='recovery':raise RuntimeError('no recovery reached, inspect')
            report('initial')
            time.sleep(4)
            capture()
            report('opened')
            return
        time.sleep(.8)
    raise TimeoutError('no new ADB connection')
if __name__=='__main__':start()

