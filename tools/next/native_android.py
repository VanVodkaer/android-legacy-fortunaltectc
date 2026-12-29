#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Port standard ARM64 application syscall filtering from the pinned Android kernel."""
from native_profile import once,src
from pathlib import Path
import os,hashlib,json
top=Path(os.environ['TOP']); up=top/'kernel18'
assert src.resolve()==Path(os.environ['LAB'])/'native64/tree'
assets={}
def read(fn):
    b=(up/fn).read_bytes()
    assets[fn]=hashlib.sha256(b).hexdigest()
    return b.decode('utf8')
def cut(s,left,right):
    i=s.index(left);return s[i:s.index(right,i)]
def tail(s,left):return s[s.index(left):]
def change(s,a,b):
    assert s.count(a)==1,repr(a)
    return s.replace(a,b)
changes={}
def get(name):return (src/name).read_text()
def add(name,b):
    assert not (src/name).is_symlink()
    changes[name]=b
arm='arch/arm64/'
h=arm+'include/asm/'
k=arm+'kernel/'
for n in (h+'seccomp.h','include/asm-generic/seccomp.h'):
    assert not (src/n).exists()
    add(n,read(n))
n='include/uapi/linux/audit.h'
add(n,read(n))
n=h+'syscall.h'
a=read(n)
b=change(a,'static inline int syscall_get_arch(void)','static inline int syscall_get_arch(struct task_struct *task, struct pt_regs *regs)')
add(n,b)
n=h+'unistd.h'
s=get(n)
a=read(n)
defs=''.join(l for l in a.splitlines(True) if any(l.startswith('#define __NR_compat_'+i+'\t') for i in ['read','write','exit','rt_sigreturn']))
assert len(defs.splitlines())==4
s=change(s,'#define __ARCH_WANT_COMPAT_STAT64',defs+'#define __ARCH_WANT_COMPAT_STAT64')
if 'define NR_syscalls' not in s:s+='\n#define NR_syscalls (__NR_syscalls)\n'
add(n,s)
n=h+'ptrace.h'
a=read(n)
s=get(n)
marker='#ifndef __ASSEMBLY__'
s=change(s,marker,cut(a,'#define RET_SKIP_SYSCALL',marker)+marker)
add(n,s)
n=h+'thread_info.h'
a=read(n)
s=get(n)
extra=''.join(l for l in a.splitlines(True) if l.startswith(('#define TIF_SYSCALL_AUDIT','#define TIF_SYSCALL_TRACEPOINT','#define TIF_SECCOMP','#define _TIF_SYSCALL_TRACE\t','#define _TIF_SYSCALL_TRACEPOINT','#define _TIF_SYSCALL_AUDIT','#define _TIF_SECCOMP')))
assert len(extra.splitlines())==7
s=change(s,'#define TIF_POLLING_NRFLAG',extra+'\n'+cut(a,'#define _TIF_SYSCALL_WORK','\n\n')+'\n\n#define TIF_POLLING_NRFLAG')
add(n,s)
n=k+'ptrace.c'
a=read(n)
s=get(n)
s=change(s,'#include <linux/kernel.h>','#include <linux/compat.h>\n#include <linux/seccomp.h>\n#include <linux/kernel.h>')
s=change(s,'#include <asm/system_misc.h>','#include <asm/system_misc.h>\n\n#define CREATE_TRACE_POINTS\n#include <trace/events/syscalls.h>')
s=s[:s.index('asmlinkage int syscall_trace(int dir,')]+tail(a,'enum ptrace_syscall_dir {')
add(n,s)
n=k+'entry.S'
a=read(n);s=get(n)
# Preserve the original context-save code; use the upstream dispatch path.
s=change(s,cut(s,'\tldr\tx16, [tsk, #TI_FLAGS]\t\t// check for syscall tracing','\tadr\tlr, ret_fast_syscall'),
         cut(a,'\tldr\tx16, [tsk, #TI_FLAGS]\t\t// check for syscall hooks','\tadr\tlr, ret_fast_syscall'))
s=change(s,tail(s,'\n__sys_trace:\n'),tail(a,'\n__sys_trace:\n'))
add(n,s)
n=arm+'Kconfig'
a=read(n);s=get(n)
s=change(s,'config ARM64\n\tdef_bool y','config ARM64\n\tdef_bool y\n\tselect HAVE_ARCH_SECCOMP_FILTER\n\tselect HAVE_SYSCALL_TRACEPOINTS')
s=change(s,'config ARCH_SUSPEND_POSSIBLE\n',cut(a,'config SECCOMP\n','\n\n')+'\n\nconfig ARCH_SUSPEND_POSSIBLE\n')
add(n,s)
for n,s in changes.items():(src/n).write_text(s)
Path('imports11.json').write_text(json.dumps(assets,sort_keys=True,indent=2)+'\n')
print('Added standard syscall filtering support for native and compat ABIs',len(changes))

