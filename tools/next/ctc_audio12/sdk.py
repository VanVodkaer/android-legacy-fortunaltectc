"""Isolate the headers, device ABI libraries and 15 build rules of the Rev11 ARM HAL.

Input is a completed local Lineage 19.1 tree. Only compiler inputs are copied.
No Android product output or object of the audio HAL is needed after capture.
"""
from pathlib import Path
import hashlib, json, os, re, shlex, shutil, subprocess, sys

NINJA = 'out/build-lineage_fortunaltectc.ninja'
AP = 'out/target/product/fortunaltectc'
SONAME = 'audio.primary.msm8916.so'
TARGET = AP + '/obj/SHARED_LIBRARIES/audio.primary.msm8916_intermediates'
ROOT = 'hardware/qcom-caf/msm8916/audio/hal'
RULES = '936c3fc58fb88d82b847f9f824e187dbb11d1878a22397c168b594c949253975'
DIAGNOSED = '349f2b420928c97b96142ba398d7ab85185493854a699cf488991d74b65e7c89'
FSTAB = '5c5c4b6faa8212f6e5414395a7efba63b24a718ecb9c038f1af58d17cd12b8df'
HERE = Path(__file__).resolve().parent

def check(v, message):
    if not v:
        raise ValueError(str(message))

def digest(data):
    return hashlib.sha256(data).hexdigest()

def sha(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def check_rules(rows):
    check(len(rows)==15 and digest(json.dumps(rows,sort_keys=True).encode())==RULES, 'local rules differ')

def args(cmd):
    outer=shlex.split(cmd)
    check(outer[:2]==['/bin/bash','-c'] and len(outer)==3,'recipe')
    return shlex.split(outer[2])

def check_name(n):
    check(isinstance(n,str) and re.fullmatch(r'[A-Za-z0-9._+/@-]+',n) and
          not Path(n).is_absolute() and '..' not in Path(n).parts, n)

def capture(src,dst):
    src=src.resolve()
    check(not dst.exists() and src.is_dir() and src not in dst.resolve().parents, 'new SDK folder outside source tree required')
    rows={}
    with (src/NINJA).open() as fp:
        for line in fp:
            if line.startswith(' command = '):
                cmd=line.strip().split(' = ',1)[1]
            if line.startswith('build '+TARGET+'/'):
                rows[line[6:].split(':')[0]]=cmd
                if len(rows)==15:
                    break
    check_rules(rows)
    check(sha(src/AP/'system/vendor/lib/hw'/SONAME)==DIAGNOSED,'not the trial HAL')
    check(sha(src/AP/'system/vendor/etc/fstab.qcom')==FSTAB,'base fstab')
    selected=set()
    for out,cmd in rows.items():
        if out.endswith('.o'):
            d=(src/Path(out).with_suffix('.d')).read_text().replace('\\\n',' ').split()
            check(d[0]==out+':',out)
            selected.update(s for s in d[1:] if s.startswith('out/'))
        elif out.endswith('/LINKED/'+SONAME):
            selected.update(v for v in args(cmd) if v.startswith('out/') and not v.startswith(TARGET+'/'))
    check(52<len(selected)<100,'dependency count')
    dst.mkdir()
    files={}
    for name in sorted(selected):
        check_name(name)
        p=src/name
        check(p.resolve().is_relative_to(src) and p.is_file() and not name.startswith(TARGET+'/') and
              (p.suffix in ('.so','.a','.h') or p.name in ('crtend_so.o','crtbegin_so.o')),name)
        check(p.stat().st_size < 4*1024**2,'dependency too large')
        target=dst/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,target)
        files[name]=sha(p)
        check(sha(target)==files[name],'copy')
    (dst/'recipe.json').write_text(json.dumps(dict(rules=rows,files=files),sort_keys=True,indent=2)+'\n')
    print('SDK inputs',len(files),'bytes',sum((dst/k).stat().st_size for k in files),'manifest',sha(dst/'recipe.json'))

def stage(src,kit,tree,allow):
    check(sha(kit/'recipe.json')==allow,'SDK stamp')
    data=json.loads((kit/'recipe.json').read_bytes())
    rows=data['rules']
    check_rules(rows)
    tree.mkdir()
    for k,v in data['files'].items():
        check_name(k)
        check(sha(kit/k)==v and k.startswith('out/'),'SDK '+k)
        dest=tree/k
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(kit/k,dest)
    # The AOSP tree is read-only input to this small private build.
    for name in ('bionic','external','frameworks','prebuilts','system','libnativehelper',
                 'device','vendor','libcore','build','hardware/libhardware',
                 'hardware/libhardware_legacy','hardware/interfaces','hardware/ril'):
        if not (src/name).is_dir():
            continue
        (tree/name).parent.mkdir(exist_ok=True,parents=True)
        (tree/name).symlink_to(src/name, target_is_directory=True)
    check((src/ROOT).resolve()==src/ROOT,'HAL location')
    shutil.copytree(src/ROOT,tree/ROOT)
    return rows

def compile_hal(tree,rows):
    check_rules(rows)
    linked=TARGET+'/LINKED/'+SONAME
    final=TARGET+'/'+SONAME
    objs=sorted(k for k in rows if k.endswith('.o'))
    check(len(objs)==13,'object count')
    for key in [*objs,linked,final]:
        check_name(key)
        op=tree/key
        check(op.resolve()==op and not op.exists(),'output')
        op.parent.mkdir(exist_ok=True,parents=True)
        argv=args(rows[key])
        env=dict(os.environ,LC_ALL='C.UTF-8')
        while '=' in argv[0]:
            k,v=argv.pop(0).split('=',1)
            check(k in ('PWD','CLANG_BIN','CROSS_COMPILE','XZ','CREATE_MINIDEBUGINFO'),k)
            env[k]=v
        check(argv[0].endswith(('/bin/clang','/bin/clang++','/scripts/strip.sh')),argv[0])
        check(argv[argv.index('-o')+1]==key,'target path')
        subprocess.run(argv,cwd=tree,env=env,check=True)
        check(op.is_file() and op.resolve()==op,key)
    return tree/final

if __name__=='__main__':
    capture(Path(sys.argv[1]),Path(sys.argv[2]))
