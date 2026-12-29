"""Verify the saved release without connecting to a handset. Python 3.9+."""
from pathlib import Path
import hashlib,json,sys,re,zipfile
def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(f):
    h=hashlib.sha256()
    while True:
        b=f.read(1024*1024)
        if not b:return h.hexdigest()
        h.update(b)
def verify(base):
    base=Path(base).resolve()
    manifest=base/'SHA256SUMS.txt'
    require(manifest.is_file() and not manifest.is_symlink(),'Missing SHA256SUMS.txt')
    known=set()
    for l in manifest.read_text(encoding='utf-8-sig').splitlines():
        key,name=l.split('  ',1)
        p=base/name
        require(re.fullmatch('[0-9a-f]{64}',key) and name not in known and
            not p.is_symlink() and p.resolve().is_relative_to(base) and p.is_file(),name)
        with p.open('rb') as f:require(sha(f)==key,name)
        known.add(name)
    for folder in ('Packages','Apps'):
        for p in (base/folder).iterdir():
            require(p.relative_to(base).as_posix() in known,'unlisted '+p.name)
    tested=json.loads((base/'Verification/tested.json').read_text(encoding='utf-8'))
    device=json.loads((base/'Verification/installation.json').read_text(encoding='utf-8'))
    rom=base/'Packages'/tested['zip']
    require(tested['rom']=='77bad748bad3bc4d503186e32bd7111893b5b9316507be328e9d084d5449e945' and
        tested['system']=='b1f67c95a1eb0cbcd5b544968aee13326dfa2974990e764f4e0c27fd38772c42' and
        tested['boot']=='0fff5baefe8059d465075182f20b183ea56e750dbbbb415f0d3197a8ce599580' and
        tested['tests']==38 and tested['boot_match_skips_write'] and rom.stat().st_size==576412935,'release')
    with rom.open('rb') as f:require(sha(f)==tested['rom'],'complete archive')
    with zipfile.ZipFile(rom) as z:
        require(len(z.namelist())==4 and z.getinfo('system.img').file_size==1468006400,'members')
        for key,entry in [('system','system.img'),('boot','boot.img'),('installer','META-INF/com/google/android/update-binary')]:
            with z.open(entry) as f:require(sha(f)==tested[key],entry)
        z.read('META-INF/com/google/android/updater-script')
    require(all(tested[k]==device[k] for k in ('boot','system','rom')) and
        not any(device[k] for k in ('data_wipe','boot_written','recovery_written')),'installation')
    print('OK',len(known),'files. SM-G5309W R11.4 Lite ZIP, system, boot and updater verified.')
    print(tested['rom'])
if __name__=='__main__':verify(Path(__file__).parent)

