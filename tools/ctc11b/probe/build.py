"""Build a camera-only side-loaded preview test. Disposable local signing key."""
from pathlib import Path
import subprocess,zipfile,os,secrets,sys
H=Path(__file__).resolve().parent
if sys.argv[1:]==["rootcheck"]:H=H.parent/"rootcheck"
if sys.argv[1:]==["imetest"]:H=H.parents[1]/"ctc11lite"/"imetest"
if sys.argv[1:]==["virtual_input"]:H=H.parents[1]/"next"/"virtual_input"
if sys.argv[1:]==["typing32"]:H=H.parents[1]/"next"/"typing32"
if sys.argv[1:]==["optics"]:H=H.parents[1]/"next"/"optics"
if sys.argv[1:]==["radio"]:H=H.parents[1]/"next"/"radio"
W=H.parents[2]/"work"
D=W/"r12"/H.name
sdk=W/"sdk"
bt=sdk/"tools"
api=sdk/"platform/android.jar"
J=Path(r"C:\Program Files\Zulu\zulu-21\bin")
def run(*args):subprocess.run(list(map(str,args)),check=True,cwd=D)
D.mkdir(parents=True,exist_ok=True)
(D/"classes").mkdir(exist_ok=True)
run(J/"javac.exe","-encoding","UTF-8","-source","8","-target","8","-bootclasspath",api,"-d","classes",*H.glob("*.java"))
run(J/"java.exe","-cp",bt/"lib/d8.jar","com.android.tools.r8.D8","--min-api","23","--lib",api,"--output",D,*sorted((D/"classes").rglob("*.class")))
run(bt/"aapt.exe","package","-f","-M",H/"AndroidManifest.xml","-I",api,"-F","base.apk")
with zipfile.ZipFile(D/"base.apk","a",compression=zipfile.ZIP_DEFLATED) as z:z.write(D/"classes.dex","classes.dex")
run(bt/"zipalign.exe","-f","4","base.apk","aligned.apk")
key=D/"probe.p12"
pf=D/"local.pass"
if not key.exists():
    pf.write_text(secrets.token_hex(20)+"\n")
    run(J/"keytool.exe","-genkeypair","-storetype","PKCS12","-keystore",key,"-storepass:file",pf,"-alias","probe","-keyalg","RSA","-keysize","2048","-validity","30","-dname","CN=CTC Preview Test")
sign=[J/"java.exe","-jar",bt/"lib/apksigner.jar"]
run(*sign,"sign","--ks",key,"--ks-pass","file:"+str(pf),"--out","probe.apk","aligned.apk")
run(*sign,"verify","probe.apk")
run(bt/"aapt.exe","dump","permissions","probe.apk")
