# SPDX-License-Identifier: Apache-2.0
"""Create an isolated upper source tree for build_cam12.sh. No checkout mutation."""
from pathlib import Path
import os,sys,re,json,hashlib,subprocess as sp,shutil
here=Path(__file__).resolve().parent
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def check(x,msg):
    if not x:raise ValueError(msg)
def stage(src,root):
    root=root.resolve()
    check(not root.exists() and os.getuid()!=0 and src.is_dir() and not src.is_symlink(),'fresh source view')
    catalog=json.loads((here/'hal1-19.1.json').read_text())
    patch=here/'hal1-19.1.patch'
    check(sha(patch)==catalog['patch_sha256'],'patch integrity')
    root.mkdir(mode=0o700)
    files=catalog['files']
    check(len(files)==64,'port manifest')
    for name,expected in files.items():
        check(re.fullmatch(r'(?:hardware|frameworks|external)/[a-zA-Z_0-9./@-]+',name) and '..' not in name,'relative path')
        original=src/name
        check(original.resolve()==original and not original.is_symlink(),'source must be plain')
        if expected['before'] is None:
            check(not original.exists(),'new file: '+name)
        else:
            check(original.is_file() and sha(original)==expected['before'],'old sources: '+name)
            (root/name).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(original,root/name)
    # Do not discover a repository outside the private build directory.
    env=dict(os.environ,GIT_CEILING_DIRECTORIES=str(root.parent),GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL='/dev/null')
    sp.run(['git','apply','--whitespace=nowarn',str(patch)],cwd=root,env=env,check=True)
    check(not any(x.is_symlink() for x in root.rglob('*')),'source links')
    check({str(x.relative_to(root)) for x in root.rglob('*') if x.is_file()}==set(files),'source list')
    for name,x in files.items():
        check(sha(root/name)==x['after'],'modified source '+name)
    print('Verified isolated source tree',len(files),'files',sha(patch))
if __name__=='__main__':
    stage((Path(os.environ['LAB'])/'los19').absolute(),Path(os.environ['CTC_CAM_WORK'])/'port1')
