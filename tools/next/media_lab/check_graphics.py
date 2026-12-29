"""Validate saved ARM graphics, HIDL and MediaCodec experiments without a guest or ADB."""
import hashlib,json,re,sys
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
sys.path.insert(0,str(here/'Source'))
from verify_media import ensure,signal,sha
apk='14d71cfd8252929088f604b0c86aa1c3ebdaa4b3b88bf4bea6bccb620a84248c'
def obj(f):return json.loads(f.read_bytes())
def single(lines,prefix):
    rows=[row for row in lines if row.startswith(prefix)]
    ensure(len(rows)==1,prefix)
    return {x.split('=',1)[0]:x.split('=',1)[1] for x in rows[0].split() if '=' in x}
def validate_text(text,dual,broken=''):
    """Only accept complete independent process runs and the expected control failures."""
    n=2 if dual else 1
    ensure(text.endswith('CTC_MEDIA_TEST_END\n') and 'swcodec=running' in text and apk+'  /data/local/tmp/ctc-lab-apps/Audio.apk\n' in text,'apk')
    ensure(text.count('INSTRUMENTATION_CODE: -1')==n==text.count('summary=completed'),'test not completed')
    chunks=text.split('INSTRUMENTATION_STATUS: row=BEGIN ')
    ensure(len(chunks)==n+1,'process count')
    result=[]
    for chunk,bits in zip(chunks[1:],['64','32'] if dual else ['32']):
        device='ctcvirt64' if dual else 'fortunaltectc'
        ensure(chunk.startswith('sdk=32 device='+device+' bits='+bits+'\n'),'bit width')
        if dual:
            abi='arm64-v8a' if bits=='64' else 'armeabi-v7a'
            ensure('DONE '+abi+'\n' in chunk and text.count('PROCESS '+abi+'\n')==1,'ABI')
        rows=[s.partition('row=')[2] for s in chunk.splitlines() if s.startswith('INSTRUMENTATION_STATUS: row=')]
        total=53 if dual else 27
        ensure(single(rows,'REGULAR_CODECS ')['total']==str(total),'regular catalog')
        errors=[x.split()[0] for x in rows if ' FAILED ' in x]
        expected={'base':['chart','avc'],'yuv':['chart'],'':[]}[broken]
        ensure(errors==expected and single(rows,'COMPLETE ')==dict(bits=bits,unavailable=str(len(errors))),'coverage '+bits+' '+str(errors))
        aac=single(rows,'aac AUDIO ')
        opus=single(rows,'opus AUDIO ')
        ac='c2.android.aac' if dual else 'OMX.google.aac'
        ensure(aac['count']==aac['decoded']==('24' if dual else '25') and aac['encoder']==ac+'.encoder'
            and aac['decoder']==ac+'.decoder' and int(aac['decoded_bytes'])==2048*int(aac['decoded']),'AAC')
        ensure(opus['count']==opus['decoded']=='25' and opus['decoded_bytes']=='47376' and opus['encoder']=='c2.android.opus.encoder'
            and opus['decoder']=='c2.android.opus.decoder','Opus')
        stereo=[signal(x) for x in rows if x.startswith('stereo SIGNAL ')]
        ensure([x['mime'] for x in stereo]==['audio/mp4a-latm','audio/opus'],'stereo')
        for x,y in zip(stereo,[aac,opus]):
            ensure(x['encoder']==y['encoder'] and x['decoder']==y['decoder'] and min(float(x[k]) for k in ('L','R'))>.99
                and float(x['worst'])>.98 and float(x['cross'])<.03,'channel fidelity')
        v='c2.android.avc' if dual else 'OMX.google.h264'
        def validate_video(x):
            ensure(x['size']=='320x240' and x['decoded']=='12' and x['encoder']==v+'.encoder' and x['decoder']==v+'.decoder','video')
        if 'chart' not in errors:
            chart=single(rows,'chart YUV420 ');validate_video(chart)
            ensure(chart['encoded']==chart['exact_ts']=='12' and chart['samples']=='144' and 0<=int(chart['maxerr'])<=1,'chart signal')
        if 'avc' not in errors:
            frame=single(rows,'avc VIDEO ');validate_video(frame)
            ensure(frame['count']==frame['luma_in_range']=='12' and frame['decoded_bytes']=='1382400'
                   and int(frame['bytes'])>0 and int(frame['crc'])>0,'surface')
        result.append((bits,stereo,errors))
    return result
def parse_run(folder,dual,broken=''):
    guest=obj(folder/'guest.json')
    ensure(guest['sha256']['Audio.apk']==apk and guest['guest_system']==guest['sha256']['system.ext4']
        and guest['sdk']==32 and guest['arch']==('arm64' if dual else 'arm'),'guest')
    ensure(obj(folder/'checked.json')['codec.txt']==sha(folder/'codec.txt'),'media log')
    return validate_text((folder/'codec.txt').read_text(encoding='utf8'),dual,broken)
