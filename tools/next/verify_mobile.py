"""Verify the local Weichi samples. Uses no phone, internet, or credentials."""
import hashlib,os,sys,subprocess,struct,zipfile,json,shutil,tempfile,argparse
from pathlib import Path
root=Path(__file__).resolve().parent
def check(v,n):
    if not v:raise ValueError(n)
def sha(p):
    with p.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def h(b):return hashlib.sha256(b).hexdigest()
def data(path):return json.loads((root/path).read_bytes())
def read_manifest():
    f=root/'SHA256SUMS.txt'
    paths=set()
    for line in f.read_text('utf8').splitlines():
        hv,path=line.split('  ',1)
        p=root/path
        check(path not in paths and p.resolve().is_relative_to(root) and not p.is_symlink() and p.is_file(),path)
        check(hv==sha(p),'Broken file '+path)
        paths.add(path)
    extra={x.relative_to(root).as_posix() for x in root.rglob('*') if x.is_file() and x!=f}-paths
    check(not extra,extra)
    print('PASS',len(paths),'files')
def main():
    opt=argparse.ArgumentParser()
    opt.add_argument('--runtime',action='store_true',help='Replay the embedded workload in PC QEMU (no network).')
    opt.add_argument('--extract-test',action='store_true',help='Compare app in read-only EROFS with arm64 APK, via fsck.erofs >=1.7.')
    opt.add_argument('--signatures',action='store_true',help='Use Android SDK apksigner.')
    a=opt.parse_args()
    read_manifest()
    paths={}
    for key,bits,machine,lib in [('armv7',1,40,'lib/armeabi-v7a/libweichi.so'),('arm64',2,183,'lib/arm64-v8a/libweichi.so'),('arm',1,40,'lib/armeabi-v7a/libctcvirt.so')]:
        m=data('Evidence/'+key+'.json')
        f=root/'APK'/m['apk']
        check(f.resolve().parent==root/'APK' and not m['permissions'] and m['sha256']==sha(f) and f.stat().st_size==m['bytes'],key)
        paths[key]=f
        with zipfile.ZipFile(f) as apk:
            check(lib in apk.namelist() and len(apk.namelist())==len(set(apk.namelist())) and not apk.testzip(),key)
            for n,value in m['contents'].items():check(h(apk.read(n))==value,n)
            b=apk.read(lib)
            check(b[:6]==b'\x7fELF'+bytes([bits,1]) and struct.unpack_from('<H',b,18)[0]==machine,lib)
            if key=='arm64':jni=h(b)
        if a.signatures:
            av=os.environ.get('APKSIGNER','apksigner')
            cmd=['java','-jar',av] if av.endswith('.jar') else [av]
            z=subprocess.check_output(cmd+['verify','--print-certs',str(f)],text=True)
            check('certificate SHA-256 digest: '+m['signer_sha256'] in z,key)
        print('PASS',f.name,['','ELF32','ELF64'][bits],m['package'])
    direct=data('Evidence/phone-armv7.json')
    lab=data('Evidence/phone-lab.json')
    for q,k in [(direct,'armv7'),(lab,'arm')]:
        check(q['passed'] and q['same_boot'] and q['removed'] and q['sha256']==sha(paths[k]),k)
    check(len(direct['checks'])==5 and direct['checks']==lab['checks'],'different answers')
    test=data('Evidence/apk01.json')
    index=data('Evidence/index.json')['inputs']
    check(sha(paths['arm64'])==index['root/system/app/Weichi/Weichi.apk']==test['arm64_apk'],'embedded arm64')
    check(sha(paths['arm'])==test['embedded'] and index['root/system/lib64/libweichi.so']==jni,'embedded JNI')
    check(test['positive']==284 and test['invalid']==9 and test['passed']==293,'reference')
    print('PASS recorded phone answers 5/5 and recorded host workload 293/293')
    if a.runtime or a.extract_test:
        with tempfile.TemporaryDirectory() as d:
            tmp=Path(d)
            with zipfile.ZipFile(paths['arm']) as z:
                for n in ['Image','guest.erofs']:
                    (tmp/n).write_bytes(z.read('assets/'+n))
                    check(sha(tmp/n)==index[n],n)
            shutil.copyfile(root/'Evidence/index.json',tmp/'index.json')
            if a.extract_test:
                unpack=tmp/'unpacked'
                subprocess.run([os.environ.get('FSCK_EROFS','fsck.erofs'),'--extract='+str(unpack),tmp/'guest.erofs'],check=True,timeout=120)
                for fn in ('system/app/Weichi/Weichi.apk','system/lib64/libweichi.so','init'):
                    check((unpack/fn).resolve().is_relative_to(unpack) and sha(unpack/fn)==index['root/'+fn],fn)
                print('PASS extracted APK + JNI + guest init')
            if a.runtime:
                subprocess.run([sys.executable,'-IB',root/'Source/tools/next/mobile_app/check_engine.py',tmp,'replay','96','150',paths['arm']],check=True,timeout=180)
                r=json.loads((tmp/'replay.json').read_bytes())
                for k in ('passed','positive','invalid','embedded','kernel','arm64_apk','guest','offset','seed'):
                    check(r[k]==test[k],k)
                def sequence(log):
                    return [s.split(' ',1)[1] for s in log.read_text().splitlines() if ' WEICHI ' in s]
                check(sequence(tmp/'replay.log')==sequence(root/'Evidence/apk01.log'),'answers')
                print('PASS replay matches the original answers')
if __name__=='__main__':main()
