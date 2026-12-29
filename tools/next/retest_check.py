"""只检查电脑上的检测记录，无需连接手机。"""
import json, re, hashlib, math
from pathlib import Path
here=Path(__file__).resolve().parent
def require(valid,detail):
    if not valid:raise ValueError(detail)
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def read(name):
    return json.loads((here/name).read_text(encoding='utf-8'))
def evidence():
    files={}
    for line in (here/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines():
        key,name=line.split('  ',1)
        path=here/name
        require(re.fullmatch('[0-9a-f]{64}',key) and name not in files and path.resolve().is_relative_to(here)
                and not path.is_symlink() and path.is_file() and digest(path)==key,name)
        files[name]=key
    require({'rear02.json','lit.json','scan.json','现场确认.json','实机复测.html','Meter.apk','Radio.apk','check.py'}<=set(files),'缺少文件')
    baseline=read('rear02.json')
    lit=read('lit.json')
    scan=read('scan.json')
    manual=read('现场确认.json')
    require(files['Meter.apk']==baseline['app']==lit['app'] and files['Radio.apk']==scan['app'],'程序不匹配')
    require(all(r['removed'] is True for r in (baseline,lit,scan)) and scan['enabled'] and scan['unchanged_boot'],'未完成清理')
    def phases(rows,pose):
        require(len(rows)==13 and rows[0]=='begin' and rows[1].startswith('config facing=back width=640 height=480 flash=off ')
            and rows[-1]=='end status=done pose='+pose+' released=1','采样区间')
        series=[]
        for i,(k,ev) in enumerate(zip(['auto','plus','minus','negative','restored'],[0,1,-1,0,0])):
            require(rows[2+i*2]=='applied='+k+f' ev={ev:.3f}','曝光模式')
            cells=dict(t.split('=',1) for t in rows[3+i*2].split())
            require(cells.pop('phase')==k,'顺序')
            a,b=map(int,cells.pop('varied').split('/'))
            nums={k:float(x) for k,x in cells.items()}
            require(all(math.isfinite(x) for x in nums.values()) and 0<nums['fps']<120 and
                nums['samples']==nums['frames']==nums['texture']==(48 if i==0 else 36)
                and 0<a<=b==nums['frames']-1 and 0<=nums['lo']<=nums['y']<=nums['hi']<=255,'统计值')
            series.append(nums)
        return series
    old=phases(baseline['metrics'],'screen-up')
    new=phases(lit['metrics'],'tilted')
    require(old[0]['dark_pct']==100 and new[0]['dark_pct']<1 and new[0]['sd']>40 and
        new[2]['y']<new[0]['y']<new[1]['y'] and abs(new[0]['y']-new[4]['y'])<3,'明暗与曝光')
    require(manual['app']=='org.lineageos.snap' and all(manual[k] is True for k in
        ('preview','moving','focus','cameras_released','both_probes_removed')),'现场确认')
    a,b=scan['discovery'],scan['ble']
    require(a['started'] and a['ended'] and b['error']==0,'扫描状态')
    require(all(0<=x['named']<=x['devices']<=x['reports'] for x in (a,b)) and
            a['devices']>=max(a['classic_or_dual'],a['audio_video']) and
            [a[k] for k in ('reports','devices','named','classic_or_dual','audio_video')]==[9,8,2,2,0] and
            [b[k] for k in ('reports','devices','named')]==[40,14,0],'扫描计数')
    print('已核对',len(files),'个文件。两次后摄各 192 帧，亮处自动曝光为',new[0]['y'])
    print('系统取景、移动、对焦经现场确认。设备发现',a['devices'],'台，低功耗扫描',b['devices'],'台，可能重复。')
    print('本次只检查本地记录，不访问手机。未验证具体耳机型号、音频输出或配对。')
if __name__=='__main__':evidence()
