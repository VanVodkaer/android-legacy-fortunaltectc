"""Check camera preview startup, saving only camera service and kernel messages."""
import re,sys,time,subprocess,os,threading,shlex
from pathlib import Path
from check_phone import Phone,ROOT
from bootimage import require


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev

p=Phone(_ctc_serial())
def sh(c,timeout=30):return p.shell(c,timeout)
def guard():
    p.identified()
    require(p.raw("get-state")=="device" and sh("getprop ro.ctc.board")=="G5309W-R11-AOI1","board")
    require(sh("getprop sys.boot_completed")=="1","boot")
def reset():
    require("Device 0 is closed" in sh("dumpsys media.camera") and "Device 1 is closed" in sh("dumpsys media.camera"),"camera in use")
    old=sh("getprop init.svc_debug_pid.vendor.qcamerasvr")
    sh("setprop ctl.restart vendor.qcamerasvr")
    time.sleep(2.8)
    require(old!=sh("getprop init.svc_debug_pid.vendor.qcamerasvr") and sh("getprop init.svc.vendor.qcamerasvr")=="running","restart")
def record(label,kind,secs=10,again=False,size="640"):
    guard()
    require(re.fullmatch("[a-z0-9-]+",label),"label")
    target=ROOT/"logs"/("preview-"+label+".log")
    require(not target.exists(),"log exists")
    require(5<=secs<=40 and size in ('0','640','320','1280','1920','352','360','176'),"arguments")
    if again:reset()
    if 'secure=false' in sh("dumpsys window policy |grep 'secure='|head -n 1"):
        sh("input keyevent KEYCODE_WAKEUP; sleep 1; wm dismiss-keyguard")
        for _ in range(10):
            if "showing=true" not in sh("dumpsys window policy |grep 'showing='|head -n 1"):break
            time.sleep(.3)
    require('showing=true' not in sh("dumpsys window policy |grep 'showing='|head -n 1"),"screen not ready")
    tasks={"go":"com.google.android.apps.cameralite/.capture.CaptureActivity",
           "snap":"org.lineageos.snap/com.android.camera.PermissionsActivity",
           "back":"local.ctc.probe/.Preview","front":"local.ctc.probe/.Preview"}
    comp=tasks[kind]
    app=comp.split('/')[0]
    sh("am force-stop "+app)
    k0=float(sh("dmesg |tail -n1|cut -d'[' -f2|cut -d']' -f1"))
    q=sh("getprop init.svc_debug_pid.vendor.qcamerasvr")
    args=["adb","-s",_ctc_serial(),"logcat","-b","main","-b","system","-b","crash","-v","threadtime","-T","1"]
    proc=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    lines=[]
    avoid=re.compile(r'(?:^\s*$|ss[id]{2}|password|\/data\/user|\/sdcard|\/storage\/emulated|email|battery.*serial|iccid|imei|credential|@gmail|latitude|longitude|gps_|auth_token|android_id|(?:[0-9A-Fa-f]{2}[:\-]){5}[0-9A-Fa-f]{2})',re.I)
    def collect():
        for raw in proc.stdout:
            l=raw.decode('utf8','replace').rstrip()
            if avoid.search(l):continue
            if not re.search(r"(?:\b(?:[VIWDEF])\s+(?:\S*camera|ctcprobe|mm-|mct|qcam|isp|cpp|vfe|chromatix|jpeg|sensor|actuator|cam_|qomx|c2d|snap|qmmf|androidruntime|gralloc|hwcomposer|bufferqueue|surfaceview)|\s"+q+r"\s+\d+\s+[VIWDEF]\s)",l,re.I):continue
            if len(lines)<8000:lines.append(l[:395])
    th=threading.Thread(target=collect,daemon=True);th.start()
    time.sleep(.35)
    stats=[]
    try:
        a="am start -W -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -n "+comp
        if kind in ("back","front"):
            a+=" --ei facing "+str(int(kind=='front'))+" --ei preferred "+size+" --ei secs "+str(secs-1)
        if label.endswith("-tex"):a+=" --ez textureOnly true"
        if label.endswith("-negative"):a+=" --ez negative true"
        stats.append(sh(a))
        start=time.monotonic()
        for t in (min(3,secs*.36),secs*.75):
            time.sleep(max(0,t+start-time.monotonic()))
            stats.append(sh("dumpsys window|grep mCurrentFocus=|grep -E 'camera|ctc.probe|snap|launcher|Permission'|head -n 1"))
            if kind in ("go","snap"):
                layers=sh("dumpsys SurfaceFlinger --list |grep -F "+shlex.quote(app)+" |head -n 5")
                for layer in layers.splitlines():
                    if app not in layer or len(layer)>220:continue
                    samples=sh("dumpsys SurfaceFlinger --latency "+shlex.quote(layer))
                    shown=[]
                    for l in samples.splitlines():
                        fields=l.split()
                        if len(fields)==3 and fields[1].isdigit() and 0<int(fields[1])<2**62:shown.append(int(fields[1]))
                    hz=0 if len(shown)<2 else (len(shown)-1)*1e9/max(1,shown[-1]-shown[0])
                    stats.append("Presented %d fps %.2f newest %d %s"%(len(shown),hz,max(shown,default=0),layer))
                stats.append(sh("grep -Ei ' (cpp|ispif|vfe)$' /proc/interrupts || true"))
            stats.append(sh("dumpsys media.camera|grep -E 'REJECT device|CONNECT device|preview-size:|Device [01] is|preview enabled|Stream.*frame|Previewing|Frames produced'|head -n 13"))
            stats.append(sh("ps -T -p $(pidof mm-qcamera-daemon) -o STAT,WCHAN|sort|uniq -c|head -n 15"))
        time.sleep(max(0,secs+start-time.monotonic()))
    finally:
        sh("input keyevent KEYCODE_HOME")
        time.sleep(2)
        proc.terminate();proc.wait(6);th.join(3)
    k=sh("dmesg |grep -iE 'msm_isp|mm-qcamera|msm_vfe|camif|mipi|csiphy|camera|imx219|msm_cci|msm_cpp|msm_csid|msm_sensor|msm_post_event|msm_vb2|msm_buf|msm_cam|msm_sd|Evt_(id|type|session)|ctc-cam|ion_map|msm_vidc|msm_iommu|kgsl|kernel panic|Warning: CPU:|V4L2|cpp_' |grep -viE 'logd.audit|i2c-msm-v2|wlan|type=14'|tail -n 1250 || true")
    kernel=[l[:330] for l in k.splitlines() if (m:=re.match(r"^\[\s*(\d+\.\d+)\]",l)) and float(m[1])>k0 and not avoid.search(l)]
    target.write_text('\n'.join([*stats,"== CAMERA ==",*lines,"== KERNEL ==",*kernel])+"\n",encoding="utf-8")
    print("camera events",len(lines),"kernel",len(kernel),"target",label,flush=True)
    print("\n".join(l[:155] for l in lines if "CTCProbe" in l)[-1150:])
    print("\n".join(l[:155] for l in kernel if re.search("fail|err|timeout|invalid|Timed out",l,re.I))[:1180])
if __name__=="__main__":
    record(sys.argv[1],sys.argv[2],int(sys.argv[3]),'restart' in sys.argv,sys.argv[4] if len(sys.argv)>4 else "640")
