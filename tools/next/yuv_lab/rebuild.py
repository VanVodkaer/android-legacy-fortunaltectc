"""Rebuild both ABI variants of the ctcvirt64 software gralloc module only.
Uses the two pinned sets of Kati commands in private output directories.
"""
import os,sys,shutil,shlex,json,hashlib,tempfile,subprocess as sp
from pathlib import Path
here=Path(__file__).resolve().parent
rules={'64':'c1326836ee85786e1e20e6fd24fe426ce17d9780ce90b8ab034e5dc6e353be52',
       '32':'1cc7398ce2d9e596a93d683150ad2ffc487952063e0ffcaa2f798b86738572ec'}
hashes={'framebuffer.cpp':'c33861e9c0321301a9b6b71b712911cea381c925b1a9cfac9a5dded65503b794',
        'gralloc.cpp':'2e85582648a2c87ce1cd0b693a4c5bf6ee5f513a97dcf9d730a530f082f92dae',
        'gralloc_priv.h':'41072abce5bbd23438e3f779b6e59e1aa2fc9bd215e971cb6e44e4aab33cca7c',
        'mapper.cpp':'c58d6d2cd094edab6dce4c03c7278df33c94566e349b351ea6457b19c55b847e',
        'gr.h':'d31ecc5fcb4c7096791e15d4f78729c8d3fcfe02f241f38a2e54491fb4f7a463'}
rel=Path('hardware/libhardware/modules/gralloc')
prod=Path('out/target/product/ctcvirt64')
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(b,msg):
    if not b:raise ValueError(msg)
def load(kati,bits):
    p=kati/(bits+'.txt')
    check(sha(p)==rules[bits],p)
    commands=[]
    for line in p.read_text().splitlines():
        a=shlex.split(line)
        check(len(a)==3 and a[0:2]==['/bin/bash','-c'],'rule')
        tokens=shlex.split(a[2]);env={}
        while '=' in tokens[0]:
            key,val=tokens.pop(0).split('=',1)
            env[key]=val
        check(tokens[0] in ['prebuilts/clang/host/linux-x86/clang-r416183b1/bin/clang++','build/soong/scripts/strip.sh'],'tool')
        commands.append((env,tokens))
    check(len(commands)==5,bits)
    return commands
def setup(lab,work,source):
    orig=lab/'los19';other=lab/'a53-product'
    # Link only inputs. Every writable compiler path is unique to this run.
    for root,omit in [('',('out','hardware')),('hardware',('libhardware',)),
                      ('hardware/libhardware',('modules',)),('hardware/libhardware/modules',('gralloc',))]:
        (work/root).mkdir(exist_ok=True)
        for child in (orig/root).iterdir():
            if child.name.startswith('.') or child.name in omit:continue
            if child.is_dir() or child.name.endswith('.h'):(work/root/child.name).symlink_to(child)
    shutil.copytree(source,work/rel)
    (work/'out').mkdir()
    for folder in ['out/soong','out/host']:(work/folder).symlink_to(other/folder)
    for name in ['obj','obj_arm']:
        target=work/prod/name
        target.mkdir(parents=True,exist_ok=True)
        for kind in ['include','STATIC_LIBRARIES']:
            if (other/prod/name/kind).exists():(target/kind).symlink_to(other/prod/name/kind)
        shared=target/'SHARED_LIBRARIES'
        (shared/'gralloc.default_intermediates/LINKED').mkdir(parents=True)
        for lib in ('libc++','libm','liblog','libcutils','libdl','libc'):
            q=lib+'_intermediates'
            (shared/q).symlink_to(other/prod/name/'SHARED_LIBRARIES'/q)
def main(lab,kati,dest,mode):
    check(os.name=='posix' and os.getuid()!=0 and mode in ('base','yuv'),'lab mode')
    check(not dest.exists() and not dest.is_symlink(),'new output only')
    dest.mkdir()
    src=dest/'src'
    src.mkdir()
    for name,h in hashes.items():
        p=lab/'a53-product/overlay'/rel/name
        if not p.is_file():p=lab/'los19'/rel/name
        check(sha(p)==h,name)
        shutil.copyfile(p,src/name)
    if mode=='yuv':
        sys.path.insert(0,str(here))
        from modify import patch
        patch(src)
    summary={'mode':mode,'inputs':hashes,'rules':rules,'modified':{p.name:sha(p) for p in sorted(src.iterdir())},'results':{}}
    with tempfile.TemporaryDirectory(dir=dest,prefix='private-build-') as temp:
        work=Path(temp);setup(lab,work,src)
        env=dict(PATH='/usr/bin:/bin',HOME=str(work),PWD='/proc/self/cwd',LANG='C.UTF-8',LC_ALL='C.UTF-8',TZ='UTC')
        for bits,obj,lib in [('64','obj','lib64'),('32','obj_arm','lib')]:
            target=work/prod/obj/'SHARED_LIBRARIES/gralloc.default_intermediates'
            old=lab/'a53-product'/prod/'system/vendor'/lib/'hw/gralloc.default.so'
            for env2,words in load(kati,bits):
                output=work/words[words.index('-o')+1]
                check(output.resolve().is_relative_to(target) and not output.exists(),output)
                sp.run(words,env={**env,**env2},cwd=work,check=True)
                check(output.is_file(),output)
            new=dest/lib/'gralloc.default.so';new.parent.mkdir()
            shutil.copyfile(target/new.name,new)
            check(new.read_bytes()[:5]==b'\x7fELF'+bytes([2 if bits=='64' else 1]),lib)
            entry={'before':sha(old),'after':sha(new),'before_bytes':old.stat().st_size,'after_bytes':new.stat().st_size}
            summary['results'][bits]=entry
            print(bits,entry,flush=True)
    (dest/'build.json').write_text(json.dumps(summary,sort_keys=True,indent=2)+'\n')
    if mode=='base':
        check(all(q['before']==q['after'] for q in summary['results'].values()),'base differs')
if __name__=='__main__':main(*[Path(s).resolve() for s in sys.argv[1:4]],sys.argv[4])
