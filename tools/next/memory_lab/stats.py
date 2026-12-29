"""Recompute each point from an archived output of the virtual Android test, using standard libraries."""
from pathlib import Path
import sys,hashlib,math,json,re
def check(v,msg):
    if not v:raise ValueError(msg)
def sha(f):
    with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def read(f):return json.loads(f.read_bytes())
def parse_mem(source):
    text=source.read_text(encoding='utf8')
    points={}
    for tag,sample in re.findall(r'^sample=(\S+)\n(.*?)^end$',text,re.M|re.S):
        check(tag not in points,'duplicate '+tag)
        values={k:int(v) for k,v in re.findall(r'^([A-Za-z_()0-9]+):?\s+(\d+)(?: kB)?$',sample,re.M)}
        moment=float(sample.split()[0])
        check(math.isfinite(moment) and 0<moment<10000,'time')
        for k in ['MemFree','MemTotal','MemAvailable','SwapCached','SwapTotal','SwapFree','Cached','pswpin','pswpout',
                  'pgmajfault','pgscan_direct','pgscan_kswapd','oom_kill','workingset_refault_file']:
            check(k in values,(tag,k))
        check(900000<values['MemTotal']<=1048576 and values['MemFree']<=values['MemAvailable']<=values['MemTotal'],'RAM')
        check(0<=values['SwapFree']<=values['SwapTotal']<524288 and values['oom_kill']==0,'swap or OOM')
        values.update(second=moment,occupied=values['SwapTotal']-values['SwapFree'])
        points[tag]=values
    check(list(points)==['boot','ready','installed','arm64-v8a','armeabi-v7a','end'],'checkpoints')
    seq=list(points.values())
    for a,b in zip(seq,seq[1:]):
        for k in ('second','pswpin','pswpout','pgscan_direct','pgscan_kswapd','pgmajfault','workingset_refault_file'):
            check(b[k]>=a[k],k)
        check(a['MemTotal']==b['MemTotal'] and a['SwapTotal']==b['SwapTotal'],'memory consistency')
    z=re.search(r'ZRAM:\s*([\d,]+)K physical used for\s*([\d,]+)K in swap \(\s*([\d,]+)K total swap\)',text)
    physical=None
    if z:
        consumed,stored,total=[int(t.replace(',','')) for t in z.groups()]
        check(0<consumed<1048576 and 0<stored<=total and total==seq[-1]['SwapTotal'],'ZRAM report')
        physical=dict(used_kib=consumed,logical_kib=stored,capacity_kib=total,difference_kib=stored-consumed)
    final=seq[-1]
    return dict(points=points,capacity_kib=final['SwapTotal'],pool=physical,
        total_kib=final['MemTotal'],available_kib=final['MemAvailable'],min_available_kib=min(p['MemAvailable'] for p in seq),
        max_occupied_kib=max(p['occupied'] for p in seq),major_faults=final['pgmajfault'],
        in_pages=final['pswpin'],out_pages=final['pswpout'],direct_scan=final['pgscan_direct'],
        file_refault=final['workingset_refault_file'])
def counters(f):
    log=f.read_bytes()
    check(b'CTC_LAB_PROBE_FINISHED' in log and b'CTC_LAB_CODEC_RESULT=0' in log,'runner incomplete')
    return dict(console=hashlib.sha256(log).hexdigest(),panic=log.count(b'Kernel panic'),
        codec_error=log.count(b'Codec reported err'),configure_error=log.count(b'while in state 3/CONFIGURING'),
        activated=b'Adding 393212k swap on /dev/block/zram0' in log,
        capacity_created=b'zram0: detected capacity change from 0 to 786432' in log,
        page_warnings=log.count(b'page allocation failure:'),mkswap_denied=b'/dev/block/zram0: Permission denied' in log,
        missing_graphics=sum(b'Could not find' in r and b'android.hardware.graphics.' in r for r in log.splitlines()),
        kernel_oom=log.count(b'Out of memory: Killed process'))
