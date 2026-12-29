#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline ABI verification from the exact C3 and updated AArch64 board source trees."""
from pathlib import Path
import hashlib,json,types,tempfile,os,sys,shutil,importlib.util
sys.path.insert(0,str(Path(__file__).resolve().parent))
from build_panel64 import need,sha,read,save
def digest(b):return hashlib.sha256(b).hexdigest()
def load(path,name,expected):
    need(sha(path)==expected,name)
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
def samples(root,bits,obj,result):
    suite=root/'tools/next/abi_rev11'
    lab=root/'SM-G5309W-Lab'
    io=lab/'Native64-IO2'
    ref=lab/'Native64-12L-Core'
    pinned={'abi.py':'74323859e2f035bbabd8e7e8708193e02058e2aae1663e4b6f98e67b8cce3dac',
      'peripheral.py':'7de19e1ebfe979f1d34eefb180c984deb7603a97241f7ee2634512bfbd87816c',
      'transport.py':'1af1fbfdcbd88e63d7386ec004bef1ac97fba003b3cba88b0aff87950c390c31',
      'media.py':'dbf35018bf6013f316e6ad1cb5a7733f5bb632a78aa69348e155b1aea031db8e',
      'isp.c':'810c9cefb566e955b5a1d17704446bf0fdba141c23ab5905343d7336fc543f8b',
      'mdp.c':'191970128d930b3f605e17e50a61c8a8b956dd0de53ffb52802ab46d9169c0af',
      'transport.c':'07d3de61fb88f42a6332c7b4d48117d459fc24a696266ed828924af83fcc5c47',
      'stub.c':'816d13dbabee83dfdb2f8949f21410808d5990a1806a1df11a320fb63130640e'}
    for f,h in pinned.items():need(sha(suite/f)==h,f)
    src=Path(obj).parent/('kernel' if bits==32 else 'tree')
    need(src.is_dir() and src.resolve()==src and obj.resolve()==obj,'source')
    stamp=sha(obj/'vmlinux')
    cfg=sha(obj/'.config')
    need(stamp=={32:'bf223ca8152b88ec11e060e394c6df71fc5acbc0980653e2dbf3d55c232bc610',64:'05b8129520b582aac5ebdb6094f165fb1a93a60d296899b27237e27386272e33'}[bits],'exact ELF')
    need(cfg=={32:'20ac1175f63c20bf98753bd41544191d5885b4c7853497f079d17e00614e267d',64:'ba96149b4616decc67fde3d88a12c04dd77f30e5d6906cf134f568eac1ad33be'}[bits],'exact config')
    suite=Path(suite)
    sys.path.insert(0,str(suite))
    kitpath=suite/'abi.py'
    source=kitpath.read_text()
    # Require the C3 recipe's exact directory spelling while preserving the
    # original source, toolchain and compiler flag checks in the fixture suite.
    if bits==32:
        old="a[-1]=='../tree/'+unit+'.c'"
        need(source.count(old)==1,'kernel path')
        # The private sid_board.sh mount has ended. Map just its two known
        # directories back to the exact same tree and object folder.
        need(obj.name=='out-fixed' and src==obj.parent/'kernel','private build path')
        needle="        flags=[s for s in a[1:-4] if not s.startswith('-Wp,-MD,')]"
        need(source.count(needle)==1,'compiler flag check')
        srcfix="""        root=str(self.out.parent)
        a=[v.replace('/opt/ctc12/kernel/',root+'/kernel/').replace('/opt/ctc12/out-fixed/',root+'/out-fixed/') for v in a]
        check(not any('/opt/ctc12/' in v for v in a),'unknown build path')
        check((self.out/a[-1]).resolve(strict=True)==self.out.parent/'kernel'/(unit+'.c'),'original source')"""
        source=source.replace(old,"a[-1]=='/opt/ctc12/kernel/'+unit+'.c'").replace(needle,srcfix+'\n'+needle)
    abi=types.ModuleType('abi')
    abi.__file__=str(kitpath)
    sys.modules['abi']=abi
    exec(compile(source,str(kitpath),'exec'),abi.__dict__)
    import peripheral,transport
    codec=Path(os.environ['TC'])
    if bits==32:
        cc=Path(os.environ['TOP'])/'toolchain/bin/arm-linux-androideabi-gcc-4.9.x'
        prefix=cc.parent/'arm-linux-androideabi-'
    else:
        cc=codec/'real-aarch64-linux-android-gcc'
        prefix=codec/'aarch64-linux-androidkernel-'
    matrix={};layout={};wires={};vectors={}
    base=ref/'Evidence/Board'
    original=read(base/'abi.json')
    base_fields=read(base/'layout.json')
    base_vectors=read(base/'wire.json')
    check=load(suite/'board.py','dtboard','0213c32c9c3d2ed644452dd27310811bab35b5ce1d800d8a1e7f6d4d8c210e40')
    entries=check.of_matches(obj/'vmlinux')
    rowset=read(base/'board.json')['rows']
    expected={r['path']:r['arm' if bits==32 else 'arm64'] for r in rowset}
    observed={r['path']:{q:entries[q] for q in r['compatible'] if q in entries} for r in rowset}
    need(observed==expected,'device table changed')
    print('Exact ELF verified',bits,stamp,'compatible records',sum(bool(v) for v in observed.values()),flush=True)
    with tempfile.TemporaryDirectory(dir=obj.parent.parent) as tmp:
        d=Path(tmp)
        kit=abi.Kit(bits,obj,cc,prefix,d)
        try:
            for part in (['isp','mdp'] if bits==32 else ['isp','mdp','v4']):
                extra=(suite/(part+'.c')).read_text() if part!='v4' else ''
                matrix.update(kit.unit(part,True,extra))
                if part!='v4':
                    data=kit.execute(part)
                    vectors[part]=dict(bytes=len(data),sha256=digest(data))
            need(matrix==original['values'][str(bits)] and vectors==original['vectors'],'camera and display baseline')
            print('Camera and display',len(matrix),flush=True)
            for part in base_fields:
                unit,keys=peripheral.matrix(part,bits,True)
                values=kit.measure(unit,part,keys)
                need(values==base_fields[part]['profiles'][str(bits)]['values'],part)
                layout[part]=dict(count=len(values),sha256=digest(json.dumps(values,sort_keys=True).encode()),source_sha256=sha(src/(unit+'.c')))
            print('Layouts',sum(o['count'] for o in layout.values()),flush=True)
            for part,(record,functions) in transport.parts.items():
                unit,fields=peripheral.matrix(part,bits,True)
                f=src/(unit+'.c')
                code=(f.parent/'control_compat.c' if part=='mixer' else f).read_text()
                if part=='event' and bits==64:code=code.split('#ifdef CONFIG_COMPAT\n',1)[1].split('\n#else',1)[0]
                sizes={record+'.size':fields[record+'.size']}
                extra='#define CTC_TEST_'+part.upper()+' 1\n'
                if bits==64:
                    extra+=transport.adapters
                    for n in functions:
                        fn=transport.exactly(code,n)
                        need(digest(fn.encode())==base_vectors[part]['functions'][n],n)
                        extra+='\n'+fn.replace('int '+n+'(', 'int ctc_'+n+'(',1)+'\n'
                extra+='\n'+(suite/'transport.c').read_text()
                size=kit.measure(unit,part,sizes,extra)[record+'.size']
                data=kit.execute(part)
                need(len(data)==256*size and digest(data)==base_vectors[part]['arms'][str(bits)]['sha256'],part)
                wires[part]=dict(records=256,bytes=len(data),sha256=digest(data))
            print('Records',sum(r['records'] for r in wires.values()),flush=True)
        except Exception:
            for f in sorted(d.glob('*.log'),key=lambda p:p.stat().st_mtime,reverse=True)[:2]:
                print(f.name,f.read_text(errors='replace')[-480:])
            raise
    iommu=src/'drivers/iommu/msm_iommu_domains.c'
    need('.name = "qcom,iommu-domains"' in iommu.read_text() and '.of_match_table = msm_iommu_domain_match_table' in iommu.read_text(),'name-based binding')
    need(sha(obj/'vmlinux')==stamp,'test does not modify kernel')
    save(result,dict(bits=bits,vmlinux=stamp,config=cfg,fixture_inputs=pinned,structure_sets=layout,sample_vectors=vectors,
                     surface_fields=matrix,roundtrip=wires,enabled_nodes=len(rowset),of_matches=sum(bool(v) for v in observed.values()),
                     software_only=True,iommu_source=sha(iommu)))
