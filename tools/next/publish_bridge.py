"""Publish the offline-only Core lab. Accept only fixed local test outputs."""
from pathlib import Path
import os,re,sys,shutil,subprocess as sp,tempfile,json,gzip,hashlib
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(here.parent),str(here.parent/'ctc115')]
from vendor_lab.proof import check,sha,read,dump
from publish_legacy import provide,record
from bridge_lab import cases
from render import render,manifest
root=here.parents[1]
parent=root/'SM-G5309W-Lab'
r8=parent/'Native64-12L'
src=here/'bridge_lab'
def textfile(d,text):
    d.parent.mkdir(parents=True,exist_ok=True)
    check(not d.is_symlink() and d.resolve().is_relative_to(stage),'new text')
    d.write_text(text,encoding='utf8',newline='\n')
def code(d):
    for folder in ['bridge_lab','driver_lab','settings_lab']:
        for n in sorted((here/folder).rglob('*')):
            if not n.is_file() or n.suffix not in ['.h','.c','.java','.py','.sh','.xml','.in']:continue
            target=d/'Source'/n.relative_to(here)
            if n.parent==src and n.name in ('verify_core.py','replay.py'):target=d/n.name
            check(not n.is_symlink() and not target.is_symlink() and target.resolve().is_relative_to(stage),'source')
            target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(n,target)
    for n in ['monitor_init.py','virt_rev11.h','virt_hal.c','Apache-2.0','COPYING','LICENSES/preferred/GPL-2.0','LICENSES/exceptions/Linux-syscall-note']:
        provide(r8/'Source'/n,d/'Source'/n)
    provide(r8/'Kernel/COPYING',d/'Kernel/COPYING')
    for name in ['abi','modules','before','route','apps','normal','middle','light','plain','alias','sessions','check']:
        p=d/('run-'+name+'.cmd' if name!='check' else 'check.cmd')
        cmd='wsl.exe -d Ubuntu --cd "%CD%" --exec python3 -IBu replay.py --ram-work --mode '+name if name!='check' else 'python -IB -X utf8 verify_core.py'
        p.write_bytes(('@echo off\r\ncd /d "%~dp0"\r\n'+cmd+'\r\nset result=%ERRORLEVEL%\r\npause\r\nexit /b %result%\r\n').encode('ascii'))
def kernels(d):
    for n in ('statx.diff','async.diff'):provide(r/'kernel03'/n,d/'Kernel'/n)
    for tag,name,dup,cfg,save in [('board','board02','board03','board','BoardOnly/kernel-aarch64.gz'),('media','media03','media04','ion','VirtOnly/kernel.gz')]:
        left=r/name;right=r/dup
        build=read(left/'build.json')
        for n in ('build','dispatch'):
            f=n+'.json'
            provide(left/f,d/'Kernel'/(tag+'-'+f))
            check(sha(left/f)==sha(right/f),f)
        # The repeat builds keep Image.gz, System.map, .config and build-time ELF hashes.
        # Identical duplicate ELF and Image files were de-duplicated after comparison.
        art={n:sha(right/'build/out'/n) for n in ('.config','arch/arm64/boot/Image.gz','System.map')}
        art['arch/arm64/boot/Image']=hashlib.sha256(gzip.decompress((right/'build/out/arch/arm64/boot/Image.gz').read_bytes())).hexdigest()
        art['vmlinux']=read(right/'dispatch.json')['sha256']['vmlinux']
        check(art['vmlinux']==read(right/'build.json')['build']['vmlinux'],'repeat ELF')
        for n,v in art.items():check(sha(left/'build/out'/n)==v,n)
        provide(left/'build/out/.config',d/'Kernel'/(cfg+'.config'))
        provide(left/'build/out/arch/arm64/boot/Image.gz',d/save)
        record(d/'Evidence/Kernels'/(tag+'-repeat.json'),dict(build=sha(right/'build.json'),dispatch=sha(right/'dispatch.json'),artifacts=art))
    provide(r/'board02/build.json',d/'Kernel/board.json')
    provide(r/'policy01/check.txt',d/'Evidence/Kernels/binder.txt')
    for path,key in [('board','board'),('cases/cases','cases'),('wire/vectors','wire'),('layout/report','layout'),('isp/abi','abi')]:
        for build in ['board02','board03']:provide(r/build/'suite'/(path+'.json'),d/'Evidence/Board'/(key+'.json'))
