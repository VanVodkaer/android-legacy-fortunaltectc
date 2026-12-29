#!/usr/bin/env python3
"""Cold-boot this exact Android guest under QEMU. No devices, network, or writable system image.
Python 3.11+, e2fsprogs and qemu-system-arm or qemu-system-aarch64 are needed.
"""
from pathlib import Path
import argparse,hashlib,json,os,re,subprocess as sp,tempfile,gzip,shutil,struct,sys,zlib
def check(ok,detail):
    if not ok:raise RuntimeError(detail)
def sha(p):
    with p.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def materialize(src,delta,target,expected):
    if not delta:
        check(sha(src)==expected,'system image mismatch')
        return src
    # Construct a new display-test copy. The product image itself stays intact.
    n=src.stat().st_size
    check(n%4096==0,'not a raw ext4 image')
    with src.open('rb') as f,delta.open('rb') as patch,target.open('xb') as dst:
        check(patch.read(8)==b'CTCVM001','overlay format')
        pos=0
        while True:
            raw=patch.read(4)
            if not raw:break
            base=struct.unpack('<I',raw)[0]*4096
            check(pos<=base and base<n,'unordered overlay')
            while pos<base:
                data=f.read(min(base-pos,1024*1024))
                check(data,'missing system block')
                dst.write(data);pos+=len(data)
            data=patch.read(4096)
            check(len(data)==4096,'truncated overlay')
            dst.write(data);pos+=len(data);f.seek(pos)
        shutil.copyfileobj(f,dst,1024*1024)
    check(target.stat().st_size==n and sha(target)==expected,'emulator image mismatch')
    return target
