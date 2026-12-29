# SPDX-License-Identifier: GPL-2.0-only
"""Dedicated shutdown-only clean remount for the isolated lab. Never changes the source tree."""
from virt_partitions import *
def make(n,target):
    check(re.fullmatch('[0-9]{2}',n) and target in ('virt','board'),'profile')
    virt=target=='virt'
    out=W/(('vkernel' if virt else 'bkernel')+n)
    recipe=W/(('vrecipe' if virt else 'brecipe')+n)
    check(not out.exists() and not recipe.exists(),'existing run')
    recipe.mkdir()
    for name in r.patches:shutil.copyfile(r3/'recipe01'/name,recipe/name)
    if virt:
        name='virt-partitions.diff'
        shutil.copyfile(W/'vrecipe01'/name,recipe/name)
        r.patches[name]='31828f7e952fb524e44c01deea76593df72cda7b63030382f37e48c572b39020'
    source='fs/super.c'
    p=env('V32' if virt else 'K32')/'kernel'/source
    check(sha(p)=='b47b44f8bb9dffb7b1d2f7ea8be33da98074aea82a4cf6a0b2596d84593588eb','super.c')
    original=p.read_text()
    text=Path(__file__).with_name('close_outer.inc').read_text()
    check(text.count('@DISK@')==1 and 'MS_RDONLY, NULL, 0)' in text and 'MS_RDONLY, NULL, 1)' not in text,'no forced remount')
    add=text.replace('@DISK@','vda' if virt else 'mmcblk0')
    revised=original+'\n'+add.rstrip()+'\n'
    patch=recipe/'close-outer.diff'
    patch.write_text(''.join(difflib.unified_diff(original.splitlines(True),revised.splitlines(True),'a/'+source,'b/'+source)))
    r.patches[patch.name]=sha(patch)
    r.build(target,env('A32'),env('TOP')/'toolchain',recipe,out)
if __name__=='__main__':make(*sys.argv[1:])
