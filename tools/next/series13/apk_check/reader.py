"""Read manifest/API level and native ABI inventory. Never loads an APK or any of its libraries."""
from pathlib import Path, PurePosixPath
from functools import lru_cache
import zipfile,struct,re,shutil,tempfile
NO=0xffffffff
NS='http://schemas.android.com/apk/res/android'
TARGETS=[
    ('phone','SM-G5309W · Android 11',30,('armeabi-v7a','armeabi')),
    ('arm32','Android 12L · 32 位实验',32,('armeabi-v7a','armeabi')),
    ('arm64','Android 12L · 双架构实验',32,('arm64-v8a','armeabi-v7a','armeabi')),
    ('a13','Android 13 · 双架构实验',33,('arm64-v8a','armeabi-v7a','armeabi'))]
ELF={'arm64-v8a':(2,183),'armeabi-v7a':(1,40),'armeabi':(1,40),
     'x86':(1,3),'x86_64':(2,62),'riscv64':(2,243),'mips':(1,8),'mips64':(2,8)}
def need(condition,message='无法读取编译后的 Android 清单'):
    if not condition:raise ValueError(message)
def s32(buf,offset):return struct.unpack_from('<I',buf,offset)[0]
def s16(buf,offset):return struct.unpack_from('<H',buf,offset)[0]
def strings(data,header):
    need(header>=28)
    count,styles,flags,chars,end=struct.unpack_from('<IIIII',data,8)
    need(header+4*(count+styles)<=chars<=len(data) and count<=500000)
    bound=end or len(data)
    need(chars<=bound<=len(data))
    def length(p,unit):
        need(p+unit<=bound)
        mask=(1<<(unit*8-1))
        n=data[p] if unit==1 else s16(data,p)
        p+=unit
        if n&mask:
            need(p+unit<=bound)
            n=((n-mask)<<(unit*8))+(data[p] if unit==1 else s16(data,p))
            p+=unit
        return n,p
    @lru_cache(4096)
    def get(index):
        if index==NO:return None
        need(index<count)
        p=chars+s32(data,header+4*index)
        if flags&256:
            _,p=length(p,1)
            size,p=length(p,1);codec='utf-8';unit=1
        else:
            chars16,p=length(p,2);size=chars16*2;codec='utf-16-le';unit=2
        need(p+size+unit<=bound and size<=1048576)
        return bytes(data[p:p+size]).decode(codec,errors='replace')
    return get
def axml(buf):
    need(8<=len(buf)<=12*1024*1024)
    root,header,total=struct.unpack_from('<HHI',buf)
    need(root==3 and 8<=header<=total==len(buf),'需要 Android 编译后的 APK，源码清单与 AAB 暂不支持')
    p=header;pool=None;path=[];closed=False;records=0
    while p<total:
        need(p+8<=total)
        kind,head,size=struct.unpack_from('<HHI',buf,p)
        need(8<=head<=size and p+size<=total)
        data=memoryview(buf)[p:p+size];p+=size;records+=1
        need(records<=200000)
        if kind==1:
            need(pool is None)
            pool=strings(data,head)
        elif kind==0x102:
            need(pool and not closed and head>=16 and head+20<=size and len(path)<128)
            tag=pool(s32(data,head+4))
            need(tag and len(tag)<256 and (path or tag=='manifest'))
            rel,step,num=struct.unpack_from('<HHH',data,head+8)
            start=head+rel
            need(rel>=20 and step>=20 and start+num*step<=size)
            path.append(tag)
            if tuple(path) not in {('manifest',),('manifest','uses-sdk'),('manifest','uses-split'),('manifest','application')}:
                continue
            attrs={}
            for i in range(num):
                k=start+step*i
                ns,name,raw,vs,_,typ,v=struct.unpack_from('<IIIHBBI',data,k)
                need(8<=vs<=step-12)
                ns=pool(ns);key=pool(name)
                need(key and len(key)<256)
                if ns not in (NS,None):continue
                if ns is None and key not in ('package','split','configForSplit'):continue
                if ns==NS and key in ('package','split'):continue
                if typ==3:value=pool(v)
                elif typ==18:value=bool(v)
                elif typ in (16,17):value=v
                else:value=pool(raw) if raw!=NO else '?'
                if key in attrs:raise ValueError('清单存在重复属性')
                attrs[key]=value
            yield tag,attrs
        elif kind==0x103:
            need(pool and path and head>=16 and head+8<=size and path[-1]==pool(s32(data,head+4)))
            path.pop()
            if not path:closed=True
    need(closed and not path and p==total)
