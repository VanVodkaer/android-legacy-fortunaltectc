#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import os
root=Path.cwd()/'tree'
assert root==Path(os.environ['LAB'])/'native64/tree'
camera=root/'drivers/media/platform/msm/camera_v2/isp'
here=Path(__file__).resolve().parent
def once(a,f,g):
    assert a.count(f)==1,repr(f)
    return a.replace(f,g)
def block(a,b,e):
    i=a.index(b)
    j=a.index(e,i)
    return a[i:j]
def data(f):
    return f.read_bytes().decode('latin-1')
updates={}
f=camera/'msm_isp_util.c'
s=data(f)
t=block(s,'struct msm_vfe_cfg_cmd2_32 {','#endif /* CONFIG_COMPAT */')
s=once(s,t,'#ifdef CONFIG_MACH_FORTUNA_CTC\n#include "ctc_isp_user32.h"\n#else\n'+t+'#endif\n')
t=block(s,'static long msm_isp_ioctl_compat(', 'long msm_isp_ioctl(struct v4l2_subdev *sd,')
s=once(s,t,r'''#ifdef CONFIG_MACH_FORTUNA_CTC
/* Call with realtime_mutex held. The first node is already in kernel memory.
 * Subsequent nodes are still in the caller's 32-bit address space. */
static int ctc_isp_list_from32(struct vfe_device *vfe,
	const struct ctc_vfe_list32 *first)
{
	struct ctc_vfe_list32 item = *first;
	struct msm_vfe_cfg_cmd2 cmd;
	void __user *next;
	unsigned int count = 0;
	int ret;

	for (;;) {
		ctc_isp_cfg_from32(&cmd, &item.cfg_cmd);
		ret = msm_isp_proc_cmd(vfe, &cmd);
		if (ret < 0 || !item.next)
			return ret;
		if (item.next_size != sizeof(item))
			return -EINVAL;
		/* A request must complete in finite time while the ISP is locked. */
		if (++count >= 1024)
			return -E2BIG;
		next = compat_ptr(item.next);
		if (copy_from_user(&item, next, sizeof(item)))
			return -EFAULT;
	}
}

static long msm_isp_ioctl_compat(struct v4l2_subdev *sd,
	unsigned int cmd, void *arg)
{
	struct vfe_device *vfe = v4l2_get_subdevdata(sd);
	struct msm_vfe_cfg_cmd2 cfg;
	struct msm_isp_qbuf_info q;
	int ret;

	/* Keep the kernel address of the outer object intact on arm64. */
	if (!is_compat_task())
		return msm_isp_ioctl_unlocked(sd, cmd, arg);
	switch (cmd) {
	case CTC_ISP_ENQUEUE32:
		ctc_isp_qbuf_from32(&q, arg);
		return msm_isp_ioctl_unlocked(sd, VIDIOC_MSM_ISP_ENQUEUE_BUF, &q);
	case CTC_ISP_LIST32:
		mutex_lock(&vfe->realtime_mutex);
		ret = ctc_isp_list_from32(vfe, arg);
		mutex_unlock(&vfe->realtime_mutex);
		return ret;
	case CTC_ISP_LEGACY32:
		ctc_isp_legacy_from32(&cfg, arg);
		break;
	case VIDIOC_MSM_VFE_REG_CFG_COMPAT:
		ctc_isp_cfg_from32(&cfg, arg);
		break;
	default:
		return msm_isp_ioctl_unlocked(sd, cmd, arg);
	}
	return msm_isp_ioctl_unlocked(sd, VIDIOC_MSM_VFE_REG_CFG, &cfg);
}
#else
'''+t+'#endif\n\n')
updates[f]=s
f=camera/'msm_buf_mgr.c'
s=data(f)
s=once(s,'static int msm_isp_buf_prepare(',r'''#if defined(CONFIG_MACH_FORTUNA_CTC) && defined(CONFIG_COMPAT)
#include "ctc_isp_user32.h"

static int ctc_isp_read_planes(struct v4l2_plane *dst, const void __user *ptr,
	unsigned int count)
{
	const struct ctc_isp_plane32 __user *src = ptr;
	struct ctc_isp_plane32 item;
	unsigned int i;

	if (!is_compat_task())
		return copy_from_user(dst, ptr, count * sizeof(*dst)) ? -EFAULT : 0;
	for (i = 0; i < count; ++i) {
		if (copy_from_user(&item, &src[i], sizeof(item)))
			return -EFAULT;
		ctc_isp_plane_from32(&dst[i], &item);
	}
	return 0;
}
#endif

static int msm_isp_buf_prepare(''')
s=once(s,'\t\tbuf = &info->buffer;\n','''		buf = &info->buffer;
#if defined(CONFIG_MACH_FORTUNA_CTC) && defined(CONFIG_COMPAT)
		if (!buf->length || buf->length > ARRAY_SIZE(buf_info->mapped_info))
			return -EINVAL;
#endif
''')
t=block(s,'\t\tif (copy_from_user(plane,','\t\tbuf->m.planes = plane;')
s=once(s,t,'''#if defined(CONFIG_MACH_FORTUNA_CTC) && defined(CONFIG_COMPAT)
		rc = ctc_isp_read_planes(plane, (void __user *)buf->m.planes,
					 buf->length);
		if (rc) {
			kfree(plane);
			return rc;
		}
#else
'''+t+'#endif\n')
s=once(s,'\t\tbuf_mgr->ops->enqueue_buf(buf_mgr, qbuf_info);\n\t\tbreak;', '''#if defined(CONFIG_MACH_FORTUNA_CTC) && defined(CONFIG_COMPAT)
		return buf_mgr->ops->enqueue_buf(buf_mgr, qbuf_info);
#else
		buf_mgr->ops->enqueue_buf(buf_mgr, qbuf_info);
		break;
#endif''')
updates[f]=s
f=root/'drivers/cpufreq/Kconfig'
updates[f]=once(data(f),'depends on ARM\nsource "drivers/cpufreq/Kconfig.arm"','depends on ARM || (ARM64 && ARCH_MSM)\nsource "drivers/cpufreq/Kconfig.arm"')
f=root/'sound/soc/msm/Kconfig'
updates[f]=once(data(f),'bool "SoC Q6 audio driver for MSM8974"\n\tdepends on MSM_QDSP6_APRV2','bool "SoC Q6 audio driver for MSM8974"\n\tdepends on MSM_QDSP6_APRV2 || (MACH_FORTUNA_CTC && MSM_QDSP6_APRV3)')
f=root/'drivers/pinctrl/sec-pinmux.c'
updates[f]=once(data(f),'static DEFINE_SPINLOCK(gpiomux_lock);','#ifdef CONFIG_SEC_PM_DEBUG\r\nstatic DEFINE_SPINLOCK(gpiomux_lock);\r\n#endif')
f=root/'drivers/input/touchscreen/zinitix/zinitix_bt541_ts.c'
s=data(f)
s=once(s,'static void ts_check_hwid_in_fatal_state(', '#if TOUCH_FORCE_UPGRADE\nstatic void ts_check_hwid_in_fatal_state(')
updates[f]=once(s,'\n}\nstatic bool ts_upgrade_firmware(', '\n}\n#endif\nstatic bool ts_upgrade_firmware(')
f=camera/'ctc_isp_user32.h'
assert not f.exists()
updates[f]=data(here/f.name)
for f,s in updates.items():
    assert f.resolve().is_relative_to(root) and not f.is_symlink()
for f,s in updates.items():
    f.write_bytes(s.encode('latin-1'))
print('Rev11 CTC compat sources ready',len(updates))

