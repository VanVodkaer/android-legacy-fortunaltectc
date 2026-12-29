"""Offline integrity, boot-pair, system partition and on-device result checks. No ADB."""
from pathlib import Path
import hashlib,sys,json,zipfile,statistics
root=Path(__file__).resolve().parent
def check(value,why):
    if not value:raise ValueError(why)
def data(p):return json.loads((root/'Verification'/p).read_bytes())
def digest(f):
    h=hashlib.sha256()
    for chunk in iter(lambda:f.read(2**20),b''):h.update(chunk)
    return h.hexdigest()
def sha(p):
    with p.open('rb') as f:return digest(f)
def verify():
    listing=(root/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines()
    records={}
    for l in listing:
        h,n=l.split('  ',1)
        f=root/n
        check(n not in records and not f.is_symlink() and f.resolve().is_relative_to(root) and sha(f)==h,n)
        records[n]=h
    files={f.relative_to(root).as_posix() for f in root.rglob('*') if f.is_file()}
    check(set(records)|{'SHA256SUMS.txt'}==files,'file set differs')
    stable='0fff5baefe8059d465075182f20b183ea56e750dbbbb415f0d3197a8ce599580'
    new='1e5f0b3ab787936d43b7d952a78f6c714a91693edf069e8964850429dc7291d6'
    system='b1f67c95a1eb0cbcd5b544968aee13326dfa2974990e764f4e0c27fd38772c42'
    rebuild=data('rebuilt.json')
    reference={'full':'60adcb9ae56b89558e8f326b5a10789863736b7a94be32e050ab6b211304484a',
               'HW1-Install':'733424935fd9438cac6237589640ecc40acb08c4b8c083016b83c540b386dceb',
               'HW1-RestoreLite':'e1fc36fb1d30c889a70dd547bc070e2532bf908d67c4c23adc59c2c442556f80'}
    total=0
    for name,h in reference.items():
        r=data(name+'.json')
        check(r['sha256']==h==rebuild[r['zip']]==records['Packages/'+r['zip']],name)
        check(r['system']==system,'system '+name)
        if name!='full':
            check(r['from']==(stable if name=='HW1-Install' else new) and
                  r['to']==(new if name=='HW1-Install' else stable),'transition')
        total+=r['tests']
        with zipfile.ZipFile(root/'Packages'/r['zip']) as z:
            bin='META-INF/com/google/android/update-binary'
            names={bin,'META-INF/com/google/android/updater-script','boot.img'}
            if name=='full':names.add('system.img')
            check(set(z.namelist())==names and len(z.namelist())==len(names),'layout')
            for n,h2 in [(bin,r['installer']),('boot.img',stable if name=='HW1-RestoreLite' else new)]:
                with z.open(n) as f:check(digest(f)==h2,n)
            z.read('META-INF/com/google/android/updater-script')
            if name=='full':
                check(z.getinfo('system.img').file_size==1468006400,'size')
                with z.open('system.img') as f:check(digest(f)==system,'system image')
    check(total==78,'installer results')
    d=data('phone.json');runs=data('playback.json')['tests']
    check(d['readback']['boot']==new and d['readback']['fb1']==data('HW1-Install.json')['fb1'],'readback')
    check(d['android']['wifi_validated'] in ('1',1) and d['android']['ro.ctc.revision']=='11.4-Lite','boot')
    check(len(runs)==8 and all(all(t[k]==240 for k in ('frames','marks','pts','exact','distinct')) for t in runs),'playback')
    results=[]
    for who in ('google','qcom'):
        a=[t for t in runs if t['decoder']=='OMX.'+who+'.'+('video.decoder.avc' if who=='qcom' else 'h264.decoder') and t['paced']]
        check(len(a)==3 and all(t['late_33ms']==0 for t in a),'timing')
        results.append(statistics.median(t['cpu_ms'] for t in a))
    print('PASS',len(records),'files, 3 reproducible ROM ZIPs,',total,'installer tests')
    print('Recorded 720p/30 codec service CPU ms (software, hardware)',results)
    print('This check is offline and verifies recorded results only.')
if __name__=='__main__':verify()
