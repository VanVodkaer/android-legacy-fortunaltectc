"""Exercise two temporary, ordinary filesystem images. No block devices and no phone I/O."""
import sys, os, tempfile, struct, gzip, difflib, json, shutil, subprocess, re
from pathlib import Path
from sdk import sha, digest, SONAME, check, AP, DIAGNOSED
from check_audio import check_mounts
from fix import SYSTEM, validate_mounts
from startup import first, ORIGINAL
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from raw_ext4 import Ext4
from bootimage import read_image, HDR, FOOT, pad, android_id, BOOT

TABLE='/system/vendor/etc/fstab.qcom'
LIB='/system/vendor/lib/hw/'+SONAME
OLD_BOOT='79de6cef5ce99cadc7fe6824c30505cd17267593b5cdd93c6a127b953b2df054'
NEW_HAL='c193cc0f93b4519a1a43cf364776869f397da2c7049694e3f68f40642a4aacf0'

def parse(raw):
    pos=0
    seen=set()
    while pos<len(raw):
        check(raw[pos:pos+6]==b'070701','newc')
        n=int(raw[pos+54:pos+62],16)
        size=int(raw[pos+94:pos+102],16)
        start=pos+110
        name=raw[start:start+size-1].decode('ascii')
        check(size and raw[start+size-1]==0 and name not in seen and '..' not in name and
              not name.startswith('/'),'newc path')
        seen.add(name)
        off=(start+size+3)&~3
        check(off+n<=len(raw),'newc length')
        yield name,raw[pos:off],raw[off:off+n]
        pos=(off+n+3)&~3
        if name=='TRAILER!!!':
            check(not any(raw[pos:]),'padding')
            return
    raise ValueError('trailer')

def verify_boot(raw,old_fstab,new_fstab,stage,*,verified_output=None):
    check(digest(raw)==OLD_BOOT,'old board pair')
    h,parts,cmd,tail=read_image(raw)
    check(tail==FOOT and not parts[2] and h[8]==2048,'header')
    src=list(parse(gzip.decompress(parts[1])))
    old={n:d for n,_,d in src}
    check(len(old)==14 and old['fstab.qcom']==old_fstab and digest(old['init'])==ORIGINAL,'session source')
    new={**old,'fstab.qcom':new_fstab,'init':stage}
    buf=bytearray()
    for name,header,_ in src:
        data=new[name]
        buf+=header[:54]+b'%08x'%len(data)+header[62:]+data
        buf+=b'\0'*(-len(buf)%4)
    buf+=b'\0'*(-len(buf)%256)
    ram=gzip.compress(buf,compresslevel=9,mtime=0)
    items=[parts[0],ram,parts[2],parts[3]]
    layout=list(h)
    layout[3]=len(ram)
    layout[13]=android_id(items)+h[13][20:]
    result=HDR.pack(*layout)+raw[HDR.size:2048]+b''.join(pad(d) for d in items)+tail
    h2,p2,c2,t2=read_image(result)
    check(len(result)<BOOT and list(h2)==layout and p2==items and c2==cmd and t2==tail,'roundtrip')
    check({i for i in range(len(h)) if h[i]!=h2[i]}<={3,13},'header delta')
    check({name:d for name,_,d in parse(gzip.decompress(p2[1]))}==new,'ramdisk roundtrip')
    if verified_output is not None:
        verified_output.append(result)
    return dict(sha256=digest(result),bytes=len(result),kernel=digest(parts[0]),dt=digest(parts[3]),
                fstab_agrees=True,ramdisk_changes=['fstab.qcom','init'],unchanged_cmdline=True)

def evidence(fs):
    links={}
    for n in ['mba.mbn','modem.mdt','modem.b00']:
        p='/system/etc/firmware/'+n
        text=fs.cmd('stat '+p).decode()
        check('Type: symlink' in text and 'Fast link dest: "/firmware-modem/image/'+n+'"' in text,n)
        links[n]='/firmware-modem/image/'+n
    check('Type: directory' in fs.cmd('stat /firmware-modem').decode(),'mount target directory')
    prop=fs.read('/system/build.prop').decode()
    for entry in ['ro.adb.secure=1','ro.secure=1','ro.zygote=zygote32','ro.radio.noril=true','ro.build.shutdown_timeout=15']:
        check(entry in prop.splitlines(),entry)
    rc=fs.read('/system/vendor/etc/init/hw/init.qcom.rc').decode()
    check('write /sys/kernel/boot_adsp/boot 1' in rc,'startup')
    check(not re.search(r'(?m)^\s*(?:service|start|restart) (?:vendor\.(?:rmt_storage|qmuxd|ril-daemon2)|rfs_access)\b',rc),'radio')
    return links

