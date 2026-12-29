/* SPDX-License-Identifier: Apache-2.0 */
#include "rgba.h"
#include <string.h>
#if defined(__ARM_NEON) && !defined(CTC_SCALAR)
#include <arm_neon.h>
#define USE_SIMD 1
#endif
#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "RGBA framebuffer requires little endian"
#endif
static int32_t min2(int32_t a, int32_t b) { return a<b?a:b; }
static int32_t max2(int32_t a, int32_t b) { return a>b?a:b; }
bool ctc_valid_shape(struct CtcBitmap a) {
    return a.w>0 && a.h>0 && a.w<=4096 && a.h<=4096 && a.stride>=a.w && a.stride<=8192 &&
        a.bytes <= 256u*1024u*1024u && a.bytes >= (size_t)a.stride*a.h*4u;
}
static bool mapped(struct CtcBitmap a) {
    return ctc_valid_shape(a) && a.data && ((uintptr_t)a.data&3)==0 && (uintptr_t)a.data<=UINTPTR_MAX-a.bytes;
}
bool ctc_valid_rect(struct CtcRect r) {
    return r.l>=-16384 && r.t>=-16384 && r.r<=16384 && r.b<=16384 && r.l<r.r && r.t<r.b;
}
bool ctc_valid_place(struct CtcBitmap s,struct CtcPlace p) {
    struct CtcRect c=p.crop,d=p.frame;
    return ctc_valid_shape(s) && ctc_valid_rect(c) && ctc_valid_rect(d) &&
        c.l>=0 && c.t>=0 && c.r<=s.w && c.b<=s.h &&
        d.r-d.l==c.r-c.l && d.b-d.t==c.b-c.t &&
        (p.blend==CTC_PREMULT || p.blend==CTC_OPAQUE);
}
bool ctc_black(struct CtcBitmap d) {
    if(!mapped(d))return false;
    for(int j=0;j<d.h;j++){
        uint8_t *a=d.data+(size_t)j*d.stride*4;
        for(int i=0;i<d.w;i++){
            const uint32_t v=UINT32_C(0xff000000);
            memcpy(a+4*i,&v,4);
        }
    }
    return true;
}
static inline unsigned mul255(unsigned a,unsigned b) {
    const unsigned v=a*b+128u;
    return (v+(v>>8))>>8;
}
#ifdef USE_SIMD
static inline uint8x8_t mul8(uint8x8_t p,uint8x8_t q) {
    uint16x8_t t=vmull_u8(p,q);
    t=vaddq_u16(t,vdupq_n_u16(128));
    return vshrn_n_u16(vaddq_u16(t,vshrq_n_u16(t,8)),8);
}
#endif
static void span(uint8_t *restrict d, const uint8_t *restrict s, int n,int blend,unsigned a) {
    if (a==0) return;
    if(blend==CTC_OPAQUE && a==255) {
        for(int x=0;x<n;x++){
            uint32_t v;
            memcpy(&v,s+4*x,4);
            v|=UINT32_C(0xff000000);
            memcpy(d+4*x,&v,4);
        }
        return;
    }
#ifdef USE_SIMD
    if(blend==CTC_PREMULT && a==255) {
        while(n>=8) {
            uint8x8x4_t f=vld4_u8(s);
            uint8x8x4_t b=vld4_u8(d);
            uint8x8_t inv=vmvn_u8(f.val[3]);
            for(int j=0;j<3;j++)
                f.val[j]=vqadd_u8(f.val[j],mul8(b.val[j],inv));
            f.val[3]=vdup_n_u8(255);
            vst4_u8(d,f);
            d+=32;s+=32;n-=8;
        }
    }
#endif
    for(int x=0;x<n;x++,d+=4,s+=4) {
        unsigned remain=255u-(blend==CTC_OPAQUE ? a : mul255(s[3],a));
        for(int k=0;k<3;k++) {
            unsigned v=mul255(s[k],a)+mul255(d[k],remain);
            d[k]=(uint8_t)(v>255?255:v);
        }
        d[3]=255;
    }
}
bool ctc_over(struct CtcBitmap d,struct CtcBitmap s,struct CtcPlace p,struct CtcRect clip) {
    if(!mapped(d)||!mapped(s)||!ctc_valid_place(s,p)||!ctc_valid_rect(clip))return false;
    uintptr_t dp=(uintptr_t)d.data,sp=(uintptr_t)s.data;
    if(sp<dp+d.bytes && dp<sp+s.bytes)return false;
    int x0=max2(0,max2(p.frame.l,clip.l)), y0=max2(0,max2(p.frame.t,clip.t));
    int x1=min2(d.w,min2(p.frame.r,clip.r)), y1=min2(d.h,min2(p.frame.b,clip.b));
    if(x0>=x1 || y0>=y1)return true;
    int sx=p.crop.l+x0-p.frame.l, sy=p.crop.t+y0-p.frame.t;
    for(int y=y0;y<y1;y++,sy++)
        span(d.data+4u*(y*d.stride+x0),s.data+4u*(sy*s.stride+sx),x1-x0,p.blend,p.alpha);
    return true;
}
