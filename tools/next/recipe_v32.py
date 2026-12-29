"""Make the ARM QEMU port available relative to the shipped R11.2 source base."""
import os,json,subprocess as sp,shutil,difflib,hashlib
from pathlib import Path
from rebuild12_kernel import sha,require
lab=Path(os.environ['LAB'])
def generate():
    d=lab/'arm32'
    sd=d/'recipe'
    sd.mkdir(exist_ok=True)
    paths=['arch/arm/kernel/process.c','arch/arm/mach-virt/Makefile','arch/arm/mach-virt/ctc-virt-led.c',
           'arch/arm/mach-virt/virt.c','drivers/power/Makefile','drivers/rtc/hctosys.c',
           'drivers/staging/android/binder.c','drivers/staging/android/uapi/binder.h','drivers/video/vfb.c',
           'kernel/printk.c','mm/page_alloc.c']
    files={}
    diff=[]
    for path in paths:
        a=lab.parent/'kernel11b'/path
        b=d/'kernel'/path
        require(b.exists() and not b.is_symlink(),b)
        rec={'from':sha(a) if a.exists() else None,'to':sha(b)}
        require(rec['from']!=rec['to'],path)
        files[path]=rec
        old=a.read_bytes().splitlines(keepends=True) if a.is_file() else []
        new=b.read_bytes().splitlines(keepends=True)
        patch=difflib.diff_bytes(difflib.unified_diff,old,new,
            ('a/'+path if a.exists() else '/dev/null').encode(),('b/'+path).encode())
        for line in patch:
            diff.append(line)
            if not line.endswith(b'\n'):diff.append(b'\n\\ No newline at end of file\n')
    patch=sd/'arm32-virt.patch'
    patch.write_bytes(b''.join(diff))
    require(b'/home/' not in patch.read_bytes(),'work path')
    shutil.copyfile(d/'config.virt',sd/'config.virt')
    cfg=sha(sd/'config.virt')
    require(cfg=='d9476a3f5194e1d4378ea2d7a167578518a6fe5bf8c02cd28e714c8c6dd5450c','config')
    data={'files':files,'output':sha(d/'out-fixed/arch/arm/boot/zImage'),'config':cfg,'patch':sha(patch)}
    (sd/'arm32-virt.json').write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
    print(len(files),'changed files',patch.stat().st_size,'patch bytes',data['output'])
if __name__=='__main__':generate()