def validate_run(d,enabled,base=False,expected_aac_error=False):
    c=read(d/'checked.json')
    g=read(d/'guest.json');setup=read(d/'setup.json')
    check(c['time_mode'] in ('multi','icount') and c['system']==g['guest_system']==g['sha256']['system.ext4'],'guest image')
    check(g['sdk']==32 and g['arch']=='arm64' and g['source']=='a53','virtual product')
    check(sha(d/'guest.json')==setup['guest'] and g['sha256']['Image.gz']==setup['image'],'kernel')
    check(setup['image']==('2dd55fbfe80b3bc9a3fccd17d974cd5fea8b0db656ffafe8453b9ca966d035e7' if base else
                           '49228e13166f1d91526a9eb46b7691bbe3e89e43dffda34bee7d7d6d4804bd03'),'test kernel')
    check(g['sha256']['Audio.apk']=='14d71cfd8252929088f604b0c86aa1c3ebdaa4b3b88bf4bea6bccb620a84248c','APK')
    for n in ('codec.txt','identity.txt','memory.txt'):
        check(c[n]==sha(d/n),n)
    device=(d/'identity.txt').read_text(encoding='utf8').splitlines()
    for line in ('selinux=Enforcing','ro.zygote=zygote64_32','ro.config.low_ram=true','ro.product.device=ctcvirt64',
                 'ro.build.version.sdk=32','sys.boot_completed=1','kernel=6.18.71-ctc-a53-guest'):
        check(line in device,line)
    results=(d/'codec.txt').read_text(encoding='utf8')
    check(results.count(' FAILED ')==int(expected_aac_error) and results.count('INSTRUMENTATION_CODE: -1')==2 and
          results.endswith('CTC_MEDIA_TEST_END\n'),'incomplete or unexpected error')
    parts=results.split('INSTRUMENTATION_STATUS: row=BEGIN ')
    check(len(parts)==3,'both processes')
    for part,bit in zip(parts[1:],(64,32)):
        check(part.startswith('sdk=32 device=ctcvirt64 bits='+str(bit)+'\n'),'ABI')
        failed=expected_aac_error and bit==32
        if failed:check('row=stereo FAILED CodecException Error 0x80000000' in part,'expected stress failure')
        for s in ['COMPLETE bits='+str(bit)+' unavailable='+str(int(failed)),'mime=audio/mp4a-latm encoder=c2.android.aac.encoder',
                  'decoder=c2.android.aac.decoder decoded=24 decoded_bytes=49152','decoder=c2.android.opus.decoder decoded=25 decoded_bytes=47376',
                  'chart YUV420 size=320x240 encoder=c2.android.avc.encoder decoder=c2.android.avc.decoder encoded=12 decoded=12 exact_ts=12 samples=144 maxerr=1',
                  'avc VIDEO size=320x240 encoder=c2.android.avc.encoder count=12','decoder=c2.android.avc.decoder decoded=12 decoded_bytes=1382400','luma_in_range=12']:
            check(s in part,(bit,s))
        signals=[r for r in part.splitlines() if 'row=stereo SIGNAL ' in r]
        check(len(signals)==2-int(failed) and 'mime=audio/opus ' in signals[-1] and
              (failed or 'mime=audio/mp4a-latm ' in signals[0]),'stereo')
        for r in signals:
            attrs=dict(s.split('=',1) for s in r.split() if '=' in s)
            check(min(float(attrs[k]) for k in ('L','R'))>.99 and float(attrs['cross'])<.03 and int(attrs['compared'])>=39936,'channel quality')
    data=parse_mem(d/'memory.txt')
    check(data['capacity_kib']==(384*1024-4 if enabled else 0),'active capacity')
    if enabled:
        check(data['out_pages'] and data['max_occupied_kib'] and data['pool'],'no observed use')
    else:
        check(not data['out_pages'] and not data['pool'],'unexpected swap')
    detail=read(d/'boot.json')
    check(detail['console']==c['serial_sha256'] and not detail['panic'] and not detail['kernel_oom'] and
        not detail['missing_graphics'] and detail['codec_error']==2*int(expected_aac_error) and
        detail['configure_error']==int(expected_aac_error),'console')
    check(detail['activated']==enabled and (not enabled or (detail['capacity_created'] and not detail['mkswap_denied'])),'activation')
    data.update(page_warnings=detail['page_warnings'],time_mode=c['time_mode'],passed_media=not expected_aac_error)
    return data
if __name__=='__main__':
    for n in sys.argv[1:]:
        d=parse_mem(Path(n))
        print(n,{k:v for k,v in d.items() if k!='points'})
