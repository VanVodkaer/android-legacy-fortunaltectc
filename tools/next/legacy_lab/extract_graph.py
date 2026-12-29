"""Extract only pre-existing Android 12L module rules, without changing either original build."""
import os,sys,hashlib,re,json
from pathlib import Path
base=Path(os.environ['LAB'])
area=base/'abi-dual/older'
stock=base/'a53-product'
tree=base/'los19'
a64='android_arm64_armv8-a_cortex-a53'
a32='android_arm_armv8-a_cortex-a53'
def check(ok,msg):
    if not ok: raise ValueError(msg)
def sha(f):
    with f.open('rb') as u:return hashlib.file_digest(u,'sha256').hexdigest()
def extract(names,target):
    src=stock/'out/soong/build.ninja'
    check(os.getuid()!=0 and not target.exists() and target.resolve().is_relative_to(area),'output')
    target.mkdir()
    chunks=0
    header=b''
    count=0
    files={}
    # Split on a marker at the start of each Soong module. Do not load the whole graph into memory.
    delim=b'\n# Module:  '
    carry=b''
    h=hashlib.sha256()
    with src.open('rb') as inp:
        while True:
            data=inp.read(8*1024**2)
            h.update(data)
            parts=(carry+data).split(delim)
            carry=parts.pop() if data else b''
            for b in parts:
                if not count:
                    header=b
                    check(b'rule g.cc.cc\n' in header and len(header)<5000000,'invalid head')
                else:
                    name=b.partition(b'\n')[0].decode()
                    if name in names:
                        variant=b.split(b'\n',2)[1].split(b':',1)[1].strip().decode()
                        if variant.startswith((a64,a32)):
                            check(re.fullmatch('[a-zA-Z0-9_.+-]+',name+variant),name)
                            item=name+'--'+variant+'.ninja'
                            check(item not in files,item)
                            text=delim+b
                            (target/item).write_bytes(text)
                            files[item]=hashlib.sha256(text).hexdigest()
                count+=1
            if not data:break
    (target/'header.ninja').write_bytes(header)
    files['header.ninja']=sha(target/'header.ninja')
    (target/'info.json').write_text(json.dumps(dict(sha256=h.hexdigest(),files=files),indent=2,sort_keys=True)+'\n')
    print('streamed', count,'modules. extracted',len(files),h.hexdigest())
    print('Missing:',sorted(set(names)-set(i.split('--')[0] for i in files)))
if __name__=='__main__':
    extract(set(sys.argv[2:]),area/sys.argv[1])

