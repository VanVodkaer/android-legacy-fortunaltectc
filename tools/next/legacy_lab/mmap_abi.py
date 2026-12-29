"""Give 39-bit VA, 4K ARM64 and its compat tasks the Android-required mmap randomization controls.
Matches Linux v4.9 arm64 limits, arch/arm64/Kconfig. GPL-2.0. No change to Android init.
"""
import os,hashlib,difflib
from pathlib import Path
base=Path(os.environ['LAB'])/'abi-dual/older'
orig={
'arch/arm64/Kconfig':'07c9342b77ca643126318db7acf053b6fa2b33759df81f3353a7391843f3cb56',
'arch/arm64/mm/mmap.c':'50abd992573fb11cf49c07b2389afe4be9f7d24c6058dbf59c60997f89044eca',
'include/linux/mm.h':'83716714d016f93a2f615ae3222c9047800cfa3817b9ffaff6c00653d9238550',
'kernel/sysctl.c':'19f98b83a6a1f536355d30b9e2125f28e1c43d85c2edca2a5686a7d5ca6ee73a',
'mm/mmap.c':'b594859d9bdeb13c109e4ea8e996b81d12adaca6a0cbda43093f20df3ff40457'}
def once(v,a,b):
    if v.count(a)!=1:raise ValueError(a)
    return v.replace(a,b)
def transform(k,s):
    if k=='arch/arm64/Kconfig':
        s=once(s,'\tselect HAVE_ARCH_TRACEHOOK','\tselect HAVE_ARCH_MMAP_RND_BITS if !ARM64_64K_PAGES\n\tselect HAVE_ARCH_TRACEHOOK')
        return once(s,'config 64BIT\n','''# 4 KiB, VA_BITS=39, task address space of 512 GiB.
config ARCH_MMAP_RND_BITS_MIN
	default 18

config ARCH_MMAP_RND_BITS_MAX
	default 24

config ARCH_MMAP_RND_BITS
	default 24 if HAVE_ARCH_MMAP_RND_BITS

config HAVE_ARCH_MMAP_RND_COMPAT_BITS
	def_bool COMPAT && HAVE_ARCH_MMAP_RND_BITS

config ARCH_MMAP_RND_COMPAT_BITS_MIN
	int
	default 11

config ARCH_MMAP_RND_COMPAT_BITS_MAX
	int
	default 16

config ARCH_MMAP_RND_COMPAT_BITS
	int
	range ARCH_MMAP_RND_COMPAT_BITS_MIN ARCH_MMAP_RND_COMPAT_BITS_MAX
	default 16
	depends on HAVE_ARCH_MMAP_RND_COMPAT_BITS

config 64BIT
''')
    if k=='arch/arm64/mm/mmap.c':
        p=s.index('/*\n * Since get_random_int')
        q=s.index('static unsigned long mmap_base(void)',p)
        return s[:p]+'''#ifdef CONFIG_HAVE_ARCH_MMAP_RND_BITS
static unsigned long mmap_rnd(void)
{
	int bits = ACCESS_ONCE(mmap_rnd_bits);

	if (!(current->flags & PF_RANDOMIZE))
		return 0;
#ifdef CONFIG_HAVE_ARCH_MMAP_RND_COMPAT_BITS
	if (test_thread_flag(TIF_32BIT))
		bits = ACCESS_ONCE(mmap_rnd_compat_bits);
#endif
	return (get_random_long() & ((1UL << bits) - 1)) << PAGE_SHIFT;
}
#else
'''+s[p:q]+'#endif\n\n'+s[q:]
    p=s.index('#ifdef CONFIG_HAVE_ARCH_MMAP_RND_BITS\n')
    q=s.index('#endif\n',p)+len('#endif\n')
    extra=s[p:q].replace('MMAP_RND_BITS','MMAP_RND_COMPAT_BITS').replace('mmap_rnd_bits','mmap_rnd_compat_bits')
    if k=='kernel/sysctl.c' and 'proc_dointvec_minmax' not in extra:raise ValueError('range validation')
    return s[:q]+extra+s[q:]
def main():
    if os.getuid()==0 or (base/'tree').resolve()!=base/'tree':raise ValueError(base)
    patch=''
    for k,target in orig.items():
        f=base/'tree'/k
        if f.is_symlink() or f.stat().st_nlink!=1 or hashlib.sha256(f.read_bytes()).hexdigest()!=target: raise ValueError(k)
        a=f.read_text(); b=transform(k,a)
        patch+=''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),'a/'+k,'b/'+k))
    with (base/'mmap-abi.diff').open('x') as out: out.write(patch)
if __name__=='__main__':main()

