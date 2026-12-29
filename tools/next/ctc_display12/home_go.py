# SPDX-License-Identifier: Apache-2.0
"""Build the ROM's own Trebuchet Go with a null-safe Assistant setting.
Apply a one-method delta to the compiled open-source build and require the same
AOSP development certificate. Refuses any other input or signer. No device access.
"""
from pathlib import Path
import os,sys,hashlib,re,subprocess as sp,tempfile,zipfile,shutil,json,copy
ORIGINAL='7a6ebf5dd920bee907db436ac1e7d47a1f6b26c8c5f9816d8f06d81ecbf07052'
CERT='a40da80a59d170caa950cf15c18c454d47a39b26989d8b640ecd745ba71bf5dc'
FILE='com/android/quickstep/TaskOverlayFactoryGo$TaskOverlayGo.smali'
SOURCE='packages/apps/Trebuchet/go/quickstep/src/com/android/quickstep/TaskOverlayFactoryGo.java'
SOURCE_HASH='0c993c7d9365447d261b08980567d9ab02867ca874ac4aa0e90adaa2a84504ec'
def check(v,msg):
    if not v:raise ValueError(msg)
def sha(data):return hashlib.sha256(data).hexdigest()
def run(*cmd):
    p=sp.run(cmd,capture_output=True,timeout=160)
    check(not p.returncode,p.stderr.decode('utf8','replace')[-900:])
    return p.stdout.decode('utf8','replace')
def patch(s):
    start=s.index('.method public checkSettings()V')
    end=s.index('.end method',start)
    method=s[start:end]
    check('const-string v1, "assistant"' in method and '.line 256' in method,'Go setting')
    rhs='Landroid/provider/Settings$Secure;->getString(Landroid/content/ContentResolver;Ljava/lang/String;)Ljava/lang/String;\n\n    move-result-object v0\n\n'
    split='invoke-virtual {v0, v2, v1}, Ljava/lang/String;->split(Ljava/lang/String;I)[Ljava/lang/String;'
    check(method.count(rhs)==1 and method.count(split)==1 and method.index(rhs)<method.index(split),'one split')
    check(':ctc_assistant_set' not in method and method.count('iput-object v0, p0, Lcom/android/quickstep/TaskOverlayFactoryGo$TaskOverlayGo;->mNIUPackageName:Ljava/lang/String;')==1,'package')
    # if (assistantPackage == null) assistantPackage = "";
    guard='    if-nez v0, :ctc_assistant_set\n\n    const-string v0, ""\n\n    :ctc_assistant_set\n'
    return s[:start]+method.replace(rhs,rhs+guard)+s[end:]
