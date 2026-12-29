#!/usr/bin/env python3
"""Use the AOSP product option for strict HIDL manifest resolution on ctcvirt64 only."""
import hashlib,json,os,shlex,shutil,subprocess as sp,sys,tempfile
from pathlib import Path
hashes={'32':'a66cbca26a77a09d033ad0ef411a9131f67ce93bd9087cca93fad676253690e7',
        '64':'5125517c4895d64384ec4e029790d0c101fc13fcefbf8261be98ffaf3df15c43'}
original={'32':'c3b3f0d8e73b4e83a764b66ae135bfde76453541933af6d43499c915ab6d83f7',
          '64':'e47a7309d24fdb57ca04aa1c9d4461304b3dd4e012478b93c718483e1cc36839'}
rel=Path('system/libhidl/transport/ServiceManagement.cpp')
obj=Path('out/soong/.intermediates/system/libhidl/libhidlbase')
system=Path('out/target/product/ctcvirt64/system')
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(ok,what):
    if not ok:raise ValueError(what)
def parse(p,bits):
    check(sha(p)==hashes[bits],'command specification')
    cmds=[]
    for line in p.read_text().splitlines():
        terms=shlex.split(line)
        env={}
        while '=' in terms[0]:
            k,v=terms.pop(0).split('=',1)
            env[k]=v
        check(terms[0] in ['prebuilts/clang/host/linux-x86/clang-r416183b1/bin/clang++','build/soong/scripts/strip.sh'],'tool')
        dest=Path(terms[terms.index('-o')+1])
        check(dest.is_relative_to(obj) and '..' not in dest.parts,'target')
        cmds.append((terms,env,dest))
    check([c[2].name for c in cmds]==['ServiceManagement.o','libhidlbase.so','libhidlbase.so'] and cmds[0][0][-1]==str(rel),'sequence')
    return cmds
def overlay(source,work,skips):
    work.mkdir(exist_ok=True)
    for item in source.iterdir():
        if item.name.startswith('.') and item.name!='.intermediates':continue
        sub=[x for x in skips if x.parts[0]==item.name]
        if not sub:
            (work/item.name).symlink_to(item)
        elif all(len(x.parts)>1 for x in sub):
            overlay(item,work/item.name,[Path(*x.parts[1:]) for x in sub])
def main(lab,rules,out,mode):
    check(mode in ('base','strict') and os.getuid()!=0,'mode')
    top=lab/'los19';other=lab/'a53-product'
    check(sha(top/rel)=='2d45ce9c04d0aa1feacc7dd6ff5a81b64ced66d71232db68dc1d6a0aab504283','Android 12L libhidl')
    check('"-DENFORCE_VINTF_MANIFEST"' in (top/'system/libhidl/Android.bp').read_text(),'Soong option')
    out.mkdir()
    data=dict(mode=mode,service_sha256=sha(top/rel),results={})
    todo={bits:parse(rules/(bits+'.txt'),bits) for bits in ['64','32']}
    with tempfile.TemporaryDirectory(dir=out) as temp:
        work=Path(temp).resolve()
        outputs=[x for spec in todo.values() for _,_,name in spec for x in (name,Path(str(name)+'.d'))]
        overlay(top,work,[Path('out')])
        overlay(other/'out',work/'out',[x.relative_to('out') for x in outputs])
        env=dict(os.environ,LC_ALL='C.UTF-8',TZ='UTC',TMPDIR=temp)
        for bits,lib in [('64','lib64'),('32','lib')]:
            old=other/system/lib/'libhidlbase.so'
            check(sha(old)==original[bits],'base product')
            inputs={}
            for i,(terms,additional,output) in enumerate(todo[bits]):
                p=work/output
                check(not p.exists() and not p.is_symlink() and p.resolve().is_relative_to(work/obj),'output path')
                if i==0 and mode=='strict':
                    terms.insert(1,'-DENFORCE_VINTF_MANIFEST')
                if i==1:
                    rsp,=[t[1:] for t in terms if t.startswith('@')]
                    check((work/rsp).resolve().is_relative_to(other/obj),'response path')
                    inputs[rsp]=sha(work/rsp)
                    for t in shlex.split((work/rsp).read_text()):
                        check((work/t).is_file() and Path(t).is_relative_to(obj),t)
                        inputs[t]=sha(work/t)
                sp.run(terms,cwd=work,env={**env,**additional},check=True)
                check(p.is_file() and not p.is_symlink(),output)
            new=out/lib/old.name
            new.parent.mkdir()
            shutil.copyfile(p,new)
            check((sha(old)==sha(new))==(mode=='base'),bits+' baseline or change')
            check((b'getService: Potential race detected.' in new.read_bytes())==(mode=='base'),'HIDL mode')
            data['results'][bits]=dict(before=sha(old),after=sha(new),old_bytes=old.stat().st_size,
                                    new_bytes=new.stat().st_size,inputs=inputs,commands=hashes[bits])
            print(mode,bits,sha(new),new.stat().st_size-old.stat().st_size,flush=True)
    (out/'hidl.json').write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':main(*[Path(s).resolve() for s in sys.argv[1:4]],sys.argv[4])
