"""Android 11.3 Lite: verify build, package resolution and the display pipeline.
No screen images, network names, phone numbers or user application list.
"""
from phone_lite import *
import verify_android as diag
def check(label):
    require(re.fullmatch('[a-z0-9-]+',label),'label')
    require(not (L/('checks-'+label+'.json')).exists() and not (ROOT/'logs'/('android-lite-'+label+'.json')).exists(),'existing label')
    require(s('getprop ro.ctc.revision')==rev,'Lite only')
    result=diag.inspect(label,rev)
    summary=json.loads((L/'system.json').read_text(encoding='utf8'))
    require(summary['system']==new['system'],'release image')
    system={x[8:] for x in s('pm list packages -s',60).splitlines() if x.startswith('package:')}
    kept='android com.android.settings com.android.systemui com.android.providers.settings com.android.providers.telephony com.android.providers.contacts com.android.providers.downloads com.android.providers.media com.android.server.telecom com.android.phone com.android.dialer com.android.messaging com.android.contacts com.android.bluetooth com.android.inputmethod.latin com.android.documentsui com.android.externalstorage org.lineageos.snap'.split()
    if is_ime:kept.append('org.fcitx.fcitx5.android')
    ui=s('cmd package resolve-activity --brief -a android.media.action.STILL_IMAGE_CAMERA').splitlines()[-1]
    review=result['review'].copy()
    state=dict(utc=stamp(),id=bootid(),label=label,review=review,app_count=len(system),
       system_removed={k:k not in system for k in summary['removed']},
       system_required={k:k in system for k in kept},
       default_snap=ui.startswith('org.lineageos.snap/'))
    for evidence in ('system_removed','system_required'):
        if not all(state[evidence].values()):review[evidence]=[k for k,v in state[evidence].items() if not v]
    if not state['default_snap']:review['default_snap']=False
    for n,c in [
        ('resolution','wm size'),
        ('density','wm density'),
        ('panel','cat /sys/class/lcd/panel/lcd_type'),
        ('brightness','cat /sys/class/leds/lcd-backlight/brightness'),
        ('fb','cat /sys/class/graphics/fb0/virtual_size'),
        ('panel_state',"dumpsys display|grep -E 'Display Power: state|mScreenState='|head -n2"),
        ('data_kib',"df -k /data | tail -n1 |tr -s ' ' |cut -d' ' -f2-4"),
        ('graphics','getprop init.svc.surfaceflinger'),
        ('camera_service','service check media.camera'),
        ('camera_provider','getprop init.svc.vendor.camera-provider-2-4'),
        ('display_errors',"dmesg|grep -Ei 'Unexpected IOMMU page fault|mdss_dsi.*failed to call|mdss_mdp.*timed out|mdss_dsi.*timed out'|wc -l"),
        ('crashes',"logcat -b crash -d|grep -E 'FATAL EXCEPTION|Fatal signal |Abort message'|wc -l"),
        ('sensor_count',"dumpsys sensorservice|grep -ic k2hh || true"),
        ('camera_count',"dumpsys media.camera|grep '^Number of camera devices:'|head -1|cut -d' ' -f5"),
        ('reset_status','cat /proc/reset_reason'),
        ('abi','getprop ro.product.cpu.abilist'),
        ('free_kib',"cat /proc/meminfo|grep -E 'MemAvailable:|MemFree:|SwapFree:'")]:
        try:state[n]=s(c,30)[:250]
        except Exception:state[n]=None
    for n,v in {'camera_service':'Service media.camera: found','camera_provider':'running','camera_count':'2','graphics':'running','crashes':'0','display_errors':'0'}.items():
        if state[n]!=v:review[n]=state[n]
    log('checks-'+label+'.json',state)
    print(state['utc'],state['panel_state'],state['resolution'],state['data_kib'],state['app_count'],state['review'],flush=True)
    return 1 if review else 0
if __name__=='__main__':sys.exit(check(*sys.argv[1:]))

