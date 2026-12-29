"""Verify Linux ABI dispatch in locally built raw, gzipped and ELF kernels. No device operations."""
from pathlib import Path
import sys,struct,json,hashlib,gzip
def check(v,msg):
    if not v:raise ValueError(msg)
def sha(f):
    with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def read_elf(f):
    with f.open('rb') as s:
        hdr=struct.unpack('<16sHHIQQQIHHHHHH',s.read(64))
        check(hdr[0][:7]==b'\x7fELF\x02\x01\x01' and hdr[1:3]==(2,183) and hdr[9]==56,'AArch64 LE ELF')
        s.seek(hdr[5])
        return [t for t in (struct.unpack('<IIQQQQQQ',s.read(56)) for _ in range(hdr[10])) if t[0]==1]
tables={'sys_call_table':{113:'sys_clock_gettime',114:'sys_clock_getres',277:'sys_seccomp',278:'sys_getrandom',279:'sys_memfd_create'},
        'compat_sys_call_table':{263:'compat_sys_clock_gettime',264:'compat_sys_clock_getres',383:'sys_seccomp',
                            384:'sys_getrandom',385:'sys_memfd_create',403:'sys_clock_gettime',406:'sys_clock_getres'}}
board_hooks='mdss_dsi_panel_init mdss_fb_probe ctc_slot_probe msm_vidc_init msm_sensor_driver_init kgsl_device_platform_probe adreno_probe wcnss_wlan_probe msm_ion_probe'.split()
virt_hooks=['vfb_init']
def verify(k,role):
    check(role in ['board','virt'],'role')
    smap=k/'System.map'
    syms={}
    required=set(['_text']+list(tables)+board_hooks+virt_hooks+sum([list(t.values()) for t in tables.values()],[]))
    for s in smap.read_text().splitlines():
        fields=s.split()
        if len(fields)==3 and fields[2] in required:
            check(fields[2] not in syms,'ambiguous symbol')
            syms[fields[2]]=int(fields[0],16)
    keep,omit=(board_hooks,virt_hooks) if role=='board' else (virt_hooks,board_hooks)
    check(all(t in syms for t in keep) and all(t not in syms for t in omit),role+' driver isolation')
    elf=k/'vmlinux'
    raw=k/'arch/arm64/boot/Image'
    zipped=raw.with_suffix('.gz')
    image=raw.read_bytes()
    check(gzip.decompress(zipped.read_bytes())==image and image[56:60]==b'ARM\x64','zipped raw')
    segments=read_elf(elf)
    verified={}
    with elf.open('rb') as v:
        for name,tests in tables.items():
            entries={}
            for n,sym in tests.items():
                target=syms[name]+8*n
                offs=target-syms['_text']
                check(0<=offs<=len(image)-8,'bounds')
                matches=[b[2]+target-b[3] for b in segments if b[3]<=target<=b[3]+b[5]-8]
                check(len(matches)==1,'LOAD')
                v.seek(matches[0])
                check(v.read(8)==image[offs:offs+8]==struct.pack('<Q',syms[sym]),(name,n,sym))
                entries[n]=sym
            verified[name]=entries
    return dict(kind=role,dispatch=verified,drivers=keep,excluded=omit,sha256={f.name:sha(f) for f in [elf,raw,zipped,smap]})
def main(a,b,dest):
    board=verify(a,'board')
    virt=verify(b,'virt')
    check(board['dispatch']==virt['dispatch'] and board['sha256']['Image']!=virt['sha256']['Image'],'products')
    with dest.open('x',encoding='utf8') as f:
        json.dump(dict(board=board,virt=virt),f,sort_keys=True,indent=2);f.write('\n')
    print('PASS each ELF, Image, Image.gz: AArch64 5/5 and compat 7/7 dispatch entries; distinct drivers')
if __name__=='__main__':main(*map(Path,sys.argv[1:]))

