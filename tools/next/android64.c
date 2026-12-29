/* Distinct from the Linux init. Built for Android / Bionic on ARM64. */
#include <arm_neon.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/utsname.h>
#include <sys/auxv.h>
_Static_assert(sizeof(long)==8 && sizeof(void*)==8, "arm64-v8a");
#ifndef __BIONIC__
#error Android libc required
#endif
static uint64_t __attribute__((noinline)) sum64(int n){
    uint64x2_t v=vdupq_n_u64(0),a={0,1};
    for(int i=0;i<n;i+=2){
        v=vaddq_u64(v,a);
        a=vaddq_u64(a,vdupq_n_u64(2));
    }
    return vaddvq_u64(v);
}
int main(void) {
    struct utsname u;
    if(uname(&u))return 1;
    uint64_t v=sum64(65536);
    if(v!=UINT64_C(2147450880))return 2;
    printf("ANDROID_BIONIC arch=%s ptr=%zu long=%zu page=%lu sum=%llu PASS\n",
        u.machine,sizeof(void*),sizeof(long),getauxval(AT_PAGESZ),(unsigned long long)v);
    return 0;
}

