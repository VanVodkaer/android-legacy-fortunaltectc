
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <linux/fb.h>
typedef uint32_t u32;
typedef uint64_t u64;
#define PAGE_SIZE 4096
#define MDSS_MDP_MIXER_MUX_LEFT 0
#define MDSS_MDP_MIXER_MUX_RIGHT 1
#define MAX_MIXER_WIDTH 2048
#define MDP_BLOCK_POWER_ON 1
#define MDP_BLOCK_POWER_OFF 0
#define DCM_ENTER 101
#define MIPI_CMD_PANEL 102
#define IS_ERR_VALUE(v) ((v)<0)
#define IS_ERR_OR_NULL(p) ((p)==NULL || (intptr_t)(p)==-1)
#define pr_err(...) ((void)0)
#define pr_info_once(...) ((void)0)
struct fb_info {struct fb_fix_screeninfo fix;struct fb_var_screeninfo var;void *screen_base;};
struct mdss_mdp_data {struct {u64 addr;u32 len;}p[1];int num_planes;};
struct mdss_mdp_pipe {struct mdss_mdp_data back_buf;int has_buf;};
struct mdss_overlay_private {int *ctl;int ov_lock;int borderfill_enable;};
struct msm_fb_data_type {
    int index;
    struct fb_info *fbi;
    int panel_power_on,dcm_state;
    struct {int type;}panel;
    struct {int (*kickoff_fnc)(struct msm_fb_data_type *,void*);}mdp;
    u64 iova;int split_display;void *fb_ion_handle,*fb_ion_client;
};
static int refs,clocks,starts,map,commits,presents,fail,order,starts_before_attach,switches;
static struct mdss_mdp_pipe pipes[2];
static struct mdss_overlay_private data;
static struct msm_fb_data_type board;
static struct fb_info fb;
static struct mdss_overlay_private *mfd_to_mdp5_data(struct msm_fb_data_type *m){ return &data; }
static int mutex_lock_interruptible(int *p){assert(*p==0);if(fail==1)return 1;*p=1;return 0;}
static void mutex_unlock(int *p){assert(*p==1);*p=0;}
static void mdss_mdp_clk_ctrl(int en,bool irq){clocks+=en?1:-1;assert(clocks>=0);}
static int mdss_iommu_ctrl(int en){refs+=en?1:-1;assert(refs>=0);if(en)order++;return (fail==2&&en)?-1:refs;}
static int mdss_mdp_overlay_start(struct msm_fb_data_type *m){starts++;starts_before_attach=order==0;order++;return fail==3?-1:0;}
static int mdss_mdp_overlay_get_fb_pipe(struct msm_fb_data_type *m,struct mdss_mdp_pipe **p,int id){*p=pipes+id;return fail==4?-1:0;}
static int mdss_mdp_pipe_map(struct mdss_mdp_pipe *p){if(fail==5)return 1;map++;return 0;}
static void mdss_mdp_pipe_unmap(struct mdss_mdp_pipe *p){assert(map);map--;}
static bool is_mdss_iommu_attached(void){return refs && fail!=6 && !(fail==7 && switches++);}
static int submit(struct msm_fb_data_type *m,void *p){
    commits++;if(pipes[0].has_buf){presents++;assert(data.ov_lock==0);}
    return 0;
}
static void reset(void){
    refs=clocks=starts=map=commits=presents=fail=order=starts_before_attach=switches=0;
    memset(&fb,0,sizeof(fb));memset(&board,0,sizeof(board));memset(pipes,0,sizeof(pipes));memset(&data,0,sizeof(data));
    data.ctl=&starts;board.fbi=&fb;board.panel_power_on=1;board.mdp.kickoff_fnc=submit;
    fb.fix.line_length=2176;fb.fix.smem_len=4177920;fb.screen_base=&fb;
    board.iova=0x162000;board.fb_ion_handle=&map;board.fb_ion_client=&refs;
    fb.var.bits_per_pixel=32;fb.var.yres_virtual=1920;fb.var.yres=960;
    fb.var.xres=fb.var.xres_virtual=540;fb.var.activate=FB_ACTIVATE_VBL;
}
static void previous_pan(struct msm_fb_data_type *mfd)
{
	struct mdss_mdp_data *buf;
	struct mdss_mdp_pipe *pipe;
	struct fb_info *fbi;
	struct mdss_overlay_private *mdp5_data;
	u32 offset;
	int bpp, ret;

	if (!mfd)
		return;

	fbi = mfd->fbi;
	mdp5_data = mfd_to_mdp5_data(mfd);

	if (!mdp5_data || !mdp5_data->ctl)
		return;

	if (!fbi->fix.smem_start || fbi->fix.smem_len == 0 ||
			mdp5_data->borderfill_enable) {
		mfd->mdp.kickoff_fnc(mfd, NULL);
		return;
	}

	if (mutex_lock_interruptible(&mdp5_data->ov_lock))
		return;

	if ((!mfd->panel_power_on) && !((mfd->dcm_state == DCM_ENTER) &&
				(mfd->panel.type == MIPI_CMD_PANEL))) {
		mutex_unlock(&mdp5_data->ov_lock);
		return;
	}

	mdss_mdp_clk_ctrl(MDP_BLOCK_POWER_ON, false);

	ret = mdss_iommu_ctrl(1);
	if (IS_ERR_VALUE(ret)) {
		pr_err("IOMMU attach failed\n");
		goto pan_display_error;
	}

	bpp = fbi->var.bits_per_pixel / 8;
	offset = fbi->var.xoffset * bpp +
		 fbi->var.yoffset * fbi->fix.line_length;

	if (offset > fbi->fix.smem_len) {
		pr_err("invalid fb offset=%u total length=%u\n",
		       offset, fbi->fix.smem_len);
		goto pan_display_error;
	}

	ret = mdss_mdp_overlay_start(mfd);
	if (ret) {
		pr_err("unable to start overlay %d (%d)\n", mfd->index, ret);
		goto pan_display_error;
	}

	ret = mdss_mdp_overlay_get_fb_pipe(mfd, &pipe,
					MDSS_MDP_MIXER_MUX_LEFT);
	if (ret) {
		pr_err("unable to allocate base pipe\n");
		goto pan_display_error;
	}

	if (mdss_mdp_pipe_map(pipe)) {
		pr_err("unable to map base pipe\n");
		goto pan_display_error;
	}

	buf = &pipe->back_buf;
	if (is_mdss_iommu_attached()) {
		if (!mfd->iova) {
			pr_err("mfd iova is zero\n");
			mdss_mdp_pipe_unmap(pipe);
			goto pan_display_error;
		}
		buf->p[0].addr = mfd->iova;
	} else {
		buf->p[0].addr = fbi->fix.smem_start;
	}

	buf->p[0].addr += offset;
	buf->p[0].len = fbi->fix.smem_len - offset;
	buf->num_planes = 1;
	pipe->has_buf = 1;
	mdss_mdp_pipe_unmap(pipe);

	if (fbi->var.xres > MAX_MIXER_WIDTH || mfd->split_display) {
		ret = mdss_mdp_overlay_get_fb_pipe(mfd, &pipe,
					   MDSS_MDP_MIXER_MUX_RIGHT);
		if (ret) {
			pr_err("unable to allocate right base pipe\n");
			goto pan_display_error;
		}
		if (mdss_mdp_pipe_map(pipe)) {
			pr_err("unable to map right base pipe\n");
			goto pan_display_error;
		}

		pipe->back_buf = *buf;
		pipe->has_buf = 1;
		mdss_mdp_pipe_unmap(pipe);
	}
	mutex_unlock(&mdp5_data->ov_lock);

	if ((fbi->var.activate & FB_ACTIVATE_VBL) ||
	    (fbi->var.activate & FB_ACTIVATE_FORCE))
		mfd->mdp.kickoff_fnc(mfd, NULL);

	mdss_iommu_ctrl(0);
	mdss_mdp_clk_ctrl(MDP_BLOCK_POWER_OFF, false);
	return;

pan_display_error:
	mdss_iommu_ctrl(0);
	mdss_mdp_clk_ctrl(MDP_BLOCK_POWER_OFF, false);
	mutex_unlock(&mdp5_data->ov_lock);
}
/* The Rev11 recovery uses fbdev, including the first frame after LK.
 * mdss_fb_alloc_fb_ion_memory() publishes screen_base + smem_len + iova.
 * It never sets smem_start for this non-contiguous allocation. Do not
 * invent a physical address or use an IOVA as a physical fallback.
 */
