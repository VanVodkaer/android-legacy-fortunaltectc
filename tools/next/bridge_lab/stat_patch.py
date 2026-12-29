# SPDX-License-Identifier: GPL-2.0-only
"""Add the statx basic ABI to the R8 arm64/compat VFS. This emits a patch, never edits inputs."""
from pathlib import Path
import sys,hashlib,difflib
inputs={
'fs/stat.c':'8f64c9598c6c19b9f3257d73c5999e304102b1a7b490c30f3ed3bf826f319b47',
'include/linux/syscalls.h':'1f273c8e7ea2da2fcbf8488baff3aacd2261a466246515192fe0c2b9cd682001',
'include/uapi/asm-generic/unistd.h':'4e398c8cfec7792197dbba2bff924c5c64c7810da5409a362773fb9ac3ccca50',
'arch/arm64/include/asm/unistd32.h':'ade9e9122c4123e310a3595fe553340a266a59fbc8ce950ee1b1f19660214dab',
'include/uapi/linux/stat.h':'a5877cf3e2dcd66a6f53dece7383969627db60808d32f80571fa4fca4a0f6f88',
'include/uapi/linux/fcntl.h':'6e07aef6ba592b86fb8d6129470aa43f3afe3911c788eb2d05805e9051224c4e'}
def require(b,msg):
    if not b:raise ValueError(msg)
def edit(tree,key,before,after):
    p=tree/key
    data=p.read_bytes()
    require(hashlib.sha256(data).hexdigest()==inputs[key],key)
    src=data.decode('utf8')
    require(src.count(before)==1,before)
    new=src.replace(before,after)
    return ''.join(difflib.unified_diff(src.splitlines(True),new.splitlines(True),'a/'+key,'b/'+key))
