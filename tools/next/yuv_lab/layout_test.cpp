// Test only. The exact handle, HAL layout struct and lock code are taken from the build.
#include <stdint.h>
#include <stddef.h>
#include <errno.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ctc_420.h"
#define ALOGE(...) ((void)0)
#include "native_decl.h"
struct gralloc_module_t;
typedef const native_handle_t* buffer_handle_t;
#include "private_decl.h"
#include "lock_decl.h"

static void ok(bool test,int line) {
    if(!test){fprintf(stderr,"failed line %d\n",line);exit(1);}
}
#define TEST(x) ok((x),__LINE__)
int main(){
    TEST(sizeof(private_handle_t)==48);
    TEST(private_handle_t::sNumFds==1 && private_handle_t::sNumInts()==8);
    TEST(sizeof(android_ycbcr)==6*sizeof(void*)+32);
    int good=0,invalid=0,subrect=0;
    const int widths[]={2,4,14,16,18,30,32,34,62,64,66,118,126,158,160,176,192,318,320,322,352,478,480,510,538,540,544,546,640,718,720,736,854,960,1080,1278,1280,1282,1440,1920,2048,3840,4096};
    const int heights[]={2,6,14,16,18,24,48,96,120,144,220,240,288,320,480,540,576,720,960,1080,1088,1280,1920,2160};
    unsigned char* area=static_cast<unsigned char*>(malloc(4096*2160*2));
    TEST(area!=nullptr);
    for(int flex=0;flex<=1;flex++)for(int width:widths)for(int height:heights)for(int odd=0;odd<=3;odd++){
        int w=width-(odd&1),h=height-(odd>>1);
        ctc::Layout l={};
        bool accept=ctc::make420(w,h,flex,&l);
        if(odd&&!flex){TEST(!accept);invalid++;continue;}
        TEST(accept);
        const int yp=((w+15)/16)*16;
        const int cp=(((w+1)/2+15)/16)*16;
        size_t yy=yp*h, cc=cp*((h+1)/2), total=yy+cc*2;
        TEST(l.bytes==total && l.cr==yy && l.cb==yy+cc && l.ystride==size_t(yp) && l.cstride==size_t(cp));
        private_handle_t in(-1,static_cast<int>(total),flex?private_handle_t::PRIV_FLAGS_FLEX420:private_handle_t::PRIV_FLAGS_YV12);
        in.yuv_width=w;in.yuv_height=h;
        in.base=reinterpret_cast<uintptr_t>(area);
        android_ycbcr layout;
        memset(&layout,0xa5,sizeof(layout));
        TEST(ctc_lock_420(nullptr,&in,0,0,0,w,h,&layout)==0);
        TEST(layout.y==area && layout.cr==area+yy && layout.cb==area+yy+cc);
        TEST(layout.ystride==size_t(yp) && layout.cstride==size_t(cp) && layout.chroma_step==1);
        for(uint32_t q:layout.reserved)TEST(!q);
        for(int k=0;k<3;k++){
            const int fw=k?(w+1)/2:w,fh=k?(h+1)/2:h;
            auto* addr=static_cast<unsigned char*>(k==0?layout.y:k==1?layout.cr:layout.cb);
            addr[(fh-1)*(k?cp:yp)+fw-1]=2+k;
            size_t end=k==0?yy:k==1?yy+cc:total;
            TEST(addr+(fh-1)*(k?cp:yp)+fw-1<area+end);
        }
        TEST(ctc_lock_420(nullptr,&in,0,w/2,h/2,w-w/2,h-h/2,&layout)==0);subrect++;
        TEST(ctc_lock_420(nullptr,&in,0,0,0,w+1,h,&layout)==-EINVAL);
        TEST(ctc_lock_420(nullptr,&in,0,0,1,w,h,&layout)==-EINVAL);
        in.size--;
        TEST(ctc_lock_420(nullptr,&in,0,0,0,w,h,&layout)==-EINVAL);
        in.size++;
        in.flags=0;
        TEST(ctc_lock_420(nullptr,&in,0,0,0,w,h,&layout)==-EINVAL);
        invalid+=4;
        uint32_t row[]={static_cast<uint32_t>(w),static_cast<uint32_t>(h),static_cast<uint32_t>(flex),
            static_cast<uint32_t>(yp),static_cast<uint32_t>(cp),static_cast<uint32_t>(yy),static_cast<uint32_t>(cc),static_cast<uint32_t>(total)};
        TEST(fwrite(row,sizeof(row),1,stdout)==1);
        good++;
    }
    int outside[]={0,-1,16385,65536};
    for(int v:outside){
        ctc::Layout l;
        TEST(!ctc::make420(v,32,true,&l));TEST(!ctc::make420(16,v,true,&l));invalid+=2;
    }
    free(area);
    fprintf(stderr,"bits=%zu handle=%zu valid=%d crop=%d invalid=%d\n",sizeof(void*)*8,sizeof(private_handle_t),good,subrect,invalid);
    return 0;
}
