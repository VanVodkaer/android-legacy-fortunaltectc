"""Run the exact old and new mdss_mdp_overlay_pan_display on simulated MDSS.
No device attached. The original zero-address path must reproduce the missing
overlay, then both halves of the real ION allocation must work after the patch.
"""
from recovery_fb import *
import subprocess as sp,os,json
root=Path(os.environ['TOP'])
build=Path(os.environ.get('FB_WORK',root/'build/ctcfb01'))
old=(root/'kernel28t'/target).read_text()
new=(build/'src'/target).read_text()
guard(new==modify(old),'unexpected output')
support=r'''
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
'''
suite=r'''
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
'''
src=support+function(old).replace('mdss_mdp_overlay_pan_display','previous_pan')+'\n'+predicate+function(new)+'\n'+suite
file=build/'display-tests.c';file.write_text(src)
records={}
for name,cc,exe in [('host',['gcc'],[]),('arm',['arm-linux-gnueabi-gcc','--sysroot='+str(root/'cross'),'-marm','-march=armv7-a'],['qemu-arm-static'])]:
    dest=build/('test-'+name)
    sp.run(cc+['-O2','-Wall','-Werror','-static','-o',dest,file],check=True)
    result=sp.check_output(exe+[dest],text=True).strip()
    print(name,result)
    records[name]=result
guard(records['host']==records['arm'],'test mismatch')
(build/'display-tests.json').write_text(json.dumps(records,indent=2)+'\n')

