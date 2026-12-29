"""Compare public DT properties for Rev11; build an offline-only arm64 board description."""
from pathlib import Path
from subprocess import check_output,run
import os,json,re,hashlib,struct,gzip
lab=Path(os.environ['LAB'])
rel=lab/'arm64'
top=lab.parent
source=Path(__file__).parent
kernel=lab/'src/linux-6.18.71'
dev=kernel/'arch/arm64/boot/dts/qcom'
dtc=rel/'linux/scripts/dtc/dtc'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dt(file):
    name=file.stem
    pp=rel/(name+'.pp')
    f=rel/(name+'.dtb')
    run(['gcc','-E','-nostdinc','-undef','-D__DTS__','-x','assembler-with-cpp','-Iinclude','-I'+str(dev),str(file),'-o',pp],check=True,cwd=kernel)
    r=run([dtc,'-I','dts','-O','dtb','-o',f,pp],capture_output=True,text=True,check=True)
    diagnostics=[row.split('Warning ',1)[-1] for row in r.stderr.splitlines() if 'Warning ' in row]
    return f,diagnostics
def fdt(f,node,key,kind='x'):
    s=check_output(['fdtget','-t',kind,f,node,key],text=True).strip()
    if kind=='s':return s
    return [int(i,16) for i in s.split()]
def reg(addr,size):return [0,addr,0,size]
old=Path(os.environ.get('REV11_DTS',top/'build/rev11.dts')).read_text()
assert 'Samsung FORTUNA PROJECT Rev11' in old and 'qcom,board-id = <0xce08ff01 0x0b>;' in old
for sub in ('qcom,arm-cortex-acc','stm,k2hh','zinitix,bt541_ts_device','HX8389C qhd','0x86800000 0x00 0x5a00000','0x8c200000 0x00 0x600000'):
    assert sub in old,sub
reference,w1=dt(dev/'msm8916-samsung-grandprimelte.dts')
board,w2=dt(source/'msm8916-samsung-fortunaltectc.dts')
assert w1==w2,(len(w1),len(w2))
assert fdt(board,'/','qcom,board-id')==[0xce08ff01,11]
assert fdt(board,'/','qcom,msm-id')==[206,0]
assert fdt(board,'/memory@80000000','reg')==reg(0x80000000,0x20000000)+reg(0xa0000000,0x20000000)
assert fdt(board,'/reserved-memory/mpss@86800000','reg')==reg(0x86800000,0x05a00000)
assert fdt(board,'/reserved-memory/wcnss','alloc-ranges')==reg(0x8c200000,0x600000)
nodes=check_output(['fdtget','-l',board,'/reserved-memory'],text=True).split()
ranges=[]
for node in nodes:
    prefix='/reserved-memory/'+node
    if '@' not in node:continue
    bank,start,pages,size=fdt(board,prefix,'reg')
    assert not bank and not pages and size>0
    ranges.append((start,start+size,node))
ranges.append((0x8c200000,0x8c800000,'wcnss (allocation window)'))
ranges.sort()
assert ranges[0][0]==0x85a00000 and ranges[-1][1]==0x8c800000
for a,b in zip(ranges,ranges[1:]):assert a[1]==b[0],(a,b)
tp='/soc@0/i2c@78b9000/touchscreen@20'
for name,val in (('touchscreen-size-x',540),('touchscreen-size-y',960),('reg',32)):
    assert fdt(board,tp,name)==[val],name
assert fdt(board,tp,'compatible','s')=='zinitix,bt541'
assert fdt(board,tp,'interrupts-extended')[1]==13
assert fdt(board,'/regulator-vdd-tsp-a','gpio')[1]==73
for k in range(4):assert fdt(board,'/cpus/cpu@'+str(k),'enable-method','s')=='psci'
result={'model':fdt(board,'/','model','s'),'status':'offline-only; no flash or firmware changes',
        'msm_id':206,'qcom_board_id':['0xce08ff01',11],'memory_bytes':1073741824,
        'reserved_starts_and_exclusive_ends':[[hex(a),hex(b),s] for a,b,s in ranges],
        'touch':'zinitix,bt541 i2c@78b9000, address 0x20, IRQ 13, VDD_EN 73, 540x960',
        'panel':'HX8389C unsupported in upstream DT',
        'application_processors':4,'downstream_cpu_method':'qcom,arm-cortex-acc',
        'mainline_lab_cpu_method':'psci','dtc_warnings_shared_with_upstream':len(w2),
        'dtb_sha256':sha(board),'kernels':{}}
for folder in ('linux','out-oem','out-generic310'):
    root=rel/folder
    image=root/'arch/arm64/boot/Image'
    comp=root/'arch/arm64/boot/Image.gz'
    assert gzip.decompress(comp.read_bytes())==image.read_bytes()
    head=image.read_bytes()[:64]
    assert head[56:60]==b'ARM\x64'
    offset=struct.unpack_from('<Q',head,8)[0]
    with (root/'vmlinux').open('rb') as stream:elf=stream.read(64)
    assert elf[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<H',elf,18)[0]==183
    cfg=(root/'.config').read_text().splitlines()
    for item in ['ARM64=y','ANDROID_BINDER_IPC=y','NR_CPUS=4','COMPAT=y','SECURITY_SELINUX=y']:
        assert 'CONFIG_'+item in cfg,(folder,item)
    if folder!='out-generic310':
        assert 'CONFIG_MMC_SDHCI_MSM=y' in cfg
    if folder!='out-oem':
        for item in ['VIRTIO_BLK=y','SERIAL_AMBA_PL011=y']:
            assert 'CONFIG_'+item in cfg,(folder,item)
    if folder=='out-oem':
        assert 'CONFIG_ARCH_MSM8916=y' in cfg
        assert 'msm_cortex_a_ops' in (root/'System.map').read_text()
    if folder!='linux':
        for opt in ('NETFILTER_XT_MATCH_QTAGUID','NETFILTER_XT_MATCH_QUOTA2','IP_NF_IPTABLES','IP6_NF_IPTABLES','ANDROID_PARANOID_NETWORK'):
            assert 'CONFIG_'+opt+'=y' in cfg,(folder,opt)
    if folder=='out-generic310':
        assert 'CONFIG_ARCH_VEXPRESS=y' in cfg and 'CONFIG_ARCH_MSM8916=y' not in cfg
    result['kernels'][folder]={'header':'AArch64','image_size':image.stat().st_size,'compressed_bytes':comp.stat().st_size,'text_offset':hex(offset),'sha256_gz':sha(comp),'config':sha(root/'.config')}
(rel/'board-report.json').write_text(json.dumps(result,indent=2)+'\n')
print('PASS',len(ranges),'contiguous reserved areas, ACC vs PSCI, kernel ELF and headers, touch wiring, board and RAM')
print('dtc additional warnings',len(w2)-len(w1),'baseline',len(w1))
for k,v in result['kernels'].items():print(k,v['text_offset'],v['compressed_bytes'])

