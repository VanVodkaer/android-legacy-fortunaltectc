"""Compile only the 12L framebuffer service using the matching Soong target commands."""
from pathlib import Path
import os,sys,shlex,subprocess as sp,re,hashlib,difflib
from policy import sha,ok
service='android.hardware.graphics.composer@2.1-service'
def needed(path):
    dyn=sp.check_output(['readelf','-W','-d',path],text=True)
    ok('TEXTREL' not in dyn and 'RUNPATH' not in dyn and 'RPATH' not in dyn,'service linkage')
    return re.findall(r'NEEDED.*?\[(.*?)\]',dyn)
def build_fb(sd,cw,out,d,dest,tool,pixel,edit):
    ao=Path(os.environ['AO'])
    ap=Path(os.environ['AP'])
    svc=sd/'hardware/interfaces/graphics/composer/2.1'
    rel='composer-passthrough/2.1/HwcLoader.h'
    loader=svc/'utils/passthrough/include'/rel
    main=svc/'default/service.cpp'
    ok(sha(loader)=='e8bb9c65f12adaaa4da702711b060140e0d83b6e0f30c79ffe1532598cac96f0','HwcLoader')
    ok(sha(main)=='b7b02b8d5f58709a5ae61b4885bb16ea8309cecb2cd8221c0cac229dd1f94772','service.cpp')
    old=loader.read_text()
    s=edit(old,'namespace android {','''extern "C" hwc2_device_t* ctc_fb_adapter(const hw_module_t*,framebuffer_device_t*);

namespace android {''')
    s=edit(s,'        return new HWC2OnFbAdapter(device);','''        if (auto* accelerated = ::ctc_fb_adapter(module,device)) return accelerated;
        return new HWC2OnFbAdapter(device);''')
    (d/rel).parent.mkdir(parents=True)
    (d/rel).write_text(s)
    (out/'loader.patch').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),'a/'+rel,'b/'+rel)))
    recipe=cw/'svc01/commands.txt'
    ok(sha(recipe)=='6a2929c17ecb9309568abf998d919c48280e662820e93a2eeb9f97314e8e8de1','Android 12L service recipe')
    def resolve(a):
        if a.startswith('out/'):return str(ao/a[4:])
        if a.startswith('-Iout/'):return '-I'+str(ao/a[6:])
        return a
    cc,ld=[[resolve(a) for a in shlex.split(line)] for line in recipe.read_text().splitlines()]
    ok(cc[0]=='PWD=/proc/self/cwd' and cc[1]==ld[0] and (sd/cc[1])==tool/'clang++','clang')
    ok(cc[-6:-4]==['-MD','-MF'] and cc[-3]=='-o' and sd/cc[-1]==main,'compile recipe')
    def run(args):
        proc=sp.run(args,cwd=sd,text=True,capture_output=True)
        with (out/'compile.log').open('a') as f:f.write(shlex.join(list(map(str,args)))+'\n'+proc.stdout+proc.stderr+'\n')
        if proc.returncode:
            print(proc.stderr[:1500],flush=True)
            raise ValueError('service compilation failed')
    objects=[pixel]
    for src in [main,d/'module.cpp']:
        obj=dest/(src.stem+'.o')
        flags=['-I'+str(d)]+cc[2:-6]+['-g0']
        if src!=main:flags+=['-DLOG_TAG="CtcComposer"','-O3','-Wno-unused-parameter','-Wno-missing-field-initializers']
        run([cc[1],*flags,src,'-o',obj])
        objects.append(obj)
    destfile=dest/service
    rsp,=[v for v in ld if v.startswith('@out/')]
    ok(shlex.split((ao/rsp[5:]).read_text())==[str(Path('out')/Path(cc[-2]).relative_to(ao))],'one service object')
    ld[ld.index('-o')+1]=destfile
    i=ld.index(rsp)
    ld[i:i+1]=objects
    run(ld)
    run([tool/'llvm-strip','--strip-unneeded',destfile])
    native=ap/'system/vendor/bin/hw'/service
    ok(sha(native)=='3f0ceb6675424940c50bf41ca7a01107f9575d6e061267aa9f49908fa5b9a808','original service')
    deps=needed(destfile)
    ok(deps==needed(native) and destfile.read_bytes()[:5]==b'\x7fELF\x02','service dependency set')
    print(service,destfile.stat().st_size,flush=True)
    return dict(sha256=sha(destfile),size=destfile.stat().st_size,needed=deps,original=sha(native))
