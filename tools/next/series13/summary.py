"""Build a shareable report using virtual-only, aggregate counters, never raw logcat."""
from metrics import row
from policy import work,sha,ok
from pathlib import Path
import re,json,datetime as dt,sys
def elapsed(t,u):
    delta=dt.datetime.strptime(u,'%H:%M:%S.%f')-dt.datetime.strptime(t,'%H:%M:%S.%f')
    return round(delta.total_seconds()%86400,3)
def details(n):
    result=row(n)
    p=work/('trial'+n)
    launch=json.loads((p/'launch.json').read_bytes())
    result.update(host_tb_mib=launch.get('tb_mib',0),media_cache=(p/'media-cache.txt').is_file())
    files=[p/('logcat'+ext+'.txt') for ext in ('.3','.2','.1','')]+[p/'ui-events.txt']
    data='\n'.join(f.read_text(errors='replace').replace('\0','') for f in files if f.exists())
    def stamp(what):
        times=sorted(set(re.findall(r'^\d\d-\d\d (\d\d:\d\d:\d\d\.\d+) +\d+ +\d+ [A-Z] '+what,data,re.M)))
        return times[0] if times else None
    a=stamp('StorageUserConnection: Bound to the ExternalStorageService for user 0')
    b=stamp('StorageUserConnection: Service: .*?providers.media.module')
    result['media_attach_s']=elapsed(a,b) if a and b else None
    result['timeout_observed']=bool(re.search('StorageManagerService: Caused by: java.util.concurrent.TimeoutException',data))
    result['dexopt_events']=len(set(re.findall(r'^(\d\d-\d\d \d\d:\d\d:\d\d\.\d+).*?Running dexopt ',data,re.M)))
    result['code_cache_flushes']={}
    for f in sorted(p.glob('tcg-*.txt')):
        text=f.read_text()
        q=re.search(r'TB flush count\s+(\d+)',text)
        if q:result['code_cache_flushes'][f.stem.split('-')[-1]]=int(q[1])
    ok(all(re.fullmatch(r'CTC_(?:PROBE_OK|DRAW_OK|INTERFACE) [a-zA-Z0-9 ._=-]+',v) for v in result['runtime_probes']),'probe schema')
    return result
def make(dest):
    ok(not dest.exists() and dest.resolve()==dest and dest.parent==work,'destination')
    records={n:details(n) for n in map(str,range(19,31))}
    a=records['27']
    ok(len(a['runtime_probes'])==15 and all('ok=true' in s for s in a['runtime_probes'] if s.startswith('CTC_INTERFACE')),'interfaces')
    ok(set(re.findall(r'CTC_PROBE_OK bits=(32|64) native=\1 sum=2096128 sdk=33','\n'.join(a['runtime_probes'])))=={'32','64'},'both ABIs')
    ok(all(records[n]['storage']['mounted'] and not records[n]['anr'] and not records[n]['exceptions'] for n in ('27','28','29','30')),'selected system')
    ok(records['29']['host_tb_mib']==768 and records['30']['host_tb_mib']==1536,'host settings')
    widths={544}
    for k in ['27','28','29','30']:
        d=records[k]
        ok(all(d[j]==a[j] for j in ('system','image','kernel','ramdisk')),'candidate changed')
        print(k,d['media_attach_s'],d['timeout_observed'],d['dexopt_events'],d['storage']['mount_errors'])
    with dest.open('x') as f:json.dump(records,f,indent=2,sort_keys=True)
if __name__=='__main__':make(work/sys.argv[1])

