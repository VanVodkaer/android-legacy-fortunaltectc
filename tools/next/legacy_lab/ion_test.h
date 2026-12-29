/* SPDX-License-Identifier: GPL-2.0-only
 * Isolated guest only. Exercise normal system-heap allocation, shared use
 * across two clients, data integrity and lifetime. No physical mappings.
 */
#include <sys/mman.h>
#include <stdint.h>
#include "ctc_ion_abi.h"
_Static_assert(sizeof(struct ion_allocation_data)==(sizeof(void*)==8?32:20),"allocation ABI");
_Static_assert(sizeof(struct ion_fd_data)==8,"share ABI");
static int ion_case(size_t length, unsigned flags, uint32_t seed) {
    int a=open("/dev/ion",O_RDWR|O_CLOEXEC), b=open("/dev/ion",O_RDWR|O_CLOEXEC);
    if(a<0 || b<0)return 51;
    struct ion_allocation_data q={.len=length, .align=4096, .heap_mask=ION_HEAP_SYSTEM_MASK, .flags=flags};
    if(ioctl(a,ION_IOC_ALLOC,&q))return 52;
    struct ion_fd_data src={.handle=q.handle,.fd=-1};
    if(ioctl(a,ION_IOC_SHARE,&src) || src.fd<0)return 53;
    struct ion_fd_data peer={.fd=src.fd};
    if(ioctl(b,ION_IOC_IMPORT,&peer))return 54;
    struct ion_fd_data dst={.fd=-1,.handle=peer.handle};
    if(ioctl(b,ION_IOC_SHARE,&dst) || dst.fd<0 || dst.fd==src.fd)return 55;
    volatile uint32_t *w=mmap(NULL,length,PROT_READ|PROT_WRITE,MAP_SHARED,src.fd,0);
    volatile const uint32_t *r=mmap(NULL,length,PROT_READ,MAP_SHARED,dst.fd,0);
    if(w==MAP_FAILED || r==MAP_FAILED)return 56;
    struct ion_handle_data h={.handle=src.handle};
    if(ioctl(a,ION_IOC_FREE,&h) || close(a))return 57;
    for(size_t i=0;i<length/4;i++) w[i]=seed ^ (uint32_t)(i*2654435761U);
    __sync_synchronize();
    if(munmap((void*)w,length)||close(src.fd))return 58;
    h.handle=dst.handle;
    if(ioctl(b,ION_IOC_FREE,&h) || close(b))return 59;
    for(size_t i=0;i<length/4;i++)
        if(r[i]!=(seed ^ (uint32_t)(i*2654435761U)))return 60;
    if(munmap((void*)r,length)||close(dst.fd))return 61;
    return 0;
}
static int ctc_ion_check(void) {
    const size_t bytes[]={4096,65536,115200,1382400};
    size_t n=0;
    for(unsigned cached=0;cached<=1;cached++){
        for(size_t i=0;i<sizeof(bytes)/sizeof(bytes[0]);i++){
            int r=ion_case(bytes[i],cached?ION_FLAG_CACHED:0,(uint32_t)(bytes[i]+cached));
            if(r){
                printf("ION_TEST_ERROR bits=%zu cached=%u size=%zu step=%d errno=%d\n",
                       sizeof(void*)*8,cached,bytes[i],r,errno);
                return r;
            }
            n+=bytes[i];
        }
    }
    printf("ION_TEST bits=%zu buffers=8 clients=2 cached=both bytes=%zu share_import=ok PASS\n",sizeof(void*)*8,n);
    return 0;
}
