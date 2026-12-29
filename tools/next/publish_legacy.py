"""Build an offline-only 12L-on-3.10 laboratory release. All source artifacts are local."""
from pathlib import Path
import sys,os,subprocess as sp,shutil,hashlib,json,re,tempfile
here=Path(__file__).resolve().parent
work=here.parents[1];labroot=work/'SM-G5309W-Lab'
src=here/'legacy_lab'
sys.path[:0]=[str(here),str(here.parent/'ctc115')]
from vendor_lab.proof import check,sha,read,dump
from vendor_lab.package import put
from legacy_lab.checks import verify_boot,counters,process_counts,switch_stats,cache_system,cache_media
from legacy_lab.start import switch_images,switch_apks
from legacy_lab.start import appsums,mediasums
from legacy_lab.score import summary
from render import manifest,render
def provide(f,t):
    if t.exists():
        check(t.is_file() and not t.is_symlink() and sha(f)==sha(t),t)
    else:put(f,t)
def record(t,data):
    if t.exists():check(read(t)==data,t)
    else:t.parent.mkdir(exist_ok=True,parents=True);dump(t,data)
def code(d):
    s=d/'Source'
    for f in sorted(src.iterdir()):
        if f.suffix not in ('.py','.sh','.h'):continue
        target=d/f.name if f.name in ('replay.py','verify.py') else s/'legacy_lab'/f.name
        target.parent.mkdir(exist_ok=True,parents=True)
        check(not target.is_symlink() and target.resolve().is_relative_to(d),'code')
        shutil.copyfile(f,target)
    for f in ['virt_ion.c','monitor_init.py','qemu_console.py','virt_check.c','virt_binder_pair.c','virt_hal.c','virt_hal.h',
              'virt_rev11.h','CtcRuntime.java','abi12.py','make_android_lab.py','run_android_lab.py']:
        provide(here/f,s/f)
    for f in ['raw_ext4.py','bootimage.py']:provide(here.parent/f,s/f)
    for f in ['build.py','ProbeActivity.java','ImageActivity.java','probe.c']:provide(here/'app_probe'/f,s/'app_probe'/f)
    provide(o/'cards01/apps.json',s/'app_probe/images.json')
    for f in ['proof.py','compare.py','tree.py','compose.py','guest.py']:provide(here/'vendor_lab'/f,s/'vendor_lab'/f)
    prev=labroot/'Native64-Mix/Source'
    for f in ['Apache-2.0','COPYING','LICENSES/preferred/GPL-2.0','LICENSES/exceptions/Linux-syscall-note']:provide(prev/f,s/f)
    for f in ['init.c','virt_rev11.h','time_test.h','ion_test.h','ctc_ion_abi.h']:
        provide(o/'abi06'/f,s/'Probe'/f)
    provide(labroot/'Native64-IO2/Source/COPYING',d/'Kernel/COPYING')
    for kind in ('abi','android','apps','media','cache-apps','cache-media','switch','cache-switch'):
        path=d/('run-'+kind+'.cmd')
        path.write_bytes(('@echo off\r\ncd /d "%~dp0"\r\nwsl.exe -d Ubuntu --cd "%CD%" --exec python3 -IBu replay.py --mode '+kind+
                        '\r\nset result=%ERRORLEVEL%\r\npause\r\nexit /b %result%\r\n').encode('ascii'))
    (d/'check.cmd').write_bytes(b'@echo off\r\ncd /d "%~dp0"\r\npython -IB -X utf8 verify.py\r\nset result=%ERRORLEVEL%\r\npause\r\nexit /b %result%\r\n')
