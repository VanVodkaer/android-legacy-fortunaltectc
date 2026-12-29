"""Regenerate both R2 systems and the board image from a verified R1 directory. Linux only."""
from pathlib import Path
import hashlib,os,sys,subprocess as sp,json,tempfile
def check(test,msg):
    if not test:raise RuntimeError(msg)
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    if len(sys.argv)!=3:sys.exit('python3 -IB replay_r2_images.py R1_directory output_directory')
    here=Path(__file__).resolve().parent
    old,out=map(lambda s:Path(s).resolve(),sys.argv[1:])
    check(not out.exists() and not out.is_symlink() and os.name=='posix','new Linux output only')
    src=old/'demo'
    base=here/'demo'
    for p,h in {
       src/'system.ext4':'cc02a9b62384def9dc9ef01d1fed1d0bb87cf74367f8d8df65a9354aea1425fc',
       src/'virtual.delta':'97663dcb6fe2add9411b31b38d1e88c8540bd4616c06475d4cf5bdc8329f5388',
       old/'board/boot.img':'bbef3bf53eb882b5fa6ed1b54fb342cdd0024241baf62a1ace410e466d6a362a'
       }.items():check(not p.is_symlink() and p.is_file() and digest(p)==h,p)
    sys.path.insert(0,str(here/'tools'))
    os.environ.update(LAB=str(here),WORK=str(here))
    from run_android_lab import materialize
    from r2_system import build
    from r2_boot import image
    from r2_guest32 import adapt,launcher
    from raw_ext4 import Ext4
    from make_android_lab import diff_blocks
    out.mkdir()
    ref=json.loads((base/'guest.json').read_bytes())
    result={}
    def compare(actual,expected):
        code=digest(actual)
        check(code==digest(expected),(actual,code))
        result[str(actual.relative_to(out))]=code
    image(old/'board/boot.img',here/'kernel-r2/board-fixed/zImage',out/'board')
    compare(out/'board/boot.img',here/'board/boot.img')
    build(src/'system.ext4',out/'system',here/'Fcitx5')
    compare(out/'system/system.ext4',base/'system.ext4')
    with tempfile.TemporaryDirectory(dir=out,prefix='ctc-lab-') as tmp:
        seed=materialize(src/'system.ext4',src/'virtual.delta',Path(tmp)/'reference.ext4','8fd2e811da8167e5c7d96002789308fcc78d80c58be42d5c697ed764a3270d54')
        build(seed,out/'emulator',here/'Fcitx5')
    f=out/'emulator/system.ext4'
    check(digest(f)==json.loads((here/'verification/emulator.json').read_bytes())['sha256'],'guest system intermediate')
    changes=adapt(here/'tools/a53_root',digest(base/'WeichiARMv7.apk'),digest(base/'TestInput.apk'))
    im=Ext4(f,readonly=False)
    for n,s in changes.items():
        check(s.encode()==(here/'scripts'/n).read_bytes(),n)
        p='/system/etc/'+n
        im.replace(p,s.encode(),None if n=='ctc-postboot.sh' else '/system/etc/ctc-postboot.sh')
        check(im.read(p)==s.encode(),n)
    check(launcher().encode()==(base/'run_android_lab.py').read_bytes(),'launcher')
    sp.run(['e2fsck','-fn',f],check=True,stdout=sp.DEVNULL)
    result['emulator/system.ext4']=digest(f)
    check(result['emulator/system.ext4']==ref['guest_system'],'test-only guest mismatch')
    diff_blocks(out/'system/system.ext4',f,out/'virtual.delta')
    compare(out/'virtual.delta',base/'virtual.delta')
    (out/'result.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print('PASS R2 publication images, guest overlay and scripts independently rebuilt.')
if __name__=='__main__':main()
