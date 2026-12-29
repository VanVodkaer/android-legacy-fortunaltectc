"""Refresh only this project's ZIPs on the phone, no block device operations.
Uses matching compressed members on the phone to avoid a second 537 MiB USB
transfer. Output must match the complete computer ZIP SHA-256 before rename.
"""
from pathlib import Path
from check_phone import Phone,ROM,CHECK,ROOT,filehash,failif,BIN
import json,zipfile,sys,time,hashlib,subprocess


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev


SD="/data/media/0/Download/G5309W-R11-TEST"
FIRST="fec78e0e364c42730a337235ff82a6d3fb0718c183cda3cfd91fab0cbeb0b04d"
CWM_V1="7a0d378e1e2a0c1781c584dd4280ef9b1e689a70e7ee5172f36c2b15afe88461"
INSTALLED_V1="5d530390fbe7b91971d8c3f0e3c13ec0958cfa0d6db6dae71037ae64e7d2e1a4"
PANEL_ROM="4873400c74cf01937270378cf5503870eda10f7c81b4f0d351a58cd0e9621c5e"
KNOWN_ROMS=(FIRST,CWM_V1,INSTALLED_V1,PANEL_ROM)
FIRST_CHECK="afe45ef33c8435b9b11919a093ecbbaf7a5fd5905efa9daf0941fb1231940b6b"
WORK=ROOT/"work/repack"

def plan(previous):
    before=filehash(previous)
    failif(before not in KNOWN_ROMS,"not an identified prior build")
    WORK.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(previous) as old,zipfile.ZipFile(ROM) as new:
        failif(new.read(BIN)==old.read(BIN),"ROM is not updated")
        for x in ["system.img"]:
            o,n=old.getinfo(x),new.getinfo(x)
            failif((o.file_size,o.CRC,o.compress_size)!=(n.file_size,n.CRC,n.compress_size),"payload changed")
        size=65536
        start=(old.getinfo("system.img").header_offset+size*2-1)//size
        length=old.start_dir//size-start
        new_start=start*size+new.start_dir-old.start_dir
        h=hashlib.sha256()
        with ROM.open('rb') as f,previous.open('rb') as g:
            head=f.read(new_start)
            h.update(head)
            g.seek(start*size)
            for _ in range(length):h.update(g.read(size))
            f.seek(length*size,1)
            tail=f.read()
            h.update(tail)
        failif(h.hexdigest()!=filehash(ROM),"cannot reconstruct exactly")
        (WORK/"header").write_bytes(head)
        (WORK/"tail").write_bytes(tail)
        info=dict(bs=size,skip=start,count=length,sha=h.hexdigest(),previous=before)
        (WORK/"layout.json").write_text(json.dumps(info))
        print("Repack verified. Transfer",len(head)+len(tail),"bytes",info,flush=True)

