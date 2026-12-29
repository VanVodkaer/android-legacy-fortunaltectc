"""Rebuild the virtual ARM64 guest from a local R2 archive, in a new workspace."""
from pathlib import Path
import sys,os,json,tarfile,tempfile,shutil,subprocess as sp
here=Path(__file__).resolve().parent
root=here.parent
sys.path.insert(0,str(here))
sys.path.insert(0,str(root))
from install import archive_sha,metadata,overlay,sha,check
from props import prepare
from system import build
def reconstruct(archive,report):
    check(os.name=='posix' and os.getuid()!=0 and archive.is_file() and not archive.is_symlink(),'Linux user and R2 archive required')
    check(not report.exists() and not report.is_symlink() and report.parent.is_dir(),'unused report filename')
    check(sha(archive)==archive_sha,'ARM64 R2 input checksum')
    checks=(root/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines()
    names=set()
    for s in checks:
        h,k=s.split('  ',1)
        if k.startswith('Source/'):
            p=root/k
            check(k not in names and p.resolve().is_relative_to(here) and not p.is_symlink() and sha(p)==h,k)
            names.add(k)
    need=json.loads((root/'guest.json').read_bytes())
    check(sha(root/'guest.json')==metadata,'manifest')
    files={n:need['sha256'][n] for n in ('Weichi64.apk','TestInput.apk','first.gz')}
    files['guest.json']='b80f536c1d2f7bc6de3e974f90c004327dfba6859065bd0f12b9e13c3b27a554'
    files['system.ext4']=need['source_system']
    with tempfile.TemporaryDirectory(dir=report.parent,prefix='ctc-virt-replay-') as tmp:
        d=Path(tmp)
        check(shutil.disk_usage(d).free>4*2**30,'workspace requires 4 GiB free')
        orig=d/'orig';orig.mkdir()
        with tarfile.open(archive,'r|gz') as t:
            for m in t:
                if m.name not in {'demo/'+x for x in files}:continue
                n=m.name[5:]
                check(m.isreg() and not m.issparse() and 0<m.size<=1468006400,n)
                dst=orig/n
                with t.extractfile(m) as a,dst.open('xb') as b:shutil.copyfileobj(a,b,524288)
                check(sha(dst)==files.pop(n),n)
        check(not files,'incomplete archive')
        prep=d/'props'; stage=d/'guest'
        prepare(here/'inputs',here/'rules',prep)
        check(sha(prep/'rebuilt.json')==sha(root/'Evidence/partitions.json'),'properties')
        build(orig,prep,stage)
        result={'archive':archive_sha,'system':sha(stage/'demo/system.ext4'),
                'delta':sha(stage/'desktop.delta'),'manifest':sha(stage/'demo/guest.json'),
                'properties':sha(prep/'rebuilt.json')}
        check(result['system']==need['guest_system'] and result['delta']==overlay and result['manifest']==metadata,'rebuild differs')
        with report.open('x') as f:json.dump(result,f,sort_keys=True,indent=2);f.write('\n')
        print('PASS reconstructed from R2',result['system'])
if __name__=='__main__':reconstruct(Path(sys.argv[1]).absolute(),Path(sys.argv[2]).absolute())
