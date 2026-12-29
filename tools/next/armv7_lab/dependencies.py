"""Check for runtime clients before omitting optional generic SoundTrigger adapters.
All paths come from the two known local images. No device and no code execution from the image.
"""
from pathlib import Path
import sys,re,hashlib,json,subprocess as sp,tempfile
from vendor_lab.proof import check,sha,read,dump
from guest import guest,board,stock,declarations,manifest
from raw_ext4 import Ext4
prefix='/system/vendor/lib/hw/'
targets=tuple(prefix+'android.hardware.soundtrigger@2.'+str(i)+'-impl.so' for i in range(4))
def inspect(f,index):
    check(sha(f)=={'guest':guest,'board':board}[index],'input')
    items=read(stock/(index+'.json'))
    check(items['counts']['shared']==0,'shared')
    rows=items['rows']
    check(set(n for n in rows if re.search(r'/hw/android.hardware.soundtrigger.*-impl\.so$',n))==set(targets),'adapters')
    check(not any('/sound_trigger.primary.' in n for n in rows),'real HAL present')
    e=Ext4(f)
    declarations(e.read(manifest))
    found={}
    elf=0;total=0
    for p,r in rows.items():
        if 'sha256' not in r:continue
        total+=1
        proc=sp.run(['debugfs','-R','cat <'+str(r['ino'])+'>',f],capture_output=True,check=True)
        data=proc.stdout
        check(not proc.stderr.splitlines()[1:] and hashlib.sha256(data).hexdigest()==r['sha256'],p)
        native=data.startswith(b'\x7fELF')
        elf+=int(native)
        refs=[Path(q).name for q in targets if Path(q).name.encode() in data]
        if not refs:continue
        item=dict(strings=refs,ELF=native)
        if native:
            with tempfile.NamedTemporaryFile() as t:
                t.write(data);t.flush()
                dt=sp.check_output(['readelf','-dW',t.name],text=True)
                item['depends']=[n for n in re.findall(r'\(NEEDED\).*?\[([^\]]+)\]',dt) if n in refs]
        found[p]=item
    check(total==items['counts']['files'] and total>=3000,'files')
    outside={p:v for p,v in found.items() if p not in targets}
    return dict(image=sha(f),scanned=total,elf=elf,hits=found,external=outside,shared=0,
                files={n:rows[n]['sha256'] for n in targets},primaries=[n for n in rows if '/sound_trigger.' in n])
if __name__=='__main__':
    d=Path(sys.argv[1]);d.mkdir()
    for name,raw in zip(('guest','board'),sys.argv[2:],strict=True):
        evidence=inspect(Path(raw),name)
        dump(d/(name+'.json'),evidence)
        print(name,evidence['scanned'],evidence['elf'],str(evidence['external'])[:300],flush=True)

