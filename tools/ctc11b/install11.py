"""Run the already local, verified R11.2 ZIP using TWRP. Never reboot implicitly."""
from stage11 import *
from phone11 import readback
from bootimage import sha256
import subprocess
base=SD+"/"+files['rom'][0].name
folder='/tmp/ctc-rom-'+info['rom'][:14]
def save():
    out=s("cat "+folder+"/install.log")
    evidence=s("busybox grep -E 'R11.2-Android11|Updater process|PASS  |Checking (system|boot).img|Writing (system|boot).img|Reading back|CTC Rev11  OK|Partition map|Battery  |Unmounting System' /tmp/recovery.log | busybox tail -n 42")
    (ROOT/'logs/phone-11b-install.log').write_text(out+"\n===== TWRP =====\n"+evidence+"\n",encoding="utf-8")
    require("PASS  System and Boot verified. Data untouched." in out and out.endswith("CTC_R11B_INSTALLED"),"inspect TWRP and do not reboot")
    require(evidence.strip().endswith("I:Updater process ended with RC=0") and "PASS  System and Boot verified. Data untouched." in evidence,"non-zero TWRP")
    ready()
    identify(rootname)
    print(stamp(),"PASS TWRP installed R11.2 locally, recovery is unchanged",flush=True)
def wait():
    last=""
    for i in range(400):
        try:
            out=s("busybox tail -n 3 "+folder+"/install.log",30)
            if last!=out:
                print(stamp(),out.replace("\n"," ")[-203:],flush=True)
                last=out
            if "CTC_R11B_INSTALLED" in out or p.exists(folder+"/done"):
                return save()
        except (subprocess.TimeoutExpired,RuntimeError):
            if i>398:raise
        time.sleep(3)
    raise TimeoutError("inspect the local logs, no retry or reboot")
def run():
    ready()
    old=identify("watch-mrb")
    target=getimage(rootname)
    local_check()
    prior=json.loads((ROOT/"logs/final-twrp-system.json").read_text())
    require(prior["actual"]=="e9232f2305cdca40e238b5c0d30e272d067bc28d9a96cbb8d415e4ddfc2c4054" and
            prior["actual"] in (ROOT/"logs/system-before-11b.log").read_text(),"unexpected existing system")
    require("PASS  Read-only check. No partitions written." in s("busybox tail -n 100 /tmp/recovery.log"),"need this boot's check")
    verified=json.loads((ROOT/"logs/phone-11b-packages.json").read_text())
    require(verified["rom"]==dict(file=base,sha256=info["rom"]),"not staged")
    require(s("busybox readlink -f "+base)==base and not p.exists(folder),"path or existing run")
    s("mkdir -m 700 "+folder)
    job=f"""#!/sbin/sh
set -eu
cd {folder}
export PATH=/sbin:/system/bin
trap 'echo done > done' EXIT
test "$(busybox sha256sum {base} |busybox cut -d' ' -f1)" = {info['rom']}
echo CTC_HASH_OK
test "$( {readback(16,old)})" = {sha256(old)}
test "$( {readback(17,recovery)})" = {sha256(recovery)}
/sbin/twrp install {base}
busybox sync
test "$( {readback(16,target)})" = {sha256(target)}
test "$( {readback(17,recovery)})" = {sha256(recovery)}
echo CTC_R11B_INSTALLED
"""
    host=D/"job-11b.sh"
    host.write_bytes(job.encode())
    p.raw("push",str(host),folder+"/go.sh")
    require(s("busybox sha256sum "+folder+"/go.sh").split()[0]==sha256(job.encode()),"job")
    s("cd "+folder+" && /sbin/sh -n ./go.sh")
    print(stamp(),"Verified job; starting local TWRP installation",folder,flush=True)
    s("cd "+folder+" || exit 1; /sbin/busybox nohup /sbin/busybox setsid /sbin/sh ./go.sh </dev/null >./install.log 2>&1 & echo PID=$!; busybox sleep 1")
    wait()
if __name__=="__main__":
    if sys.argv[1:]==["install"]:run()
    elif sys.argv[1:]==["status"]:wait()
    elif sys.argv[1:]==["verify"]:save()
    else:raise RuntimeError("install, status or verify")
