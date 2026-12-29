"""Use the runtime reserved-page API instead of calling an init-only ARM64 helper."""
from native_profile import src,once,check
import re
f=src/'drivers/video/msm/mdss/mdss_mdp_splash_logo.c'
patch=r'''#ifdef CONFIG_ARM64
/* Only release the Rev11 splash reservation after handover. ARM64's
 * memblock metadata and free_bootmem_late() are initialization-only. */
static bool ctc_splash_reserved(phys_addr_t base, unsigned long size)
{
	unsigned long first, p;

	if (base != 0x83200000ULL || size != 0x00fa0000UL)
		return false;
	first = PFN_DOWN(base);
	for (p = first; p < first + (size >> PAGE_SHIFT); ++p)
		if (!pfn_valid(p) || !PageReserved(pfn_to_page(p)))
			return false;
	return true;
}
#endif

static void ctc_release_splash(struct mdss_overlay_private *data)
{
#ifdef CONFIG_ARM64
	u32 base = data->splash_mem_addr, size = data->splash_mem_size;
	unsigned long start;

	if (!ctc_splash_reserved(base, size))
		return;
	if (cmpxchg(&data->splash_mem_addr, base, 0U) != base)
		return;
	data->splash_mem_size = 0;
	start = (unsigned long)__va((phys_addr_t)base);
	free_reserved_area(start, start + size, 0, "CTC splash");
#else
	memblock_free(data->splash_mem_addr, data->splash_mem_size);
	free_bootmem_late(data->splash_mem_addr, data->splash_mem_size);
#endif
}

'''
s=f.read_text()
for d in ['mdp5_data','mdp5_mdata']:
    s,n=re.subn(r'\t\tmemblock_free\('+d+r'->splash_mem_addr,\s*'+d+r'->splash_mem_size\);\s*free_bootmem_late\('+d+r'->splash_mem_addr,\s*'+d+r'->splash_mem_size\);','\t\tctc_release_splash('+d+');',s)
    check(n==1,d)
f.write_text(s)
once(f,'int mdss_mdp_splash_cleanup(',patch+'int mdss_mdp_splash_cleanup(')
once(f,'if (len < 1) {','if (len != sizeof(offsets)) {')
once(f,'\tif (!memblock_is_reserved(offsets[0])) {','''#ifdef CONFIG_ARM64
	if (!ctc_splash_reserved(offsets[0], offsets[1])) {
#else
	if (!memblock_is_reserved(offsets[0])) {
#endif''')
