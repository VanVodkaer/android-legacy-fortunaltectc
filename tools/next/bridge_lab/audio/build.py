"""Build the Android 12L route instrumentation with a transient development key."""
from pathlib import Path
import os,sys,hashlib,json,subprocess as sp,tempfile,secrets,zipfile
here=Path(__file__).resolve().parent
root=Path(os.environ['LAB'])/'los19'
jdk=root/'prebuilts/jdk/jdk11/linux-x86/bin'
sdk=root/'prebuilts/sdk'
tools=sdk/'tools/linux'
jar=sdk/'32/public/android.jar'
aapt=root/'out/host/linux-x86/bin/aapt2'
d=Path(sys.argv[1]).absolute()
d.mkdir()
def call(*args):
    p=sp.run(args,cwd=t,env=env,stdout=sp.PIPE,stderr=sp.STDOUT)
    if p.returncode:raise ValueError(p.stdout.decode(errors='replace')[-600:])
    return p.stdout.decode(errors='replace')
with tempfile.TemporaryDirectory() as td:
    t=Path(td)
    env=dict(os.environ,CTC_TEMP_KEY=secrets.token_urlsafe(18),LANG='C.UTF-8')
    (t/'obj').mkdir()
    call(jdk/'javac','-encoding','UTF-8','-g:none','-source','8','-target','8','-bootclasspath',jar,
         '-d','obj',here/'Route.java')
    call(jdk/'java','-cp',root/'prebuilts/r8/r8.jar','com.android.tools.r8.D8','--release','--lib',jar,
         '--min-api','30',*sorted((t/'obj').rglob('*.class')))
    call(aapt,'link','-I',jar,'--manifest',here/'AndroidManifest.xml','-o','base.apk')
    with zipfile.ZipFile(t/'base.apk','a') as z:
        z.writestr(zipfile.ZipInfo('classes.dex',(2022,3,7,0,0,0)),(t/'classes.dex').read_bytes(),zipfile.ZIP_DEFLATED)
    call(tools/'bin/zipalign','-f','4','base.apk','unsigned.apk')
    call(jdk/'keytool','-genkeypair','-alias','route','-dname','CN=CTC disposable audio VM','-keystore','dev.p12',
         '-storepass:env','CTC_TEMP_KEY','-validity','3650','-keyalg','RSA','-keysize','2048','-noprompt')
    sign=(jdk/'java','-jar',tools/'lib/apksigner.jar')
    apk=d/'Route.apk'
    call(*sign,'sign','--ks','dev.p12','--ks-pass','env:CTC_TEMP_KEY','--ks-key-alias','route',
         '--v4-signing-enabled','false','--out',apk,'unsigned.apk')
    call(*sign,'verify','--verbose',apk)
    perms=call(aapt,'dump','permissions',apk)
    if 'uses-permission' in perms or 'org.ctclab.route' not in perms:raise ValueError('manifest')
    sums={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (here/'Route.java',here/'AndroidManifest.xml',apk,t/'classes.dex')}
    (d/'route.json').write_text(json.dumps(sums,indent=2,sort_keys=True)+'\n')
    print('PASS',apk.name,apk.stat().st_size,sums[apk.name])
