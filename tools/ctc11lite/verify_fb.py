"""Offline verifier for the Rev11-only TWRP FB1 package. No external programs or USB."""
from pathlib import Path
import hashlib,json,re,tarfile,io,struct
old='f4ffd5e37e233f7efa956baaf1ee2d79572b32269d8977c82101a113486756c6'
new='5dae41ee7ecd3838fab280219dc22c2832a924552285de26bb081a6f8d920779'
ap='2e3e8c9899b806ca0377f54905c5001f42b023ac62800b706369265fd592b566'
kernel='1a54c6a48f640be4c6948dc2ab9d9751e6450a2170577e6d7a53ac6a6813032d'
def need(x,y):
    if not x:raise ValueError(str(y))
def h(b):return hashlib.sha256(b).hexdigest()
def parts(data):
    header=struct.unpack_from('<8s10I16s512s32s1024s',data)
    need(header[0]==b'ANDROID!' and header[8]==2048 and header[2]==0x80008000 and header[4]==0x82000000,'legacy layout')
    start=2048
    chunks=[]
    digest=hashlib.sha1()
    for n in (header[1],header[3],header[5],header[9]):
        blob=data[start:start+n]
        need(len(blob)==n,'overrun')
        digest.update(blob)
        digest.update(struct.pack('<I',n))
        chunks.append(blob)
        start+=((n+2047)//2048)*2048
    need(start+16==len(data) and data[start:]==b'SEANDROIDENFORCE','footer')
    need(header[13]==digest.digest()+bytes(12),'legacy ID')
    return header,chunks
def verify(base):
    base=Path(base).resolve()
    manifest=base/'SHA256SUMS.txt'
    names=set()
    for line in manifest.read_text(encoding='utf8').splitlines():
        digest,n=line.split('  ',1)
        f=base/n
        need(re.fullmatch(r'[a-f0-9]{64}',digest) and n not in names and f.is_file()
             and not f.is_symlink() and f.resolve().is_relative_to(base) and f.relative_to(base).as_posix()==n,n)
        with f.open('rb') as r:need(hashlib.file_digest(r,'sha256').hexdigest()==digest,n)
        names.add(n)
    need(names=={q.relative_to(base).as_posix() for q in base.rglob('*') if q.is_file() and q!=manifest},'inventory')
    v=base/'Verification'
    read=lambda n:json.loads((v/(n+'.json')).read_text(encoding='utf8'))
    meta=read('packed')
    need(meta['archive']==ap and meta['original']==old and meta['new']==new and meta['kernel']==kernel,'release')
    name='SM-G5309W-Rev11-TWRP-3.7.0-FB1.tar.md5'
    tar=(base/'Packages'/name).read_bytes()
    need(h(tar)==ap,'Odin archive')
    end=b'  '+name[:-4].encode()+b'\n'
    raw=tar[:-32-len(end)]
    need(tar[len(raw):]==hashlib.md5(raw).hexdigest().encode()+end,'Odin footer MD5')
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:') as t:
        need(t.getnames()==['recovery.img'] and t.getmembers()[0].isreg(),'exact AP member')
        image=t.extractfile(t.getmembers()[0]).read()
    reference=(base/'Source/inputs/R11.2-recovery.bin').read_bytes()
    need(h(image)==new and h(reference)==old and len(image)==12806160 and len(image)<15728640,'image')
    a,r=parts(reference)
    b,s=parts(image)
    need(all(a[i]==b[i] for i in range(15) if i not in (1,13)) and r[1:]==s[1:] and h(s[0])==kernel,'payload')
    need(h(s[1])==meta['ramdisk'] and h(s[3])==meta['device_tree'] and not s[2],'base')
    t=read('display-tests')
    need(t['arm']==t['host'] and t['host'].startswith('PASS 36 cases:'),'regression tests')
    need(read('replayed')==dict(meta,exact_package=True),'rebuild')
    r=read('observed')
    need(r['unchanged_boot']=='0fff5baefe8059d465075182f20b183ea56e750dbbbb415f0d3197a8ce599580' and
         r['post_write_readback']==new and r['same_boot_during_two_wakes'] and r['twrp_check_passes']==2,'device readback')
    a=r['display']
    need((a['prior']['iommu'],a['prior']['dsi'],a['prior']['interrupts'])==(20,1,1),'baseline')
    previous=1
    for k in ('updated','awake','blank01','reawake','blank02','powerkey','final'):
        sample=a[k]
        on=not k.startswith('blank')
        need(sample['kernel']=='3.10.28-g5309w-r-twrp-fb' and sample['panel']=='INH_534490' and
             sample['interrupts']>previous and sample['iommu']==sample['dsi']==0 and
             sample['on']==on and sample['backlight']==(255 if on else 0),k)
        previous=sample['interrupts']
    net=r['android']
    need(net['ro.ctc.revision']=='11.4-Lite' and net['wifi_validated']=='1' and net['ntp_received'] and
         net['ntp_server']=='ntp.aliyun.com' and list(net['http'].values())==['204 0 0']*4,'Android follow-up')
    print('OK',len(names),'files. AP contents, boot header, base image, recovery-only delta, rebuild and hardware report checked.')
    print(ap)
if __name__=='__main__':verify(Path(__file__).parent)

