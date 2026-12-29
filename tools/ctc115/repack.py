"""Generate all three installers from the independently verified boot and system payloads."""
from pathlib import Path
import sys,json,subprocess as sp,zipfile
import package11 as pkg
from unpack_system import digest
from bootimage import require,sha256
def main(dst,rel):
    old='SM-G5309W-R11.2-BOOT-ONLY-Magisk311.zip'
    with zipfile.ZipFile(dst/'inputs'/old) as z: prior=z.read('boot.img')
    current=(dst/'new-with-manager.img').read_bytes()
    pkg.R=dst/'system/build/r114'
    out={}
    for tag in ('HW1-RestoreLite','HW1-Install','full'):
        report=json.loads((rel/'Verification'/(tag+'.json')).read_bytes())
        source=rel/'Source/HW1'/tag
        build=dst/('zip-'+tag)
        build.mkdir(exist_ok=True)
        im=prior if tag=='HW1-RestoreLite' else current
        require(sha256(im)==report.get('to',report.get('boot')),'boot')
        (build/'boot.img').write_bytes(im)
        exe=pkg.compile_updater(build,(source/'update.c').read_text(),(source/'payload.h').read_text())
        require(sha256(exe)==report['installer'],'updater')
        path=pkg.archive(build,report['zip'],exe,tag=='full')
        require(digest(path)==report['sha256'] and path.stat().st_size==report['bytes'],'full archive')
        sp.run([build/'updater/host/install-release','--verify-zip',path],check=True)
        out[path.name]=digest(path)
        print('PASS archive identical',path.name,flush=True)
    (dst/'rebuilt.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':main(*[Path(x) for x in sys.argv[1:]])
