"""Rebuild a separate 12L lab artifact and verify the original device tree. No device writes."""
from pathlib import Path
import sys,json,subprocess as sp
from bootimage import read_image,sha256,pad,android_id,require,BOOT,HDR,FOOT
from verify12 import bootcheck
def image(ref,new,target):
    require(not target.exists() and not target.is_symlink(),'new output directory')
    orig=ref.read_bytes()
    require(sha256(orig)=='bbef3bf53eb882b5fa6ed1b54fb342cdd0024241baf62a1ace410e466d6a362a','12L board reference')
    bootcheck(ref)
    h,sections,cmd,tail=read_image(orig)
    data=new.read_bytes()
    require(sha256(data)=='5651f62911d87e62971dfb5b3713e55c78005038a3c9d7831af0c7d690afdeed' and tail==FOOT,'12L HW1 kernel')
    sections[0]=data
    header=list(h)
    header[1]=len(data)
    header[13]=android_id(sections)+h[13][20:]
    img=HDR.pack(*header)+orig[HDR.size:2048]+b''.join(pad(p) for p in sections)+tail
    require(len(img)<BOOT and img.startswith(b'ANDROID!'),'layout')
    a,segs,command,footer=read_image(img)
    require(command==cmd and tail==footer and list(a)==header and sections==segs,'header or payload drift')
    target.mkdir()
    f=target/'boot.img'
    f.write_bytes(img)
    report=bootcheck(f,hw1_r2=True)
    report.update({'source':sha256(orig),'changed_header_indexes':[i for i in range(len(a)) if a[i]!=h[i]],'lab_only':True})
    require(report['changed_header_indexes']==[1,13],'unexpected header changes')
    (target/'boot.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    print(sha256(img),len(img),len(data))
if __name__=='__main__':image(*(Path(x) for x in sys.argv[1:]))
