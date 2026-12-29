/* SPDX-License-Identifier: Apache-2.0 */
#include "rgba.h"
#include <stdio.h>
#include <stdlib.h>
#include <inttypes.h>
#include <limits.h>
#include <string.h>
#define ASSERT(v) do {if (!(v)) {fprintf(stderr,"line %d at case %d\n",__LINE__,iter);exit(1);}}while(0)
static uint32_t seed=243769;
static int iter,negative;
static int roll(int top){seed=seed*UINT32_C(1664525)+UINT32_C(1013904223);return (int)((seed>>7)%(uint32_t)top);}
static unsigned mult(unsigned a,unsigned b){return (a*b+127u)/255u;}
static void *block(struct CtcBitmap *b,int w,int h,int stride){
    *b=(struct CtcBitmap){NULL,(size_t)stride*h*4,w,h,stride};
    b->data=malloc(b->bytes);
    ASSERT(b->data);
    for(size_t i=0;i<b->bytes;i++)b->data[i]=(uint8_t)roll(256);
    return b->data;
}
static void reference(uint8_t *out,const uint8_t *in,int mode,int a) {
    if(!a)return;
    unsigned t=255-(mode==CTC_OPAQUE?(unsigned)a:mult(a,in[3]));
    for(int c=0;c<3;c++){
        unsigned v=mult(in[c],a)+mult(out[c],t);
        out[c]=(uint8_t)(v<256?v:255);
    }
    out[3]=255;
}
static bool inside(struct CtcRect r,int x,int y){return x>=r.l&&x<r.r&&y>=r.t&&y<r.b;}
static void reject_tests(void){
    struct CtcBitmap s,d;
    block(&d,32,24,32);block(&s,32,24,32);
    struct CtcRect f={0,0,32,24};
    struct CtcPlace p={f,f,CTC_OPAQUE,255};
    unsigned char preserved[32*24*4];memcpy(preserved,d.data,d.bytes);
#define BAD(condition) do{ASSERT(!(condition));ASSERT(!memcmp(d.data,preserved,d.bytes));negative++;}while(0)
    struct CtcBitmap b=s;
    b.data=NULL;BAD(ctc_over(d,b,p,f));
    b=s;b.data++;BAD(ctc_over(d,b,p,f));
    b=s;b.bytes--;BAD(ctc_over(d,b,p,f));
    b=s;b.bytes=SIZE_MAX;BAD(ctc_over(d,b,p,f));
    b=s;b.w=INT32_MIN;BAD(ctc_over(d,b,p,f));
    b=s;b.h=0;BAD(ctc_over(d,b,p,f));
    b=s;b.stride=31;BAD(ctc_over(d,b,p,f));
    b=s;b.stride=INT32_MAX;BAD(ctc_over(d,b,p,f));
    b=s;b.stride=-2;BAD(ctc_over(d,b,p,f));
    b=d;b.bytes=1;BAD(ctc_over(b,s,p,f));BAD(ctc_black(b));
    BAD(ctc_over(d,d,p,f));
    b=d;b.data+=4;BAD(ctc_over(d,b,p,f));
    struct CtcPlace q=p;
    q.crop.l=-1;BAD(ctc_over(d,s,q,f));
    q=p;q.crop.r=33;BAD(ctc_over(d,s,q,f));
    q=p;q.frame.r--;BAD(ctc_over(d,s,q,f));
    q=p;q.frame.b=0;BAD(ctc_over(d,s,q,f));
    q=p;q.blend=-1;BAD(ctc_over(d,s,q,f));
    q=p;q.frame.l=INT32_MIN;BAD(ctc_over(d,s,q,f));
    f.b=INT32_MAX;BAD(ctc_over(d,s,p,f));
    f.b=0;BAD(ctc_over(d,s,p,f));
    free(s.data);free(d.data);
}
int main(void){
    uint64_t compared=0,changed=0;
    uint32_t fingerprint=0;
    reject_tests();
    for(iter=0;iter<1800;iter++){
        int w=1+roll(89),h=1+roll(63),b=2+roll(6);
        struct CtcBitmap s,d;
        block(&s,w+6,h+6,w+8+roll(9));block(&d,w+b,h+b,w+b+roll(11));
        unsigned char *orig=malloc(s.bytes),*exp=malloc(d.bytes);
        ASSERT(orig&&exp);
        memcpy(orig,s.data,s.bytes);memcpy(exp,d.data,d.bytes);
        int x=roll(29)-14,y=roll(29)-14;
        uint8_t alpha=iter%4==0?255:iter%4==1?0:(uint8_t)roll(256);
        struct CtcPlace p={{2,2,w+2,h+2},{x,y,w+x,h+y},iter%3?CTC_PREMULT:CTC_OPAQUE,alpha};
        struct CtcRect clip=iter%5==0?(struct CtcRect){1,1,w+1,h+1}:(struct CtcRect){-30,-40,256,256};
        if(iter%7==0){
            ASSERT(ctc_black(d));
            for(int i=0;i<d.h;i++)for(int j=0;j<d.w;j++){
                uint8_t *z=exp+4*(d.stride*i+j);
                z[0]=z[1]=z[2]=0;z[3]=255;
            }
        }
        for(int j=0;j<d.h;j++)for(int i=0;i<d.w;i++){
            if(!inside(clip,i,j)||!inside(p.frame,i,j))continue;
            reference(exp+4*(d.stride*j+i),orig+4*(s.stride*(j-y+2)+i-x+2),p.blend,p.alpha);
            changed++;
        }
        ASSERT(ctc_over(d,s,p,clip));
        ASSERT(!memcmp(orig,s.data,s.bytes));
        ASSERT(!memcmp(exp,d.data,d.bytes));
        compared+=d.bytes;
        for(size_t k=0;k<d.bytes;k++)fingerprint=fingerprint*31+d.data[k];
        free(orig);free(exp);free(s.data);free(d.data);
    }
    printf("{\"cases\":%d,\"reject\":%d,\"pixels\":%"PRIu64",\"bytes\":%"PRIu64",\"result\":\"%08x\"}\n",iter,negative,changed,compared,fingerprint);
    return 0;
}
