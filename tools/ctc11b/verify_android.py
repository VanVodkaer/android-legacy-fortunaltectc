"""Post-flash checks limited to device state; do not collect SSIDs, addresses or images."""
from phone11 import p,s,stamp,hw,require,ROOT
import datetime,json,sys,time,re
urls={
  "captive_portal_http_url":"http://connect.rom.miui.com/generate_204",
  "captive_portal_https_url":"https://connect.rom.miui.com/generate_204",
  "captive_portal_fallback_url":"http://connectivitycheck.platform.hicloud.com/generate_204",
  "captive_portal_other_fallback_urls":"https://connectivitycheck.platform.hicloud.com/generate_204"}
def inspect(label,revision="11.2"):
    require(revision in ("11.2","11.3-Lite","11.4-Lite"),"verified system revision")
    require(re.fullmatch("[a-z0-9-]+",label),"label")
    require(p.raw("get-state")=="device" and s("getprop sys.boot_completed")=="1","Android boot")
    hw()
    recheck={}
    result=dict(utc=stamp(),label=label)
    fields=dict(uname="uname -r",arch="uname -m",kernel_time="cat /proc/uptime |cut -d' ' -f1",
        shell_uid="id -u",selinux="getenforce",magisk="magisk -v",magisk_su="su -v",local_time="date '+%F %T %Z %z'",
        clock_seconds="date +%s",wifi_validated="dumpsys connectivity |grep -i 'WIFI' |grep -c 'VALIDATED' || true",
        time_cache="dumpsys network_time_update_service|grep 'NTP cache'|head -n1",
        boot_init="logcat -d -s CTCRegion:I | grep CTCRegion |tail -n 3",
        wifi_state="settings get global wifi_on",accel_events="dumpsys sensorservice | grep 'Acceleration : last'|head -n1",
        errors="dmesg |grep -iE 'Kernel panic|Unable to handle kernel|BUG: |WARNING: CPU:|Invalid ISP command|msm_post_event.*Timed out|k2hh.*i2c (read|write) error'|grep -viE 'audit|avc|logd|init:'|wc -l",
        boottime_watch="dmesg |grep -c 'CTC-DIAG' || true",
        board_camera="dumpsys media.camera|grep 'Device [01] is closed'|head -n2",
        usb_debug="settings get global adb_enabled",shell_secure="getprop ro.adb.secure",
        battery="cat /sys/class/power_supply/battery/capacity /sys/class/power_supply/battery/temp",
        wifi_probes="dumpsys network_stack|grep -E 'PROBE_(HTTP|HTTPS).*connect.rom.miui.com' |cut -d' ' -f3-8|tail -n6")
    for k,cmd in fields.items():
        try:result[k]=s(cmd,35)[:756]
        except Exception:result[k]="unavailable"
    pre=time.time()
    current=s("date +%s")
    post=time.time()
    result["clock_delta"]=round(int(current)+.5-(pre+post)/2,2)
    result["clock_upper_error"]=round(.5+(post-pre)/2,2)
    for key in ("ro.ctc.revision","ro.ctc.board","ro.build.version.release","ro.build.version.sdk","ro.product.cpu.abi","persist.sys.timezone","init.svc.vendor.qcamerasvr","init.svc.ctc-region","init.svc.zygote","init.svc.bootanim","sys.boot_completed"):
        result[key]=s("getprop "+key)
    for key in [*urls.keys(),"auto_time","auto_time_zone","ntp_server","ctc_regional_defaults"]:
        result[key]=s("settings get global "+key)
    result["http"]={}
    for k,v in urls.items():
        try:result["http"][k]=s("curl --connect-timeout 6 --max-time 11 -sS -o /dev/null -w '%{http_code} %{size_download} %{ssl_verify_result}' "+v,17)
        except Exception:result["http"][k]="timeout or unreachable"
    expected={**urls,"ro.ctc.revision":revision,"ro.ctc.board":"G5309W-R11-AOI1","ro.build.version.release":"11",
      "ro.build.version.sdk":"30","sys.boot_completed":"1","init.svc.zygote":"running","init.svc.bootanim":"stopped",
      "init.svc.vendor.qcamerasvr":"running","ro.product.cpu.abi":"armeabi-v7a","shell_uid":"2000","shell_secure":"1",
      "persist.sys.timezone":"Asia/Shanghai","ctc_regional_defaults":"1","ntp_server":"ntp.aliyun.com",
      "magisk":"31.1:MAGISK:R","magisk_su":"31.1:MAGISKSU","errors":"0"}
    for k,v in expected.items():
        if result[k]!=v:recheck[k]=result[k]
    if any(x!="204 0 0" for x in result["http"].values()):recheck["http"]=result["http"]
    if abs(result["clock_delta"])>10:recheck["clock"]="outside 10 seconds"
    if not result["time_cache"] or "mCertaintyMillis" not in result["time_cache"]:recheck["NTP"]="not synchronized yet"
    if not all(re.search("PROBE_"+method+r" .*ret=204",result["wifi_probes"]) for method in ('HTTP','HTTPS')):recheck["probes"]=result["wifi_probes"]
    result["review"]=recheck
    report=ROOT/"logs"/(('android-11b-' if revision=='11.2' else 'android-lite-')+label+'.json')
    report.write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(report.name,result["local_time"],"Magisk",result["magisk"],"Review",recheck,flush=True)
    return result
if __name__=='__main__':inspect(sys.argv[1])
