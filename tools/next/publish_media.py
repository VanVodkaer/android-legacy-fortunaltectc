"""Package controlled Android 11 and 12L media tests, leaving handset files untouched."""
from pathlib import Path
import sys,os,json,shutil,subprocess as sp,hashlib,tempfile
here=Path(__file__).resolve().parent
base=here.parents[1]
sys.path.insert(0,str(here.parent/'ctc115'))
from render import render,manifest,sha,check
src=here/'media_lab'
def put(f,t):
    check(f.is_file() and not t.exists(),str(f))
    t.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(f,t)
    check(sha(f)==sha(t),t)
def info(f,data):
    f.parent.mkdir(parents=True,exist_ok=True)
    with f.open('x',encoding='utf8') as t:json.dump(data,t,indent=2,sort_keys=True,ensure_ascii=False);t.write('\n')
def desktop(d,lab):
    sys.path.insert(0,str(here))
    from yuv_lab.package_ui import build
    a=lab/'display64'
    y=a/'yuv01';v=a/'vintf01'
    s=d/'Source'
    e=d/'Evidence/YUV'
    build(base/'SM-G5309W-Lab/ARM64-View',d,here/'yuv_lab',a/'r5-01')
    for f in (here/'yuv_lab').iterdir():
        if f.suffix in ('.cpp','.py','.h'):put(f,s/'yuv_lab'/f.name)
    put(here/'make_android_lab.py',s/'make_android_lab.py')
    put(lab.parents[3]/'usr/share/common-licenses/Apache-2.0',s/'Apache-2.0')
    for f in (y/'build02/src').iterdir():put(f,s/'gralloc'/f.name)
    for k in ['32','64']:
        put(y/'rules'/(k+'.txt'),s/'Rules/gralloc'/(k+'.txt'))
        put(v/(k+'.txt'),s/'Rules/hidl'/(k+'.txt'))
    for root,dirprefix,k,sub,f in [(y,'build','build','graphics','gralloc.default.so'),(v,'b','hidl','hidl','libhidlbase.so')]:
        def srcdir(n):return root/(dirprefix+n)
        for n in ['01','02','03']:put(srcdir(n)/(k+'.json'),e/(k+n+'.json'))
        for part in ['lib','lib64']:
            check(sha(srcdir('02')/part/f)==sha(srcdir('03')/part/f),part)
            put(srcdir('02')/part/f,d/'VM'/sub/part/f)
        put(srcdir('02')/(k+'.json'),d/'VM'/sub/(k+'.json'))
    for f in ['layout.json','arm.bin','aarch64.bin']:put(y/'layout01'/f,e/f)
    for n,file in [('01','upgrade.json'),('02','repeat.json')]:put(a/('r5-'+n)/'upgrade.json',e/file)
    prod=lab/'a53-product/out/target/product/ctcvirt64/system'
    put(prod/'vendor/etc/vintf/manifest.xml',e/'device.xml')
    put(prod/'etc/vintf/manifest/manifest_media_c2_software.xml',e/'software.xml')
    put(lab/'los19/system/libhidl/transport/ServiceManagement.cpp',s/'libhidl/ServiceManagement.cpp')
    put(lab/'los19/system/libhidl/Android.bp',s/'libhidl/Android.bp')
def control(a,b,run='run01'):
    for n in ['codec.txt','checked.json']:put(a/run/n,b/n)
    put(a/'demo/guest.json',b/'guest.json')
    data=(a/run/'console.log').read_bytes()
    check(b'CTC_LAB_CODEC_RESULT=0' in data and b'CTC_LAB_PROBE_FINISHED' in data and b'Kernel panic' not in data,str(a))
    rows=data.splitlines()
    count=lambda *need:sum(all(k in r for k in need) for r in rows)
    info(b/'counters.json',dict(console_sha256=hashlib.sha256(data).hexdigest(),
        allocation_failures=count(b'GraphicBufferAllocator',b'Failed to allocate (320 x 240)'),
        hidl_warnings=count(b'Potential race detected'),codec_errors=count(b'MediaCodec',b'Codec reported err'),
        missing_graphics=count(b'Could not find',b'android.hardware.graphics.'),
        selectors=['Potential race detected','Could not find + android.hardware.graphics.','GraphicBufferAllocator + Failed to allocate (320 x 240)','MediaCodec + Codec reported err']))
    filtered=[r for r in rows if any(b in r for b in (b'Failed to allocate (320 x 240)',b'Codec reported err',b'CTC_LAB_CODEC_RESULT=',b'CTC_LAB_PROBE_FINISHED'))]
    (b/'excerpt.txt').write_bytes(b'\n'.join(filtered)+b'\n')
