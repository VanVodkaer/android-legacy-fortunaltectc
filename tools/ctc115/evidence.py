"""Remove machine identifiers and keep measurements from the bench test."""
from pathlib import Path
import hashlib,json,re,statistics,shutil,sys
here=Path(__file__).resolve().parent
root=here.parents[1];w=root/'work';loc=w/'r115';out=loc/'publish';v=out/'Verification'
def check(c,n):
    if not c:raise ValueError(n)
def rd(f):return json.loads(f.read_bytes())
def save(f,d):
    s=json.dumps(d,ensure_ascii=False,indent=2,sort_keys=True)+'\n'
    check(not re.search(r'(?i)[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|SSID|android_id|/data/app/|/home/|/Users/',s),'local information')
    (v/f).write_text(s,encoding='utf8')
def select(obj,keys):return {k:obj[k] for k in keys.split()}
def probe(ver,n):
    r=rd(w/f'interface/v{ver:02}/run{n:02}.json')
    check(r['completed'] and r['removed'] and r['same_boot'],'cleanup')
    return r
def collect():
    p=rd(w/'r114/checks-hw1-01.json')
    a=rd(root/'logs/android-lite-hw1-01.json')
    ver=rd(loc/'verified-1.json');ret=rd(loc/'returned-1.json')
    prev=rd(w/'r114/preview-hw1-01.json')
    check(p['id']==prev['id']==ret['id'] and prev['removed'] and not p['review'] and not a['review'],'device')
    check(all(z['closed'] and z['ended'] for z in prev['results']),'camera release')
    check(all(x.startswith('204 ') for x in a['http'].values()),'network')
    o={'android':select(a,'wifi_validated clock_upper_error ro.ctc.revision ro.ctc.board ro.build.version.release ro.build.version.sdk ro.product.cpu.abi persist.sys.timezone sys.boot_completed captive_portal_http_url captive_portal_https_url captive_portal_fallback_url captive_portal_other_fallback_urls auto_time auto_time_zone ntp_server http'),
        'components':select(p,'app_count camera_count crashes density display_errors fb free_kib graphics panel resolution sensor_count system_removed system_required default_snap'),
        'preview':prev['results'],'readback':select(ver,'boot fb1 rollback'),'preflight':select(rd(loc/'dry-1.json'),'fb1 from_boot passed system'),
        'adb_seconds_to_boot':ret['events'][-1][0],'real_hardware':'SM-G5309W CTC Rev11 AOI1',
        'camera_note':'只记录预览帧统计。后摄暗场，尚不能确认正常光照效果。'}
    save('phone.json',o)
    r={};runs=[]
    for k,q in [('before',[1,2,3,4]),('after',[5,6,7,8,9,10])]:
        r[k]=[]
        for j in q:
            e=probe(5,j)
            r[k].append(select(e,'mode results removed same_boot sha256'))
    save('interfaces.json',r)
    for j in range(1,9):
        x=probe(6,j)
        row=next(l for l in x['results'] if l.startswith('PLAY '))
        d=dict(re.findall(r'(\w+)=([^ ]+)',row))
        for k,z in list(d.items()):
            if z.isdigit():d[k]=int(z)
            elif z in ('true','false'):d[k]=z=='true'
        check(all(d[k]==240 for k in ('frames','marks','pts','exact','distinct')),'output')
        d['run']=j;d['cpu_ms']=x['codec_cpu_ms']['media.codec'];d['swcodec_cpu_ms']=x['codec_cpu_ms']['media.swcodec']
        d['battery_dC']=[x[n]['temp'] for n in ['before','after']]
        d['apk']=x['sha256']
        runs.append(d)
    save('playback.json',{'tests':runs,'stream':'1280x720 30 fps 8 seconds AVC High 3.1 B-frames, synthetic noise and colour markers','frames_per_test':240,
        'measurement':'The media.codec CPU time uses utime + stime at 100 ticks/s around the instrumentation. The app CPU is measured independently during playback. Neither figure measures battery drain.',
        'asset_sha256':'5d1dcecba4050f99cb5b9658c1fe563fa8f4d7ba98239a737925ae5c5d63dd7e'})
    test=out/'Source/HW1/test';test.mkdir(exist_ok=True)
    for f in (here.parent/'next/phone_probe').glob('*'):
        if f.suffix in ('.java','.xml'):shutil.copyfile(f,test/f.name)
    shutil.copyfile(here/'film.py',test/'film.py')
    shutil.copyfile(here/'verify.py',out/'verify.py')
    shutil.copyfile(loc/'vidc-priority.json',v/'control.json')
    for a,b in [('before','pre'),('after1','post')]:
        lines=(loc/('omx-'+a+'.log')).read_text(encoding='utf-8-sig').splitlines()
        lines=[l for l in lines if 'OMX-VDEC-1080P' in l or 'OMX.qcom.video.decoder.avc' in l]
        (v/('avc-'+b+'.txt')).write_text('\n'.join(lines[-6:])+'\n',encoding='utf8')
    print('Recorded',len(runs),'playback measurements and',len(prev['results']),'camera streams')
if __name__=='__main__':collect()
