#!/usr/bin/env python3
"""Make a data-preserving, stock-size Android 11 Lite system image from R11.2.
This step works with an offline copy and does not open a block device or use adb.
"""
from pathlib import Path
import os,sys,hashlib,json,re,shutil,tempfile,subprocess as sp,zipfile
from bootimage import require,sha256,SYSTEM
from raw_ext4 import Ext4
from unpack_system import TOP,ROOT,digest
D=TOP/'build/r11lite'
base=TOP/'build/r11b/system.img'
source_sha='e833d39091162d682072b6ab40aa14533e52b2b88c1d5d74b0c68213b2dd5d76'
previous='5f577a6470e6f1f358ef7d6b00201ef08e9b4f625e4cfe072ebb8d81551bbff1'
out=D/'system.img'
remove={
    'app/GcamGo':('com.google.android.apps.cameralite','相机精简版'),
    'priv-app/FMRadio':('com.android.fmradio','FM 电台'),
    'app/Traceur':('com.android.traceur','系统跟踪应用'),
    'app/EasterEgg':('com.android.egg','安卓彩蛋'),
    'app/BasicDreams':('com.android.dreams.basic','互动屏保'),
    'product/app/PhotoTable':('com.android.dreams.phototable','照片屏保'),
    'product/app/Backgrounds':('org.lineageos.backgrounds','附加壁纸'),
    'priv-app/Updater':('org.lineageos.updater','无适配更新源的 OTA 客户端')
}
companions=['etc/permissions/privapp_whitelist_com.android.fmradio.xml',
            'etc/permissions/privapp_whitelist_org.lineageos.updater.xml',
            'etc/init/traceur.rc','bin/notify_traceur.sh']
kept='Snap TrebuchetQuickStep Settings SystemUI LineageParts LineageSetupWizard SettingsProvider KeyChain PackageInstaller DocumentsUI DownloadProvider MtpService MediaProviderLegacy Telecom TeleService Contacts ContactsProvider Dialer messaging MmsService CameraService Gallery2 LatinIME webview Jelly Eleven Recorder Seedvault Bluetooth NfcNci DeskClock EmergencyInfo ExactCalculator CalendarProvider Etar ThemePicker WallpaperCropper LiveWallpapersPicker StorageManager FusedLocation InProcessNetworkStack PlatformCaptivePortalLogin'.split()
kept.remove('CameraService') # Linked into the legacy media stack, checked below.
def apkpaths(im):
    items={}
    for sub in ('','/system_ext','/product','/vendor'):
        for folder in ('/app','/priv-app'):
            parent='/system'+sub+folder
            if not im.exists(parent):continue
            for key in im.ls(parent):
                for filename in im.ls(parent+'/'+key):
                    if filename.endswith('.apk'):
                        require(key not in items,key)
                        items[key]=parent+'/'+key+'/'+filename
    return items
def allocation(path):
    s=sp.check_output(['dumpe2fs',path],text=True,env=dict(os.environ,LC_ALL='C'),stderr=sp.DEVNULL)
    num=lambda key:int(re.search('(?m)^'+key+r':\s+(\d+)$',s)[1])
    size=num('Block size')
    count=num('Block count')
    free=num('Free blocks')
    require(size==4096 and count*size==SYSTEM,'fixed geometry')
    ranges=[]
    for key in re.findall(r'(?m)^  Free blocks: *(.*)$',s):
        if not key:continue
        for seg in key.split(', '):
            require(re.fullmatch('[0-9]+(-[0-9]+)?',seg),seg)
            parts=seg.split('-')
            start,end=int(parts[0]),int(parts[-1])+1
            require(0<start<end<=count and (not ranges or start>=ranges[-1][1]),'free ranges')
            ranges.append((start,end))
    require(sum(b-a for a,b in ranges)==free,'superblock and block bitmap disagree')
    return size,free,ranges
def blank(path):
    # Discard the *contents* of unallocated blocks on the temporary, offline
    # image. No change to the partition size or to any allocated extent.
    size,free,ranges=allocation(path)
    zero=bytes(1024*1024)
    with open(path,'r+b') as f:
        for a,b in ranges:
            f.seek(a*size)
            left=(b-a)*size
            while left:
                n=min(left,len(zero))
                f.write(zero[:n]);left-=n
        f.flush();os.fsync(f.fileno())
    with open(path,'rb') as f:
        for a,b in ranges:
            f.seek(a*size)
            left=(b-a)*size
            while left:
                n=min(left,len(zero))
                require(f.read(n)==zero[:n],'residue')
                left-=n
    return size*free
