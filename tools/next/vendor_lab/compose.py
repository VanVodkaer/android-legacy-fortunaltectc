"""Reproduce a 1,400 MiB CTC Android lab image from verified, read-only reference files."""
from pathlib import Path
import sys,os,re,subprocess as sp,collections,hashlib,json,tempfile,shutil
from vendor_lab.compare import PHONE,DUAL,LINK,read,dump,digest,check
from vendor_lab.tree import inventory
from raw_ext4 import Ext4
from make_android_lab import diff_blocks
from run_android_lab import materialize
eleven='/system/product/priv-app/Eleven/Eleven.apk'
ril=['/system/vendor/lib/libril.so','/system/vendor/lib/librilutils.so']
modules=['hw/camera.msm8916.so','hw/camera.vendor.msm8916.so','hw/sensors.msm8916.so','hw/sensors.vendor.msm8916.so',
         'hw/nfc_nci.msm8916.so','hw/gralloc.msm8916.so','hw/hwcomposer.msm8916.so','hw/audio.primary.msm8916.so',
         'libsec-ril.so','libsec-ril-dsds.so','libmmjpeg_interface.so','libqomx_jpegenc.so']
adreno=['libEGL_adreno.so','libGLESv1_CM_adreno.so','libGLESv2_adreno.so','libESXEGL_adreno.so',
        'eglSubDriverAndroid.so','libRBEGL_adreno.so','eglsubAndroid.so']
programs=['mm-qcamera-daemon','wcnss_service','hw/android.hardware.wifi@1.0-service',
          'hw/android.hardware.camera.provider@2.4-service','hw/android.hardware.graphics.composer@2.1-service',
          'hw/android.hardware.audio.service','qmuxd','hw/rild']
roots=['/system/vendor/lib/'+s for s in modules]+['/system/vendor/lib/egl/'+s for s in adreno]+[
       '/system/vendor/bin/'+s for s in programs]
def destination(p):
    # The eight programs are dependency samples only. Keep every active service in place.
    if p.startswith('/system/vendor/bin/'):return '/system/vendor/lib/ctc32-'+p.rsplit('/',1)[1]+'.elf'
    if p.startswith('/system/system_ext/lib/'):return '/system/lib/'+p.rsplit('/',1)[1]
    return p
def template(p):
    if p.startswith('/system/lib/'):return '/system/lib/libbase.so'
    if p.startswith('/system/vendor/lib/egl/'):return '/system/vendor/lib/egl/libGLESv2_swiftshader.so'
    check(p.startswith('/system/vendor/lib/'),p)
    return '/system/vendor/lib/libril.so'
def source_list(comparison):
    profile=read(comparison)
    check(not profile['review'] and profile['roots']==135 and len(profile['shims'])==7,'source results')
    files=sorted(set(i for p in roots for i in profile['rows'][p]['closure'] if profile['sources'][i]['origin']=='board'))
    check(len(files)==100 and len(set(destination(p) for p in files))==100 and
          sum(profile['sources'][p]['size'] for p in files)==19350696,'source count')
    check(len(set(profile['extra']).intersection(files))==18,'support count')
    return {p:profile['sources'][p] for p in files+[LINK]}
def free(im):
    b=im.cmd('stats').decode()
    check(re.search(r'Block size:\s+4096',b) and 'shared_blocks' in b,'format')
    return int(re.search(r'Free blocks:\s+(\d+)',b)[1])
