"""Connect standard ARM64 and arm EABI slots to implemented Android kernel functions (3.10 virt).
No syscall implementation or Android security policy is modified. GPL-2.0.
"""
from pathlib import Path
import hashlib,difflib,os,re
base=Path(os.environ['LAB'])/'abi-dual/older'
def delta(p,h,s,t):
    f=base/'tree'/p
    a=f.read_text()
    if f.is_symlink() or f.stat().st_nlink!=1 or hashlib.sha256(f.read_bytes()).hexdigest()!=h or a.count(s)!=1:raise ValueError(p)
    return ''.join(difflib.unified_diff(a.splitlines(True),a.replace(s,t).splitlines(True),'a/'+p,'b/'+p))
def create():
    if os.getuid()==0 or base.resolve()!=base:raise ValueError('ordinary user')
    sym=(base/'build02/System.map').read_text()
    for n in ('getrandom','memfd_create','seccomp'):
        if not re.search(r' T sys_'+n+r'$',sym,re.M):raise ValueError(n)
    s=delta('include/uapi/asm-generic/unistd.h','de46709d6be385ef50b76b6c9be88e65119f6ce1009b722e914f1e6c87eb32f1',
'''#undef __NR_syscalls
#define __NR_syscalls 274''','''#undef __NR_syscalls
#if defined(__aarch64__)
/* Slots 274..276 stay reserved. */
#define __NR_seccomp 277
__SYSCALL(__NR_seccomp, sys_seccomp)
#define __NR_getrandom 278
__SYSCALL(__NR_getrandom, sys_getrandom)
#define __NR_memfd_create 279
__SYSCALL(__NR_memfd_create, sys_memfd_create)
#define __NR_syscalls 280
#else
#define __NR_syscalls 274
#endif''')
    s+=delta('arch/arm64/include/asm/unistd32.h','060e191f222722fb97118674cbb8b0decf11585daa05de33dbbd7aa80df6db6e',
'''#define __NR_compat_syscalls		379''','''__SYSCALL(379, sys_ni_syscall)
__SYSCALL(380, sys_ni_syscall)
__SYSCALL(381, sys_ni_syscall)
__SYSCALL(382, sys_ni_syscall)
__SYSCALL(383, sys_seccomp)
__SYSCALL(384, sys_getrandom)
__SYSCALL(385, sys_memfd_create)

#define __NR_compat_syscalls		386''')
    with (base/'abi-calls.diff').open('x') as f:f.write(s)
if __name__=='__main__':create()

