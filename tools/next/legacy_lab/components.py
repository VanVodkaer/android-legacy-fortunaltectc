"""Prepare independent, non-privileged incremental builds of selected AOSP modules for ctcvirt64.
Output directories are new. The AOSP installation and previous Android products stay unchanged.
"""
from extract_graph import *
import subprocess as sp,difflib,shutil,stat
meta='8b96fae2013cf806a1810db3d3593141c1b557dcee81fcc0071a15a0351f75c8'
prefix=Path('out/soong/.intermediates')
def once(v,a,b):
    check(v.count(a)==1,a)
    return v.replace(a,b)
def sources():
    treepath=lambda s:(tree/s).read_text()
    k='system/bpf/libbpf_android/include/bpf/CtcTarget.h'
    a=treepath(k)
    yield k,a,once(a,'    return device == "fortunaltectc" && release == "3.10.28-ctc32-virt" &&',
'''    if (device == "ctcvirt64" && release == "3.10.28-ctc64-rev11-virt" &&
        hardware == "ctcvirt") return true;
    return device == "fortunaltectc" && release == "3.10.28-ctc32-virt" &&''')
    k='system/bpf/bpfloader/BpfLoader.cpp'
    a=treepath(k)
    yield k,a,once(a,'SM-G5309W: XT_QTAGUID and iptables will be initialized by netd',
                        'CTC legacy network policy: XT_QTAGUID and iptables will be initialized by netd')
    k='system/netd/server/main.cpp'
    a=treepath(k)
    yield k,a,once(a,'''    if (!ctc_legacy::useQtaguid()) android::bpf::waitForProgsLoaded();
    gLog.info("BPF programs are loaded");''','''    if (ctc_legacy::useQtaguid()) {
        gLog.info("CTC kernel network backend: xt_qtaguid and iptables");
    } else {
        android::bpf::waitForProgsLoaded();
        gLog.info("BPF programs are loaded");
    }''')
    k='art/libartbase/base/memfd.cc'
    a=treepath(k)
    start=a.index('// Both named AArch32 trees')
    end=a.index('int memfd_create(const char*',start)
    # The exact 3.10 guest passed the two independent fd and F_SEAL_FUTURE_WRITE probes.
    yield k,a,a[:start]+'''// The 3.10 guest has working memfd and sealing on both ABIs.
static bool HasCtcMemfdBackport(const struct utsname& uts) {
#if defined(__BIONIC__) && defined(__aarch64__) && __NR_memfd_create == 279
  return strcmp(uts.machine, "aarch64") == 0 &&
         strcmp(uts.release, "3.10.28-ctc64-rev11-virt") == 0;
#elif defined(__BIONIC__) && defined(__arm__) && __NR_memfd_create == 385
  if (strcmp(uts.release, "3.10.28-ctc64-rev11-virt") == 0) {
    return strcmp(uts.machine, "armv8l") == 0 || strcmp(uts.machine, "aarch64") == 0;
  }
  return strcmp(uts.machine, "armv7l") == 0 &&
         (strcmp(uts.release, "3.10.28-g5309w-r") == 0 ||
          strcmp(uts.release, "3.10.28-ctc32-virt") == 0);
#else
  (void)uts;
  return false;
#endif
}

'''+a[end:]
    k='system/core/libprocessgroup/setup/cgroup_map_write.cpp'
    a=treepath(k)
    yield k,a,once(a,'static bool CtcLegacyCgroupBoard() {\n#if defined(__BIONIC__) && defined(__arm__)',
'''static bool CtcLegacyCgroupBoard() {
#if defined(__BIONIC__) && defined(__aarch64__)
    struct utsname kernel = {};
    return uname(&kernel) == 0 && strcmp(kernel.machine, "aarch64") == 0 &&
           strcmp(kernel.release, "3.10.28-ctc64-rev11-virt") == 0 &&
           android::base::GetProperty("ro.hardware", "") == "ctcvirt" &&
           android::base::GetProperty("ro.product.device", "") == "ctcvirt64";
#elif defined(__BIONIC__) && defined(__arm__)''')
    k='system/core/init/service_utils.cpp'
    a=treepath(k)
    v=once(a,'#include <sys/prctl.h>','#include <sys/prctl.h>\n#include <sys/utsname.h>')
    anchor='    } else if (GetProperty("ro.ctc.board", "") == "G5309W-A12L-AOI1" &&\n               GetProperty("ro.product.device", "") == "fortunaltectc") {'
    yield k,a,once(v,anchor,'''    } else if ((GetProperty("ro.ctc.board", "") == "G5309W-A12L-AOI1" &&
                GetProperty("ro.product.device", "") == "fortunaltectc") ||
               ([]() {
                   struct utsname k = {};
                   return uname(&k) == 0 && strcmp(k.machine, "aarch64") == 0 &&
                          strcmp(k.release, "3.10.28-ctc64-rev11-virt") == 0 &&
                          GetProperty("ro.hardware", "") == "ctcvirt" &&
                          GetProperty("ro.product.device", "") == "ctcvirt64";
               })()) {''')
