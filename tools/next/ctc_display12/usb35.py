# SPDX-License-Identifier: Apache-2.0
"""C3.3 -> C3.5 for this Rev11 board. Offline images only."""
import subprocess as sp,os,sys,json,hashlib,shutil,re,tempfile
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[2])]
from raw_ext4 import Ext4
from bootimage import require
PARENT='64e6b0206f17f58fa4724a5daa45a4dcd10a2f687d9210ce0d0f26846144f284'
ORIG='b2b737374d85e16f30f7780ed11980dedf16434037fb8ddb2d093ad4d1579928'
USB='5381dbc5891954b8d818cbaa38e086463740b836c373f1fcfde0c9e3ff74cf60'
PATCH='e7d8f14e18bbf312777686394c20351575e92fe9edc7a69a83723ef91459b87a'
sha=lambda b:hashlib.sha256(b).hexdigest()
def filehash(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def elf(b):
    with tempfile.TemporaryDirectory() as base:
        f=Path(base)/'a';f.write_bytes(b)
        x=sp.check_output(['/usr/bin/readelf','-Wd',f]).decode()
        l=sp.check_output(['/usr/bin/readelf','-Wl',f]).decode()
        return dict(deps=sorted(re.findall(r'Shared library: \[(.*?)\]',x)),flags=re.findall(r'Flags: (.+)',x),interp=re.findall(r'Requesting program interpreter: (.+)\]',l))
def change(fs,adbd):
    base='/system/apex/com.android.adbd'
    path=base+'/bin/adbd'
    props='/system/build.prop'
    original=fs.read(path)
    require(sha(original)==ORIG and sha(adbd)==USB and adbd[:6]==b'\x7fELF\x01\x01' and adbd[18:20]==b'\x28\x00','same product inputs')
    features=elf(original)
    require(features==elf(adbd) and 'libadbd_auth.so' in features['deps'] and 'NOW PIE' in features['flags'] and features['interp']==['/system/bin/linker'],'ELF compatibility')
    require(fs.meta(path)==('100755','0','2000',b'u:object_r:adbd_exec:s0\0'),'same label')
    switches=[b'persist.adb.nonblocking_ffs',b'ro.adb.nonblocking_ffs',b'sys.usb.ffs.aio_compat']
    rc=fs.read('/system/vendor/etc/init/hw/init.qcom.usb.rc')
    require(all(k in adbd and k not in original and b'setprop '+k+b' '+val+b'\n' in rc for k,val in zip(switches,[b'0',b'0',b'1'])),'board flags')
    require(b'3.10.' in adbd and b'ro.adb.secure' in adbd and b'adbd_auth' in adbd and not fs.exists('/system/etc/security/adb_keys'),'debugging requires user consent')
    p=fs.read(props)
    require(p.count(b'ro.ctc.channel=12L-C3.3\n')==1 and b'ro.adb.secure=1\n' in p and b'ro.secure=1\n' in p,'current channel and authorization')
    fs.replace(path,adbd)
    fs.replace(props,p.replace(b'ro.ctc.channel=12L-C3.3\n',b'ro.ctc.channel=12L-C3.5\n'))
    return dict(upstream='https://review.lineageos.org/c/LineageOS/android_packages_modules_adb/+/326385/3',status='abandoned upstream, local device build',patch=PATCH,**features)
def make(parent,binary,dest):
    require(os.getuid()!=0 and dest.resolve()==dest and not dest.exists() and filehash(parent)==PARENT and filehash(binary)==USB,'new offline output')
    dest.mkdir(mode=0o700)
    dst=dest/'system.img'
    with parent.open('rb') as a,dst.open('xb') as b:shutil.copyfileobj(a,b,2**20)
    fs=Ext4(dst,False)
    desc=change(fs,binary.read_bytes())
    old=Ext4(parent)
    for k in ('/system/vendor/etc/selinux/precompiled_sepolicy','/system/apex/com.android.adbd/apex_manifest.pb','/system/apex/com.android.adbd/etc/init.rc','/system/etc/selinux/plat_sepolicy.cil','/system/vendor/etc/init/hw/init.qcom.usb.rc'):
        require(old.read(k)==fs.read(k),k+' unchanged')
    require(len(fs.edits)==2,'exact patch')
    sp.run(['e2fsck','-fn',dst],check=True,stdout=sp.DEVNULL)
    out=dict(parent=PARENT,system=filehash(dst),edits=fs.edits,usb=desc,channel='12L-C3.5',size_bytes=dst.stat().st_size)
    (dest/'usb.json').write_text(json.dumps(out,sort_keys=True,indent=2)+'\n')
    print('OK',out['channel'],out['system'],flush=True)
if __name__=='__main__':make(*[Path(n).absolute() for n in sys.argv[1:]])
