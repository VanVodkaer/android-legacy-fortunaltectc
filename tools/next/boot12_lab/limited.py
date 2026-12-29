"""Generate single-session VM images; system and initramfs have matching, loop-only filesystem entries."""
from disks import *
from raw_ext4 import Ext4
from tree import table
from second import reference
from outer import make
signature='d8546ab818667f4dfe6c8debfc2da6e9cf5f87cb4c55c4099a62495a009d2dbc'
bounded='0e596e681474f225d0beb251f3f0f2cdcf173c62b0cd41d1966d4c649c0c67b4'
def timed_shutdown(data):
    key=b'ro.build.shutdown_timeout=0\n'
    check(data.count(key)==1,'known poweroff budget')
    return data.replace(key,b'ro.build.shutdown_timeout=15\n')
def guest_devices(fs,graceful=False):
    # QEMU has no NFC, baseband or telephony HAL. Do not change the board image.
    props='/system/build.prop'
    data=fs.read(props)
    check(hashlib.sha256(data).hexdigest()=='9a0e9ddfd6197f2b73e4c0a60dcca75499d36cd1587213ae0434d44b3b487276'
        and b'ro.radio.noril=' not in data,'VM only')
    if graceful:data=timed_shutdown(data)
    fs.replace(props,data.rstrip()+b'\nro.radio.noril=true\n')
    for path in ['/system/app/NfcNci/NfcNci.apk','/system/product/etc/permissions/android.software.nfc.beam.xml']+[
        '/system/vendor/etc/permissions/android.hardware.'+x+'.xml'
        for x in ('nfc','nfc.hce','nfc.hcef','telephony.cdma','telephony.gsm')]:
        fs.remove(path)
def fstab():
    return (''.join(dev+' /'+name+' ext4 '+flags+' wait,first_stage_mount\n' for name,dev,flags in table)).encode()
def metadata(t,img,profile):
    proto=D/'layout02'
    items=json.loads((proto/'layout.json').read_text())
    check(items['system']['sha256']==g and img.stat().st_size==items['system']['bytes'],'image geometry')
    items['system'].update(sha256=sha(img),name=img.name)
    hdr='// CTC12 single-session, '+profile+'\n'
    for name,entry in items.items():
        if name!='system':check(sha(proto/entry['name'])==entry['sha256'],'blank volume')
        hdr+='#define TRIAL_'+name.upper()+'_SIZE '+str(entry['bytes'])+'ULL\n'
        hdr+='#define TRIAL_'+name.upper()+'_HASH "'+entry['sha256']+'"\n'
    (t/'expected.h').write_text(hdr)
    (t/'layout.json').write_text(json.dumps(items,indent=2)+'\n')
    print('verified',profile,items['system']['sha256'],flush=True)
def copy(base,img,h):
    check(not img.exists() and img.resolve()==img and base.resolve()==base,'new image')
    digest=hashlib.sha256()
    with base.open('rb') as f,img.open('xb') as o:
        while data:=f.read(4*1024**2):
            digest.update(data);o.write(data)
    check(digest.hexdigest()==h and sha(img)==h and img.stat().st_nlink==1,'parent image')
    return Ext4(img,readonly=False)
def guest(n):
    check(n in ('03','04','05'),'version')
    t=D/('layout'+n);t.mkdir()
    img=t/'window.ext4'
    ck=W/('second03' if n=='03' else 'second04')/'init'
    check(sha(ck)=={'03':signature,'04':bounded,'05':bounded}[n],'480 second-stage')
    fs=copy(D/'r3-guest.ext4',img,g)
    for name,h,body in (('/system/bin/init',reference,ck.read_bytes()),
        ('/system/vendor/etc/fstab.ctcvirt','bc5e04cadf5f8f9cc5c788b4c1da31e1ddfbe74ad7614f5bfb9fc5d78194538f',fstab()),
        ('/system/vendor/etc/fstab.qcom','5c5c4b6faa8212f6e5414395a7efba63b24a718ecb9c038f1af58d17cd12b8df',fstab())):
        check(hashlib.sha256(fs.read(name)).hexdigest()==h,'source '+name)
        fs.replace(name,body)
    check(len(fs.edits)==3,'changed count')
    if n in ('04','05'):
        guest_devices(fs,n=='05')
        check(len(fs.edits)==11,'VM hardware profile')
    (t/'edits.json').write_text(json.dumps(fs.edits,indent=2)+'\n')
    sp.run(['e2fsck','-fn',img],check=True,stdout=sp.DEVNULL)
    metadata(t,img,'virtual')
    for name in ('armed','outside'):shutil.copyfile(D/'layout02'/name,t/name)
    make(n)
if __name__=='__main__':guest(sys.argv[1])