static bool ctc_recovery_scanout(struct msm_fb_data_type *mfd,
                                 struct fb_info *fb)
{
    u32 stride = fb->fix.line_length;
    u32 y = fb->var.yoffset;

    return !mfd->index && !fb->fix.smem_start &&
        fb->var.xres == 540 && fb->var.yres == 960 &&
        fb->var.xres_virtual == 540 && fb->var.yres_virtual == 1920 &&
        fb->var.bits_per_pixel == 32 && !fb->var.xoffset &&
        (y == 0 || y == 960) && stride == 2176 &&
        fb->fix.smem_len == 2176U * 1920U &&
        !IS_ERR_OR_NULL(fb->screen_base) &&
        !IS_ERR_OR_NULL(mfd->fb_ion_handle) &&
        !IS_ERR_OR_NULL(mfd->fb_ion_client) &&
        mfd->iova && !(mfd->iova & (PAGE_SIZE - 1)) &&
        (u64)mfd->iova + fb->fix.smem_len <= (1ULL << 32);
}

static void mdss_mdp_overlay_pan_display(struct msm_fb_data_type *mfd)
{
	struct mdss_mdp_data *buf;
	struct mdss_mdp_pipe *pipe;
	struct fb_info *fbi;
	struct mdss_overlay_private *mdp5_data;
	u32 offset;
	int bpp, ret;
	bool ctc_ion;

	if (!mfd)
		return;

	fbi = mfd->fbi;
	mdp5_data = mfd_to_mdp5_data(mfd);

	if (!mdp5_data || !mdp5_data->ctl)
		return;

	ctc_ion = ctc_recovery_scanout(mfd, fbi);
	if ((!fbi->fix.smem_start && !ctc_ion) || !fbi->fix.smem_len ||
			mdp5_data->borderfill_enable) {
		mfd->mdp.kickoff_fnc(mfd, NULL);
		return;
	}

	if (mutex_lock_interruptible(&mdp5_data->ov_lock))
		return;

	if ((!mfd->panel_power_on) && !((mfd->dcm_state == DCM_ENTER) &&
				(mfd->panel.type == MIPI_CMD_PANEL))) {
		mutex_unlock(&mdp5_data->ov_lock);
		return;
	}

	/* Use the normal overlay startup / continuous splash cleanup order.
	 * No clock or IOMMU reference is owned until this call succeeds. */
	if (ctc_ion) {
		ret = mdss_mdp_overlay_start(mfd);
		if (ret) {
			pr_err("CTC fb0 start failed %d\n", ret);
			mutex_unlock(&mdp5_data->ov_lock);
			return;
		}
	}

	mdss_mdp_clk_ctrl(MDP_BLOCK_POWER_ON, false);

	ret = mdss_iommu_ctrl(1);
	if (IS_ERR_VALUE(ret)) {
		pr_err("IOMMU attach failed\n");
		goto pan_display_error;
	}

	if (ctc_ion && !is_mdss_iommu_attached()) {
		pr_err("CTC fb0 missing IOMMU attachment\n");
		goto pan_display_error;
	}

	bpp = fbi->var.bits_per_pixel / 8;
	offset = fbi->var.xoffset * bpp +
		 fbi->var.yoffset * fbi->fix.line_length;

	if (offset > fbi->fix.smem_len) {
		pr_err("invalid fb offset=%u total length=%u\n",
		       offset, fbi->fix.smem_len);
		goto pan_display_error;
	}

	if (!ctc_ion) {
		ret = mdss_mdp_overlay_start(mfd);
		if (ret) {
			pr_err("unable to start overlay %d (%d)\n", mfd->index, ret);
			goto pan_display_error;
		}
	}

	ret = mdss_mdp_overlay_get_fb_pipe(mfd, &pipe,
					MDSS_MDP_MIXER_MUX_LEFT);
	if (ret) {
		pr_err("unable to allocate base pipe\n");
		goto pan_display_error;
	}

	if (mdss_mdp_pipe_map(pipe)) {
		pr_err("unable to map base pipe\n");
		goto pan_display_error;
	}

	buf = &pipe->back_buf;
	if (is_mdss_iommu_attached()) {
		if (!mfd->iova) {
			pr_err("mfd iova is zero\n");
			mdss_mdp_pipe_unmap(pipe);
			goto pan_display_error;
		}
		buf->p[0].addr = mfd->iova;
	} else {
		if (ctc_ion) {
			mdss_mdp_pipe_unmap(pipe);
			goto pan_display_error;
		}
		buf->p[0].addr = fbi->fix.smem_start;
	}

	buf->p[0].addr += offset;
	buf->p[0].len = fbi->fix.smem_len - offset;
	buf->num_planes = 1;
	pipe->has_buf = 1;
	mdss_mdp_pipe_unmap(pipe);

	if (fbi->var.xres > MAX_MIXER_WIDTH || mfd->split_display) {
		ret = mdss_mdp_overlay_get_fb_pipe(mfd, &pipe,
					   MDSS_MDP_MIXER_MUX_RIGHT);
		if (ret) {
			pr_err("unable to allocate right base pipe\n");
			goto pan_display_error;
		}
		if (mdss_mdp_pipe_map(pipe)) {
			pr_err("unable to map right base pipe\n");
			goto pan_display_error;
		}

		pipe->back_buf = *buf;
		pipe->has_buf = 1;
		mdss_mdp_pipe_unmap(pipe);
	}
	mutex_unlock(&mdp5_data->ov_lock);

	if (ctc_ion || (fbi->var.activate & FB_ACTIVATE_VBL) ||
	    (fbi->var.activate & FB_ACTIVATE_FORCE)) {
		ret = mfd->mdp.kickoff_fnc(mfd, NULL);
		if (ctc_ion && !ret)
			pr_info_once("CTC fb0: ION frame submitted to MDSS\n");
	}

	mdss_iommu_ctrl(0);
	mdss_mdp_clk_ctrl(MDP_BLOCK_POWER_OFF, false);
	return;

pan_display_error:
	mdss_iommu_ctrl(0);
	mdss_mdp_clk_ctrl(MDP_BLOCK_POWER_OFF, false);
	mutex_unlock(&mdp5_data->ov_lock);
}

