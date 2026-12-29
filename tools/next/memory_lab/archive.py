"""Record only aggregate metrics and synthetic Android tests, never the entire serial stream."""
from pathlib import Path
import hashlib,json,shutil
from memory_lab.stats import read,check,sha,counters,validate_run
def put(f,p):
    check(f.is_file() and not f.is_symlink() and not p.exists() and not p.is_symlink(),f)
    p.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(f,p)
    check(sha(f)==sha(p),f)
def dump(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf8',newline='\n') as f:
        json.dump(data,f,indent=2,ensure_ascii=False,sort_keys=True)
        f.write('\n')
def archive(run,guest,setup,d,enabled,base=False,expected_aac_error=False):
    d.mkdir(parents=True)
    put(setup,d/'setup.json')
    put(guest,d/'guest.json')
    for f in ['checked.json','identity.txt','memory.txt','codec.txt']:put(run/f,d/f)
    dump(d/'boot.json',counters(run/'console.log'))
    data=validate_run(d,enabled,base,expected_aac_error)
    dump(d/'metrics.json',data)
    return data

