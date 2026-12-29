// SPDX-License-Identifier: Apache-2.0
// Offline SM-G5309W ARM32 board trial. Enforce the complete geometry and firmware identity.
#pragma once
#include <android-base/unique_fd.h>
#include <android-base/logging.h>
#include <fstab/fstab.h>
#include <openssl/sha.h>
#include <linux/fs.h>
#include <linux/loop.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/sysmacros.h>
#include <fcntl.h>
#include <unistd.h>
#include <cstdint>
#include <cstring>
#include <string>
#include <memory>
#include "expected.h"
#include "guard.h"

namespace ctc_trial {
using android::base::unique_fd;
static constexpr char root[]="/dev/ctc12-host";
static constexpr char outer[]="/dev/block/mmcblk0p27";
static constexpr char marker[]="CTC12-ARM32-CTC-G5309W-HW1-SESSION-1\n";
struct Target {
    const char *name,*loop,*point,*hash;
    uint64_t bytes;
    int number;
};
static constexpr Target slots[]={
    {"system.ext4","/dev/block/loop5","/system",TRIAL_SYSTEM_HASH,TRIAL_SYSTEM_SIZE,5},
    {"data.ext4","/dev/block/loop6","/data",TRIAL_DATA_HASH,TRIAL_DATA_SIZE,6},
    {"cache.ext4","/dev/block/loop7","/cache",TRIAL_CACHE_HASH,TRIAL_CACHE_SIZE,7}
};
static bool stop(const char* why) {
    LOG(ERROR) << "CTC_TRIAL refuse " << why << " errno=" << errno;
    return false;
}
static bool regular(int fd,uint64_t bytes,dev_t dev) {
    struct stat64 s{};
    return fd>=0 && !fstat64(fd,&s) && S_ISREG(s.st_mode) && s.st_nlink==1 && s.st_dev==dev &&
        s.st_uid==0 && s.st_gid==0 && (s.st_mode&07777)==0600 &&
        s.st_size>=0 && static_cast<uint64_t>(s.st_size)==bytes;
}
static bool digest(int fd,const Target& t) {
    constexpr size_t chunk=256*1024;
    std::unique_ptr<uint8_t[]> buf(new(std::nothrow) uint8_t[chunk]);
    SHA256_CTX hash;
    if(!buf||!SHA256_Init(&hash))return false;
    for(uint64_t off=0;off<t.bytes;) {
        const size_t request=static_cast<size_t>(std::min<uint64_t>(chunk,t.bytes-off));
        const ssize_t n=TEMP_FAILURE_RETRY(pread64(fd,buf.get(),request,static_cast<off64_t>(off)));
        if(n<=0 || !SHA256_Update(&hash,buf.get(),static_cast<size_t>(n)))return false;
        off+=static_cast<uint64_t>(n);
    }
    uint8_t data[SHA256_DIGEST_LENGTH];
    if(!SHA256_Final(data,&hash))return false;
    static constexpr char hex[]="0123456789abcdef";
    for(size_t i=0;i<sizeof(data);++i) {
        if(hex[data[i]>>4]!=t.hash[2*i] || hex[data[i]&15]!=t.hash[2*i+1])return false;
    }
    return true;
}
static bool host(int fd,dev_t* dev) {
    unsigned long long size=0;
    struct stat s{};
    if(fd<0||fstat(fd,&s)||!S_ISBLK(s.st_mode)||ioctl(fd,BLKGETSIZE64,&size)||
       size!=5823774720ULL || major(s.st_rdev)!=179 || minor(s.st_rdev)!=27)return false;
    uint8_t b[512]{};
    if(pread64(fd,b,sizeof(b),1024)!=ssize_t(sizeof(b)) || !ctc_gate::clean(b,sizeof(b)))return false;
    *dev=s.st_rdev;
    return true;
}
static bool clean_slot(int fd,int number) {
    struct stat s{};
    struct loop_info64 v{};
    return fd>=0 && fstat(fd,&s)==0 && S_ISBLK(s.st_mode) && major(s.st_rdev)==7 &&
        minor(s.st_rdev)==unsigned(number) && ioctl(fd,LOOP_GET_STATUS64,&v)<0 && errno==ENXIO;
}
struct Attached {
    unique_fd loop[3];
    int count=0;
    bool mounted=false,keep=false;
    ~Attached(){
        if(!keep)for(int i=count-1;i>=0;--i)ioctl(loop[i].get(),LOOP_CLR_FD,0);
        if(mounted)umount2(root,MNT_DETACH);
        rmdir(root);
    }
};
static bool prepare(android::fs_mgr::Fstab& fs) {
    LOG(INFO)<<"CTC_TRIAL prepare board";
    if(fs.size()!=3)return stop("fstab-size");
    if(fs[0].mount_point!="/cache" || fs[2].mount_point!="/system")
        return stop("dt-order");
    std::swap(fs[0],fs[2]);
    LOG(INFO)<<"CTC_TRIAL DT cache,data,system";
    for(size_t i=0;i<3;++i){
        const auto& e=fs[i];
        const auto& flags=e.fs_mgr_flags;
        if(e.mount_point!=slots[i].point || e.fs_type!="ext4" ||
           e.blk_device!=slots[i].loop || !flags.first_stage_mount ||
           flags.verify || flags.verify_at_boot || flags.recovery_only || flags.slot_select ||
           flags.avb || !e.avb_keys.empty() || flags.logical || flags.formattable ||
           ((e.flags&MS_RDONLY)!=0)!=(i==0))return stop("fstab-policy");
    }
    if(!ctc_disk::verify())return stop("geometry");
    unique_fd device(open(outer,O_RDONLY|O_NOFOLLOW|O_CLOEXEC));
    dev_t dev{};
    if(!host(device.get(),&dev))return stop("host");
    if(mkdir(root,0700))return stop("mountpoint");
    Attached state;
    for(int i=0;i<3;++i){
        state.loop[i].reset(open(slots[i].loop,O_RDWR|O_NOFOLLOW|O_CLOEXEC));
        if(!clean_slot(state.loop[i].get(),slots[i].number))return stop("occupied");
    }
    const unsigned long safe=MS_NOSUID|MS_NODEV|MS_NOEXEC|MS_NOATIME;
    if(mount(outer,root,"ext4",safe|MS_RDONLY,"barrier=1"))return stop("read-only-mount");
    state.mounted=true;
    const int readOnly=O_RDONLY|O_NOFOLLOW|O_CLOEXEC;
    unique_fd tests(open("/dev/ctc12-host/media",readOnly|O_DIRECTORY));
    struct stat parent{};
    if(tests.get()<0||fstat(tests.get(),&parent)||parent.st_dev!=dev||parent.st_uid!=1023||
       parent.st_gid!=1023||(parent.st_mode&07777)!=0770)return stop("test-root");
    unique_fd dir(openat(tests.get(),"ctc12g5309w",readOnly|O_DIRECTORY));
    struct stat ds{};
    if(dir.get()<0||fstat(dir.get(),&ds)||ds.st_dev!=dev||ds.st_uid||ds.st_gid||
       (ds.st_mode&07777)!=0700)return stop("directory");
    unique_fd arm(openat(dir.get(),"armed",readOnly));
    char buf[sizeof(marker)]{};
    if(!regular(arm.get(),sizeof(marker)-1,dev) ||
       read(arm.get(),buf,sizeof(buf))!=ssize_t(sizeof(marker)-1) ||
       memcmp(buf,marker,sizeof(marker)) || !fstatat(dir.get(),"used",&ds,AT_SYMLINK_NOFOLLOW) ||
       errno!=ENOENT)return stop("not-armed");
    unique_fd files[3];
    for(int i=0;i<3;++i) {
        files[i].reset(openat(dir.get(),slots[i].name,readOnly));
        if(!regular(files[i].get(),slots[i].bytes,dev))return stop("metadata");
        if(!digest(files[i].get(),slots[i]))return stop("digest");
        LOG(INFO)<<"CTC_TRIAL verified "<<slots[i].point;
    }
    struct statfs64 prior{};
    if(fstatfs64(dir.get(),&prior)||uint64_t(prior.f_bavail)*prior.f_bsize<512ULL*1024*1024)
        return stop("reserve");
    if(mount(outer,root,"ext4",safe|MS_REMOUNT,"barrier=1"))return stop("write-mount");
    for(int i=1;i<3;++i){
        unique_fd rw(openat(dir.get(),slots[i].name,O_RDWR|O_NOFOLLOW|O_CLOEXEC));
        struct stat64 first{},second{};
        if(!regular(rw.get(),slots[i].bytes,dev) || fstat64(files[i].get(),&first) ||
           fstat64(rw.get(),&second) || first.st_ino!=second.st_ino ||
           fallocate64(rw.get(),0,0,static_cast<off64_t>(slots[i].bytes))||fsync(rw.get()))return stop("allocation");
        files[i]=std::move(rw);
    }
    struct statfs64 available{};
    if(fstatfs64(dir.get(),&available)||uint64_t(available.f_bavail)*available.f_bsize<512ULL*1024*1024)
        return stop("reserve");
    for(int i=0;i<3;++i){
        const int loop=state.loop[i].get();
        if(!clean_slot(loop,slots[i].number)||ioctl(loop,LOOP_SET_FD,files[i].get()))return stop("bind");
        ++state.count;
        struct loop_info64 status{};
        struct stat64 f{};
        unsigned long long n=0;
        if(ioctl(loop,LOOP_GET_STATUS64,&status) || ioctl(loop,BLKGETSIZE64,&n) ||
           fstat64(files[i].get(),&f) || status.lo_inode!=f.st_ino ||
           status.lo_offset!=0 || status.lo_sizelimit!=0 || n!=slots[i].bytes ||
           ((status.lo_flags&LO_FLAGS_READ_ONLY)!=0)!=(i==0))return stop("binding");
    }
    if(renameat(dir.get(),"armed",dir.get(),"used")||fsync(dir.get()))return stop("consume");
    if(umount2(root,MNT_DETACH))return stop("detach");
    state.mounted=false;
    state.keep=true;
    // All mount targets already come from the DT.
    LOG(INFO)<<"CTC_TRIAL detached outer; system=loop5(ro) data=loop6 cache=loop7";
    return true;
}
// Drop only the temporary /dev names created in early ramdisk tmpfs. The
// mounts hold the devices, and ueventd will create the permanent block nodes
// using its normal contexts. No policy changes or access to physical storage.
inline bool retire() {
    struct statfs64 fs{};
    struct stat device_dir{};
    if(statfs64("/dev/block",&fs)||fs.f_type!=0x01021994||
       lstat("/dev/block",&device_dir)||!S_ISDIR(device_dir.st_mode))return stop("tmpfs");
    for(const auto& t:slots) {
        struct stat node{},point{};
        if(lstat(t.loop,&node)||node.st_dev!=device_dir.st_dev||!S_ISBLK(node.st_mode)||
           major(node.st_rdev)!=7||minor(node.st_rdev)!=unsigned(t.number)||
           stat(t.number==5?"/":t.point,&point)||point.st_dev!=node.st_rdev)return stop("mount-match");
        unique_fd loop(open(t.loop,O_RDWR|O_CLOEXEC|O_NOFOLLOW));
        loop_info64 info{};
        if(!loop.ok()||ioctl(loop.get(),LOOP_GET_STATUS64,&info))return stop("get-autoclear");
        info.lo_flags|=LO_FLAGS_AUTOCLEAR;
        if(ioctl(loop.get(),LOOP_SET_STATUS64,&info) || ioctl(loop.get(),LOOP_GET_STATUS64,&info) ||
           !(info.lo_flags&LO_FLAGS_AUTOCLEAR) || ((info.lo_flags&LO_FLAGS_READ_ONLY)!=0)!=(t.number==5))
            return stop("set-autoclear");
        if(unlink(t.loop))return stop("early-name");
    }
    LOG(INFO)<<"CTC_TRIAL mounted, autoclear, ueventd owns block node creation";
    return true;
}
} // namespace ctc_trial
