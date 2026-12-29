"""Small virtual-machine compatibility edits. Never touches a real handset kernel tree."""
from pathlib import Path
import os
root=Path(os.environ['LAB'])/'arm32/kernel'
assert root.resolve()==root and root.name=='kernel'
led=Path(__file__).resolve().parent/'ctc-virt-led.c'
target=root/'arch/arm/mach-virt/ctc-virt-led.c'
if not target.exists() or target.read_bytes()!=led.read_bytes():
    target.write_bytes(led.read_bytes())
mk=target.parent/'Makefile'
if 'ctc-virt-led.o' not in mk.read_text():
    mk.write_text(mk.read_text()+'\nobj-$(CONFIG_LEDS_CLASS) += ctc-virt-led.o\n')
def edit(name,old,new):
    p=root/name
    s=p.read_text()
    if new in s:return
    assert s.count(old)==1,(name,old[:64])
    p.write_text(s.replace(old,new))
edit('arch/arm/kernel/process.c',
'''extern void arch_idle(void);
void (*arm_pm_idle)(void) = arch_idle;''',
'''#ifdef CONFIG_ARCH_MSM
extern void arch_idle(void);
void (*arm_pm_idle)(void) = arch_idle;
#else
/* The generic ARM fallback below executes cpu_do_idle(). */
void (*arm_pm_idle)(void);
#endif''')
edit('arch/arm/mach-virt/virt.c','#include <linux/irqchip.h>',
     '#include <linux/clk-provider.h>\n#include <linux/irqchip.h>')
edit('arch/arm/mach-virt/virt.c','\tof_platform_populate(NULL, of_default_bus_match_table, NULL, NULL);',
     '''	/* Register DT fixed-clock providers before discovering the PL011 and RTC. */
	of_clk_init(NULL);
	of_platform_populate(NULL, of_default_bus_match_table, NULL, NULL);''')
edit('drivers/rtc/hctosys.c','\ttm.tm_year = 114;',
     '''#if !defined(CONFIG_ARCH_VIRT)
	tm.tm_year = 114;
#endif''')
# The generic modedb has no entry for the handset. A console-less VFB
# also needs an initial, nonzero stride before gralloc maps FBIOGET_FSCREENINFO.
edit('drivers/video/vfb.c','\tinfo->fix = vfb_fix;',
     r'''	info->fix = vfb_fix;
#if defined(CONFIG_ARCH_VIRT)
	if (mode_option && !strcmp(mode_option, "540x960-32")) {
		struct fb_var_screeninfo *v = &info->var;
		v->xres = v->xres_virtual = 540;
		v->yres = 960;
		v->yres_virtual = 1920;
		v->xoffset = v->yoffset = 0;
		v->bits_per_pixel = 32;
		v->pixclock = 29750;
		v->left_margin = v->right_margin = 10;
		v->hsync_len = 14;
		v->upper_margin = 5;
		v->lower_margin = 9;
		v->vsync_len = 2;
		v->height = 102;
		v->width = 57;
		v->activate = FB_ACTIVATE_NOW;
		v->vmode = FB_VMODE_NONINTERLACED;
		info->fix.visual = FB_VISUAL_TRUECOLOR;
		info->fix.ypanstep = 1;
		retval = vfb_check_var(v, info);
		if (retval < 0)
			goto err1;
		retval = vfb_set_par(info);
		if (retval < 0)
			goto err1;
		pr_info("CTC_VFB %ux%u-%u stride=%u double=%u\n",
			v->xres, v->yres, v->bits_per_pixel,
			info->fix.line_length, v->yres_virtual);
	}
#endif''')

