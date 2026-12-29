/* Linux 3.10.28 backport functional check, anonymous non-executable pages only. */
#include <sys/syscall.h>
#include <sys/mman.h>
#if !defined(__arm__) || __NR_memfd_create != 385
#error Unexpected ARM syscall ABI
#endif
#ifndef MFD_ALLOW_SEALING
#define MFD_ALLOW_SEALING 2U
#endif
#ifndef F_SEAL_FUTURE_WRITE
#define F_SEAL_FUTURE_WRITE 0x0010
#endif
static void fd_region_check(void) {
    const size_t len=8192;
    for (int test=0;test<2;test++) {
        int fd=syscall(__NR_memfd_create,"ctc-check",test?MFD_ALLOW_SEALING:0);
        if(fd<0 || ftruncate(fd,len)!=0)die("memfd");
        unsigned char *a=mmap(NULL,len,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
        const unsigned char *b=mmap(NULL,len,PROT_READ,MAP_SHARED,fd,0);
        if(a==MAP_FAILED || b==MAP_FAILED || a==b)die("memfd views");
        for (size_t i=0;i<len;i++)a[i]=(unsigned char)(i*7u+test);
        if(memcmp(a,b,len)!=0 || b[994]!=(unsigned char)(994u*7u+test))die("memfd coherence");
        if(test){
            const int seals=F_SEAL_SEAL|F_SEAL_GROW|F_SEAL_SHRINK|F_SEAL_FUTURE_WRITE;
            if(fcntl(fd,F_ADD_SEALS,seals)<0 || fcntl(fd,F_GET_SEALS)!=seals)die("memfd seals");
        }
        if(munmap(a,len)||munmap((void *)b,len)||close(fd))die("memfd release");
    }
    printf("MEMFD nr=385 modes=plain,sealed size=8192 two_views=ok future_write_seal=ok PASS\n");
}

