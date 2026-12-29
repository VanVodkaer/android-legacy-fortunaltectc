"""Bounded, non-root test of an isolated ARM64 system on an ARMv7 Android device.
USB is used to copy our files and observe temperature. No virtual NIC, USB,
host filesystem, external disks or arbitrary commands are exposed to the guest.
"""
from pathlib import Path
import re,sys,hashlib,json,secrets,time,subprocess,datetime,shlex
from concurrent.futures import ThreadPoolExecutor
from mobile_lp64 import p,sh,require,stamp,d,filehash
qemu='qemu-a53-armv7'
boot='Image' # Raw ARM64 Image avoids QEMU's 256 MiB gunzip scratch allocation.
ram='root.gz'
checks={
 qemu:'cb8ecb7b7e90b0ce0383dae92bc4637e574d77f10f888abba9cbf28db1a3b631',
 boot:'ad689f80bfe329b1440c5f6fdce99147cac0e029a6546d314e96f8b862f1e2d0',
}
profiles={
 'tiny02':('1871fa1ac44dbf246df9f7a29f815fd41403613667492ff71052e6317ee17e60',96,140),
 'art05':('edec550be6dd5c2bd86d17aee55335bc7daa86da332998faa94c1911af5ab2bf',192,255),
 'artdisk01':('923b13118f59945fd5a8b1f4efe726f5156ae6418604d0a805b13dd660d86050',112,230),
}
def sample():
    txt=sh("cat /sys/class/power_supply/battery/{capacity,temp} 2>/dev/null || (dumpsys battery|grep -E 'level:|temperature:'|cut -d: -f2);grep -E '^MemFree|^Cached:|^Shmem:|^SwapFree' /proc/meminfo",9)
    entries=re.findall(r'(?m)^\s*(\d+)\s*$',txt)
    require(len(entries)==2,'battery stats')
    fields={k:int(v) for k,v in re.findall(r'(?m)^(\w+):\s+(\d+) kB',txt)}
    return {'battery':int(entries[0]),'temp':int(entries[1]),'free_plus_file_cache_kib':fields['MemFree']+fields['Cached']-fields['Shmem'],
        'swap_free_kib':fields['SwapFree']}
def ready(size):
    require(p.raw('get-state')=='device' and sh('id -u')=='2000' and
      sh("getprop ro.product.device;getprop ro.bootloader;getprop ro.ctc.revision;getprop sys.boot_completed;uname -m").splitlines()==
       ['fortunaltectc','G5309WKEU1AOI1','11.4-Lite','1','armv7l'],'device or boot')
    require(sh("dumpsys telephony.registry|grep 'mCallState=' |grep -cv 'mCallState=0' || true")=='0' and
          sh("dumpsys power|grep mWakefulness=")=='mWakefulness=Asleep','defer until device is idle')
    m=sample()
    require(m['battery']>=50 and 100<m['temp']<365 and m['free_plus_file_cache_kib']>(size+190)*1024,'temperature or memory')
    require(int(sh('df -k /data|tail -1').split()[3])>900000,'free space')
    return m
def command(size,seconds,disk=False):
    args=['./'+qemu,'-nodefaults','-no-user-config','-display','none','-monitor','none','-serial','stdio','-nic','none','-no-reboot',
         '-machine','virt,gic-version=2,highmem=off','-cpu','cortex-a53','-accel','tcg,thread=single,tb-size=12',
         '-smp','1','-m',str(size)+'M','-kernel',boot,'-initrd',ram,'-append','console=ttyAMA0,115200 rdinit=/init loglevel=4 panic=1']
    if disk:
        args=args[:-4]+['-drive','if=none,file=guest.erofs,id=osdisk,format=raw,readonly=on',
            '-device','virtio-blk-device,drive=osdisk','-append',
            'console=ttyAMA0,115200 root=/dev/vda rootfstype=erofs ro rootwait=12 init=/init loglevel=4 panic=1']
    return ('ulimit -c 0 && ulimit -t '+str(seconds+3)+' && ulimit -v '+str((size+300)*1024)+
       ' && nice -n 10 toybox timeout -k 3 '+str(seconds)+' /system/bin/sh -c '+shlex.quote('echo $$ > vm.pid; exec '+shlex.join(args)))
