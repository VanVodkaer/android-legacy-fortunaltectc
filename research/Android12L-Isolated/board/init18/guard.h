// SPDX-License-Identifier: Apache-2.0
// Partition checks for the strictly offline Android early-mount development image.
// Only the selected user volume can remain writable. No content reads on other volumes.
#pragma once
#include <android-base/file.h>
#include <android-base/strings.h>
#include <android-base/unique_fd.h>
#include <android-base/logging.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <linux/fs.h>
#include <unistd.h>
#include <fcntl.h>
#include <set>
#include "identity.h"
#include <string>
namespace ctc_disk {
constexpr char base[]="mmcblk0";
constexpr char separator[]="p";
constexpr int expectedMajor=179;
struct Slot {unsigned int index;uint64_t offset,size;const char* name;};
static constexpr Slot layout[]={
#include "layout.inc"
};
static_assert(sizeof(layout)/sizeof(layout[0])==27);
using android::base::unique_fd;
inline void needed(std::set<std::string>& names) {
    names.emplace(base);
    for (const auto& slot:layout)names.emplace(slot.name);
    names.insert({"loop5","loop6","loop7"});
}
static bool attribute(const std::string& file,const std::string& expected) {
    std::string v;
    return android::base::ReadFileToString(file,&v)&&android::base::Trim(v)==expected;
}
static bool node(const std::string& sys,const std::string& name,unsigned int number,
        uint64_t length,unique_fd& fd,unsigned int* blockMajor) {
    fd.reset(open(("/dev/block/"+name).c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW));
    struct stat s{};
    unsigned long long n=0;
    if(!fd.ok()||fstat(fd.get(),&s)||!S_ISBLK(s.st_mode)||ioctl(fd.get(),BLKGETSIZE64,&n)||
            n!=length*512ULL||minor(s.st_rdev)!=number)return false;
    const unsigned int m=major(s.st_rdev);
    if(number==0)*blockMajor=m;
    if(m!=*blockMajor || (expectedMajor!=0 && m!=unsigned(expectedMajor)))return false;
    return attribute(sys+"/size",std::to_string(length))&&
        attribute(sys+"/dev",std::to_string(m)+":"+std::to_string(number));
}
inline bool verify() {
    const std::string root=std::string("/sys/block/")+base;
    std::string model,cmdline;
    if(access("/sys/block/vda",F_OK)==0||!attribute(root+"/queue/logical_block_size","512")||
       !android::base::ReadFileToString("/proc/device-tree/model",&model)||
       !android::base::ReadFileToString("/proc/cmdline",&cmdline)||
       !ctc_gate::board(model,cmdline))return false;
    unsigned int m=0;
    unique_fd disk[28];
    if(!node(root,base,0,15269888ULL,disk[0],&m))return false;
    for(const auto& slot:layout) {
        unsigned int i=slot.index;
        const std::string name=std::string(base)+separator+std::to_string(i);
        const std::string sys=root+"/"+name;
        std::string event;
        if(!node(sys,name,i,slot.size,disk[i],&m)||!attribute(sys+"/start",std::to_string(slot.offset))||
           !attribute(sys+"/partition",std::to_string(i))||!android::base::ReadFileToString(sys+"/uevent",&event)||
           event.find("\nPARTNAME="+std::string(slot.name)+"\n")==std::string::npos) {
            LOG(ERROR)<<"CTC_TRIAL partition mismatch "<<i;
            return false;
        }
    }
    // BLKROSET sets the kernel's volatile read-only bit. Never clear it.
    int protect=1;
    for(unsigned int i=0;i<27;++i) {
        int state=0;
        if(ioctl(disk[i].get(),BLKROGET,&state)||
           (!state&&ioctl(disk[i].get(),BLKROSET,&protect))||
           ioctl(disk[i].get(),BLKROGET,&state)||state!=1)return false;
    }
    int status=1;
    if(ioctl(disk[27].get(),BLKROGET,&status)||status!=0)return false;
    LOG(INFO)<<"CTC_TRIAL protected parent and partitions 1..26, verified 27";
    return true;
}
} // namespace ctc_disk

