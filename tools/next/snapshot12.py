"""Create a complete post-sync overlay and test it against both base and final file sets."""
import difflib,shutil,subprocess as sp,tempfile,json,os,re
from pathlib import Path
from xml.etree import ElementTree as ET
from replay12 import replay,digest,check
lab=Path(os.environ['LAB']).resolve()
root=lab/'los19'
mods=lab/'android12-mods'
here=Path(__file__).resolve().parent
def capture(dest):
    dest.mkdir(parents=True,exist_ok=False)
    checkout=dest/'overlay'
    checkout.mkdir()
    manifest=dest/'all-source-commits.xml'
    shutil.copyfile(mods/manifest.name,manifest)
    tree=ET.parse(manifest)
    projects={p.attrib['path']:p.attrib['revision'] for p in tree.findall('project')}
    check(len(projects)==len(tree.findall('project')) and len(projects)>=1000,'project records')
    check(all(re.fullmatch('[0-9a-f]{40}',h) for h in projects.values()),'unpinned revision')
    records=json.loads((mods/'edits.json').read_text())
    files={}
    for n,(before,after) in records.items():
        src=mods/'base'/n
        check(digest(src)==before and digest(root/n)==after,'stale patch map '+n)
        files[n]=src if src.stat().st_size else None
    def inventory(d):
        return {p.relative_to(d).as_posix():p for p in d.rglob('*') if
                '.git' not in p.parts and p.is_file() and not p.is_symlink()}
    for base in ['device/samsung/fortunaltectc','vendor/samsung/fortunaltectc']:
        d=root/base
        check(not any(p.is_symlink() for p in d.rglob('*')),'unexpected product symlink')
        for n,f in inventory(d).items():files[base+'/'+n]=None
    for name in ['msm8916-common','gprimelte-common']:
        base='device/samsung/'+name
        d=root/base
        initial=inventory(lab/'android12'/('android_device_samsung_'+name))
        final=inventory(d)
        check(initial.keys()<=final.keys(),'unexpected common file deletion')
        for n,p in final.items():
            if n not in initial or digest(initial[n])!=digest(p):
                files[base+'/'+n]=initial.get(n)
    check('device/samsung/msm8916-common/configs/wifi/WCNSS_qcom_wlan_nv.bin' in files,'board NV')
    check('device/samsung/gprimelte-common/init/init_gprimelte.cpp' in files,'init')
    check('vendor/samsung/fortunaltectc/fortunaltectc-vendor.mk' in files,'proprietary module')
    payload={'product':'lineage_fortunaltectc-userdebug','manifest_sha256':digest(manifest),
        'project_count':len(projects),'files':{}}
    patch=[]
    with tempfile.TemporaryDirectory(dir=lab) as td:
        test=Path(td)/'tree'
        (test/'build/make/core').mkdir(parents=True)
        for n,b in sorted(files.items()):
            f=root/n
            check(f.is_file() and f.resolve()==f and not f.is_symlink(),'not regular '+n)
            if b:
                (test/n).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(b,test/n)
            content=f.read_bytes()
            # The product payload has no user data, logcat, host credentials or test inputs.
            check('/data/misc/' not in n and not n.endswith(('.pem','.pk8','.p12','.jks','.log')),'forbidden artifact '+n)
            if not b'\0' in content:
                check(not any(s in content for s in (b'/mnt/c/',b'/home/',b'PRIVATE KEY-----')),'host-specific text '+n)
            item=checkout/n
            item.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(f,item)
            perm=0o755 if f.stat().st_mode&0o111 else 0o644
            item.chmod(perm)
            payload['files'][n]={'before':digest(b) if b else None,'after':digest(item),'mode':perm,'size':len(content)}
            if b is None or b'\0' in content or b'\0' in b.read_bytes():continue
            a=b.read_bytes().decode().splitlines(keepends=True)
            z=content.decode().splitlines(keepends=True)
            for line in difflib.unified_diff(a,z,'a/'+n,'b/'+n):
                patch.append(line)
                if not line.endswith('\n'):patch.append('\n\\ No newline at end of file\n')
        (dest/'payload.json').write_text(json.dumps(payload,indent=2)+'\n')
        (dest/'modified-text-files.diff').write_bytes(''.join(patch).encode())
        for n in ['replay12.py','build_los.sh']:
            shutil.copyfile(here/n,dest/n)
        replay(dest,test,True)
        replay(dest,root)
        # Confirm that a different preexisting file is detected before any other change.
        n='device/samsung/fortunaltectc/BoardConfig.mk'
        (test/n).write_text('# intentionally unrelated local edit\n')
        try:replay(dest,test,True)
        except ValueError as err:check('local edits' in str(err),err)
        else:raise RuntimeError('conflicting test edit not detected')
    print('Overlay verified, projects',len(projects),'entries',len(files),'prior files',
          sum(b is not None for b in files.values()),'total bytes',sum(r['size'] for r in payload['files'].values()))
    return payload
if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=lab) as t:capture(Path(t)/'source')

