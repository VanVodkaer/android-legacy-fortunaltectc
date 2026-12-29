/* SPDX-License-Identifier: GPL-2.0-only
 * SM-G5309W Rev11 recovery ramdisk compatibility for Samsung MDSS.
 * No filesystem mounts or block device access.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

static size_t panel_bytes(const struct fb_fix_screeninfo *f,
                          const struct fb_var_screeninfo *v)
{
    if (v->xres != 540 || v->yres != 960 || v->yres_virtual != 1920 ||
        v->bits_per_pixel != 32 || f->line_length != 2176)
        return 0;
    size_t len = (size_t)f->line_length * v->yres_virtual;
    if (f->smem_len && f->smem_len != len)
        return 0;
    return len;
}

#ifdef CTC_FIXTURE
#include <assert.h>
int main(void)
{
    struct fb_var_screeninfo v = { .xres=540, .yres=960, .yres_virtual=1920,
                                   .bits_per_pixel=32 };
    struct fb_fix_screeninfo f = { .line_length=2176 };
    assert(panel_bytes(&f, &v)==4177920);
    f.smem_len=4177920;
    assert(panel_bytes(&f, &v)==4177920);
    f.smem_len--;
    assert(panel_bytes(&f, &v)==0);
    f.smem_len=0;
    v.yres_virtual=0;
    assert(panel_bytes(&f, &v)==0);
    v.yres_virtual=1920;
    f.line_length=0xffffffffU;
    assert(panel_bytes(&f, &v)==0);
    f.line_length=2176;
    v.bits_per_pixel=16;
    assert(panel_bytes(&f, &v)==0);
    v.bits_per_pixel=32;
    v.xres=720;
    assert(panel_bytes(&f, &v)==0);
    puts("CTC Rev11 recovery framebuffer tests passed");
    return 0;
}
#else
static int prepare_display(FILE *log)
{
    int fd = -1;
    struct fb_fix_screeninfo f;
    struct fb_var_screeninfo v;
    for (int n=0; n<120 && fd<0; ++n) {
        fd=open("/dev/graphics/fb0",O_RDWR);
        if (fd<0) usleep(100000);
    }
    if (fd<0 || ioctl(fd, FBIOGET_FSCREENINFO, &f) < 0 ||
        ioctl(fd, FBIOGET_VSCREENINFO, &v) < 0)
        return -1;
    fprintf(log,"fb0 %ux%u virtual=%ux%u stride=%u bpp=%u before=%u\n",
            v.xres, v.yres, v.xres_virtual, v.yres_virtual,
            f.line_length, v.bits_per_pixel, f.smem_len);
    size_t n=panel_bytes(&f,&v);
    if (!n) { errno=EINVAL; return -1; }
    /* This MDSS version creates the ION allocation on the first mmap.
     * It frees it at the last close. Keep one fd across exec while
     * TWRP reopens fb0 and queries the actual allocation. */
    if (!f.smem_len) {
        void *map=mmap(NULL,n,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
        if (map==MAP_FAILED || munmap(map,n)!=0) return -1;
    }
    if (ioctl(fd,FBIOGET_FSCREENINFO,&f)<0) return -1;
    fprintf(log,"fb0 after=%u expected=%zu\n",f.smem_len,n);
    if (f.smem_len!=n) { errno=EINVAL; return -1; }
    return fd;
}

int main(int argc, char **argv)
{
    if (argc!=1 || !argv[0] || strcmp(argv[0],"/sbin/ctc-start")) return 125;
    int fd=open("/tmp/ctc-panel.log",O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW|O_CLOEXEC,0600);
    FILE *log=fd>=0 ? fdopen(fd,"w") : NULL;
    if (!log) log=stderr;
    if (prepare_display(log)<0) {
        fprintf(log,"fb0 setup failed: %s\n",strerror(errno));
        fflush(log);
        return 124;
    }
    fflush(log);
    execl("/sbin/recovery","/sbin/recovery",(char *)NULL);
    perror("Recovery");
    return 127;
}
#endif
