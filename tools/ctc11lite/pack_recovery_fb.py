"""Create a recovery-only Odin AP archive from the verified 3.7.0 ramdisk.
Legacy Android images are rebuilt with the standard header ID and footer.
"""
from pathlib import Path
import io,sys,hashlib,tarfile,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bootimage import *
D=W/'r114/fb'
approved='f4ffd5e37e233f7efa956baaf1ee2d79572b32269d8977c82101a113486756c6'
ksha='1a54c6a48f640be4c6948dc2ab9d9751e6450a2170577e6d7a53ac6a6813032d'
cfgsha='e878ff2f825f74b9821073d18d7f3d0cecd14c241023c56f6b46a0b539837921'
patchsha='02c413eb2e99e8acf7502f8a18ef49907fb06e34404ca833834abb714f96d0c1'
file='SM-G5309W-Rev11-TWRP-3.7.0-FB1.tar.md5'
def pack(old,v):
    require(sha256(old)==approved and sha256(v)==ksha,'expected build')
    h,parts,cmd,tail=read_image(old)
    require(h[2]==0x80008000 and h[4]==0x82000000 and h[7]==0x81e00000 and len(cmd)<270
      and not parts[2] and tail==FOOT and sha256(parts[0])=='07b0c0e817df11f06989e8d4053b2b602aee24bf6a9a67154db9053ad5ec6a1e','reference header')
    entries={e.name:e.data for e in parse_newc(unpack_ramdisk(parts[1]))}
    require('init' in entries and 'sbin/ctc-start' in entries and 'sbin/twrp' in entries and
        sha256(entries['sbin/recovery'])=='0989af0a2b306e44ee2857380944e5efe54080e38c3a4464515f8ab9607aec67','known recovery')
    data=[v]+parts[1:];fields=list(h);fields[1]=len(v);fields[13]=android_id(data)
    img=pad(HDR.pack(*fields))+b''.join(pad(p) for p in data)+FOOT
    g,pp,options,end=read_image(img)
    require(options==cmd and end==tail and all(g[k]==h[k] for k in range(15) if k not in (1,13))
        and pp==data and pp[1:]==parts[1:] and len(img)<min(BOOT,RECOVERY) and len(img)%PAGE==16,'output header')
    tar=io.BytesIO()
    member=tarfile.TarInfo('recovery.img');member.size=len(img);member.mode=0o644;member.mtime=1767225600
    with tarfile.open(fileobj=tar,mode='w',format=tarfile.USTAR_FORMAT) as a:a.addfile(member,io.BytesIO(img))
    raw=tar.getvalue()
    suffix=hashlib.md5(raw).hexdigest()+'  '+file[:-4]+'\n'
    archive=raw+suffix.encode()
    with tarfile.open(fileobj=io.BytesIO(archive),mode='r:') as a:
        require(a.getnames()==['recovery.img'] and a.extractfile('recovery.img').read()==img,'AP members')
    meta=dict(original=approved,ramdisk=sha256(parts[1]),device_tree=sha256(parts[3]),new=sha256(img),
              filename=file,archive=sha256(archive),bytes=len(img),remaining=RECOVERY-len(img),kernel=ksha,
              config=cfgsha,patch=patchsha,changed='kernel and standard boot header length/id only')
    return img,archive,meta
def main():
    require(sha256((D/'config').read_bytes())==cfgsha and sha256((D/'rev11-mdss-fbdev.patch').read_bytes())==patchsha,'config and patch')
    tests=json.loads((D/'display-tests.json').read_text())
    require(tests['arm']==tests['host'] and tests['arm'].startswith('PASS 36 cases:'),'fixtures')
    img,a,meta=pack((W/'recovery.img').read_bytes(),(D/'zImage').read_bytes())
    for name,b in [('recovery.img',img),(file,a),('packed.json',(json.dumps(meta,indent=2,sort_keys=True)+'\n').encode())]:
        path=D/name
        require(not path.is_symlink() and (not path.exists() or path.read_bytes()==b),'immutable release')
        if not path.exists():path.write_bytes(b)
    print(len(img),meta['new'],meta['archive'])
if __name__=='__main__':main()

