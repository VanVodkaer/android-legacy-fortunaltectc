"""Copy only reviewed local ARM32 build artifacts and synthetic guest results."""
from pathlib import Path
import sys,os,shutil,subprocess as sp,hashlib,re,gzip,json
here=Path(__file__).resolve().parent
source=here/'armv7_lab'
sys.path[:0]=[str(source),str(here),str(here.parent/'ctc115')]
from publish_legacy import record,provide
from vendor_lab.proof import read,sha,check
from render import manifest,render
from results import validate,payload
parent=here.parents[1]/'SM-G5309W-Lab'
def text(target,data):
    check(target.resolve().is_relative_to(draft) and not target.is_symlink(),'path')
    target.parent.mkdir(exist_ok=True,parents=True)
    target.write_text(data,encoding='utf8',newline='\n')
def sources(d):
    for p in source.iterdir():
        if p.suffix not in ['.py','.c','.h','.sh']:continue
        dst=d/p.name if p.name in ('verify_r3.py','replay.py') else d/'Source/armv7_lab'/p.name
        check(not dst.is_symlink() and dst.resolve().is_relative_to(draft),dst)
        dst.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,dst)
    f=d/'Source'
    for file in ['virt_binder_pair.c','bridge_lab/stat_check.h','bridge_lab/audio/Route.java',
                 'bridge_lab/audio/AndroidManifest.xml','bridge_lab/audio/build.py','settings_lab/fix.py']:
        provide(here/file,f/file)
    for file in ['Apache-2.0','COPYING','LICENSES/preferred/GPL-2.0','LICENSES/exceptions/Linux-syscall-note']:
        provide(parent/'Native64-12L/Source'/file,f/file)
    provide(parent/'Native64-12L/Kernel/COPYING',d/'Kernel/COPYING')
    for name in ('board','abi','audio','apps','check'):
        cmd='wsl.exe -d Ubuntu --cd "%CD%" --exec python3 -IBu replay.py --mode '+name if name!='check' else 'python -IB -X utf8 verify_r3.py'
        p=d/('check.cmd' if name=='check' else 'run-'+name+'.cmd')
        p.write_bytes(('@echo off\r\ncd /d "%~dp0"\r\n'+cmd+'\r\nset result=%ERRORLEVEL%\r\npause\r\nexit /b %result%\r\n').encode('ascii'))
def resources(d):
    for n in ('vfs32.diff','notify32.diff'):provide(w/'recipe01'/n,d/'Kernel'/n)
    for mode,platform,name in [('board','board','BoardOnly'),('virt','guest','Virtual')]:
        a=w/(mode+'02');b=w/(mode+'03');p=d/name;k=d/'Kernel'
        p.mkdir(exist_ok=True)
        check(sha(a/'build.json')==sha(b/'build.json'),mode)
        for file in ('zImage','config','Image','System.map'):
            check(sha(a/file)==sha(b/file)==read(a/'build.json')['hashes'][file],file)
        for start,end in [(a/'build.json',mode+'-build.json'),(b/'build.json',mode+'-repeat.json'),(a/'config',mode+'.config')]:
            provide(start,k/end)
        def warnings(input):
            return sorted(x for x in input.read_text(encoding='utf8',errors='replace').splitlines() if 'warning:' in x)
        rows=warnings(a.with_suffix('.log'))
        check(rows==warnings(b.with_suffix('.log')),'toolchain warnings')
        text(k/(mode+'-warnings.txt'),'\n'.join(rows)+'\n')
        raw=(a/'zImage').read_bytes()
        with (p/'zImage.gz').open('xb') as out:out.write(gzip.compress(raw,compresslevel=9,mtime=0))
        for n in ('audit.json','image.delta.gz'):provide(w/('disk-'+platform+'-isolated02')/n,p/n)
        provide(w/'link01'/(platform+'.json'),p/'references.json')
    check(sha(w/'image02/boot.json')==sha(w/'image03/boot.json') and
        sha(w/'image02/lab-only.boot.bin')==sha(w/'image03/lab-only.boot.bin')==read(w/'image02/boot.json')['sha256'],'board')
    provide(w/'image03/boot.json',d/'BoardOnly/boot.json')
    for idx,seq,key in [('01','03','first'),('02','01','repeat')]:
        a=w/('abi'+idx)
        m=read(a/('run'+seq+'.json'))
        check(sha(a/'initramfs.gz')==m['initrd'] and sha(a/('run'+seq+'.log'))==m['console'],'probe')
        provide(a/('run'+seq+'.json'),d/'Evidence'/('abi-'+key+'.json'))
    provide(w/'abi02/initramfs.gz',d/'Virtual/initramfs.gz')
    provide(w/'abi02/pair.c',d/'Source/armv7_lab/pair.c')
    provide(w/'replay01-driver.py',d/'Virtual/run_android_lab.py')
    provide(w/'audio01/out/Route.apk',d/'Virtual/Route.apk')
    provide(w/'audio01/Route.java',d/'Source/armv7_lab/Route.java')
    provide(w/'isolated01/guest.json',d/'Evidence/guest.json')
