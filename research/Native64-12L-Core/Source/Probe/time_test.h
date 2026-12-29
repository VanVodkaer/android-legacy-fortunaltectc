#include "stat_check.h"
#include "ion_test.h"
/* SPDX-License-Identifier: Apache-2.0
 * Test public timer and shared-memory behavior in an isolated ARM guest. */
#include <time.h>
#include <sys/syscall.h>
#include <sys/mman.h>
#include <linux/time_types.h>
#include <stdint.h>
/* Linux 3.10 returns two native ABI words. Ubuntu armel uses 64-bit time_t. */
static int sys_time(clockid_t id,struct timespec *t) {
    struct __kernel_old_timespec raw={0};
    _Static_assert(sizeof(raw)==2*sizeof(long),"syscall ABI");
    if (syscall(__NR_clock_gettime,id,&raw))return -1;
    t->tv_sec=raw.tv_sec;
    t->tv_nsec=raw.tv_nsec;
    return 0;
}
static int64_t to_ns(const struct timespec *t) {
    return (int64_t)t->tv_sec * 1000000000 + t->tv_nsec;
}
static int time_abi(void) {
    const clockid_t ids[]={CLOCK_MONOTONIC, CLOCK_REALTIME, CLOCK_MONOTONIC_COARSE,
                          CLOCK_REALTIME_COARSE, CLOCK_BOOTTIME, CLOCK_MONOTONIC_RAW};
    for (unsigned idx=0;idx<sizeof(ids)/sizeof(*ids);idx++) {
        struct timespec resolution;
        clockid_t id=ids[idx];
        int64_t latest=-1;
        if (clock_getres(id,&resolution) || to_ns(&resolution)<=0) return 10+idx;
        for(int j=0;j<2048;j++) {
            struct timespec before={0},test={0},after={0};
            if (sys_time(id,&before) || clock_gettime(id,&test)
                || sys_time(id,&after)) return 20+idx;
            int64_t now=to_ns(&test);
            if (test.tv_nsec<0 || test.tv_nsec>=1000000000 || now<0 ||
                now<to_ns(&before)-to_ns(&resolution) || now>to_ns(&after)+to_ns(&resolution) ||
                (id!=CLOCK_REALTIME && id!=CLOCK_REALTIME_COARSE && now<latest)) return 30+idx;
            latest=now;
        }
        printf("TIME_ABI bits=%zu id=%d count=2048 syscall_range=ok PASS\n",sizeof(void*)*8,id);
#ifdef __arm__
        struct __kernel_timespec t64, res64;
        struct timespec first, last;
        _Static_assert(sizeof(t64)==16,"time64 ABI");
        if (sys_time(id,&first) || syscall(__NR_clock_gettime64,id,&t64) ||
            sys_time(id,&last) || syscall(__NR_clock_getres_time64,id,&res64))return 50+idx;
        int64_t val=t64.tv_sec*1000000000LL+t64.tv_nsec;
        if (val<to_ns(&first) || val>to_ns(&last) || t64.tv_nsec<0 || t64.tv_nsec>=1000000000 ||
            res64.tv_sec!=resolution.tv_sec || res64.tv_nsec!=resolution.tv_nsec) return 60+idx;
        printf("TIME64_COMPAT id=%d value=ok resolution=ok PASS\n",id);
#endif
    }
    return 0;
}
static int shared_abi(void) {
    const size_t n=8192;
    for (int seal=0;seal<2;seal++) {
        int fd=syscall(__NR_memfd_create,"ctc-buffer",seal?2U:0U);
        if(fd<0 || ftruncate(fd,n))return 40;
        unsigned char *w=mmap(NULL,n,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
        const unsigned char *r=mmap(NULL,n,PROT_READ,MAP_SHARED,fd,0);
        if (w==MAP_FAILED || r==MAP_FAILED || w==r)return 41;
        for (size_t i=0;i<n;i++)w[i]=(unsigned char)(11U*i+seal);
        if (memcmp(w,r,n)!=0 || r[4017]!=(unsigned char)(11U*4017+seal))return 42;
        if (seal){
            int fl=F_SEAL_SEAL|F_SEAL_GROW|F_SEAL_SHRINK|F_SEAL_FUTURE_WRITE;
            if(fcntl(fd,F_ADD_SEALS,fl) || fcntl(fd,F_GET_SEALS)!=fl)return 43;
        }
        if(munmap(w,n)||munmap((void *)r,n)||close(fd))return 44;
    }
    printf("MEMFD bits=%zu modes=plain,sealed size=8192 two_views=ok seals=ok PASS\n",sizeof(void*)*8);
    return 0;
}
static int platform_tests(void) {
    int r=time_abi();
    if (!r) r=shared_abi();
    if (!r) r=ctc_ion_check();
    if (!r) r=ctc_stat_test();
    if (r) printf("TIME_OR_MEMORY_ERROR bits=%zu step=%d errno=%d\n",sizeof(void*)*8,r,errno);
    fflush(stdout);
    return r;
}