def c3(root,output):
    td=root/'tools/next'
    td32=td/'armv7_lab'
    w=Path(os.environ['TOP'])
    lab=Path(os.environ['LAB'])
    m=load(td/'ctc_storage12/kernel.py','acl','707e7ccd5b988a1a67f30743027e6ec7944cd0e4c9e996eab0aea266308a06f9')
    need(sha(td32/'build.py')==m.PIN,'C3 kernel recipe')
    sys.path.insert(0,str(td32))
    location=lab/'armv7-r3'
    inputs=location/'board03/build.json'
    need(sha(inputs)=='a149261d96ee147ed3ca42bea0143f6f53c1173a0c39c1214cd8d93012a1117c','base config')
    code=(td32/'build.py').read_text()
    start='        for n in patches:apply(tree,recipe/n)'
    stop="        print('PASS',mode,hashes['zImage'])"
    need(code.count(start)==code.count(stop)==1,'same script')
    code=code.replace(start,start+'\n        update_config(cfg,mode)').replace(stop,stop+'\n        measure(obj)')
    instance=types.ModuleType('c3_recipe')
    instance.update_config=m.update_config
    instance.measure=lambda obj:samples(root,32,obj,output/'abi32.json')
    exec(compile(code,str(td32/'build.py'),'exec'),instance.__dict__)
    instance.patches=read(inputs)['patches']
    instance.build('board',lab/'ctc12r2/archive01',w/'toolchain',location/'recipe01',output/'built32')
    need(sha(output/'built32/zImage')=='5b1215d3dedd46f994d40f74471d9e2a2a7285fba4a95083600abd445dff01bb','C3 product')
