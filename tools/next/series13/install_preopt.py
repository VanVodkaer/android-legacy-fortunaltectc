"""Copy only the matched .odex/.vdex products of two independent Android 13 host builds."""
from pathlib import Path
from policy import ok,sha
import os,shutil,json
def install(vendor,dest,pair):
    from preopt import root,targ
    ok(pair in ('0405','0607'),'preopt version')
    src=root/('build'+pair[:2])
    check=root/('build'+pair[2:])
    meta=src/'report.json'
    ok(sha(meta)==sha(check/'report.json'),'compiler manifests differ')
    if pair=='0405':
        ok(sha(meta)=='b26f9bf7a2ad0edeab7a8612dc05e34a5b75e1ede1df71446b9579993e7b85e7','preopt manifest')
    apps=json.loads(meta.read_text())
    ok(set(apps)==set(targ),'package names')
    total=0
    for name,r in apps.items():
        base=vendor/'app'/name
        abi=r['abi']
        ok(abi==('arm' if name.endswith('32') else 'arm64'),'preopt ISA')
        ok(sha(base/(name+'.apk'))==r['apk'],'apk match '+name)
        ok(set(r['files'])=={name+'.odex',name+'.vdex'},'app files')
        destdir=base/'oat'/abi
        destdir.mkdir(parents=True)
        for fn,(size,h) in r['files'].items():
            path=Path(name)/'oat'/abi/fn
            ok(sha(src/path)==sha(check/path)==h,'prebuilt pair')
            b=(src/path).read_bytes()
            ok(len(b)==size and b[:4]==(b'vdex' if fn.endswith('.vdex') else b'\x7fELF'),'prebuilt type')
            if fn.endswith('.odex'):
                ok(int.from_bytes(b[18:20],'little')==(40 if abi=='arm' else 183),'machine')
            with (destdir/fn).open('xb') as f:f.write(b)
            total+=size
    shutil.copyfile(meta,dest/'preopt.json')
    print('preoptimized',len(apps),'apps',total,'bytes')