def check_libraries():
    from yuv_lab.hidl_pair import pairs,manifests
    y=here/'Evidence/YUV'
    vm=here/'VM'
    ensure(sha(vm/'dual.apk')==apk,'APK v09')
    manifests((y/'device.xml').read_bytes(),(y/'software.xml').read_bytes())
    layout=obj(y/'layout.json')
    for arch,bits in [('arm',32),('aarch64',64)]:
        item=layout[arch]
        ensure((item['bits'],item['valid'],item['crop'],item['invalid'],item['handle'])==(bits,5160,5160,23744,48),arch)
        ensure(item['bytes']==165120 and sha(y/(arch+'.bin'))==item['sha256']==layout['arm']['sha256'],arch)
    upgrade=obj(y/'upgrade.json')
    ensure(upgrade==obj(y/'repeat.json') and upgrade['blocks']==280 and upgrade['delta']==sha(here/'Window/yuv.delta')
           and upgrade['metadata']==sha(here/'Window/guest.json'),'guest regeneration')
    rec=obj(here/'Window/guest.json')
    ensure(upgrade['system']==rec['guest_system']==rec['sha256']['system.ext4'] and rec['source_system']==upgrade['source'],'raw system')
    changes={edit['file']:(edit['old'],edit['new']) for edit in upgrade['edits']}
    expect={}
    for k,sub in [('build','graphics'),('hidl','hidl')]:
        source=obj(y/(k+'01.json'))
        result=obj(y/(k+'02.json'))
        ensure(result==obj(y/(k+'03.json'))==obj(vm/sub/(k+'.json')) and source['mode']=='base','two builds '+k)
        for bits,lib in [('32','lib'),('64','lib64')]:
            output=result['results'][bits]
            initial=source['results'][bits]
            f='gralloc.default.so' if k=='build' else 'libhidlbase.so'
            before,after=output['before'],output['after']
            ensure(before==initial['before']==initial['after'] and before!=after==sha(vm/sub/lib/f),k+bits)
            if k=='hidl':ensure((before,after)==pairs[lib],'HIDL')
            name=('/system/vendor/'+lib+'/hw/' if k=='build' else '/system/'+lib+'/')+f
            expect[name]=(before,after)
    ensure(changes==expect and len(upgrade['edits'])==4,'unexpected edit')
    print('PASS graphics   5160 layouts + 5160 crops + 23744 invalid per ABI | 4 libraries | 2 identical system builds')
def check_all():
    check_libraries()
    root=here/'Evidence/Android12L'
    for n,dual,broken in [('dual32',False,''),('original64',True,'base'),('graphics64',True,'yuv'),('dual64',True,'')]:
        results=parse_run(root/n,dual,broken)
        print('PASS',n,[(bits,bad) for bits,_,bad in results])
    logs=[obj(root/x/'counters.json') for x in ['original64','graphics64','dual64']]
    ensure(logs[0]['allocation_failures']>0 and logs[1]['allocation_failures']==0 and logs[1]['hidl_warnings']>0
        and logs[1]['codec_errors']>0 and logs[2]['codec_errors']==0 and logs[2]['allocation_failures']==0
        and logs[2]['missing_graphics']==0,'negative controls')
    ensure([(r['allocation_failures'],r['missing_graphics'],r['codec_errors']) for r in logs]==[(14,57,2),(0,58,4),(0,0,0)],'reported counts')
    diag=root/'trace64'
    parse_run(diag,True,'yuv')
    parse_run(root/'tracePass64',True)
    ensure(sha(diag/'guest.json')==sha(root/'tracePass64/guest.json'),'same trace guest')
    for abi in ('arm64-v8a','armeabi-v7a'):
        name='trace-'+abi+'.log'
        ensure(sha(diag/name)==obj(diag/'checked.json')[name] and b'[c2.android.avc.encoder] previous call to configure exceeded timeout' in (diag/name).read_bytes(),'configure timeout')
    live=obj(here/'Evidence/handset.json')
    ensure(live['completed'] and live['removed'] and live['same_boot'] and live['mode']=='audio'
           and 'REGULAR_CODECS total=34' in live['results'] and any('opus unavailable=IllegalArgumentException' in x for x in live['results']),'live AAC')
    if (root/'repeat64').is_dir():
        parse_run(root/'repeat64',True)
        ensure(sha(root/'dual64/guest.json')==sha(root/'repeat64/guest.json'),'second boot system')
        for group in ('dual32','dual64'):
            run=here/'Evidence/Replay'/group
            info=obj(run/'replay.json')
            ensure(info['completed'] and info['fatal']==0 and info['guest']==sha(root/group/'guest.json'),'replay '+group)
            ensure(info['output']==obj(run/'checked.json')['codec.txt']==sha(run/'codec.txt'),'replay media')
            validate_text((run/'codec.txt').read_text(encoding='utf8'),group=='dual64')
        window=here/'Evidence/Desktop'
        for name in ['calculator','typing']:
            stages=obj(window/(name+'.json'))
            ensure('booted' in stages['states'] and stages['states'][-1]=='ready' and stages['frames']>0,'desktop '+name)
        for name in ['initial','maximum','language','candidate','committed']:
            ensure((window/(name+'.png')).read_bytes()[:8]==b'\x89PNG\r\n\x1a\n','frame '+name)
        ensure(sha(window/'initial.png')!=sha(window/'maximum.png') and sha(window/'candidate.png')!=sha(window/'committed.png'),'interactive changes')
        print('PASS cold boot repeated from identical guest')
if __name__=='__main__':check_all()
