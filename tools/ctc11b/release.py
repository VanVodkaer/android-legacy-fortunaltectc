"""Assemble the exact, verified local R11.2 bundle. Does not access the phone."""
from pathlib import Path
import re, hashlib, tempfile, sys, json, shutil, zipfile, tarfile, io
from urllib.parse import unquote
from markdown_it import MarkdownIt
from lxml import html
ROOT=Path(__file__).resolve().parents[2]
PKG=ROOT/'work/r12/packages'
LOG=ROOT/'logs'
DST=ROOT/'SM-G5309W-R11.2'
ROM='5f577a6470e6f1f358ef7d6b00201ef08e9b4f625e4cfe072ebb8d81551bbff1'
KERNEL='34567f040fac9e57a529cd813628d331cf6c76d17d15d2eaab7f284bbb86520d'
SOURCE='b7ce8775cf57323ea6746bed1a32e0499cf6177c3e5f898cd9ce916347322355'
def digest(f):
    with f.open('rb') as fp: return hashlib.file_digest(fp,'sha256').hexdigest()
def read(f):
    b=f.read_bytes()
    return b.decode('utf-16' if b.startswith(b'\xff\xfe') else 'utf-8-sig',errors='strict')
def report(n): return read(LOG/n)
def save(f,s):f.write_text(s,encoding='utf8',newline='\n')
def write_json(f,o):save(f,json.dumps(o,indent=2,ensure_ascii=False)+'\n')
def checked_copy(src,dst,sha):
    assert src.is_file() and not dst.exists(),src
    shutil.copy2(src,dst)
    assert digest(dst)==sha==digest(src),src
    print('verified',dst.name)
def preview():
    data={'mode':'preview-only, no photos or video saved','units':'frames and fps','camera':{},'apps':{}}
    for scenario in ['final11b-back','final11b-front','final11b-1080p','final11b-front1080p','menu11b-back','menu11b-front']:
        s=report('preview-'+scenario+'.log')
        result=re.search(r'CTCProbe: result facing=(\d) deadline duration=(\d+)',s)
        record={'facing':'back' if result[1]=='0' else 'front','ms':int(result[2]),
                'size':re.search(r'CTCProbe: selected=(\d+x\d+)',s)[1],
                'phase':'after power menu restart' if scenario.startswith('menu') else 'after TWRP install'}
        for field in ['NV21','Texture']:
            match=re.search(r'CTCProbe: '+field+r' n=(\d+) fps=([\d.]+) k=(\d+) mean=([\d.]+) sd=([\d.]+) range=(\d+\.\.\d+) varied=(\d+)',s)
            record[field]=dict(zip(('frames','fps','samples','mean','sd','range','changed'),(int(match[1]),float(match[2]),int(match[3]),float(match[4]),float(match[5]),match[6],int(match[7]))))
            assert record[field]['fps']>5 and record[field]['changed']>0
        assert record['NV21']['frames']==record['Texture']['frames'] and 'invalid ISP command' not in s
        data['camera'][scenario]=record
    for name,app in [('gcam','Camera Go'),('snap','LineageOS Snap')]:
        s=report('preview-final11b-'+name+'.log')
        n,fps=max((int(n),float(f)) for n,f in re.findall(r'Presented (\d+) fps ([\d.]+) newest \d+ SurfaceView -',s))
        assert n>=120 and fps>=14
        data['apps'][app]={'layer':'SurfaceView','presented':n,'fps':fps}
    return data

