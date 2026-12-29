"""Verify the offline R9 kernel against the exact Rev11 DT and the working HW1 package.
No hardware or network access. Does not modify any image, build a boot image or simulate a boot loader.
"""
from pathlib import Path
import hashlib, gzip, struct, json, sys, zipfile
HOME=Path(__file__).resolve().parent
REV=HOME.parent/'Native64-Rev11/Evidence'
CORE=HOME.parent/'Native64-12L-Core'
PACKAGE=HOME.parents[1]/'SM-G5309W-R11.4-Lite-HW1/Packages/SM-G5309W-R11.4-Lite-HW1-Android11-LineageOS18.1-Magisk311.zip'
def check(test,why):
    if not test:raise ValueError(why)
def digest(b):return hashlib.sha256(b).hexdigest()
def read(f):return json.loads(f.read_bytes())
def verify_files():
    actual={p.name:digest(p.read_bytes()) for p in HOME.iterdir() if p.is_file() and p.name!='SHA256SUMS.txt'}
    expected={n:h for h,n in (line.split('  ',1) for line in (HOME/'SHA256SUMS.txt').read_text('utf-8').splitlines())}
    check(expected==actual,'file list')
def decode(dtb):
    def u32(at):return struct.unpack_from('>I',dtb,at)[0]
    magic,length,tree,strings,_,ver,_,_,nstr,ntree=struct.unpack_from('>10I',dtb)
    check(magic==0xd00dfeed and len(dtb)==length and ver==17 and max(strings+nstr,tree+ntree)<=length,'DT header')
    nodes={};stack=[];i=tree
    while i+4<=tree+ntree:
        tok=u32(i);i+=4
        if tok==1:
            end=dtb.index(b'\0',i,tree+ntree)
            stack.append(dtb[i:end].decode('ascii'))
            key='/'.join(stack) or '/'
            check(key not in nodes,'repeated node')
            nodes[key]={}
            i=(end+4)&~3
        elif tok==2:
            check(stack,'unpaired node');stack.pop()
        elif tok==3:
            length,offset=u32(i),u32(i+4);i+=8
            check(offset<nstr and i+length<=tree+ntree and stack,'property outside DT')
            a=strings+offset
            key=dtb[a:dtb.index(b'\0',a,strings+nstr)].decode('ascii')
            props=nodes['/'.join(stack) or '/']
            check(key not in props,'duplicate property')
            props[key]=dtb[i:i+length]
            i=(i+length+3)&~3
        elif tok==4:continue
        elif tok==9:
            check(not stack,'unfinished DT');return nodes
        else:raise ValueError('malformed DT')
    raise ValueError('truncated DT')
