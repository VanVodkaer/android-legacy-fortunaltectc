#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Rev11 driver and ARM64 backlight report. Offline, no phone access."""
from pathlib import Path
import argparse,hashlib,sys,stat,json,importlib.util,gzip
home=Path(__file__).resolve().parent
def need(q,m):
    if not q:raise ValueError(m)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(name):return json.loads((home/'Evidence'/(name+'.json')).read_bytes())
def verify(root):
    listing=home/'SHA256SUMS.txt'
    files=set()
    for line in listing.read_text(encoding='utf8').splitlines():
        h,name=line.split('  ',1)
        f=home/name
        need(f.resolve()==f and f.is_relative_to(home) and f.is_file() and not f.is_symlink(),name)
        need(f not in files and sha(f)==h,name)
        files.add(f)
    for f in home.rglob('*'):
        need(f.resolve()==f and not f.is_symlink() and not (getattr(f.lstat(),'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT),'link')
    need(files=={f for f in home.rglob('*') if f.is_file() and f!=listing},'directory contents')
    print('PASS',len(files),'archive files',flush=True)
    source=home/'Source'
    need(sha(source/'match.py')=='ee40ae6c74fbcd828127621d143b3d94d397c9bf8987c52374adb02ef9e8259d','matching recipe')
    spec=importlib.util.spec_from_file_location('rev11_dt_match',source/'match.py')
    m=importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode=True
    spec.loader.exec_module(m)
    archive=home/'BoardOnly/kernel-aarch64.gz'
    obs=m.review(root,home/'Evidence/HW1.json',archive)
    need(obs==read('matches') and not obs['native_boot'] and not obs['driver_functionality_inferred'],'reconstructed observations')
    need(obs['invalid_fixture_cases']==284 and obs['bindings']==267 and obs['driver_names']==132,'sample counts')
    print('PASS 267 bindings, 284 negative controls',flush=True)
    builds=read('build')
    need(read('repeat')==builds,'repeat build')
    config=(source/'board.config').read_text().splitlines()
    for v in ['ARM64=y','COMPAT=y','ZRAM=y','NR_CPUS=4','EXT4_FS_POSIX_ACL=y','SMP=y']:
        need('CONFIG_'+v in config,v)
    d=read('dispatch')
    for k,count in [('sys_call_table',6),('compat_sys_call_table',8)]:need(len(d['dispatch'][k])==count,k)
    for k in ('Image','Image.gz','vmlinux'):
        path='arch/arm64/boot/'+k if k!='vmlinux' else k
        need(d['sha256'][k]==builds['build'][path],k)
    new=gzip.decompress(archive.read_bytes())
    oldpack=root/'SM-G5309W-Lab/Native64-12L-Core/BoardOnly/kernel-aarch64.gz'
    c=read('curve')
    need(sha(oldpack)==c['old_gzip']=='a2d1f18299f80953e844e5c326bdb7ed6d9e7599269c69618f2e9bca53db4e17','previous image')
    old=gzip.decompress(oldpack.read_bytes())
    need(sha(archive)==d['sha256']['Image.gz'] and m.digest(new)==d['sha256']['Image']==c['image'],'payload')
    need(len(old)==len(new)==17898384 and sum(i!=j for i,j in zip(old,new))==c['different_byte_count']==109,'binary delta')
    curve=json.loads((root/'SM-G5309W-12L-C3-Lab/Verification/panel.json').read_bytes())['curve_c3']
    table=bytes(curve['table'])
    need(len(table)==256 and m.digest(table)=='fefad0ce8ea7519f672b1542dd6e42376c130689dec8e775e8ec71b5473f6b69','table digest')
    need(new.count(table)==1 and new.index(table)==c['new_offset']==c['old_offset']==10919328,'backlight table')
    diff=[[n,old[c['old_offset']+n],b] for n,b in enumerate(table) if b!=old[c['old_offset']+n]]
    need(c['fixes']==diff==[[83,29,68],[224,29,220]],'panel correction')
    need(sha(source/'panel.diff')=='d189cc2117ed5a36be004e0104f292774ad77dba3007050023bc595f8a562fae','correction')
    rb=read('readback')
    need(rb['streams']==2 and not any([rb['booted'],rb['stored_on_phone'],c['phone_executed'],c['bootable_package']]),'no native boot')
    need((rb['source_sha256'],rb['expanded_sha256'],rb['expanded_bytes'])==(sha(archive),m.digest(new),len(new)),'bytes only')
    print('PASS 256 brightness settings, two corrected',flush=True)
    for n,h in [(32,'77cf272dfb5907f70b218c93d71a8a481f09f54265d856b2566ab23b0a5dcfc6'),(64,'2471a9d155538e5eb18efc511d7aafa426515e04d83e20b199545f2ca266dfed')]:
        need(sha(home/'Evidence'/('abi%d.json'%n))==h,'ABI record')
    a,b=read('abi32'),read('abi64')
    need(a['bits']==32 and b['bits']==64 and a['software_only'] and b['software_only'],'ABI scope')
    need(b['config']==sha(source/'board.config')==builds['build']['.config'] and b['vmlinux']==builds['build']['vmlinux'],'ELF')
    for k in ['fixture_inputs','iommu_source','sample_vectors','roundtrip','enabled_nodes']:need(a[k]==b[k],k)
    need(len(a['roundtrip'])==5 and all(v['records']==256 for v in a['roundtrip'].values()),'transport')
    u,v=[x['structure_sets'] for x in (a,b)]
    need(len(u)==len(v)==16 and sum(q['count'] for q in u.values())==1055,'layout count')
    for k,q in u.items():need(all(q[n]==v[k][n] for n in ('count','sha256')),k)
    u,v=[x['surface_fields'] for x in (a,b)]
    need(len(u)==134 and u.keys()==v.keys(),'surface set')
    changes={k:(u[k],v[k]) for k in u if u[k]!=v[k]}
    need(changes==dict(native_buf=(68,88),native_cfg=(16,24),native_event=(48,64),native_list=(24,40),
                       native_overlay=(720,776),native_plane=(60,64),native_ptr=(4,8),native_queue=(80,104)),'native width')
    print('PASS 1055 layout fields, 126 compatibility values, 8 expected native width changes and 1280 records.')
    print('No 64-bit device boot is claimed. Do not flash this material.')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--workspace',type=Path,default=home.parents[1])
    verify(p.parse_args().workspace.resolve(strict=True))
