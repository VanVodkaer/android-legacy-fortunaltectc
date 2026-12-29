"""Offline integrity and result checks. This script has no device interface."""
from pathlib import Path
import hashlib,sys,json,re,gzip,struct
from xml.etree import ElementTree as ET
directory=Path(__file__).resolve().parent
sys.path.insert(0,str(directory))
from check_ui import raw,tovm
from frame import keys_painted
from install import kernel,metadata,overlay,sha
def require(ok,msg):
    if not ok:raise ValueError(msg)
def verify(d=directory):
    files={}
    for row in (d/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines():
        h,n=row.split('  ',1)
        require(re.fullmatch('[a-f0-9]{64}',h) and n not in files,n)
        files[n]=h
    for k,v in files.items():
        p=d/k
        require(p.resolve().is_relative_to(d.resolve()) and not p.is_symlink() and p.is_file() and v==sha(p),k)
    for k,v in [('guest.json',metadata),('Image.gz',kernel),('desktop.delta',overlay)]:
        require(files.get(k)==v,k)
    rec=json.loads((d/'guest.json').read_bytes())
    manifest=json.loads((d/'Evidence/system.json').read_bytes())
    require(rec['guest_system']==rec['sha256']['system.ext4']==manifest['sha256'] and rec['sdk']==32 and rec['arch']=='arm64','system')
    patch=(d/'desktop.delta').read_bytes()
    blocks=[struct.unpack_from('<I',patch,i)[0] for i in range(8,len(patch),4100)]
    require(patch[:8]==b'CTCVM001' and blocks==sorted(set(blocks)) and max(blocks)<358400 and len(blocks)==manifest['blocks'] and len(patch)==8+4100*len(blocks),'patch')
    with gzip.open(d/'Image.gz') as stream:
        require(stream.read(60)[56:60]==b'ARM\x64','arm64 Linux Image')
    repro=json.loads((d/'Evidence/kernel.json').read_bytes())
    require(repro['pass'] and repro['image']==repro['expected'] and repro['expected']['arch/arm64/boot/Image.gz']==kernel,'kernel')
    rebuilt=json.loads((d/'Evidence/replay.json').read_bytes())
    require(rebuilt['manifest']==metadata and rebuilt['delta']==overlay and rebuilt['system']==rec['guest_system'] and rebuilt['properties']==files['Evidence/partitions.json'],'source replay')
    xml=ET.parse(d/'Evidence/desktop.xml')
    fields={n.get('text') for n in xml.iter() if n.get('package')=='org.ctclab.bits'}
    require({'原生 ARM64','18446744073709551615','FFFF FFFF FFFF FFFF'}<=fields,'calculator UI')
    for n in ('calculator','setup'):
        txt=(d/('Evidence/'+n+'.log')).read_text(encoding='utf8')
        require('PASS DISPLAY 544 960' in txt and ('QMP absolute touch sent' in txt)==(n=='calculator'),n)
    for n in ('before','maximum','setup','candidate','committed'):
        require(len(raw((d/('Evidence/'+n+'.png')).read_bytes()))==544*960*3,n)
    for n,ink in [('before','3b6569'),('maximum','a4f5b3')]:
        grid=raw((d/('Evidence/'+n+'.png')).read_bytes())[3*544*559:3*544*622]
        require(grid.count(bytes.fromhex(ink))>13500,'touch '+n)
    b=(d/'Evidence/committed.png').read_bytes()
    require(keys_painted(tovm(b)) and raw(b)[3*544*316:3*544*370].count(bytes.fromhex('7fe3c6'))>=60,'Chinese IME')
    print('PASS',len(files),'files | ARM64 SDK 32 | blocks',len(blocks),'| touch 2^64-1 | Pinyin OK')
if __name__=='__main__':verify()
