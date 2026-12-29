"""Private fbdev composer experiment. Only the emulator's gralloc pair and HWC module are rebuilt."""
from pathlib import Path
import os,shutil,subprocess as sp,sys,ast,re,hashlib,json,difflib
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from policy import sha,ok
def path(k):return Path(os.environ[k])
sd=path('SD')
src=sd/'hardware/libhardware/modules/gralloc'
adapt=sd/'hardware/interfaces/graphics/composer/2.1/utils/hwc2onfbadapter'
m13=path('SC')/'mesa-host01'
cw=path('SC')/'composer13'
su={
'gralloc_priv.h':'41072abce5bbd23438e3f779b6e59e1aa2fc9bd215e971cb6e44e4aab33cca7c',
'gralloc.cpp':'2083fd56daa45182839c54f1f00a0444b5409bb0a3241ab42c8b735e3d8efa60',
'mapper.cpp':'c58d6d2cd094edab6dce4c03c7278df33c94566e349b351ea6457b19c55b847e',
'framebuffer.cpp':'af0387660cac5e33a4381462a2000ea2829dbf914a645dc743816210b3e2a44e',
'gr.h':'d31ecc5fcb4c7096791e15d4f78729c8d3fcfe02f241f38a2e54491fb4f7a463',
'HWC2OnFbAdapter.cpp':'ed3af167aec8e75f0b684440f92d8745c399c4c798b3f072699bd9193d8ed6a2',
'include/hwc2onfbadapter/HWC2OnFbAdapter.h':'fc2caf12e18ba9d7312b00c805a7777c0b5dfdf7d6e20c99ed9f91c2000353e1'}
def edit(s,a,b):
    ok(s.count(a)==1,'source mismatch '+a[:60])
    return s.replace(a,b)
def sources(out):
    d=out/'src'
    d.mkdir()
    patch=''
    virt=here.parents[1]/'virt_buffers.py'
    ok(sha(virt)=='900de71085fc9a7facc7d51c968891ede4fcabc9d8b1c9f999c0aeb0de056bdd','QEMU framebuffer')
    import runpy
    fb={p.name:v for p,v in runpy.run_path(str(virt))['patch'](sd)}
    ok(set(fb)=={'gralloc.cpp','framebuffer.cpp'},'QEMU buffer pair')
    for f,h in su.items():
        p=(adapt if 'Adapter' in f else src)/f
        ok(sha(p)==h,f)
        s=old=p.read_text()
        s=fb.get(f,s)
        if f=='gralloc_priv.h':
            s=edit(s,'    int     pid;','''    int     pid;
    // Explicit metadata for this virtual gralloc pair and its RGB compositor.
    int ctcWidth, ctcHeight, ctcStride, ctcFormat, ctcUsage, ctcVersion;''')
            s=edit(s,'base(0), pid(getpid())','''base(0), pid(getpid()),
        ctcWidth(0), ctcHeight(0), ctcStride(0), ctcFormat(0), ctcUsage(0), ctcVersion(0)''')
        elif f=='gralloc.cpp':
            s=edit(s,'struct private_module_t HAL_MODULE_INFO_SYM = {','__attribute__((visibility("default"))) struct private_module_t HAL_MODULE_INFO_SYM = {')
            s=edit(s,'    *pStride = stride;','''    auto* h = const_cast<private_handle_t*>(static_cast<const private_handle_t*>(*pHandle));
    h->ctcWidth = width;
    h->ctcHeight = height;
    h->ctcStride = int(stride);
    h->ctcFormat = format;
    h->ctcUsage = usage;
    h->ctcVersion = 0x43544331;
    *pStride = stride;''')
        if s!=old:patch+=''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),'a/'+f,'b/'+f))
        (d/f).parent.mkdir(exist_ok=True,parents=True)
        (d/f).write_text(s)
    (out/'gralloc.patch').write_text(patch)
    for n in ['rgba.h','rgba.c','module.cpp']:
        if (here/n).is_file():shutil.copyfile(here/n,d/n)
    return d