def arm64(root,output):
    p=Path(__file__).resolve().with_name('build_panel64.py')
    need(sha(p)=='5a5836590fda56b14e7959f4c4baae7270a6ca804ad88a08338ac416cb8f33aa','AArch64 recipe')
    code=p.read_text()
    needle="        save(dest/'curve.json',summary)"
    need(code.count(needle)==1,'callback')
    code=code.replace(needle,needle+'\n        measure(out)')
    instance=types.ModuleType('panel_recipe')
    instance.measure=lambda obj:samples(root,64,obj,output/'abi64.json')
    exec(compile(code,str(p),'exec'),instance.__dict__)
    patch=Path(os.environ['LAB'])/'ctc12r2/archive01/kernel-r2/brightness.patch'
    instance.build(root,patch,output/'built64')
    need(sha(output/'built64/Image.gz')=='467dd280d3fde1fedef5ff41fbcadd83ac0b5329b18d61fc3e27db2e0edf5aab','R11 board kernel')
def main(bits,root,output):
    need(bits in (32,64) and os.getuid()!=0 and output.parent.is_dir() and output.resolve()==output and not output.exists(),'new scratch')
    os.umask(0o077)
    output.mkdir(mode=0o700)
    (c3 if bits==32 else arm64)(root,output)
    print('PASS exact image ABI',bits)
if __name__=='__main__':main(int(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]))
