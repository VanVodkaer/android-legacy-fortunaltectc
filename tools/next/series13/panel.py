"""Build a regular, offline launcher activity for the Cortex-A53 test guest."""
import os,secrets,hashlib,sys,subprocess as sp,tempfile,json,zipfile,re
from pathlib import Path
from policy import ok,work,sha
here=Path(__file__).resolve().parent
root=Path(os.environ['SD'])
jdk=root/'prebuilts/jdk/jdk11/linux-x86/bin'
sdk=root/'prebuilts/sdk';tools=sdk/'tools/linux'
jar=sdk/'32/public/android.jar'
aapt=root/'out/host/linux-x86/bin/aapt2'
manifest="""<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.ctclab.panel" android:versionCode="1" android:versionName="1.0">
<uses-sdk android:minSdkVersion="26" android:targetSdkVersion="33" />
<application android:allowBackup="false" android:allowClearUserData="true" android:icon="@drawable/ic_panel"
 android:theme="@android:style/Theme.Material.Light.NoActionBar" android:label="双架构测试" android:usesCleartextTraffic="false">
<activity android:name=".Panel" android:exported="true" android:windowSoftInputMode="adjustResize">
<intent-filter><action android:name="android.intent.action.MAIN" /><category android:name="android.intent.category.LAUNCHER" /></intent-filter>
</activity></application></manifest>
"""
icon="""<vector xmlns:android="http://schemas.android.com/apk/res/android" android:height="48dp" android:width="48dp" android:viewportHeight="48" android:viewportWidth="48">
<path android:fillColor="#00695c" android:pathData="M24,2A22,22 0 1,1 24,46A22,22 0 1,1 24,2Z"/>
<path android:fillColor="#ffffff" android:pathData="M12,14h11v21h-11Z"/>
<path android:fillColor="#86ebbd" android:pathData="M26,14h10v9h-10ZM26,26h10v9h-10Z"/>
</vector>
"""
def build(dst):
    ok(dst.resolve()==dst and dst.parent==work and re.fullmatch(r'panel[0-9]{2}',dst.name) and os.getuid()!=0,'output')
    dst.mkdir()
    env=dict(os.environ,CTC_TEMP_KEY=secrets.token_urlsafe(27),LANG='C.UTF-8')
    with tempfile.TemporaryDirectory() as temp:
        t=Path(temp)
        def run(*args):
            x=sp.run(args,cwd=t,stdout=sp.PIPE,stderr=sp.STDOUT,env=env)
            msg=x.stdout.decode(errors='replace')
            ok(x.returncode==0,(args[0],msg[-1300:]))
            return msg
        (t/'classes').mkdir();(t/'res/drawable').mkdir(parents=True)
        (t/'AndroidManifest.xml').write_text(manifest)
        (t/'res/drawable/ic_panel.xml').write_text(icon)
        run(jdk/'javac','-encoding','UTF-8','-g:none','-source','8','-target','8','-bootclasspath',str(jar)+':'+str(sdk/'tools/core-lambda-stubs.jar'),'-d','classes',here/'Panel.java',here/'Interfaces.java')
        run(jdk/'java','-cp',root/'prebuilts/r8/r8.jar','com.android.tools.r8.D8','--release','--lib',jar,'--min-api','26',
            *sorted((t/'classes').rglob('*.class')))
        run(aapt,'compile','--dir','res','-o','res.zip')
        run(aapt,'link','-I',jar,'--manifest','AndroidManifest.xml','-o','base.apk','res.zip')
        with zipfile.ZipFile(t/'base.apk','a') as z:z.write(t/'classes.dex','classes.dex',zipfile.ZIP_DEFLATED)
        run(tools/'bin/zipalign','-f','4','base.apk','aligned.apk')
        run(jdk/'keytool','-genkeypair','-alias','panel','-dname','CN=CTC Lab virtual test only','-keystore','dev.p12',
            '-storepass:env','CTC_TEMP_KEY','-validity','3650','-keyalg','RSA','-keysize','2048','-noprompt')
        apk=dst/'Panel.apk'
        sign=(jdk/'java','-jar',tools/'lib/apksigner.jar')
        run(*sign,'sign','--ks','dev.p12','--ks-pass','env:CTC_TEMP_KEY','--ks-key-alias','panel',
            '--v4-signing-enabled','false','--out',apk,'aligned.apk')
        checked=run(*sign,'verify','--verbose',apk)
        perms=run(aapt,'dump','permissions',apk)
        ok('uses-permission' not in perms and 'org.ctclab.panel' in perms,perms)
        r=dict(package='org.ctclab.panel',sha256=sha(apk),dex=sha(t/'classes.dex'),source=sha(here/'Panel.java'),size=apk.stat().st_size,permissions=perms,sign=checked)
        r['interfaces']=sha(here/'Interfaces.java')
        (dst/'panel.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
        print(r['sha256'],r['size'],perms.strip())
if __name__=='__main__':build(work/('panel'+sys.argv[1]))

