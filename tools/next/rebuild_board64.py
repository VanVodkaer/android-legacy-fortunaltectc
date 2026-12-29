#!/usr/bin/env python3
"""Independently rebuild the board experiment from the published Linux archive + patch.
Requires Python 3.11+, tar, patch and an arm64 Linux build environment.
Outputs a verification file but does not install anything.
"""
import hashlib,json,sys,os,subprocess as sp,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verify(cond,text):
    if not cond:raise RuntimeError(text)
def main():
    if len(sys.argv)!=4:sys.exit('python3 rebuild_board64.py linux-6.18.71.tar.xz recipe/ new-result.json')
    s,inputs,report=map(lambda arg:Path(arg).resolve(),sys.argv[1:])
    verify(not report.exists(),report)
    verify(sha(s)=='d11c81147c62c5e79497a5b21c53e157cc76ffca768b677f52d8433664896536','source tarball changed')
    index=json.loads((inputs/'board-source-hashes.json').read_text())
    ref=json.loads((inputs/'board-check.json').read_text())
    with tempfile.TemporaryDirectory(prefix='replay64-',dir=report.parent) as tmp:
        repo=Path(tmp)
        tree=repo/'tree'
        tree.mkdir()
        sp.run(['tar','--no-same-owner','-xf',s,'-C',tree,'--strip-components=1'],check=True)
        def stage(n):
            for k,pair in index.items():
                f=tree/k
                verify(f.resolve().is_relative_to(tree),k)
                verify((sha(f) if f.is_file() else None)==pair[n],('file differs',k))
        stage(0)
        sp.run(['patch','--fuzz=0','-p1','--batch','-i',inputs/'board.patch'],cwd=tree,check=True)
        stage(1)
        cfg=inputs/'config'
        verify(sha(cfg)==ref['image']['config_sha256'],'config differs')
        (repo/'out').mkdir()
        (repo/'out/.config').write_bytes(cfg.read_bytes())
        env=os.environ.copy()
        env.setdefault('LAB',tmp)
        env.update(CTC_REPLAY=tmp,ANDROID_PROFILE='0')
        env.pop('CTC_IIO_MOCK',None)
        sp.run(['bash',here/'build_board64.sh'],env=env,check=True)
        stage(1)
        generated=repo/'out/arch/arm64/boot'
        result={'source_sha256':sha(s),'files_checked':len(index),'patch_sha256':sha(inputs/'board.patch'),
                'compiler':sp.check_output(['aarch64-linux-gnu-gcc','-dumpfullversion'],text=True).strip(),
                'compared':{}}
        for f,expected in [(generated/'Image',ref['image']['sha256']),
                           (generated/'Image.gz',ref['image']['gzip_sha256']),
                           (generated/'dts/qcom/msm8916-samsung-fortunaltectc.dtb',sha(inputs/'rev11.dtb')),
                           (repo/'out/.config',sha(cfg))]:
            h=sha(f)
            result['compared'][f.name]={'expected':expected,'actual':h,'match':expected==h}
        result['pass']=all(row['match'] for row in result['compared'].values())
        report.write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
        verify(result['pass'],'different output, compare compiler and build environment')
        print('Board and kernel reproducible from clean tree. SHA256 matches for every target.')
if __name__=='__main__':main()

