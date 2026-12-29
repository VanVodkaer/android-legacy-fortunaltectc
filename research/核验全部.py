#!/usr/bin/env python3
"""Offline integrity verifier. No ADB, network, VMs, installers or external programs."""
from pathlib import Path,PurePosixPath
from urllib.parse import urlsplit,unquote
from html.parser import HTMLParser
from statistics import median
from datetime import datetime
import hashlib,re,json,os,sys,argparse,stat
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
LAB='SM-G5309W-Lab'
HW='SM-G5309W-R11.4-Lite-HW1'
REC='SM-G5309W-TWRP-FB1'
C3='SM-G5309W-12L-C3-Lab'
def check(v,why):
    if not v:raise ValueError(why)
def read(p):return json.loads(p.read_bytes())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def plain(p):
    return not p.is_symlink() and not (getattr(p.lstat(),'st_file_attributes',0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
def name(s):
    check(isinstance(s,str) and s and not set(s)&set('\\:\r\n\0') and not set(s.split('/'))&{'','.','..'} and
          not s.startswith('/') and PurePosixPath(s).as_posix()==s and all(t.rstrip(' .')==t for t in s.split('/')),s)
def safe(home,s):
    name(s)
    p=home
    for k in s.split('/'):
        p=p/k
        check(p.exists() and plain(p),s)
    check(p.resolve().is_relative_to(home.resolve()),s)
    return p
def entries(p):
    rows={}
    for line in p.read_text(encoding='utf-8-sig').splitlines():
        h,s=line.split('  ',1)
        name(s)
        check(re.fullmatch('[0-9a-f]{64}',h) and s.casefold() not in rows,s)
        rows[s.casefold()]=(s,h)
    check(len(rows)>0,p)
    return dict(rows.values())
class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=set();self.links=[]
    def handle_starttag(self,tag,attrs):
        row=dict(attrs)
        if row.get('id'):
            check(row['id'] not in self.ids,'重复锚点')
            self.ids.add(row['id'])
        check(tag not in ('script','object','iframe','embed','form','base'),'页面中出现活动内容 '+tag)
        for k in ('href','src'):
            if row.get(k):self.links.append((tag,row[k]))
def links(home,known):
    parser=Links()
    parser.feed((home/'请先阅读.html').read_text(encoding='utf8'))
    count=0
    for tag,item in parser.links:
        u=urlsplit(item)
        if u.scheme:
            check(u.scheme=='https' and tag=='a','外部资源 '+item)
            continue
        check(not u.netloc and not u.query and not u.path.startswith(('/','\\')),'链接 '+item)
        if not u.path:
            check(u.fragment in parser.ids,item)
            continue
        p=(home/unquote(u.path)).resolve()
        check(p.is_relative_to(home.parent) and p.is_file() and p in known,'未归档链接 '+item)
        count+=1
    return count
def measurements(root,home,index):
    runs=read(root/HW/'Verification/playback.json')['tests']
    for rw,exp in [('OMX.qcom.video.decoder.avc',730),('OMX.google.h264.decoder',11150)]:
        a=[r for r in runs if r['paced'] and r['decoder']==rw]
        check(len(a)==3 and median(r['cpu_ms'] for r in a)==exp and
              all(r['frames']==r['pts']==r['exact']==r['marks']==240 and r['late_33ms']==0 for r in a),rw)
    reports=[]
    for item in index['samples']:
        a=read(safe(home,item))
        check(a['platform']['model']=='SM-G5309W' and a['platform']['release']=='11' and
              a['platform']['kernel_arch']=='armv7l' and a['platform']['zygote']=='zygote32','设备记录')
        for n,v in [('binder',39),('hal',21),('profile',15)]:check(len(a[n])==v and all(t is True for t in a[n].values()),item+' '+n)
        check(a['cameras_idle'] and a['screen_asleep'] and a['probe_absent'],item)
        reports.append(a)
    check(reports,'缺少记录')
    for idx,(a,b) in enumerate(zip(reports,reports[1:]),1):
        wall=(datetime.fromisoformat(b['time'])-datetime.fromisoformat(a['time'])).total_seconds()
        sessions={'Status/phone-idle13.json':('12','2026-12-27T14:31:44+08:00',95,52619),
                  'Status/phone-idle15.json':('14','2026-12-27T15:56:43+08:00',85,1854),
                  'Status/phone-idle16.json':('15','2026-12-27T17:44:38+08:00',61,85),
                  'Status/phone-idle18.json':('17','2026-12-27T18:44:08+08:00',70,647)}
        if index['samples'][idx] in sessions:
            prev,stamp,elapsed,prior=sessions[index['samples'][idx]]
            check(index['samples'][idx-1]=='Status/phone-idle'+prev+'.json' and
                  b['time']==stamp and 0<b['uptime_seconds']==elapsed<wall and
                  a['uptime_seconds']==prior, '试机回退时间')
            continue
        check(wall>0 and abs((b['uptime_seconds']-a['uptime_seconds'])-wall)<12,'运行时间不同步')
    return reports[-1]
def scan(quick=False):
    check(HERE.name==LAB and plain(HERE),'入口位置')
    files=entries(HERE/'SHA256SUMS.txt')
    check({'请先阅读.html','Status/index.json','核验全部.py','核验全部.cmd'}<=files.keys(),'入口清单不全')
    known={HERE/'SHA256SUMS.txt'}
    for s,v in files.items():
        p=safe(HERE,s)
        check(s.count('/')==0 or s.startswith('Status/'),'入口路径')
        check(p.is_file() and sha(p)==v,s)
        known.add(p)
    data=read(HERE/'Status/index.json')
    check(data['version']==1 and set(data['samples'])<=set(files) and
          {'Status/phone-idle16.json','Status/phone-idle18.json'}<=set(data['samples']) and
          {HW,REC,C3,LAB+'/Native64-12L',LAB+'/Native64-Mix',LAB+'/Android12L-Isolated',LAB+'/HW1-Rebuild',LAB+'/ARM64-Startup',LAB+'/Boot64-R11',LAB+'/Boot64-R11b'}<=data['groups'].keys(),'目录索引')
    count=0;size=0
    for group,meta in data['groups'].items():
        check((group.startswith(LAB+'/') and group.count('/')==1) or group in (HW,REC,C3),group)
        folder=safe(ROOT,group)
        sums=safe(folder,'SHA256SUMS.txt')
        check(sha(sums)==meta['sha256'],'清单已变更 '+group)
        rows=entries(sums);total=0
        check(len(rows)==meta['count'],group)
        known.add(sums)
        for s,v in rows.items():
            f=safe(folder,s)
            check(f.is_file() and f not in known,f)
            total+=f.stat().st_size
            if not quick:check(sha(f)==v,'内容不匹配 '+group+'/'+s)
            known.add(f)
        check(total==meta['bytes'],'总大小不符 '+group)
        print('通过',folder.name,len(rows),'个文件',flush=True)
        count+=len(rows);size+=total
    last=measurements(ROOT,HERE,data)
    current=read(safe(ROOT,C3+'/Verification/device.json'))
    phone=read(safe(HERE,'Display12L-Rev11/Evidence/acceptance.json'))
    installed=read(safe(HERE,'Display12L-Rev11/Evidence/install43.json'))
    package=read(safe(ROOT,C3+'/Verification/full.json'))
    check(current==phone and current['channel']=='12L-C4.3' and current['package']==package['sha256']==installed['archive'],'本机验收与当前发布包')
    check(package['system']==current['system']==installed['system'] and installed['permanent'] and not installed['trial_timer'],'常驻系统分区')
    check(installed['updates'][-1]['full_partition_readback'] and installed['updates'][-1]['kept_app_data'],'升级与回读')
    check(current['wifi']['reconnect'] and current['launcher']['hidden'] and current['pinyin_ok'] and len(current['wifi']['tests'])==4 and all(x['validated'] and x['codes']==[204]*4+[200]*2 for x in current['wifi']['tests']),'网络与中文输入')
    check(current['boot']['ordinary']['new_session'] and current['binder']==39 and current['hardware']==21,'12L 实机结果')
    n=links(HERE,known)+links(ROOT/C3,known)
    print(('快速检查完成，仅核对入口、清单、路径和各组总大小。' if quick else '完整 SHA-256 校验通过。'),
          len(data['groups']),'组，',count,'个归档文件，',round(size/1024**3,2),'GiB，',n,'个本地链接。')
    print('12L C4.3 完成重启',current['boot']['ordinary']['completed'],'，Android 11 末次基线采样',last['time'])
    print('以上结果来自电脑上的归档，本次核对未连接手机。')
if __name__=='__main__':
    parser=argparse.ArgumentParser(description='核对 SM-G5309W 本地归档，仅需 Python 3.11 及以上版本。')
    parser.add_argument('--quick',action='store_true',help='跳过各发布包内逐文件 SHA-256，保留清单和入口检查')
    args=parser.parse_args()
    try:scan(quick=args.quick)
    except (OSError,ValueError,KeyError,TypeError,UnicodeError) as e:
        print('未通过，请检查',e)
        raise SystemExit(1)