def build(n,stage):
    ok(re.fullmatch('[0-9]{2}',n) and stage in ['base','all'],'label')
    out=cw/('test'+n)
    out.mkdir()
    d=sources(out)
    report={}
    tool=sd/'prebuilts/clang/host/linux-x86/clang-r416183b1/bin'
    for bit in ['64','32']:
        dest=out/('arm'+bit)
        dest.mkdir()
        ini=(m13/('arm'+bit+'-01')/'android.ini').read_text()
        def flags(key):
            data=ast.literal_eval(re.search('^'+key+r' = (.+)$',ini,re.M)[1])
            ok(all(isinstance(v,str) for v in data),'args')
            return data
        def run(*args):
            res=sp.run(args,cwd=d,capture_output=True,text=True)
            with (out/'compile.log').open('a') as f:
                f.write(' '.join(str(arg) for arg in args)+'\n'+res.stdout+res.stderr+'\n')
            if res.returncode:
                print(res.stderr[:1500],flush=True)
                raise ValueError('failed '+str(args[-1]))
            return res.stdout
        extra=['-O3','-g0','-DNDEBUG','-Wall','-Wextra','-Wno-unused-parameter','-Wno-missing-field-initializers',
               '-Wno-unused-function','-Wno-deprecated-declarations','-Wno-c99-designator','-fvisibility=hidden','-fstack-protector-strong',
               '-ffunction-sections','-fdata-sections','-fno-strict-aliasing','-I.','-Iinclude']
        for p in ['system/core/libsync/include','system/core/libsystem/include','system/libbase/include','system/libhidl/base/include',
                  'system/core/libutils/include','system/core/libcutils/include','system/logging/liblog/include',
                  'system/core/libgrallocusage/include','hardware/libhardware/include','hardware/interfaces/graphics/common/1.0']:
            extra+=['-isystem',str(sd/p)]
        def compile(f,tag):
            c=f.endswith('.c')
            output=dest/(f+'.o')
            run(tool/('clang' if c else 'clang++'),*flags('c_args' if c else 'cpp_args'),*extra,
                *(['-std=c11'] if c else ['-std=gnu++17','-fno-rtti']),'-DLOG_TAG="'+tag+'"','-c',f,'-o',output)
            return output
        def shared(name,objects,libs):
            dst=dest/name
            run(tool/'clang++',*flags('cpp_link_args'),'-nostdlib++','-shared','-Wl,--no-undefined','-Wl,--fatal-warnings',
                '-Wl,-soname,'+name,'-Wl,-z,now','-Wl,-z,relro','-Wl,--build-id=sha1','-Wl,--exclude-libs,ALL',
                *objects,*['-l'+lib for lib in libs],'-lc++','-lm','-lc','-ldl','-o',dst)
            run(tool/'llvm-strip','--strip-unneeded',dst)
            sym=run('readelf','-W','--dyn-syms',dst)
            dyn=run('readelf','-W','-d',dst)
            ok(re.search(r'OBJECT\s+GLOBAL\s+DEFAULT\s+\d+\s+HMI\b',sym),name+' HMI')
            ok('TEXTREL' not in dyn and 'RUNPATH' not in dyn and 'RPATH' not in dyn,'link')
            ok(dst.read_bytes()[:5]==b'\x7fELF'+bytes([1 if bit=='32' else 2]),'ABI')
            report[bit+'/'+name]=dict(sha256=sha(dst),size=dst.stat().st_size,needed=re.findall(r'NEEDED.*?\[(.*?)\]',dyn))
            print(bit,name,dst.stat().st_size,flush=True)
        core=[compile(f,'CtcGralloc') for f in ('gralloc.cpp','mapper.cpp','framebuffer.cpp')]
        shared('gralloc.default.so',core,['log','cutils'])
        if bit=='64':
            if stage=='all':
                from build_service import build_fb,service
                report['64/'+service]=build_fb(sd,cw,out,d,dest,tool,compile('rgba.c','CtcComposer'),edit)
    (out/'modules.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
if __name__=='__main__':build(*sys.argv[1:])