static int runs;
static void balanced(void){assert(!map&&!clocks&&!refs&&!data.ov_lock);runs++;}
static void skip(void){mdss_mdp_overlay_pan_display(&board);balanced();assert(!presents);}
int main(void){
    reset();previous_pan(&board);balanced();
    assert(commits==1 && starts==0 && !presents);
    for(int a=0;a<3;a++)for(int y=0;y<=960;y+=960){
        reset();fb.var.activate=a==0?0:(a==1?FB_ACTIVATE_VBL:FB_ACTIVATE_FORCE);fb.var.yoffset=y;
        mdss_mdp_overlay_pan_display(&board);balanced();
        assert(presents==1 && commits==1 && starts==1 && starts_before_attach);
        assert(pipes[0].back_buf.p[0].addr==board.iova+2176*y);
        assert(pipes[0].back_buf.p[0].len==4177920-2176*y);
        assert(pipes[0].back_buf.num_planes==1);
    }
    for(int mode=1;mode<=7;mode++){reset();fail=mode;skip();}
    reset();board.index=1;skip();
    reset();board.panel_power_on=0;skip();
    reset();board.fb_ion_client=NULL;skip();
    reset();board.fb_ion_handle=(void*)-1;skip();
    reset();fb.screen_base=NULL;skip();
    reset();fb.var.yres_virtual=960;skip();
    reset();fb.var.xoffset=1;skip();
    reset();fb.var.yoffset=1;skip();
    reset();fb.var.yoffset=1920;skip();
    reset();fb.var.bits_per_pixel=24;skip();
    reset();fb.var.xres=544;skip();
    reset();fb.fix.line_length=2160;skip();
    reset();fb.fix.smem_len=4177919;skip();
    reset();fb.fix.smem_len=0;skip();
    reset();board.iova=0;skip();
    reset();board.iova=4097;skip();
    reset();board.iova=0xfff00000ULL;skip();
    reset();data.ctl=NULL;skip();
    reset();data.borderfill_enable=1;skip();
    reset();fb.fix.smem_start=0x123000;mdss_mdp_overlay_pan_display(&board);balanced();
    assert(presents==1 && !starts_before_attach);
    reset();fb.fix.smem_start=0x123000;fb.var.activate=0;skip();
    reset();fb.fix.smem_start=0x123000;fail=6;mdss_mdp_overlay_pan_display(&board);balanced();
    assert(presents==1 && pipes[0].back_buf.p[0].addr==fb.fix.smem_start);
    printf("PASS %d cases: original blank reproduced, double buffer, failures, unchanged legacy path\n",runs);
    return 0;
}
