"""Package a completed ARM32 CTC test, retaining the experimental/phone boundary."""
from pathlib import Path
from stage_r2 import check,cp,root,here,sha,read,save,allowed,sp,sys,os,shutil
import re,tarfile
from make_verify_r2 import make
from stage_r2 import source
archive='SM-G5309W-Rev11-Android12L-ARM32-R2-lab.tar.gz'
def inventory(d,manifest):
    names=[]
    for f in sorted(d.rglob('*')):
        allowed(f)
        if f.is_dir() or f==d/manifest:continue
        name=f.relative_to(d).as_posix()
        check(f.is_file() and not re.search(r'[\r\n\t\\:]',name) and name not in names,name)
        if f.suffix.lower() in ['.log','.txt','.xml','.json','.py','.sh','.md','.patch','.diff','.mk','.bp','.java','.c','.h','.cfg','.prop']:
            check(not re.search(rb'/home/[^/ ]+|Users[\\/][^\\/ ]+|(?:serial(?:no)?[=: ]+[a-z0-9_-]{6,})|BEGIN (?:RSA )?PRIVATE KEY|-----BEGIN OPENSSH',f.read_bytes(),flags=re.I),f)
        names.append(name)
    (d/manifest).write_text(''.join(sha(d/n)+'  '+n+'\n' for n in names),encoding='utf8')
    return sorted(names+[manifest])
def stage(d,r,guest):
    check(d.parent==root and r.parent==root and d.is_dir() and r.is_dir(),d)
    vr=d/'verification'
    if not (vr/'replayed.json').exists():cp(r/'result.json',vr/'replayed.json')
    check(sha(r/'result.json')==sha(vr/'replayed.json'),r)
    make(source/'offline_check12.py',d/'verify_r2.py')
    (d/'README.md').write_bytes((here/'r2_readme.md').read_bytes())
    live=guest/'run01'
    check((live/'checked.json').is_file() and sha(d/'demo/guest.json')==sha(guest/'demo/guest.json'),'completed guest fixture')
    ck=read(live/'checked.json')
    check(ck['fcitx']['pinyin'] and ck['weichi32']['cases']==2 and ck['system']==read(d/'demo/guest.json')['guest_system'],'IME / calc')
    check(sha(live/'console.log')==ck['serial_sha256'],'Console')
    check(ck['properties']['ro.zygote']=='zygote32','ARM32')
    run=vr/'run'
    for f in sorted(live.iterdir()):
        if f.name=='checked.json' or f.name=='console.log' or f.suffix in ['.txt','.xml','.png','.sha256']:
            check(f.is_file(),f)
            if not (run/f.name).exists():cp(f,run/f.name)
            check(sha(f)==sha(run/f.name),f)
    check(len(list(run.iterdir()))==len(list(live.iterdir())),'run entries')
    return inventory(d,'SHA256SUMS')
def compress(d,dest,files):
    dest.mkdir()
    arc=dest/archive
    batch=b'\0'.join(n.encode() for n in files)+b'\0'
    with arc.open('xb') as output:
        tar=sp.Popen(['tar','--sort=name','--format=gnu','--mtime=@0','--owner=0','--group=0','--numeric-owner','--mode=u=rw,go=r','--no-recursion','--null','-T','-','-cf','-'],stdin=sp.PIPE,stdout=sp.PIPE,cwd=d)
        gzip=sp.Popen(['gzip','-n','-2'],stdin=tar.stdout,stdout=output)
        tar.stdout.close()
        tar.stdin.write(batch)
        tar.stdin.close()
        check(gzip.wait()==0 and tar.wait()==0,'tar/gzip')
    return arc
def prepare(d,dest,arc):
    target=sha(arc)
    cp(d/'verify_r2.py',dest/'verify_r2.py')
    sp.run([sys.executable,'-IB',dest/'verify_r2.py',arc,'--sha256',target],check=True)
    choice=['abi.json','detail.json','image.json','system.json','separate-vm.json','rebuilt-board.json','replayed.json','apps.json','run/checked.json','run/identity.txt','run/ime.txt','run/weichi.txt','run/ui-cycle.txt','run/display.png','run/app32.png','run/keyboard.png','run/first.png','run/chinese.png','run/weichi.png','run/maximum.png']
    for rel in choice:cp(d/'verification'/rel,dest/'Verification'/rel)
    for rel in ['README.md','kernel-r2','board/boot.json','SHA256SUMS','demo/guest.json']:
        if rel=='kernel-r2':
            for f in sorted((d/rel).iterdir()):
                if f.is_file():cp(f,dest/'Source'/rel/f.name)
        else:cp(d/rel,dest/'Source'/rel)
    print('ARCHIVE',target,arc.stat().st_size)
def main(stage_id,replay_id,guest_id,tag):
    for s in (stage_id,replay_id,guest_id,tag):check(re.fullmatch('[0-9]{2}',s),s)
    d=root/('stage'+stage_id)
    dest=root/('publish'+tag)
    check(not dest.exists() and not dest.is_symlink(),dest)
    files=stage(d,root/('replay'+replay_id),root/('guest'+guest_id))
    print('Inventory',len(files))
    arc=compress(d,dest,files)
    prepare(d,dest,arc)
if __name__=='__main__':main(*sys.argv[1:])
