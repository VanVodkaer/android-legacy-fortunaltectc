#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Recompile the two ARM64 virtual kernels from a known clean Linux source archive."""
from pathlib import Path
import os,sys,hashlib,tempfile,shutil,subprocess as sp,json
src=Path(__file__).resolve().parent
def check(v,m):
    if not v:raise ValueError(m)
def sha(f):
    with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def run(arc,output):
    check(os.name=='posix' and os.getuid()!=0 and not output.is_symlink() and not output.exists() and output.parent.is_dir(),'new Linux folder')
    check(sha(arc)=='d11c81147c62c5e79497a5b21c53e157cc76ffca768b677f52d8433664896536','Linux 6.18.71')
    check(shutil.disk_usage(output.parent).free>=5*2**30,'5 GiB required')
    s=src.parent
    kit=s.parent
    r=s/'recipe'
    spec=json.loads((r/'guest64.json').read_bytes())
    for n,h in spec['inputs'].items():check(Path(n).name==n and sha(r/n)==h,n)
    board=json.loads((r/'board-source-hashes.json').read_bytes())
    output.mkdir()
    report=dict(archive=sha(arc),compiler=sp.check_output(['aarch64-linux-gnu-gcc','-dumpfullversion'],text=True).strip(),
                inputs=spec['inputs'],profiles={})
    local=Path.home()/'g5309w/lab'
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        lab=Path(tmp);tree=lab/'guest64a/tree'
        tree.mkdir(parents=True);shutil.copytree(r,tree.parent/'recipe')
        sp.run(['tar','--no-same-owner','-xf',arc,'-C',tree,'--strip-components=1'],check=True)
        sets={'board.patch':board,'virtual-panel.patch':spec['panel'],'ashmem.patch':spec['shared_memory']}
        def verify(hashes,i):
            for name,expected in hashes.items():
                p=(tree/name).resolve()
                check(p.is_relative_to(tree) and (sha(p) if p.is_file() else None)==expected[i],name)
        for n,h in sets.items():
            verify(h,0)
            sp.run(['patch','--quiet','--batch','--forward','--fuzz=0','-p1','-i',r/n],cwd=tree,check=True)
            verify(h,1)
        if (local/'host/lib').is_dir():(lab/'host').symlink_to(local/'host',target_is_directory=True)
        env=dict(os.environ,LAB=str(lab),LHOST=str(os.environ.get('LHOST',local/'sysroot')))
        env.setdefault('JOBS','4')
        for profile in ['test','view']:
            d=lab/profile
            logfile=output/(profile+'.log')
            with logfile.open('xb') as w:
                sp.run(['bash',src/'build.sh',profile,s/'baseline'/(profile+'.config'),d],stdout=w,stderr=sp.STDOUT,env=env,check=True)
            e=kit/'Evidence/Kernel'/profile
            for fname,orig in [('hashes.txt','first.txt'),('.config','final.config'),('delta.json','delta.json')]:
                check(sha(d/fname)==sha(e/orig),fname)
            current={n:k for k,n in (x.split() for x in (d/'hashes.txt').read_text().splitlines())}
            check(len(current)==3 and all(sha(d/k)==h for k,h in current.items()),profile)
            report['profiles'][profile]=current
            print('PASS',profile,current['arch/arm64/boot/Image.gz'],flush=True)
        for h in sets.values():verify(h,1)
        report['checked_sources']=sum(map(len,sets.values()))
    (output/'rebuilt.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).absolute())

