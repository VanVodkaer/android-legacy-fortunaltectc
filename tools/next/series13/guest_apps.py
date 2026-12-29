"""Optional non-privileged APKs and accurate features for an isolated VM with no radio."""
import json,os,re,shutil,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from policy import work,ok,sha
def features(v):
    p=v/'etc/permissions/handheld_core_hardware.xml'
    tree=ET.parse(p)
    root=tree.getroot()
    ok(root.tag=='permissions','features')
    remove={'android.hardware.'+k for k in ('camera','location','location.network','sensor.compass','sensor.accelerometer','bluetooth','microphone','security.model.compatible')}
    remove.update(['android.software.cts','android.software.connectionservice','android.software.companion_device_setup'])
    present={k.attrib['name'] for k in root.findall('feature')}
    ok(remove<=present,present)
    for k in list(root):
        if k.attrib.get('name') in remove:root.remove(k)
    hdr=p.read_text().split('<!-- These are the hardware',1)[0]
    ok(hdr.count('Copyright')==1 and '<permissions>' not in hdr,'AOSP license')
    ET.indent(tree)
    p.write_text(hdr+'<!-- Derived for a QEMU guest with no physical radios, camera or sensors. -->\n'+ET.tostring(root,encoding='unicode')+'\n')
    widgets=Path(os.environ['SD'])/'frameworks/native/data/etc/android.software.app_widgets.xml'
    ok(sha(widgets)=='69aed08347767f009fe5aef9ed239ad91000e5ed56f7bd06d0e83391eb7d7578','app widgets')
    shutil.copyfile(widgets,p.parent/widgets.name)
    # Absolute coordinates from the dedicated virtual tablet are display coordinates.
    # The default external touchpad mapping interprets taps as relative mouse events.
    config=v/'usr/idc/Vendor_0627_Product_0003.idc'
    config.parent.mkdir(parents=True,exist_ok=True)
    ok(not config.exists() and not config.is_symlink() and config.parent.resolve()==config.parent,'tablet config')
    config.write_text('device.internal = 1\ntouch.deviceType = touchScreen\ntouch.orientationAware = 1\n')
    return dict(removed=sorted(remove),added=['android.software.app_widgets'],touch=sha(config))
def install_apps(v,dest):
    L=Path(os.environ['LAB']);P=L/'app-tests/verified';M=Path(os.environ['MG'])
    a=work/'panel03/Panel.apk'
    options=[('Panel',a,'b6466214a4b791cf545bb54b5e6770bd4c37a36a31655fdc9d6e568e2bdbbabd',0),
        ('Probe32',P/'Probe32.apk','21182cf82aa3651e295e2ed53c15b292b77deee6bbb65cd5dd364fdb6a803752',32),
        ('Probe64',P/'Probe64.apk','0decd0e8332305fd547ef2dc8b2483762b22365748ac204d0a7a86393f2152b5',64),
        ('Image32',M/'Image32.apk','7c32484149eeedc4c4ee80a8df8995fcc008afca1cfdbbfdb18face15156654d',32),
        ('Image64',M/'Image64.apk','fc1012642d97c13b4b2f5baecfca932a26199422d6183d1f5d4678dbf5895a95',64),
        ('Weichi64',M/'Weichi64.apk','b09f994527ef1c468aa3ed5e8594e000473ef44e6ae7ba04240cf2dfbc517bc0',64),
        ('Fcitx5',L/'download/fcitx-arm64-v112.apk','8e5de1036aea1f55895b39b4fc25a2d563e7b0663fa2708c86598f81768b106d',64)]
    report={}
    for name,source,h,bit in options:
        ok(source.is_file() and not source.is_symlink() and sha(source)==h,name)
        base=v/'app'/name
        base.mkdir(parents=True)
        dst=base/(name+'.apk')
        shutil.copyfile(source,dst)
        ok(sha(dst)==h,name)
        libs={}
        with zipfile.ZipFile(dst) as z:
            names=[p for p in z.infolist() if p.filename.startswith('lib/')]
            ok(len(names)==(24 if name=='Fcitx5' else 1 if bit else 0),name)
            for info in names:
                lib=Path(info.filename).name
                abi,arch,eid,em=('arm64-v8a','arm64',2,183) if bit==64 else ('armeabi-v7a','arm',1,40)
                ok(info.filename=='lib/'+abi+'/'+lib and re.fullmatch(r'lib[-0-9a-zA-Z+._]+\.so',lib) and lib not in libs and info.file_size<16*1024**2,lib)
                data=z.read(info)
                ok(data[:4]==b'\x7fELF' and data[4]==eid and int.from_bytes(data[18:20],'little')==em,lib)
                d=base/'lib'/arch/lib
                d.parent.mkdir(parents=True,exist_ok=True)
                d.write_bytes(data)
                libs[lib]=sha(d)
        report[name]=dict(sha256=h,bytes=dst.stat().st_size,libs=libs,abi=bit)
    (dest/'apps.json').write_text(json.dumps(dict(apps=report,features=features(v)),sort_keys=True,indent=2)+'\n')