def build(data,root):
    check(os.getuid()!=0 and sha(data)==ORIGINAL,'Trebuchet input')
    source=(root/SOURCE).read_bytes()
    check(sha(source)==SOURCE_HASH and b'assistantPackage.split("/", 2)[0]' in source,'pinned source')
    sdk=root/'prebuilts/sdk/tools/linux';java=root/'prebuilts/jdk/jdk11/linux-x86/bin/java'
    sm=root/'prebuilts/extract-tools/common/smali'
    signer=sdk/'lib/apksigner.jar'
    test=root/'build/make/target/product/security'
    for n,h in [('baksmali','9b821ea330526f97231888402664b50617b81561e8b2d6bc21c55c358bc8440f'),
                ('smali','b8f790266a640a0de35391dc91fc12c7519ae4c5501f12496b138003fe4631ef')]:
        check(sha((sm/(n+'.jar')).read_bytes())==h,'Android tree compiler')
    def cert(apk):
        raw=run(java,'-jar',signer,'verify','--print-certs',apk)
        check(re.findall(r'Signer #\d+ certificate SHA-256 digest: ([0-9a-f]+)',raw)==[CERT],'AOSP test certificate')
    def disassemble(apk,out):
        run(java,'-Xmx768m','-jar',sm/'baksmali.jar','disassemble','--api','28','--jobs','1','--sequential-labels','-o',out,apk)
        return {p.relative_to(out).as_posix():sha(p.read_bytes()) for p in out.rglob('*.smali')}
    with tempfile.TemporaryDirectory(dir='/dev/shm',prefix='ctc-go-') as d:
        t=Path(d)
        a=t/'in.apk';a.write_bytes(data)
        cert(a)
        orig=t/'src'
        before=disassemble(a,orig)
        item=orig/FILE
        check(len(before)>1000 and item.is_file(),'class set')
        src=item.read_text()
        revised=patch(src)
        item.write_text(revised)
        classes=t/'classes.dex'
        run(java,'-Xmx768m','-jar',sm/'smali.jar','assemble','--api','28','--jobs','1',orig,'-o',classes)
        check(classes.read_bytes()[:8]==b'dex\n039\0','DEX format')
        result=t/'verify'
        after=disassemble(classes,result)
        check(before.keys()==after.keys(),'all classes present')
        changed=[k for k in before if before[k]!=after[k]]
        check(FILE in changed and len(changed)==9,'expected assembly output')
        # DEX omits trailing static_values which equal the VM default. For
        # those eight classes accept only typed zero-valued field initializers.
        defaults={}
        for name in sorted(set(changed)-{FILE}):
            a0=(orig/name).read_text().splitlines()
            a1=(result/name).read_text().splitlines()
            check(len(a0)==len(a1),'line count '+name)
            pairs=[(u,v) for u,v in zip(a0,a1) if u!=v]
            for u,v in pairs:
                check(u.startswith('.field ') and ' static ' in u and u==v+' = '+u.rsplit(' = ',1)[1],'field only '+name)
                key=v.rsplit(':',1)[1];val=u.rsplit(' = ',1)[1]
                check((key,val) in [('I','0x0'),('Z','false')] or (key.startswith(('L','[')) and val=='null'),'typed default '+name)
            defaults[name]=len(pairs)
        audited=(result/FILE).read_text()
        label=re.search(r'if-nez v0, (:cond_[0-9a-f]+)\n\n    const-string v0, ""\n\n    \1\n    const/4 v1, 0x2',audited)
        check(label and audited[:label.start()]+label[0].replace(label[1],':ctc_assistant_set')+audited[label.end():]==revised,'only one null fallback')
        unsigned=t/'unsigned.apk';aligned=t/'aligned.apk';signed=t/'signed.apk'
        def other(n):return not re.fullmatch(r'META-INF/(?:CERT\.(?:RSA|SF)|MANIFEST.MF)',n)
        with zipfile.ZipFile(a) as z,zipfile.ZipFile(unsigned,'x') as w:
            check(z.testzip() is None and [n for n in z.namelist() if n.endswith('.dex')]==['classes.dex'],'one DEX')
            for i in z.infolist():
                if not other(i.filename):continue
                entry=copy.copy(i);entry.extra=b''
                w.writestr(entry,classes.read_bytes() if i.filename=='classes.dex' else z.read(i.filename),compresslevel=9)
        run(sdk/'bin/zipalign','-f','4',unsigned,aligned)
        run(java,'-jar',signer,'sign','--key',test/'testkey.pk8','--cert',test/'testkey.x509.pem','--v1-signer-name','CERT','--v4-signing-enabled','false','--out',signed,aligned)
        cert(signed)
        run(sdk/'bin/zipalign','-c','4',signed)
        with zipfile.ZipFile(a) as x,zipfile.ZipFile(signed) as y:
            check(y.testzip() is None and set(filter(other,x.namelist()))==set(filter(other,y.namelist())),('APK entries',y.testzip(),list(set(filter(other,x.namelist()))^set(filter(other,y.namelist())))[:5]))
            for i in x.infolist():
                if not other(i.filename):continue
                check(i.compress_type==y.getinfo(i.filename).compress_type,'ZIP storage')
                check(y.read(i.filename)==(classes.read_bytes() if i.filename=='classes.dex' else x.read(i.filename)),i.filename)
        apk=signed.read_bytes()
        return apk,dict(original=ORIGINAL,current=sha(apk),source=SOURCE_HASH,signer=CERT,
            classes=len(after),changed=[FILE],omitted_default_fields=defaults,method='checkSettings()V',null_fallback='empty string',
            code_before=before[FILE],code_after=after[FILE],resources_identical=True)
if __name__=='__main__':
    src=Path(sys.argv[1])
    apk,report=build(src.read_bytes(),Path(os.environ['TOP12']))
    print(json.dumps(report,sort_keys=True))
    if len(sys.argv)==3:
        out=Path(sys.argv[2]);out.mkdir()
        (out/'TrebuchetQuickStepGo.apk').write_bytes(apk)
        (out/'report.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