# Per-module output directories and the artifacts needed in a trial system.
modules=[
 ('libartbase','art/libartbase',a64+'_static_apex31',None,None),
 ('libartbase','art/libartbase',a64+'_shared_apex31','libartbase.so','apex/com.android.art/lib64/libartbase.so'),
 ('libartbase','art/libartbase',a32+'_static_apex31',None,None),
 ('libartbase','art/libartbase',a32+'_shared_apex31','libartbase.so','apex/com.android.art/lib/libartbase.so'),
 ('bpfloader','system/bpf/bpfloader',a64,'bpfloader','bin/bpfloader'),
 ('libnetd_server','system/netd/server',a64+'_static_cfi',None,None),
 ('netd','system/netd/server',a64+'_cfi','netd','bin/netd'),
 ('libprocessgroup_setup','system/core/libprocessgroup/setup',a64+'_shared','libprocessgroup_setup.so','lib64/libprocessgroup_setup.so'),
 ('libinit','system/core/init',a64+'_static',None,None),
 ('init_second_stage','system/core/init',a64,'init','bin/init')]
def layer(dst):
    # Only mirror the ancestors of outputs. Every leaf used as an input is read through a link.
    def merge(d,a,b=None):
        names={f.name for f in a.iterdir()} if a.is_dir() else set()
        if b and b.is_dir():names|={f.name for f in b.iterdir()}
        for name in sorted(names):
            if name.startswith('.git') or name in ('.repo','.ninja_log','.ninja_deps','.ninja_fifo'):continue
            t=d/name
            lo=a/name
            hi=b/name if b else None
            if t.is_symlink():continue
            if t.is_dir():
                if (t/'generated-outputs').is_file():continue
                merge(t,lo,hi)
            elif not t.exists():
                if d==dst and name=='out':raise ValueError('separate out')
                if hi and hi.is_dir() and lo.is_dir() and not hi.is_symlink():
                    t.mkdir()
                    merge(t,lo,hi)
                else:
                    v=hi if hi and (hi.is_symlink() or hi.exists()) else lo
                    if v.exists() and not (v.is_file() or v.is_dir()):continue
                    t.symlink_to(v)
    for parent in (tree,stock/'overlay'):
        check(parent.is_dir(),parent)
    for item in sorted(set(p.name for root in [tree,stock/'overlay'] for p in root.iterdir())):
        if item.startswith('.') or item=='out':continue
        f=dst/item
        high=stock/'overlay'/item; low=tree/item
        if f.is_dir() or (low.is_dir() and high.is_dir()):
            f.mkdir(exist_ok=True)
            merge(f,low,high)
        elif not f.exists() and not f.is_symlink():f.symlink_to(high if high.exists() else low)
    merge(dst/'out',stock/'out')
