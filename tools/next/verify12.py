"""Offline inspection of the SM-G5309W Android 12L experiment, never accesses ADB."""
import argparse, json, os, re, shutil, struct, subprocess as sp, tempfile
from pathlib import Path
from bootimage import read_image, require, sha256, parse_newc, unpack_ramdisk, BOOT, SYSTEM, FOOT
from raw_ext4 import Ext4
from abi12 import digest
WIFI='/system/etc/firmware/wlan/prima/WCNSS_qcom_wlan_nv.bin'
FSTAB='/system/vendor/etc/fstab.qcom'
files={
  '/system/vendor/bin/mm-qcamera-daemon':'7f0908f0ba83ca38e967fde1d61b969a65bc857566479629150cc78043834425',
  '/system/vendor/lib/hw/camera.vendor.msm8916.so':'f0562ec34aca02887d3b58675d1bedb1591a62594ccf4f535b6d014849cb7ca5',
  '/system/vendor/lib/hw/sensors.vendor.msm8916.so':'0504fef1b4b813b8dc560243f6eeb9d9e4b53a57207782ac7ad511617d5d540c',
  '/system/vendor/lib/hw/nfc_nci.msm8916.so':'f6c907b14a4cbbe1339ab61caa3b1cf402b65049ef2e31e93de0d4f97b58ddc2',
  '/system/vendor/lib/libsec-ril-dsds.so':'37cf20ada576e70e8c27255051ba599055d5d6e927b88f9e8ff621878b892820',
  '/system/vendor/lib/libsec-ril.so':'4708a988ca3c040f30b424dee19020225b2802a1a721880fdffd3f254c462fbb',
  WIFI:'f71f3f1d2d0b00bf4326c7a6298f988ef8a826c31e3182e3bcd59caf1bbe0c6f',
  FSTAB:'5c5c4b6faa8212f6e5414395a7efba63b24a718ecb9c038f1af58d17cd12b8df',
}
expected={
    'def_oem_captive_portal_http_url':'http://connect.rom.miui.com/generate_204',
    'def_oem_captive_portal_https_url':'https://connect.rom.miui.com/generate_204',
    'def_oem_captive_portal_fallback_url':'http://connectivitycheck.platform.hicloud.com/generate_204',
    'def_oem_captive_portal_other_fallback_urls':'https://connectivitycheck.platform.hicloud.com/generate_204',
    'def_oem_ntp_server':'ntp.aliyun.com',
    'config_ntpServer':'ntp.aliyun.com',
}
def run(*args):
    p=sp.run(args,stdout=sp.PIPE,stderr=sp.STDOUT)
    require(p.returncode==0,(args,p.stdout[-600:]))
    return p.stdout.decode('utf-8','replace')
def bootcheck(f,reference_kernel=False,hw1_r2=False):
    require(f.is_file() and not f.is_symlink() and 0<f.stat().st_size<=BOOT,'boot size/type')
    b=f.read_bytes()
    h,(z,r,s,dt),cmd,tail=read_image(b)
    require([h[i] for i in (2,4,7,8)]==[0x80008000,0x82000000,0x81e00000,2048],'boot layout')
    expected_kernel=('34567f040fac9e57a529cd813628d331cf6c76d17d15d2eaab7f284bbb86520d'
        if reference_kernel else '02b2d307752a8185085672f464cdcb2597a4e50723567bbbc264111c2791677f')
    if hw1_r2:
        require(not reference_kernel,'ambiguous 12L board kernel')
        expected_kernel='5651f62911d87e62971dfb5b3713e55c78005038a3c9d7831af0c7d690afdeed'
    require(sha256(z)==expected_kernel,'kernel mismatch')
    require(sha256(dt)=='76f92de7d50d0b707777a232f7f1a4eb0df7eaaee2261b27faf8b21f0fa93baa','Rev11 DT mismatch')
    require(tail==FOOT and not s and (h[10]>>25)==12,'OS version, footer or second stage')
    require('androidboot.hardware=qcom' in cmd and 'androidboot.bootdevice=7824900.sdhci' in cmd,'board parameters')
    require(not re.search('permissive|enforcing=0|ctcvirt|init=|console=tty',cmd),'test options leaked')
    if r[:4] in [bytes.fromhex('02214c18'),bytes.fromhex('04224d18')]:
        ram=sp.check_output(['lz4','-dc'],input=r)
    else:ram=unpack_ramdisk(r)
    entries={e.name.removeprefix('./'):e for e in parse_newc(ram)}
    init=entries['init']
    require(init.data.startswith(b'\x7fELF\x01') and init.fields[1]&0o111,'init permissions or ABI')
    require(sha256(entries['fstab.qcom'].data)==files[FSTAB],'ramdisk fstab')
    require(not any('ctcvirt' in n or 'magisk' in n or 'ctc-virt' in n for n in entries),'unexpected ramdisk payload')
    info={'size':len(b),'free':BOOT-len(b),'sha256':sha256(b),'cmdline':cmd,
          'zImage':sha256(z),'qcdt':sha256(dt),'header_id':h[13][:20].hex(),'ramdisk':sha256(r),
          'os_version_word':h[10],'ramdisk_files':sorted(entries),'init_sha256':sha256(init.data)}
    print('Boot',len(b),'bytes. Kernel, Rev11 QCDT, header, ARM32 init, fstab, footer OK')
    return info
