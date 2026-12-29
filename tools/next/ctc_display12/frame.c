// SPDX-License-Identifier: Apache-2.0
// Read one standard AOSP Android 12 raw screencap frame from a pipe.
// No file paths, pixel dumps, account data, device identifiers or image hashes.
#include <stdint.h>
#include <stdio.h>
#include <limits.h>
#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__ || CHAR_BIT != 8
#error Little-endian ARM or x86 required
#endif
static uint32_t gray(unsigned r, unsigned g, unsigned b) {
    return (77*r+150*g+29*b+128)/256;
}
int main(void) {
    uint32_t hdr[4];
    if (fread(hdr,sizeof(hdr),1,stdin)!=1) return 2;
    const uint32_t w=hdr[0],h=hdr[1],format=hdr[2];
    if (!((w==540 && h==960)||(w==960 && h==540))) return 3;
    if (format<1 || format>5) return 4;
    const unsigned len = format==4 ? 2 : (format==3 ? 3 : 4);
    uint8_t row[960*4];
    unsigned count=0, bright=0, low=255, high=0;
    uint32_t sum=0;
    for(uint32_t y=0;y<h;y++) {
        if (fread(row,len,w,stdin)!=w) return 5;
        for(uint32_t x=0;x<w;x++) {
            const uint8_t *p=&row[x*len];
            unsigned l;
            if (format==4) {
                const unsigned px=(unsigned)p[0]+((unsigned)p[1]<<8);
                l=gray((px>>11)*255/31,((px>>5)&63)*255/63,(px&31)*255/31);
            } else {
                l=(format==5) ? gray(p[2],p[1],p[0]) : gray(p[0],p[1],p[2]);
            }
            if (l<low) low=l;
            if (l>high) high=l;
            sum+=l;
            count+=(l>16);
            bright+=(l>192);
        }
    }
    if (fgetc(stdin)!=EOF || ferror(stdin)) return 6;
    if (printf("frame %u %u %u %u %u %u %u %u\n",w,h,format,low,high,sum/(w*h),count,bright)<0) return 7;
    return fflush(stdout)!=0;
}
