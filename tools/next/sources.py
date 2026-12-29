#!/usr/bin/env python3
"""Prepare a shallow, pinned Android 12L source tree with no changes to git configuration."""
import os, re, sys, time, shutil, subprocess, json, concurrent.futures, tempfile
from pathlib import Path
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
LAB=Path(os.environ['LAB']).resolve()
META=LAB/'src/lineage'
ROOT=LAB/'los19'
STATE=LAB/'checkout'
TMP=LAB/'incoming'
for path in (STATE,ROOT,TMP):path.mkdir(exist_ok=True)
os.environ.update(GIT_TERMINAL_PROMPT='0',GIT_LFS_SKIP_SMUDGE='1',LC_ALL='C')
MANIFEST=META/'upstream'
AOSP_TAG='android-12.1.0_r22'
GH_TAG='lineage-19.1'
PINS={line.split('\t')[1]:line.split()[2] for line in (META/'pinned-aosp.txt').read_text().splitlines()}
UT='https://mirrors.ustc.edu.cn/aosp/'
TH='https://mirrors.tuna.tsinghua.edu.cn/git/AOSP/'
GO='https://android.googlesource.com/'
GH='https://github.com/'
def get_projects():
    ret={}
    for xml in [MANIFEST/'default.xml',MANIFEST/'snippets/lineage.xml',LAB/'src/msm8916_s.xml']:
        for p in ET.parse(xml).findall('project'):
            path=p.get('path')
            if 'notdefault' in p.get('groups','') or path in ('hardware/qcom/audio',) and xml==MANIFEST/'default.xml':continue
            aosp=p.get('remote')=='aosp'
            rev=p.get('revision',AOSP_TAG if aosp else GH_TAG)
            rev=re.sub('^refs/(tags|heads)/','',rev)
            name=p.get('name')
            assert re.fullmatch(r'[.a-zA-Z0-9_+/-]+',path) and '..' not in path and not path.startswith('/')
            ret[path]={'path':path,'name':name,'rev':rev,'aosp':aosp,'sha':PINS.get(path) if aosp and rev==AOSP_TAG else None,'links':[(e.tag,e.get('src'),e.get('dest')) for e in p if e.tag in ('linkfile','copyfile')]}
    ret['hardware/qcom-caf/common']['links'].append(('linkfile','os_pickup.mk','hardware/qcom-caf/msm8916/Android.mk'))
    return ret
def skip(path):
    return any(re.search(p,path) for p in (
        r'^prebuilts/.*/(darwin|windows)-',r'^prebuilts/(checkstyle|devtools|eclipse|emulator|android-emulator|android-studio|ndk/old|gdb|gradle-plugin|python/darwin|go/darwin)(/|$)',
        r'^prebuilts/gcc/[^/]+/(mips|mips64|x86|x86_64)/',r'^kernel/prebuilts/',r'^device/google/(cuttlefish_prebuilts|atv)$',r'^test/(vts-testcase|vts-testcase.*|framework)/',
        r'^platform_testing$',r'^cts$',r'^developers/',r'^external/(chromium-libpac-fuzzers|llvm-project|libcxxabi_test)/',
        r'^tools/(studio|idea|adt/idea|external)/',r'^packages/apps/GcamGo$',r'^android$',r'^hardware/qcom-caf/(sm[89]|msm89(53|96|98)|sdm845)/',
    ))
def key(q):return STATE/(q['path'].replace('/','@')+'.json')
def yes(q):return key(q).is_file() and (ROOT/q['path']).is_dir()
def when():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def cmd(args,dir,seconds=1500):
    proc=subprocess.run(args,cwd=dir,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=seconds)
    s=proc.stdout.decode('utf8','replace').strip()
    if proc.returncode: raise RuntimeError(str(proc.returncode)+' '+s[-380:])
    return s
