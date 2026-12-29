"""Register Linux32 for 3.10 compat tasks and route the two read-only time64 queries to their native handlers.
Only the AArch64 kernel has two 64-bit native timespec fields. GPL-2.0.
"""
from abi_calls import base,delta
import difflib,re
def main():
    syms=(base/'build06/System.map').read_text()
    for f in ('clock_gettime','clock_getres'):
        if not re.search(r' T sys_'+f+'$',syms,re.M): raise ValueError(f)
    # Linux 5.10 arch/arm64/include/asm/unistd32.h uses native calls at 403/406.
    text=''.join('__SYSCALL(%s, %s)\n'%(i,{403:'sys_clock_gettime',406:'sys_clock_getres'}.get(i,'sys_ni_syscall')) for i in range(386,407))
    patch=delta('arch/arm64/include/asm/unistd32.h','db2aa03deb2f2c202daa5f387a31ccc749ce17740e80fe2a280cff29d7e8bd76',
                '#define __NR_compat_syscalls\t\t386',text+'\n#define __NR_compat_syscalls\t\t407')
    patch+=delta('arch/arm64/kernel/Makefile','a60c4a41f4f5514c139e26c94e090aa36435af5208f598e5972588a557b261e1',
                 '\t   sys_compat.o\n','\t   sys_compat.o compat_domain.o\n')
    src='''/* SPDX-License-Identifier: GPL-2.0-only */
/* The ARM Linux signal ABI for Linux32 is already built into CONFIG_COMPAT. */
#include <linux/init.h>
#include <linux/sched.h>
#include <linux/personality.h>

static struct exec_domain linux_arm32;

static int __init linux_arm32_domain_init(void)
{
	int ret;

	BUILD_BUG_ON(sizeof(struct timespec) != 16);
	linux_arm32.name = "Linux/arm";
	linux_arm32.pers_low = PER_LINUX32;
	linux_arm32.pers_high = PER_LINUX32;
	linux_arm32.handler = default_exec_domain.handler;
	linux_arm32.signal_map = default_exec_domain.signal_map;
	linux_arm32.signal_invmap = default_exec_domain.signal_invmap;
	ret = register_exec_domain(&linux_arm32);
	if (!ret)
		pr_info("CTC_COMPAT Linux32 domain ready\\n");
	return ret;
}
device_initcall(linux_arm32_domain_init);
'''
    patch+=''.join(difflib.unified_diff([],src.splitlines(True),'/dev/null','b/arch/arm64/kernel/compat_domain.c'))
    with (base/'time64-compat.diff').open('x') as f:f.write(patch)
if __name__=='__main__':main()

