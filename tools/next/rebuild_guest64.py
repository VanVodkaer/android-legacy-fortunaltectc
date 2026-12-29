#!/usr/bin/env python3
"""Rebuild the off-screen dual-ABI guest kernel from the public source archive and checked patches."""
from pathlib import Path
import json,hashlib,os,subprocess as sp,sys,tempfile,shutil
def sha(f):
    with f.open('rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
def require(value,detail):
    if not value:raise ValueError(detail)
def main():
    if len(sys.argv)!=4:sys.exit('rebuild_guest64.py linux-6.18.71.tar.xz recipe/ new-report.json')
    src,recipe,report=[Path(x).resolve() for x in sys.argv[1:]]
    require(sha(src)=='d11c81147c62c5e79497a5b21c53e157cc76ffca768b677f52d8433664896536',src)
    require(not report.exists(),report)
    here=Path(__file__).resolve().parent
    index=json.loads((recipe/'guest64.json').read_text())
    files=json.loads((recipe/'board-source-hashes.json').read_text())
    for n,h in index['inputs'].items():
        require((recipe/n).resolve().parent==recipe and sha(recipe/n)==h,n)
    with tempfile.TemporaryDirectory(dir=report.parent,prefix='v64-android-') as tmp:
        d=Path(tmp)
        tree=d/'tree'
        tree.mkdir()
        sp.run(['tar','--no-same-owner','-xf',src,'-C',tree,'--strip-components=1'],check=True)
        def confirm(values,stage):
            for f,pair in values.items():
                t=tree/f
                require(t.resolve().is_relative_to(tree),t)
                require((sha(t) if t.is_file() else None)==pair[stage],(stage,f))
        def apply(n,table):
            confirm(table,0)
            sp.run(['patch','--batch','--fuzz=0','-p1','-i',recipe/n],cwd=tree,check=True)
            confirm(table,1)
        apply('board.patch',files)
        apply('virtual-panel.patch',index['panel'])
        if 'shared_memory' in index:apply('ashmem.patch',index['shared_memory'])
        (d/'out').mkdir()
        shutil.copyfile(recipe/'config',d/'out/.config')
        env=os.environ.copy()
        env.setdefault('LAB',tmp)
        env.update(CTC_REPLAY=tmp,ANDROID_PROFILE='0')
        env.pop('CTC_IIO_MOCK',None)
        sp.run(['bash',here/'build_board64.sh'],env=env,check=True)
        confirm(files,1)
        confirm(index['panel'],1)
        confirm(index.get('shared_memory',{}),1)
        result={'source_sha256':sha(src),'patches':index['inputs'],'files_checked':len(files)+len(index['panel'])+len(index.get('shared_memory',{})),
                'compiler':sp.check_output(['aarch64-linux-gnu-gcc','-dumpfullversion'],text=True).strip(),'targets':{}}
        for f,expected in index['targets'].items():
            p=d/'out'/f
            require(p.resolve().is_relative_to(d/'out'),p)
            m=sha(p)
            result['targets'][f]={'sha256':m,'matches':m==expected}
        result['pass']=all(v['matches'] for v in result['targets'].values())
        report.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
        require(result['pass'],'Clean build differs')
        print('AArch64 guest kernel, gzip payload, board DTB and configuration all match.')
if __name__=='__main__':main()

