"""Construct an offline-only overlay from the unmodified R8 virtual disk.
The only deletions are an unused package (including its directory) and
an optional charging policy declaration which lacks its HAL in this VM.
"""
from pathlib import Path
import hashlib,sys,os,re,shutil,subprocess as sp,tempfile,json
from vendor_lab.proof import read,sha,dump,check
from vendor_lab.tree import inventory,batch
from vendor_lab.compose import free
from legacy_lab.checks import ion_system,boot,system
from raw_ext4 import Ext4
from make_android_lab import diff_blocks
root=Path(__file__).resolve().parent
keep={
'/system/priv-app/InProcessNetworkStack/InProcessNetworkStack.apk':'944a57733708a21ff5b70a65104a919243e927c7c4613303ac056664d23931e1',
'/system/priv-app/PlatformNetworkPermissionConfig/PlatformNetworkPermissionConfig.apk':'99102a9bedcb1c6b6847a2bde931983f9ffcdc512efba5a8f91556f34e001ae5',
'/system/vendor/bin/hw/android.hardware.health@2.1-service':'d26bbdd858b9da4fccca5a55373a8eb0b64fb305dbcfea930f8f6413ccf3a564',
'/system/vendor/etc/vintf/manifest/android.hardware.health@2.1.xml':'d79a8058bf0dd9d4cf7bf65f6ef2f47c3fd9452e641ebc746465d619aabb509c'}
network='/system/priv-app/NetworkPermissionConfig/NetworkPermissionConfig.apk'
health='/system/product/etc/permissions/org.lineageos.health.xml'
exclude={network:'cead138aa205e54a712568f6ade796a3485e188d8a36acce219d34901ef368d4',
         health:'66d63bc3b3879f678e4bf3052d0ddbf7d4c8fbde9598b358c7d00546474e92e8'}
post='/system/etc/ctc-postboot.sh'
old='2d08ae9fe9fbd84b0ce4d0f695cd68a5fb1f5c3672af37822d2809da6ed4dc63'
empty=str(Path(network).parent)
audio='/system/vendor/etc/surround_sound_configuration_5_0.xml'
template='/system/vendor/etc/default_volume_tables.xml'
policyhash='327f45d1e95082b88cf6d2974bcc640e96aefbc14598863b1594b3a093c2ee28'
def audit(a,b,x,xs,action,policy):
    extra={audio} if policy else set()
    y,ys=inventory(b,{post}|extra)
    check(set(x)-set(y)=={network,empty,health} and set(y)-set(x)==extra,'path changes')
    check(ys['selected_shared']==dict.fromkeys({post}|extra,0) and xs['shared']==ys['shared'],'shared blocks')
    left=sorted(set(y)-extra)
    if policy:
        check(y[audio]['sha256']==policyhash and Ext4(b).meta(audio)==Ext4(a).meta(template),'audio XML')
    def attrs(img,idx):
        return list(batch(img,['ea_list <2>']+['ea_list <'+str(idx[p]['ino'])+'>' for p in left]))
    ea=attrs(a,x)
    check(ea==attrs(b,y) and all('security.selinux' in e for e in ea),'extended attributes')
    check(x[post]['sha256']==action['old'] and y[post]['sha256']==action['new'],'script')
    for p in left:
        if p!=post:check(x[p]==y[p],p)
        else:check(all(x[p][f]==y[p][f] for f in ('mode','uid','gid')),p)
    sym=[p for p in left if x[p]['mode'].startswith('12')]
    cmds=['stat <'+str(x[p]['ino'])+'>' for p in sym]
    check(list(batch(a,cmds))==list(batch(b,cmds)),'links')
    return dict(before=xs,after=ys,removed=exclude,empty_dir=empty,retained=keep,
          edited=[post],added=sorted(extra),unchanged=ys['files']-1-len(extra),labels=len(ea),links=len(sym),
          apk_retained=sum(p.endswith('.apk') and y[p]['mode'].startswith('10') for p in left),
          libraries=sum(p.endswith('.so') and y[p]['mode'].startswith('10') for p in left),
          xattrs=hashlib.sha256(json.dumps(ea,separators=(',',':')).encode()).hexdigest())
