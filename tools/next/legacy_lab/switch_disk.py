"""Build tiny checked overlays for the two activity-switch experiments. No images are mounted."""
from pathlib import Path
import hashlib,sys,re,shutil,os,subprocess as sp,tempfile
from raw_ext4 import Ext4
from make_android_lab import diff_blocks
from vendor_lab.proof import read,sha,dump,check
from legacy_lab.checks import ion_system,cache_system,system,boot
from vendor_lab.compose import free
area=Path(os.environ['LAB'])/'abi-dual/older'
path='/system/etc/ctc-postboot.sh'
def trial(parent,expected,out,script):
    disk=area/parent/'system.ext4'
    check(sha(disk)==expected and read(area/parent/'trial.json')['system']==expected,parent)
    check(sha(area/parent/'first.gz')==boot,'ramdisk')
    orig=Ext4(disk).read(path).decode()
    check(hashlib.sha256(orig.encode()).hexdigest()=='2d08ae9fe9fbd84b0ce4d0f695cd68a5fb1f5c3672af37822d2809da6ed4dc63','before')
    patch=out/'switch.delta'
    out.mkdir()
    (out/'ctc-postboot.sh').write_text(script)
    # This is a single full image while producing the overlay. It stays in temp RAM.
    with tempfile.TemporaryDirectory(dir='/dev/shm') as t:
        p=Path(t)/'system.ext4'
        shutil.copyfile(disk,p)
        check(p.resolve()==p and p.stat().st_nlink==1 and sha(p)==expected,'copy')
        e=Ext4(p,readonly=False)
        e.replace(path,script.encode())
        check(Ext4(p).read(path)==script.encode(),'readback')
        sp.run(['e2fsck','-fn',p],check=True,stdout=sp.DEVNULL)
        n=diff_blocks(disk,p,patch)
        h=sha(p)
        check(sha(disk)==expected and n<40,'unchanged source')
        dump(out/'switch.json',dict(parent=system,direct_parent=expected,system=h,init=boot,patch=sha(patch),blocks=n,edits=e.edits,
                                         free_kib=4*free(e),test_script=sha(out/'ctc-postboot.sh')))
    print(parent,h,n)
def run(name):
    check(os.getuid()!=0 and Path.cwd()==area and re.fullmatch('switch[0-9]{2}',name),'directory')
    check(shutil.disk_usage('/dev/shm').free>=1650*1024**2,'temporary space')
    base=area/name
    check(base.resolve()==base and not base.exists(),'new only')
    base.mkdir()
    m=Ext4(area/'trial08/system.ext4').read(path).decode()
    check(hashlib.sha256(m.encode()).hexdigest()=='2e58c4affa2faed00280480f07e8ff2a91345912add8807ebb4c51f9d4d4539d','media setup')
    anchor='ap=/data/local/tmp/ctc-lab-apps\n'
    script=m[:m.index('echo CTC_LAB_CODEC_PROBE')]+m[m.index('# The virtual CPU can take minutes'):m.index(anchor)+len(anchor)]
    script+=(Path(__file__).resolve().parent/'switch_test.sh').read_text()
    sp.run(['bash','-n'],input=script.encode(),check=True)
    check('CTC_LAB_SWITCH_BEGIN' in script and 'CTCLAB' in script and 'ctcvirt' in script,'guard')
    trial('trial07',ion_system,base/'regular',script)
    trial('trial09',cache_system,base/'light',script)
if __name__=='__main__':run(*sys.argv[1:])

