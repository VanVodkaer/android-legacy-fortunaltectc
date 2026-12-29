"""Render the local SM-G5309W catalog and verify its links, samples and child manifests."""
from pathlib import Path
import shutil,tempfile,subprocess as sp,html,sys,os,re,json,hashlib,datetime
from urllib.parse import unquote
from verify import HW,REC,C3,LAB,read,sha,entries,safe,check,links,measurements
here=Path(__file__).resolve().parent
root=here.parents[2]
home=root/LAB
work=root/'work/r12'
def source_samples():
    s=[]
    for f in sorted(work.glob('phone-idle[0-9][0-9].json')):
        r=read(f)
        check(set(r)==set('battery binder cameras_idle data_kib hal mem_kib platform probe_absent profile screen_asleep time uptime_seconds zram_bytes'.split()),f)
        check(all(set(row)==set(read(work/'phone-idle01.json')[key]) for key,row in r.items() if isinstance(row,dict)),f)
        check(all(r[x] for x in ('cameras_idle','probe_absent','screen_asleep')),f)
        s.append((f,r))
    return s
def page(samples,preview=False):
    src=(here/'index.html').read_text(encoding='utf8')
    p,v=samples[-1]
    dt=datetime.datetime.fromisoformat(v['time'])
    check(dt.utcoffset().total_seconds()==8*3600,'时区')
    minutes=v['uptime_seconds']//60
    doc=src.replace('@UP@',f'{minutes//60} 时 {minutes%60:02} 分').replace('@FREE@',f"{v['data_kib']['free']/1024**2:.2f}")
    doc=doc.replace('@STAMP@',dt.strftime('%Y-%m-%d %H:%M')).replace('@POINT@','Status/'+p.name)
    check(not re.search(r'@[A-Z]+@',doc),'unexpanded')
    if preview:
        def convert(m):
            p=home/m[1]
            if not p.is_file():p=home/m[1].replace('Native64-12L/','.ctc-legacy-stage-02/')
            check(p.is_file(),p)
            return 'src="'+p.resolve().as_uri()+'"'
        doc=re.sub(r'src="([^"]+)"',convert,doc)
    return doc
def preview(serial):
    check(re.fullmatch('[0-9]{2}',serial),serial)
    d=work/('HubPreview'+serial)
    d.mkdir()
    doc=page(source_samples(),True)
    (d/'preview.html').write_text(doc,encoding='utf8')
    browser=Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe')
    check(browser.is_file(),browser)
    with tempfile.TemporaryDirectory(dir=d,ignore_cleanup_errors=True) as t:
        for w,h,id in [(1350,960,''),(405,905,''),(1350,860,'lab'),(405,1000,'lab')]:
            png=d/((id or 'home')+'-'+str(w)+'.png')
            file=png.with_suffix('.html')
            snippet=doc
            if id:
                snippet=doc[:doc.index('<nav ')]+'<main>'+doc[doc.index('<section id="'+id+'"'):]
            wrapper=f'<!doctype html><meta charset="utf-8"><style>body{{margin:0}}iframe{{display:block;border:none;width:{w}px;height:{h}px}}</style>'
            file.write_text(wrapper+'<iframe srcdoc="'+html.escape(snippet,quote=True)+'"></iframe>',encoding='utf8')
            args=[browser,'--headless=new','--disable-gpu','--disable-extensions','--no-first-run','--no-default-browser-check',
                 '--hide-scrollbars','--disable-background-networking','--disable-features=Translate,OptimizationHints,MediaRouter',
                 '--force-device-scale-factor=1','--no-proxy-server','--host-resolver-rules=MAP * ~NOTFOUND','--disable-sync',
                 '--run-all-compositor-stages-before-draw','--virtual-time-budget=1200',
                 '--user-data-dir='+t,'--window-size='+str(w)+','+str(h),'--screenshot='+str(png),file.as_uri()]
            res=sp.run(args,capture_output=True,creationflags=sp.CREATE_NO_WINDOW,timeout=50)
            check(png.is_file() and png.stat().st_size>10000,(res.returncode,res.stderr[-180:]))
            print(png.name,png.stat().st_size,flush=True)
