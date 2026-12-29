#!/usr/bin/env python3
"""Build two ordinary offline test applications. No system key, shared user ID or privileges."""
from pathlib import Path
import os,sys,re,zipfile,json,tempfile,hashlib,secrets,subprocess as sp
here=Path(__file__).resolve().parent
root=Path(os.environ['LAB'])/'los19'
base=Path(sys.argv[1]).resolve()
images=sys.argv[2:]==['--images']
if sys.argv[2:] and not images:raise SystemExit('build.py NEW_DIR [--images]')
base.mkdir(exist_ok=False,parents=True)
jdk=root/'prebuilts/jdk/jdk11/linux-x86/bin'
sdk=root/'prebuilts/sdk'
tools=sdk/'tools/linux'
jar=sdk/'32/public/android.jar'
clang=root/'prebuilts/clang/host/linux-x86/clang-r416183b1/bin/clang'
aapt=root/'out/host/linux-x86/bin/aapt2'
def call(*args):
    p=sp.run(args,cwd=t,stdout=sp.PIPE,stderr=sp.STDOUT,env=env)
    if p.returncode:raise RuntimeError((args[0],p.returncode,p.stdout.decode(errors='replace')[-1200:]))
    return p.stdout.decode(errors='replace')
def digest(data):return hashlib.sha256(data).hexdigest()
meta={}
with tempfile.TemporaryDirectory() as td:
    t=Path(td)
    env=dict(os.environ,CTC_TEMP_KEY=secrets.token_urlsafe(20),LANG='C.UTF-8')
    (t/'classes').mkdir()
    call(jdk/'javac','-encoding','UTF-8','-g:none','-source','8','-target','8','-bootclasspath',jar,
            '-d','classes',here/('ImageActivity.java' if images else 'ProbeActivity.java'))
    call(jdk/'java','-cp',root/'prebuilts/r8/r8.jar','com.android.tools.r8.D8','--release','--lib',jar,'--min-api','26',
            *sorted((t/'classes').rglob('*.class')))
    call(jdk/'keytool','-genkeypair','-alias','probe','-dname','CN=CTC disposable QEMU app','-keystore','dev.p12',
         '-storepass:env','CTC_TEMP_KEY','-validity','3650','-keyalg','RSA','-keysize','2048','-noprompt')
    for bits,abi,target,machine in [(32,'armeabi-v7a','armv7a-linux-androideabi26',40),(64,'arm64-v8a','aarch64-linux-android26',183)]:
        name=('org.ctclab.image' if images else 'org.ctclab.test')+str(bits)
        (t/'AndroidManifest.xml').write_text('''<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="'''+name+'''" android:versionCode="1" android:versionName="1">
 <uses-sdk android:minSdkVersion="26" android:targetSdkVersion="32"/>
 <application android:label="CTC '''+str(bits)+'''" android:allowBackup="false" android:extractNativeLibs="true"
     android:theme="@android:style/Theme.Material.NoActionBar">
  <activity android:name="org.ctclab.probe.ProbeActivity" android:exported="true" />
 </application>
</manifest>''')
        if images:
            manifest=t/'AndroidManifest.xml'
            manifest.write_text(manifest.read_text().replace('probe.ProbeActivity','probe.ImageActivity').replace('label="CTC ','label="Cards '))
        call(clang,'--target='+target,'-O2','-nostdlib','-fuse-ld=lld','-shared','-fPIC',
                '-Wl,-soname,libctcprobe.so,--no-undefined,-z,relro,-z,now,-z,noexecstack,--strip-all',
                here/'probe.c','-o','probe.so')
        so=(t/'probe.so').read_bytes()
        assert so[:4]==b'\x7fELF' and so[4]==(1 if bits==32 else 2) and int.from_bytes(so[18:20],'little')==machine
        call(aapt,'link','-I',jar,'--manifest','AndroidManifest.xml','-o','base.apk')
        with zipfile.ZipFile(t/'base.apk','a') as z:
            for source,dest in [('classes.dex','classes.dex'),('probe.so','lib/'+abi+'/libctcprobe.so')]:
                z.writestr(zipfile.ZipInfo(dest,(2022,3,7,0,0,0)),(t/source).read_bytes(),zipfile.ZIP_DEFLATED)
        call(tools/'bin/zipalign','-f','4','base.apk','aligned.apk')
        sign=(jdk/'java','-jar',tools/'lib/apksigner.jar')
        dst=base/(('Image%d.apk' if images else 'Probe%d.apk')%bits)
        call(*sign,'sign','--ks','dev.p12','--ks-pass','env:CTC_TEMP_KEY','--ks-key-alias','probe',
               '--v4-signing-enabled','false','--out',dst,'aligned.apk')
        call(*sign,'verify','--verbose',dst)
        perms=call(aapt,'dump','permissions',dst)
        assert 'uses-permission' not in perms and name in perms,perms
        with zipfile.ZipFile(dst) as apk:
            assert apk.testzip() is None and len([n for n in apk.namelist() if n.endswith('.so')])==1
            assert apk.read('lib/'+abi+'/libctcprobe.so')==so
            meta[dst.name]=dict(package=name,abi=abi,permissions=[],verified=True,sha256=digest(dst.read_bytes()),
                                      native_sha256=digest(so),dex_sha256=digest(apk.read('classes.dex')))
        print('Verified APK',bits,abi,dst.stat().st_size,'bytes')
    assert len({a['dex_sha256'] for a in meta.values()})==1
(base/'apps.json').write_text(json.dumps(meta,indent=2,sort_keys=True)+'\n')