def stage(d,lab):
    d.mkdir()
    r=lab/'ctc12r2'
    s=d/'Source'
    e=d/'Evidence'
    for n in ['verify_media.py','replay_media.py','check_graphics.py']:put(src/n,d/n)
    desktop(d,lab)
    for n in ['Stereo.java','AudioStandalone.java','dex_build.py','early_media.py','opus_only.py','dual_media.py']:put(src/n,s/'media_lab'/n)
    for sub in ['phone_probe','dual_probe']:
        for p in sorted((here/sub).iterdir()):
            if p.suffix in ('.java','.xml','.py'):put(p,s/sub/p.name)
    for n in ['bootimage.py','raw_ext4.py']:put(here.parent/n,s/n)
    for n in ['build_virt_ion.sh','build_v32.sh','virt_ion.c','run_android_lab.py','lab_codec.py']:put(here/n,s/n)
    for name in ['COPYING']:put(lab/'arm32/kernel'/name,s/name)
    for name in ['arm32-virt.json','arm32-virt.patch','config.virt']:put(lab/'arm32/recipe'/name,s/'Kernel'/name)
    put(r/'ion02/arm32/out-fixed/.config',s/'Kernel/ion.config')
    for sdk in [30,32]:
        f='catalog-'+str(sdk)+'.xml'
        put(r/'catalog01'/f,d/'Config'/f)
    put(r/'audio-r13/media_codecs_c2.xml',d/'Config/media_codecs_c2.xml')
    for t in ['audio-r10','audio-r11','audio09','audio11']:
        check(sha(d/'Config/media_codecs_c2.xml')==sha(r/t/'media_codecs_c2.xml'),t)
    put(base/'work/r12/media-j04/ctc-media.jar',d/'VM/ctc-media.jar')
    put(base/'work/interface/v07/probe.apk',d/'VM/csd.apk')
    put(base/'work/interface/v09/probe.apk',d/'VM/dual.apk')
    (d/'VM/说明.txt').write_text('用于本项目虚拟机的合成音视频测试程序。无账号、无在线音频、无麦克风权限，不能作为手机修复应用或刷机包使用。\n',encoding='utf8')
    builds=[]
    for nr in ['02','03']:
        build=r/('ion'+nr)/'arm32/out-fixed'
        sums={n:sha(build/n) for n in ('arch/arm/boot/zImage','.config')}
        builds.append(sums)
    check(builds[0]==builds[1],'virtual kernel')
    info(e/'kernel.json',builds)
    phone=base/'work/interface/v06/run09.json'
    data=json.loads(phone.read_bytes())
    chosen={k:data[k] for k in ('completed','same_boot','when','mode','removed','sha256')}
    chosen['source_sha256']=sha(phone)
    chosen['results']=[v for v in data['results'] if v.startswith(('BEGIN','REGULAR_CODECS','AUDIO','PART opus','COMPLETE','CODEC dec audio/opus'))]
    info(e/'handset.json',chosen)
    for n,key in [('12','baseline'),('14','normal'),('15','opus'),('13','minimal')]:
        a=r/('audio-r'+n);b=e/'Android11'/key
        for f in ['audio.txt','stage.json']:put(a/f,b/f)
        trace=(a/'console.log').read_bytes()
        check(b'CTC_AUDIO_R_END=0' in trace and b'Kernel panic' not in trace and b'CTC_VIRT_ION system heap ready' in trace,key)
    for n,key in [('05','normal'),('06','audio'),('07','opus'),('09','minimal')]:
        a=r/('audio'+n);b=e/'Android12L'/key
        for f in ['codec.txt','checked.json']:put(a/'run01'/f,b/f)
        put(a/'demo/guest.json',b/'guest.json')
    t=e/'Android12L'
    control(r/'audio11',t/'dual32')
    for n,key in [('02','original64'),('03','graphics64'),('04','trace64'),('05','dual64')]:
        a=lab/('display64/media'+n)
        control(a,t/key,'run02' if n=='04' else 'run01')
    for f in ['trace-arm64-v8a.log','trace-armeabi-v7a.log']:
        put(lab/'display64/media04/run02'/f,t/'trace64'/f)
    control(lab/'display64/media04',t/'tracePass64','run01')
    manifest(d)
    verify(d)
