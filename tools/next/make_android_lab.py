#!/usr/bin/env python3
"""Build an offline, hash-checked ARM guest fixture from real image outputs."""
from pathlib import Path
import sys,os,struct,json,shutil,gzip,subprocess as sp,tempfile,re
from bootimage import parse_newc,emit_newc
from run_android_lab import sha,check
lab=Path(os.environ['LAB']).resolve()
here=Path(__file__).resolve().parent
def read_ramdisk(p):
    b=p.read_bytes()
    if b.startswith(b'\x1f\x8b'):data=gzip.decompress(b)
    elif b.startswith(b'070701'):data=b
    else:data=sp.check_output(['lz4','-dc',p])
    files={e.name.removeprefix('./'):e for e in parse_newc(data)}
    return data,files
def save_boot(arm64,ram,output):
    b,files=read_ramdisk(ram)
    init=files['init'].data
    check(init[:4]==b'\x7fELF' and init[4]==(2 if arm64 else 1),'wrong init ABI')
    if arm64:
        check('fstab.ctcvirt' in files and b'/dev/block/vda' in files['fstab.ctcvirt'].data,'missing guest fstab')
        payload=b
    elif 'second_stage_resources' in files:
        # Keep the whole S-v2 first stage, including /second_stage_resources
        # and ramdisk properties. Replace only the virtual disk table.
        check('fstab.qcom' in files and 'fstab.ctcvirt' not in files,'unexpected board fstab')
        newtab=files['fstab.qcom']
        newtab.name='fstab.ctcvirt'
        newtab.data=(here/'a53_root/fstab.ctcvirt').read_bytes()
        payload=emit_newc(files.values())
        result={e.name:e for e in parse_newc(payload)}
        check(set(result)==(set(files)-{'fstab.qcom'})|{'fstab.ctcvirt'},'unexpected guest cpio change')
        check(all(result[k].data==v.data for k,v in files.items() if k!='fstab.qcom'),'modified first stage')
    else:
        with tempfile.TemporaryDirectory(dir=lab) as td:
            d=Path(td)
            for name in ['debug_ramdisk','dev','mnt','proc','sys']:
                (d/name).mkdir(mode=0o755)
            (d/'init').write_bytes(init)
            (d/'init').chmod(0o755)
            (d/'fstab.ctcvirt').write_bytes((here/'a53_root/fstab.ctcvirt').read_bytes())
            items=[d]+sorted(d.iterdir())
            for p in items:os.utime(p,(0,0))
            listing=b''.join(os.fsencode(p.relative_to(d))+b'\0' for p in items)
            payload=sp.check_output(['cpio','--quiet','--null','-o','--format=newc','--owner=0:0','--reproducible'],cwd=d,input=listing)
        check(next(e for e in parse_newc(payload) if e.name=='init').data==init,'first stage changed')
    output.write_bytes(gzip.compress(payload,compresslevel=6,mtime=0))
def diff_blocks(src,raw,out):
    check(src.stat().st_size==raw.stat().st_size and src.stat().st_size%4096==0,'incorrect ext4 sizes')
    changed=0
    with src.open('rb') as a,raw.open('rb') as b,out.open('xb') as f:
        f.write(b'CTCVM001')
        for block in range(src.stat().st_size//4096):
            left=a.read(4096);right=b.read(4096)
            if left==right:continue
            f.write(struct.pack('<I',block)+right)
            changed+=1
    check(0<changed<32768,('review virtual overlay',changed))
    return changed
def build(which,tag):
    check(which in ('reference','ctc','a53') and re.fullmatch('[a-z0-9-]+',tag),'target')
    out=lab/'guest-tests'/tag/'demo'
    out.mkdir(parents=True,exist_ok=False)
    arm64=which=='a53'
    if arm64:
        prod=lab/'a53-product/out/target/product/ctcvirt64'
        disk=lab/'a53-product/system.ext4'
        raw=disk
        kernel=lab/'guest64a/out/arch/arm64/boot/Image.gz'
        ram=prod/'ramdisk.img'
    else:
        area=lab/'virtual32'
        disk=lab.parent/'build/system.img' if which=='reference' else area/'ctc-system.raw'
        ram=area/'ref-r11-initrd.gz' if which=='reference' else lab/'los19/out/target/product/fortunaltectc/ramdisk.img'
        kernel=lab/'arm32/out-fixed/arch/arm/boot/zImage'
        env=os.environ.copy()
        env.update(SOFTGL='1',CTC_CAPTURE='1',ICOUNT='0')
        sp.run([sys.executable,'-B',here/'virt_overlay.py',which],env=env,check=True)
        raw=area/(which+'-emulator.raw')
        changed=diff_blocks(disk,raw,out/'virtual.delta')
        print('Virtual copy changed',changed,'4KiB blocks',flush=True)
        shutil.copyfile(area/(which+'-emulator-edits.json'),out/'virtual-changes.json')
    save_boot(arm64,ram,out/'first.gz')
    check(disk.is_file() and not disk.is_symlink() and disk.resolve().is_relative_to(lab.parent),disk)
    sp.run(['cp','--reflink=auto','--sparse=always',disk,out/'system.ext4'],check=True)
    check(sha(disk)==sha(out/'system.ext4'),disk)
    for f in [here/'monitor_init.py',here/'run_android_lab.py',kernel]:
        shutil.copyfile(f,out/f.name)
    if which!='reference':
        apps=lab/'app-tests/verified'
        record=json.loads((apps/'apps.json').read_text())
        for bits in ([32,64] if arm64 else [32]):
            name='Probe%d.apk'%bits
            info=record[name]
            check(info['verified'] and not info['permissions'] and sha(apps/name)==info['sha256'],name)
            shutil.copyfile(apps/name,out/name)
    if arm64:
        w=Path(os.environ['WORK'])/'work'
        for name,f,hsh in [
            ('Weichi64.apk',lab/'mobile64/w02/arm64/Weichi64.apk','b09f994527ef1c468aa3ed5e8594e000473ef44e6ae7ba04240cf2dfbc517bc0'),
            ('TestInput.apk',w/'r12/virtual_input/probe.apk','64e31f0c90b56c5fe205bf6c87c10dfeb7e11ff424354f75f5218e49932fa4e2')]:
            check(sha(f)==hsh,name)
            shutil.copyfile(f,out/name)
    descriptor={'arch':'arm64' if arm64 else 'arm','sdk':30 if which=='reference' else 32,
                'source':which,'source_ramdisk':sha(ram),'guest_system':sha(raw),
                'sha256':{p.name:sha(p) for p in sorted(out.iterdir()) if p.is_file()}}
    if arm64:
        from raw_ext4 import Ext4
        import a53_ime
        descriptor['ime']=a53_ime.verify(Ext4(out/'system.ext4'))
    (out/'guest.json').write_text(json.dumps(descriptor,indent=2,sort_keys=True)+'\n')
    print('Prepared',tag,descriptor['arch'],descriptor['guest_system'],flush=True)
if __name__=='__main__':build(*sys.argv[1:])

