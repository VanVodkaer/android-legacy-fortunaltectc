#!/usr/bin/env python3
"""Rebuild a 12L research kernel using the unmodified R11.2 source archive and four patches."""
from pathlib import Path
import hashlib,json,tempfile,os,subprocess as sp,shutil,sys
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def require(ok,key):
    if not ok:raise RuntimeError(key)
def main():
    if len(sys.argv)!=5:sys.exit('rebuild_r2.py R11.2-source.tar.gz toolchain recipe report.json')
    src,tool,recipe,report=[Path(a).resolve() for a in sys.argv[1:]]
    require(not report.exists(),report)
    require(sha(src)=='b7ce8775cf57323ea6746bed1a32e0499cf6177c3e5f898cd9ce916347322355',src)
    here=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(dir=report.parent,prefix='ctc-kernel12-') as tmp:
        top=Path(tmp)
        lab=top/'lab'
        inp=lab/'sid32'
        inp.mkdir(parents=True)
        sp.run(['tar','-xzf',src,'--no-same-owner','-C',top,'kernel28r','board/config','r11.2/overlay'],check=True)
        (top/'kernel28r').rename(top/'kernel11b')
        changes=list(f for f in (top/'r11.2/overlay').rglob('*') if f.is_file())
        require(len(changes)==6,'R11.2 base')
        for f in changes:
            target=top/'kernel11b'/f.relative_to(top/'r11.2/overlay')
            require(target.resolve().is_relative_to(top/'kernel11b'),target)
            shutil.copyfile(f,target)
        cfg=top/'board/config'
        require(sha(cfg)=='32624315ed1f23e854b90a8e635fbd8b59241f639b5d03fa7964e614cc66ba94','configuration mismatch')
        tools=top/'toolchain'
        (tools/'ctc').mkdir(parents=True)
        for item in tool.iterdir():
            if item.name!='ctc':(tools/item.name).symlink_to(item,target_is_directory=item.is_dir())
        for item in (tool/'bin').glob('arm-linux-androidkernel-*'):
            (tools/'ctc'/item.name).symlink_to(item)
        if not any((tools/'ctc').iterdir()):
            for item in (tool/'ctc').glob('arm-linux-androidkernel-*'):
                (tools/'ctc'/item.name).symlink_to(item)
        require((tools/'ctc/arm-linux-androidkernel-ld').is_file(),'cross linker missing')
        for n in ('binder-context.patch','brightness.patch'):shutil.copyfile(recipe/n,inp/n)
        versions={
            'vidc-priority':'8950cabc547d53bed5559c33fb6f17cfe037ce79c59ecdc8a0ea7fcea4d0f565',
            'compat32':'1c78e979a18e64660c3d8413f7a7f64c5507e93aad8d26c5dee2796ee726e637',
            'binder-context':'c01a148c4ea4cbeceea261c7f245f5515ee3e6265a38f46ef5275bfd60918755',
            'brightness':'d189cc2117ed5a36be004e0104f292774ad77dba3007050023bc595f8a562fae'}
        for n,key in versions.items():require(sha(recipe/(n+'.patch'))==key,n)
        for n in ('vidc-priority','compat32'):
            data=json.loads((recipe/(n+'.json')).read_bytes())
            files=({p:[d,data['after'][p]] for p,d in data['before'].items()} if n=='vidc-priority' else data)
            def compare(idx):
                for rel,pair in files.items():
                    path=(top/'kernel11b'/rel).resolve()
                    require(path.is_relative_to(top/'kernel11b') and sha(path)==pair[idx],rel)
            compare(0)
            sp.run(['patch','--batch','--binary','--forward','--fuzz=0','-p1','-d',top/'kernel11b','-i',recipe/(n+'.patch')],check=True)
            compare(1)
        env=os.environ.copy()
        if env.get('TOP') and (Path(env['TOP'])/'sysroot/usr/share/bison').is_dir():
            (top/'sysroot').symlink_to(Path(env['TOP'])/'sysroot',target_is_directory=True)
        env.update(LAB=str(lab),TOP=str(top),WORK=tmp,FROM_PATCH='1',CTC_INPUT_CONFIG=str(cfg))
        if not (top/'sysroot').is_dir():
            env['BISON_PKGDATADIR']='/usr/share/bison'
        sp.run(['bash',here/'sid_board.sh'],env=env,check=True)
        meta=json.loads((recipe/'binder-context.json').read_text())
        for p,info in meta['source'].items():
            require(sha(top/'kernel11b'/p)==info['before'] and sha(inp/'kernel'/p)==info['after'],p)
        result={'patches':versions,'base':sha(src),'binder_patch':sha(inp/'binder-context.patch'),'brightness_patch':sha(inp/'brightness.patch'),
                'actual':sha(inp/'board-fixed/zImage'),'expected':sha(recipe/'board-fixed/zImage'),
                'config':sha(inp/'board-fixed/config')}
        result['pass']=result['actual']==result['expected'] and sha(cfg)==result['config']
        report.write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
        require(result['pass'],'check compiler version or source path')
        print('Recreated the 12L lab zImage from the R11.2 archive and independent delta.')
if __name__=='__main__':main()