def convert(f,dest,simg2img,capacity=SYSTEM,legacy=True):
    require(f.is_file() and not f.is_symlink() and 0<f.stat().st_size<=capacity+8*1024*1024,'system size/type')
    require(f.resolve()!=dest.resolve() and not dest.is_symlink(),'separate raw copy required')
    with f.open('rb') as fin:
        lead=fin.read(28)
    sparse=lead[:4]==b'\x3a\xff\x26\xed'
    if sparse:
        magic,v,minor,fh,ch,bs,n,count,crc=struct.unpack('<I4H4I',lead)
        require(v==1 and bs==4096 and bs*n<=capacity and count>0,'sparse bounds')
    with tempfile.TemporaryDirectory(dir=dest.parent) as td:
        test=Path(td)/'file'
        if sparse:run(simg2img,f,test)
        else:run('cp','--sparse=always','--reflink=auto',f,test)
        size=test.stat().st_size
        require(0<size<=capacity,'system raw capacity')
        fsck=run('e2fsck','-fn',test)
        h=run('dumpe2fs','-h',test)
        ah=dict(l.split(':',1) for l in h.splitlines() if ':' in l)
        block=int(ah['Block size'])
        require(int(ah['Block count'])*block==size,'mismatched ext4 length')
        flags=ah['Filesystem features'].split()
        if legacy:require(not set(flags)&{'64bit','metadata_csum','metadata_csum_seed','orphan_file','casefold','verity'},'3.10 ext4 feature review '+str(flags))
        test.replace(dest)
    print('System ext4',size,'bytes. Free',int(ah['Free blocks'])*block,'bytes. e2fsck -fn OK')
    return {'sparse':sparse,'size':f.stat().st_size,'sha256':digest(f),'raw_sha256':digest(dest),'raw_size':size,
            'ext4_free':int(ah['Free blocks'])*block,'partition_headroom':capacity-size,
            'ext4_features':flags,'e2fsck':fsck.strip().splitlines()[-1].replace(str(test),'system.raw')}
def propcheck(im):
    p={}
    sources=[]
    for filename in ['build.prop','etc/prop.default','product/build.prop','vendor/default.prop',
                     'vendor/build.prop','system_ext/build.prop','odm/etc/build.prop']:
        n='/system/'+filename
        if not im.exists(n):continue
        sources.append(n)
        for l in im.read(n).decode().splitlines():
            if l.startswith('#') or '=' not in l:continue
            k,v=l.strip().split('=',1)
            if v and v not in p.setdefault(k,[]):p[k].append(v)
    exp={'ro.build.version.sdk':'32','ro.build.version.release':'12','ro.ctc.product':'SM-G5309W',
        'ro.ctc.revision':'12L-dev','ro.ctc.board':'G5309W-A12L-AOI1','ro.product.system.device':'fortunaltectc',
        'ro.product.system.model':'SM-G5309W','ro.adb.secure':'1','ro.secure':'1',
        'ro.zygote':'zygote32','ro.build.type':'userdebug','persist.sys.timezone':'Asia/Shanghai',
        'ro.multisim.simslotcount':'2','persist.radio.multisim.config':'dsds',
        'rild.libpath2':'/vendor/lib/libsec-ril-dsds.so','ro.sf.lcd_density':'240'}
    mismatch={k:p.get(k) for k,v in exp.items() if p.get(k)!=[v]}
    require(not mismatch,'product properties '+repr(mismatch))
    require(not any('arm64' in v for k,val in p.items() for v in val if 'cpu.abilist' in k),'ABI claim')
    keys=['ro.product.locale','ro.build.version.security_patch','ro.lineage.version','ro.build.tags',
          'ro.product.cpu.abilist','ro.product.system.cpu.abilist','ro.hardware.egl','ro.debuggable','ro.treble.enabled']
    return {'inspected':sources,'properties':{k:p[k] for k in list(exp)+keys if k in p}}
