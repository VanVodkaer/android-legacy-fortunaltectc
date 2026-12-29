/* SPDX-License-Identifier: Apache-2.0
 * Read-only checks on the private VM's own initramfs.
 * Call the two kernel entry points separately; libc can use statx inside stat().
 */
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <stdint.h>
#include <stddef.h>
#pragma push_macro("st_atime")
#pragma push_macro("st_mtime")
#pragma push_macro("st_ctime")
#pragma push_macro("stat")
#pragma push_macro("stat64")
#undef st_atime
#undef st_mtime
#undef st_ctime
#undef stat
#undef stat64
#define stat ctc_legacy_stat
#define stat64 ctc_legacy_stat64
#include <asm/stat.h>
#undef stat
#undef stat64

#ifdef __aarch64__
typedef struct ctc_legacy_stat before_stat;
#define OLD_QUERY __NR_newfstatat
_Static_assert(__NR_statx==291,"ABI64");
#else
typedef struct ctc_legacy_stat64 before_stat;
#define OLD_QUERY __NR_fstatat64
_Static_assert(__NR_statx==397,"ABI32");
#endif
_Static_assert(sizeof(struct statx)==256 && offsetof(struct statx,stx_mtime)==112,"statx layout");
static int ctc_compare(int d,const char *p,int flags,unsigned mask) {
    before_stat a;
    struct statx b;
    memset(&a,0,sizeof(a));
    memset(&b,0xa5,sizeof(b));
    if(syscall(OLD_QUERY,d,p,&a,flags)!=0)return 1;
    if(syscall(__NR_statx,d,p,flags,mask,&b)!=0)return 2;
    if(b.stx_mask!=STATX_BASIC_STATS || b.stx_attributes_mask || b.stx_attributes)return 3;
    if(a.st_uid!=b.stx_uid || a.st_gid!=b.stx_gid || a.st_mode!=b.stx_mode ||
       a.st_nlink!=b.stx_nlink || a.st_ino!=b.stx_ino)return 4;
    if((uint64_t)a.st_size!=b.stx_size || (uint64_t)a.st_blocks!=b.stx_blocks ||
       (uint32_t)a.st_blksize!=b.stx_blksize)return 5;
    if(major(a.st_dev)!=b.stx_dev_major || minor(a.st_dev)!=b.stx_dev_minor ||
       major(a.st_rdev)!=b.stx_rdev_major || minor(a.st_rdev)!=b.stx_rdev_minor)return 6;
    if((int64_t)a.st_atime!=b.stx_atime.tv_sec || a.st_atime_nsec!=b.stx_atime.tv_nsec ||
       (int64_t)a.st_mtime!=b.stx_mtime.tv_sec || a.st_mtime_nsec!=b.stx_mtime.tv_nsec ||
       (int64_t)a.st_ctime!=b.stx_ctime.tv_sec || a.st_ctime_nsec!=b.stx_ctime.tv_nsec)return 7;
    const unsigned char *ptr=(const unsigned char *)&b;
    for(size_t i=0;i<sizeof(b);++i){
        if((i>=144 || (i>=30 && i<32) || (i>=80 && i<96) ||
             (i>=64 && i<128 && (i&15U)>=12)) && ptr[i])return 8;
    }
    return 0;
}
static int ctc_stat_test(void){
    const int root=open("/",O_RDONLY|O_DIRECTORY|O_CLOEXEC);
    const int file=open("/test.jar",O_RDONLY|O_CLOEXEC);
    if(root<0 || file<0)return 60;
    struct {int fd;const char *s;int flags;} cases[]={
        {AT_FDCWD,"/init",0},{AT_FDCWD,"/compat",0},{AT_FDCWD,"/",0},
        {AT_FDCWD,"/dev/null",0},{AT_FDCWD,"/proc/self/exe",0},
        {AT_FDCWD,"/proc/self/exe",AT_SYMLINK_NOFOLLOW},
        {root,"test.jar",AT_NO_AUTOMOUNT},{file,"",AT_EMPTY_PATH}
    };
    const unsigned masks[]={0,STATX_SIZE,STATX_BASIC_STATS,STATX_ALL};
    for(unsigned k=0;k<32;++k)for(unsigned i=0;i<8;++i)for(unsigned m=0;m<4;++m) {
        int r=ctc_compare(cases[i].fd,cases[i].s,cases[i].flags,masks[m]);
        if(r){
            printf("STAT_TEST_FAIL bits=%zu case=%u mask=%u stage=%d errno=%d\n",sizeof(void*)*8,i,m,r,errno);
            return 60+r;
        }
    }
    struct statx result;
    const struct {const char *p;unsigned flags,mask;int code;} expected[]={
        {"/not-present-in-ctclab",0,STATX_ALL,ENOENT},
        {"/init",AT_STATX_SYNC_TYPE,STATX_ALL,EINVAL},
        {"/init",0,STATX__RESERVED,EINVAL},
        {"/init",AT_STATX_DONT_SYNC,STATX_ALL,EOPNOTSUPP},
        {"/init",AT_STATX_FORCE_SYNC,STATX_ALL,EOPNOTSUPP},
        {"",0,STATX_BASIC_STATS,ENOENT}
    };
    for(unsigned i=0;i<6;++i){
        errno=0;
        if(syscall(__NR_statx,root,expected[i].p,expected[i].flags,expected[i].mask,&result)!=-1 ||
           errno!=expected[i].code)return 70+(int)i;
    }
    if(close(file) || close(root))return 76;
    printf("STAT_TEST bits=%zu cases=8 masks=4 rounds=32 comparisons=1024 errno=6 attrs=0 PASS\n",sizeof(void*)*8);
    return 0;
}
#undef OLD_QUERY
#pragma pop_macro("stat64")
#pragma pop_macro("stat")
#pragma pop_macro("st_ctime")
#pragma pop_macro("st_mtime")
#pragma pop_macro("st_atime")