def stage(serial):
    from live_update import bundle,cwm
    from flash_boot_test import now
    p=Phone(serial)
    failif(serial!=_ctc_serial(),"wrong serial")
    cwm(p)
    expected,state=bundle()
    failif(p.sha("/sbin/recovery")!="fd04436b8bc82ddae19d695eea0e114e2268ce324aa31afcf47399093fbb13d5","unknown CWM")
    failif(not any(l.startswith("/dev/block/mmcblk0p27 /data ext4 rw,")
                   for l in p.shell("cat /proc/mounts").splitlines()),"userdata not mounted")
    failif(p.shell("busybox readlink -f "+SD)!=SD,"unexpected directory")
    layout=json.loads((WORK/"layout.json").read_text())
    failif(layout["sha"]!=expected,"stale plan")
    if layout["previous"]==PANEL_ROM:
        previous=json.loads((ROOT/"logs/phone-image-4873400c74cf.json").read_text())
        failif(previous["system"]!=state["system"] or previous["zip"]!=PANEL_ROM,"changed system payload")
    tmp="/tmp/g5309w-refresh-"+layout["sha"][:12]
    p.shell("mkdir -p "+tmp)
    def push(local,name):
        remote=tmp+"/"+name
        p.raw("push",str(local),remote)
        failif(p.sha(remote)!=filehash(local),"USB transfer mismatch")
        return remote
    def publish(src,dest):
        # The destination has already been checked against the original copy.
        draft=dest+".ctc-part"
        failif(p.sha(draft)!=filehash(src),"assembled file mismatch")
        p.shell("chown 1023:1023 "+draft+" && chmod 664 "+draft+" && mv -f "+draft+" "+dest+" && sync",timeout=120)
        print("On-device updated and verified",src.name,filehash(src),flush=True)
    read=SD+"/"+CHECK.name
    full=SD+"/"+ROM.name
    for path in (read,full):
        failif(p.shell("busybox readlink -f "+path)!=path,"wrong file")
        p.shell(f"test -f {path} && test ! -L {path} && test ! -e {path}.ctc-part && test ! -L {path}.ctc-part")
    probe=push(CHECK,"probe.zip")
    old=p.sha(read)
    if old!=filehash(CHECK):
        failif(old!=FIRST_CHECK,"unrecognized target check ZIP")
        p.shell("cp "+probe+" "+read+".ctc-part")
        publish(CHECK,read)
    with zipfile.ZipFile(CHECK) as z:
        (WORK/"probe").write_bytes(z.read(BIN))
    exe=push(WORK/"probe","probe")
    result=p.shell("chmod 700 "+exe+" && "+exe+" 3 1 "+read)
    failif("PASS  Read-only check" not in result,"preflight failed")
    print(result,flush=True)
    print("Verifying original ROM copy",flush=True)
    old=p.sha(full)
    if old!=filehash(ROM):
        failif(old not in KNOWN_ROMS or old!=layout["previous"],"unrecognized target ROM")
        header=push(WORK/"header","header")
        tail=push(WORK/"tail","tail")
        failif(layout["bs"]!=65536 or not 1<=layout["skip"]<200 or not 1<=layout["count"]<10000,"bad copy range")
        print("Reassembling ZIP from verified local payload",flush=True)
        line="( cat "+header+" && busybox dd if="+full+" bs=65536 skip="+str(layout["skip"])+" count="+str(layout["count"])+" 2>/dev/null && cat "+tail+" ) > "+full+".ctc-part"
        p.shell("set -C; "+line,timeout=290)
        publish(ROM,full)
        failif(p.sha(full)!=expected,"published ZIP hash changed")
    with zipfile.ZipFile(ROM) as z:
        (WORK/"zipcheck").write_bytes(z.read(BIN))
    failif((WORK/"zipcheck").read_bytes()!=(ROOT/"work/installer/install").read_bytes(),"wrong installer")
    exe=push(WORK/"zipcheck","zipcheck")
    print("Checking payload in CWM (read-only)",flush=True)
    start=time.monotonic()
    text=p.shell("chmod 700 "+exe+" && "+exe+" --verify-zip "+full,timeout=1200)
    failif("离线校验通过" not in text,"no verification result")
    (ROOT/"logs/cwm-verify-zip.txt").write_text(text+"\n",encoding="utf-8")
    record={"utc":now(),"verified":True,"zip":expected,"system":state["system"],
            "boot":state["boot"],"previous":layout["previous"],"method":"matching compressed system member"}
    (ROOT/"logs"/("phone-"+expected[:12]+".json")).write_text(json.dumps(record,indent=2)+"\n")
    print("CWM payload PASS",round(time.monotonic()-start,1),"s",flush=True)
    print("No flash or format. Recovery tmpfs is volatile.")

if __name__=="__main__":
    if sys.argv[1]=="plan":plan(Path(sys.argv[2]))
    elif sys.argv[1]=="copy":stage(sys.argv[2])
    else:sys.exit("choose plan <previous-zip> or copy <serial>")
