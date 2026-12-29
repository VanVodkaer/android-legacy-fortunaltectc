"""Install a matched CPU composition pair only in the private QEMU vendor tree."""
import os,shutil,json,subprocess as sp
from pathlib import Path
from policy import sha,ok
from virt_tree import batch
service='android.hardware.graphics.composer@2.1-service'
original='3f0ceb6675424940c50bf41ca7a01107f9575d6e061267aa9f49908fa5b9a808'
builds={'04':'a0c734893af36b3054fe9f3815300a5ccd6639a1203cc329693518c2c8ef4b54'}
builds['05']='f126e52aa08f8dca2c2234ef82811e359184cb7eed17dbc60c46024f80894687'
def install(v,dest,n):
    root=Path(os.environ['SC'])/'composer13'/('test'+n)
    manifest=root/'modules.json'
    ok(n in builds and sha(manifest)==builds[n],'composer manifest')
    modules=json.loads(manifest.read_text())
    ok(set(modules)==set(['64/gralloc.default.so','32/gralloc.default.so','64/'+service]),'module list')
    allowed={'liblog.so','libsync.so','libhardware.so','libcutils.so','libc++.so','libc.so','libdl.so','libm.so'}
    for name,entry in modules.items():
        abi,lib=name.split('/')
        source=root/('arm'+abi)/lib
        target=v/('bin' if lib==service else 'lib64' if abi=='64' else 'lib')/'hw'/lib
        ok(sha(source)==entry['sha256'] and source.stat().st_size==entry['size'],name)
        ok(target.is_file() and target.resolve()==target,name)
        if lib==service:ok(sha(target)==entry['original']==original,lib)
        else:ok(set(entry['needed'])<=allowed,name)
        shutil.copyfile(source,target)
    shutil.copyfile(manifest,dest/'composer.json')
def postcheck(disk,dest):
    modules=json.loads((dest/'composer.json').read_text())
    for k,d in modules.items():
        abi,name=k.split('/')
        path=('/bin' if name==service else '/lib64' if abi=='64' else '/lib')+'/hw/'+name
        label=next(batch(disk,['ea_get -V '+path+' security.selinux'])).rstrip('\0')
        labels={'u:object_r:same_process_hal_file:s0'}
        if name==service:labels={'u:object_r:hal_graphics_composer_default_exec:s0'}
        ok(label in labels,(path,label))
        from policy import get
        import hashlib
        ok(hashlib.sha256(get(disk,path)).hexdigest()==d['sha256'],path)
        print('display',path,label)

