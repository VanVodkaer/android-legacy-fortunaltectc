"""Recreate common version metadata for our own ctcvirt64 Android 12L product.
Use the pinned Kati rules in a new staging tree, never touching a handset.
"""
from pathlib import Path
import hashlib,re,sys,json,os,shutil,subprocess as sp,difflib
def check(c,k):
    if not c:raise ValueError(k)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def props(p):
    return {x.split('=',1)[0]:x.split('=',1)[1] for x in p.read_text().splitlines() if '=' in x and not x.startswith('#')}
dev=Path('out/target/product/ctcvirt64')
builds=['build.prop','vendor/build.prop','product/etc/build.prop','system_ext/etc/build.prop']
version='ctcvirt64.r3.20261227'
makeid='CTC-Lab/lineage_ctcvirt64/ctcvirt64:12/SQ3A.220705.004/'+version+':userdebug/test-keys'
date='1798307064'
def prepare(lab,recipe,new):
    check(os.getuid()!=0 and not new.exists() and not new.is_symlink(),new)
    old=lab/'a53-product'
    known={'commands':'f723147a8f5a18057b2a7fd88b840568c49baf367f9970906adfa84149254af0','buildinfo':'e5362d7be22ad52d4a202e1dff50b44f7fc9adbf46e5fe50a164c19eb8752bb7'}
    commands=[]
    for k in ['buildinfo','commands']:
        check(sha(recipe/k)==known[k],k)
        commands+=(recipe/k).read_text().splitlines()
    check(len(commands)==5 and all(s.startswith('/bin/bash -c ') and '../' not in s for s in commands),'generated Android commands')
    new.mkdir()
    objinfo=dev/'obj/PACKAGING/system_build_prop_intermediates/buildinfo.prop'
    inputs={}
    for short in [Path('build/make/tools/buildinfo.sh'),Path('build/make/target/board/go_defaults.prop'),
                 Path('build/make/target/board/go_defaults_common.prop'),Path('out/soong/api_fingerprint.txt'),
                 Path('out/host/linux-x86/bin/post_process_props'),dev/'obj/ETC/android_info_prop_intermediates/android_info.prop']:
        p=old/short if short.parts[0]=='out' else lab/'los19'/short
        if (old/'overlay'/short).is_file():p=old/'overlay'/short
        check(p.is_file(),p)
        (new/short).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,new/short)
        if short.name in ['post_process_props','buildinfo.sh']:(new/short).chmod(0o755)
        inputs[str(short)]=sha(p)
    for p,s in [(dev/'build_fingerprint.txt',makeid),('out/build_date.txt',date),('out/soong/build_number.txt',version)]:
        (new/p).parent.mkdir(parents=True,exist_ok=True)
        (new/p).write_text(s+'\n')
    for p in [objinfo]+[dev/'system'/name for name in builds]:(new/p).parent.mkdir(parents=True,exist_ok=True)
    env=dict(PATH='/usr/bin:/bin',LANG='C.UTF-8',LC_ALL='C.UTF-8',TZ='Asia/Shanghai',BUILD_USERNAME='ctc',BUILD_HOSTNAME='lab',HOME=str(new.resolve()),USER='ctc')
    for line in commands:sp.run(['/bin/bash','-e','-c',line],check=True,env=env,cwd=new)
    data={'profile':version,'fingerprint':makeid,'epoch':int(date),'rules':known,'inputs':inputs,'files':{}}
    good=re.compile(r'ro\.(?:(?:system|vendor|system_ext|product)\.)?build\.(date(?:\.utc)?|fingerprint|version\.incremental|display\.id|description|host|user)$')
    for name,tag in zip(builds,['system','vendor','product','system_ext']):
        p=dev/'system'/name
        dest=new/p
        orig=old/p
        a=props(orig);b=props(dest)
        changed=[k for k in sorted(set(a)|set(b)) if a.get(k)!=b.get(k)]
        info={'source':sha(orig),'output':sha(dest),'changes':changed}
        data['files'][name]=info
        prefix='ro.'+tag+'.build.'
        print(name,len(changed),'changes',','.join(k for k in changed if not good.fullmatch(k)))
        check(b.get(prefix+'fingerprint')==makeid and b.get(prefix+'version.incremental')==version and b.get(prefix+'date.utc')==date,'wrong partition '+tag)
        check(all(good.fullmatch(k) for k in changed),'unexpected changes')
        check(not any(k.startswith(('ro.build.version.security_patch','ro.build.tags')) for k in changed),'build attributes')
    (new/'rebuilt.json').write_text(json.dumps(data,sort_keys=True,indent=2)+'\n')
    print('All four Android build metadata files generated from one Kati build ID')
if __name__=='__main__':prepare(*map(Path,sys.argv[1:]))
