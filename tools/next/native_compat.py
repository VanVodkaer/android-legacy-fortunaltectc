"""ARM64 compilation and 32-bit Android driver ABI. Apply to an offline copy only."""
from native_profile import src,once,check
from pathlib import Path
import shutil
where=Path(__file__).resolve().parent
s=src/'drivers/sensors/k2hh.c'
once(s,'#include <linux/input.h>\n','#include <linux/input.h>\n#include <linux/interrupt.h>\n')
s=src/'drivers/net/wireless/wcnss/wcnss_wlan.c'
once(s,'\t\t__raw_writel(1 << 24, MSM_APCS_GCC_BASE + 0x8);','''#ifdef CONFIG_ARM64
		/* Rev11 uses Pronto and its DT-mapped FIQ register, never Riva.
		 * The legacy ARM32 Riva virtual address does not exist on ARM64.
		 */
		pr_err_once("Riva reset not supported on ARM64\\n");
#else
		__raw_writel(1 << 24, MSM_APCS_GCC_BASE + 0x8);
#endif''')
isp=src/'drivers/media/platform/msm/camera_v2/isp'
shutil.copyfile(where/'ctc_rev11_compat.h',isp/'ctc_rev11_compat.h')
s=isp/'msm_isp.c'
once(s,'\t.compat_ioctl = msm_isp_subdev_fops_ioctl,','\t.compat_ioctl32 = msm_isp_subdev_fops_ioctl,')
once(s,'static long msm_isp_subdev_do_ioctl(','''#ifdef CONFIG_COMPAT
#include <linux/compat.h>
#include "ctc_rev11_compat.h"
#endif

static long msm_isp_subdev_do_ioctl(''')
once(s,'\t\treturn v4l2_event_dequeue(vfh, arg, file->f_flags & O_NONBLOCK);','''		{
			int ret = v4l2_event_dequeue(vfh, arg, file->f_flags & O_NONBLOCK);
#ifdef CONFIG_COMPAT
			struct v4l2_event *ev = arg;

			if (!ret && is_compat_task() && ev->type >= ISP_EVENT_BASE &&
			    ev->type < ISP_STREAM_EVENT_BASE + (1 << ISP_EVENT_OFFSET))
				return ctc_isp_event32(ev->u.data);
#endif
			return ret;
		}''')
s=isp/'msm_isp_axi_util.c'
a='struct msm_isp_event_data event_data;'
check(s.read_text().count(a)==2,a)
s.write_text(s.read_text().replace(a,'struct msm_isp_event_data event_data = { 0 };'))
md=src/'drivers/video/msm/mdss'
s=md/'mdss_fb.c'
body=s.read_text()
p=body.index('\telse if (mfd->mdp_fb_page_protection ==',body.index('static inline void __mdss_fb_set_page_protection'))
q=body.index('\telse\n\t\tvma->vm_page_prot = pgprot_noncached',p)
body=body[:p]+'#ifndef CONFIG_ARM64\n'+body[p:q]+'#endif\n'+body[q:]
check(body.count('#ifdef CONFIG_MACH_FORTUNA_CTC\n')==2,'MDSS gates')
s.write_text(body.replace('#ifdef CONFIG_MACH_FORTUNA_CTC\n','#if defined(CONFIG_MACH_FORTUNA_CTC) && !defined(CONFIG_ARM64)\n'))
s=md/'mdss_compat_utils.c'
once(s,'static unsigned int __do_compat_ioctl_nr(','''#ifdef CONFIG_MACH_FORTUNA_CTC
/* Android 11 single-panel clients have an additional ROI and colour space.
 * Translate the request number, then use the existing 32-bit pointer marshaller. */
struct ctc_mdp_overlay32_r {
	struct mdp_overlay32 legacy;
	uint8_t color_space;
};
struct ctc_mdp_commit32_r {
	struct mdp_display_commit single;
	struct mdp_rect right_roi;
};
static unsigned int ctc_mdss_compat_cmd(unsigned int cmd)
{
	BUILD_BUG_ON(sizeof(struct mdp_overlay32) != 720);
	BUILD_BUG_ON(sizeof(struct ctc_mdp_overlay32_r) != 724);
	BUILD_BUG_ON(sizeof(struct mdp_display_commit) != 184);
	BUILD_BUG_ON(sizeof(struct ctc_mdp_commit32_r) != 200);
	switch (cmd) {
	case _IOW(MSMFB_IOCTL_MAGIC, 164, struct ctc_mdp_commit32_r):
		return MSMFB_DISPLAY_COMMIT;
	case _IOWR(MSMFB_IOCTL_MAGIC, 135, struct ctc_mdp_overlay32_r):
		return MSMFB_OVERLAY_SET32;
	case _IOR(MSMFB_IOCTL_MAGIC, 140, struct ctc_mdp_overlay32_r):
		return MSMFB_OVERLAY_GET32;
	default:
		return cmd;
	}
}
#endif
static unsigned int __do_compat_ioctl_nr(''')
once(s,'\tcmd = __do_compat_ioctl_nr(cmd);','''#ifdef CONFIG_MACH_FORTUNA_CTC
	cmd = ctc_mdss_compat_cmd(cmd);
#endif
	cmd = __do_compat_ioctl_nr(cmd);''')