def rescheck(im,aapt2):
    apkfiles=['/system/priv-app/SettingsProvider/SettingsProvider.apk','/system/framework/framework-res.apk']
    for d in ('/system/product/overlay','/system/vendor/overlay','/system/system_ext/overlay'):
        if im.exists(d):
            apkfiles.extend(d+'/'+f for f in im.ls(d) if f.endswith('.apk') and ('framework-res' in f or 'SettingsProvider' in f))
    found={k:[] for k in expected}
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)/'asset.apk'
        for apk in apkfiles:
            tmp.write_bytes(im.read(apk))
            content=run(aapt2,'dump','resources',tmp)
            for chunk in re.split(r'(?m)^\s*resource 0x',content):
                header=chunk.split('\n',1)[0]
                if 'string/' not in header:continue
                key=header.split('string/')[-1].split()[0]
                if key not in expected:continue
                for l in chunk.splitlines()[1:]:
                    if expected[key] in l:
                        found[key].append([apk,l.strip()])
    require(all(found.values()),'missing APK values '+str([k for k,v in found.items() if not v]))
    require(any('460' in r[1] for r in found['config_ntpServer']),'missing MCC460 NTP override')
    return found
def main():
    lab=Path(os.getenv('LAB','.'))
    ap=argparse.ArgumentParser()
    ap.add_argument('--product',type=Path,default=lab/'los19/out/target/product/fortunaltectc')
    ap.add_argument('--host',type=Path,default=lab/'los19/out/host/linux-x86/bin')
    ap.add_argument('--raw',type=Path,default=lab/'virtual32/ctc-system.raw')
    ap.add_argument('--report',type=Path,default=lab/'logs/checked12.json')
    ap.add_argument('--boot-only',action='store_true')
    ap.add_argument('--reference-kernel',action='store_true',help='Inspect the earlier, control-kernel build only')
    args=ap.parse_args()
    result={'boot':bootcheck(args.product/'boot.img',args.reference_kernel),'reference_kernel':args.reference_kernel}
    if args.boot_only:return
    require(args.raw.name.endswith('.raw') and args.report.name.endswith('.json'),'use separate raw and json')
    args.raw.parent.mkdir(parents=True,exist_ok=True)
    result['system']=convert(args.product/'system.img',args.raw,args.host/'simg2img')
    im=Ext4(args.raw)
    for f,h in files.items():require(im.exists(f) and sha256(im.read(f))==h,'hardware or fstab mismatch '+f)
    result['hardware_and_fstab']=files
    result['network_services']={}
    for name in ('bpfloader','netd'):
        exe=im.read('/system/bin/'+name)
        require(exe[:6]==b'\x7fELF\x01\x01' and exe[18:20]==b'\x28\x00',name+' is not ARM32')
        for marker in (b'fortunaltectc',b'3.10.28-g5309w-r',b'3.10.28-ctc32-virt',b'ctcvirt'):
            require(marker in exe,'rebuild '+name+' for the checked target conditions: '+marker.decode())
        result['network_services'][name]=sha256(exe)
    for p in ['/system/etc/init/ctc-virt.rc','/system/etc/init/ctc-regional.rc','/system/bin/ctc-regional.sh',
              '/system/vendor/lib/egl/libEGL_swiftshader.so','/system/bin/su','/system/xbin/su']:
        require(not im.exists(p),'review unexpected image content: '+p)
    result.update(propcheck(im))
    result['compiled_defaults']=rescheck(im,args.host/'aapt2')
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print('Board files, build properties, defaults from APK resources OK')
if __name__=='__main__':main()