def check_inventory(index,post,base,disk,wanted):
    a=set(index);b=set(post)
    check(a-b=={eleven},'unexpected removal')
    check(b-a==wanted-a,'unexpected additions')
    changed=set()
    for p in sorted(a&b):
        i=index[p];j=post[p]
        if i==j:continue
        if i['mode'].startswith('04') and all(i[t]==j[t] for t in ('mode','uid','gid','ino')):continue
        changed.add(p)
    check(changed==wanted & a,('unexpected rewrites',sorted(changed)))
    # Physical block offsets may be reused by the new files. Compare every other file hash.
    stable={p:i['sha256'] for p,i in index.items() if 'sha256' in i and p not in wanted and p!=eleven}
    check(all(post[p]['sha256']==h for p,h in stable.items()),'untouched file mismatch')
    total=hashlib.sha256(json.dumps(stable,sort_keys=True).encode()).hexdigest()
    vital=['/system/product/app/webview/webview.apk','/system/product/app/Fcitx5/Fcitx5.apk',
      '/system/product/app/LatinIME/LatinIME.apk','/system/product/app/Etar/Etar.apk',
      '/system/fonts/NotoSerifCJK-Regular.ttc','/system/fonts/NotoSansCJK-Regular.ttc',
      '/system/apex/com.android.runtime/bin/linker64','/system/bin/init',
      '/system/vendor/etc/selinux/precompiled_sepolicy','/system/vendor/etc/selinux/vendor_file_contexts',
      '/system/vendor/lib/hw/gralloc.default.so','/system/vendor/lib64/hw/gralloc.default.so',
      '/system/vendor/bin/hw/android.hardware.audio.service','/system/vendor/bin/hw/android.hardware.graphics.composer@2.1-service']
    for p in vital:
        check(p in stable and stable[p]==hashlib.sha256(base.read(p)).hexdigest()==hashlib.sha256(disk.read(p)).hexdigest(),p)
    return dict(files=len(stable),identity=total,selected={k:stable[k] for k in vital},modified=sorted(changed))
def compose(board,dual,comparison,out,replace_ril=False):
    check(os.getuid()!=0 and not out.exists() and not out.is_symlink(),'fresh Linux lab only')
    check(digest(board)==PHONE and digest(dual)==DUAL,'input products')
    factors=source_list(comparison)
    active={p:destination(p) for p in factors if replace_ril or p not in ril}
    print('Selected',len(active),'files including the ARM32 linker. Normal RIL libraries preserved:',not replace_ril,flush=True)
    index,info=inventory(dual,{eleven,LINK,*ril})
    change={eleven,LINK}|(set(ril) if replace_ril else set())
    check(set(info['selected_shared'])=={eleven,LINK,*ril} and all(info['selected_shared'][f]==0 for f in change),'shared data block')
    check(set(active.values())&set(index)==change-{eleven},'unexpected file collision')
    out.mkdir()
    img=out/'system.ext4'
    sp.run(['cp','--sparse=always','--reflink=auto',dual,img],check=True)
    check(digest(img)==DUAL and img.stat().st_nlink==1,'independent copy')
    d=Ext4(img,readonly=False)
    b=Ext4(board)
    start=free(d)
    restore=d.read(eleven)
    check(len(restore)==6760962 and hashlib.sha256(restore).hexdigest()==index[eleven]['sha256'],'music app')
    # Keep the source APK intact in the baseline, preserving all providers and both keyboards.
    d.remove(eleven)
    for old,dest in active.items():
        data=b.read(old)
        check(data[:6]==b'\x7fELF\x01\x01' and data[18:20]==b'\x28\x00' and hashlib.sha256(data).hexdigest()==factors[old]['sha256'],old)
        f=None if dest in index else template(dest)
        d.replace(dest,data,template=f)
        mode,uid,gid,ctx=d.meta(dest)
        check(mode==('100755' if old==LINK else '100644') and uid=='0','metadata')
        if old.startswith('/system/vendor/bin/'):check(ctx==b'u:object_r:vendor_file:s0\x00','passive sample')
    sp.run(['e2fsck','-fn',img],check=True)
    after,post=inventory(img,set(active.values()))
    for old,dest in active.items():
        check(after[dest]['sha256']==factors[old]['sha256'] and post['selected_shared'][dest]==0,old)
    same=check_inventory(index,after,Ext4(dual),d,set(active.values()))
    finish=free(d)
    check(finish>256,'space reserve')
    patch=out/'integrated.delta'
    count=diff_blocks(dual,img,patch)
    result=digest(img)
    with tempfile.TemporaryDirectory(dir=out) as t:
        file=materialize(dual,patch,Path(t)/'system.ext4',result)
        sp.run(['cmp','-s',img,file],check=True)
    proof=dict(board=PHONE,source=DUAL,system=result,patch=digest(patch),blocks=count,before=info,after=post,baseline_free=start,
           final_free=finish,entries=roots,origins=active,edits=d.edits,unchanged=same,board_ril=replace_ril)
    dump(out/'composite.json',proof)
    print('Reconstructed',result,'blocks',count,'free KiB',finish*4,'unchanged',same['files'])
if __name__=='__main__':compose(*map(Path,sys.argv[1:5]),'--board-ril' in sys.argv[5:])