def cells(v):return struct.unpack('>'+str(len(v)//4)+'I',v)
def get_inputs():
    live=read(REV/'live-board.json')
    dt=(REV/'ctc-rev11.dtb').read_bytes()
    check(digest(dt)==live['dtb']=='0990a71cf88727fcbb03cce94463252c84194bff8f494eb958922919e15b6c1a','Rev11 DTB')
    check(live['model']=='SM-G5309W' and live['bootloader']=='G5309WKEU1AOI1' and live['matches']==live['compared']==98 and
          live['cpu_possible']=='0-3' and live['os']=='armv7l:zygote32:armeabi-v7a,armeabi','hardware sample')
    with zipfile.ZipFile(PACKAGE) as z:
        check(z.namelist().count('boot.img')==1 and z.getinfo('boot.img').file_size<13<<20,'HW1 boot')
        boot=z.read('boot.img')
    check(digest(boot)=='1e5f0b3ab787936d43b7d952a78f6c714a91693edf069e8964850429dc7291d6' and
          boot.find(dt)==6356992 and boot.count(dt)==1 and boot[:8]==b'ANDROID!','HW1 provenance')
    r9=read(CORE/'Kernel/board-build.json')['build']
    sym=read(HOME/'board-symbols.json')
    check(sym['elf']==r9['vmlinux']=='7c558391c6ce9bbf8bcea35c93779691e597c10519b628a78fe4abe3d5438154','R9 build')
    cf=(CORE/'Kernel/board.config').read_bytes()
    check(digest(cf)==r9['.config'],'config match')
    options=set(cf.decode().splitlines())
    required={'ARM64','COMPAT','ARCH_MSM8916','SMP','MSM_SCM','MSM_PM','HOTPLUG_CPU','ARM64_CPU_SUSPEND',
              'EXT4_FS_SECURITY','EXT4_FS_POSIX_ACL','FS_POSIX_ACL','CTC_DT_SIMSLOT'}
    check('CONFIG_NR_CPUS=4' in options and all('CONFIG_'+k+'=y' in options for k in required),'config options')
    packed=(CORE/'BoardOnly/kernel-aarch64.gz').read_bytes()
    check(digest(packed)==r9['arch/arm64/boot/Image.gz'],'archive')
    image=gzip.decompress(packed)
    check(digest(image)==r9['arch/arm64/boot/Image']=='4c0420717e16cd79877a2afdb3bca13f1b7dba33c7293baa2d87bb506479b6b7','kernel digest')
    return live,decode(dt),boot,packed,image,sym
def registrations(image,sym):
    off=sym['offsets'];base=int(sym['text'],16)
    check(off['_text']==0 and off['__bss_start']==len(image)<off['_end'],'image and memory sections')
    def ptr(i):
        check(0<=i<=len(image)-8 and i%8==0,'table bounds')
        p=struct.unpack_from('<Q',image,i)[0]-base
        check(0<=p<len(image),'out of image')
        return p
    table={}
    for i in range(off['__cpu_method_of_table'],off['__cpu_method_of_table_end'],8):
        obj=ptr(i);name=ptr(obj)
        method=image[name:image.index(b'\0',name,name+64)].decode('ascii')
        check(method not in table,'method collision')
        table[method]=obj
    check(set(table)=={'psci','spin-table','qcom,arm-cortex-acc'},'CPU method registry')
    obj=table['qcom,arm-cortex-acc']
    check(obj==off['msm_cortex_a_ops'],'registered object')
    # arm64/include/asm/cpu_ops.h with HOTPLUG_CPU and ARM64_CPU_SUSPEND enabled.
    funcs=['msm_cpu_init','msm_cpu_prepare','msm_cpu_boot','msm_cpu_postboot',None,'msm_wfi_cpu_die','msm_pm_collapse']
    for j,k in enumerate(funcs,1):
        if k is None:check(image[obj+8*j:obj+8*j+8]==bytes(8),'optional cpu_disable')
        else:check(ptr(obj+8*j)==off[k] and off[k]%4==0,'CPU function '+k)
    return list(table),[k for k in funcs if k]
def cpu_check(nodes,live,methods):
    check(cells(nodes['/']['qcom,board-id'])==(0xce08ff01,11) and
          cells(nodes['/']['qcom,msm-id'])==(206,0),'board identity')
    handles={};rows=[]
    for path,p in nodes.items():
        if 'phandle' not in p:continue
        handle,=cells(p['phandle'])
        check(handle not in handles and handle>0,'DT handle')
        handles[handle]=path
    cpus=sorted(path for path in nodes if path.startswith('/cpus/cpu@') and path.count('/')==2)
    check(len(cpus)==4,'cpu count')
    for i,path in enumerate(cpus):
        node=nodes[path]
        check(node['device_type']==b'cpu\0' and node['compatible']==b'arm,armv8\0' and cells(node['reg'])==(i,),'cpu type')
        for prop in ('reg','compatible','enable-method'):
            obs=live['records'][path+'/'+prop]
            check(obs['image']==obs['live']==digest(node[prop]),'phone CPU property '+prop)
        method=node['enable-method'].decode('ascii').rstrip('\0')
        check(method in methods and method=='qcom,arm-cortex-acc','CPU driver')
        handle,=cells(node['qcom,acc'])
        check(handle in handles,'missing clock controller')
        ref=nodes[handles[handle]]
        regs=cells(ref['reg'])
        check(ref['compatible']==node['enable-method'] and len(regs)==4 and regs[1]>=24 and
              all(p.get('status',b'okay\0') in (b'ok\0',b'okay\0') for p in (node,ref)),'clock controller')
        rows.append(dict(cpu=i,driver=method,controller=handles[handle],span=regs[1]))
    check(len({r['controller'] for r in rows})==4,'distinct controllers')
    return rows
def assess(live,nodes,boot,packed,image,sym):
    methods,callbacks=registrations(image,sym)
    cpus=cpu_check(nodes,live,methods)
    zsize,kaddr,rdsize,rdaddr,second,_,tags,page,dt,_=struct.unpack_from('<10I',boot,8)
    check(zsize>0 and second==0 and page==2048 and boot[page+36:page+40]==b'\x18\x28\x6f\x01','HW1 zImage')
    check(image[56:60]==b'ARM\x64' and image[16:24]==bytes(8),'3.10 Image')
    entry,=struct.unpack_from('<Q',image,8)
    check(entry==0x80000 and kaddr%(2<<20)!=entry,'different load convention')
    mem=live['memory_cells']
    check(mem==[0,0x80000000,0,0x20000000,0,0xa0000000,0,0x20000000],'phone memory')
    banks=[(mem[i+1],mem[i+1]+mem[i+3]) for i in (0,4)]
    a=banks[0][0]+entry
    b=a+sym['offsets']['_end']
    check(a%(2<<20)==entry and a<b<banks[0][1] and b<tags<rdaddr and rdaddr+rdsize<banks[0][1],'lower-bound footprint')
    reserved=[];dynamic=[]
    for path,p in nodes.items():
        if not path.startswith('/memory/') or path.count('/')!=2 or 'reg' not in p:continue
        start,size=struct.unpack('>QQ',p['reg'])
        if not start:dynamic.append(path);continue
        check(b<=start or start+size<=a,'fixed DT memory collision')
        reserved.append(path)
    check(len(reserved)>=4 and len(dynamic)>=3,'DT memory ranges')
    align=lambda n: (n+page-1)//page*page
    overhead=page+align(rdsize)+align(dt)+len(b'SEANDROIDENFORCE')
    check(len(boot)==overhead+align(zsize),'v0 extent')
    cap=13<<20
    check(len(image)>cap and align(len(packed))+overhead<=cap,'sizes')
    return dict(model=live['model'],loader=live['bootloader'],phone_abi=live['os'],board_abi='AArch64 + COMPAT',
                cpu_properties_same_as_phone=12,controllers_from_dtb=cpus,compiled_methods=methods,linked_callbacks=callbacks,
                ext4_acl_config=True,partition_bytes=cap,raw_bytes=len(image),gzip_bytes=len(packed),
                estimated_total_only_if_reusing_hw1_other_lengths=overhead+align(len(packed)),
                old_offset_in_2m=kaddr%(2<<20),required_offset_in_2m=entry,
                nominal_load_offset_matches=False,linked_memory_lower_bound=b-a,
                fixed_memory_clear_in_hypothesis=reserved,dynamic_memory_unchecked=dynamic,
                handoff_confirmed=False,firmware_decompression_confirmed=False,phone_tested_arm64=False,
                boot_image_created=False,flashable=False)
def regress(items):
    import copy
    cases=[]
    def reject(label,fn):
        try:fn()
        except ValueError:cases.append(label)
        else:raise ValueError('missed '+label)
    live,nodes,boot,packed,image,sym=items
    for i in range(4):
        path='/cpus/cpu@'+str(i)
        for key,val in (('qcom,acc',bytes(4)),('enable-method',b'unknown\0')):
            altered=copy.deepcopy(nodes)
            altered[path][key]=val
            reject(str(i)+' '+key,lambda:cpu_check(altered,live,['qcom,arm-cortex-acc']))
    for slot in [1,2,3,4,6,7]:
        altered=bytearray(image)
        start=sym['offsets']['msm_cortex_a_ops']+8*slot
        altered[start:start+8]=bytes(8)
        reject('callback '+str(slot),lambda:registrations(altered,sym))
    altered=bytearray(image);altered[56]=0
    reject('image type',lambda:assess(live,nodes,boot,packed,altered,sym))
    altered=bytearray(image);altered[8:16]=int(0x8000).to_bytes(8,'little')
    reject('wrong offset',lambda:assess(live,nodes,boot,packed,altered,sym))
    return cases
def result():
    items=get_inputs()
    info=assess(*items);info['negative_checks']=regress(items)
    return info
def cross_storage():
    report=read(HOME/'storage.json')
    check(report['virtual'] and not report['phone'] and not report['android_framework']
          and report['cpu']=='Cortex-A53' and report['memory_mib']==1024 and report['scratch_mib']==64,'virtual scope')
    sample=read(HOME.parent/'Android12L-Isolated/Storage/micro.json')
    raw=gzip.decompress((CORE/'VirtOnly/kernel.gz').read_bytes())
    check(digest(raw)==report['kernel']==read(CORE/'Kernel/media-build.json')['build']['arch/arm64/boot/Image']
          and report['fixture']==sample['blank'] and report['programs']['32']!=report['programs']['64'],'guest sources')
    runs=report['runs']
    check([r['first'] for r in runs]==[32,64,64,32] and runs[0]==runs[3] and runs[1]==runs[2],'repeated fixture')
    for row in runs:
        a=row['first'];b=96-a
        expected=['DUAL machine=aarch64 kernel=3.10.28 cpus=4 first='+str(a)]
        expected+=['DUAL step=%d bits=%d uid=%d ok'%(step,bits,1023 if step<5 else 10123)
                   for step,bits in [(1,a),(2,b),(3,a),(5,a),(6,b),(4,32),(4,64),(7,32),(7,64)]]
        expected+=['DUAL pass first=%d updates=1000 sparse_offset=4294967552 private_records=256 readonly=1'%a]
        binary=b''.join(struct.pack('<II',i,a^i) for i in range(256))
        check(row['fsck'] and row['steps']==expected and row['private_sha256']==digest(binary),'storage round trip')
    src=HOME.parents[1]/'tools/next/ctc_storage12/dual_guest.c'
    if src.is_file():check(digest(src.read_bytes())==report['source'],'guest source')
    print('通过。双向存储 4 轮，跨 4 GiB 读写、目录权限继承和重挂载核对一致。')
if __name__=='__main__':
    if sys.argv[1:]==['--report']:
        print(json.dumps(result(),indent=2,sort_keys=True))
    else:
        check(len(sys.argv)==1,'arguments')
        verify_files();obs=result();cross_storage()
        check(obs==read(HOME/'result.json'),'observations')
        print('通过。4 个 CPU 节点、12 项实机属性、6 个回调及 16 项反例均已核对。')
        print('仅确认内核静态匹配，未验证真机 64 位交接，不生成刷机文件。')
