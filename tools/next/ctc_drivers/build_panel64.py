#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build a raw board kernel in private RAM. No Android boot header, device access, or USB."""
import gzip,hashlib,json,os,sys,tempfile,shutil,subprocess,importlib.util
from pathlib import Path
def need(v,m):
    if not v:raise ValueError(m)
def sha(f):
    with f.open('rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
def read(f):return json.loads(f.read_bytes())
def save(f,r):
    with f.open('x',encoding='utf8') as p:json.dump(r,p,sort_keys=True,indent=2);p.write('\n')
def build(root,patch,dest):
    need(os.getuid()!=0 and dest.resolve()==dest and dest.parent.is_dir() and not dest.exists() and not dest.is_symlink(),'new Linux path')
    lab=root/'SM-G5309W-Lab'
    core=lab/'Native64-12L-Core'
    bridge=core/'Source/bridge_lab/build.py'
    need(sha(bridge)=='a4cc1ca3d0fbaf91d4470f1a2248f29fbab1a306aaba76405bdc6c79bea4de58','existing R9 recipe')
    need(sha(patch)=='d189cc2117ed5a36be004e0104f292774ad77dba3007050023bc595f8a562fae','same patch as C3')
    need(sha(Path(os.environ['TC'])/'real-aarch64-linux-android-gcc')=='d0778e4c07ba17c6d56859d74317c810a32497c31a72de630766f2bff727c867','toolchain')
    spec=importlib.util.spec_from_file_location('bridge_build',bridge)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    prior=read(core/'Kernel/board-build.json')
    table=bytes(read(root/'SM-G5309W-12L-C3-Lab/Verification/panel.json')['curve_c3']['table'])
    need(len(table)==256 and bytes(sorted(table))==table and hashlib.sha256(table).hexdigest()=='fefad0ce8ea7519f672b1542dd6e42376c130689dec8e775e8ec71b5473f6b69','C3 curve')
    old=bytearray(table);old[83]=old[224]=29
    parent=core/'BoardOnly/kernel-aarch64.gz'
    previous=gzip.decompress(parent.read_bytes())
    need(sha(parent)==prior['build']['arch/arm64/boot/Image.gz'] and hashlib.sha256(previous).hexdigest()==prior['build']['arch/arm64/boot/Image'] and previous.count(old)==1,'old curve')
    need(shutil.disk_usage('/dev/shm').free>4200*2**20,'RAM disk space')
    with tempfile.TemporaryDirectory(dir='/dev/shm') as tmp:
        base=Path(tmp)
        delta=base/'delta'
        delta.mkdir()
        for n in ['statx.diff','async.diff']:shutil.copyfile(core/'Kernel'/n,delta/n)
        shutil.copyfile(patch,delta/'panel.diff')
        mod.ipc['panel.diff']=sha(patch)
        k=base/'compile'
        mod.run('board',lab/'Native64-12L',delta,k)
        out=k/'build/out'
        panel=k/'build/tree/drivers/video/msm/mdss/mdss_hx8389c_qHD_dsi_panel.c'
        report=read(k/'build.json')
        syscalls=read(k/'dispatch.json')
        need(report['build']['.config']==prior['build']['.config'] and report['config']==prior['config'] and report['inputs']==prior['inputs'],'unmodified config and inputs')
        need(report['delta']=={**prior['delta'],'panel.diff':sha(patch)},'single new patch')
        need(syscalls['dispatch']==read(core/'Kernel/board-dispatch.json')['dispatch'],'dispatch')
        data=(out/'arch/arm64/boot/Image').read_bytes()
        need(data[56:60]==b'ARM\x64' and gzip.decompress((out/'arch/arm64/boot/Image.gz').read_bytes())==data,'ARM64 raw image')
        need(data.count(table)==1 and old not in data,'patched 256-level table')
        diff=[[i,x,y] for i,(x,y) in enumerate(zip(old,table)) if x!=y]
        need(diff==[[83,29,68],[224,29,220]],'expected values')
        changes=[n for n,(x,y) in enumerate(zip(previous,data)) if x!=y] if len(previous)==len(data) else []
        summary=dict(fixes=diff,old_offset=previous.index(old),new_offset=data.index(table),old_bytes=len(previous),new_bytes=len(data),
                     same_length=len(previous)==len(data),different_byte_count=len(changes) if len(previous)==len(data) else None,
                     first_offsets=changes[:10],panel_after=sha(panel),image=hashlib.sha256(data).hexdigest(),bootable_package=False,
                     phone_executed=False,lines_checked=256,arch='AArch64',old_gzip=sha(parent))
        dest.mkdir(mode=0o700)
        for a,b in [(out/'arch/arm64/boot/Image.gz','Image.gz'),(out/'System.map','System.map'),(out/'vmlinux','vmlinux'),
                    (k/'build.json','build.json'),(k/'dispatch.json','dispatch.json'),(out/'.config','config')]:
            shutil.copyfile(a,dest/b)
            need(sha(a)==sha(dest/b),b)
        for rel in ['drivers/iommu/msm_iommu_domains.c','drivers/video/msm/mdss/mdss_hx8389c_qHD_dsi_panel.c']:
            shutil.copyfile(k/'build/tree'/rel,dest/Path(rel).name)
        save(dest/'curve.json',summary)
        print('PASS',summary,flush=True)
if __name__=='__main__':build(*map(Path,sys.argv[1:]))
