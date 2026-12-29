"""Stage verified user-facing files on this device, resume safely after USB loss."""
from phone11 import *
from check_phone import CHECK,filehash
import zipfile
T=D/"packages"
info=json.loads((T/"tested.json").read_text())
rootname="root-ispd-m311"
require(info['boot']==sha256(getimage(rootname)) and info['tests']>=37,"release manifest")
SD="/data/media/0/Download/G5309W-R11.2"
files={"rom":(T/info["zip"],info["rom"]),
    "check":(CHECK,"c11fee091fee6b3751b5daaf8d8d3cce9f3d14b192f6132503b8d2931d1cae85"),
    "plain":(T/"SM-G5309W-R11.2-BOOT-ONLY-NoRoot.zip","fdfff8daa7d01159dfdaa931abd4b2e718b35cfc1621cedbcc338cbc51384f4b"),
    "back":(T/"SM-G5309W-R11.2-BOOT-ONLY-Magisk311.zip","fe59ac272c415eccf10078e6fa49b6f6b4ef518120542f2525f5085468dd302b"),
    "app":(ROOT/"downloads/Magisk-v31.1.apk","89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7")}
def local_check():
    for kind,(path,h) in files.items():
        require(re.fullmatch("[a-zA-Z0-9_.-]+",path.name) and filehash(path)==h,"bad local file "+kind)
    with zipfile.ZipFile(files["rom"][0]) as z:
        require(sha256(z.read("META-INF/com/google/android/update-binary"))==info["installer"] and
                sha256(z.read("boot.img"))==info['boot'],"ROM files")
def upload():
    ready()
    identify("watch-mrb")
    local_check()
    require(s("busybox grep ' /data ' /proc/mounts").startswith("/dev/block/bootdevice/by-name/userdata /data ext4 rw,"),"data")
    require(s("busybox readlink -f /data/media/0/Download")=="/data/media/0/Download","media path")
    require(p.exists("/data/media/0/Download/G5309W-R11-TEST/"+CHECK.name),"known storage")
    require(int(s("busybox df -k /data | busybox tail -n 1").split()[-3])>1450000,"space")
    if not p.exists(SD):
        s("mkdir "+SD+" && busybox chown 1023:1023 "+SD+" && chmod 775 "+SD)
    require(s("busybox readlink -f "+SD)==SD,"target link")
    verified={}
    for kind in ("check","rom","plain","back","app"):
        path,h=files[kind]
        name=SD+"/"+path.name
        print(stamp(),kind,path.stat().st_size,flush=True)
        if not p.exists(name):
            tmp=SD+"/.ctc-"+secrets.token_hex(6)+".part"
            require(not p.exists(tmp),"staging file")
            p.raw("push",str(path),tmp,timeout=480)
            require(p.sha(tmp)==h,"transfer failed "+kind)
            s("test ! -e "+name+" && busybox chown 1023:1023 "+tmp+" && chmod 664 "+tmp+" && busybox mv "+tmp+" "+name+" && busybox sync")
        else:require(p.sha(name)==h,"different existing file")
        require(s("busybox readlink -f "+name)==name and int(s("busybox ls -ldn "+name).split()[4])==path.stat().st_size,"staged path")
        verified[kind]=dict(file=name,sha256=h)
        print(stamp(),"verified",h,flush=True)
    (ROOT/"logs/phone-11b-packages.json").write_text(json.dumps(verified,indent=2)+"\n")
if __name__=="__main__":upload()
