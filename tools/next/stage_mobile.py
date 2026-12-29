"""Local-only, whitelist staging of three demonstration packages, source and measurements."""
from pathlib import Path
import json,hashlib,shutil,os,subprocess as sp,sys
lab=Path(os.environ['LAB'])
host=lab/'mobile64'
here=Path(__file__).resolve().parent
win=here.parents[1]
dst=host/sys.argv[1]
assert dst.name.startswith('publish') and dst.parent==host
dst.mkdir()
e=dst/'Evidence'
s=dst/'Source'
apk=dst/'APK'
def sha(f):
    with f.open('rb') as a:return hashlib.file_digest(a,'sha256').hexdigest()
def put(f,p):
    assert f.is_file() and not f.is_symlink() and not p.exists(),(f,p)
    p.parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(f,p)
    assert sha(f)==sha(p)
def bundle(folder,file):
    sp.run(['tar','-C',folder,'--sort=name','--numeric-owner','--owner=0','--group=0','--mtime=@0','-cf',file,'.'],check=True)
for name,epoch in [('arm','w02'),('arm64','w02'),('armv7','w04')]:
    d=host/epoch/name
    info=json.loads((d/'app.json').read_bytes())
    assert info['abi']==name and sha(d/info['apk'])==info['sha256'] and info['permissions']==[]
    put(d/info['apk'],apk/info['apk'])
    put(d/'app.json',e/(name+'.json'))
    put(d/'AndroidManifest.xml',s/'Manifests'/(name+'.xml'))
for name,d in [('armv7','w04/run01'),('lab','w02/run03')]:
    src=win/'work/mobile64'/d
    obj=json.loads((src/'result.json').read_bytes())
    report={k:v for k,v in obj.items() if k in ['when','passed','removed','same_boot','sha256','checks','events','tests']}
    assert report['passed'] and len(report['checks'])==5
    (e/('phone-'+name+'.json')).write_text(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    for h in ('32','63'):
        put(src/('value'+h+'.png'),e/(name+'-'+h+'.png'))
for f in ['pc01.json','pc01.log','apk01.json','apk01.log','index.json']:
    put(host/'ui02'/f,e/f)
put(here/'verify_mobile.py',dst/'verify_mobile.py')
for n in ('mobile_init.c','mobile_rootfs.py','android64.c','build_mobile_qemu.sh','build_mobile_kernel.sh','arm32_packages.py','ubuntu_vm.py'):
    put(here/n,s/'tools/next'/n)
put(here.parent/'bootimage.py',s/'tools/bootimage.py')
for n in ('build.py','check_engine.py','shared/Main.java','shared/Bits.java','arm/Runner.java','armv7/Runner.java','armv7/metric.c',
          'arm64/Engine.java','arm64/metric.c','arm64/Runner.java','res/drawable/mark.xml'):
    put(here/'mobile_app'/n,s/'tools/next/mobile_app'/n)
# The discarded standalone probe is never read on the application path.
recipe=s/'tools/next/mobile_rootfs.py'
b=recipe.read_bytes()
orig=b"    shutil.copyfile(host/'probe/lp64',fs/'lp64')"
assert b.count(orig)==1
recipe.write_bytes(b.replace(orig,b"    if app: (fs/'lp64').touch()  # discarded before packaging\n    else:"+orig.lstrip().replace(b'shutil',b' shutil')))
for n in ('COPYING','COPYING.LIB','LICENSE'):
    put(host/'qemu-8.2.2'/n,s/'QEMU'/n)
put(host/'sources-armhf.json',s/'QEMU/sources-armhf.json')
for f in (host/'sources').rglob('*'):
    assert not f.is_symlink()
    if f.is_file():
        assert f.parent.name in ('busybox','qemu','glib2.0','glibc','device-tree-compiler','zlib','pcre2')
        assert f.name.endswith(('.xz','.gz','.asc','.dsc','.bz2','.entry'))
bundle(host/'sources',s/'QEMU/ubuntu-sources.tar')
kernel=lab/'download/linux-6.18.71.tar.xz'
assert sha(kernel)=='d11c81147c62c5e79497a5b21c53e157cc76ffca768b677f52d8433664896536'
put(kernel,s/'Linux'/kernel.name)
put(lab/'guest64a/recipe/ashmem.patch',s/'Linux/ashmem.patch')
put(host/'kern01/config',s/'Linux/config')
put(host/'kern01/tree/COPYING',s/'Linux/COPYING')
put(host/'kern01/tree/LICENSES/preferred/GPL-2.0',s/'Linux/GPL-2.0.txt')
put(lab/'a53-product/all-source-commits.xml',s/'Android/all-source-commits.xml')
put(lab/'a53-product/out/target/product/ctcvirt64/system/etc/NOTICE.html.gz',s/'Android/NOTICE.html.gz')
for f in dst.rglob('*'):
    if f.is_file() and f.suffix not in ('.tar','.xz','.gz','.apk','.png'):
        doc=f.read_bytes()
        assert not any(k in doc for k in [b'/home/'+os.environ['USER'].encode()+b'/',b'/mnt/c/Users/',b'-----BEGIN PRIVATE KEY',b'-----BEGIN RSA PRIVATE KEY']),f.name
        if f.suffix=='.py':compile(doc,str(f),'exec')
files=sorted(p for p in dst.rglob('*') if p.is_file())
(dst/'SHA256SUMS.txt').write_text(''.join(sha(p)+'  '+p.relative_to(dst).as_posix()+'\n' for p in files))
print('Staged',len(files),'files',sum(p.stat().st_size for p in files),sha(dst/'SHA256SUMS.txt'))