def kernels(d):
    v=d/'VirtOnly';k=d/'Kernel';e=d/'Evidence/Kernels'
    for mode,one,two,config,save in [('board','release-board-02','release-board-03/build/out','board',d/'BoardOnly/kernel-aarch64.gz'),
            ('virt','release-virt-01','build08','virt',v/'comparison.gz'),('media','release-media-01','build09','ion',v/'ion-kernel.gz')]:
        path=o/one/'build/out'
        a=read(o/one/'build.json')
        for f in a['delta']:provide(o/f,k/f)
        provide(o/one/'build.json',k/(mode+'.json'))
        provide(path/'.config',k/(config+'.config'))
        provide(path/'arch/arm64/boot/Image.gz',save)
        report={n:sha(o/two/n) for n in a['build']}
        check(a['build']==report,mode)
        record(e/(mode+'-two.json'),report)
    provide(o/'syscalls01.json',e/'syscalls-virt.json')
    provide(o/'syscalls03.json',e/'syscalls-media.json')
    b=d/'Evidence/Board'
    for m,t in [('board','board'),('isp/abi','abi'),('layout/report','layout'),('wire/vectors','wire'),('cases/cases','cases')]:
        provide(o/'suite01'/(m+'.json'),b/(t+'.json'))
    provide(o/'suite01.log',b/'suite.txt')
    x=labroot/'Native64-IO2/Evidence'
    for f in ['board','abi','wire','layout','cases']:
        n=f+'.json'
        a=(x/n).read_text(encoding='utf8')
        a=a.replace('fd1b21e2e4b8a1c53d3e8c15b62120f0492d9045f2e522bb7591f89929499699',sha(k/'board.config'))
        a=a.replace('f40b73702c02f9e33451799b197185048514e3943ca2c8b51868eb980b69e552',read(k/'board.json')['build']['vmlinux'])
        check(json.loads(a)==read(b/n),'IO2 comparison '+n)
def systems(d):
    v=d/'VirtOnly';e=d/'Evidence/System';a=d/'Source/Android'
    for n in ('trial.json','patch.delta'):provide(o/'trial07'/n,v/n)
    provide(o/'trial08/trial.json',v/'media.json');provide(o/'trial08/media.delta',v/'media.delta')
    for name in ('components.diff','baseline.json','targets.json'):provide(o/'obj04'/name,a/name)
    provide(o/'graph01/info.json',a/'inputs.json')
    provide(o/'trial07/ueventd.diff',a/'ueventd.diff')
    provide(o/'trial07/increment.json',e/'declared.json')
    provide(o/'trial07/ion.delta',e/'ion.delta')
    provide(o/'trial03/trial.json',e/'initial.json')
    provide(o/'trial04/trial.json',e/'repeat.json')
    for n in ('system','media'):provide(o/('audit-'+('sys' if n=='system' else n)+'-02.json'),e/(n+'.json'))
    for n,i in [('first','04'),('second','05')]:provide(o/('obj'+i)/'finished/hashes.json',e/(n+'.json'))
    for t,m in [('base','03'),('ion','06')]:
        for f in ('excerpt.txt','config.json','passed.json'):provide(o/('abi'+m)/f,d/'Evidence/ABI'/t/f)
    provide(o/'abi06/initramfs.gz',v/'initramfs.gz')
    for n,h in switch_apks.items():
        base=lab/('app-tests/verified' if n.startswith('Probe') else 'abi-dual/measure01/demo' if n=='Audio.apk' else 'abi-dual/merged02')
        check(sha(base/n)==h,n)
        provide(base/n,v/'Apps'/n)
    for f in ('initramfs.gz','excerpt.txt','init.c','time_test.h'):check(sha(o/'abi05'/f)==sha(o/'abi06'/f),f)
    for f in ('config.json','boot.json','codec.txt','memory.txt'):provide(o/'run11'/f,d/'Evidence/Controls/no-ion'/f)
    for n,title in [('11','no-ion'),('13','missing-declaration'),('14','stopped')]:
        rel=d/'Evidence/Controls'/title
        record(rel/'observations.json',counters(o/('run'+n)/'console.log'))
        for f in ['config.json','boot.json','stop.txt']:
            p=o/('run'+n)/f
            if p.is_file():provide(p,rel/f)
    sources=d/'Source/Cache'
    for f in ['baseline.json','components.diff','tune.json','targets.json','finished/hashes.json']:provide(o/'obj07'/f,sources/Path(f).name)
    provide(o/'graph02/info.json',sources/'inputs.json')
    provide(o/'trial06/trial.json',d/'Evidence/Cache/base.json')
    provide(o/'audit-tune-01.json',d/'Evidence/Cache/audit-base.json')
    for tag,index,num in [('apps','09','02'),('media','10','03')]:
        root=o/('trial'+index)
        provide(root/'cache.delta',v/('cache-'+tag+'.delta'))
        provide(root/'trial.json',v/('cache-'+tag+'.json'))
        provide(o/('audit-tune-'+num+'.json'),d/'Evidence/Cache'/('audit-'+tag+'.json'))
    for tag,folder in [('switch','regular'),('cache-switch','light')]:
        for suffix in ('.json','.delta'):
            provide(o/'switch02'/folder/('switch'+suffix),v/(tag+suffix))
    provide(o/'switch02/regular/ctc-postboot.sh',sources/'ctc-postboot.sh')
    for title in ('switch','cache-switch'):
        p=o/('share-'+title+'01')/'result'
        dst=d/'Evidence/Controls'/('interrupted-'+title)
        for name in ('boot.json','switch.txt'):provide(p/name,dst/name)
        record(dst/'observations.json',counters(p/'console.log'))
