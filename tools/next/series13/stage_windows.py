"""Assemble the local desktop-only Android 13 runtime. No phone tools are used."""
from pathlib import Path
import hashlib,os,sys,shutil,json,subprocess
lab=Path(os.environ['CTC_LEGACY_LAB'])
release=Path(os.environ['CTC_LAB13_OUTPUT'])
here=Path(__file__).resolve().parent
wsl=Path(os.environ['CTC_WSL_SETTINGS'])
expected={
 'Image': [37235200,'8eb2619418d527c6ddf10747cfedf16700cd805725b5b740a09ad6c68e9ec53e'],
 'system.ext4':[1863499776,'34d7ddd93dc0f6a86e8ca4a9a19cd29a5c6b562350990dc896f3d28577ed6543'],
 'first.gz':[1361186,'32f2c306ba86e2fbb3f714f3993e473e0b4e362071e18fc79950274b78912bbe'],
 'vendor.ext4':[134217728,'f1685363d3e857ae94224f812b46312764013ae940860970128f40594cd7a7bc']}
files=['backend','bridge','frame','guest','smoke','tempdisk','test_config','test_power','viewer','wake']
launcher=b'@echo off\r\nsetlocal\r\ncd /d "%~dp0Window"\r\npython -IB -X utf8 viewer.py\r\nif errorlevel 1 pause\r\n'
def check(b,label):
    if not b:raise ValueError(label)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def write(p,d):
    check(not p.is_symlink() and p.resolve()==p,'destination')
    if not p.exists():
        with p.open('xb') as f:f.write(d)
    check(p.read_bytes()==d,str(p))
def images():
    root=release/'Images'
    check(root.is_dir() and root.resolve()==root and os.name=='nt','Windows image directory')
    for name in expected:
        dst=root/name
        check(dst.resolve()==dst and not dst.is_symlink(),'unsafe destination')
        if not dst.exists():
            check(name!='system.ext4','provide pre-verified local system')
            source=(wsl/'k515/out04/arch/arm64/boot/Image' if name=='Image' else lab/'vendor26'/name)
            check(sha(source)==expected[name][1],'origin '+name)
            with source.open('rb') as a,dst.open('xb') as b:shutil.copyfileobj(a,b,2**20)
        check([dst.stat().st_size,sha(dst)]==expected[name],name)
        print('OK',name,dst.stat().st_size,flush=True)
    check(set(f.name for f in root.iterdir())==set(expected),'unexpected file')
def window(stage):
    check(stage.resolve()==stage and stage.is_dir() and os.name=='nt','local window destination')
    dest=stage/'Window'
    dest.mkdir(exist_ok=True)
    for n in files:
        a=here/'window'/(n+'.py')
        write(dest/a.name,a.read_bytes())
    write(dest/'manifest.json',(json.dumps(expected,indent=2,sort_keys=True)+'\n').encode())
    write(stage/'launch.cmd',launcher)
    print('Window',dest)
if __name__=='__main__':
    check(len(sys.argv)==2,'action')
    cmd=sys.argv[1]
    if cmd=='images':images()
    elif cmd=='release':images();window(release)
    elif cmd.startswith('smoke') and len(cmd)==7 and cmd[-2:].isdigit():
        dest=lab/('window-'+cmd)
        dest.mkdir()
        window(dest)
    else:raise ValueError('action')

