"""Generate a single-file, Recovery-only MDSS framebuffer change on the Rev11 board.
It does not alter the DTB, Android boot, ramdisk, partition layout or policy.
"""
from pathlib import Path
import hashlib,difflib,sys
target='drivers/video/msm/mdss/mdss_mdp_overlay.c'
original='dd9e9fcc2df8a619e898d1e72e49e3f1656c9cc03ed68e7b1c021530789ff642'
def guard(value,msg):
    if not value:raise ValueError(msg)
predicate='''/* The Rev11 recovery uses fbdev, including the first frame after LK.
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

'''
def function(src):
    start=src.index('static void mdss_mdp_overlay_pan_display(struct msm_fb_data_type *mfd)\n{')
    end=src.index('\n}',start)+2
    return src[start:end]
def modify(src):
    f=function(src)
    def replace(a,b):
        nonlocal f
        guard(f.count(a)==1,a[:45])
        f=f.replace(a,b)
    replace('\tint bpp, ret;','\tint bpp, ret;\n\tbool ctc_ion;')
    replace('\tif (!fbi->fix.smem_start || fbi->fix.smem_len == 0 ||',
        '\tctc_ion = ctc_recovery_scanout(mfd, fbi);\n\tif ((!fbi->fix.smem_start && !ctc_ion) || !fbi->fix.smem_len ||')
    # The standard overlay PLAY path starts the controller first. Without
    # this ordering, a live LK splash may still be fetching from physical RAM
    # when the IOMMU is turned on.
    old='''\tret = mdss_mdp_overlay_start(mfd);
\tif (ret) {
\t\tpr_err("unable to start overlay %d (%d)\\n", mfd->index, ret);
\t\tgoto pan_display_error;
\t}'''
    replace(old,'\tif (!ctc_ion) {\n'+'\n'.join('\t'+l for l in old.splitlines())+'\n\t}')
    line='\tmdss_mdp_clk_ctrl(MDP_BLOCK_POWER_ON, false);'
    replace(line,'''	/* Use the normal overlay startup / continuous splash cleanup order.
	 * No clock or IOMMU reference is owned until this call succeeds. */
	if (ctc_ion) {
		ret = mdss_mdp_overlay_start(mfd);
		if (ret) {
			pr_err("CTC fb0 start failed %d\\n", ret);
			mutex_unlock(&mdp5_data->ov_lock);
			return;
		}
	}

'''+line)
    replace('\tbpp = fbi->var.bits_per_pixel / 8;', '''	if (ctc_ion && !is_mdss_iommu_attached()) {
		pr_err("CTC fb0 missing IOMMU attachment\\n");
		goto pan_display_error;
	}

	bpp = fbi->var.bits_per_pixel / 8;''')
    replace('\t\tbuf->p[0].addr = fbi->fix.smem_start;', '''		if (ctc_ion) {
			mdss_mdp_pipe_unmap(pipe);
			goto pan_display_error;
		}
		buf->p[0].addr = fbi->fix.smem_start;''')
    replace('''	if ((fbi->var.activate & FB_ACTIVATE_VBL) ||
	    (fbi->var.activate & FB_ACTIVATE_FORCE))
		mfd->mdp.kickoff_fnc(mfd, NULL);''','''	if (ctc_ion || (fbi->var.activate & FB_ACTIVATE_VBL) ||
	    (fbi->var.activate & FB_ACTIVATE_FORCE)) {
		ret = mfd->mdp.kickoff_fnc(mfd, NULL);
		if (ctc_ion && !ret)
			pr_info_once("CTC fb0: ION frame submitted to MDSS\\n");
	}''')
    return src.replace(function(src),predicate+f)
def make(path,out):
    file=path/target
    st=file.stat()
    guard(not file.is_symlink() and st.st_nlink==1,'source must be an independent copy')
    src=file.read_text()
    guard(hashlib.sha256(src.encode()).hexdigest()==original,'wrong driver revision')
    new=modify(src)
    out.mkdir(exist_ok=True,parents=True)
    patch=''.join(difflib.unified_diff(src.splitlines(True),new.splitlines(True),'a/'+target,'b/'+target,n=5))
    (out/'rev11-mdss-fbdev.patch').write_text(patch)
    file.write_text(new)
    print('MDSS patched',hashlib.sha256(new.encode()).hexdigest(),flush=True)
if __name__=='__main__':make(*[Path(s) for s in sys.argv[1:]])

