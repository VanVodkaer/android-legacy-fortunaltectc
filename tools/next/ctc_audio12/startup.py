"""Compile a bounded-session first stage as an offline consistency check only."""
from sdk import *
from fix import SYSTEM

STAMP='eef1b7155c010ab8f1e706bc2890db2780d2b15b355f8d278b54d7fd2a3172d7'
ORIGINAL='b541b5180b68ede8eee597cacc67a9ab4d5253bd2eab3aa4fcdb13b0bb8222ec'

def first(src,kit,scratch,system):
    check(re.fullmatch('[a-f0-9]{64}',system),'system SHA-256')
    root=kit/'startup'
    check(sha(root/'inputs.json')==STAMP,'startup inputs')
    check(sha(root/'recipe.txt')=='55ceb36c5e6a044a875680592933ea5019be3b0556bd5d65044df71fbe8584a0','startup commands')
    scratch.mkdir()
    for f,expected in json.loads((root/'inputs.json').read_text()).items():
        check_name(f)
        check((root/f).is_file() and sha(root/f)==expected,f)
        dest=scratch/f
        dest.parent.mkdir(parents=True,exist_ok=True)
        if f.startswith('first/'):
            shutil.copyfile(root/f,dest)
        else:
            dest.symlink_to(root/f)
    for d in ('bionic','external','system','prebuilts','build','libnativehelper','hardware','frameworks','device','vendor'):
        if (src/d).is_dir():
            (scratch/d).symlink_to(src/d,target_is_directory=True)
    dep=scratch/'first'
    hdr=dep/'expected.h'
    old=hdr.read_text()
    check(old.count(SYSTEM)==1 and old.count('TRIAL_SYSTEM_HASH')==1,'system input')
    hdr.write_text(old.replace(SYSTEM,system))
    check((dep/'guard.h').read_text().count('BLKROSET')>=1,'read-only block policy')
    cc,ld,strip=[args(s) for s in (root/'recipe.txt').read_text().splitlines()]
    check(cc[0]=='PWD=/proc/self/cwd' and cc[1]==ld[0] and cc[-6:-4]==['-MD','-MF'] and
          cc[-3]=='-o' and ld[5]=='-o' and '-static' in ld and strip[5::2][:3]==['-i','-o','-d'],'commands')
    obj=dep/'first_stage_mount.o'
    linked=dep/'linked'
    target=dep/'init'
    ld[ld.index(cc[-2])]=obj
    ld[6]=linked
    strip[6],strip[8],strip[10]=linked,target,dep/'init.strip.d'
    def run(argv,**extra):
        subprocess.run(argv,env={**os.environ,**extra},cwd=scratch,check=True)
    # Preserve the build's source path in __FILE__ and the debug tables.
    original=src.parent/'armv7-handoff/init18'
    run([cc[1],*cc[2:-6],'-ffile-prefix-map='+str(dep)+'='+str(original),
         '-iquote','system/core/init','-MD','-MF',dep/'stage.d',
         '-o',obj,dep/'first_stage_mount.cpp'],PWD='/proc/self/cwd')
    run(ld)
    run(strip[4:],**dict(e.split('=',1) for e in strip[:4]))
    data=target.read_bytes()
    check(data[:5]==b'\x7fELF\x01' and len(data)<4*1024**2 and system.encode() in data,'stage')
    if system!=SYSTEM:
        check(SYSTEM.encode() not in data,'old system expectation')
    txt=subprocess.check_output(['readelf','-lW',target],text=True)
    check('INTERP' not in txt and 'GNU_STACK' in txt and 'GNU_RELRO' in txt and ' RWE ' not in txt,'link mode')
    return target
