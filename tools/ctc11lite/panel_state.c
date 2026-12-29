/* SPDX-License-Identifier: GPL-2.0-only
 * Inspect an already configured 540x960 TWRP display. No pixels are accessed.
 * Optional: request a VBL refresh of exactly the current contents. Do not
 * change the geometry, clock, pixel format or displayed buffer.
 */
#include <fcntl.h>
#include <linux/fb.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <string.h>
#include <stdlib.h>
static int check(int fd, struct fb_var_screeninfo *v) {
    struct fb_fix_screeninfo f;
    if(ioctl(fd,FBIOGET_FSCREENINFO,&f) || ioctl(fd,FBIOGET_VSCREENINFO,v)) {
        perror("fb query");return 2;
    }
    printf("fb=%.16s %ux%u virtual=%ux%u stride=%u bits=%u len=%u x=%u y=%u activate=%#x pix=%u,%u,%u,%u\n",
        f.id,v->xres,v->yres,v->xres_virtual,v->yres_virtual,f.line_length,
        v->bits_per_pixel,f.smem_len,v->xoffset,v->yoffset,v->activate,
        v->red.offset,v->green.offset,v->blue.offset,v->transp.offset);
    printf("legacy backing=%s, mode=%u, line step=%u\n", f.smem_start ? "present" : "none", v->vmode, f.ypanstep);
    fflush(stdout);
    return v->xres==540 && v->yres==960 && (v->xres_virtual==540||v->xres_virtual==544)
        && v->yres_virtual==1920 && v->bits_per_pixel==32 && f.line_length==2176
        && f.smem_len==4177920 && !v->xoffset && (!v->yoffset||v->yoffset==960) ? 0:3;
}
int main(int argc,char **argv) {
    int refresh=argc==2 && !strcmp(argv[1],"vbl");
    if((argc!=1&&!refresh) || access("/tmp/ctc-panel.log",R_OK) || access("/sbin/twrp",X_OK)) return 10;
    int fd=open("/dev/graphics/fb0",(refresh?O_RDWR:O_RDONLY)|O_CLOEXEC);
    if(fd<0){perror("fb0");return 11;}
    struct fb_var_screeninfo v={0};
    int r=check(fd,&v);
    if(r || !refresh) return r;
    v.activate=FB_ACTIVATE_VBL|FB_ACTIVATE_FORCE;
    if(ioctl(fd,FBIOPUT_VSCREENINFO,&v)){perror("refresh");return 12;}
    r=check(fd,&v);
    close(fd);return r;
}
