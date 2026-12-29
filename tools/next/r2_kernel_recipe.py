"""Generate a self-contained second board kernel recipe using the exact published base."""
from pathlib import Path
import sys,hashlib,shutil
def make(src,output):
    if output.exists():raise FileExistsError(output)
    original=(src/'rebuild12_kernel.py').read_bytes()
    if hashlib.sha256(original).hexdigest()!='c50a46e37261ae52a6abc9d1af1841005efca82fd9167bf358d7f2971f41e660':raise ValueError('original kernel recipe')
    output.mkdir(parents=True)
    shutil.copyfile(src/'sid_board.sh',output/'sid_board.sh')
    text=original.decode().replace('and two patches','and four patches').replace('rebuild12_kernel.py','rebuild_r2.py')
    anchor='        env=os.environ.copy()'
    insert="""        versions={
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
"""
    if text.count(anchor)!=1:raise ValueError('anchor')
    text=text.replace(anchor,insert+anchor).replace("result={'base':","result={'patches':versions,'base':")
    (output/'rebuild_r2.py').write_text(text,encoding='utf8')
if __name__=='__main__':make(*[Path(p) for p in sys.argv[1:]])