uapi=r'''
#include <linux/types.h>
/* Fixed-width Linux statx wire format, shared by AArch64 and AArch32. */
struct statx_timestamp {
	__s64 tv_sec;
	__u32 tv_nsec;
	__s32 __reserved;
};

struct statx {
	__u32 stx_mask, stx_blksize;
	__u64 stx_attributes;
	__u32 stx_nlink, stx_uid, stx_gid;
	__u16 stx_mode, __spare0;
	__u64 stx_ino, stx_size, stx_blocks, stx_attributes_mask;
	struct statx_timestamp stx_atime, stx_btime, stx_ctime, stx_mtime;
	__u32 stx_rdev_major, stx_rdev_minor, stx_dev_major, stx_dev_minor;
	__u64 stx_mnt_id;
	__u64 __spare[13];
};

#define STATX_TYPE              0x00000001U
#define STATX_MODE              0x00000002U
#define STATX_NLINK             0x00000004U
#define STATX_UID               0x00000008U
#define STATX_GID               0x00000010U
#define STATX_ATIME             0x00000020U
#define STATX_MTIME             0x00000040U
#define STATX_CTIME             0x00000080U
#define STATX_INO               0x00000100U
#define STATX_SIZE              0x00000200U
#define STATX_BLOCKS            0x00000400U
#define STATX_BASIC_STATS       0x000007ffU
#define STATX_BTIME             0x00000800U
#define STATX_MNT_ID            0x00001000U
#define STATX_ALL               0x00000fffU
#define STATX__RESERVED         0x80000000U
#define STATX_ATTR_VERITY       0x00100000ULL

'''
impl=r'''
#ifdef CONFIG_ARM64
/* Basic statx for local Android filesystems, using the normal VFS,
 * namespace mapping and inode permission checks. No extended attributes
 * are advertised by this adapter. Zero all unused slots and padding.
 */
static void ctc_statx_time(struct statx_timestamp *to, const struct timespec *from)
{
	to->tv_sec = from->tv_sec;
	to->tv_nsec = from->tv_nsec;
}

SYSCALL_DEFINE5(statx, int, dfd, const char __user *, name, unsigned, flags,
		unsigned, mask, struct statx __user *, buf)
{
	struct statx out;
	struct kstat st;
	int err;

	BUILD_BUG_ON(sizeof(out) != 256);
	BUILD_BUG_ON(offsetof(struct statx, stx_atime) != 64);
	BUILD_BUG_ON(offsetof(struct statx, stx_dev_major) != 136);
	if ((mask & STATX__RESERVED) ||
	    (flags & ~(AT_EMPTY_PATH | AT_NO_AUTOMOUNT |
		       AT_SYMLINK_NOFOLLOW | AT_STATX_SYNC_TYPE)) ||
	    (flags & AT_STATX_SYNC_TYPE) == AT_STATX_SYNC_TYPE)
		return -EINVAL;
	/* 3.10 cannot guarantee a caller-selected remote sync mode. */
	if (flags & AT_STATX_SYNC_TYPE)
		return -EOPNOTSUPP;

	memset(&st, 0, sizeof(st));
	err = vfs_fstatat(dfd, name, &st, flags);
	if (err)
		return err;
	memset(&out, 0, sizeof(out));
	out.stx_mask = STATX_BASIC_STATS;
	out.stx_blksize = st.blksize;
	out.stx_nlink = st.nlink;
	out.stx_uid = from_kuid_munged(current_user_ns(), st.uid);
	out.stx_gid = from_kgid_munged(current_user_ns(), st.gid);
	out.stx_mode = st.mode;
	out.stx_ino = st.ino;
	out.stx_size = st.size;
	out.stx_blocks = st.blocks;
	ctc_statx_time(&out.stx_atime, &st.atime);
	ctc_statx_time(&out.stx_ctime, &st.ctime);
	ctc_statx_time(&out.stx_mtime, &st.mtime);
	out.stx_rdev_major = MAJOR(st.rdev);
	out.stx_rdev_minor = MINOR(st.rdev);
	out.stx_dev_major = MAJOR(st.dev);
	out.stx_dev_minor = MINOR(st.dev);
	return copy_to_user(buf, &out, sizeof(out)) ? -EFAULT : 0;
}
#endif
'''
def make(tree,dest):
    lines=[]
    anchor='#endif /* _UAPI_LINUX_STAT_H */'
    lines.append(edit(tree,'include/uapi/linux/stat.h',anchor,uapi+anchor))
    anchor='#define AT_EMPTY_PATH\t\t0x1000\t/* Allow empty relative pathname */'
    lines.append(edit(tree,'include/uapi/linux/fcntl.h',anchor,anchor+'''
#define AT_STATX_SYNC_TYPE      0x6000
#define AT_STATX_SYNC_AS_STAT   0x0000
#define AT_STATX_FORCE_SYNC     0x2000
#define AT_STATX_DONT_SYNC      0x4000'''))
    anchor='asmlinkage long sys_newfstat(unsigned int fd, struct stat __user *statbuf);'
    lines.append(edit(tree,'include/linux/syscalls.h',anchor,anchor+'''
struct statx;
asmlinkage long sys_statx(int dfd, const char __user *name, unsigned flags,
                          unsigned mask, struct statx __user *buf);'''))
    anchor='EXPORT_SYMBOL(vfs_fstatat);\n'
    lines.append(edit(tree,'fs/stat.c',anchor,anchor+impl))
    lines.append(edit(tree,'include/uapi/asm-generic/unistd.h','#define __NR_syscalls 280',
                     '''/* 280..290 remain unassigned in this port. */
#define __NR_statx 291
__SYSCALL(__NR_statx, sys_statx)
#define __NR_syscalls 292'''))
    lines.append(edit(tree,'arch/arm64/include/asm/unistd32.h','__SYSCALL(397, sys_ni_syscall)','__SYSCALL(397, sys_statx)'))
    result=''.join(lines).encode()
    with dest.open('xb') as f:f.write(result)
    print('statx',len(lines),len(result),hashlib.sha256(result).hexdigest())
if __name__=='__main__':make(*(Path(a) for a in sys.argv[1:]))