def event(q,*s):print(when(),q['path'],*s,flush=True)
def download(q):
    if yes(q):return True
    dest=ROOT/q['path']
    if dest.exists() or dest.is_symlink():
        event(q,'EXISTING DIRECTORY - left untouched')
        return False
    if q['name'].startswith('Gabboxl/'):
        event(q,'SEPARATE tree')
        return True
    # Keep space for other host programs and compiler intermediates.
    if shutil.disk_usage('/mnt/c').free<100*2**30 or shutil.disk_usage(LAB).free<105*2**30:
        event(q,'SPACE stop');return False
    began=time.time()
    if q['aosp']:
        mirrors=[UT,TH,GO,UT] if os.environ.get('MIRROR','ustc')!='goog' else [GO,UT,TH,GO]
    else:mirrors=[GH,GH,GH]
    for attempt,base in enumerate(mirrors):
        if attempt: time.sleep(2*attempt)
        try:
            with tempfile.TemporaryDirectory(dir=TMP,prefix=q['path'].replace('/','-')[:45]+'-') as sub:
                d=Path(sub)
                repo=q['name']+('.git' if base==GH else '')
                url=base+repo
                git=['git','-c','http.version=HTTP/1.1','-c','http.lowSpeedLimit=8192','-c','http.lowSpeedTime=120','-c','pack.threads=1','-c','core.autocrlf=false','-c','advice.detachedHead=false']
                event(q,'FETCH',base)
                # Only temporary shallow repositories. No history is retained in the product tree.
                tree=d/'tree'
                commit=bool(re.fullmatch('[a-f0-9]{40}',q['rev']))
                if commit:
                    cmd(git+['init','--quiet','tree'],d)
                    cmd(git+['fetch','--quiet','--depth=1','--no-tags',url,q['rev']],tree)
                else:
                    cmd(git+['clone','--no-local','--no-checkout','--no-tags','--depth=1','--single-branch','--quiet','--branch',q['rev'],url,'tree'],d,seconds=6400 if q['path'].startswith('prebuilts/') else 3600)
                head=cmd(git+['rev-parse','FETCH_HEAD' if commit else 'HEAD'],tree)
                if commit and head!=q['rev']:raise RuntimeError('revision differs')
                if q['sha'] and head!=q['sha']: raise RuntimeError('AOSP superproject differs '+head+' != '+q['sha'])
                cmd(git+['read-tree',head],tree,seconds=240)
                cmd(git+['checkout-index','--all'],tree,seconds=1600)
                size=int(cmd(['du','-sb','.git'],tree).split()[0])
                (tree/'.git').rename(d/'git')
                assert not dest.exists()
                dest.parent.mkdir(parents=True,exist_ok=True)
                tree.rename(dest)
                key(q).write_text(json.dumps({**q,'sha':head,'remote':url,'git_bytes':size,'time':when()},indent=2)+'\n')
                event(q,'OK',head[:9],size,int(time.time()-began))
                return True
        except Exception as e:event(q,'RETRY',str(e).replace('\n',' ')[:420])
    event(q,'FAILED')
    return False

def priority(q):
    path=q['path']
    initial=['build/make','build/soong','build/blueprint','vendor/lineage','system/core','bionic','art','frameworks/base','packages/modules/Connectivity','system/bpf','system/netd','device/samsung/qcom-common','hardware/samsung','hardware/qcom-caf/common','hardware/qcom-caf/msm8916/audio','hardware/qcom-caf/msm8916/display','hardware/qcom-caf/msm8916/media','prebuilts/build-tools','prebuilts/go/linux-x86','prebuilts/jdk/jdk11','prebuilts/clang-tools/linux-x86','prebuilts/clang/host/linux-x86','system/sepolicy','system/libhidl','system/libbase','hardware/interfaces','libcore']
    if path in initial:return initial.index(path)
    return (70 if path.startswith('prebuilts/') else 75 if path.startswith('external/') else 50)
def run():
    ps=get_projects()
    paths=[q for path,q in ps.items() if not skip(path)]
    if len(sys.argv)>1:
        if sys.argv[1]=='status':
            remain=[q['path'] for q in paths if not yes(q) and not q['name'].startswith('Gabboxl/')]
            done=list(STATE.glob('*.json'))
            print('verified',len(done),'remaining',len(remain),'git MiB',sum(json.loads(f.read_text()).get('git_bytes',0) for f in done)//2**20,'skipped',len(ps)-len(paths))
            print('next',','.join(remain[:9]));return
        if sys.argv[1]=='list':
            print('skipped',[path for path in ps if skip(path)]);print('projects',len(paths));return
        paths=[ps[x] for x in sys.argv[1:]]
    todo=[q for q in sorted(paths,key=priority) if not yes(q) and not q['name'].startswith('Gabboxl/')]
    print('start',when(),len(todo),flush=True)
    with concurrent.futures.ThreadPoolExecutor(int(os.environ.get('THREADS','6'))) as pool:
        results=list(pool.map(download,todo))
    errors=[t['path'] for t,r in zip(todo,results) if not r]
    print('finish',when(),sum(results),'failures',len(errors),errors[:24],flush=True)
    if errors:sys.exit(2)
if __name__=='__main__':run()

