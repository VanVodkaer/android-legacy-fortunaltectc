"""Replay saved codec measurements without a connected device, network or emulator."""
from pathlib import Path
import sys,hashlib,re,json
from xml.etree import ElementTree as ET
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
sys.path.insert(0,str(here/'Source/media_lab'))
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ensure(ok,message):
    if not ok:raise ValueError(message)
def verify_files(d):
    entries={}
    for row in (d/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines():
        h,k=row.split('  ',1)
        f=d/k
        ensure(k not in entries and f.resolve().is_relative_to(d.resolve()) and f.is_file() and not f.is_symlink() and sha(f)==h,k)
        entries[k]=h
    return entries
def signal(line):
    parts=dict(x.split('=',1) for x in line.strip().split() if '=' in x)
    ensure('SIGNAL mime=' in line and parts['rate']=='48000' and parts['channels']=='2','PCM output')
    ensure(min(float(parts[k]) for k in ('L','R'))>=.90 and 0<=float(parts['cross'])<=.10 and float(parts['worst'])>=.75,'correlation')
    ensure(int(parts['compared'])>=39000 and abs(int(parts['lag']))<=3072,'window')
    return {k:parts[k] for k in ('mime','encoder','decoder','rate','channels','input','output','compared','lag','L','R','cross','worst')}
def parse11(folder):
    data={}
    for mode,total,failed in [('baseline',25,5),('normal',54,2),('opus',54,0),('minimal',27,0)]:
        base=folder/mode
        stage=json.loads((base/'stage.json').read_bytes())
        ensure(stage['system']=='b1f67c95a1eb0cbcd5b544968aee13326dfa2974990e764f4e0c27fd38772c42' and
               stage['kernel']=='0cb809700430c9303ad6aedda9943c1c0c8a9885049f4c3e85cdca7780426031' and
               stage['probe']=='22e3d31d76ec75df6e5553c34ee71c4a11d0e612c7e92c3ee15108e00cf7a5c2' and
               stage['guest']=='ctcvirt' and stage['variant']==mode and stage['sdk']==30,'source '+mode)
        t=(base/'audio.txt').read_text(encoding='utf8')
        for k in ['CTC_AUDIO_R_BEGIN','sdk=30 arch=armeabi-v7a selinux=Enforcing','media=running swcodec=running omx=running',
                  'CTC_MEDIA REGULAR='+str(total)+'\n','CTC_AUDIO_R_END=0','CTC_MEDIA COMPLETE unavailable='+str(failed),
                  'aac AUDIO mime=audio/mp4a-latm encoder=OMX.google.aac.encoder count=25 bytes=4266 decoder=OMX.google.aac.decoder decoded=25 decoded_bytes=51200']:
            ensure(k in t,(mode,k))
        labels=[x.split()[2] for x in t.splitlines() if x.startswith('CTC_MEDIA REGULAR_ENTRY ')]
        allrows=[x.split()[2:] for x in t.splitlines() if x.startswith('CTC_MEDIA CANONICAL ')]
        ensure(len(set(labels))==total==len(allrows) and [x[0] for x in allrows]==labels,mode+' inventory')
        live=[signal(s) for s in t.splitlines() if s.startswith('CTC_MEDIA SIGNAL ')]
        ensure(live[0]['mime']=='audio/mp4a-latm' and len(live)==(1 if failed else 2),mode+' AAC')
        if mode=='baseline':ensure('opus-default UNAVAILABLE IllegalArgumentException' in t,'baseline')
        if mode=='normal':
            ensure('opus-default UNAVAILABLE IllegalStateException' in t and 'opus-encode AUDIO' in t and
                   'opus-split-omx AUDIO' in t and 'split=true decoder=OMX.google.opus.decoder decoded=25' in t,'OMX control')
        if not failed:
            ensure('opus-default AUDIO mime=audio/opus encoder=c2.android.opus.encoder count=25 bytes=75 decoder=c2.android.opus.decoder decoded=25 decoded_bytes=47376' in t,'opus round trip')
            ensure(live[1]['encoder']=='c2.android.opus.encoder' and live[1]['decoder']=='c2.android.opus.decoder','default opus')
        data[mode]=(labels,allrows,live,stage)
    b,m=data['baseline'],data['minimal']
    ensure(set(m[0])-set(b[0])=={'c2.android.opus.decoder','c2.android.opus.encoder'} and not set(b[0])-set(m[0]),'only opus added')
    catalog=lambda x:[k for k in x[1] if '.opus.' not in k[0]]
    ensure(catalog(b)==catalog(m) and len(catalog(m))==24,'non-Opus order, canonical names and flags')
    ensure(['OMX.google.opus.decoder','c2.android.opus.decoder','alias=true','hw=false'] in m[1],'legacy alias')
    ensure(b[2][0]==m[2][0] and m[2]==data['opus'][2],'48 kHz signal controls')
    cfg=[q for q in m[3]['edits'] if 'codec' in q['file'] or '/apex/' in q['file']]
    ensure(len(cfg)==1 and cfg[0]['old'] is None and cfg[0]['file']=='/system/vendor/etc/media_codecs_c2.xml' and cfg[0]['new']==sha(folder.parent.parent/'Config/media_codecs_c2.xml'),'only new XML')
    print('PASS Android 11    25 -> 27 | 24 non-Opus rows in order | Opus alias | 48 kHz stereo AAC + Opus')
def parse12(folder):
    for variant,total,failed in [('normal',50,1),('audio',50,1),('opus',50,0),('minimal',27,0)]:
        base=folder/variant
        checks=json.loads((base/'checked.json').read_bytes())
        t=(base/'codec.txt').read_text(encoding='utf8')
        ensure(checks['codec.txt']==sha(base/'codec.txt') and 'BEGIN sdk=32 mode=csd bits=32' in t,'Android 12L '+variant)
        ensure('REGULAR_CODECS total='+str(total)+'\n' in t and 'COMPLETE unavailable='+str(failed) in t and 'CTC_MEDIA_TEST_END' in t,variant)
        ensure('csd_bytes=83 bundled=true' in t and 'split=true decoder=OMX.google.opus.decoder decoded=25' in t,'CSD')
        if failed:ensure('opus-default unavailable=IllegalStateException' in t,'negative control')
        else:ensure('count=25 bytes=75 decoder=c2.android.opus.decoder decoded=25 decoded_bytes=47376' in t,'default')
    print('PASS Android 12L   four ARM32 controls | silent AAC + Opus | 27 rows with override')
def parse_inputs(d):
    from opus_only import generate
    xml=(d/'Config/media_codecs_c2.xml').read_bytes()
    rows=ET.fromstring(xml).findall('.//MediaCodec')
    ensure(len(rows)==30 and all(c.get('update')=='true' for c in rows),'xml')
    ensure({c.get('name') for c in rows if c.get('enabled')=='true'}=={'c2.android.opus.encoder','c2.android.opus.decoder'},'enabled')
    for sdk in [30,32]:
        b=(d/('Config/catalog-'+str(sdk)+'.xml')).read_bytes()
        ensure(generate(b,sdk)==xml,'vendor override '+str(sdk))
        for alt,api in [(b,62-sdk),(b+b'\n',sdk),(b[:100],sdk)]:
            try:generate(alt,api)
            except ValueError:continue
            raise ValueError('unexpected media catalog accepted')
    print('PASS same 3278-byte XML from two catalogs and six rejected inputs')
def main():
    files=verify_files(here)
    parse_inputs(here)
    parse11(here/'Evidence/Android11')
    parse12(here/'Evidence/Android12L')
    from check_graphics import check_all,check_libraries
    if (here/'Evidence/Android12L/dual64/codec.txt').exists():
        check_all()
    else:
        check_libraries()
    print('PASS',len(files),'files')
if __name__=='__main__':main()