def collect(tmp):
    tested=json.loads(read(PKG/'tested.json'))
    phone=json.loads(report('phone-11b-packages.json'))
    rb=json.loads(report('readback-11b-install.json'))
    assert tested['rom']==rb['rom']==phone['rom']['sha256']==ROM
    assert rb['system']==rb['system_in_zip']==tested['system'] and rb['boot']==tested['boot']
    assert rb['data_wipe'] is False and rb['ext4']=={}
    for d in ['Packages','Apps','Recovery','Source','PC','Verification']:(tmp/d).mkdir()
    for key,info in phone.items():
        name=Path(info['file']).name
        src=ROOT/'downloads' if key=='app' else ROOT/'output' if key=='check' else PKG
        dst=tmp/('Apps' if key=='app' else 'Packages')/name
        checked_copy(src/name,dst,info['sha256'])
        with zipfile.ZipFile(dst) as z:
            assert z.testzip() is None
            if key=='rom':
                for image in ('boot','system'):
                    with z.open(image+'.img') as fp:assert hashlib.file_digest(fp,'sha256').hexdigest()==rb[image]
    kept={r.split('  ',1)[1]:r[:64] for r in read(ROOT/'output/SHA256SUMS.txt').splitlines() if '  ' in r}
    for rel,h in kept.items():
        if rel.startswith('PC/') or (rel.startswith('Source/') and rel.endswith('.txt')) or rel.endswith('.tar.md5'):
            out=tmp/'Recovery'/rel if rel.endswith('.tar.md5') else tmp/rel
            checked_copy(ROOT/'output'/rel,out,h)
            if rel.endswith('.tar.md5'):
                with tarfile.open(out) as t:
                    assert t.getnames()==['recovery.img']
                    with t.extractfile('recovery.img') as fp:assert hashlib.file_digest(fp,'sha256').hexdigest()==rb['recovery']
    f=ROOT/'work/r12/source/SM-G5309W-R11.2-source.tar.gz'
    checked_copy(f,tmp/'Source'/f.name,SOURCE)
    v=tmp/'Verification'
    assert 'PASS  Read-only check' in report('twrp-11b-check.log')
    assert 'PASS  System and Boot verified. Data untouched.' in report('phone-11b-install.log')
    assert 'Updater process ended with RC=0' in report('phone-11b-install.log')
    write_json(v/'install.json',{'installed':tested['zip'],'recovery':'CTC Rev11 TWRP 3.7.0_9-0','read_only_check':'PASS','updater_exit':0,'readback_sha256':rb,'phone_files':{Path(t['file']).name:t['sha256'] for t in phone.values()}})
    write_json(v/'preview.json',preview())
    android={}
    for state in ['first','menu','stable']:
        item=json.loads(report('android-11b-'+state+'.json'))
        assert item['review']=={} and item['wifi_validated']=='1' and item['sys.boot_completed']=='1' and item['errors']=='0'
        android[state]={k:item[k] for k in ('utc','ro.ctc.revision','ro.build.version.release','ro.build.version.sdk','uname','arch','shell_uid','selinux','magisk','magisk_su','persist.sys.timezone','auto_time','auto_time_zone','ntp_server','time_cache','wifi_validated','wifi_probes','http','board_camera','shell_secure','sys.boot_completed','kernel_time')}
    assert android['menu']['wifi_probes'].count('ret=204')>=2 and float(android['stable']['kernel_time'])>float(android['menu']['kernel_time'])
    write_json(v/'android.json',android)
    root=report('magisk-31-authorization.log')
    checks=re.findall('CTCRoot +: (exit=.*?)\r?\n',root)
    assert checks==['exit=13 root=false','exit=0 root=true','exit=13 root=false']
    save(v/'root.txt','Magisk v31.1 · Android 11 · ARMv7\n管理器授权验证使用临时无权限测试程序，仅请求读取进程的有效用户 ID。\n'+'\n'.join(k+'  '+s for k,s in zip(['默认拒绝','手动授予测试应用','撤销授权后复查'],checks))+'\n正式包使用相同启动镜像。测试后应用已卸载。\n')
    kernel=report('kernel-11b-reproduced.log')
    assert KERNEL in kernel and 'PASS bit-identical boot image' in report('manager-offline-repro.log')
    assert tested['tests']==37 and 'PASS 37 installer tests' in report('rom-build-ispd-m311.log')
    assert len(re.findall('^PASS [0-9]+ arm ',report('switch-build-ispd-m311.log'),re.M))==8
    save(v/'build.txt',f"""SM-G5309W Rev11 · G5309WKEU1AOI1 · Android 11 · R11.2
完整包安装器在电脑和 ARM 用户态模拟环境共通过 37 项测试，另有一次 TWRP 实刷和独立分区回读。
两个切换启动镜像的小包在 ARM 模拟环境各通过 4 项。未在手机上额外来回刷写。
官方 Magisk v31.1 ARM 组件和本版未集成 Root 的启动镜像，在 ARM 模拟器中重建了完全相同的启动镜像。
启动镜像 SHA-256  {tested['boot']}
使用交付源码、相同的 Linux 绝对路径与 GCC 4.9.x 隔离编译，以下三项均与发布版本逐字节相同。
{kernel}
内核中的部分调试字符串嵌入绝对路径。使用其他路径重编时校验值会不同。细节见源码包 README.md。
""")

def files(d):return sorted((p for p in d.rglob('*') if p.is_file() and p.name!='SHA256SUMS.txt'),key=lambda p:p.as_posix())
def validate(d):
    sums=read(d/'SHA256SUMS.txt').splitlines()
    assert sums==[digest(p)+'  '+p.relative_to(d).as_posix() for p in files(d)]
    assert len(sums)==20
    doc=html.fromstring(read(d/'请先阅读.html'))
    assert len(doc.xpath('//h2'))==5 and len(doc.xpath('//table'))==2
    links=doc.xpath('//a/@href')
    for link in links:
        if link.startswith('https://'):continue
        file=(d/unquote(link)).resolve()
        assert file.is_relative_to(d) and file.is_file(),file
    assert not doc.xpath('//script|//form|//img')
    print(f'PASS {len(links)} links checked for local targets, {len(sums)} files rehashed, total {sum(p.stat().st_size for p in files(d))} bytes')
    print('SHA256SUMS.txt',digest(d/'SHA256SUMS.txt'))

def finish(tmp):
    assert tmp.parent==ROOT/'work/r12' and tmp.name.startswith('verified-')
    assert not DST.exists()
    template=read(Path(__file__).with_name('manual.html'))
    guide=read(Path(__file__).with_name('guide.md'))
    body=MarkdownIt('commonmark',{'html':False}).enable('table').render(guide)
    save(tmp/'请先阅读.md',guide)
    save(tmp/'请先阅读.html',template.replace('<!-- GUIDE -->',body))
    save(tmp/'SHA256SUMS.txt',''.join(digest(p)+'  '+p.relative_to(tmp).as_posix()+'\n' for p in files(tmp)))
    validate(tmp)
    tmp.rename(DST)
    validate(DST)
    save(LOG/'release-11b.sha256',digest(DST/'SHA256SUMS.txt')+'  SM-G5309W-R11.2/SHA256SUMS.txt\n')
if __name__=='__main__':
    if not __debug__: raise RuntimeError('run without -O')
    if sys.argv[1:]==['check']: validate(DST)
    elif sys.argv[1:]==['finish']: finish(Path(read(LOG/'r112-srcpath')))
    else:
        if DST.exists():raise FileExistsError(DST)
        temp=Path(tempfile.mkdtemp(prefix='verified-',dir=ROOT/'work/r12'))
        collect(temp)
        finish(temp)

