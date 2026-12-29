"""Measure the installed defaults and test the 30-second source correction without altering the APK."""
from kernel import *
from xml.etree import ElementTree as ET
path='device/samsung/msm8916-common/overlay/frameworks/base/packages/SettingsProvider/res/values/defaults.xml'
base_hash='882e90b70e8d96f1202bc6ece15e28e3ed7afe3ed47b3854dde97133c7dd1a34'
original='<integer name="def_screen_off_timeout">30</integer>'
corrected='<integer name="def_screen_off_timeout">30000</integer>'
def collect(src,image,output):
    check(os.getuid()!=0 and not output.exists(),'new work folder')
    apk1=src/'prebuilts/sdk/tools/linux/bin/aapt'
    apk2=src/'prebuilts/sdk/tools/linux/bin/aapt2'
    f=src/path
    check(f.resolve()==f and f.is_file(),'regular source')
    current=f.read_text()
    before=current.replace(corrected,original)
    check(hashlib.sha256(before.encode()).hexdigest()==base_hash,'source variant')
    check(before.count(original)==1 and '30 Seconds' in before,'declared intent')
    change=before.replace(original,corrected)
    check(current in (before,change),'unexpected source')
    check(sha(image)=='b431060224e5783d4b3eb54fccc148e1e9ac7fd30912b4308dd3f93c147abba3','isolated trial')
    def command(*argv):
        p=sp.run(argv,capture_output=True,timeout=60)
        if p.returncode:raise ValueError(p.stderr.decode('utf8','replace')[-390:])
        return p.stdout.decode('utf8','replace')
    def rvalues(apk):
        txt=command(apk2,'dump','resources',apk)
        return {label:int(val) for label,val in re.findall(r'resource [0-9a-fx]+ integer/(def_screen_brightness|def_screen_off_timeout)\s*\n\s+\(\) (\d+)\b',txt)}
    with tempfile.TemporaryDirectory(dir='/dev/shm') as tmp:
        temp=Path(tmp)
        plist=['priv-app/SettingsProvider/SettingsProvider.apk','framework/framework-res.apk',
               'vendor/overlay/framework-res__auto_generated_rro_vendor.apk','product/overlay/framework-res__auto_generated_rro_product.apk']
        extracted=[]
        for p in plist:
            local=temp/Path(p).name
            command('debugfs','-R','dump /system/'+p+' '+str(local),image)
            check(local.is_file() and local.stat().st_size>1024,p)
            extracted.append(local)
        pkg,fr,vnd,product=extracted
        had=rvalues(pkg)
        check(had=={'def_screen_brightness':102,'def_screen_off_timeout':30},'installed screen defaults')
        values=command(apk1,'dump','--values','resources',fr)
        floor={int(x,16) for x in re.findall('android:integer/config_minimumScreenOffTimeout: t=0x10 d=(0x[0-9a-f]+)',values)}
        check(floor=={10000},'framework minimum')
        check(all('config_minimumScreenOffTimeout' not in command(apk2,'dump','resources',p) for p in (vnd,product)),'RRO')
        before_fields={a.get('name'):a.text for a in ET.fromstring(before)}
        after_fields={a.get('name'):a.text for a in ET.fromstring(change)}
        check({**before_fields,'def_screen_off_timeout':'30000'}==after_fields,'other options')
        manifest=temp/'AndroidManifest.xml'
        manifest.write_text('<manifest package="com.android.providers.settings"/>\n')
        # Compile base settings from the same Android 12L tree and link only the
        # four overlay keys in a throwaway resource-table test package.
        source_defaults=src/'frameworks/base/packages/SettingsProvider/res/values/defaults.xml'
        tree=ET.Element('resources')
        for e in ET.parse(source_defaults).getroot():
            if e.get('name') in before_fields:tree.append(e)
        check({e.get('name') for e in tree}==set(before_fields),'base resource set')
        variants={}
        for label,body in [('base',ET.tostring(tree,encoding='unicode')),('old',before),('new',change)]:
            v=temp/label/'res/values';v.mkdir(parents=True)
            (v/'defaults.xml').write_text(body)
            zipfile=temp/(label+'.zip')
            command(apk2,'compile','--dir',v.parent,'-o',zipfile)
            if label=='base':continue
            test=temp/(label+'.apk')
            command(apk2,'link','-o',test,'--manifest',manifest,temp/'base.zip','-R',zipfile)
            variants[label]=rvalues(test)
        check(variants['old']==had and variants['new']=={**had,'def_screen_off_timeout':30000},'linked')
        info=dict(installed=had,linked=variants,minimum_ms=10000,declared_seconds=30,source=path,original_source=base_hash,
                  adjusted_source=hashlib.sha256(change.encode()).hexdigest(),apk_hashes={p.name:sha(p) for p in extracted},
                  tool=command(apk2,'version').strip(),package_changed=False,phone_changed=False,
                  compiled_resource_table=True,backlight_curve_changed=False)
    check(not temp.exists(),'removed test packages')
    output.mkdir()
    patch=''.join(difflib.unified_diff(before.splitlines(True),change.splitlines(True),'a/'+path,'b/'+path))
    (output/'display-timeout.patch').write_text(patch)
    (output/'display.json').write_text(json.dumps(info,indent=2,sort_keys=True)+'\n')
    print('PASS installed 30ms, framework minimum 10000ms, linked correction 30000ms, brightness stays 102.')
if __name__=='__main__':
    collect(*[Path(x).absolute() for x in sys.argv[1:]])