def keyfiles(i):
    paths=['/system/lib/libcameraservice.so','/system/bin/mediaserver',
           '/system/vendor/bin/hw/android.hardware.camera.provider@2.4-service',
           '/system/bin/ctc-regional.sh','/system/etc/init/ctc-regional.rc',
           '/system/vendor/bin/mm-qcamera-daemon','/system/vendor/etc/fstab.qcom',
           '/system/lib/hw/gralloc.msm8916.so','/system/vendor/lib/hw/gralloc.msm8916.so',
           '/system/vendor/lib/hw/camera.vendor.msm8916.so','/system/vendor/lib/hw/camera.msm8916.so',
           '/system/vendor/etc/selinux/precompiled_sepolicy','/system/bin/netd','/system/bin/surfaceflinger',
           '/system/bin/app_process32','/system/framework/framework.jar']
    v={n:sha256(i.read(n)) for n in paths if i.exists(n)}
    require(any('gralloc.' in p for p in v) and any('/hw/camera.' in p for p in v) and
            '/system/vendor/bin/mm-qcamera-daemon' in v and '/system/lib/libcameraservice.so' in v and
            '/system/vendor/bin/hw/android.hardware.camera.provider@2.4-service' in v and
            '/system/bin/mediaserver' in v and len(v)>=12,'HAL or core files')
    return v
def build():
    D.mkdir(parents=True,exist_ok=True)
    require(not base.is_symlink() and base.is_file() and base.stat().st_size==SYSTEM and digest(base)==source_sha,'verified R11.2 raw image only')
    require(not out.is_symlink() and not D.is_symlink(),'no symlinks')
    original=Ext4(base)
    before=apkpaths(original)
    require(set(kept)<=before.keys(),str(set(kept)-before.keys()))
    protected=keyfiles(original)
    oldfree=allocation(base)[1]*4096
    aapt=TOP/'lab/los19/out/host/linux-x86/bin/aapt2'
    if os.getenv('CTC_AAPT2'):aapt=Path(os.environ['CTC_AAPT2'])
    with tempfile.TemporaryDirectory(dir=D,prefix='image-') as td:
        temp=Path(td);tmp=temp/'system.img'
        sp.run(['cp','--sparse=always',base,tmp],check=True)
        i=Ext4(tmp,False)
        removed={}
        for prefix,(package,label) in remove.items():
            name=Path(prefix).name
            folder='/system/'+prefix
            path=folder+'/'+name+'.apk'
            require(before[name]==path,path)
            require(set(i.ls(folder))==({name+'.apk','lib'} if name=='FMRadio' else {name+'.apk'}),folder)
            apk=i.read(path)
            f=temp/'read.apk';f.write_bytes(apk)
            result=sp.check_output([aapt,'dump','badging',f],stderr=sp.DEVNULL,text=True,errors='replace')
            require(re.search("package: name='([^']+)'",result)[1]==package,path)
            removed[package]=dict(app=name,label=label,path=path,bytes=len(apk),sha256=sha256(apk))
            i.remove(path)
            if name=='FMRadio':
                link=folder+'/lib/arm/libfmjni.so'
                require(set(i.ls(folder+'/lib'))=={'arm'} and set(i.ls(folder+'/lib/arm'))=={'libfmjni.so'},'FM tree')
                require(b'Fast link dest: "/system/lib/libfmjni.so"' in i.cmd('stat '+link),'FM link')
                i.modify(['rm '+link,'rmdir '+folder+'/lib/arm','rmdir '+folder+'/lib'])
            require(not i.ls(folder),'unexpected content')
            i.modify(['rmdir '+folder])
            require(not i.exists(folder),folder)
        for n in companions:
            path='/system/'+n
            if 'whitelist' in n:
                entries=set(re.findall(r'package="([^"]+)"',i.read(path).decode()))
                require(len(entries)==1 and entries<=set(removed),path)
            else:require(b'traceur' in i.read(path).lower(),path)
            i.remove(path)
        p='/system/build.prop'
        prop=i.read(p)
        require(prop.count(b'\nro.ctc.revision=11.2\n')==1,'version')
        i.replace(p,prop.replace(b'\nro.ctc.revision=11.2\n',b'\nro.ctc.revision=11.3-Lite\n'))
        free=blank(tmp)
        sp.run(['e2fsck','-fn',tmp],check=True)
        require(tmp.stat().st_size==SYSTEM and free>oldfree,'geometry')
        new=Ext4(tmp)
        after=apkpaths(new)
        require(len(before)==len(after)+len(removed) and set(after)==set(before)-{r['app'] for r in removed.values()},'package delta')
        require(protected==keyfiles(new),'drivers or services changed')
        same={}
        for k,path in sorted(after.items()):
            require(before[k]==path and new.meta(path)==original.meta(path),path)
            same[k]=sha256(new.read(path))
            require(same[k]==sha256(original.read(path)),path)
        for tag in (b'ro.adb.secure=1\n',b'persist.sys.timezone=Asia/Shanghai\n',
                    b'ro.ctc.board=G5309W-R11-AOI1\n',b'ro.ctc.revision=11.3-Lite\n'):
            require(tag in new.read(p),'build properties')
        h=digest(tmp)
        require(not out.exists() or h==digest(out),'old Lite output is different')
        report=dict(base=source_sha,system=h,base_free=oldfree,free=free,bytes=SYSTEM,before=len(before),
                    after=len(after),removed=removed,extras=companions,apps=same,core=protected,edits=i.edits)
        if not out.exists():tmp.replace(out)
        (D/'system.json').write_text(json.dumps(report,indent=2,ensure_ascii=False,sort_keys=True)+'\n')
        print('PASS',len(before),'to',len(after),'freed',free-oldfree,'system bytes',h,flush=True)
if __name__=='__main__':build()