def execute(profile,label):
    require(re.fullmatch('[a-z0-9-]+',label) and profile in profiles,'known lab inputs only')
    image,size,seconds=profiles[profile]
    disk=profile.startswith('artdisk')
    sums=dict(checks);sums['guest.erofs' if disk else ram]=image
    if disk:sums[qemu]='0513e1f2daa4fa48ae4c702ca824ec229307aa2fa3e94b2d05b18232b6c21303'
    base=d/profile
    result=base/(label+'.json')
    require(not result.exists(),'new run label required')
    for n,h in sums.items():require(filehash(base/n)==h,'input '+n)
    start=ready(size)
    print(stamp(),'test',profile,size,'MiB',start,flush=True)
    current=lambda:sh('cat /proc/sys/kernel/random/boot_id')
    initial=current()
    loc='/data/local/tmp/ctc-mini-'+secrets.token_hex(10)
    require(not p.exists(loc),'fresh directory')
    sh('mkdir -m 700 '+loc)
    data=dict(utc=stamp(),host_arch='armv7l',host_uid=2000,revision='11.4-Lite',inputs=sums,ram_mib=size,limit_s=seconds,prior=start,samples=[],removed=False)
    try:
        require(sh('readlink -f '+loc)==loc and sh('stat -c %u '+loc)=='2000','scratch')
        for n,h in sums.items():
            f=loc+'/'+n
            p.raw('push',str(base/n),f,timeout=160)
            require(sh('toybox sha256sum '+f,110).split()[0]==h,'USB copy '+n)
            sh('chmod '+('700 ' if n==qemu else '400 ')+f)
        ready(size)
        require(current()==initial,'unexpected reboot')
        job='cd '+loc+' && ('+command(size,seconds,disk)+')'
        start=time.monotonic()
        with ThreadPoolExecutor(max_workers=1) as pool:
            work=pool.submit(sh,job,seconds+25)
            while not work.done():
                time.sleep(3)
                if work.done():break
                try:
                    m=sample()
                    pid=sh('cat '+loc+'/vm.pid',5)
                    if not re.fullmatch('[0-9]{2,6}',pid):continue
                    proc='/proc/'+pid
                    live=sh("if [ \"$(readlink "+proc+"/exe)\" = "+loc+"/"+qemu+" ];then grep -E '^VmRSS:|^VmSize:' "+proc+"/status;fi",5)
                    if not live:continue
                    stats={k:int(v) for k,v in re.findall(r'(?m)^(Vm\w+):\s+(\d+) kB',live)}
                    m.update(stats,elapsed=round(time.monotonic()-start,1))
                    data['samples'].append(m)
                    if len(data['samples'])%4==1:print(stamp(),'RSS',stats.get('VmRSS'),'temp',m['temp'],flush=True)
                    if m['temp']>=395 or m['free_plus_file_cache_kib']<118000 or stats.get('VmRSS',0)>(size+92)*1024:
                        print(stamp(),'stopping only our guest for resource limit',flush=True)
                        sh("if [ \"$(readlink "+proc+"/exe)\" = "+loc+"/"+qemu+" ];then kill -TERM "+pid+";fi")
                        data['resource_stop']=True
                        break
                except (RuntimeError,subprocess.TimeoutExpired) as exc:
                    data['monitor_issue']=type(exc).__name__
            reply=work.result()
        data['elapsed']=round(time.monotonic()-start,2)
        data['console']=reply.replace(loc,'<scratch>')
        data['after']=sample()
        data['same_boot']=current()==initial
        print(reply[-890:],data['elapsed'],data['same_boot'],flush=True)
        for expected in ('CTC_KERNEL arch=aarch64 release=6.18.71-ctc-a53-guest word=64 cpus=1','binder=8 ashmem=1','MOBILE_CTC_LP64_OK',
                         'aarch64\nCHILD /system/bin/toybox uname status=0','64\nCHILD /system/bin/toybox getconf status=0',
                         '6fc527e1cdebea4dddc769a10ef7ffce6fcaec474375fea3f90b341409f118f2  /lp64','CHILD /system/bin/toybox sha256sum status=0',
                         'ANDROID_BIONIC arch=aarch64 ptr=8 long=8 page=4096 sum=2147450880 PASS','CHILD /system/bin/ctc64  status=0',
                         'CTC_GUEST_PASSED','Power down'):
            require(expected in reply,expected)
        if profile.startswith('art'):require('bits=64 result=2096128 PASS' in reply,'Java result')
        require(data['same_boot'] and not data.get('resource_stop') and 'FAILED' not in reply,'guest status')
        data['passed']=True
    finally:
        try:
            if current()==initial and sh('readlink -f '+loc)==loc and sh('stat -c %u '+loc)=='2000':
                for n in list(sums)+['vm.pid']:
                    sh('rm -f '+loc+'/'+n)
                sh('rmdir '+loc)
                data['removed']=not p.exists(loc)
        finally:
            result.write_text(json.dumps(data,indent=2,sort_keys=True)+'\n',encoding='utf8')
            print(stamp(),'temporary folder removed:',data['removed'],flush=True)
    require(data['removed'],'cleanup')
if __name__=='__main__':execute(*sys.argv[1:])

