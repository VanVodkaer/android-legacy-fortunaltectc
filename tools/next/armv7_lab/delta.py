# SPDX-License-Identifier: GPL-2.0-only
"""Regenerate two small AArch32-native patches from the verified R9 source changes."""
from pathlib import Path
import sys,difflib,hashlib
def check(b,s):
    if not b:raise ValueError(s)
def sha(f):
    with f.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def change(s,x,y):
    check(s.count(x)==1,x)
    return s.replace(x,y)
def edit(src,file,h,before,after):
    p=src/file
    check(sha(p)==h and p.resolve()==p,file)
    old=p.read_text()
    new=change(old,before,after)
    return ''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+file,'b/'+file))
def make(shared,src,output):
    check(sha(shared/'statx.diff')=='6e37cc333b9f74a4db3b11ceeed9590d249167e18c9d3a1f6194dfc7a86057a6','VFS')
    check(sha(shared/'async.diff')=='9860eee2244e94f77f42bfa79730a637983edbc148eabd65d5d2080392735848','Binder')
    check(output.resolve()==output and not output.exists(),'destination')
    # Linux ARM EABI 397, distinct from the 64-bit table. No alias for unimplemented syscalls.
    patch=(shared/'statx.diff').read_text().split('--- a/include/uapi/asm-generic/unistd.h\n')[0]
    check(patch.count('--- a/')==4,'VFS scope')
    patch=change(patch,'+#ifdef CONFIG_ARM64','+#ifdef CONFIG_ARM')
    key='/* 385 */\tCALL(sys_memfd_create)'
    slots=''.join('\n'+('/* %d */'%i if i%5==0 else '\t')+'\tCALL(sys_ni_syscall)' for i in range(386,397))
    patch+=edit(src,'arch/arm/kernel/calls.S','4c54a3c8713e6a18d1123095076c85f15283cd6b789efe6043568825f5e0f923',key,
              key+slots+'\n\t\tCALL(sys_statx)')
    patch+=edit(src,'arch/arm/include/asm/unistd.h','ce13ace066d7ee689e773021e5287b05b365a99d6bbf11f8f6631f0ae12597b1',
              '#define __NR_syscalls  (388)','#define __NR_syscalls  (400)')
    key='#define __NR_memfd_create\t\t(__NR_SYSCALL_BASE+385)'
    patch+=edit(src,'arch/arm/include/uapi/asm/unistd.h','e43c067b51f0a4d02bbce68e0519c648b04b8d432f144921f19562e8e2afacbb',
              key,key+'\n#define __NR_statx\t\t\t(__NR_SYSCALL_BASE+397)')
    ipc=(shared/'async.diff').read_text()
    ipc=change(ipc,'Fill the existing four-byte alignment gap on both arm64 builds.',
        'Kernel-only owner and status, one additional word on ARMv7.')
    ipc=change(ipc,'+#ifdef CONFIG_ARM64','+#ifdef CONFIG_ARM')
    ipc=change(ipc,'sizeof(struct binder_buffer) != 96','sizeof(struct binder_buffer) != 52')
    output.mkdir()
    for name,s in [('vfs32.diff',patch),('notify32.diff',ipc)]:
        dest=output/name
        dest.write_bytes(s.encode())
        print(name,sha(dest))
if __name__=='__main__':make(*(Path(p).absolute() for p in sys.argv[1:]))

