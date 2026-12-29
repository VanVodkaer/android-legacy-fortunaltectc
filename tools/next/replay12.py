"""Apply or check the self-contained overlay against the pinned, clean Android tree.

Does not contact a device or change the installed Android system. Invoke on Linux.
"""
from pathlib import Path
import argparse, hashlib, json, os, re, shutil, subprocess as sp, tempfile
from xml.etree import ElementTree as ET
def check(ok,text):
    if not ok:raise ValueError(text)
def digest(f):
    with f.open('rb') as src:return hashlib.file_digest(src,'sha256').hexdigest()
def rel(f):
    check(not f.is_absolute() and f.as_posix() not in ('','.','..') and
          not set(f.parts).intersection({'..','.git','.repo','out','__pycache__'}),f)
    return f
def safe(root,entry):
    f=root/rel(Path(entry))
    check(f.resolve()==f and not f.is_symlink(),f)
    return f
def projects(src,tree):
    xml=ET.parse(src/'all-source-commits.xml')
    p=xml.findall('project')
    check(len(p)>=1000,'incomplete source manifest')
    for item in p:
        sha=item.get('revision')
        relname=item.get('path')
        check(re.fullmatch('[0-9a-f]{40}',sha),relname)
        proj=safe(tree,relname)
        check(proj.is_dir() and (proj/'.git').exists(),'missing checkout '+relname)
        head=sp.check_output(['git','-C',proj,'rev-parse','HEAD'],text=True).strip()
        check(sha==head,'unpinned checkout '+relname)
    print('Pinned revisions verified:',len(p))
def replay(src,tree,apply=False):
    src,tree=src.resolve(),tree.resolve()
    check(tree.is_dir() and tree!=Path('/') and (tree/'build/make/core').is_dir(),'expected Android tree')
    data=json.loads((src/'payload.json').read_text())
    check(data['product']=='lineage_fortunaltectc-userdebug','wrong product')
    check(digest(src/'all-source-commits.xml')==data['manifest_sha256'],'wrong manifest')
    planned=[]
    for entry,info in sorted(data['files'].items()):
        new=safe(src/'overlay',entry)
        dest=safe(tree,entry)
        check(new.is_file() and digest(new)==info['after'],'bad source payload '+entry)
        check(info['mode'] in (0o644,0o755),'invalid file mode')
        check(not dest.exists() or dest.is_file(),'destination is not a regular file '+entry)
        state=digest(dest) if dest.exists() else None
        if state==info['after'] and bool(dest.stat().st_mode & 0o111)==bool(info['mode']&0o111):continue
        check(state is None or state==info['before'] or state==info['after'],'local edits or wrong revision: '+entry)
        check(state is not None or info['before'] is None,'upstream file missing: '+entry)
        planned.append((new,dest,info))
    if planned:check(apply,'different or missing files: '+str(len(planned))+' (use --apply on a clean checkout)')
    for new,dest,info in planned:
        dest.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as td:
            tmp=Path(td)/'entry'
            shutil.copyfile(new,tmp)
            tmp.chmod(info['mode'])
            check(digest(tmp)==info['after'],dest)
            tmp.replace(dest)
    print('Verified',len(data['files']),'files, updated',len(planned))
    if planned:replay(src,tree,False)
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('tree',type=Path)
    ap.add_argument('--apply',action='store_true',help='write only the known base files and new files')
    ap.add_argument('--check-projects',action='store_true',help='also check each repo checkout against its commit')
    a=ap.parse_args()
    src=Path(__file__).resolve().parent
    if a.check_projects:projects(src,a.tree.resolve())
    replay(src,a.tree,a.apply)
if __name__=='__main__':main()

