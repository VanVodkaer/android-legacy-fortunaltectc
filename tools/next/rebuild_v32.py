#!/usr/bin/env python3
"""Build the QEMU-only kernel in an empty directory using the exact shipped archive."""
from pathlib import Path
import os,shutil,subprocess as sp,sys,tempfile,json
from rebuild12_kernel import sha,require
def main():
    if len(sys.argv)!=5:sys.exit('rebuild_v32.py R11.2-source.tar.gz toolchain recipe report.json')
    src,tool,recipe,report=[Path(a).resolve() for a in sys.argv[1:]]
    require(not report.exists(),report)
    meta=json.loads((recipe/'arm32-virt.json').read_text())
    require(sha(src)=='b7ce8775cf57323ea6746bed1a32e0499cf6177c3e5f898cd9ce916347322355',src)
    patch=recipe/'arm32-virt.patch'
    require(sha(patch)==meta['patch'] and sha(recipe/'config.virt')==meta['config'],'recipe')
    here=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(dir=report.parent,prefix='ctc-kernelv32-') as tmp:
        top=Path(tmp)
        d=top/'lab/arm32'
        d.mkdir(parents=True)
        sp.run(['tar','-xzf',src,'--no-same-owner','-C',top,'kernel28r','r11.2/overlay'],check=True)
        kernel=d/'kernel'
        (top/'kernel28r').rename(kernel)
        changes=list(f for f in (top/'r11.2/overlay').rglob('*') if f.is_file())
        require(len(changes)==6,'R11.2 base')
        for f in changes:
            target=kernel/f.relative_to(top/'r11.2/overlay')
            require(target.resolve().is_relative_to(kernel),target)
            shutil.copyfile(f,target)
        for n,item in meta['files'].items():
            f=kernel/n
            require(f.resolve().is_relative_to(kernel),n)
            require((sha(f) if f.exists() else None)==item['from'],n)
        sp.run(['patch','--batch','--fuzz=0','-p1','-i',patch],cwd=kernel,check=True)
        for n,item in meta['files'].items():require(sha(kernel/n)==item['to'],n)
        shutil.copyfile(recipe/'config.virt',d/'config.virt')
        links=top/'toolchain'
        (links/'ctc').mkdir(parents=True)
        for item in tool.iterdir():
            if item.name!='ctc':(links/item.name).symlink_to(item,target_is_directory=item.is_dir())
        for srcdir in ['bin','ctc']:
            for item in (tool/srcdir).glob('arm-linux-androidkernel-*'):
                dest=links/'ctc'/item.name
                if not dest.exists():dest.symlink_to(item)
        require((links/'ctc/arm-linux-androidkernel-ld').is_file(),'cross linker missing')
        env=os.environ.copy()
        if env.get('TOP') and (Path(env['TOP'])/'sysroot/usr/share/bison').is_dir():
            (top/'sysroot').symlink_to(Path(env['TOP'])/'sysroot',target_is_directory=True)
        env.update(LAB=str(top/'lab'),TOP=str(top))
        sp.run(['bash',here/'build_v32.sh'],check=True,env=env)
        out=d/'out-fixed/arch/arm/boot/zImage'
        proof={'base':sha(src),'patch':sha(patch),'config':sha(d/'out-fixed/.config'),'image':sha(out),
            'source_files':len(meta['files']),'expected':meta['output'],'pass':sha(out)==meta['output']}
        report.write_text(json.dumps(proof,indent=2,sort_keys=True)+'\n')
        print('Validated reconstructed ARM virtual kernel:',proof['pass'])
        require(proof['pass'],'reproduction mismatch')
if __name__=='__main__':main()

