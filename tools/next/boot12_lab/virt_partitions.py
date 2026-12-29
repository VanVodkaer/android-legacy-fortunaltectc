# SPDX-License-Identifier: GPL-2.0-only
"""Increase the test guest's virtio-blk partition capacity from 15 to 31. No eMMC driver changes."""
from disks import *
import difflib,re
lib=env('P32')
check(sha(lib/'build.py')=='daf54282819de224111d71e18d52c499e518a8e5004efa42b9dbccf2ff651ceb','R3 build')
sys.path.insert(0,str(lib))
import build as r
def make(n):
    check(re.fullmatch('[0-9]{2}',n) and not (W/('vkernel'+n)).exists(),'index')
    recipe=W/('vrecipe'+n)
    recipe.mkdir()
    for p in r.patches:shutil.copyfile(r3/'recipe01'/p,recipe/p)
    name='drivers/block/virtio_blk.c'
    p=env("V32")/'kernel'/name
    check(sha(p)=='c56cc47f0b92f76ace070cac90250c381eea689acfc9a871531e3b094f70a2b7','virtio driver')
    a=p.read_text()
    check(a.count('#define PART_BITS 4\n')==1,'driver parameter')
    b=a.replace('#define PART_BITS 4\n','#define PART_BITS 5\n')
    patch=recipe/'virt-partitions.diff'
    patch.write_text(''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),'a/'+name,'b/'+name)))
    r.patches[patch.name]=sha(patch)
    r.build('virt',env("A32"),env("TOP")/'toolchain',recipe,W/('vkernel'+n))
if __name__=='__main__':make(sys.argv[1])
