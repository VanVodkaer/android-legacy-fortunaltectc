"""Observe a single, explicitly selected restart from stock Samsung's power menu.
Records only the restart target and startup state. Does not modify partitions.
"""
from check_phone import Phone,ROOT,failif
import subprocess,sys,time,re,xml.etree.ElementTree as ET
from threading import Thread
import concurrent.futures as cf

def main(serial):
    p=Phone(serial)
    p.identified()
    failif(p.shell("getprop ro.build.display.id")!="KTU84P.G5309WKEU1AOH2","wrong Android build")
    failif(p.shell("getprop sys.boot_completed")!="1","not ready")
    d="/data/local/tmp/g5309w-ctc-r11/"
    p.shell("mkdir -p "+d)
    p.raw("push",str(ROOT/"work/power-menu.txt"),d+"power-menu.txt")
    if "mScreenOn=false" in p.shell("dumpsys power | grep mScreenOn="):
        p.shell("input keyevent 26")
        time.sleep(1)
    if "设备选项" not in p.shell("dumpsys window windows | grep mCurrentFocus"):
        p.shell("monkey -f "+d+"power-menu.txt 1")
    failif("设备选项" not in p.shell("dumpsys window windows | grep mCurrentFocus"),"menu not open")
    def tap(txt,resource=None,confirm=False):
        ui=d+"power-ui.xml"
        p.shell("uiautomator dump "+ui)
        data=p.shell("cat "+ui)
        tree=ET.fromstring(data)
        buttons=[e for e in tree.iter("node") if e.get("text")==txt and
                 (not resource or e.get("resource-id")==resource)]
        if confirm:
            failif("您的设备将重新启动" not in data or "取消" not in data,"not the restart dialog")
        else:failif("设备选项" not in data,"not the power menu")
        failif(len(buttons)!=1,"missing control")
        x,y,a,b=map(int,re.findall(r"\d+",buttons[0].get("bounds")))
        failif("mScreenOn=true" not in p.shell("dumpsys power | grep mScreenOn="),"display off")
        p.shell(f"input tap {(a+x)//2} {(b+y)//2}")
    tap("重新启动")
    # Use only selected system log tags and a closed list of valid reasons.
    output=[]
    def watch(cmd,props):
        sub=subprocess.Popen([*p.adb,*cmd],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        try:
            for ln in sub.stdout:
                s=ln.decode("utf8","replace").strip()
                if props:
                    if re.fullmatch(r"ctl=[a-zA-Z0-9,\-]* req=[a-zA-Z0-9,\-]*",s) and s not in output:
                        output.append(s)
                else:
                    if re.search("reboot|restart|powerctl|shutdown reason",s,re.I):
                        # Do not retain arbitrary log text or personal identifiers.
                        words=re.findall(r"\b(?:reboot(?:ing)?|restart(?:ing)?|shutdown|reason|null|normal|recovery|requested|update|powerctl|power|system|rebootSafeMode|true|false|safe|user|download|bootloader|now)\b",s,re.I)
                        if words and len(output)<32:output.append("event "+" ".join(words))
        finally:
            if sub.poll() is None:sub.terminate()
    workers=[Thread(target=watch,daemon=True,args=(["logcat","-v","brief","-b","system","-s",
                "PowerManagerService:I","ShutdownThread:I","PowerManagerServiceDisplay:I","WindowManager:I"],False)),
             Thread(target=watch,daemon=True,args=(["shell",'for i in $(busybox seq 1 80); do echo "ctl=$(getprop sys.powerctl) req=$(getprop sys.shutdown.requested)"; busybox usleep 180000; done'],True))]
    for w in workers:w.start()
    try:tap("确定","android:id/button1",True)
    except RuntimeError as err:
        if "not found" not in str(err) and "closed" not in str(err):raise
    print("Confirmed Samsung system restart",flush=True)
    t=time.monotonic()
    offline=False
    while time.monotonic()-t<70:
        state=subprocess.run([*p.adb,"get-state"],capture_output=True,text=True,timeout=6).stdout.strip()
        if state not in ("device","recovery"):offline=True
        if offline and state in ("device","recovery"):
            try:
                version=p.shell("getprop ro.build.display.id")
                if version=="KTU84P.G5309WZNU1AOE2" or p.shell("getprop sys.boot_completed")=="1":
                    output.append(f"Returned as {state} {version}")
                    break
            except Exception:pass
        time.sleep(1)
    for w in workers:w.join(timeout=1)
    res="\n".join(output)+"\n"
    print(res)
    (ROOT/"logs/menu-restart-observed.log").write_text(res)

if __name__=="__main__":main(sys.argv[1])
