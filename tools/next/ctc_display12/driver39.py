# SPDX-License-Identifier: Apache-2.0
"""Integrate the Rev11 HAL1 port with a matched ARM framework + ART extension."""
import hashlib,io,json,os,re,shutil,subprocess as sp,sys,zipfile
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(here.parents[1]),str(here.parent/'media_lab')]
from driver36 import V,RC,TAB,BP,require,sub,filehash,Ext4,mdp,sha
import opus_only
PARENT='ed92b3426bea4ae08a7c1e7e737fe966a0520edd9990fd83ea2f9a7343ec2d12'
MANIFEST='940ea8e86e953f42930cc476456feb8814e0e751452b4a9695fc1714d07be167'
UI='/system/system_ext/priv-app/SystemUI/SystemUI.apk'
OLD_UI='47c56dc00e412be3ac9a63e6e931a8413104d8b9e6d4ccb31cc82a6a3e1d8433'
NEW_UI='2e87378a50f4308c54ea93ed3034002f18e10c2697689827575702b10b316555'

BOOTJARS=('framework','framework-graphics','ext','telephony-common','voip-common','ims-common','core-icu4j')
ART=('core-oj','core-libart','okhttp','bouncycastle','apache-xml')
NATIVE=['lib/libmediaplayerservice.so','bin/mediaserver','bin/cameraserver','lib/libcamera_client.so',
        'lib/libcameraservice.so','lib/libandroid_runtime.so','lib/libstagefright.so',
        'vendor/lib/hw/android.hardware.bluetooth@1.0-impl.so','vendor/lib/hw/hwcomposer.msm8916.so']
def entries():
    rows=NATIVE+['framework/framework.jar']
    for name in BOOTJARS:
        rows+=['framework/arm/boot-'+name+'.art','framework/arm/boot-'+name+'.oat','framework/boot-'+name+'.vdex']
    return rows

def check_art(g,out):
    soong=out/'soong/fortunaltectc'
    image=soong/'dex_artjars/android/apex/art_boot_images/javalib/arm'
    d={}
    for name in ART:
        stem='boot'+('-'+name if name!='core-oj' else '')
        for ext in ('.art','.oat','.vdex'):
            y=stem+ext
            b=g.read('/system/apex/com.android.art/javalib/arm/'+y)
            require(b==(image/y).read_bytes(),y+' base ART changed')
            d[y]=sha(b)
    for group,jars in [('art',ART),('boot',BOOTJARS)]:
        for n in jars:
            j=n+'.jar'
            x=(soong/('dex_'+group+'jars_input')/j).read_bytes()
            if n=='framework':
                src=out/'target/product/fortunaltectc/system/framework/framework.jar'
                require(x==src.read_bytes(),'matching precompiled framework')
                with zipfile.ZipFile(io.BytesIO(x)) as z:
                    dex=[z.read(i) for i in z.namelist() if i.endswith('.dex')]
                require(all(any(s in a for a in dex) for s in (
                       b'Landroid/hardware/camera2/legacy/LegacyCameraDevice;',
                       b'Landroid/hardware/camera2/legacy/CameraDeviceUserShim;',
                       b'connectLegacy')), 'legacy camera shim missing')
                d[j]=sha(x)
                continue
            if n=='core-icu4j':
                prefix='/system/apex/com.android.i18n/javalib/'
            elif group=='art':
                prefix='/system/apex/com.android.art/javalib/'
            else:
                prefix='/system/framework/'
            require(x==g.read(prefix+j),'dependency jar mismatch '+j)
            d[j]=sha(x)
    return d
def plan(g,out,apk):
    path=here/'hal1-19.1-binaries.json'
    require(filehash(path)==MANIFEST,'matching binary manifest')
    require(filehash(Path(opus_only.__file__))=='5736ed3d54e9c54bebded0e3f6f2def82dc2e3c587523aed3e9de994c565605a','Opus recipe')
    expect=json.loads(path.read_bytes())
    require(set(expect)==set(entries()),'complete file list')
    root=out/'target/product/fortunaltectc/system'
    art=check_art(g,out)
    updates={}
    for name in entries():
        p=root/name
        require(p.resolve()==p and p.is_file() and filehash(p)==expect[name],'reference artifact '+name)
        rel='/system/'+name
        if name.endswith('.so') or name.startswith('bin/'):
            require(p.read_bytes()[:5]==b'\x7fELF\x01' and p.read_bytes()[18:20]==b'\x28\x00','32-bit Arm ELF '+name)
        if p.read_bytes()!=g.read(rel):updates[rel]=p.read_bytes()
    require(len(updates)==19 and g.exists('/system/lib/android.hardware.camera.device@1.0.so'),'port inventory '+str(len(updates)))
    require(filehash(apk)==NEW_UI and sha(g.read(UI))==OLD_UI,'SystemUI')
    updates[UI]=apk.read_bytes()
    bp=sub(g.read(BP).decode(),'ro.ctc.channel=12L-C3.8\n','ro.ctc.channel=12L-C3.9\n')
    bp=sub(bp,'debug.stagefright.ccodec=0\n','debug.stagefright.ccodec=4\n')
    require('debug.stagefright.omx_default_rank=0\n' in bp and 'debug.stagefright.omx_default_rank.sw-audio=1\n' in bp,'legacy codec ranks')
    updates[BP]=bp.encode()
    rc=g.read(RC)
    require(b'vendor.display.ctc.' not in rc,'fresh init actions')
    # Use the vendor display property type. No access to private init status
    # properties. Boot in the same GPU composition mode as the known build.
    updates[RC]=rc.rstrip()+b'\n\non property:sys.boot_completed=1\n    setprop vendor.display.ctc.booted 1\n'
    return updates,art
def make(parent,out,apk,dest):
    require(os.getuid()!=0 and not dest.exists() and not dest.is_symlink() and filehash(parent)==PARENT,'offline C3.8 only')
    original=Ext4(parent)
    updates,art=plan(original,out,apk)
    dest.mkdir(mode=0o700)
    dst=dest/'system.img'
    with parent.open('rb') as a,dst.open('xb') as b:shutil.copyfileobj(a,b,2**20)
    fs=Ext4(dst,False)
    for p,b in updates.items():
        fs.replace(p,b)
        require(fs.meta(p)==original.meta(p),'preserved file ownership and type')
    opus_only.install(fs,32,dest)
    require(len(fs.edits)==len(updates)+1 and all(fs.read(p)==b for p,b in updates.items()),'install readback')
    for p in (mdp.POLICY,mdp.FC,V+'selinux/vendor_sepolicy.cil',V+'selinux/vendor_seapp_contexts',
              '/system/etc/selinux/plat_sepolicy.cil',TAB,'/system/apex/com.android.adbd/bin/adbd',
              '/system/vendor/bin/rmt_storage','/system/vendor/bin/hci_qcomm_init'):
        require(fs.read(p)==original.read(p),p+' conserved')
    sp.run(['e2fsck','-fn',dst],check=True,stdout=sp.DEVNULL)
    free=int(re.search(rb'Free blocks:\s+(\d+)',fs.cmd('stats'))[1])*4096
    require(free>160*2**20,'reserved space')
    r=dict(parent=PARENT,system=filehash(dst),edits=fs.edits,boot_compatibility=art,binary_manifest=MANIFEST,
           channel='12L-C3.9',free_bytes=free,size_bytes=dst.stat().st_size)
    (dest/'driver39.json').write_text(json.dumps(r,sort_keys=True,indent=2)+'\n')
    print('OK',r['channel'],r['system'],free,flush=True)
if __name__=='__main__':make(*[Path(v).absolute() for v in sys.argv[1:]])