def archive_run(d,num,name,kind,ion,variant=None):
    f=o/('run'+num) if num.isdecimal() else o/num/'result'
    dest=d/'Evidence/Boot'/name
    c=verify_boot(f,kind,ion,variant)
    record(dest/'observations.json',c)
    record(dest/'processes.json',process_counts(f/'console.log'))
    files=['config.json','boot.json','identity.txt','display.txt','display.png','display.sha256']
    if kind=='apps':
        files+=['app32.txt','app64.txt','ime.txt','weichi.txt','maximum.xml','weichi.xml']
        files+=[t+'.'+suffix for t in ('app32','app64','weichi','maximum','keyboard','chinese') for suffix in ('png','sha256')]
    if kind in ('media','switch'):files+=['memory.txt','codec.txt']
    if kind=='switch':
        files+=['switch.txt']
        record(dest/'visits.json',switch_stats(f))
    for p in files:provide(f/p,dest/p)
    check(c==verify_boot(dest,kind,ion,variant),name)
    print(name,'verified','LMK',c['count']['lmk'],'AVC',c['count']['avc'])
def accepted(d,detail=False,extra=()):
    cases=[('09','welcome','android',False,None),('10','baseline','apps',False,None),
           ('12','cache-before-ion','apps',False,'5071968dda0c2d4b687201cca7850d007a78d6376872048c3bc89245d9c757c7'),
           ('15','apps','apps',True,None),('16','media','media',True,None),
           ('17','cache-apps','apps',True,cache_system),('18','cache-media','media',True,cache_media),
           ('share-media01','repeat-media','media',True,None)]
    if detail:
        cases+=[('share-switch02','switch','switch',True,switch_images[0]),
                ('share-cache-switch02','cache-switch','switch',True,switch_images[1]),
                ('share-cache-switch03','repeat-cache-switch','switch',True,switch_images[1]),
                ('share-switch03','repeat-switch','switch',True,switch_images[0])]
    cases.extend(extra)
    data={}
    for i,n,t,ion,variant in cases:
        archive_run(d,i,n,t,ion,variant)
        data[n]=dict(kind=t,ion=ion,variant=variant)
    if detail:
        record(d/'Evidence/runs.json',data)
        record(d/'Evidence/summary.json',summary(d/'Evidence'))
    manifest(d)
def stage(d):
    check(not d.is_symlink() and d.resolve().parent==labroot,'new staging')
    d.mkdir(exist_ok=True)
    code(d)
    kernels(d)
    systems(d)
    accepted(d)
    cmd="import sys;sys.path.insert(0,'.');import verify as v;h=v.home;print('staged',v.verify_files(h));v.system_images(h);v.kernel(h);v.board(h);v.abi(h)"
    sp.run([sys.executable,'-IB','-X','utf8','-c',cmd],cwd=d,check=True)
