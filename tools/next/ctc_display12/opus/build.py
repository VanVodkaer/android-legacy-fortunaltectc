"""独立测试，无网络、无安装权限、无系统签名。"""
from pathlib import Path
import re,subprocess as sp,sys,zipfile,tempfile,os,secrets,hashlib
here=Path(__file__).resolve().parent
d=Path(sys.argv[2]).resolve()
vector=Path(sys.argv[1]).resolve()
d.mkdir(parents=True,exist_ok=False)
sdk=Path(sys.argv[3]).resolve();bt=sdk/'tools'
jdk=Path(os.environ.get('JAVA_HOME',r'C:\Program Files\Zulu\zulu-21'))/'bin'
if not (jdk/'javac.exe').exists():jdk=Path('C:/Program Files/Zulu/zulu-21/bin')
api=sdk/'platform/android.jar'
def call(*args):
    p=sp.run(list(map(str,args)),cwd=d,env=env,stdout=sp.PIPE,stderr=sp.STDOUT)
    if p.returncode:raise RuntimeError(p.stdout.decode(errors='replace')[-1420:])
    return p.stdout.decode(errors='replace')
with tempfile.TemporaryDirectory() as td:
    env=dict(os.environ,PROBE_TEMP=secrets.token_urlsafe(24))
    (d/'obj').mkdir()
    call(jdk/'javac.exe','-encoding','UTF-8','--release','8','-classpath',api,'-d','obj',*sorted(here.glob('*.java')))
    call(jdk/'java.exe','-cp',bt/'lib/d8.jar','com.android.tools.r8.D8','--release','--lib',api,'--min-api','30','--output',d,*sorted((d/'obj').rglob('*.class')))
    call(bt/'aapt.exe','package','-M',here/'AndroidManifest.xml','-I',api,'-F','base.apk')
    with zipfile.ZipFile(d/'base.apk','a',compression=zipfile.ZIP_DEFLATED) as z:
        z.write(d/'classes.dex','classes.dex')
        assert hashlib.sha256(vector.read_bytes()).hexdigest()=='93eca26512d5779f40791841497a6c77d9590da38921cda10c29824378b0ed5b'
        z.write(vector,'assets/test.packets',compress_type=zipfile.ZIP_STORED)
    call(bt/'zipalign.exe','4','base.apk','aligned.apk')
    key=Path(td)/'check.p12'
    call(jdk/'keytool.exe','-genkeypair','-alias','probe','-keystore',key,'-keyalg','RSA','-keysize','2048',
         '-storepass:env','PROBE_TEMP','-validity','30','-dname','CN=Local No Permissions Test','-noprompt')
    sign=[jdk/'java.exe','-jar',bt/'lib/apksigner.jar']
    call(*sign,'sign','--ks',key,'--ks-pass','env:PROBE_TEMP','--v4-signing-enabled','false','--out','probe.apk','aligned.apk')
    call(*sign,'verify','probe.apk')
    text=call(bt/'aapt.exe','dump','permissions','probe.apk')
    assert 'uses-permission' not in text
    print(text.strip(),hashlib.sha256((d/'probe.apk').read_bytes()).hexdigest())
