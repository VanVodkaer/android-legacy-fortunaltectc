"""Export only offline kernel material. Never reads from a device or creates a flashable ZIP."""
from pathlib import Path
import tempfile, tarfile, gzip, json, os, hashlib, shutil, re, subprocess as sp
top=Path(os.environ['TOP'])
lab=Path(os.environ['LAB'])
here=Path(__file__).resolve().parent
work=Path(os.environ['WORK'])
out=work/'SM-G5309W-Lab/ARM64'
k=lab/'arm64'
v=k/'verification'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def copy(src,dst):
    dst.parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(src,dst)
    assert sha(src)==sha(dst)
def write(p,s):
    p.parent.mkdir(exist_ok=True,parents=True)
    p.write_text(s)
def report(p,v):write(p,json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def pack(folder,path):
    files=sorted(p for p in folder.rglob('*') if p.is_file())
    sums=''.join(sha(p)+'  '+p.relative_to(folder).as_posix()+'\n' for p in files)
    m=folder/'SHA256SUMS'
    write(m,sums);files.append(m)
    with path.open('wb') as raw, gzip.GzipFile(filename='',fileobj=raw,mode='wb',mtime=0,compresslevel=3) as z,tarfile.open(mode='w|',fileobj=z,format=tarfile.GNU_FORMAT) as t:
        for f in files:
            assert f.is_file() and not f.is_symlink()
            i=tarfile.TarInfo(f.relative_to(folder).as_posix())
            i.size=f.stat().st_size;i.mtime=0;i.mode=0o755 if f.suffix=='.sh' else 0o644
            with f.open('rb') as stream:t.addfile(i,stream)
    with tarfile.open(path,'r|gz') as t:
        seen=set()
        for i in t:
            assert i.isfile() and i.name not in seen
            seen.add(i.name)
            f=folder/i.name
            assert hashlib.sha256(t.extractfile(i).read()).hexdigest()==sha(f)
        assert len(seen)==len(files)
def build(temp):
    raw=top/'build/rev11.dts'
    keys=('Samsung FORTUNA PROJECT Rev11','0xce08ff01 0x0b','qcom,arm-cortex-acc','stm,k2hh','zinitix,bt541_ts_device','HX8389C qhd','0x86800000 0x00 0x5a00000','0x8c200000 0x00 0x600000')
    selected=sorted({l.strip() for l in raw.read_text().splitlines() if any(x in l for x in keys)})
    assert len(selected)==9 and all(len(x)<125 for x in selected)
    ref=temp/'reference/rev11-properties.txt'
    write(ref,'// Filtered properties from decompiled Rev11 device tree (not DTS input)\n// SHA256 before filtering '+sha(raw)+'\n'+'\n'.join(selected)+'\n')
    sp.run(['python3',here/'verify_board.py'],check=True,env={**os.environ,'REV11_DTS':str(ref)})
    labels={'linux':'6.18.71-mainline','out-oem':'3.10.28-msm8916','out-generic310':'3.10.28-virt'}
    assert (v/'recheck.log').read_text()==''
    patch=v/'samsung-ctc-arm64.patch'
    files=re.findall(r'^\+\+\+ b/(\S+)$',patch.read_text(),re.M)
    assert len(files)==10 and len(set(files))==10
    assert all(sha(k/'samsung'/f)==sha(v/'rebuild/kernel28r'/f) for f in files)
    copy(patch,temp/'source'/patch.name)
    result={}
    for folder,label in labels.items():
        root=k/folder
        folder_out=temp/'kernels'/label
        for src,dst in [('.config','kernel.config'),('arch/arm64/boot/Image.gz','Image.gz')]:
            a=root/src
            copy(a,folder_out/dst)
            if folder=='linux':continue
            b=v/'rebuild'/('ctc-rebuild-a-'+folder)/src
            x,y=sha(a),sha(b)
            assert x==y
            result[label+'/'+dst]={'build':x,'rebuild':y}
    tools='arm64_lab.sh build_oem64.sh select_net.sh verify_board.py msm8916-samsung-fortunaltectc.dts run_virt.sh qemu_console.py CtcRuntime.java virt_check.c'
    for f in tools.split():copy(here/f,temp/'source'/f)
    copy(k/'msm8916-samsung-fortunaltectc.dtb',temp/'reference/msm8916-samsung-fortunaltectc.dtb')
    copy(k/'board-report.json',temp/'checks/board.json')
    copy(k/'samsung/COPYING',temp/'source/COPYING-Samsung')
    for f in ['COPYING','LICENSES/preferred/GPL-2.0','LICENSES/exceptions/Linux-syscall-note']:
        copy(lab/'src/linux-6.18.71'/f,temp/'source/mainline'/f)
    pins={}
    for line in (v/'input.sha').read_text().splitlines():
        x,s=line.split('  ',1)
        p=lab/s
        name=s if s.startswith('arm64/control') else Path(s).name
        assert sha(p)==x
        pins[name]={'size':p.stat().st_size,'sha256':x}
    assert len(pins)==7
    t=json.loads((lab/'checkout/prebuilts@gcc@linux-x86@aarch64@aarch64-linux-android-4.9.json').read_text())
    pins['Samsung GCC']={key:t[key] for key in ('sha','remote','path')}
    report(temp/'checks/inputs.json',pins)
    report(temp/'checks/rebuild.json',result)
    summary=[]
    for part in ('gen-',''):
        for bits in (32,64):
            path=lab/f'logs/virt-{part}arm{bits}-java.log'
            log=path.read_text(errors='replace')
            assert 'NATIVE word=64 binder=8 ok=1' in log and 'NATIVE word=32 binder=8 ok=1' in log
            assert f'bits={bits} result=2096128 PASS' in log and 'RESULT PASS' in log
            assert log.strip().endswith(f'PASS arm{bits} java')
            if part:assert 'LEGACY_NET loopback=ok tag=ok untag=ok stats_header=ok owner=ipv4,ipv6 quota2=ipv4,ipv6' in log
            assert not re.search('Kernel panic|Internal error|Oops:|BUG:|RESULT FAIL',log)
            partial=[l for l in log.splitlines() if l.startswith(('GUEST ','NATIVE ','LEGACY_NET ','ANDROID ','CTC_SHELL_STARTED','ro.system.','ANDROID_ART ','RESULT ','PASS ','EXIT ','/sys/devices/system/cpu/online','/proc/meminfo '))]
            assert len(partial)>=13
            summary+=['## '+path.name,'Full local log SHA256 '+sha(path),'Kernel diagnostic register dumps '+str(log.count('PC is at '))]+partial+['']
    write(temp/'checks/console-excerpts.txt','\n'.join(summary)+'\n')
    copy(here/'arm64-cn.md',temp/'README.md')
    out.mkdir(parents=True,exist_ok=True)
    for f in (temp/'checks').iterdir():copy(f,out/'Verification'/f.name)
    copy(here/'arm64-cn.md',out/'实验报告.md')
    copy(lab/'download/linux-6.18.71.tar.xz',out/'Source/linux-6.18.71.tar.xz')
    name='SM-G5309W-ARM64-offline-lab.tar.gz'
    pack(temp,temp.parent/name)
    copy(temp.parent/name,out/name)
    print(name,sha(out/name))
if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=lab) as d:build(Path(d)/'archive')