def check_pair(src,kit,work,image,audio,results):
    check(os.getuid()!=0 and not results.exists() and work.is_dir(),'ordinary Linux account, new report')
    check(image.is_file() and not image.is_symlink() and image.stat().st_size==1468006400 and sha(image)==SYSTEM,'sample')
    check(sha(audio/SONAME)==NEW_HAL,'audio')
    check(shutil.disk_usage(work).free>=5*1024**3,'space')
    raw=(work/'pair04/offline-only.bin').read_bytes()
    check(digest(raw)==OLD_BOOT,'known pair')
    before=Ext4(image)
    old_fs=before.read(TABLE)
    check(digest(old_fs)=='d0744be4c6fc2c173862927d93901ca6ecc0c7c665afe872472a8092adaae211','old fstab')
    check(digest(before.read(LIB))==DIAGNOSED,'source HAL')
    links=evidence(before)
    fstab,negative=check_mounts(old_fs,(kit/'startup'/AP/'system/vendor/etc/fstab.qcom').read_bytes())
    check(negative==14,'scope tests')
    validate_mounts(fstab)
    print('Firmware dependencies verified. Refused',negative,'negative mount cases.',flush=True)
    rows=[]
    with tempfile.TemporaryDirectory(dir=work,prefix='qa-audio-') as folder:
        tmp=Path(folder)
        base=first(src,kit,tmp/'base',SYSTEM)
        check(sha(base)==ORIGINAL,'reference first stage')
        print('Matched the actual first-stage executable.',flush=True)
        for label in ('test','repeat'):
            disk=tmp/(label+'.ext4')
            with image.open('rb') as inp,disk.open('xb') as out:
                shutil.copyfileobj(inp,out,2**20)
            check(disk.resolve()==disk and disk.stat().st_nlink==1 and sha(disk)==SYSTEM,'temporary image')
            fs=Ext4(disk,readonly=False)
            fs.replace(TABLE,fstab)
            fs.replace(LIB,(audio/SONAME).read_bytes())
            check(len(fs.edits)==2 and all(before.meta(p)==fs.meta(p) for p in (TABLE,LIB)),'contexts')
            check(evidence(fs)==links and fs.read(TABLE)==fstab and digest(fs.read(LIB))==NEW_HAL,'payload')
            check(fs.read('/system/bin/init')==before.read('/system/bin/init'),'existing 480s stage unchanged')
            subprocess.run(['e2fsck','-fn',disk],check=True,stdout=subprocess.DEVNULL)
            h=sha(disk)
            check(disk.stat().st_size==1468006400 and h!=SYSTEM,'system size and checksum')
            stage=first(src,kit,tmp/label,h)
            boot=verify_boot(raw,old_fs,fstab,stage.read_bytes())
            row=dict(system=h,first_stage=sha(stage),boot=boot,edits=fs.edits,fsck_read_only=True)
            print(label,h,boot['sha256'],flush=True)
            rows.append(row)
        check(rows[0]==rows[1],'pair reproducibility')
    check(not tmp.exists() and sha(image)==SYSTEM,'cleanup and preserved input')
    results.mkdir()
    delta=''.join(difflib.unified_diff(old_fs.decode().splitlines(True),fstab.decode().splitlines(True),
                                     'a'+TABLE,'b'+TABLE))
    (results/'fstab.patch').write_text(delta)
    report=dict(baseline=SYSTEM,boot_before=OLD_BOOT,dependencies=links,mount_negative_cases=negative,
                runs=2,matched=True,reference_first_stage=ORIGINAL,verified=rows[0],real_device_tested=False,
                retained_temporary_images=False,installer=False)
    (results/'pair.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print('PASS offline only. Temporary volumes deleted. No device I/O.')

if __name__=='__main__':
    check_pair(*[Path(a).absolute() for a in sys.argv[1:]])