def verify(d):
    sp.run([sys.executable,'-IB','-X','utf8','verify_media.py'],cwd=d,check=True)
    print('PASS',sha(d/'SHA256SUMS.txt'))
def finish(d,lab):
    e=d/'Evidence'
    control(lab/'display64/media05',e/'Android12L/repeat64','run02')
    for n,group in [('03','dual64'),('04','dual32')]:
        run=lab/('ctc12r2/replay-media'+n+'/run')
        p=e/'Replay'/group
        for f in ['codec.txt','checked.json']:put(run/f,p/f)
        log=(run/'console.log').read_bytes()
        info(p/'replay.json',dict(sha256=hashlib.sha256(log).hexdigest(),completed=b'CTC_LAB_PROBE_FINISHED' in log,
             allocation_warnings=log.count(b'page allocation failure:'),fatal=log.count(b'Kernel panic'),
             output=sha(run/'codec.txt'),guest=sha(e/'Android12L'/group/'guest.json')))
    for n,prefix,names in [('03','calculator',['initial','maximum']),('04','typing',['language','candidate','committed'])]:
        run=base/('work/r12/yuvSmoke'+n)
        for name in names:put(run/(name+'.png'),e/'Desktop'/(name+'.png'))
        put(run/'states.json',e/'Desktop'/(prefix+'.json'))
    for x in (d/'Window').iterdir():
        check(sha(x)==sha(base/'work/r12/YView02/Window'/x.name)==sha(base/'work/r12/Media03/Window'/x.name),'UI '+x.name)
    put(src/'media_source.md',d/'Source/README.md')
    put(src/'media_guide.md',d/'实验报告.md')
    md=(d/'实验报告.md').read_text(encoding='utf8')
    with tempfile.TemporaryDirectory(dir=base/'SM-G5309W-Lab',prefix='render-media-') as temp:
        p=Path(temp)
        shutil.copytree(d,p,dirs_exist_ok=True)
        render(md,p/'实验报告.html','手机继续使用 AAC 投屏。视频与 Opus 改动只在电脑上的 Android 副本验证。',[('真机投屏','AAC + H.264'),('Android 12L','64 位及 32 位'),('色卡时间戳','12 / 12'),('采集真实音频','未使用')],'SM-G5309W   /   MEDIA   /   CODEC2')
        put(p/'实验报告.html',d/'实验报告.html')
    for cmd in [['viewer.py','--check','maximum.png'],['check_ui.py','--gui','initial.png','maximum.png','candidate.png','committed.png']]:
        sp.run([sys.executable,'-IB','-X','utf8',d/'Window'/cmd[0],cmd[1],*[e/'Desktop'/n for n in cmd[2:]]],cwd=d,check=True)
    manifest(d);verify(d)
if __name__=='__main__':
    op=sys.argv[1]
    d=Path(sys.argv[2]).absolute()
    if op=='stage':stage(d,Path(sys.argv[3]))
    elif op=='finalize':finish(d,Path(sys.argv[3]))
    elif op=='publish':
        out=base/'SM-G5309W-Lab/Media-Compat'
        check(not out.exists(),'target exists')
        verify(d)
        shutil.copytree(d,out)
        verify(out)
    else:raise SystemExit('stage | finalize | publish')
