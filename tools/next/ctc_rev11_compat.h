/* SPDX-License-Identifier: GPL-2.0-only */
/* V4L2 takes care of the outer event. The subdevice owns the 64 payload bytes. */
#ifndef CTC_REV11_COMPAT_H
#define CTC_REV11_COMPAT_H
static inline int ctc_isp_event32(unsigned char *payload)
{
	struct msm_isp_event_data in;
	struct msm_isp_event_data32 out;

	BUILD_BUG_ON(sizeof(in) > 64);
	BUILD_BUG_ON(sizeof(out) != 48);
	BUILD_BUG_ON(offsetof(struct msm_isp_event_data32, input_intf) != 16);
	BUILD_BUG_ON(offsetof(struct msm_isp_event_data32, frame_id) != 20);
	BUILD_BUG_ON(offsetof(struct msm_isp_event_data32, u) != 24);
	BUILD_BUG_ON(offsetof(struct msm_isp_event_data32, is_skip_pproc) != 44);
	BUILD_BUG_ON(sizeof(in.u) != sizeof(out.u));
	memcpy(&in, payload, sizeof(in));
	memset(&out, 0, sizeof(out));
	out.timestamp.tv_sec = in.timestamp.tv_sec;
	out.timestamp.tv_usec = in.timestamp.tv_usec;
	out.mono_timestamp.tv_sec = in.mono_timestamp.tv_sec;
	out.mono_timestamp.tv_usec = in.mono_timestamp.tv_usec;
	if (out.timestamp.tv_sec != in.timestamp.tv_sec ||
	    out.timestamp.tv_usec != in.timestamp.tv_usec ||
	    out.mono_timestamp.tv_sec != in.mono_timestamp.tv_sec ||
	    out.mono_timestamp.tv_usec != in.mono_timestamp.tv_usec)
		return -EOVERFLOW;
	out.input_intf = in.input_intf;
	out.frame_id = in.frame_id;
	memcpy(&out.u, &in.u, sizeof(out.u));
	out.is_skip_pproc = in.is_skip_pproc;
	memset(payload, 0, 64);
	memcpy(payload, &out, sizeof(out));
	return 0;
}
#endif
