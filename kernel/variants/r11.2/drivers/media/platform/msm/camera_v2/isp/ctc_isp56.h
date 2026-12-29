/* SPDX-License-Identifier: GPL-2.0-only */
/* R11, MSM8916. The camera HAL sends the pre-subsample, ARM32 layout. */
#ifndef CTC_ISP56_H
#define CTC_ISP56_H

struct ctc_vfe_input56 {
	unsigned char camif[36]; /* or the shorter rdi union member */
	unsigned int input_mux;
	unsigned int pixel_pattern;
	unsigned int input_format;
	unsigned int input_src;
	unsigned int input_pix_clk;
};

#define CTC_ISP_INPUT_CFG56 \
	_IOWR('V', BASE_VIDIOC_PRIVATE + 7, struct ctc_vfe_input56)

static inline int ctc_isp_expand56(unsigned int cmd, const void *arg,
	struct msm_vfe_input_cfg *out)
{
	const struct ctc_vfe_input56 *in = arg;

	BUILD_BUG_ON(sizeof(*in) != 56);
	BUILD_BUG_ON(sizeof(*out) != 72);
	BUILD_BUG_ON(offsetof(struct msm_vfe_camif_cfg, subsample_cfg) != 36);
	BUILD_BUG_ON(offsetof(struct msm_vfe_pix_cfg, input_mux) != 52);
	BUILD_BUG_ON(offsetof(struct msm_vfe_input_cfg, input_src) != 64);
	BUILD_BUG_ON(offsetof(struct msm_vfe_input_cfg, input_pix_clk) != 68);
	BUILD_BUG_ON(sizeof(out->d.rdi_cfg) > sizeof(in->camif));

	if (cmd != CTC_ISP_INPUT_CFG56 || !in || !out ||
	    in->input_src >= VFE_SRC_MAX)
		return -EINVAL;
	memset(out, 0, sizeof(*out));
	out->input_src = in->input_src;
	out->input_pix_clk = in->input_pix_clk;
	if (out->input_src == VFE_PIX_0) {
		memcpy(&out->d.pix_cfg.camif_cfg, in->camif, sizeof(in->camif));
		out->d.pix_cfg.input_mux = in->input_mux;
		out->d.pix_cfg.pixel_pattern = in->pixel_pattern;
		out->d.pix_cfg.input_format = in->input_format;
	} else {
		memcpy(&out->d.rdi_cfg, in->camif, sizeof(out->d.rdi_cfg));
	}
	return 0;
}
#endif