def probes(d):
    for n,name,ram in [('07','stat',None),('08','both','initramfs.gz'),('09','modules','modules.gz')]:
        p=o/('abi'+n)
        m=read(p/'passes.json')
        check(m['console']==sha(p/'console.log') and m['excerpt']==sha(p/'excerpt.txt') and m['config']==sha(p/'config.json'),'probe')
        check(cases.verify_probe((p/'excerpt.txt').read_text(encoding='utf8'),n!='07')==m['stats'],'stats')
        f=d/'Evidence/ABI'/name
        for s in ('excerpt.txt','config.json','passes.json'):provide(p/s,f/s)
        if ram:provide(p/'initramfs.gz',d/'VirtOnly'/ram)
        if n=='09':
            textfile(f/'details.txt',cases.inspect((p/'console.log').read_text(encoding='utf8',errors='replace')))
            for a in ('init.c','time_test.h','virt_rev11.h','ion_test.h','ctc_ion_abi.h','stat_check.h'):provide(p/a,d/'Source/Probe'/a)
            for a in ('probe.c','hashes.json'):provide(x/'probe01'/a,d/'Source/Probe'/a)
def images(d):
    v=d/'VirtOnly'
    for name in ['disk01','disk02','disk03']:
        for f in ('trial.json','audit.json','patch.delta','ctc-postboot.sh'):provide(r/name/f,v/name/f)
    a='surround_sound_configuration_5_0.xml'
    provide(r/'disk03'/a,v/'disk03'/a)
    for name,types in [('variants01',['middle']),('variants02',['normal','middle','light'])]:
        provide(r/name/'ctc-postboot.sh',v/name/'ctc-postboot.sh')
        for t in types:
            for n in ('trial.json','patch.delta'):provide(r/name/t/n,v/name/t/n)
    for f in ('baseline.json','tune.json','targets.json','components.diff','finished/hashes.json'):
        provide(o/'obj08'/f,d/'Source/Middle'/Path(f).name)
    provide(r/'audio01/Route.apk',v/'Route.apk')
    provide(r/'audio01/route.json',d/'Source/bridge_lab/audio/route.json')
def drivers(d):
    v=d/'VirtOnly'
    for mode,folder in [('plain','set01'),('select','set01'),('alias','set02')]:
        for f in ('audit.json','patch.delta','trial.json'):provide(x/folder/mode/f,v/'Sensors'/mode/f)
        provide(x/folder/'ctc-postboot.sh',v/'Sensors/ctc-postboot.sh')
    provide(x/'probe02/hashes.json',d/'Source/driver_lab/hashes.json')
    s=x.parent/'settings'
    for n in ('systems','signatures','apps','plain','alias','normal','middle','light'):
        provide(s/'patch01'/(n+'.json'),v/'Settings'/(n+'.json'))
    provide(s/'patch01/settings.gz',v/'Settings/settings.gz')
    provide(s/'check01.json',d/'Evidence/Settings/original.json')
    for n in ('09','10','11'):
        f=o/('obj'+n)
        provide(f/'finished/hashes.json',d/'Evidence/Settings'/('apk'+n+'.json'))
        if n!='10':provide(f/'provider.diff',d/'Source/settings_lab/provider.diff')
    for n in ('extract_graph.py','components.py'):provide(r8/'Source/legacy_lab'/n,d/'Source/legacy_lab'/n)
    provide(o/'graph04/info.json',d/'Source/settings_lab/inputs.json')
    provide(s/'test02/Route.java',d/'Source/Sessions/Route.java')
    provide(s/'test02/out/route.json',d/'Source/Sessions/route.json')
    provide(s/'test02/out/Route.apk',v/'Settings/Route.apk')
    f=x/'plain01'
    u=d/'Evidence/Settings/failed'
    for n in ['boot.json','config.json','stop.txt']:provide(f/n,u/n)
    check(read(f/'boot.json')['log']==sha(f/'console.log'),'failed log')
    raw=(f/'console.log').read_text(encoding='utf8',errors='replace')
    rows=[l for l in raw.splitlines() if 'E/AndroidRuntime( 1106)' in l]
    first=next(i for i,t in enumerate(rows) if '*** FATAL EXCEPTION IN SYSTEM PROCESS' in t)
    end=next(i for i,t in enumerate(rows) if 'PhoneWindowManager.updateSettings(' in t)
    textfile(u/'stack.txt','\n'.join(rows[first:end+1])+'\n')
