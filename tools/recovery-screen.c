/*
 * Read-only screenshot for the 540x960 recovery framebuffer on SM-G5309W.
 * Encode the visible buffer at its native size, never issue a display update.
 */
#define _FILE_OFFSET_BITS 64
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <string.h>
#include <stdint.h>
#include <linux/fb.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <fcntl.h>
#include <zlib.h>

static void put32(unsigned char *p, uint32_t n) {
    p[0]=n>>24; p[1]=n>>16; p[2]=n>>8; p[3]=n;
}
static void chunk(const char *type, const unsigned char *data, unsigned len) {
    unsigned char x[4];
    put32(x,len);
    fwrite(x,1,4,stdout);
    fwrite(type,1,4,stdout);
    unsigned long c=crc32(0,(const Bytef *)type,4);
    if (len) {
        fwrite(data,1,len,stdout);
        c=crc32(c,data,len);
    }
    put32(x,(uint32_t)c);
    fwrite(x,1,4,stdout);
}
static uint8_t component(uint32_t pixel,struct fb_bitfield field) {
    if (field.length==0 || field.length>8 || field.offset+field.length>32 || field.msb_right) exit(7);
    unsigned mask=(1u<<field.length)-1;
    return (((pixel>>field.offset)&mask)*255u+mask/2)/mask;
}
int main(int argc,char **argv) {
    struct fb_fix_screeninfo fix;
    struct fb_var_screeninfo v;
    int fd=open("/dev/graphics/fb0",O_RDONLY|O_CLOEXEC);
    if(fd<0 || ioctl(fd,FBIOGET_FSCREENINFO,&fix) || ioctl(fd,FBIOGET_VSCREENINFO,&v))return 1;
    if(argc==2 && !strcmp(argv[1],"--info")) {
        printf("%ux%u pitch %u bpp %u offset %u,%u memory %u RGB %u.%u %u.%u %u.%u\n",
              v.xres,v.yres,fix.line_length,v.bits_per_pixel,v.xoffset,v.yoffset,fix.smem_len,
              v.red.offset,v.red.length,v.green.offset,v.green.length,v.blue.offset,v.blue.length);
        return 0;
    }
    if (argc!=1 || v.xres!=540 || v.yres!=960 || v.xoffset>540 || v.yoffset>2880 ||
        (v.bits_per_pixel!=16 && v.bits_per_pixel!=32 && v.bits_per_pixel!=24)) return 2;
    unsigned stride=fix.line_length, size=v.bits_per_pixel/8;
    if (stride<(v.xoffset+v.xres)*size || stride>16384 || fix.smem_len>32*1024*1024 ||
        (v.yoffset+v.yres)*stride>fix.smem_len) return 3;
    unsigned char *buf=mmap(NULL,fix.smem_len,PROT_READ,MAP_SHARED,fd,0);
    if(buf==MAP_FAILED)return 4;
    unsigned rawsize=(v.xres*3+1)*v.yres;
    unsigned char *raw=malloc(rawsize);
    if(!raw)return 5;
    unsigned char *out=raw;
    for (unsigned y=0;y<v.yres;y++) {
        *out++=0;
        unsigned char *row=buf+(v.yoffset+y)*stride+v.xoffset*size;
        for(unsigned x=0;x<v.xres;x++){
            uint32_t pixel=0;
            memcpy(&pixel,row+x*size,size);
            *out++=component(pixel,v.red);
            *out++=component(pixel,v.green);
            *out++=component(pixel,v.blue);
        }
    }
    munmap(buf,fix.smem_len);
    close(fd);
    uLongf len=compressBound(rawsize);
    unsigned char *png=malloc(len);
    if(!png || compress2(png,&len,raw,rawsize,3)!=Z_OK)return 6;
    unsigned char h[13]={0,0,0,0,0,0,0,0,8,2,0,0,0};
    put32(h,v.xres);put32(h+4,v.yres);
    fwrite("\x89PNG\r\n\x1a\n",1,8,stdout);
    chunk("IHDR",h,13);chunk("IDAT",png,len);chunk("IEND",NULL,0);
    free(raw);free(png);
    return ferror(stdout)||fflush(stdout);
}
