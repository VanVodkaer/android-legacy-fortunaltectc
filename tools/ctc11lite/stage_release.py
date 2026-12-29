"""Offline, privacy-minimised 11.4 release. Keep earlier releases unmodified."""
from pathlib import Path
import hashlib,sys,json,shutil,re,os,html,zipfile
from markdown_it import MarkdownIt
from lxml import html as lhtml
from urllib.parse import urlparse,unquote
from verify_copy import verify,require
here=Path(__file__).resolve().parent
root=here.parents[1]
src=root/'work/r114';old=root/'SM-G5309W-R11.2'
label='SM-G5309W-R11.4-Lite'
base=src/'release'/label;dest=root/label
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(folder,data):
    folder.parent.mkdir(exist_ok=True,parents=True)
    folder.write_text(data,encoding='utf-8',newline='\n')
def copy(a,n):
    b=base/n; b.parent.mkdir(parents=True,exist_ok=True)
    require(a.is_file() and not a.is_symlink() and not b.is_symlink(),str(a))
    if not b.exists() or sha(a)!=sha(b):shutil.copyfile(a,b)
    require(sha(a)==sha(b),b.name)
def report(n,obj):
    s=json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+'\n'
    require(not re.search(r'(?i)(/home/|/mnt/|users[\\/]|ssid|password|serialno|(?:serial(?:no)?[=: ]+[a-z0-9_-]{6,})|/data/app/|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f-]{21,})',s),'personal data filter '+n)
    save(base/'Verification'/(n+'.json'),s)
