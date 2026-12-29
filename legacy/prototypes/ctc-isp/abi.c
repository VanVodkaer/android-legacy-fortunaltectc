#include <linux/kernel.h>
#include <linux/types.h>
#include <media/msmb_camera.h>
#include <media/msmb_generic_buf_mgr.h>
#include <media/msmb_pproc.h>
#include <media/msmb_ispif.h>
#define SIZE(x) const unsigned int size_##x = sizeof(struct x);
#define OFF(x,y) const unsigned int offset_##x##_##y = __builtin_offsetof(struct x, y);
#define CMD(x) const unsigned int command_##x = x;
#define VALUE(x) const unsigned int value_##x = x;
#include <media/msmb_isp.h>
CMD(VIDIOC_MSM_VFE_REG_CFG)
CMD(VIDIOC_MSM_ISP_REQUEST_BUF)
CMD(VIDIOC_MSM_ISP_ENQUEUE_BUF)
CMD(VIDIOC_MSM_ISP_RELEASE_BUF)
CMD(VIDIOC_MSM_ISP_REQUEST_STREAM)
CMD(VIDIOC_MSM_ISP_CFG_STREAM)
CMD(VIDIOC_MSM_ISP_RELEASE_STREAM)
CMD(VIDIOC_MSM_ISP_INPUT_CFG)
CMD(VIDIOC_MSM_ISP_SET_SRC_STATE)
CMD(VIDIOC_MSM_ISP_REQUEST_STATS_STREAM)
CMD(VIDIOC_MSM_ISP_CFG_STATS_STREAM)
CMD(VIDIOC_MSM_ISP_RELEASE_STATS_STREAM)
CMD(VIDIOC_MSM_ISP_UPDATE_STREAM)
CMD(VIDIOC_MSM_VFE_REG_LIST_CFG)
OFF(msm_vfe_input_cfg,input_src) OFF(msm_vfe_input_cfg,input_pix_clk) OFF(msm_vfe_pix_cfg,input_mux) OFF(msm_vfe_pix_cfg,input_format)
