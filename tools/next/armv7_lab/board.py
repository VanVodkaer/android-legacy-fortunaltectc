"""Offline ARMv7 board experiment. By default emit only a report. No flash or device commands."""
from pathlib import Path
import json,struct,sys,os
from bootimage import read_image,sha256,pad,android_id,require,BOOT,HDR,FOOT
from verify12 import bootcheck
parent='c2e98363b80c9733f807559bc3cc2d8513588cab3d20c2a10fc1e41ae2238355'
target='10a5cdc2d96e20990ffc95570b6cb06172d3ec634da3cf28b29cd17cbd384212'
def construct(ref,z):
    require(all(i.is_file() and not i.is_symlink() for i in (ref,z)),'real files only')
    orig=ref.read_bytes()
    require(sha256(orig)==parent,'R2 image')
    report=bootcheck(ref,hw1_r2=True)
    h,parts,cmd,tail=read_image(orig)
    data=z.read_bytes()
    require(sha256(data)==target and tail==FOOT and data[36:40]==b'\x18\x28\x6f\x01','R3 board kernel')
    require(report['ramdisk']=='4b3e8a31549bea0b4e04dfff8f6de333e4ccf4ed9303b0f7f2e64f5e373f3b1c','ramdisk')
    payload=[data,*parts[1:]]
    header=list(h)
    header[1]=len(data)
    header[13]=android_id(payload)+h[13][20:]
    img=HDR.pack(*header)+orig[HDR.size:2048]+b''.join(pad(p) for p in payload)+tail
    require(len(img)<BOOT and img.startswith(b'ANDROID!') and img.endswith(FOOT),'layout')
    a,segs,command,footer=read_image(img)
    require(command==cmd and tail==footer and list(a)==header and payload==segs,'header or payload drift')
    require(img[HDR.size:2048]==orig[HDR.size:2048] and segs[1:]==parts[1:],'unaltered')
    changed=[i for i in range(len(a)) if a[i]!=h[i]]
    require(changed==[1,13] and a[13][:20]==android_id(segs),'boot ID')
    # The referenced hardware is the single QCDT v2 board packed by the R2 build.
    dt=segs[3]
    require(sha256(dt)==report['qcdt'],'device tree unchanged')
    require(dt[:4]==b'QCDT','table')
    report.update(source=parent,changed_header_indexes=changed,lab_only=True,physical_test=False,
                  sha256=sha256(img),size=len(img),free=BOOT-len(img),zImage=target,header_id=a[13][:20].hex(),
                  tree_header=[hex(i) for i in struct.unpack_from('<8I',dt,4)],header_recheck=True)
    return img,report
def main(ref,z,dest,keep=False):
    require(not dest.exists() and not dest.is_symlink() and dest.resolve()==dest and os.getuid()!=0,'new output')
    data,report=construct(ref,z)
    dest.mkdir()
    (dest/'boot.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    if keep:
        path=dest/'lab-only.boot.bin'
        with path.open('xb') as tmp:tmp.write(data)
        require(sha256(path.read_bytes())==report['sha256'],'readback')
    print('PASS',report['sha256'],report['size'],report['tree_header'])
if __name__=='__main__':
    require(len(sys.argv) in (4,5) and (len(sys.argv)==4 or sys.argv[4]=='--keep-lab-bin'),'usage')
    main(*(Path(p).absolute() for p in sys.argv[1:4]),keep='--keep-lab-bin' in sys.argv)

