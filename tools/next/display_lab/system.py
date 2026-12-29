"""Build a display-only delta from the immutable, virtual ARM64 R2 release."""
from pathlib import Path
import sys,hashlib,json,shutil,subprocess as sp
from raw_ext4 import Ext4
from props import dev,builds,sha,check,makeid,version
from make_android_lab import diff_blocks
def build(src,props,out):
    root=Path(__file__).resolve().parent
    check(sha(src/'guest.json')=='b80f536c1d2f7bc6de3e974f90c004327dfba6859065bd0f12b9e13c3b27a554','ARM64 R2')
    check(not out.exists() and not out.is_symlink(),'new output only')
    rec=json.loads((src/'guest.json').read_bytes())
    changes=json.loads((props/'rebuilt.json').read_bytes())
    check(rec['source']=='a53' and rec['arch']=='arm64' and changes['fingerprint']==makeid and changes['profile']==version,'product')
    out.mkdir()
    demo=out/'demo';demo.mkdir()
    system=demo/'system.ext4'
    for name in ['Weichi64.apk','TestInput.apk','first.gz','system.ext4']:
        check(sha(src/name)==rec['sha256'][name],name)
        sp.run(['cp','--reflink=auto','--sparse=always',src/name,demo/name],check=True)
        check(sha(demo/name)==rec['sha256'][name],name)
    disk=Ext4(system,readonly=False)
    # The QEMU 8.2 Virtio Tablet provides BTN_TOUCH as well as BTN_LEFT.
    # Its absolute coordinates refer directly to the one virtual display.
    idc='/system/usr/idc/Vendor_0627_Product_0003.idc'
    data=b'device.internal = 1\ntouch.deviceType = touchScreen\ntouch.orientationAware = 1\n'
    disk.replace(idc,data,'/system/usr/idc/Vendor_0957_Product_0001.idc')
    check(disk.read(idc)==data,'Virtio Tablet idc')
    for n in builds:
        b=(props/dev/'system'/n).read_bytes()
        h=changes['files'][n]
        p='/system/'+n
        check(hashlib.sha256(disk.read(p)).hexdigest()==h['source'] and hashlib.sha256(b).hexdigest()==h['output'],n)
        disk.replace(p,b)
        check(disk.read(p)==b,n)
    post='/system/etc/ctc-postboot.sh'
    b=disk.read(post)
    key=b'if [ -f /data/local/tmp/ctc-lab-apps/UiCycle ]; then'
    check(b.count(key)==1 and b'ctcvirt' in b and b'CTCLAB' in b,post)
    code=b.replace(key,(root/'desktop.sh').read_bytes()+b'\n'+key)
    sp.run(['bash','-n'],input=code,check=True)
    disk.replace(post,code)
    check(disk.read(post)==code,'guest postboot')
    sp.run(['e2fsck','-fn',system],check=True,stdout=sp.DEVNULL)
    guest=dict(arch='arm64',sdk=32,source='a53',ime=rec['ime'],source_system=rec['guest_system'],guest_system=sha(system),sha256={p.name:sha(p) for p in sorted(demo.iterdir())})
    (demo/'guest.json').write_text(json.dumps(guest,indent=2,sort_keys=True)+'\n')
    n=diff_blocks(src/'system.ext4',system,out/'desktop.delta')
    (out/'manifest.json').write_text(json.dumps(dict(edits=disk.edits,source=rec['guest_system'],sha256=sha(system),delta=sha(out/'desktop.delta'),blocks=n),indent=2,sort_keys=True)+'\n')
    print(sha(demo/'guest.json'),guest['guest_system'],n,'blocks')
if __name__=='__main__':build(*map(Path,sys.argv[1:]))