def html_page(notes):
    lines=notes.splitlines()
    body=MarkdownIt('commonmark',{'html':False}).enable('table').render('\n'.join(lines[1:]))
    doc=lhtml.fragment_fromstring(body,create_parent='article')
    topics=['input','changes','verification','files','scope']
    heads=doc.xpath('.//h2')
    require(len(heads)==len(topics),'navigation')
    links=[]
    for t,h in zip(topics,heads):
        h.attrib['id']=t; links.append('<a href="#'+t+'">'+html.escape(h.text_content())+'</a>')
    for el in doc.xpath('.//a'):
        link=urlparse(el.get('href'))
        if link.scheme:
            require(link.scheme=='https','link')
            el.set('rel','noopener noreferrer')
        else:
            p=base/unquote(link.path)
            require(p.resolve().is_relative_to(base.resolve()) and (p.name=='SHA256SUMS.txt' or p.is_file()),str(p))
    for table in doc.xpath('.//table'):
        table.attrib['aria-label']=table.getprevious().text_content()[:24]
    body=lhtml.tostring(doc,encoding='unicode',method='html')
    return '''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><title>三星 SM-G5309W · 轻量中文版</title>
<style>
*{box-sizing:border-box}body{margin:0;font:16px/1.78 'Segoe UI','Microsoft YaHei',sans-serif;color:#203135;background:#f1f4f2}
header{color:white;background:#113836;border-bottom:5px solid #c3dd92}main,header>div,nav{max-width:940px;margin:auto;padding:0 clamp(18px,5vw,48px)}
header>div{padding-top:35px;padding-bottom:36px}header p{margin:0;color:#c3dd92;font-weight:600;font-size:.9rem;letter-spacing:.1em}
h1{font-size:clamp(28px,4vw,46px);line-height:1.27;margin:14px 0}header span{font-size:1rem;color:#d5e6df}
a{color:#066e65;text-underline-offset:.22em;overflow-wrap:anywhere}a:focus,a:hover{color:#874707}
nav{display:flex;gap:7px 24px;flex-wrap:wrap;margin-top:20px;margin-bottom:20px;font-size:.94rem}nav a{font-weight:600}
main{background:white;border:1px solid #d6e1dd;padding-top:20px;padding-bottom:38px;margin-bottom:50px;border-radius:10px}
h2{font-size:1.42rem;margin:36px 0 16px;border-top:1px solid #d5e3de;padding-top:24px;line-height:1.3;scroll-margin:16px}
table{width:100%;border-spacing:0;border-collapse:collapse;table-layout:fixed}
td,th{padding:12px 14px;text-align:left;vertical-align:top;border-bottom:1px solid #dce4e1;overflow-wrap:anywhere}
th{background:#e6efeb}td:first-child,th:first-child{width:20%;font-weight:600}li{margin:.65em 0}
blockquote{border-left:4px solid #b77736;background:#fff6e9;padding:10px 16px;margin:18px 0}blockquote p{margin:0}
code{border-radius:4px;font:.91em/1.45 Consolas,monospace;padding:2px 5px;overflow-wrap:anywhere;background:#edf3f1}
@media(max-width:530px){td,th{padding:9px 6px}td:first-child,th:first-child{width:24%}ul{padding-left:1.3em}}
@media print{body{background:white;color:black;font-size:11pt}header,header *{background:white!important;color:black!important}main{border:0}nav{display:none}tr,h2,li{break-inside:avoid}h2{break-after:avoid}}
</style></head><body><header><div><p>SM-G5309W　 /　REV 11　 /　电信版</p><h1>Android 11 轻量中文版</h1><span>R11.4 Lite　 ·　LineageOS 18.1　 ·　小企鹅输入法　 ·　Magisk 31.1</span></div></header><nav>'''+''.join(links)+'</nav><main>'+body+'</main></body></html>\n'
def build():
    require(not dest.exists() and not base.is_symlink(),'published or linked')
    base.mkdir(parents=True,exist_ok=True)
    archive=read(src/'tested.json')
    install=read(src/'installed.json')
    install.pop('id')
    runtime=read(src/'observed-start114.json')
    install['normal_boot_seconds']=runtime['events'][-1][1]
    install['readback']='system complete, boot and recovery image lengths'
    install['updater_result']='RC=0'
    install['probe']=read(src/'probe.json')['result']
    checks=read(src/'checks-ime01.json')
    app=read(src/'ime-ondevice01.json')
    preview=read(src/'preview-final01.json')
    usb=read(src/'relay-usb01.json')
    android=read(root/'logs/android-lite-ime01.json')
    require(app['committed'] and app['removed'] and checks['id']==app['id']==preview['id']==runtime['complete']['id'] and
      preview['removed'] and all(checks['system_removed'].values()) and all(checks['system_required'].values()) and
      checks['default_snap'] and checks['camera_count']=='2' and not set(checks['review'])-{'http','NTP','probes'},'phone checks')
    require(len(preview['results'])==4 and all(x['closed'] and x['ended'] for x in preview['results']),'camera')
    require(len(usb['http'])==4 and all(x=='204 0 0' for x in usb['http'].values()) and usb['removed'],'USB probes')
    require('PASS  System and Boot verified. Data untouched.' in (src/'install.log').read_text(encoding='utf8'),'TWRP')
    report('tested',archive);report('installation',install)
    report('system',read(src/'system.json'))
    report('keyboard',{**{k:v for k,v in app.items() if k not in ('id','initial','system')},
        'active_code':'user update, same signed APK as preinstalled system app','test':'nihao and space, touch keyboard'})
    report('preview',{'utc':preview['utc'],'results':preview['results'],'probe_removed':preview['removed']})
    report('device',{**{k:v for k,v in checks.items() if k not in ('id','review','free_kib','data_kib','label')},
         **{k:android[k] for k in ('magisk','magisk_su','shell_uid','selinux','ro.ctc.revision','ro.build.version.sdk','persist.sys.timezone','ntp_server','shell_secure','errors')},
         'unverified':['direct Wi-Fi on R11.4','NTP on R11.4','Bluetooth pairing','cold boot mode','rear camera daylight quality'],
         'usb_probe':usb})
    lines=[s for s in (src/'ime_package-01.log').read_text(encoding='utf-8').splitlines() if re.match(r'^PASS \d\d (arm|host) ',s)]
    require(len(lines)==38,'38 installer checks')
    save(base/'Verification/updater-tests.txt','\n'.join(lines)+'\n')
    copy(src/archive['zip'],'Packages/'+archive['zip'])
    for n in ('SM-G5309W-R11-01-CHECK-ONLY.zip','SM-G5309W-R11.2-BOOT-ONLY-Magisk311.zip','SM-G5309W-R11.2-BOOT-ONLY-NoRoot.zip'):
        copy(old/'Packages'/n,'Packages/'+n)
    for n in ('Apps/Magisk-v31.1.apk','PC/USB正常重启.cmd','PC/Samsung_USB_Driver.exe'):copy(old/n,n)
    for f in (old/'Source').iterdir():
        if f.is_file() and (f.suffix=='.txt' or f.name=='SM-G5309W-R11.2-source.tar.gz'):copy(f,'Source/'+f.name)
    require(sha(base/'Source/SM-G5309W-R11.2-source.tar.gz')=='b7ce8775cf57323ea6746bed1a32e0499cf6177c3e5f898cd9ce916347322355','kernel sources')
    for s in ('bootimage.py','raw_ext4.py','unpack_system.py','test_installer.py','pack_rom.py','update.c','build-updater.sh','ctc11b/package11.py'):
        copy(root/'tools'/s,'Source/tools/'+s)
    for s in ('slim11.py','package_lite.py','ime11.py','ime_package.py','fcitx.py'):
        copy(here/s,'Source/tools/ctc11lite/'+s)
    for s in ('update.c','payload.h'):copy(src/'updater'/s,'Source/updater/'+s)
    for s in ('mbedtls.tar.gz','zlib.tar.gz'):copy(root/'downloads'/s,'Source/downloads/'+s)
    for s in ('verified-metadata.json','org.fcitx.fcitx5.android_111.apk','org.fcitx.fcitx5.android_111_src.tar.gz'):
        copy(root/'work/fcitx'/s,'Source/Fcitx5/'+s)
    copy(here/'verify_copy.py','verify.py')
    copy(here/'release_source.md','Source/制作说明.md')
    copy(here/'replay_lite.py','Source/replay_lite.py')
    notes=(here/'guide114.md').read_text(encoding='utf8')
    save(base/'请先阅读.md',notes)
    save(base/'请先阅读.html',html_page(notes))
    files=sorted(p for p in base.rglob('*') if p.is_file() and p.name!='SHA256SUMS.txt')
    require(all(not p.is_symlink() and p.suffix not in ('.p12','.log','.pyc','.key','.pem','.pass') for p in files),'unexpected source')
    save(base/'SHA256SUMS.txt',''.join(sha(p)+'  '+p.relative_to(base).as_posix()+'\n' for p in files))
    verify(base)
if __name__=='__main__':
    if sys.argv[1:]==['stage']:build()
    elif sys.argv[1:]==['publish']:
        require(not dest.exists(),'already published');verify(base);base.rename(dest);verify(dest)
    else:raise SystemExit('stage or publish')