def sdk(value):
    try:
        if type(value) is int and 0<=value<=100000:return value
        if isinstance(value,str) and re.fullmatch('[0-9]{1,5}',value):return int(value)
    except ValueError:pass
    return None
def lite_manifest(blob):
    model={}
    for tag,a in axml(blob):
        if tag=='manifest':
            model=dict(package=a.get('package'),version=str(a.get('versionName','')),code=str(a.get('versionCode','')),
                       split=str(a.get('split','')),base_for=str(a.get('configForSplit','')),
                       min=1,target=1,needs_splits=bool(a.get('isSplitRequired') or a.get('requiredSplitTypes')),dependencies=[],declared_sdk=False,
                       use32=bool(a.get('use32bitAbi')),feature=bool(a.get('isFeatureSplit')))
        elif tag=='uses-sdk':
            need(not model['declared_sdk'],'多个 uses-sdk 声明，无法判断')
            model.update(min=sdk(a.get('minSdkVersion',1)),target=sdk(a.get('targetSdkVersion',a.get('minSdkVersion',1))),declared_sdk=True)
        elif tag=='uses-split':
            if a.get('name'):model['dependencies'].append(str(a['name']))
        elif tag=='application':
            model['needs_splits']=model['needs_splits'] or bool(a.get('isSplitRequired') or a.get('requiredSplitTypes'))
            model['use32']=model['use32'] or bool(a.get('use32bitAbi'))
    need(isinstance(model.get('package'),str) and re.fullmatch(r'[A-Za-z0-9_.]{1,256}',model['package']),'未读到合法包名')
    return model
def read_apk(z,name):
    files=z.infolist()
    need(len(files)<=200000,'APK 条目过多，未读取')
    manifest=[x for x in files if x.filename=='AndroidManifest.xml']
    need(len(manifest)==1,'没有找到唯一的 AndroidManifest.xml')
    m=manifest[0]
    need(m.file_size<=12*1024*1024 and m.compress_type in [0,8],'清单过大或使用了不支持的压缩方式')
    model=lite_manifest(z.read(m))
    libs={};issues=[];seen=set();dex=False
    for x in files:
        if re.fullmatch(r'classes(?:\d+)?\.dex',x.filename):dex=True
        match=re.fullmatch(r'lib/([a-zA-Z0-9_-]{1,32})/([^/\\]+\.so)',x.filename)
        if not match:continue
        abi,lib=match.groups()
        need(len(seen)<2048,'原生库太多，无法完整检查')
        if x.filename in seen:issues.append('同名原生库重复')
        seen.add(x.filename)
        libs[abi]=libs.get(abi,0)+1
        if x.flag_bits&1 or x.compress_type not in [0,8]:
            issues.append('存在无法读取的原生库')
            continue
        with z.open(x) as fp:header=fp.read(20)
        if len(header)<20 or header[:4]!=b'\x7fELF' or header[5]!=1:
            issues.append('存在不符合 ELF 格式的 .so')
        elif abi in ELF and (header[4],s16(header,18))!=ELF[abi]:
            issues.append('检测到库目录和 ELF 架构不一致')
    model.update(name=name,libs=libs,issues=sorted(set(issues)),dex=dex)
    return model
def load(path):
    path=Path(path)
    need(path.is_file() and not path.is_symlink(),'请选择一个本地 APK 文件')
    need(path.stat().st_size<4*1024**3,'暂不读取 4 GiB 以上的文件')
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if 'AndroidManifest.xml' in names:return [read_apk(z,path.name)]
        nested=[x for x in z.infolist() if x.filename.lower().endswith('.apk')]
        need(nested,'找不到 APK 清单或分包，暂不支持 AAB、加密包和损坏的压缩包')
        need(len(nested)<=96 and sum(x.file_size for x in nested)<=768*1024**2,'分包超过 96 个或解压后超过 768 MiB，请仅选择对应设备的分包')
        parts=[]
        for entry in nested:
            need(not (entry.flag_bits&1) and entry.compress_type in (0,8),'暂不支持加密分包或特殊压缩')
            with tempfile.SpooledTemporaryFile(max_size=8*1024**2) as f:
                with z.open(entry) as x:shutil.copyfileobj(x,f,512*1024)
                need(f.tell()==entry.file_size)
                f.seek(0)
                with zipfile.ZipFile(f) as sub:parts.append(read_apk(sub,PurePosixPath(entry.filename).name))
        return parts
