"""Two strictly virtual images. Compare hardware.c lookup with and without the instance selector.
The system's own ro.board.platform and the default sensors HAL are untouched.
"""
import hashlib,os,re,shutil,subprocess as sp,tempfile,sys
from pathlib import Path
from vendor_lab.proof import check,sha,read,dump
from vendor_lab.tree import inventory,batch
from vendor_lab.compose import free
from raw_ext4 import Ext4
from make_android_lab import diff_blocks
from bridge_lab.system import post
from bridge_lab.overlay import copy_base,apply,base,system,boot
from bridge_lab.start import launch,route_apks
from bridge_lab.run_dev import setup
lab=Path(os.environ['LAB'])
top=lab/'abi-dual'
work=top/'driver'
ref=top/'older/trial07'
bridge=top/'bridge'
prop='/system/build.prop'
binary='/system/bin/ctc-enum'
wrapper='/system/vendor/lib/hw/sensors.msm8916.so'
vendor='/system/vendor/lib/hw/sensors.vendor.msm8916.so'
alias='/system/vendor/lib/hw/sensors.vendor.ctcvirt.so'
objects={wrapper:'3930ad3d055dc8cd30dcb26456876cab845de86413f578b4b72ee160836d9a59',
         vendor:'0504fef1b4b813b8dc560243f6eeb9d9e4b53a57207782ac7ad511617d5d540c'}
probe='16a5fda6e2b058a2e7d4be7c596c7f6683778aa4a1acc20e313fc81f68dbe859'
fragment='''        echo "ENUM_PLATFORM $(getprop ro.board.platform)"
        echo "ENUM_GLOBAL $(getprop ro.hardware.sensors)"
        echo "ENUM_VENDOR $(getprop ro.hardware.sensors.vendor)"
        sha256sum /system/bin/ctc-enum /vendor/lib/hw/sensors.msm8916.so /vendor/lib/hw/sensors.vendor.msm8916.so
        /system/bin/ctc-enum
        echo "ENUM_RC $?"
'''
def audit(a,b,x,xs,files,link=False):
    y,ys=inventory(b,files)
    check(not set(x)-set(y) and set(y)-set(x)==({binary,alias} if link else {binary}) and
          ys['selected_shared']==dict.fromkeys(files,0) and
          xs['shared']==ys['shared'],'unexpected change')
    order=sorted(x)
    def labels(d,t):return list(batch(d,['ea_list <2>']+['ea_list <'+str(t[n]['ino'])+'>' for n in order]))
    check(labels(a,x)==labels(b,y),'contexts')
    for n in order:
        if n not in files:check(x[n]==y[n],n)
        else:check(all(x[n][k]==y[n][k] for k in ('uid','gid','mode')),'owner')
    check(all(y[n]['sha256']==s for n,s in objects.items()),'devices')
    check(y[binary]['sha256']==probe and Ext4(b).meta(binary)==('100755','0','2000',b'u:object_r:system_file:s0\0'),'tester')
    info=dict(before=xs,after=ys,retained=objects,labels=len(order)+1,system=sha(b))
    if link:
        readback=Ext4(b)
        p=y[alias]
        check(p['mode']=='120777' and p['uid']==p['gid']==0,'link attributes')
        s=readback.cmd('stat <'+str(p['ino'])+'>').decode()
        check(('Fast link dest: "'+Path(vendor).name+'"') in s and 'u:object_r:vendor_file:s0' in s,'link inspection')
        info['alias']={alias:Path(vendor).name}
    return info
