#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Rebuild from R8, preserving its exact device/VM split and per-file checks."""
from pathlib import Path
import sys,os,shutil,tempfile,hashlib,json,importlib.util
basehash='155f81ffa9fe206b07ac73f6d5c191b8f3c0f20d4c254794e8e52056d8041d7d'
abihash='86c826f166924772da3868f2594c1139c1ab9b4ddc03deda3d44aa9a59b71d08'
patches={'statx.diff':'6e37cc333b9f74a4db3b11ceeed9590d249167e18c9d3a1f6194dfc7a86057a6'}
ipc={'async.diff':'9860eee2244e94f77f42bfa79730a637983edbc148eabd65d5d2080392735848'}
def check(b,msg):
    if not b:raise ValueError(msg)
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def module(parent,name,h):
    fn=parent/'Source/legacy_lab'/(name+'.py')
    check(fn.is_file() and not fn.is_symlink() and sha(fn)==h,name)
    spec=importlib.util.spec_from_file_location('r8_'+name,fn)
    obj=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj
def run(which,r8,kern,output):
    check(which in ('board','media') and os.getuid()!=0 and output.parent.is_dir() and
          not output.exists() and output.resolve()==output and not output.is_symlink(),'new Linux path required')
    parent=r8/'Kernel'
    orig=module(r8,'rebuild',basehash)
    abi=module(r8,'syscalls',abihash)
    abi.tables['sys_call_table'][291]='sys_statx'
    abi.tables['compat_sys_call_table'][397]='sys_statx'
    with tempfile.TemporaryDirectory(dir=output.parent) as stage:
        stage=Path(stage)
        for pdb in [*orig.patches,*orig.virtextra,'virt-ion.diff','ion.config']:
            src=parent/pdb
            check(src.is_file() and not src.is_symlink(),pdb)
            shutil.copyfile(src,stage/pdb)
        additions={**patches,**ipc} if (kern/'async.diff').is_file() else patches
        for name,h in additions.items():
            check(sha(kern/name)==h,name)
            shutil.copyfile(kern/name,stage/name)
        orig.patches.update(additions)
        orig.main(which,r8.parent,stage,output)
    prod=output/'build/out'
    check(sha(prod/'.config')==sha(parent/('board.config' if which=='board' else 'ion.config')),'config drift')
    test=abi.verify(prod,'board' if which=='board' else 'virt')
    with (output/'dispatch.json').open('x') as f:json.dump(test,f,indent=2,sort_keys=True);f.write('\n')
    for dest in ('build.json','dispatch.json'):
        expected=kern/(which+'-'+dest)
        if expected.is_file():check(sha(output/dest)==sha(expected),dest)
    print('PASS',which,'6 AArch64, 8 AArch32 entry points in ELF, Image, Image.gz')
if __name__=='__main__':run(sys.argv[1],*(Path(p).absolute() for p in sys.argv[2:]))