def boot(d,name,t):
    folder=(x if name in ('select02','alias01') else r)/name
    if name=='route02':folder=r/'share-route01/result'
    dest=d/'Evidence/Boot'/name
    a,p,z=cases.report(folder,*t)
    record(dest/'observations.json',a)
    record(dest/'processes.json',p)
    files=['config.json','boot.json','identity.txt','display.png','display.txt','display.sha256']
    if t[0]=='apps':
        files+=['app32.txt','app64.txt','ime.txt','weichi.txt','maximum.xml','weichi.xml']
        files += [k+'.'+suffix for k in ('app32','app64','weichi','maximum','keyboard','chinese') for suffix in ('png','sha256')]
    elif t[0] in ('route','before','sessions','alias','plain','select'):
        files+=['route.txt']
        record(dest/'routes.json',z)
    else:
        files+=['switch.txt','memory.txt','codec.txt']
        record(dest/'visits.json',z)
    for n in files:provide(folder/n,dest/n)
    check(cases.report(dest,*t)==(a,p,z),name)
    print('PASS',name,'cache',p['cache_unique'],'retained',z.get('kept','-') if z else '-')
def archive(d,all_runs=False):
    groups=cases.runs if all_runs else cases.preliminary
    for n,t in groups.items():boot(d,n,t)
    if all_runs:
        record(d/'Evidence/runs.json',{n:list(v) for n,v in groups.items()})
        record(d/'Evidence/summary.json',cases.summary(d/'Evidence',groups))
def final_check(d,full=False):
    for folder in ('Evidence','Source/Middle','Source/Probe','Kernel','VirtOnly'):
        for p in (d/folder).rglob('*'):
            if not p.is_file() or p.suffix in ('.png','.apk','.gz','.delta','.diff'):continue
            check(not re.search(rb'(?i)(?:[a-z]:[\\/](?:Users|Windows|Temp)|/mnt/[a-z]/|/home/[^$ /]+/|BEGIN [^\n]*PRIVATE KEY|\.keystore|wpa_supplicant\.conf|android_id[ =])',p.read_bytes()),p)
    sp.run([sys.executable,'-IB','-X','utf8','-c',"import sys;sys.path.insert(0,'.');import verify_core as v;v.main("+str(full)+")"],cwd=d,check=True)
def build(d):
    check(d.parent==parent and d.resolve()==d and not d.is_symlink(),'fresh')
    d.mkdir(exist_ok=True)
    code(d);kernels(d);probes(d);images(d);drivers(d)
    archive(d);manifest(d);final_check(d)
def finish(d):
    code(d);archive(d,True)
    report=(src/'guide.md').read_text(encoding='utf8')
    check(report.count('@TABLE@')==1,'draft')
    data=read(d/'Evidence/summary.json')
    table=['| 回收阈值 | 原进程保留 | 缓存进程回收 | 主缺页 | 换入页 | 换出页 |',
           '|---|---:|---:|---:|---:|---:|']
    for key,label in [('normal','默认'),('middle','中间'),('light','较低')]:
        for i,name in enumerate(n for n in cases.current if n.startswith(key)):
            z=data[name]
            vals=[label+('复测' if i else ''),str(z['retained'])+' / 12',str(z['unique'])]
            vals+=[format(z['after_install'][k],',') for k in ('pgmajfault','pswpin','pswpout')]
            table.append('| '+' | '.join(vals)+' |')
    report=report.replace('@TABLE@','\n'.join(table))
    textfile(d/'实验报告.md',report)
    textfile(d/'Source/README.md',(src/'source.md').read_text(encoding='utf8'))
    manifest(d)
    render(report,d/'实验报告.html','电脑端 Android 12L 离线实验。这里没有手机刷机包。实机继续使用 Android 11 HW1。',
      [('来宾进程','32 + 64 位'),('旧内核','3.10.28'),('调用入口','14 / 14'),('音量曲线','8 / 8')],'SM-G5309W   /   REV 11   /   R9')
    manifest(d);final_check(d,True)
    print('READY',sha(d/'SHA256SUMS.txt'))
def publish(d):
    dest=parent/'Native64-12L-Core'
    check(not dest.exists() and not dest.is_symlink() and d.resolve()==d and d.parent==parent and
        (d/'实验报告.html').is_file() and (d/'Source/README.md').is_file(),'target')
    final_check(d,True);d.rename(dest);final_check(dest,True)
    print(dest,sha(dest/'SHA256SUMS.txt'))
if __name__=='__main__':
    _,op,idx,lab=sys.argv
    check(re.fullmatch('[0-9]{2}',idx),'stage')
    stage=parent/('.ctc-bridge-stage-'+idx)
    check(stage.resolve()==stage and not stage.is_symlink(),'target')
    r=Path(lab)/'abi-dual/bridge';o=r.parent/'older';x=r.parent/'driver'
    if op=='stage':build(stage)
    elif op=='refresh':code(stage);manifest(stage);final_check(stage)
    elif op=='finish':finish(stage)
    elif op=='publish':publish(stage)
    else:raise SystemExit('stage | refresh | finish | publish')

