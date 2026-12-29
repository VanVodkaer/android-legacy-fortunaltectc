"""Compare ARM32 display message layouts and exercise the CTC command map.

Runs against the two source trees using ordinary memory. No framebuffer I/O.
"""
import os,subprocess
from pathlib import Path
from bootimage import require
top=Path(os.environ["TOP"])
fb=(top/"kernel28r/drivers/video/msm/mdss/mdss_fb.c").read_text()
start=fb.index("struct ctc_mdp_commit_r {")
spec=fb[start:fb.index("#endif",start)]
head=r'''
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/ioctl.h>
#define __user
#define BUILD_BUG_ON(expr) _Static_assert(!(expr),#expr)
#include "msm_mdp.h"
'''
test=r'''
int main(void)
{
    unsigned int n=0;
    for(unsigned int i=0;i<3;i++) {
        static const unsigned int ids[]={164,135,140};
        for(unsigned int dir=0;dir<=_IOC_DIRMASK;dir++)
        for(unsigned int len=0;len<=_IOC_SIZEMASK;len++) {
            unsigned int c=_IOC(dir,'m',ids[i],len);
            unsigned int want=c;
            if (c==0x40c86da4U) want=0x40b86da4U;
            if (c==0xc2d46d87U) want=0xc2d06d87U;
            if (c==0x82d46d8cU) want=0x82d06d8cU;
            if(ctc_single_panel_cmd(c)!=want) return 3;
            n++;
        }
    }
    if(n!=196608) return 4;
    printf("PASS %u ARM32 display command layouts. Only the 3 matching R commands translate.\n",n);
    return 0;
}
'''
def layout(which):
    r=which=="kernel18"
    code=head+("" if r else spec)
    code+=r'''
int main(void)
{
    const unsigned int fields[]={
        sizeof(struct mdp_display_commit)+EXTRA_ROI,offsetof(struct mdp_display_commit,ROI),
        offsetof(struct mdp_display_commit,var),offsetof(struct mdp_display_commit,wait_for_finish),
        sizeof(struct mdp_overlay)+EXTRA_COLOR,offsetof(struct mdp_overlay,src),
        offsetof(struct mdp_overlay,src_rect),offsetof(struct mdp_overlay,dst_rect),
        offsetof(struct mdp_overlay,id),offsetof(struct mdp_overlay,overlay_pp_cfg),
        offsetof(struct mdp_overlay,scale),sizeof(struct mdp_scale_data),
        sizeof(struct mdp_overlay_list),MSMFB_BUFFER_SYNC,MSMFB_OVERLAY_PREPARE
    };
    for(size_t i=0;i<sizeof(fields)/sizeof(fields[0]);i++)
        printf("%u ",fields[i]);
    return 0;
}
'''.replace("EXTRA_ROI","0" if r else "16").replace("EXTRA_COLOR","0" if r else "4").replace("ROI","l_roi" if r else "roi")
    return run(which,code)
def run(which,code):
    target=top/"build"/("ctc-mdp-"+which)
    subprocess.run(["arm-linux-gnueabi-gcc","--sysroot="+str(top/"cross"),"-std=gnu11",
                    "-iquote",str(top/which/"include/uapi/linux"),"-O2","-static","-marm",
                    "-march=armv7-a","-Werror","-Wall","-Wextra","-Wno-unused-function",
                    "-x","c","-","-o",target],text=True,input=code,check=True)
    return subprocess.check_output(["qemu-arm-static",target],text=True).strip()
base=layout("kernel28r")
require(base==layout("kernel18"),"display prefix, buffer sync or prepare mismatch")
print("PASS ARM32 commit 184/200 and overlay 720/724 byte layouts, shared offsets and sync ABI")
print(run("kernel28r",head+spec+test))
