#include "drivers/media/platform/msm/camera_v2/isp/msm_isp_util.c"
#include "drivers/media/platform/msm/camera_v2/isp/ctc_rev11_compat.h"
const unsigned int ctc_layout[] __attribute__((used,section(".ctc_layout"))) = {
  (unsigned int)(sizeof(struct msm_isp_event_data32)),
  (unsigned int)(offsetof(struct msm_isp_event_data32, timestamp)),
  (unsigned int)(offsetof(struct msm_isp_event_data32, mono_timestamp)),
  (unsigned int)(offsetof(struct msm_isp_event_data32, input_intf)),
  (unsigned int)(offsetof(struct msm_isp_event_data32, frame_id)),
  (unsigned int)(offsetof(struct msm_isp_event_data32, u)),
  (unsigned int)(offsetof(struct msm_isp_event_data32, u.stats.stats_mask)),
  (unsigned int)(offsetof(struct msm_isp_event_data32, u.stats.stats_buf_idxs)),
  (unsigned int)(offsetof(struct msm_isp_event_data32, u.buf_done.session_id)),
  (unsigned int)(offsetof(struct msm_isp_event_data32, u.buf_done.stream_id)),
  (unsigned int)(offsetof(struct msm_isp_event_data32, u.buf_done.handle)),
  (unsigned int)(offsetof(struct msm_isp_event_data32, u.buf_done.output_format)),
  (unsigned int)(offsetof(struct msm_isp_event_data32, u.buf_done.buf_idx)),
  (unsigned int)(offsetof(struct msm_isp_event_data32, is_skip_pproc)),
  (unsigned int)(sizeof(struct msm_vfe_input_cfg)),
  (unsigned int)(offsetof(struct msm_vfe_input_cfg, d)),
  (unsigned int)(offsetof(struct msm_vfe_input_cfg, d.pix_cfg.camif_cfg)),
  (unsigned int)(offsetof(struct msm_vfe_input_cfg, d.pix_cfg.input_mux)),
  (unsigned int)(offsetof(struct msm_vfe_input_cfg, d.pix_cfg.pixel_pattern)),
  (unsigned int)(offsetof(struct msm_vfe_input_cfg, d.pix_cfg.input_format)),
  (unsigned int)(offsetof(struct msm_vfe_input_cfg, input_src)),
  (unsigned int)(offsetof(struct msm_vfe_input_cfg, input_pix_clk)),
  (unsigned int)(sizeof(struct ctc_vfe_input56)),
  (unsigned int)(offsetof(struct ctc_vfe_input56, camif)),
  (unsigned int)(offsetof(struct ctc_vfe_input56, input_mux)),
  (unsigned int)(offsetof(struct ctc_vfe_input56, pixel_pattern)),
  (unsigned int)(offsetof(struct ctc_vfe_input56, input_format)),
  (unsigned int)(offsetof(struct ctc_vfe_input56, input_src)),
  (unsigned int)(offsetof(struct ctc_vfe_input56, input_pix_clk)),
  (unsigned int)(CTC_ISP_INPUT_CFG56),
  (unsigned int)(VIDIOC_MSM_VFE_REG_CFG_COMPAT),
  (unsigned int)(VIDIOC_MSM_ISP_REQUEST_BUF),
  (unsigned int)(CTC_ISP_ENQUEUE32),
  (unsigned int)(VIDIOC_MSM_ISP_RELEASE_BUF),
  (unsigned int)(VIDIOC_MSM_ISP_REQUEST_STREAM),
  (unsigned int)(VIDIOC_MSM_ISP_CFG_STREAM),
  (unsigned int)(VIDIOC_MSM_ISP_RELEASE_STREAM),
  (unsigned int)(VIDIOC_MSM_ISP_INPUT_CFG),
  (unsigned int)(VIDIOC_MSM_ISP_SET_SRC_STATE),
  (unsigned int)(VIDIOC_MSM_ISP_REQUEST_STATS_STREAM),
  (unsigned int)(VIDIOC_MSM_ISP_CFG_STATS_STREAM),
  (unsigned int)(VIDIOC_MSM_ISP_RELEASE_STATS_STREAM),
  (unsigned int)(VIDIOC_MSM_ISP_REG_UPDATE_CMD),
  (unsigned int)(VIDIOC_MSM_ISP_UPDATE_STREAM),
  (unsigned int)(CTC_ISP_LIST32),
  (unsigned int)(VIDIOC_MSM_ISP_BUF_DONE),
  (unsigned int)(sizeof(struct msm_vfe_cfg_cmd2_32)),
  (unsigned int)(offsetof(struct msm_vfe_cfg_cmd2_32, num_cfg)),
  (unsigned int)(offsetof(struct msm_vfe_cfg_cmd2_32, cmd_len)),
  (unsigned int)(offsetof(struct msm_vfe_cfg_cmd2_32, frame_id)),
  (unsigned int)(offsetof(struct msm_vfe_cfg_cmd2_32, cfg_data)),
  (unsigned int)(offsetof(struct msm_vfe_cfg_cmd2_32, cfg_cmd)),
  (unsigned int)(sizeof(struct ctc_vfe_list32)),
  (unsigned int)(offsetof(struct ctc_vfe_list32, cfg_cmd)),
  (unsigned int)(offsetof(struct ctc_vfe_list32, next)),
  (unsigned int)(offsetof(struct ctc_vfe_list32, next_size)),
  (unsigned int)(sizeof(struct ctc_isp_qbuf32)),
  (unsigned int)(offsetof(struct ctc_isp_qbuf32, handle)),
  (unsigned int)(offsetof(struct ctc_isp_qbuf32, buf_idx)),
  (unsigned int)(offsetof(struct ctc_isp_qbuf32, buffer)),
  (unsigned int)(offsetof(struct ctc_isp_qbuf32, dirty_buf)),
  (unsigned int)(sizeof(struct ctc_isp_buf32)),
  (unsigned int)(offsetof(struct ctc_isp_buf32, index)),
  (unsigned int)(offsetof(struct ctc_isp_buf32, type)),
  (unsigned int)(offsetof(struct ctc_isp_buf32, bytesused)),
  (unsigned int)(offsetof(struct ctc_isp_buf32, flags)),
  (unsigned int)(offsetof(struct ctc_isp_buf32, field)),
  (unsigned int)(offsetof(struct ctc_isp_buf32, timestamp)),
  (unsigned int)(offsetof(struct ctc_isp_buf32, timecode)),
  (unsigned int)(offsetof(struct ctc_isp_buf32, sequence)),
  (unsigned int)(offsetof(struct ctc_isp_buf32, memory)),
  (unsigned int)(offsetof(struct ctc_isp_buf32, m)),
  (unsigned int)(offsetof(struct ctc_isp_buf32, length)),
  (unsigned int)(offsetof(struct ctc_isp_buf32, reserved2)),
  (unsigned int)(offsetof(struct ctc_isp_buf32, reserved)),
  (unsigned int)(sizeof(struct ctc_isp_plane32)),
  (unsigned int)(offsetof(struct ctc_isp_plane32, bytesused)),
  (unsigned int)(offsetof(struct ctc_isp_plane32, length)),
  (unsigned int)(offsetof(struct ctc_isp_plane32, m)),
  (unsigned int)(offsetof(struct ctc_isp_plane32, data_offset)),
  (unsigned int)(offsetof(struct ctc_isp_plane32, reserved)),
  (unsigned int)(sizeof(struct msm_isp_event_data)),
  (unsigned int)(sizeof(struct v4l2_buffer)),
  (unsigned int)(sizeof(struct v4l2_plane)),
  (unsigned int)(sizeof(struct msm_vfe_cfg_cmd2)),
  (unsigned int)(sizeof(struct msm_vfe_cfg_cmd_list)),
  (unsigned int)(sizeof(struct msm_isp_qbuf_info)),
  (unsigned int)(sizeof(void *)),
};
/* SPDX-License-Identifier: GPL-2.0-only */
/* Fixed input, no device operations. Cross-compiled from the real VFE units. */
static volatile unsigned int ctc_seed = 0xb0150911;
static unsigned int ctc_next(void)
{
	unsigned int x=ctc_seed;
	x^=x<<13;x^=x>>17;x^=x<<5;
	ctc_seed=x;
	return x;
}
static void ctc_pattern(void *buf, unsigned int len)
{
	unsigned char *p=buf;
	while(len--) *p++=(unsigned char)(ctc_next() >> 7);
}
static int ctc_check_event(unsigned char *out, unsigned int seq)
{
	struct msm_isp_event_data in;
	memset(&in,0,sizeof(in));
	in.timestamp.tv_sec=seq==1?2147483647:(seq==2?(-2147483647-1):1510000000+(int)seq);
	in.timestamp.tv_usec=seq*2531;
	in.mono_timestamp.tv_sec=seq+3333;
	in.mono_timestamp.tv_usec=seq*3883;
	in.input_intf=seq%VFE_SRC_MAX;
	in.frame_id=ctc_next();
	if(seq&1){
		in.u.stats.stats_mask=ctc_next();
		ctc_pattern(in.u.stats.stats_buf_idxs,sizeof(in.u.stats.stats_buf_idxs));
	}else{
		in.u.buf_done.session_id=ctc_next();
		in.u.buf_done.stream_id=ctc_next();
		in.u.buf_done.handle=ctc_next();
		in.u.buf_done.output_format=ctc_next();
		in.u.buf_done.buf_idx=seq-2;
	}
	in.is_skip_pproc=seq&1;
	memset(out,0,64);
	memcpy(out,&in,sizeof(in));
#ifdef CONFIG_ARM64
	if(ctc_isp_event32(out))return -14;
	{
		unsigned int j;
		unsigned char tmp[64];
		for(j=0;j<64;j++)tmp[j]=0;
		if(memcmp(out+48,tmp,16))return -15;
	}
#endif
	return 0;
}
static int ctc_check_limits(void)
{
#ifdef CONFIG_ARM64
	struct msm_isp_event_data in;
	unsigned char tmp[64];
	unsigned int i;
	for(i=0;i<8;i++){
		long value= i&1 ? -2147483649L : 2147483648L;
		memset(&in,0,sizeof(in));
		switch (i/2) {
		case 0:in.timestamp.tv_sec=value;break;
		case 1:in.timestamp.tv_usec=value;break;
		case 2:in.mono_timestamp.tv_sec=value;break;
		case 3:in.mono_timestamp.tv_usec=value;break;
		}
		memcpy(tmp,&in,sizeof(in));
		if(ctc_isp_event32(tmp)!=-EOVERFLOW || memcmp(tmp,&in,sizeof(in)))return -16;
	}
#endif
	return 0;
}
static int ctc_check_pix(unsigned char *out, unsigned int seq)
{
	struct ctc_vfe_input56 in;
	struct msm_vfe_input_cfg cfg;
	ctc_pattern(&in,sizeof(in));
	in.input_src=seq%VFE_SRC_MAX;
	in.input_pix_clk=120000000+seq;
	if(ctc_isp_expand56(CTC_ISP_INPUT_CFG56,&in,&cfg))return -21;
	if(in.input_src!=cfg.input_src || in.input_pix_clk!=cfg.input_pix_clk)return -22;
	if(in.input_src==VFE_PIX_0){
		if(memcmp(in.camif,&cfg.d.pix_cfg.camif_cfg,sizeof(in.camif)))return -23;
		if(in.input_mux!=cfg.d.pix_cfg.input_mux || in.pixel_pattern!=cfg.d.pix_cfg.pixel_pattern ||
		    in.input_format!=cfg.d.pix_cfg.input_format)return -24;
	}else if(memcmp(in.camif,&cfg.d.rdi_cfg,sizeof(cfg.d.rdi_cfg)))return -25;
	memcpy(out,&cfg,sizeof(cfg));
	in.input_src=VFE_SRC_MAX;
	if(ctc_isp_expand56(CTC_ISP_INPUT_CFG56,&in,&cfg)!=-EINVAL)return -26;
	in.input_src=VFE_PIX_0;
	if(ctc_isp_expand56(0,&in,&cfg)!=-EINVAL)return -27;
	return 0;
}
#ifdef CONFIG_ARM64
#define CTC_U_CFG struct msm_vfe_cfg_cmd2_32
#define CTC_U_QUE struct ctc_isp_qbuf32
#define CTC_U_PLANE struct ctc_isp_plane32
#else
#define CTC_U_CFG struct msm_vfe_cfg_cmd2
#define CTC_U_QUE struct msm_isp_qbuf_info
#define CTC_U_PLANE struct v4l2_plane
#endif
static int ctc_check_queue(unsigned char *out, unsigned int seq)
{
	CTC_U_CFG config;
	CTC_U_QUE queue;
	CTC_U_PLANE plane;
	struct msm_vfe_cfg_cmd2 cfg;
	struct msm_isp_qbuf_info q;
	struct v4l2_plane p;
	unsigned int *v=(unsigned int *)out;
	ctc_pattern(&config,sizeof(config));
	ctc_pattern(&queue,sizeof(queue));
	ctc_pattern(&plane,sizeof(plane));
	queue.buffer.length=(seq&3)==3?3:(seq&3)+1;
	queue.dirty_buf=seq%2;
	queue.buffer.timestamp.tv_sec=(int)ctc_next();
	queue.buffer.timestamp.tv_usec=seq*563;
	plane.m.userptr=seq+4;
#ifdef CONFIG_ARM64
	{
		struct ctc_vfe_legacy32 old;
		old.num_cfg=config.num_cfg;
		old.cmd_len=config.cmd_len;
		old.cfg_data=config.cfg_data;
		old.cfg_cmd=config.cfg_cmd;
		ctc_isp_legacy_from32(&cfg,&old);
		if(cfg.frame_id || cfg.num_cfg!=old.num_cfg || cfg.cmd_len!=old.cmd_len ||
		    (unsigned long)cfg.cfg_data!=old.cfg_data || (unsigned long)cfg.cfg_cmd!=old.cfg_cmd)return -31;
	}
	ctc_isp_cfg_from32(&cfg,&config);
	ctc_isp_qbuf_from32(&q,&queue);
	ctc_isp_plane_from32(&p,&plane);
	if((unsigned long)cfg.cfg_data!=config.cfg_data ||
	   (unsigned long)cfg.cfg_cmd!=config.cfg_cmd ||
	   (unsigned long)q.buffer.m.planes!=queue.buffer.m.planes ||
	   q.buffer.timestamp.tv_sec!=queue.buffer.timestamp.tv_sec ||
	   q.buffer.timestamp.tv_usec!=queue.buffer.timestamp.tv_usec ||
	   p.m.userptr!=plane.m.userptr)return -32;
#else
	cfg=config;q=queue;p=plane;
#endif
	*v++=cfg.num_cfg;*v++=cfg.cmd_len;*v++=cfg.frame_id;
	*v++=(unsigned long)cfg.cfg_data; *v++=(unsigned long)cfg.cfg_cmd;
	*v++=q.handle; *v++=q.buf_idx;*v++=q.dirty_buf;
	*v++=q.buffer.index;*v++=q.buffer.type;*v++=q.buffer.bytesused;
	*v++=q.buffer.flags;*v++=q.buffer.field;
	*v++=q.buffer.timestamp.tv_sec;*v++=q.buffer.timestamp.tv_usec;
	memcpy(v,&q.buffer.timecode,sizeof(q.buffer.timecode));v+=sizeof(q.buffer.timecode)/4;
	*v++=q.buffer.sequence;*v++=q.buffer.memory;*v++=(unsigned long)q.buffer.m.planes;
	*v++=q.buffer.length;*v++=q.buffer.reserved2;*v++=q.buffer.reserved;
	*v++=p.bytesused;*v++=p.length;*v++=p.m.userptr;*v++=p.data_offset;
	memcpy(v,p.reserved,sizeof(p.reserved));v+=sizeof(p.reserved)/4;
	return (unsigned char *)v-out;
}
int ctc_vectors(unsigned char *output)
{
	unsigned int i;
	int r;
	unsigned char *p=output;
	r=ctc_check_limits();
	if(r)return r;
	for(i=0;i<256;i++){
		r=ctc_check_event(p,i);if(r)return r;
		p+=64;
		r=ctc_check_pix(p,i);if(r)return r;
		p+=72;
		r=ctc_check_queue(p,i);if(r<=0)return r;
		p+=r;
	}
	return p-output;
}