def boot(d,n,mode,full):
    folder={'r2':w.parent/'ctc12r2/guest05/run01','replay01':w/'share-apps01/run'}.get(n,w/n/'run')
    obs,data=validate(folder,mode,full)
    dst=d/'Evidence'/n
    for name in ['checked.json',*payload(full,data is not None)]:provide(folder/name,dst/name)
    record(dst/'findings.json',obs)
    if data:record(dst/'audio.json',data)
    check(validate(dst,mode,full)==(obs,data),mode)
def verify(d,full):
    for folder in ('Evidence','BoardOnly','Virtual','Kernel'):
        for p in (d/folder).rglob('*'):
            if not p.is_file() or p.suffix in ('.gz','.png','.apk','.diff'):continue
            check(not re.search(rb'(?i)(?:[a-z]:[\\/](?:Users|Windows|Temp)|/mnt/[a-z]/|/home/[^$ /]+/|BEGIN [^\n]*PRIVATE KEY|\.keystore|wpa_supplicant\.conf|android_id[ =])',p.read_bytes()),p)
    sp.run([sys.executable,'-IB','-X','utf8','-c',"import sys;sys.path.insert(0,'.');import verify_r3 as v;v.main("+str(full)+")"],cwd=d,check=True)
def main(op):
    if op=='stage':
        draft.mkdir()
        sources(draft);resources(draft)
        for key,kind,full in [('r2','r2',True),('control01','control',False),('declaration01','declaration',False)]:
            boot(draft,key,kind,full)
    elif op in ('refresh','finish'):sources(draft)
    elif op=='publish':
        target=parent/'Android12L-ARM32-R3'
        check(not target.exists() and not target.is_symlink() and (draft/'实验报告.html').is_file(),'destination')
        verify(draft,True);draft.rename(target);verify(target,True)
        print(target,sha(target/'SHA256SUMS.txt'));return
    else:raise ValueError(op)
    if op=='finish':
        for n in ('isolated01','replay01'):boot(draft,n,'isolated',True)
        md=(source/'guide.md').read_text(encoding='utf8')
        text(draft/'实验报告.md',md)
        text(draft/'Source/README.md',(source/'source.md').read_text(encoding='utf8'))
        manifest(draft)
        render(md,draft/'实验报告.html','本页记录电脑上的 ARM32 实验。手机仍使用 Android 11 HW1。没有可刷入的文件。',
          [('安卓版本','12L · SDK 32'),('应用位宽','32 位'),('虚拟播放','2 种采样率'),('音量曲线','4 / 4')],'SM-G5309W   /   REV 11   /   R3')
    manifest(draft);verify(draft,op=='finish')
    print('OK',sha(draft/'SHA256SUMS.txt'))
if __name__=='__main__':
    _,op,idx,lab=sys.argv
    check(re.fullmatch('[0-9]{2}',idx),'directory')
    w=Path(lab)/'armv7-r3'
    draft=parent/('.ctc-v7-stage-'+idx)
    check(draft.resolve()==draft and not draft.is_symlink(),'path')
    main(op)

