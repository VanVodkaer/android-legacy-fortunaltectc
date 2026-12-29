"""Release read cache for this lab's closed large build inputs under WSL.
Does not change any files, VM settings, or system-wide cache controls.
"""
import os,sys,time
from pathlib import Path
base=Path(os.environ['LAB']).resolve()
assert base.name=='lab' and (base/'los19').is_dir()
folders=['download','arm64/control','arm64/verification','arm64/linux','arm64/out-oem',
         'arm64/out-generic310','arm64/out-virt310','arm32/out','los19/prebuilts/gradle-plugin',
         'los19/out/soong/.intermediates/external','los19/out/target/product/fortunaltectc/obj',
         'los19/out/host/linux-x86/obj','virtual32/soft-build/out','mainline-rev11/out',
         'los19/out/soong/.intermediates/art','los19/out/soong/.intermediates/frameworks']
def items():
    for pattern in ['los19/out/*.ninja','los19/out/soong/*.ninja','los19/out/soong/*.mk','logs/los-*.log']:
        yield from base.glob(pattern)
    for d in folders:
        root=base/d
        if not root.exists() or not root.resolve().is_relative_to(base):continue
        for parent,_,names in os.walk(root):
            for n in names:
                yield Path(parent)/n
count=amount=0
for f in items():
    try:
        if f.is_symlink() or f.stat().st_size<262144 or not f.is_file():continue
        if f.stat().st_mtime>time.time()-180:continue
        with f.open('rb') as stream:
            os.posix_fadvise(stream.fileno(),0,0,os.POSIX_FADV_DONTNEED)
            amount+=os.fstat(stream.fileno()).st_size;count+=1
    except (FileNotFoundError,PermissionError,IsADirectoryError):pass
print('Read-cache release requested for',count,'files, input MiB',amount//(1024**2))