def stage(new,graph):
    check(os.getuid()!=0 and not new.exists() and not new.is_symlink() and new.resolve().parent==area,'fresh build')
    check(re.fullmatch('obj[0-9]{2}',new.name),'fresh objNN')
    index=json.loads((graph/'info.json').read_text())
    check(index['sha256']==meta,'preexisting AOSP graph')
    new.mkdir()
    targets={}
    names=['header.ninja']
    for module,d,var,artifact,inside in modules:
        name=module+'--'+var+'.ninja'
        names.append(name)
        sub=prefix/d/module/var
        here=new/sub
        here.mkdir(parents=True)
        (here/'generated-outputs').touch()
        if artifact:
            check(sha(stock/sub/artifact)==sha(stock/'out/target/product/ctcvirt64/system'/inside),inside)
            targets[inside]=str(sub/artifact)
    code=''
    for name in names:
        f=graph/name
        check(sha(f)==index['files'][name],f)
        code+=f.read_text()+'\n'
    for line in re.sub(r'\$\n\s*','',code).splitlines():
        if line.startswith('build '):
            part,rule=line[6:].split(': ',1)
            ok={'g.cc.cc','g.cc.clangTidy','g.cc.ld','g.cc.ar','g.cc.strip','g.cc.toc','g.cc.genrule'}
            ok.update('m.libinit_'+a64+'_static.protoc_'+s+'.proto' for s in ('subcontext','persistent_properties','property_service'))
            check(rule.split()[0] in ok,rule.split()[0])
            for dest in part.split():
                if dest=='|':continue
                check(any(Path(dest).is_relative_to(prefix/d/m/v) for m,d,v,*_ in modules) and '..' not in Path(dest).parts,dest)
    (new/'ctc.ninja').write_text(code)
    (new/'targets.json').write_text(json.dumps(targets,indent=2,sort_keys=True)+'\n')
    patch=''; pre={}
    for k,a,b in sources():
        pre[k]=hashlib.sha256(a.encode()).hexdigest()
        overlay=stock/'overlay'/k
        if overlay.exists():
            check(k=='system/memory/lmkd/lmkd.cpp' and not overlay.is_symlink()
                  and sha(overlay)=='620a3179a67ecc40763d163dc252ab2029f65573e94c39080221d1bd4ed4e3a3'
                  and overlay.read_text()==a,k)
        check(a!=b,k)
        p=new/k
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(b)
        patch+=''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),'a/'+k,'b/'+k))
    (new/'components.diff').write_text(patch)
    (new/'baseline.json').write_text(json.dumps(pre,sort_keys=True,indent=2)+'\n')
    (new/'out/temp').mkdir(parents=True)
    (new/'out/temp/generated-outputs').touch()
    layer(new)
    check(all((new/p).parent.resolve().is_relative_to(new) for p in targets.values()),'output isolation')
    print('Independent source view',new.name,len(modules),'modules',len(targets),'artifacts')
def run(w,n=3,dry=False):
    check(w.resolve().parent==area and os.getuid()!=0 and w.name.startswith('obj'),'workspace')
    targets=json.loads((w/'targets.json').read_text())
    check((w/'out').resolve()==w/'out' and (w/'out/soong').resolve()==w/'out/soong','separate root')
    env=dict(HOME=str(Path.home()),PATH=str(w/'prebuilts/build-tools/path/linux-x86')+':/usr/bin:/bin:/usr/sbin:/sbin:'+str(base/'host/bin'),
             LANG='C.UTF-8',LC_ALL='C.UTF-8',OUT_DIR='out',GOMAXPROCS='3',PYTHONDONTWRITEBYTECODE='1',TMPDIR=str(w/'out/temp'),
             JAVA_HOME=str(w/'prebuilts/jdk/jdk11/linux-x86'))
    args=['nice','-n','13','prebuilts/build-tools/linux-x86/bin/ninja','-d','keeprsp','-j'+str(n),'-f','ctc.ninja',*targets.values()]
    sp.run([*args,'-n'],cwd=w,env=env,check=True)
    if dry:return
    sp.run(args,cwd=w,env=env,check=True)
    sums={}
    for inside,path in targets.items():
        f=w/path
        check(f.is_file() and f.resolve()==f and f.stat().st_nlink==1 and sha(f)!=sha(stock/path),f)
        sums[inside]=sha(f)
        dest=w/'finished'/inside
        dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.exists():check(sha(dest)==sha(f),dest)
        else:shutil.copyfile(f,dest)
    (w/'finished/hashes.json').write_text(json.dumps(sums,indent=2,sort_keys=True)+'\n')
    print(sums)
if __name__=='__main__':
    trial=area/sys.argv[1]
    if not trial.is_dir():stage(trial,area/'graph01')
    run(trial,3,'--dry' in sys.argv[2:])

