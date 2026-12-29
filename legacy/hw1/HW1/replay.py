"""仅用 R11.2 的发布源码和新增补丁复建内核。"""
from pathlib import Path
import tempfile,subprocess as sp,hashlib,json,os,shutil,sys
from vidc import sha,check,test
here=Path(__file__).resolve().parent
def build(src,dst):
    check(not dst.exists(),'fresh output')
    check(sha(src)=='b7ce8775cf57323ea6746bed1a32e0499cf6177c3e5f898cd9ce916347322355','R11.2 archive')
    dst.mkdir()
    work=dst/'tree'
    sp.run(['tar','-xzf',src,'--no-same-owner','-C',dst,'kernel28r','board/config','r11.2/overlay'],check=True)
    (dst/'kernel28r').rename(work)
    changes=dst/'r11.2/overlay'
    items=[f for f in changes.rglob('*') if f.is_file()]
    check(len(items)==6,'overlay')
    for p in items:
        q=work/p.relative_to(changes)
        check(q.resolve().is_relative_to(work) and not p.is_symlink(),q)
        shutil.copyfile(p,q)
    rec=json.loads((dst.parent/'vidc-priority.json').read_bytes())
    patch=dst.parent/'vidc-priority.patch'
    check(sha(patch)==rec['patch'] and all(sha(work/n)==h for n,h in rec['before'].items()),'inputs')
    sp.run(['patch','--batch','--fuzz=0','-p1','-d',work,'-i',patch],check=True)
    check(all(sha(work/n)==h for n,h in rec['after'].items()),'patched sources')
    tests=test(work)
    sp.run(['bash',here/'build_kernel.sh',work,dst/'out',dst/'board/config'],check=True)
    image=dst/'out/arch/arm/boot/zImage'
    check(sha(image)==(dst.parent/'zImage.sha256').read_text().split()[0],'image mismatch')
    record={'mock':tests,'kernel':sha(image),'bytes':image.stat().st_size,'source':sha(src),
        'config':sha(dst/'out/.config'),'patch':rec['patch'],'identical':True}
    (dst/'replay.json').write_text(json.dumps(record,indent=2,sort_keys=True)+'\n')
    print('PASS archive rebuild matches primary build',flush=True)
if __name__=='__main__':build(*[Path(p).resolve() for p in sys.argv[1:]])
