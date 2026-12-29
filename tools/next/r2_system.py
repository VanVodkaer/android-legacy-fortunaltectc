#!/usr/bin/env python3
"""Android 12L armv7 R2. Only reads two known lab images, always creates new output files."""
from pathlib import Path
import hashlib,shutil,subprocess as sp,sys,json,os
from raw_ext4 import Ext4
from bootimage import require
from fcitx import add_keyboard,verify_ime
from slim11 import allocation,blank,apkpaths
known=('cc02a9b62384def9dc9ef01d1fed1d0bb87cf74367f8d8df65a9354aea1425fc','8fd2e811da8167e5c7d96002789308fcc78d80c58be42d5c697ed764a3270d54')
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(f,o):
    f.write_text(json.dumps(o,indent=2,sort_keys=True,ensure_ascii=False)+'\n',encoding='utf8')
def build(before,output,inputs):
    require(not before.is_symlink() and before.is_file() and before.stat().st_size==1468006400,'regular input only')
    first=sha(before)
    require(first in known and not output.exists() and not output.is_symlink(),str(before))
    source=Ext4(before)
    guest=first==known[1]
    require(guest==source.exists('/system/etc/ctc-postboot.sh'),'wrong image kind')
    titles=apkpaths(source)
    require(all(n in titles for n in ('TeleService','Dialer','Gallery2','Telecom','TelephonyProvider','Bluetooth','webview','LatinIME','Camera2','ThemePicker','LiveWallpapersPicker')),'unexpected packages')
    require(not any(n in titles for n in ('Fcitx5','Snap','CameraGo','FMRadio','Traceur')),'pre-existing package')
    def fingerprint(ext,pkgs):
        return {k:hashlib.sha256(ext.read(v)).hexdigest() for k,v in sorted(pkgs.items())}
    kept=fingerprint(source,titles)
    sz,unused,_=allocation(before)
    output.mkdir()
    target=output/'system.ext4'
    with before.open('rb') as s,target.open('xb') as f:shutil.copyfileobj(s,f,1024*1024)
    require(sha(target)==first,'copy')
    image=Ext4(target,readonly=False)
    edits={}
    health='/system/product/etc/permissions/org.lineageos.health.xml'
    # No Lineage charging-limit HAL on this model. Android Health 2.1 is independent.
    core={
        '/system/vendor/bin/hw/android.hardware.health@2.1-service':'60671ca76ffeb2bb594c5b2fef3c54388bda17420a700d13beebe5536cd8b41b',
        '/system/vendor/etc/vintf/manifest/android.hardware.health@2.1.xml':'d79a8058bf0dd9d4cf7bf65f6ef2f47c3fd9452e641ebc746465d619aabb509c',
        titles['InProcessNetworkStack']:'68bbd676499acf32e1b4c9b6ad2f238f8be155ffbdf44b4c188c32af5375a4e4',
        titles['PlatformNetworkPermissionConfig']:'99102a9bedcb1c6b6847a2bde931983f9ffcdc512efba5a8f91556f34e001ae5',
    }
    for location,expected in core.items():require(hashlib.sha256(image.read(location)).hexdigest()==expected,location)
    require(hashlib.sha256(image.read(health)).hexdigest()=='66d63bc3b3879f678e4bf3052d0ddbf7d4c8fbde9598b358c7d00546474e92e8',health)
    require(kept['NetworkPermissionConfig']=='cead138aa205e54a712568f6ade796a3485e188d8a36acce219d34901ef368d4','redundant network package')
    image.remove(health)
    # InProcessNetworkStack requires PlatformNetworkPermissionConfig. The other
    # variant has the same package name and is skipped by PackageManager.
    for k in ['ThemePicker','LiveWallpapersPicker','NetworkPermissionConfig']:
        name=titles[k]
        d=str(Path(name).parent)
        require(set(image.ls(d))=={Path(name).name},name)
        edits[k]={'path':name,'apk_bytes':int(image.ls(d)[Path(name).name][3]),'sha256':kept.pop(k)}
        image.remove(name)
        image.modify(['rmdir '+d])
        require(not image.exists(d),d)
    sr,free,_=allocation(target)
    require(sz==sr and free>unused,'free accounting')
    ime=add_keyboard(image,'arm',inputs)
    final=blank(target)
    sp.run(['e2fsck','-fn',target],check=True,stdout=sp.DEVNULL)
    check=Ext4(target)
    require(not check.exists(health),'extension declaration')
    for location,expected in core.items():require(hashlib.sha256(check.read(location)).hexdigest()==expected,location)
    finalpkgs=apkpaths(check)
    require(set(finalpkgs)==set(kept)|{'Fcitx5'},'package count')
    verify_ime(check,ime)
    for k,v in kept.items():require(hashlib.sha256(check.read(finalpkgs[k])).hexdigest()==v,k)
    require(sha(before)==first and final>150*1024*1024,'system margin')
    result=dict(source=first,guest=guest,removed=edits,removed_feature=health,retained_services=core,unchanged=kept,final_count=len(finalpkgs),
                first_free=sz*unused,after_trim=free*sr,final_free=final,sha256=sha(target),fcitx=ime,files=image.edits)
    save(output/'image.json',result)
    print('PASS guest' if guest else 'PASS board',len(kept),'unchanged',len(finalpkgs),'in total, free',final,result['sha256'])
if __name__=='__main__':build(*(Path(t) for t in sys.argv[1:]))
