"""Offline regression tests. No APK is executed or installed."""
from pathlib import Path
import sys,json,zipfile,io,struct,tempfile,hashlib,subprocess as sp
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from reader import analyze,inspect_all,lite_manifest,NS,NO
def expect(good,where):
    if not good:raise RuntimeError(where)
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def fake(split='',minimum=26,required=False,abi='',utf8=True,package='org.ctclab.example',ver=1,elf_abi=None):
    # Small structural fixtures. No runnable DEX or loadable native code is created.
    def pack(t,*v):return struct.pack('<'+t,*v)
    strings=[]
    def ix(s):
        if s is None:return NO
        if s not in strings:strings.append(s)
        return strings.index(s)
    def tag(name,fields):
        a=bytearray()
        for ns,key,v in fields:
            if type(v)is bool:t=18;u=NO if v else 0
            elif type(v)is int:t=16;u=v
            else:t=3;u=ix(v)
            a+=pack('IIIHBBI',ix(ns),ix(key),NO,8,0,t,u)
        start=pack('HHIIIII6H',258,16,36+len(a),1,NO,NO,ix(name),20,20,len(fields),0,0,0)+a
        end=pack('HHIIIII',259,16,24,1,NO,NO,ix(name))
        return start,end
    manifest,close=tag('manifest',[(None,'package',package),(NS,'versionCode',ver)]+([(None,'split',split)] if split else []))
    api,apic=tag('uses-sdk',[(NS,'minSdkVersion',minimum),(NS,'targetSdkVersion',36)])
    app,appc=tag('application',[(NS,'isSplitRequired',required)])
    offsets=b'';data=b''
    for s in strings:
        offsets+=pack('I',len(data))
        if utf8:data+=pack('BB',len(s),len(s.encode()))+s.encode()+b'\0'
        else:data+=pack('H',len(s))+s.encode('utf-16-le')+b'\0\0'
    data+=b'\0'*((-len(data))%4)
    start=28+len(offsets)
    table=pack('HHIIIIII',1,28,start+len(data),len(strings),0,256 if utf8 else 0,start,0)+offsets+data
    blob=table+manifest+api+apic+app+appc+close
    result=io.BytesIO()
    with zipfile.ZipFile(result,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('AndroidManifest.xml',pack('HHI',3,8,len(blob)+8)+blob)
        if not split:z.writestr('classes.dex',b'fixture')
        if abi:
            bits,machine={'arm64-v8a':(2,183),'armeabi-v7a':(1,40),'x86':(1,3),'armeabi':(1,40)}[elf_abi or abi]
            z.writestr('lib/'+abi+'/libexample.so',b'\x7fELF'+bytes([bits,1,1])+bytes(9)+pack('HH',3,machine))
    return result.getvalue()
def cases():
    count=0
    with tempfile.TemporaryDirectory() as td:
        td=Path(td)
        def one(label,expected,*blobs,outer=False):
            nonlocal count
            paths=[]
            if outer:
                outer_file=td/(label+'.apks')
                with zipfile.ZipFile(outer_file,'w') as z:
                    for i,b in enumerate(blobs):z.writestr('splits/item'+str(i)+'.apk',b)
                paths=[outer_file]
            else:
                for i,b in enumerate(blobs):
                    f=td/(label+str(i)+'.apk');f.write_bytes(b);paths.append(f)
            r=inspect_all(paths)
            got=[q['status'] for q in r['targets'].values()]
            expect(got==expected,(label,got))
            count+=1
        arm32=fake(abi='armeabi-v7a');arm64=fake(abi='arm64-v8a')
        block=['unknown']*4;match=['match']*4
        one('armv7',match,arm32)
        one('legacy',match,fake(abi='armeabi',utf8=False))
        one('aarch64',['abi','abi','match','match'],arm64)
        one('x86',['abi']*4,fake(abi='x86'))
        one('neutral',['neutral']*4,fake())
        one('sdk31',['sdk','neutral','neutral','neutral'],fake(minimum=31,utf8=False))
        one('sdk33',['sdk','sdk','sdk','neutral'],fake(minimum=33))
        one('sdk34',['sdk']*4,fake(minimum=34))
        one('sdk33_arm64',['sdk','sdk','sdk','match'],fake(minimum=33,abi='arm64-v8a'))
        one('sdk33_armv7',['sdk','sdk','sdk','match'],fake(minimum=33,abi='armeabi-v7a'))
        one('sdk33_x86',['sdk','sdk','sdk','abi'],fake(minimum=33,abi='x86'))
        one('sdk30',['neutral']*4,fake(minimum=30))
        one('preview',block,fake(minimum='Preview'))
        one('elf_mismatch',block,fake(abi='armeabi-v7a',elf_abi='arm64-v8a'))
        master=fake(required=True)
        split=fake(split='config.armeabi_v7a',abi='armeabi-v7a')
        s64=fake(split='config.arm64_v8a',abi='arm64-v8a')
        one('base_missing',block,split)
        one('split_missing',block,master)
        one('master_and_split',match,master,split)
        one('bundle',match,master,split,s64,outer=True)
        one('bundle64',['abi','abi','match','match'],master,s64,outer=True)
        one('different_versions',block,master,fake(split='config.xx',ver=2))
        one('different_apps',block,master,fake(split='config.xx',package='org.ctclab.other'))
        one('two_base',block,arm32,arm64,outer=True)
        one('duplicate_split',block,master,s64,s64)
        f=td/'empty.zip'
        with zipfile.ZipFile(f,'w') as z:z.writestr('readme.txt',b'no packages')
        try:inspect_all([f])
        except ValueError:count+=1
        else:raise ValueError('empty')
    print('结构样例通过',count)
def actual():
    ref=root/'Evidence/aapt.json'
    expected=json.loads(ref.read_bytes())
    count=0
    for q in expected['cases']:
        p=(root/q['path']).resolve()
        if not p.is_file():continue
        expect(digest(p)==q['sha256'],p.name+' 已变化')
        r=inspect_all([p])
        expect(r==q['result'],p.name)
        expect([r['package'],r['min_sdk'],r['target_sdk'],sorted(r['libraries'])]==q['aapt'],p.name+' AAPT')
        count+=1
    print('实际 APK 与 AAPT 记录一致',count,'/',len(expected['cases']),'。仅复查仍在本机的样本。')
def main():
    manifest=root/'SHA256SUMS.txt'
    if manifest.is_file():
        for line in manifest.read_text(encoding='utf8').splitlines():
            h,k=line.split('  ',1)
            p=root/k
            expect(p.resolve().is_relative_to(root) and p.is_file() and not p.is_symlink() and digest(p)==h,k)
    cases()
    if (root/'Evidence/aapt.json').is_file():actual()
if __name__=='__main__':main()