def build(serial):
    check(re.fullmatch('[0-9]{2}',serial),serial)
    target=work/('HubRelease'+serial)
    target.mkdir()
    groups={}
    for item in sorted([f for f in home.iterdir() if f.is_dir() and not f.name.startswith('.') and (f/'SHA256SUMS.txt').is_file()]+
              [root/s for s in (HW,REC,C3)]):
        name=item.relative_to(root).as_posix()
        check(item.resolve()==item and item!=home and item.parent in (home,root),'范围')
        sums=item/'SHA256SUMS.txt'
        m=entries(sums)
        size=sum(safe(item,k).stat().st_size for k in m)
        groups[name]=dict(count=len(m),bytes=size,sha256=sha(sums))
    check(all(LAB+'/'+n in groups for n in ('Native64-12L','Native64-12L-Core','Android12L-ARM32-R3','APK-Check-13','Android13-A53','HW1-Retest','HW1-Rebuild','Android12L-Isolated','ARM64-Startup','Boot64-R11')) and len(groups)>=29,'尚未归档')
    check(C3 in groups and LAB+'/Boot64-R11b' in groups,'缺少 C3 或 R11b')
    samples=source_samples()
    (target/'Status').mkdir()
    log=[]
    for f,t in samples:
        shutil.copyfile(f,target/'Status'/f.name)
        item={'time':t['time'],'uptime_seconds':t['uptime_seconds'],'asleep':t['screen_asleep'],'data_free_kib':t['data_kib']['free']}
        if log:
            item['elapsed']=int((datetime.datetime.fromisoformat(item['time'])-datetime.datetime.fromisoformat(log[-1]['time'])).total_seconds())
            item['difference']=item['uptime_seconds']-log[-1]['uptime_seconds']
            if f.name in ('phone-idle13.json','phone-idle15.json'):
                run='第一次' if f.name=='phone-idle13.json' else '第二次'
                item['event']=run+' Android 12L 隔离试机后重新启动 Android 11 HW1'
                item['difference']=None
            elif f.name=='phone-idle16.json':
                item['event']='自编译 R11a 二级引导启动 TWRP 后，恢复并重启 Android 11 HW1'
                item['difference']=None
            elif f.name=='phone-idle18.json':
                item['event']='R11b 交接能力复核和第三次 12L 隔离试机分别完成后，两次回到 Android 11 HW1'
                item['difference']=None
        log.append(item)
    names=['Status/'+f.name for f,_ in samples]
    def write(n,a):
        with (target/n).open('x',encoding='utf8',newline='\n') as f:json.dump(a,f,ensure_ascii=False,indent=2,sort_keys=True);f.write('\n')
    write('Status/uptime.json',log)
    write('Status/index.json',dict(version=1,groups=groups,samples=names))
    (target/'请先阅读.html').write_text(page(samples),encoding='utf8',newline='\n')
    shutil.copyfile(here/'verify.py',target/'核验全部.py')
    (target/'核验全部.cmd').write_bytes(b'@echo off\r\ncd /d "%~dp0"\r\npython -IB -X utf8 "%~n0.py"\r\nset result=%ERRORLEVEL%\r\npause\r\nexit /b %result%\r\n')
    print('groups',len(groups),'measurements',len(samples))
    measurements(root,target,read(target/'Status/index.json'))
    members=sorted(f for f in target.rglob('*') if f.is_file())
    (target/'SHA256SUMS.txt').write_text(''.join(sha(f)+'  '+f.relative_to(target).as_posix()+'\n' for f in members),encoding='utf8',newline='\n')
    return target
def publish(serial):
    d=work/('HubRelease'+serial)
    check(d.resolve().parent==work and d.resolve()==d and re.fullmatch('[0-9]{2}',serial),'stage')
    files=entries(d/'SHA256SUMS.txt')
    for n,h in files.items():
        check(n in ('请先阅读.html','核验全部.cmd','核验全部.py') or n.startswith('Status/'),n)
        check(sha(safe(d,n))==h,n)
    old=home/'SHA256SUMS.txt'
    allowed={}
    if old.exists():
        check((home/'Status/index.json').is_file() and read(home/'Status/index.json').get('version')==1,'非本工具的文件')
        allowed=entries(old)
        for n,h in allowed.items():check(sha(safe(home,n))==h,'已有文件变化 '+n)
    for n in files:
        p=home/n
        check(not p.is_symlink() and (n in allowed or not p.exists()) and p.resolve().is_relative_to(home),n)
    for n in [*files,'SHA256SUMS.txt']:
        dest=home/n
        dest.parent.mkdir(exist_ok=True)
        if dest.is_file() and sha(dest)==sha(d/n):continue
        with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as f:
            temp=Path(f.name)
            f.write((d/n).read_bytes())
        check(sha(temp)==sha(d/n),n)
        os.replace(temp,dest)
    sp.run([sys.executable,'-IB','-X','utf8',home/'核验全部.py','--quick'],check=True)
    print('index digest',sha(old))
if __name__=='__main__':
    {'preview':preview,'build':build,'publish':publish}[sys.argv[1]](sys.argv[2])

