#!/usr/bin/env python3
"""Inspect installed services, WebView payloads, and the actual compiled binary SELinux policy."""
from pathlib import Path
import hashlib,io,os,json,re,subprocess as sp,sys,tempfile,zipfile
from raw_ext4 import Ext4
from bootimage import require
from abi12 import digest
from check_graphics import check_graphics
def label(image,path):
    with tempfile.TemporaryDirectory() as td:
        f=Path(td)/'type'
        sp.run(['debugfs','-R','ea_get -f '+str(f)+' '+path+' security.selinux',image],check=True,stdout=sp.PIPE,stderr=sp.PIPE)
        require(f.is_file(),'missing label on '+path)
        return f.read_bytes().rstrip(b'\0').decode()
def services(image,im,host,aa):
    domains={
      '/system/bin/netd':'netd_exec','/system/bin/surfaceflinger':'surfaceflinger_exec',
      '/system/vendor/bin/hw/android.hardware.gatekeeper@1.0-service.software':'hal_gatekeeper_default_exec'}
    if not aa:
        domains.update({'/system/vendor/bin/hw/android.hardware.light@2.0-service.msm8916':'hal_light_default_exec',
            '/system/vendor/bin/hw/vendor.lineage.touch@1.0-service.samsungfake':'hal_lineage_touch_default_exec',
            '/system/vendor/bin/hw/android.hardware.power-service-qti':'hal_power_default_exec',
            '/system/vendor/bin/hw/android.hardware.power.stats@1.0-service.mock':'hal_power_stats_default_exec',
            '/system/vendor/bin/mm-qcamera-daemon':'mm-qcamerad_exec',
            '/system/vendor/bin/thermal-engine':'thermal-engine_exec',
            '/system/vendor/bin/qmuxd':'qmuxd_exec','/system/vendor/bin/hw/rild':'rild_exec',
            '/system/vendor/bin/hw/android.hardware.wifi@1.0-service':'hal_wifi_default_exec',
            '/system/vendor/bin/hw/android.hardware.camera.provider@2.4-service':'hal_camera_default_exec',
            '/system/vendor/bin/hw/android.hardware.graphics.composer@2.1-service':'hal_graphics_composer_default_exec',
            '/system/vendor/bin/hw/android.hardware.audio.service':'hal_audio_default_exec',
            '/system/vendor/bin/hw/android.hardware.bluetooth@1.0-service':'hal_bluetooth_default_exec',
            '/system/vendor/bin/wcnss_service':'wcnss_service_exec'})
        require(not im.exists('/system/bin/wcnss_service'),'old wcnss_service path')
        rc=im.read('/system/vendor/etc/init/hw/init.qcom.rc').decode()
        require('service wcnss-service /vendor/bin/wcnss_service' in rc,'WCNSS startup path')
        for exe in re.findall(r'^service \S+ (/(?:vendor|system)/\S+)',rc,re.M):
            p=('/system'+exe if exe.startswith('/vendor/') else exe)
            require(im.exists(p),'missing service program '+p)
        for name in ['bin/netmgrd','bin/wlandutservice','lib/hw/vendor.qti.hardware.fm@1.0-impl.so']:
            require(not im.exists('/system/vendor/'+name),'unselected module '+name)
        require(b'ro.use_data_netmgrd=false' in im.read('/system/build.prop'),'RIL profile')
    else:
        domains.update({'/system/vendor/bin/hw/android.hardware.thermal@2.0-service.mock':'hal_thermal_default_exec',
             '/system/vendor/bin/hw/android.hardware.sensors@2.1-service.mock':'hal_sensors_default_exec',
             '/system/vendor/bin/hw/android.hardware.power-service.example':'hal_power_default_exec'})
    report={'services':{}}
    for path,domain in domains.items():
        require(im.exists(path),'missing service binary: '+path)
        actual=label(image,path)
        require(actual=='u:object_r:'+domain+':s0','unexpected service domain: '+path+' '+actual)
        report['services'][path]=actual
    n='/system/vendor/etc/selinux/precompiled_sepolicy'
    require(im.exists(n),'missing precompiled policy')
    with tempfile.TemporaryDirectory() as td:
        f=Path(td)/'policy'
        f.write_bytes(im.read(n))
        allow=sp.check_output([host/'sepolicy-analyze',f,'permissive'],text=True).split()
        require(not allow,'permissive domains '+str(allow))
        report['graphics_execmem']=check_graphics(host/'sepolicy-analyze',f,aa)
        report['policy']={'sha256':digest(f),'bytes':f.stat().st_size,'permissive_domains':allow}
    return report
def webview(im,lab,aa):
    folder=lab/'los19/external/chromium-webview/prebuilt'/('arm64' if aa else 'arm')
    orig=folder/'webview.apk'
    expected='8085dc8b3504bb739e11637c634d9a7a05e2d74ce8468cee28d73bb21f858e7c' if aa else '4f37e021ad4e3e193a108a2f19e76f7258731c93dcc400477f2ff61739a78eb1'
    require(digest(orig)==expected,'LFS checksum')
    path=next((p for p in ['/system/product/app/webview/webview.apk','/system/app/webview/webview.apk'] if im.exists(p)),None)
    require(path is not None,'webview installation')
    content=im.read(path)
    result={'input_sha256':expected,'path':path,'installed_sha256':hashlib.sha256(content).hexdigest(),'libraries':{}}
    with zipfile.ZipFile(orig) as src,zipfile.ZipFile(io.BytesIO(content)) as apk:
        require(apk.testzip() is None,'broken WebView zip')
        for abi in (['armeabi-v7a','arm64-v8a'] if aa else ['armeabi-v7a']):
            lib='lib/'+abi+'/libwebviewchromium.so'
            with src.open(lib) as inp:a=hashlib.file_digest(inp,'sha256').hexdigest()
            with apk.open(lib) as inp:b=hashlib.file_digest(inp,'sha256').hexdigest()
            require(a==b,'unexpected Chromium binary '+abi)
            result['libraries'][abi]=a
    return result
def main():
    lab=Path(os.environ['LAB'])
    aa=sys.argv[1]=='a53'
    image=(lab/'a53-product/system.ext4') if aa else (lab/'virtual32/ctc-system.raw')
    host=(lab/('a53-product' if aa else 'los19')/'out/host/linux-x86/bin')
    im=Ext4(image)
    report={'system':digest(image),'webview':webview(im,lab,aa)}
    report.update(services(image,im,host,aa))
    (lab/'logs'/('detail-'+sys.argv[1]+'.json')).write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print('OK',sys.argv[1],len(report['services']),'service labels, SELinux, both ZIP and native WebView payload integrity')
if __name__=='__main__':main()

