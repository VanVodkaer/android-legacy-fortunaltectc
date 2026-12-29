#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build the virtual DRM framebuffer kernel in an entirely new Linux tree."""
from pathlib import Path
import os,sys,hashlib,tempfile,shutil,subprocess as sp,json
pinned={'.config':'f00fce941dea78400e98bd32015745bded9eb33b593fb02ca98ec0194892ebac',
        'arch/arm64/boot/Image':'dc8548587fd763b209bcdb1e4e79247acfde628950a88bcc08bee0b096efca15',
        'arch/arm64/boot/Image.gz':'9bb64a9421ccfa4a6b6ee1a4c2031a08393bece1bbbc4caf51b4b59e50903bc1'}
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(v,m):
    if not v:raise RuntimeError(m)
def main(src,recipe,report):
    here=Path(__file__).resolve().parent
    check(os.name=='posix' and os.getuid()!=0 and not report.exists(),'new output as unprivileged Linux user')
    check(sha(src)=='d11c81147c62c5e79497a5b21c53e157cc76ffca768b677f52d8433664896536','linux-6.18.71.tar.xz')
    spec=json.loads((recipe/'guest64.json').read_text())
    board=json.loads((recipe/'board-source-hashes.json').read_text())
    for n,h in spec['inputs'].items():
        check(Path(n).name==n and sha(recipe/n)==h,n)
    with tempfile.TemporaryDirectory(dir=report.parent,prefix='display-replay-') as tmp:
        d=Path(tmp)
        (d/'recipe').mkdir()
        shutil.copyfile(recipe/'config',d/'recipe/config')
        tree=d/'tree';tree.mkdir()
        sp.run(['tar','--no-same-owner','-xf',src,'-C',tree,'--strip-components=1'],check=True)
        def verify(group,step):
            for n,pair in group.items():
                f=(tree/n).resolve()
                check(f.is_relative_to(tree) and (sha(f) if f.is_file() else None)==pair[step],n)
        sets={'board.patch':board,'virtual-panel.patch':spec['panel'],'ashmem.patch':spec['shared_memory']}
        for patch,group in sets.items():
            verify(group,0)
            sp.run(['patch','--quiet','--batch','--forward','--fuzz=0','-p1','-i',recipe/patch],cwd=tree,check=True)
            verify(group,1)
        env=dict(os.environ)
        env.setdefault('LHOST','/nonexistent-ctc-sysroot')
        env.setdefault('JOBS','4')
        sp.run(['bash',here/'build_display64.sh',d,d/'out'],env=env,check=True)
        for part in sets.values():verify(part,1)
        actual={key:sha(d/'out'/key) for key in pinned}
        result={'kernel_version':'6.18.71','inputs':spec['inputs'],'sources':sum(map(len,sets.values())),
                'image':actual,'expected':pinned,'tar':sha(src),
                'compiler':sp.check_output(['aarch64-linux-gnu-gcc','-dumpfullversion'],text=True).strip(),
                'pass':actual==pinned}
        report.write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
        check(actual==pinned,'clean build differs')
        print('PASS standalone build',result['compiler'],result['sources'],actual['arch/arm64/boot/Image.gz'])
if __name__=='__main__':main(*[Path(a).resolve() for a in sys.argv[1:]])
