/* SPDX-License-Identifier: GPL-2.0-only */
/* Rev11 vendor VFE. Match Samsung's arm EABI, including its frame_id field.
 * The outer ioctl argument is a kernel copy produced by video_usercopy().
 * Only addresses embedded in that copy refer to 32-bit userspace.
 */
#ifndef CTC_ISP_USER32_H
#define CTC_ISP_USER32_H
#include <linux/compat.h>

struct msm_vfe_cfg_cmd2_32 {
	__u16 num_cfg;
	__u16 cmd_len;
	__u32 frame_id;
	compat_uptr_t cfg_data;
	compat_uptr_t cfg_cmd;
};
struct ctc_vfe_legacy32 {
	__u16 num_cfg;
	__u16 cmd_len;
	compat_uptr_t cfg_data;
	compat_uptr_t cfg_cmd;
};
struct ctc_vfe_list32 {
	struct msm_vfe_cfg_cmd2_32 cfg_cmd;
	compat_uptr_t next;
	__u32 next_size;
};
struct ctc_isp_buf32 {
	__u32 index, type, bytesused, flags, field;
	struct compat_timeval timestamp;
	struct v4l2_timecode timecode;
	__u32 sequence, memory;
	union {
		__u32 offset;
		compat_uptr_t userptr;
		compat_uptr_t planes;
		__s32 fd;
	} m;
	__u32 length, reserved2, reserved;
};
struct ctc_isp_qbuf32 {
	__u32 handle;
	__s32 buf_idx;
	struct ctc_isp_buf32 buffer;
	__u32 dirty_buf;
};
struct ctc_isp_plane32 {
	__u32 bytesused, length;
	union {
		__u32 mem_offset;
		compat_uptr_t userptr;
		__s32 fd;
	} m;
	__u32 data_offset, reserved[11];
};

#define VIDIOC_MSM_VFE_REG_CFG_COMPAT \
	_IOWR('V', BASE_VIDIOC_PRIVATE, struct msm_vfe_cfg_cmd2_32)
#define CTC_ISP_LEGACY32 \
	_IOWR('V', BASE_VIDIOC_PRIVATE, struct ctc_vfe_legacy32)
#define CTC_ISP_LIST32 \
	_IOWR('V', BASE_VIDIOC_PRIVATE + 14, struct ctc_vfe_list32)
#define CTC_ISP_ENQUEUE32 \
	_IOWR('V', BASE_VIDIOC_PRIVATE + 2, struct ctc_isp_qbuf32)

static inline void ctc_isp_cfg_from32(struct msm_vfe_cfg_cmd2 *dst,
	const struct msm_vfe_cfg_cmd2_32 *src)
{
	BUILD_BUG_ON(sizeof(*src) != 16);
	BUILD_BUG_ON(offsetof(struct msm_vfe_cfg_cmd2_32, frame_id) != 4);
	BUILD_BUG_ON(sizeof(struct ctc_vfe_list32) != 24);
	memset(dst, 0, sizeof(*dst));
	dst->num_cfg = src->num_cfg;
	dst->cmd_len = src->cmd_len;
	dst->frame_id = src->frame_id;
	dst->cfg_data = compat_ptr(src->cfg_data);
	dst->cfg_cmd = compat_ptr(src->cfg_cmd);
}

static inline void ctc_isp_legacy_from32(struct msm_vfe_cfg_cmd2 *dst,
	const struct ctc_vfe_legacy32 *src)
{
	BUILD_BUG_ON(sizeof(*src) != 12);
	memset(dst, 0, sizeof(*dst));
	dst->num_cfg = src->num_cfg;
	dst->cmd_len = src->cmd_len;
	dst->cfg_data = compat_ptr(src->cfg_data);
	dst->cfg_cmd = compat_ptr(src->cfg_cmd);
}

static inline void ctc_isp_qbuf_from32(struct msm_isp_qbuf_info *dst,
	const struct ctc_isp_qbuf32 *src)
{
	const struct ctc_isp_buf32 *s = &src->buffer;
	struct v4l2_buffer *d = &dst->buffer;

	BUILD_BUG_ON(sizeof(*s) != 68);
	BUILD_BUG_ON(sizeof(*src) != 80);
	BUILD_BUG_ON(offsetof(struct ctc_isp_qbuf32, dirty_buf) != 76);
	memset(dst, 0, sizeof(*dst));
	dst->handle = src->handle;
	dst->buf_idx = src->buf_idx;
	dst->dirty_buf = src->dirty_buf;
	d->index = s->index;
	d->type = s->type;
	d->bytesused = s->bytesused;
	d->flags = s->flags;
	d->field = s->field;
	d->timestamp.tv_sec = s->timestamp.tv_sec;
	d->timestamp.tv_usec = s->timestamp.tv_usec;
	d->timecode = s->timecode;
	d->sequence = s->sequence;
	d->memory = s->memory;
	d->m.planes = compat_ptr(s->m.planes);
	d->length = s->length;
	d->reserved2 = s->reserved2;
	d->reserved = s->reserved;
}

static inline void ctc_isp_plane_from32(struct v4l2_plane *dst,
	const struct ctc_isp_plane32 *src)
{
	BUILD_BUG_ON(sizeof(*src) != 60);
	BUILD_BUG_ON(sizeof(src->reserved) != sizeof(dst->reserved));
	memset(dst, 0, sizeof(*dst));
	dst->bytesused = src->bytesused;
	dst->length = src->length;
	/* The VFE imports a DMA-BUF file descriptor from the low word. */
	dst->m.userptr = src->m.userptr;
	dst->data_offset = src->data_offset;
	memcpy(dst->reserved, src->reserved, sizeof(dst->reserved));
}
#endif

