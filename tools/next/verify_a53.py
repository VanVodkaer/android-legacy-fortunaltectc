#!/usr/bin/env python3
"""Verify the 12L dual-architecture guest image at the file layer. No phone paths are valid."""
from pathlib import Path
import os,json,re,hashlib,sys
from verify12 import convert,run,rescheck
from raw_ext4 import Ext4
from abi12 import digest
from bootimage import require,SYSTEM
from make_android_lab import read_ramdisk
from check12_detail import webview,services
def main():
    lab=Path(os.environ['LAB'])
    area=lab/'a53-product'
    base=area/'out/target/product/ctcvirt64'
    host=area/'out/host/linux-x86/bin'
    dest=area/'system.ext4'
    board=(area/'overlay/device/ctc/ctcvirt64/BoardConfig.mk').read_text()
    partition=int(re.search(r'(?m)^BOARD_SYSTEMIMAGE_PARTITION_SIZE\s*:=\s*(\d+)',board)[1])
    require(SYSTEM<=partition<=3*1024**3,'unexpected virtual disk')
    for n in ('boot.img','recovery.img','vendor_boot.img'):
        require(not (base/n).exists(),'unexpected phone-like output '+n)
    report={'target':'lineage_ctcvirt64-userdebug','usage':'QEMU only','virtual_partition':partition,'phone_partition':SYSTEM}
    ram=base/'ramdisk.img'
    b,names=read_ramdisk(ram)
    init=names['init'].data
    require(init[:6]==b'\x7fELF\x02\x01' and init[18:20]==b'\xb7\0','AArch64 init required')
    tab=(area/'overlay/device/ctc/ctcvirt64/fstab.ctcvirt').read_bytes()
    require(names['fstab.ctcvirt'].data==tab,'unexpected fstab')
    report['ramdisk']={'bytes':ram.stat().st_size,'sha256':digest(ram),'init':hashlib.sha256(init).hexdigest()}
    report['system']=convert(base/'system.img',dest,host/'simg2img',partition,False)
    im=Ext4(dest)
    import a53_ime
    report['fcitx']=a53_ime.verify(im)
    initrc=im.read('/system/etc/init/hw/init.rc').decode().splitlines()
    report['init_memfd']=[line.strip() for line in initrc if line.strip().startswith('setprop sys.use_memfd ')]
    require(report['init_memfd']==['setprop sys.use_memfd false'],'12L /dev/ashmem selection expected')
    prop={}
    for f in ('build.prop','etc/prop.default','product/build.prop','vendor/default.prop','vendor/build.prop','system_ext/build.prop'):
        p='/system/'+f
        if not im.exists(p):continue
        for line in im.read(p).decode().splitlines():
            if line.startswith('#') or '=' not in line:continue
            k,v=line.strip().split('=',1)
            if v and v not in prop.setdefault(k,[]):prop[k].append(v)
    expect={'ro.build.version.sdk':'32','ro.build.version.release':'12','ro.zygote':'zygote64_32',
        'ro.product.system.device':'ctcvirt64','ro.ctc.board':'VIRTUAL-A53','ro.ctc.revision':'12L-arm64-lab',
        'ro.hardware.egl':'swiftshader','ro.hardware.gralloc':'default','persist.sys.timezone':'Asia/Shanghai',
        'ro.adb.secure':'1','ro.secure':'1','ro.vndk.version':'32','ro.sf.lcd_density':'240'}
    require(prop.get('sys.use_memfd', ['false'])==['false'],'unexpected memfd override')
    wrong={k:prop.get(k) for k,v in expect.items() if prop.get(k)!=[v]}
    require(not wrong,'dual ABI properties '+repr(wrong))
    keys=[k for k in prop if 'cpu.abilist' in k]
    require(any('arm64-v8a' in v and 'armeabi-v7a' in v for k in keys for v in prop[k]),'both ABI families required')
    report['properties']={k:prop[k] for k in list(expect)+keys+['ro.product.locale','ro.lineage.version','ro.build.version.security_patch'] if k in prop}
    report['elf']={}
    for bits,lib in [(32,'lib'),(64,'lib64')]:
        for f in ['/system/bin/app_process'+str(bits),'/system/vendor/'+lib+'/hw/gralloc.default.so']+[
          '/system/vendor/'+lib+'/egl/'+n+'_swiftshader.so' for n in ('libEGL','libGLESv1_CM','libGLESv2')]:
            require(im.exists(f),'missing '+f)
            data=im.read(f)
            require(data[:4]==b'\x7fELF' and data[4]==bits//32 and data[18:20]==(b'\x28\0' if bits==32 else b'\xb7\0'),f)
            report['elf'][f]=hashlib.sha256(data).hexdigest()
    for p in ('/system/bin/su','/system/xbin/su','/system/vendor/etc/fstab.qcom','/system/vendor/bin/mm-qcamera-daemon',
              '/system/vendor/lib/hw/gralloc.msm8916.so','/system/vendor/lib64/hw/gralloc.msm8916.so'):
        require(not im.exists(p),'unexpected payload '+p)
    require(im.read('/system/vendor/etc/fstab.ctcvirt')==tab,'system fstab mismatch')
    report['defaults']=rescheck(im,host/'aapt2')
    report['webview']=webview(im,lab,True)
    report.update(services(dest,im,host,True))
    (lab/'logs/checked-a53.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    print('Verified dual ABI / 12L guest, two zygote launchers, SwiftShader, regional APK values and service policy')
if __name__=='__main__':main()

