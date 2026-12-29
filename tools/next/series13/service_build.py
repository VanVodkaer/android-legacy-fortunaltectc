"""Compile Google's unmodified reference HAL for a virtual-only platform from its existing Soong graph."""
from policy import ok,sha,Path,work
import os,re,sys,json,subprocess as sp
sys.path.insert(0,os.environ['LK'])
import components as c
from extract_graph import area,tree,stock,a64
name='android.hardware.security.keymint-service'
src=Path('hardware/interfaces/security/keymint/aidl/default')
variant=a64+'_cfi'
target=c.prefix/src/name/variant
def build(n):
    graph=area/'sec13-01'
    meta=json.loads((graph/'info.json').read_text())
    ok(meta['sha256']==c.meta,'AOSP graph')
    dest=area/('objVM13-'+n)
    ok(re.fullmatch('[0-9]{2}',n) and os.getuid()!=0 and dest.resolve()==dest and not dest.exists(),'new build')
    dest.mkdir()
    text=''
    for f in ['header.ninja',name+'--'+variant+'.ninja']:
        ok(sha(graph/f)==meta['files'][f],f)
        text+=(graph/f).read_text()+'\n'
    for l in re.sub(r'\$\n\s*','',text).splitlines():
        if l.startswith('build '):
            d,r=l[6:].split(': ',1)
            ok(r.split()[0] in ('g.cc.cc','g.cc.ld','g.cc.strip'),r[:44])
            for f in d.split():
                if f=='|':continue
                ok(Path(f).is_relative_to(target) and '..' not in Path(f).parts,'output')
    (dest/'vm.ninja').write_text(text)
    (dest/target).mkdir(parents=True)
    (dest/target/'generated-outputs').touch()
    (dest/'out/temp').mkdir(parents=True)
    c.layer(dest)
    ok((dest/target).resolve()==dest/target and not any(f.is_symlink() for f in (dest/target).iterdir()),'private root')
    env=dict(HOME=str(Path.home()),PATH=str(dest/'prebuilts/build-tools/path/linux-x86')+':/usr/bin:/bin:/usr/sbin:/sbin:'+str(c.base/'host/bin'),
             LANG='C.UTF-8',LC_ALL='C.UTF-8',OUT_DIR='out',GOMAXPROCS='3',PYTHONDONTWRITEBYTECODE='1',TMPDIR=str(dest/'out/temp'))
    sp.run(['nice','-n','13','prebuilts/build-tools/linux-x86/bin/ninja','-j2','-f','vm.ninja',str(target/name)],env=env,cwd=dest,check=True)
    f=dest/target/name
    ok(f.is_file() and f.resolve()==f and f.stat().st_nlink==1 and (dest/src/'service.cpp').resolve()==tree/src/'service.cpp','untouched AOSP inputs')
    info={'build_graph':c.meta,'source':sha(tree/src/'service.cpp'),'sha256':sha(f)}
    (dest/'build.json').write_text(json.dumps(info,indent=2)+'\n')
    print(info)
if __name__=='__main__':build(sys.argv[1])