def amend(script):
    token='    service check SurfaceFlinger\n'
    check(script.count(token)==1 and all(v in script for v in ['CTCLAB','ctcvirt','sys.boot_completed','CTC_LAB_PROBE_FINISHED']),'protected context')
    result=script.replace(token,token+(root/'check_services.sh').read_text())
    if 'CTC_LAB_SWITCH_BEGIN' not in script:
        begin='ap=/data/local/tmp/ctc-lab-apps\n'
        check(result.count(begin)==1,'app path')
        result=result.replace(begin,begin+(root/'route.sh').read_text())
    sp.run(['bash','-n'],input=result.encode(),check=True)
    return result.encode()
def create(dest,pre=None,policy=False):
    check(os.getuid()!=0 and dest.resolve()==dest and not dest.exists() and not dest.is_symlink(),'new folder')
    source=Path(os.environ['LAB'])/'abi-dual/older/trial07'
    a=source/'system.ext4'
    check(a.is_file() and a.resolve()==a and sha(a)==ion_system and sha(source/'first.gz')==boot,'parent')
    check(shutil.disk_usage('/dev/shm').free>=2048*1024**2,'free shared memory')
    expected={**keep,**exclude,post:old}
    if pre:
        check(sha(pre)=='38f49b26dcc8acb63a3aed970e932df0d70f0c1f7cf87f92f364beb47ebbb62b','inventory')
        p=read(pre);x,xs=p['rows'],p['counts']
    else:x,xs=inventory(a,set(exclude)|{post})
    check(xs['selected_shared']==dict.fromkeys([post,*exclude],0),'dedup')
    for n,h in expected.items():check(x[n]['sha256']==h,n)
    dest.mkdir()
    sp.run(['e2fsck','-fn',a],check=True,stdout=sp.DEVNULL)
    with tempfile.TemporaryDirectory(dir='/dev/shm') as t:
        b=Path(t)/'system.ext4'
        shutil.copyfile(a,b)
        check(b.stat().st_nlink==1 and b.resolve()==b and sha(b)==ion_system,'private copy')
        w=Ext4(b,readonly=False)
        space=free(w)
        for n,h in expected.items():check(hashlib.sha256(w.read(n)).hexdigest()==h,n)
        script=amend(w.read(post).decode())
        check(set(w.ls(empty))=={Path(network).name},empty)
        w.remove(health)
        w.remove(network)
        w.modify(['rmdir '+empty])
        w.replace(post,script)
        if policy:
            original=Path(os.environ['LAB'])/'los19/frameworks/av/services/audiopolicy/config'/Path(audio).name
            check(sha(original)==policyhash and not w.exists(audio),'Android 12L audio configuration')
            w.replace(audio,original.read_bytes(),template=template)
            shutil.copyfile(original,dest/original.name)
        w=Ext4(b)
        check(not any(w.exists(p) for p in [health,network,empty]) and w.read(post)==script,'readback')
        for n,h in keep.items():check(hashlib.sha256(w.read(n)).hexdigest()==h,n)
        sp.run(['e2fsck','-fn',b],check=True,stdout=sp.DEVNULL)
        (dest/'ctc-postboot.sh').write_bytes(script)
        patch=dest/'patch.delta'
        n=diff_blocks(a,b,patch)
        h=sha(b)
        v=dict(file=post,old=old,new=sha(dest/'ctc-postboot.sh'))
        result=audit(a,b,x,xs,v,policy)
        check(sha(a)==ion_system and sha(b)==h and n<80,'disk after audit')
        result.update(base=ion_system,system=h,check_fs=True)
        dump(dest/'audit.json',result)
        dump(dest/'trial.json',dict(parent=system,direct_parent=ion_system,system=h,init=boot,patch=sha(patch),
             blocks=n,removed=exclude,edits=[v],original_free_kib=space*4,free_kib=free(w)*4))
        print('PASS',h,'blocks',n,'free delta KiB',4*(free(w)-space),result['unchanged'],'byte-identical')
if __name__=='__main__':create(*(Path(p).absolute() for p in sys.argv[1:] if p!='--audio'),policy='--audio' in sys.argv[1:])

