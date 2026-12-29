"""Preconfigure the QEMU-only fbdev mode with the display geometry of Rev.11."""
from pathlib import Path
import difflib,os
lab=Path(os.environ['LAB']).resolve()
work=lab/'guest64'
name='drivers/video/fbdev/vfb.c'
base=lab/'mainline-rev11/tree'/name
dest=work/'tree'/name
s=base.read_text()
assert dest.resolve().is_relative_to(work) and not dest.samefile(base)
spot='\tinfo->fix = vfb_fix;'
assert s.count(spot)==1
new=s.replace(spot,spot+r'''
	/* QEMU virt display only. Physical DSI panel uses the board driver. */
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
	}''')
assert dest.read_text() in (s,new)
if dest.read_text()!=new:dest.write_text(new)
(work/'virtual-panel.patch').write_text(''.join(difflib.unified_diff(s.splitlines(True),new.splitlines(True),'a/'+name,'b/'+name)))

