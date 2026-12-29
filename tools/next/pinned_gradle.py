"""Fetch the small host-only metalava closure at the same pinned revision, during the large repo sync."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import json,hashlib,base64,subprocess as sp,time,re,zipfile,os
lab=Path(os.environ['LAB'])
base=lab/'src/metalava-only/gradle-plugin'
rev=next(s.split()[2] for s in (lab/'src/lineage/pinned-aosp.txt').read_text().splitlines() if s.endswith('\tprebuilts/gradle-plugin'))
assert re.fullmatch('[a-f0-9]{40}',rev)
def fetch(rel,kind):
    u=f'https://android.googlesource.com/platform/prebuilts/gradle-plugin/+/{rev}/{rel}?format={kind}'
    for i in range(3):
        try:
            raw=sp.check_output(['curl','--silent','--fail','--location','--max-time','140','--connect-timeout','10',u])
            if kind=='JSON':return json.loads(raw[4:])
            return base64.b64decode(raw,validate=True)
        except Exception:
            if i==2:raise
            time.sleep(i+2)
def check(rel):
    path=base/rel
    assert path.resolve().is_relative_to(base)
    folder=Path(rel).parent.as_posix()
    if folder=='.':folder=''
    else:folder+='/'
    data=fetch(folder,'JSON')
    blob=next(o['id'] for o in data['entries'] if o['type']=='blob' and o['name']==path.name)
    body=path.read_bytes() if path.exists() else fetch(rel,'TEXT')
    assert hashlib.sha1(('blob '+str(len(body))+'\0').encode()+body).hexdigest()==blob,rel
    path.parent.mkdir(parents=True,exist_ok=True)
    if not path.exists():path.write_bytes(body)
    if path.suffix=='.jar':
        with zipfile.ZipFile(path) as j:assert j.testzip()==None
    print('PASS',path.name,len(body),flush=True)
    return (rel,blob)
bp=check('Android.bp')
lst=re.findall('"([^"]+\\.jar)"',(base/'Android.bp').read_text())
assert len(lst)==13
with ThreadPoolExecutor(max_workers=5) as pool:
    ok=list(pool.map(check,lst))
(lab/'src/metalava-closure.json').write_text(json.dumps({'rev':rev,'blobs':dict([bp]+ok)},indent=2)+'\n')

