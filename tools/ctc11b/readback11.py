"""Verify all system bytes against the installed ZIP plus boot and recovery."""
from stage11 import *
from compare_live_ext4 import classify
from bootimage import SYSTEM
import base64,hashlib
def compare(suffix='install',image=rootname):
    require(re.fullmatch("[a-z0-9-]+",suffix),"suffix")
    ready()
    identify(image)
    require(not re.search(r"mmcblk0p24\s|by-name/system\s| /(system|system_root) ",s("cat /proc/mounts")),"system mounted")
    sysdev="/dev/block/mmcblk0p24"
    print(stamp(),"Independent readback of 1468006400 bytes",flush=True)
    raw=p.sha(sysdev)
    print(stamp(),"System raw",raw,flush=True)
    sample=base64.b64decode("".join(s("busybox dd if="+sysdev+" bs=4096 count=1 2>/dev/null | busybox base64").split()),validate=True)
    require(len(sample)==4096,"first block")
    reference=hashlib.sha256()
    actual=hashlib.sha256()
    fields={}
    with zipfile.ZipFile(files["rom"][0]) as z,z.open("system.img") as f:
        require(z.getinfo("system.img").file_size==SYSTEM,"size")
        first=f.read(4096)
        if sample!=first:fields=classify(first,sample)
        reference.update(first)
        actual.update(sample)
        while chunk:=f.read(1024*1024):
            reference.update(chunk)
            actual.update(chunk)
    require(reference.hexdigest()==info["system"] and raw==actual.hexdigest(),"mismatch outside ext4 mount accounting")
    print(stamp(),"All system bytes verified. ext4 mount account fields",fields,flush=True)
    result=dict(utc=stamp(),rom=info["rom"],system=raw,system_in_zip=reference.hexdigest(),ext4=fields,
           boot=sha256(getimage(image)),recovery=sha256(recovery),data_wipe=False)
    (ROOT/"logs"/("readback-11b-"+suffix+".json")).write_text(json.dumps(result,indent=2)+"\n")
if __name__=="__main__":compare(*sys.argv[1:])
