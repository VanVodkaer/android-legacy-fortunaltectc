/* AArch64-only, static Linux test program. No network or file access. */
#include <arm_neon.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/utsname.h>
#if !defined(__aarch64__)
#error AArch64 required
#endif
_Static_assert(sizeof(void*)==8 && sizeof(long)==8,"LP64 ABI required");
__attribute__((noinline)) uint64_t series(uint64_t n) {
    uint64x2_t sum=vdupq_n_u64(0);
    uint64x2_t next={0,1};
    for (uint64_t i=0; i<n; i+=2) {
        sum = vaddq_u64(sum,next);
        next=vaddq_u64(next,vdupq_n_u64(2));
    }
    return vaddvq_u64(sum);
}
int main(void) {
    struct utsname u;
    if (uname(&u)<0) return 6;
    const uint64_t first=series(2048);
    const uint64_t full=series(1048576);
    uint64_t x=0x100000003ULL;
    __asm__ volatile("mul %0, %0, %0":"+r"(x));
    printf("AArch64 software | machine=%s pointer=%zu long=%zu vector=%"PRIu64" large=%"PRIu64" mul=%"PRIu64"\n",
        u.machine,sizeof(void*),sizeof(long),first,full,x);
    if(first!=UINT64_C(2096128) || full!=UINT64_C(549755289600) || x!=UINT64_C(25769803785))return 8;
    puts("MOBILE_CTC_LP64_OK");
    return 0;
}