def create(d,link=False):
    check(os.getuid()!=0 and not d.exists() and d.resolve()==d and d.parent==work and
          re.fullmatch('set[0-9]{2}',d.name) and shutil.disk_usage('/dev/shm').free>=3200*1024**2,'new set')
    t32=Path(os.environ['T32'])
    check(sha(t32)=='c5104e5ca6e2cec9a8186483a0b377df04778d5978b2dd78370da3298e12b4dd','board')
    e=Ext4(t32)
    lines=e.read(prop).splitlines()
    check(lines.count(b'ro.board.platform=msm8916')==1 and all(hashlib.sha256(e.read(n)).hexdigest()==v for n,v in objects.items()),'board selector')
    tool=work/'probe02/ctc-hal'
    check(sha(tool)==probe,'executable')
    d.mkdir()
    with tempfile.TemporaryDirectory(dir='/dev/shm') as td:
        t=Path(td);a=t/'system.ext4'
        copy_base(t,ref/'system.ext4',a,bridge/'disk03')
        x,xs=inventory(a,{post,prop})
        check(xs['selected_shared']==dict.fromkeys([post,prop],0),'inputs')
        e=Ext4(a)
        old=e.read(prop)
        check(b'ro.board.platform=ctcvirt' in old.splitlines() and b'ro.hardware.sensors' not in old,'virtual platform')
        src=e.read(post).decode()
        marker='        sha256sum "$ap/Route.apk"\n'
        check(src.count(marker)==1,'route')
        data=src.replace(marker,fragment+marker).encode()
        sp.run(['bash','-n'],input=data,check=True)
        (d/'ctc-postboot.sh').write_bytes(data)
        for mode in (('alias',) if link else ('plain','select')):
            dest=d/mode
            dest.mkdir()
            with tempfile.TemporaryDirectory(dir=td) as tmp:
                b=Path(tmp)/'system.ext4'
                shutil.copyfile(a,b)
                check(sha(b)==base and b.stat().st_nlink==1 and b.resolve()==b,'copy')
                w=Ext4(b,readonly=False)
                w.replace(binary,tool.read_bytes(),template='/system/bin/awk')
                w.replace(post,data)
                files={post,binary}
                if link:
                    check(not w.exists(alias) and w.meta(vendor)[3]==b'u:object_r:vendor_file:s0\0','target')
                    context=Path(tmp)/'label'
                    context.write_bytes(w.meta(vendor)[3])
                    w.modify(['symlink '+alias+' '+Path(vendor).name])
                    info=w.cmd('stat '+alias).decode()
                    ino=int(re.match(r'Inode:\s+(\d+)',info)[1])
                    check('Type: symlink' in info and 'Fast link dest: "'+Path(vendor).name+'"' in info,'link')
                    w.modify(['ea_set -f '+str(context)+' <'+str(ino)+'> security.selinux'])
                if mode=='select':
                    files.add(prop)
                    w.replace(prop,old+b'\nro.hardware.sensors.vendor=msm8916\n')
                sp.run(['e2fsck','-fn',b],check=True,stdout=sp.DEVNULL)
                delta=dest/'patch.delta'
                n=diff_blocks(a,b,delta)
                check(n<=64 and sha(a)==base,'parent')
                info=audit(a,b,x,xs,files,link)
                dump(dest/'audit.json',info)
                dump(dest/'trial.json',dict(parent=system,direct_parent=base,system=info['system'],init=boot,
                     edits=w.edits,patch=sha(delta),blocks=n,free_kib=free(Ext4(b))*4))
                print(mode,n,info['system'],flush=True)
def start(d,mode,label):
    check(mode in ('plain','select','alias') and d.parent==work and d.resolve()==d and re.fullmatch('set[0-9]{2}',d.name)
          and re.fullmatch('[0-9]{2}',label),'set')
    folder=d/mode
    check(shutil.disk_usage('/dev/shm').free>=2048*1024**2,'shared memory')
    with tempfile.TemporaryDirectory(dir='/dev/shm') as td:
        t=Path(td)
        disk=t/'abi-dual/older/trial15';disk.mkdir(parents=True)
        dest=disk/'system.ext4'
        copy_base(t,ref/'system.ext4',dest,bridge/'disk03')
        m=read(folder/'trial.json')
        check(m['system']==read(folder/'audit.json')['system'] and m['edits'][0]['new']==probe,'tool')
        apply(t,dest,folder,base,m['system'])
        shutil.copyfile(folder/'trial.json',disk/'trial.json')
        shutil.copyfile(ref/'first.gz',disk/'first.gz')
        setup(t,route_apks,lab)
        os.environ['LAB']=str(t)
        code=launch(disk,bridge/'media03/build/out',work/(mode+label),2100,multi=True,capture=True,trial=True,route=True)
        check(code==0,code)
if __name__=='__main__':
    d=work/sys.argv[1]
    if len(sys.argv)==2:create(d)
    elif sys.argv[2:]==['--link']:create(d,True)
    else:start(d,*sys.argv[2:])

