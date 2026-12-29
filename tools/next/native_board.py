#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import os,sys,shutil
from native_profile import once,profile,read,old,src
def prepare():
    assert src.resolve()==Path(os.environ['LAB'])/'native64/tree'
    original=src/'arch/arm/mach-msm/Kconfig'
    menus=''
    for k in ['MSM_DEVFREQ_CPUBW','SEC_THERMISTOR']:
        section=original.read_text().split('config '+k+'\n',1)[1].split('\n\n',1)[0]
        menus+='config '+k+'\n'+section+'\n\n'
    once(src/'arch/arm64/Kconfig','config ARCH_MSMPLUTONIUM\n','if MACH_FORTUNA_CTC\n\n'+menus+'endif\n\nconfig ARCH_MSMPLUTONIUM\n')
    # Build only these board units from the old arch directory. Keep board files
    # in separate translation units to avoid name clashes in the Samsung code.
    d=src/'drivers/soc/qcom'
    for k,name in [('MSM_DEVFREQ_CPUBW','devfreq_cpubw'),('SEC_THERMISTOR','sec_thermistor'),('SEC_THERMISTOR','msm8916-thermistor')]:
        (d/('ctc-'+name+'.c')).write_text('/* SPDX-License-Identifier: GPL-2.0-only */\n#include "../../../arch/arm/mach-msm/'+name+'.c"\n')
        with (d/'Makefile').open('a') as w:w.write('\nifeq ($(CONFIG_ARM64)$(CONFIG_MACH_FORTUNA_CTC),yy)\nobj-$(CONFIG_'+k+') += ctc-'+name+'.o\nendif\n')
    f=src/'arch/arm64/mm/init.c'
    reserve=r'''#ifdef CONFIG_MACH_FORTUNA_CTC
#include <asm/ctc-splash.h>
/* Only MDSS may return this reservation, and only if we own it. */
bool ctc_rev11_splash_owned;

static int __init ctc_find_splash(unsigned long node, const char *uname,
				 int depth, void *data)
{
	const __be32 *reg;
	unsigned long len;
	phys_addr_t base, size;

	if (!of_flat_dt_is_compatible(node, "qcom,mdss-fb"))
		return 0;
	reg = of_get_flat_dt_prop(node, "qcom,memblock-reserve", &len);
	if (!reg || len != 2 * sizeof(*reg))
		return 0;
	base = be32_to_cpup(reg);
	size = be32_to_cpup(reg + 1);
	if (base != CTC_FB_START || size != CTC_FB_BYTES)
		return 0;
	if (!memblock_is_region_memory(base, size) ||
	    memblock_is_region_reserved(base, size) ||
	    memblock_reserve(base, size)) {
		pr_warn("CTC: boot display memory unavailable, no handover\n");
		return 1;
	}
	ctc_rev11_splash_owned = true;
	pr_info("CTC: reserved Rev11 boot display\n");
	return 1;
}

static void __init ctc_reserve_splash(void)
{
	unsigned long root = of_get_flat_dt_root(), len;
	const __be32 *id;

	if (!of_flat_dt_is_compatible(root, "qcom,msm8916"))
		return;
	id = of_get_flat_dt_prop(root, "qcom,board-id", &len);
	if (id && len == 2 * sizeof(*id) &&
	    be32_to_cpup(id) == 0xce08ff01 && be32_to_cpup(id + 1) == 11)
		of_scan_flat_dt(ctc_find_splash, NULL);
}
#endif

'''
    header=src/'arch/arm64/include/asm/ctc-splash.h'
    header.write_text('''/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef __ASM_CTC_SPLASH_H
#define __ASM_CTC_SPLASH_H
#define CTC_FB_START 0x83200000ULL
#define CTC_FB_BYTES 0x00fa0000UL
#ifdef CONFIG_MACH_FORTUNA_CTC
extern bool ctc_rev11_splash_owned;
#else
#define ctc_rev11_splash_owned false
#endif
#endif
''')
    once(f,'void __init arm64_memblock_init(void)',reserve+'void __init arm64_memblock_init(void)')
    once(f,'\tdma_contiguous_reserve(0);','#ifdef CONFIG_MACH_FORTUNA_CTC\n\tctc_reserve_splash();\n#endif\n\tdma_contiguous_reserve(0);')
    f=src/'drivers/video/msm/mdss/mdss_mdp_splash_logo.c'
    once(f,'#ifdef CONFIG_ARM64\n/* Only release','#ifdef CONFIG_ARM64\n#include <asm/ctc-splash.h>\n/* Only release')
    once(f,'if (base != 0x83200000ULL || size != 0x00fa0000UL)','if (!ctc_rev11_splash_owned || base != CTC_FB_START ||\n\t    size != CTC_FB_BYTES)')
    once(f,'\tdata->splash_mem_size = 0;\n\tstart =','\tdata->splash_mem_size = 0;\n#ifdef CONFIG_MACH_FORTUNA_CTC\n\tctc_rev11_splash_owned = false;\n#endif\n\tstart =')
items="""CPU_IDLE CPU_IDLE_GOV_LADDER CPU_IDLE_GOV_MENU CPU_FREQ_STAT_DETAILS CPU_FREQ_LIMIT CPU_FREQ_LIMIT_USERSPACE
CPU_FREQ_GOV_POWERSAVE CPU_FREQ_GOV_USERSPACE CPU_FREQ_GOV_INTERACTIVE
MSM_BUS_SCALING MSM_DEVFREQ_CPUBW DEVFREQ_GOV_MSM_CPUFREQ DEVFREQ_GOV_USERSPACE DEVFREQ_GOV_POWERSAVE
PM_AUTOSLEEP PM_WAKELOCKS PM_WAKELOCKS_LIMIT PM_RUNTIME MSM_PM MSM_IDLE_STATS
MSM_VIBRATOR SEC_THERMISTOR THERMAL_MONITOR SEC_GPIO_SETTINGS
NFC_PN547 NFC_PN547_8916_USE_BBCLK2 RADIO_IRIS
MEM_SHARE_QMI_SERVICE MSM_QMI_INTERFACE MSM_AVTIMER MSM_QDSP6V2_CODECS
CRYPTO_DEV_QCE CRYPTO_DEV_QCE50 CRYPTO_DEV_QCEDEV QSEECOM
SAMSUNG_LPM_MODE""".split()
if __name__=='__main__':
    if sys.argv[1]=='prepare':prepare()
    elif sys.argv[1]=='profile':
        conf=read(old)
        profile(Path(sys.argv[2]),[name+'='+conf[name] for name in items if name in conf]+sys.argv[3:])
    else:raise ValueError('action')

