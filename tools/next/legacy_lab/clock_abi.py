"""Match the native and coarse timer returns of arm64 vDSO with the AArch64 calling convention."""
from abi_calls import delta,base
def make():
    k='arch/arm64/kernel/vdso/gettimeofday.S'
    h='a8a96ab6faa83456cf37e1a294c6b76745b7e89029334d4b17e838d8d2575e8f'
    text=(base/'tree'/k).read_text()
    f=text[text.index('ENTRY(__kernel_clock_gettime)'):text.index('ENDPROC(__kernel_clock_gettime)')]
    saved='\tmov\tx2, x30\n\t.cfi_register x30, x2\n'
    if f.count(saved)!=1:raise ValueError(k)
    g=f.replace(saved+'\n','').replace('\t.cfi_startproc\n','\t.cfi_startproc\n'+saved,1)
    g=g.replace('3:\tseqcnt_acquire\n','''3:	seqcnt_acquire
	cbnz	use_syscall, 7f
	/* xtime_coarse is in nanoseconds already. */
	mov	x12, xzr
''')
    g=g.replace('b.ne\t8f','b.ne\t7f').replace('8:\t/* Syscall fallback. */','\t/* Syscall fallback. */')
    if g.count('cbnz\tuse_syscall, 7f')!=2 or '8f' in g: raise ValueError('fallback')
    with (base/'clock-abi.diff').open('x') as out:out.write(delta(k,h,f,g))
if __name__=='__main__':make()

