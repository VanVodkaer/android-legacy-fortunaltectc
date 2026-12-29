"""Build a temporary, single-use boot safety guard. Never include in ROM."""
from bootimage import *
import os,re,sys,subprocess
D=W/'r12'
T=Path(os.environ['TOP'])
name,label=sys.argv[1:]
require(re.fullmatch("root-[a-z0-9-]{2,32}",name) and re.fullmatch("[a-z]{2,5}",label),"labels")
h,parts,cmd,tail=read_image((D/(name+'.img')).read_bytes())
entries=parse_newc(unpack_ramdisk(parts[1]))
init=next(e for e in entries if e.name=='init')
require(init.data.startswith(b'\x7fELF') and ".backup/.magisk" in (e.name for e in entries),"manager init required")
require(not any(e.name=='init.android' for e in entries),"already guarded")
source=(W/"early-log.c").read_text()
anchor='execve("/init.android",argv,env);'
require(source.count(anchor)==1,"watch source")
# Restore the official init path in the unpacked, transient boot ramdisk.
source=source.replace(anchor,'if(rename("/init.android","/init"))return_to_cwm();\n execve("/init",argv,env);')
build=T/"build/r11b";build.mkdir(exist_ok=True)
c=build/("guard-"+label+".c")
c.write_text(source)
exe=c.with_suffix("")
subprocess.run(["arm-linux-gnueabi-gcc","--sysroot="+str(T/"cross"),"-O2","-static","-s","-marm","-march=armv7-a",
                    "-Wall","-Wextra","-Werror",'-DRUN="'+label+'"',c,"-o",exe],check=True)
init.name='init.android'
f=init.fields.copy()
f[0]=max(e.fields[0] for e in entries)+1
entries.insert(-1,Entry(f,'init',exe.read_bytes()))
parts[1]=gzip.compress(emit_newc(entries),compresslevel=8,mtime=0)
hh=list(h);hh[3]=len(parts[1]);hh[13]=android_id(parts)
b=pad(HDR.pack(*hh))+b"".join(map(pad,parts))+tail
require(len(b)<BOOT and tail==FOOT and read_image(b)[1:]==(parts,cmd,tail),"watch boot")
file=D/("watch-"+label+".img")
require(not file.exists() or b==file.read_bytes(),"existing trial label")
file.write_bytes(b)
print(file.name,len(b),sha256(b))
