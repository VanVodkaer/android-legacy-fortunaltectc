# SPDX-License-Identifier: Apache-2.0
"""Guard the initial signal icon list in our LineageOS 19.1 SystemUI build."""
from pathlib import Path
import os,sys,hashlib,re,subprocess as sp,tempfile,zipfile,shutil,json,copy
ORIGINAL='47c56dc00e412be3ac9a63e6e931a8413104d8b9e6d4ccb31cc82a6a3e1d8433'
CERT='c8a2e9bccf597c2fb6dc66bee293fc13f2fc47ec77bc6b2b0d52c11f51192ab8'
FILE='com/android/systemui/qs/QuickStatusBarHeader.smali'
SOURCE='frameworks/base/packages/SystemUI/src/com/android/systemui/qs/QuickStatusBarHeader.java'
SOURCE_HASH='95caab5fab6e9ec35593c70e6d2c77383b7d02cec37558e62f07629a0f1cea50'
def check(v,msg):
    if not v:raise ValueError(msg)
def sha(data):return hashlib.sha256(data).hexdigest()
def run(*cmd):
    p=sp.run(cmd,capture_output=True,timeout=160)
    check(not p.returncode,p.stderr.decode('utf8','replace')[-900:])
    return p.stdout.decode('utf8','replace')
def patch(s):
    start=s.index('.method public constructor <init>(Landroid/content/Context;Landroid/util/AttributeSet;)V')
    end=s.index('.end method',start)
    method=s[start:end]
    anchor='    .line 121\n    const-class p1, Lcom/android/systemui/plugins/ActivityStarter;'
    check(method.count(anchor)==1 and 'mRssiIgnoredSlots' not in method,'original constructor')
    ins='    invoke-static {}, Ljava/util/Collections;->emptyList()Ljava/util/List;\n\n    move-result-object p1\n\n    iput-object p1, p0, Lcom/android/systemui/qs/QuickStatusBarHeader;->mRssiIgnoredSlots:Ljava/util/List;\n\n'
    return s[:start]+method.replace(anchor,ins+anchor)+s[end:]
def build(data,root):
    check(os.getuid()!=0 and sha(data)==ORIGINAL,'SystemUI input')
    source=(root/SOURCE).read_bytes()
    check(sha(source)==SOURCE_HASH and b'private List<String> mRssiIgnoredSlots;' in source,'pinned source')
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
        run(java,'-Xmx1600m','-jar',sm/'baksmali.jar','disassemble','--api','28','--jobs','2','--sequential-labels','-o',out,apk)
        return {p.relative_to(out).as_posix():sha(p.read_bytes()) for p in out.rglob('*.smali')}
    with tempfile.TemporaryDirectory(dir='/dev/shm',prefix='ctc-sysui-') as d:
        t=Path(d)
        a=t/'in.apk';a.write_bytes(data)
        cert(a)
        orig=t/'src'
        with zipfile.ZipFile(a) as z:
            d0=z.read('classes.dex');d1=z.read('classes2.dex')
        check(sha(d0)=='56a7e1cd3110f27ca54fa5aabad73fc3ff385ad98efc3fd9257b63fbfbca2652' and sha(d1)=='9642c9e4b9c0298175aa27f06a3486394bec9b10baf8dbcf96e8e3d93c4e9dbc','exact dex files')
        primary=t/'primary.dex';primary.write_bytes(d0)
        before=disassemble(primary,orig)
        item=orig/FILE
        check(len(before)>1000 and item.is_file(),'class set')
        src=item.read_text()
        revised=patch(src)
        item.write_text(revised)
        classes=t/'classes.dex'
        run(java,'-Xmx1600m','-jar',sm/'smali.jar','assemble','--api','28','--jobs','2',orig,'-o',classes)
        check(classes.read_bytes()[:8]==b'dex\n039\0','DEX format')
        result=t/'verify'
        after=disassemble(classes,result)
        check(before.keys()==after.keys(),'all classes present')
        changed=[k for k in before if before[k]!=after[k]]
        check(FILE in changed and len(changed)<len(before),'expected assembly output')
        # DEX omits trailing static_values which equal the VM default. For
        # these classes accept only typed zero-valued field initializers.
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
        check(audited==revised,'only one constructor change')
        unsigned=t/'unsigned.apk';aligned=t/'aligned.apk';signed=t/'signed.apk'
        def other(n):return not re.fullmatch(r'META-INF/(?:CERT\.(?:RSA|SF)|MANIFEST.MF)',n)
        with zipfile.ZipFile(a) as z,zipfile.ZipFile(unsigned,'x') as w:
            check(z.testzip() is None and [n for n in z.namelist() if n.endswith('.dex')]==['classes.dex','classes2.dex'],'both DEX files')
            for i in z.infolist():
                if not other(i.filename):continue
                entry=copy.copy(i);entry.extra=b''
                w.writestr(entry,classes.read_bytes() if i.filename=='classes.dex' else z.read(i.filename),compresslevel=9)
        run(sdk/'bin/zipalign','-f','4',unsigned,aligned)
        run(java,'-jar',signer,'sign','--key',test/'platform.pk8','--cert',test/'platform.x509.pem','--v1-signer-name','CERT','--v4-signing-enabled','false','--out',signed,aligned)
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
            classes=len(after),changed=[FILE],omitted_default_fields=defaults,method='QuickStatusBarHeader.<init>',null_fallback='empty list',secondary_dex=sha(d1),
            code_before=before[FILE],code_after=after[FILE],resources_identical=True)
if __name__=='__main__':
    src=Path(sys.argv[1])
    apk,report=build(src.read_bytes(),Path(os.environ['TOP12']))
    print(json.dumps(report,sort_keys=True))
    if len(sys.argv)==3:
        out=Path(sys.argv[2]);out.mkdir()
        (out/'SystemUI.apk').write_bytes(apk)
        (out/'report.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
