"""R11 camera boot build. Launch with PYTHONPATH=tools under WSL."""
from bootimage import *
import os,sys,re,subprocess,shutil
D=W/"r12"
T=Path(os.environ["TOP"])
source=(W/"boot.img").read_bytes()
require(sha256(source)=="98777a85025d054b574145c459661836d0fe44e4f31a0a5e6cde23e470c556bd","original")
h,parts,cmd,tail=read_image(source)
require(len(cmd)==179 and not h[10] and tail==FOOT,"known layout")
require((D/"ctc11/config").read_bytes()==(W/"ctc11/config").read_bytes(),"kernel config")
kernel=(D/"ctc11/zImage").read_bytes()
require(kernel!=parts[0] and abs(len(kernel)-len(parts[0]))<196608,"kernel length")
def output(name,rd):
    out=D/(name+'.img')
    new=[kernel,rd,parts[2],parts[3]]
    hh=list(h)
    hh[1]=len(kernel)
    hh[3]=len(rd)
    hh[13]=android_id(new)
    b=pad(HDR.pack(*hh))+b"".join(map(pad,new))+FOOT
    check,pp,cc,tt=read_image(b)
    require(len(b)<BOOT and pp==new and cc==cmd and tt==FOOT,"boot roundtrip")
    require(not out.exists() or out.read_bytes()==b,"change label for new kernel")
    out.write_bytes(b)
    print(name, len(b), sha256(b))
label=sys.argv[1]
require(re.fullmatch("[a-z]{2,5}",label) is not None,"label")
output("plain-"+label,parts[1])
if "trial" in sys.argv:
    # Default watchdog only. No remote interactions, framebuffer capture or init_rc replacement.
    exe=T/"build"/("watch-"+label)
    subprocess.run(["arm-linux-gnueabi-gcc","--sysroot="+str(T/"cross"),"-O2","-static","-s","-marm","-march=armv7-a",
                    "-Wall","-Wextra","-Werror",'-DRUN="'+label+'"',W/"early-log.c","-o",exe],check=True)
    entries=parse_newc(unpack_ramdisk(parts[1]))
    init=next(e for e in entries if e.name=="init")
    require(not any(e.name=="init.android" for e in entries),"already supervised")
    init.name="init.android"
    fields=init.fields.copy()
    fields[0]=max(e.fields[0] for e in entries)+1
    entries.insert(-1,Entry(fields,"init",exe.read_bytes()))
    rd=gzip.compress(emit_newc(entries),compresslevel=8,mtime=0)
    output("watch-"+label,rd)