def analyze(parts):
    need(len(parts)>0,'没有 APK')
    base=[p for p in parts if not p['split']]
    root=base[0] if base else parts[0]
    groups={(p['package'],p['code']) for p in parts}
    notes=[];block=[]
    if len(groups)!=1:block.append('包含多组包名或版本，请单独选择同一版本')
    if len(base)>1:block.append('包含多个主包或不同设备的安装方案，需要分别查看')
    if not base:block.append('只有分包，缺少主 APK')
    splits={p['split'] for p in parts if p['split']}
    if len(parts)==1 and root['needs_splits']:block.append('主包声明需要配套分包')
    if len(splits)<len(parts)-len(base):block.append('存在同名分包，无法确定安装组合')
    for p in parts:
        if any(k not in splits for k in p['dependencies']):block.append('缺少清单中声明的依赖分包')
        if p['base_for'] and p['base_for'] not in splits:block.append('缺少功能模块')
        block+=p['issues']
    if root['min'] is None:block.append('最低系统版本无法解析，可能是预览版要求')
    if len(parts)>1:notes.append('展示所含 APK 的架构并集，语言、密度和功能分包还需匹配')
    if root['needs_splits']:notes.append('主 APK 声明了配套分包要求')
    if root['use32']:notes.append('清单要求 32 位进程')
    libs={}
    for part in parts:
        for k,v in part['libs'].items():libs[k]=libs.get(k,0)+v
    if not libs:notes.append('标准 lib 目录没有 .so，无法判断运行时下载或动态加载的代码')
    if not libs and not any(p['dex'] for p in parts):block.append('未发现应用代码，可能是资源包或缺少主包')
    block=list(dict.fromkeys(block))
    def compare(title,api,abis):
        a=list(abis[1:] if root['use32'] and abis[0]=='arm64-v8a' else abis)
        abi=next((i for i in a if i in libs),None)
        if block:return dict(status='unknown',text='需核对安装包',detail=block[0])
        if api<root['min']:return dict(status='sdk',text='系统版本过低',detail='最低需要 API '+str(root['min']))
        if not libs:return dict(status='neutral',text='未见架构限制',detail='清单允许，未见标准原生库')
        if not abi:
            if set(libs)=={'arm64-v8a'}:return dict(status='abi',text='仅有 ARM64 库',detail='这个目标只接受 32 位 ARM 库')
            return dict(status='abi',text='架构不匹配',detail='找不到 '+a[0]+' 适用的库')
        return dict(status='match',text='架构及版本匹配',detail='首选 '+abi+' · '+str(libs[abi])+' 个库')
    targets={key:dict(title=title,api=api,**compare(title,api,abis)) for key,title,api,abis in TARGETS}
    rec={'match':'这份包通过了手机的架构和版本初筛。','neutral':'可以优先考虑此版本，还要确认安装包是否完整。',
         'sdk':'找支持 Android 11（API 30）或更早版本的发行版。','abi':'优先找 armeabi-v7a 或包含 32 位 ARM 库的通用版。',
         'unknown':'补齐同一版本的主包和分包后再核对。'}[targets['phone']['status']]
    if targets['phone']['status']=='sdk' and libs and not any(i in libs for i in ('armeabi-v7a','armeabi')):rec+=' 同时需要 32 位 ARM 库。'
    if targets['phone']['status']=='unknown' and not any('分包' in k or '主包' in k for k in block):rec='请核对开发者发布的完整原版 APK。'
    return dict(package=root['package'],version=root['version'],version_code=root['code'],min_sdk=root['min'],target_sdk=root['target'],
                libraries=libs,parts=len(parts),targets=targets,recommendation=rec,limits=block+notes,
                caveat='仅核对包结构、最低系统版本及原生库架构。签名、设备特性、依赖和实际运行需另行验证。')
def inspect_all(paths):
    parts=[]
    for p in paths:parts+=load(p)
    return analyze(parts)

