"""Counter deltas between matched workload boundaries, both VM profiles.
No reliance on x86 emulation wall times to claim phone performance.
"""
from vendor_lab.proof import check,read
from legacy_lab.checks import text,switch_stats
import re
COUNTERS=('pgmajfault','pswpin','pswpout')
MEM=('MemTotal','MemFree','Cached','AnonPages','SwapTotal','SwapFree')
def samples(directory):
    raw=text(directory/'memory.txt')
    rows={}
    for frame in raw.split('sample=')[1:]:
        key,rest=frame.split('\n',1)
        check(key not in rows,'重复采样 '+key)
        fields=dict(re.findall(r'(?m)^(\w+):? +([0-9]+)(?: kB)?$',rest))
        row={n:int(fields[n]) for n in MEM+COUNTERS}
        check(row['MemTotal']>row['MemFree'] and row['SwapTotal']==393212 and row['SwapFree']<=row['SwapTotal'],'内存状态')
        if rows:
            prev=next(reversed(rows.values()))
            check(all(row[n]>=prev[n] for n in COUNTERS),'计数回退')
        rows[key]=row
    return rows
def after(rows,start='installed',end='end'):
    a,b=rows[start],rows[end]
    return {n:b[n]-a[n] for n in COUNTERS}
def summarize(folder,kind):
    counts=read(folder/'processes.json')
    summary=dict(kernel_cached=len(counts['kernel']),framework_cached=len(counts['framework']),
                 unique=counts['cache_unique'],process_starts=counts['app_starts'])
    if kind in ('media','switch'):
        m=samples(folder)
        check(list(m)[:3]==['boot','ready','installed'] and list(m)[-1]=='end','负载区间')
        summary.update(boot_to_end={k:m['end'][k] for k in COUNTERS},after_install=after(m),
            end_free_kib=m['end']['MemFree'],end_swap_used_kib=m['end']['SwapTotal']-m['end']['SwapFree'])
        sequence=['boot','ready','installed']
        if kind=='switch':
            s=switch_stats(folder)
            for wave in ['first','arm64-v8a','armeabi-v7a']:
                if wave!='first':sequence.append(wave)
                sequence.extend(wave+'-'+x['app'] for x in s['rows'] if x['wave']==wave)
            summary['retained']=s['kept']
            summary['checks']=s['checks']
            summary['waves']={}
            for wave in ['arm64-v8a','armeabi-v7a']:
                items=[x for x in s['rows'] if x['wave']==wave]
                summary['waves'][wave]=dict(reused=[x['app'] for x in items if x['kept']],
                      relaunched=[x['app'] for x in items if not x['kept']],visits=after(m,wave,wave+'-image64'))
        else:sequence.extend(['arm64-v8a','armeabi-v7a'])
        check(list(m)==sequence+['end'],'采样顺序')
    return summary
def summary(e):
    return {name:summarize(e/'Boot'/name,t['kind']) for name,t in read(e/'runs.json').items()}