def visible_pixels(rows,w,h,stride,probe):
    # Android screencap uses non-interlaced 8-bit RGB(A) PNG. Decode all five
    # filters here so reproducing the pixel checks needs no Python extensions.
    from collections import Counter
    counts=Counter()
    prev=bytearray(w*stride)
    pos=0
    for y in range(h):
        filt=rows[pos];pos+=1
        row=bytearray(rows[pos:pos+w*stride]);pos+=w*stride
        check(filt<=4,'PNG filter')
        if filt:
            for i,v in enumerate(row):
                a=row[i-stride] if i>=stride else 0
                b=prev[i]
                if filt==1:pred=a
                elif filt==2:pred=b
                elif filt==3:pred=(a+b)//2
                else:
                    c=prev[i-stride] if i>=stride else 0
                    x,y1,z=abs(b-c),abs(a-c),abs(a+b-2*c)
                    pred=a if x<=y1 and x<=z else b if y1<=z else c
                row[i]=(v+pred)&255
        # Exclude system bars. A time digit or navigation mark cannot pass.
        if h//10<=y<h-h//10:
            for i in range(0,len(row),stride*2):
                if stride==3 or row[i+3]>220:
                    counts[tuple(row[i:i+3])]+=1
        prev=row
    check(len(counts)>8 and sum(counts.values())>w*h//4,'blank or transparent screen')
    check(counts.most_common(1)[0][1]<sum(counts.values())*0.999,'nearly solid screen')
    if probe:
        # Look for the independently rendered base, badge and foreground of
        # the bundled test activity, allowing color-space rounding.
        for rgb,minimum in [((11,28,39),45000),((18,62,66),5000),((121,229,189),80),((245,249,252),180)]:
            n=sum(n for c,n in counts.items() if max(abs(v-u) for v,u in zip(rgb,c))<=6)
            check(n>=minimum,('missing probe color',rgb,n))
    return {'sampled':sum(counts.values()),'colors':len(counts),'dominant_rgb':list(counts.most_common(1)[0][0])}
def validate_png(p,stats=None,probe=False):
    data=p.read_bytes()
    check(data[:8]==b'\x89PNG\r\n\x1a\n' and len(data)<8_000_000,'bad display capture')
    i=8
    kinds=[];payload=bytearray()
    while i<len(data):
        n,t=struct.unpack_from('>I4s',data,i)
        check(i+12+n<=len(data),'partial display capture')
        check(zlib.crc32(data[i+4:i+8+n])==struct.unpack_from('>I',data,i+8+n)[0],'display CRC')
        kinds.append(t)
        if t==b'IHDR':
            w,h,depth,color,method,filter_mode,interlace=struct.unpack_from('>IIBBBBB',data,i+8)
            check((w,h) in [(540,960),(960,540)],(w,h))
            check(depth==8 and color in (2,6) and not (method or filter_mode or interlace),'PNG format')
        if t==b'IDAT':payload.extend(data[i+8:i+8+n])
        i+=12+n
    check(kinds[0]==b'IHDR' and kinds[-1]==b'IEND' and b'IDAT' in kinds,'bad PNG structure')
    stride=3 if color==2 else 4
    dec=zlib.decompressobj()
    raw=dec.decompress(payload,(stride*w+1)*h+1)
    check(dec.eof and not dec.unused_data and len(raw)==(stride*w+1)*h,'PNG scanlines')
    metrics=visible_pixels(raw,w,h,stride,probe)
    if stats is not None:stats[p.stem]=metrics
    return [w,h]
def output_capture(disk,out,lab,apps=(),ui_cycle=False,ime=False,weichi=False):
    results={}
    names=['identity.txt','issues.txt','display.txt','display.png','display.sha256']
    names.append('route.txt')
    if ui_cycle:names.append('ui-cycle.txt')
    if ime:names.extend(['ime.txt','keyboard.png','keyboard.sha256','chinese.png','chinese.sha256',
                         'first.png','first.sha256','second.png','second.sha256'])
    if weichi:names.extend(['weichi.txt','weichi.png','weichi.sha256','weichi.xml','maximum.png','maximum.sha256','maximum.xml'])
    for bits in apps:
        names.extend('app%d.%s'%(bits,ext) for ext in ('txt','png','sha256'))
    for prefix in ['home']+['probe%d'%b for b in apps]:
        names.extend(prefix+'-'+f+'.txt' for f in ('window','power','display','layers','flinger','policy'))
    for n in names:
        dst=out/n
        check(not dst.exists(),n)
        sp.run(['debugfs','-R','dump /local/tmp/ctc-lab/'+n+' '+n,disk],cwd=out,stdout=sp.PIPE,stderr=sp.PIPE)
        if dst.is_file():results[n]=sha(dst)
    idpath=out/'identity.txt'
    check(idpath.is_file(),'guest report missing')
    lines=idpath.read_text().splitlines()
    report='\n'.join(lines)
    for required in ['ctc_optional_health=absent','/PlatformNetworkPermissionConfig/PlatformNetworkPermissionConfig.apk',
                     '/InProcessNetworkStack/InProcessNetworkStack.apk','com.android.gallery3d/',
                     'Service battery: found','Service connectivity: found']:
        check(required in report,'missing core function '+required)
    trace=(out/'console.log').read_text(errors='replace')
    for bad in ['BOOT FAILURE starting org.lineageos.platform.internal.health.HealthInterfaceService',
                'Failed to scan /system/priv-app/NetworkPermissionConfig:']:
        check(bad not in trace,bad)
    results['retained']=['Android Health','InProcessNetworkStack','PlatformNetworkPermissionConfig','Gallery2 SET_WALLPAPER']
    fields=dict(line.split('=',1) for line in lines if '=' in line)
    for k,v in [('ro.hardware','ctcvirt'),('sys.boot_completed','1'),('selinux','Enforcing'),
                ('ro.build.version.sdk',str(lab['sdk'])),('init.svc.zygote','running'),
                ('init.svc.surfaceflinger','running'),('init.svc.netd','running')]:
        check(fields.get(k)==v,(k,fields.get(k)))
    if lab['arch']=='arm64':
        check(fields.get('ro.zygote')=='zygote64_32' and fields.get('init.svc.zygote_secondary')=='running',
              'secondary runtime missing')
        check('armeabi-v7a' in fields.get('ro.product.cpu.abilist64','') and
              'armeabi-v7a' in fields.get('ro.product.cpu.abilist32',''),'missing ABI')
    for k in ['activity','package','window','display','SurfaceFlinger']:
        check('Service '+k+': found' in lines,'binder service: '+k)
    check(results.get('display.png')==(out/'display.sha256').read_text().split()[0],'display digest mismatch')
    results['visible']={}
    results['display_size']=validate_png(out/'display.png',results['visible'])
    results['properties']=fields
    if apps:results['applications']={}
    for bits in apps:
        abi='armeabi-v7a' if bits==64 else 'armeabi-v7a'
        prefix='app%d'%bits
        txt=(out/(prefix+'.txt')).read_text(errors='replace')
        app='org.ctclab.test%d'%bits
        marker='CTC_PROBE_OK bits=%d native=%d sum=2096128 sdk=%d abi=%s'%(bits,bits,lab['sdk'],abi)
        check('Success' in txt and 'Status: ok' in txt and marker in txt,app+' launch or JNI failure')
        check('primaryCpuAbi='+abi in txt and 'CTC_DRAW_OK bits=%d '%bits in txt,app+' ABI or canvas')
        check(any('mCurrentFocus' in line and app in line for line in txt.splitlines()),app+' window')
        digest=results.get(prefix+'.png')
        check(digest and digest==(out/(prefix+'.sha256')).read_text().split()[0],app+' screen hash')
        results['applications'][app]={'abi':abi,'pointer_bits':bits,'checksum':2096128,
            'canvas':validate_png(out/(prefix+'.png'),results['visible'],True),'screen':digest}
    check(len(set(results.get('app%d.png'%b) for b in apps))==len(apps),'identical app displays')
    if ui_cycle:
        trace=(out/'ui-cycle.txt').read_text()
        log=dict(line.split('=',1) for line in trace.splitlines() if '=' in line)
        pid=log.get('before','')
        check(pid.isdigit() and all(pid==log.get(k) for k in ['mid','after']),'SystemUI restarted')
        check(log.get('old')==log.get('restored') and log.get('active')=='clock' and
              log.get('old')!='clock','icon list did not change and restore')
        check(trace.count('Physical density: 240')==2 and trace.count('Override density: 252')==1
              and trace.count('Override density:')==1,'density cycle')
        results['ui_cycle']={'stable_systemui_pid':int(pid),'density':[240,252,240],
                             'clock_visibility_restored':True}
    trace=(out/'console.log').read_text(errors='replace')
    if lab['arch']=='arm64':
        check('epoll_wait failed (errno=22)' not in trace and 'Failed to register psi trigger' not in trace,
              'memory pressure integration failed')
    if ime:
        inp=(out/'ime.txt').read_text(errors='replace')
        check('primaryCpuAbi=armeabi-v7a' in inp and 'versionCode=111' in inp and
              'selected=org.fcitx.fcitx5.android/.input.FcitxInputMethodService' in inp,'ARMv7 input method')
        check('KEYS_PAINTED' in inp,'keyboard surface not painted')
        check('CTC_IME_COMMITTED' in inp and 'PINYIN_COMMIT_OK' in inp and 'CTC_LAB_FCITX_STATUS=0' in trace,
              'Chinese input did not complete')
        check('width=540 arch=32' in inp,'32-bit target not visible')
        for name in ('keyboard','chinese','first','second'):
            if name=='second' and not (out/'second.png').is_file():continue
            screen=out/(name+'.png')
            check(results[name+'.png']==(out/(name+'.sha256')).read_text().split()[0],name+' hash')
            validate_png(screen,results['visible'])
        check(results['chinese.png']!=results['keyboard.png'],'input pixels unchanged')
        check('instructionSet=arm' in inp and 'primaryCpuAbi=armeabi-v7a' in inp,'actual IME process')
        if 'ime' in lab:
            check(lab['ime']['preinstalled'] and '/product/app/Fcitx5/' in inp,'missing preinstalled input')
        results['fcitx']={'abi':'armeabi-v7a','application_bits':32,'versionCode':111,'pinyin':True,'preinstalled':'ime' in lab}
    if weichi:
        txt=(out/'weichi.txt').read_text()
        check('CTC_LAB_WEICHI_STATUS=0' in trace and 'primaryCpuAbi=armeabi-v7a' in txt and
              'instructionSet=arm' in txt and lab['sha256']['WeichiARMv7.apk'] in txt,'ARMv7 APK process')
        check('WEICHI_NATIVE_INITIAL=4294967296' in txt and 'WEICHI_NATIVE_MAX=18446744073709551615' in txt,'native results')
        for name,goal in (('weichi','0000 0001 0000 0000'),('maximum','FFFF FFFF FFFF FFFF')):
            page=(out/(name+'.xml')).read_text()
            check('text="'+goal+'"' in page and 'text="本机 ARMv7"' in page and 'package="org.ctclab.bits.armv7"' in page,name)
            check(results[name+'.png']==(out/(name+'.sha256')).read_text().split()[0],name+' hash')
            validate_png(out/(name+'.png'),results['visible'])
        check(results['weichi.png']!=results['maximum.png'],'static UI')
        results['weichi32']={'abi':'armeabi-v7a','apk':lab['sha256']['WeichiARMv7.apk'],'cases':2,'max':'18446744073709551615'}
    check('FATAL EXCEPTION' not in trace and not re.search(r'Fatal signal \d+',trace),
          'Android reported a crash during the lab run')
    return results
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path,help='New directory for the console and a virtual-screen sample')
    parser.add_argument('--limit',type=int,default=3600)
    parser.add_argument('--multi',action='store_true',help='Use multi-threaded TCG and wall time')
    parser.add_argument('--prepare-only',action='store_true')
    parser.add_argument('--apps',action='store_true',help='Run the included unprivileged JNI probes on the temporary data disk')
    parser.add_argument('--ime',action='store_true',help='Test F-Droid ARMv7 Fcitx5 on a fresh disposable VM')
    parser.add_argument('--weichi',action='store_true',help='Run the included ARMv7 calculator and verify its actual window')
    parser.add_argument('--ui-cycle',action='store_true',help='Also test SystemUI through virtual density changes and restoring the clock icon')
    a=parser.parse_args()
    check(os.getuid()!=0 and 10<=a.limit<=10800,'Run as a normal user with a finite timeout.')
    home=Path(__file__).resolve().parent
    lab=json.loads((home/'guest.json').read_text())
    machine=lab['arch']
    check(machine=='arm' and lab['sdk']==32,'unknown guest')
    for n,digest in lab['sha256'].items():
        f=home/n
        check(f.is_file() and not f.is_symlink() and f.resolve().parent==home and sha(f)==digest,n)
    out=a.output.resolve()
    check(not out.exists() and ',' not in str(home)+str(out),'Use a new directory and paths without commas.')
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=out) as td:
        temp=Path(td)
        img=materialize(home/'system.ext4',home/'virtual.delta' if 'virtual.delta' in lab['sha256'] else None,
                        temp/'copy.ext4',lab['guest_system'])
        sp.run(['e2fsck','-f','-n',img],stdout=sp.DEVNULL,check=True)
        if a.prepare_only:
            print('Validated guest system',lab['guest_system']);return
        arch64=machine=='arm64'
        apps=([32,64] if arch64 else [32]) if a.apps else []
        if apps or a.ui_cycle or a.ime or a.weichi:
            drop=temp/'blank/local/tmp/ctc-lab-apps'
            drop.mkdir(parents=True)
            shutil.copyfile(home/'Route.apk',drop/'Route.apk')
            (drop/'Route.apk').chmod(0o644)
            if a.ui_cycle:(drop/'UiCycle').write_text('1\n')
            if a.weichi:
                check(not arch64 and 'WeichiARMv7.apk' in lab['sha256'],'requires the ARMv7 tool')
                shutil.copyfile(home/'WeichiARMv7.apk',drop/'WeichiARMv7.apk')
                (drop/'WeichiARMv7.apk').chmod(0o644)
            if a.ime:
                check(not arch64 and 'ime' in lab,'requires ARMv7 CTC with Fcitx5')
                for n in ['TestInput.apk']:
                    check(n in lab['sha256'],n)
                    shutil.copyfile(home/n,drop/n)
                    (drop/n).chmod(0o644)
            for bits in apps:
                name='Probe%d.apk'%bits
                check(name in lab['sha256'],'test APK missing')
                shutil.copyfile(home/name,drop/name)
                (drop/name).chmod(0o644)
        kernel=home/'zImage'
        if arch64:
            kernel=temp/'Image'
            kernel.write_bytes(gzip.decompress((home/'Image.gz').read_bytes()))
            check(kernel.read_bytes()[56:60]==b'ARM\x64','not an AArch64 kernel')
        check(kernel.is_file() and (home/'first.gz').is_file(),'missing VM boot files')
        drives=[]
        for name,size in [('cache','256M'),('data','3G')]:
            blank=temp/(name+'.ext4')
            with blank.open('xb') as f:f.truncate(256*2**20 if size=='256M' else 3*2**30)
            seed=['-d',temp/'blank'] if name=='data' and (apps or a.ui_cycle or a.ime or a.weichi) else []
            sp.run(['mke2fs','-q','-F','-t','ext4',*seed,'-L',name,'-b','4096','-m','0','-O',
                    '^64bit,^metadata_csum,^metadata_csum_seed,^orphan_file',blank],check=True)
            drives+=['-drive',f'file={blank},if=none,id={name},format=raw','-device','virtio-blk-device,drive='+name]
        drives+=['-drive',f'file={img},if=none,id=system,format=raw,readonly=on','-device','virtio-blk-device,drive=system']
        arguments=['qemu-system-aarch64' if arch64 else 'qemu-system-arm']
        if os.environ.get('QEMU_SHARE_DIR'):arguments+=['-L',os.environ['QEMU_SHARE_DIR']]
        arguments+=['-nodefaults','-no-user-config','-nic','none','-display','none','-serial','stdio','-monitor','none',
             '-no-reboot','-machine','virt,gic-version=2,highmem=off','-cpu','cortex-a53' if arch64 else 'max',
             '-smp','4','-m','1024M','-kernel',str(kernel),'-initrd',str(home/'first.gz')]
        if not arch64:arguments+=['-global','virtio-mmio.force-legacy=true']
        else:
            # Back EventHub with real virtual input devices on the headless
            # arm64 target. Nothing from the host is connected to these.
            drives+=['-device','virtio-keyboard-device','-device','virtio-tablet-device']
        if a.multi:arguments+=['-accel','tcg,thread=multi']
        else:arguments+=['-accel','tcg,thread=single','-icount','shift=0,align=off,sleep=off','-rtc','clock=vm']
        line='console=ttyAMA0,115200 rdinit=/init panic=3 loglevel=7 androidboot.hardware=ctcvirt androidboot.console=ttyAMA0'
        line+=' androidboot.fstab_suffix=ctcvirt androidboot.boot_devices=virtio-mmio androidboot.serialno=CTCLAB'
        line+=' video=vfb:540x960-32'
        if arch64:line+=' vfb.videomemorysize=8388608'
        else:line+=',bpp=32,memsize=8388608'
        env=os.environ.copy()
        env['CTC_CAPTURE']='1'
        env['CTC_APP_PROBE']='1' if apps or a.ui_cycle or a.ime or a.weichi else '0'
        with (out/'console.log').open('wb') as log:
            p=sp.run([sys.executable,'-B',home/'monitor_init.py',str(a.limit),*arguments,*drives,'-append',line],
                      env=env,stdin=sp.DEVNULL,stdout=log,stderr=sp.STDOUT)
        print('Cold start',machine,'status',p.returncode,flush=True)
        check(p.returncode==0,'guest did not finish, see console.log')
        result=output_capture(temp/'data.ext4',out,lab,apps,a.ui_cycle,a.ime,a.weichi)
        result['system']=lab['guest_system']
        result['serial_sha256']=sha(out/'console.log')
        result['time_mode']='multi' if a.multi else 'icount'
        (out/'checked.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
        print('Verified framework, system services and virtual display.',flush=True)
if __name__=='__main__':main()

