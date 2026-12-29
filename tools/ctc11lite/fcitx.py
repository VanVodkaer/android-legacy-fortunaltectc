"""Verify an unchanged F-Droid package, including its ABI and built-in dictionary.
These files are ordinary system applications, never privileged or platform-signed.
"""
from pathlib import Path
import json,zipfile,os,re,subprocess as sp,hashlib,tempfile
from bootimage import ROOT,require,sha256
signer='e4db1e9edff13629d07de4bbf8165fe9bd8557ab55092672da8e40dbe484ecd7'
display_version='0.1.3-0-g048f581c'
package='org.fcitx.fcitx5.android'
component=package+'/.input.FcitxInputMethodService'
profiles={
    'arm':(111,'armeabi-v7a','0551b80a2d04150e68e1e923192368a9aa54f83e1715183a8197d9db94bd5219',1,40),
    'arm64':(112,'arm64-v8a','8e5de1036aea1f55895b39b4fc25a2d563e7b0663fa2708c86598f81768b106d',2,183),
}
def get(arch,directory=None):
    d=Path(directory) if directory else ROOT/'work/fcitx'
    code,abi,h,bits,machine=profiles[arch]
    j=json.loads((d/'verified-metadata.json').read_text(encoding='utf-8'))[h]
    metadata=j['manifest']
    path=d/(package+'_'+str(code)+'.apk')
    require(j['file']['name']=='/'+path.name and j['file']['sha256']==h and
            j['file']['size']==path.stat().st_size and sha256(path.read_bytes())==h,'F-Droid binary')
    require(metadata['versionName']==display_version and metadata['versionCode']==code and
        metadata['nativecode']==[abi] and metadata['signer']['sha256']==[signer],'F-Droid version/signer')
    library={}
    with zipfile.ZipFile(path) as z:
        require(not z.testzip() and len(z.namelist())==len(set(z.namelist())),'bad apk')
        for n in z.namelist():
            if n.startswith('lib/'):
                name=n.split('/')[-1]
                require(re.fullmatch(r'lib[A-Za-z0-9_+.-]+\.so',name) and n=='lib/'+abi+'/'+name,'mixed ABI')
                obj=z.read(n)
                require(obj[:4]==b'\x7fELF' and obj[4]==bits and obj[5]==1 and
                    int.from_bytes(obj[18:20],'little')==machine,'native library format')
                library[name]=obj
        datafiles=['assets/usr/share/libime/'+n for n in ('zh_CN.lm','sc.dict','zh_CN.lm.predict')]
        require(all(z.getinfo(k).file_size>500000 for k in datafiles),'Chinese language model')
        require('assets/usr/share/fcitx5/addon/pinyin.conf' in z.namelist() and
            {'libnative-lib.so','libpinyin.so','libIMEPinyin.so','libandroidfrontend.so'}<=set(library) and len(library)==24,'pinyin')
    report=dict(package=package,component=component,provider='https://f-droid.org/repo/'+path.name,
        version_code=code,version_name=display_version,abi=abi,signer=signer,apk=h,
        size=path.stat().st_size,libraries={n:sha256(data) for n,data in library.items()},
        dict_assets=datafiles,source_sha256=j['src']['sha256'],privileged=False)
    return path,library,report
def mkdir(im,target,template,td):
    im.pathcheck(target)
    require(not im.exists(target),'existing directory')
    ctx=td/'context'
    ctx.write_bytes(im.meta(template)[-1])
    ops=['mkdir '+target,'sif '+target+' mode 040755','sif '+target+' uid 0','sif '+target+' gid 0',
         'ea_set -f '+str(ctx)+' '+target+' security.selinux']
    ops+=['sif '+target+' '+k+' 0x495c0780' for k in ('atime','ctime','mtime','crtime')]
    im.modify(ops)
    require(im.ls(str(Path(target).parent))[Path(target).name][:3]==('040755','0','0'),'directory ownership')
    check=td/'readback'
    im.cmd(f'ea_get -f {check} {target} security.selinux')
    require(check.read_bytes()==ctx.read_bytes(),'directory label')
def add_keyboard(im,arch,directory=None):
    p,library,r=get(arch,directory)
    base='/system/product/app'
    template=base+'/LatinIME/LatinIME.apk'
    require(im.meta(template)==('100644','0','0',b'u:object_r:system_file:s0\0'),'unexpected base app label')
    dest=base+'/Fcitx5'
    with tempfile.TemporaryDirectory(dir=im.path.parent) as tmp:
        for node in (dest,dest+'/lib',dest+'/lib/'+arch):
            mkdir(im,node,template,Path(tmp))
    im.replace(dest+'/Fcitx5.apk',p.read_bytes(),template)
    for n,lib in sorted(library.items()):
        im.replace(dest+'/lib/'+arch+'/'+n,lib,template)
    verify_ime(im,r)
    return r
def verify_ime(im,r):
    folder='/system/product/app/Fcitx5'
    require(sha256(im.read(folder+'/Fcitx5.apk'))==r['apk'],'APK lost signature bytes')
    arch='arm' if r['abi']=='armeabi-v7a' else 'arm64'
    local=folder+'/lib/'+arch
    require(set(im.ls(local))==set(r['libraries']) and set(im.ls(folder+'/lib'))=={arch},'extra native code')
    for n,h in r['libraries'].items():
        require(sha256(im.read(local+'/'+n))==h,'lib readback')
if __name__=='__main__':
    for arch in profiles:
        path,lib,r=get(arch)
        print(path.name,r['abi'],r['size'],len(lib),r['apk'])