def load_table(e):
    data=summary(e)
    check(data==read(e/'summary.json'),'table')
    table=['| 用例 | 缓存回收 | 原进程保留 | 主缺页 | 换入页 | 换出页 |',
           '|---|---:|---:|---:|---:|---:|']
    for n,t in [('apps','输入与应用'),('cache-apps','输入与应用 · 调整'),('media','音视频'),('repeat-media','音视频 · 复测'),
                ('cache-media','音视频 · 调整'),('switch','六应用切换'),('cache-switch','六应用切换 · 调整'),
                ('repeat-cache-switch','调整 · 复测'),('repeat-switch','默认 · 复测')]:
        s=data[n]
        q=s.get('after_install',{})
        values=[t,str(s['unique']),str(s['retained'])+' / 12' if 'retained' in s else '—']
        values+=[format(q[k],',') if k in q else '—' for k in ('pgmajfault','pswpin','pswpout')]
        table.append('| '+' | '.join(values)+' |')
    return '\n'.join(table)
def confirm(d):
    sp.run([sys.executable,'-IB','-X','utf8','verify.py'],cwd=d,check=True)
    for f in [*(d/'Evidence').rglob('*'),*(d/'Source/Android').rglob('*'),*(d/'Source/Cache').rglob('*')]:
        if not f.is_file() or f.suffix in ('.png','.delta'):continue
        check(not re.search(rb'(?i)(?:[a-z]:[\\/](?:Users|Windows|Temp)|/mnt/[a-z]/|/home/[^$ /]+/|BEGIN [^\n]*PRIVATE KEY|\.keystore|wpa_supplicant\.conf|android_id[ =])',f.read_bytes()),f)
def finish(d):
    check(d.resolve()==d and d.parent==labroot and d.name.startswith('.ctc-legacy-stage-'),'stage')
    code(d)
    accepted(d,True)
    text=(src/'guide.md').read_text(encoding='utf8')
    check(text.count('@TABLE@')==1 and '@TODO' not in text,'report')
    text=text.replace('@TABLE@',load_table(d/'Evidence'))
    (d/'实验报告.md').write_text(text,encoding='utf8',newline='\n')
    shutil.copyfile(src/'source.md',d/'Source/README.md')
    manifest(d)
    render(text,d/'实验报告.html','电脑离线验证。此处没有手机刷机包。真机继续使用 Android 11 HW1。',
        [('来宾系统','12L · SDK 32'),('Linux 内核','3.10.28'),('共享内存','16 / 16'),('应用进程','32 + 64 位')],'SM-G5309W   /   REV 11   /   R8')
    manifest(d)
    confirm(d)
    print('Final',sha(d/'SHA256SUMS.txt'))
def publish(d):
    out=labroot/'Native64-12L'
    check(d.resolve().parent==out.resolve().parent==labroot and d.resolve()==d and d.is_dir()
          and d.name.startswith('.ctc-legacy-stage-') and not out.exists() and not out.is_symlink(),'target')
    check((d/'实验报告.html').is_file() and (d/'Evidence/summary.json').is_file(),'incomplete')
    confirm(d)
    d.rename(out)
    confirm(out)
    print(out,sha(out/'SHA256SUMS.txt'))
def draft(d):
    path=work/'work/r12'/('LegacyDraft'+d.name[-2:])
    check(d.name=='.ctc-legacy-stage-01' and d.parent==labroot and d.resolve()==d and path.resolve()==path and
          path.parent==work/'work/r12' and not path.exists() and not path.is_symlink(),'draft target')
    check((d/'verify.py').is_file() and (d/'SHA256SUMS.txt').is_file() and (d/'VirtOnly/patch.delta').is_file(),'draft')
    d.rename(path)
if __name__=='__main__':
    op=sys.argv[1]
    serial=sys.argv[2]
    check(re.fullmatch('[0-9]{2}',serial),'stage')
    d=labroot/('.ctc-legacy-stage-'+serial)
    lab=Path(sys.argv[3])
    o=lab/'abi-dual/older'
    if op=='stage':stage(d)
    elif op=='collect':accepted(d,True)
    elif op=='finish':finish(d)
    elif op=='publish':publish(d)
    elif op=='draft':draft(d)
    else:raise SystemExit('stage')

