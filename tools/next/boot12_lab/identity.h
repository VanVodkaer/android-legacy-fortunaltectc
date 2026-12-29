// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <cstdint>
#include <cstring>
#include <string>
namespace ctc_gate {
// Fail closed on ambiguous parameters. Nothing supplied by Android apps is used.
static bool board(const std::string& model,const std::string& cmd) {
    constexpr char exact[]="Samsung FORTUNA PROJECT Rev11";
    if(model.size()!=sizeof(exact)||std::memcmp(model.data(),exact,sizeof(exact))||
       cmd.empty()||cmd.size()>8192||cmd.find('\0')!=std::string::npos)return false;
    const std::string required[]={"androidboot.hardware=qcom","androidboot.bootdevice=7824900.sdhci",
                                  "androidboot.bootloader=G5309WKEU1AOI1","buildvariant=userdebug"};
    const std::string optional[]={"androidboot.selinux=enforcing","enforcing=1","selinux=1",
                                 "androidboot.mode=normal","androidboot.init_fatal_panic=false"};
    uint32_t found=0;
    size_t p=0;
    while(p<cmd.size()) {
        size_t n=cmd.find_first_of(" \n\t\r",p);
        if(n==std::string::npos)n=cmd.size();
        auto word=cmd.substr(p,n-p);
        p=n+1;
        if(word.empty())continue;
        const auto key=word.substr(0,word.find('='));
        auto verify=[&](const std::string& full,unsigned index){
            if(key!=full.substr(0,full.find('=')))return true;
            const uint32_t mask=1U<<index;
            if(word!=full || (found&mask))return false;
            found|=mask;return true;
        };
        unsigned int i=0;
        for(const auto& entry:required)if(!verify(entry,i++))return false;
        for(const auto& entry:optional)if(!verify(entry,i++))return false;
        if(key=="androidboot.force_normal_boot" || key=="skip_initramfs" ||
           key=="androidboot.init_fatal_reboot_target" || key=="androidboot.slot_suffix" ||
           key=="androidboot.slot" || key=="androidboot.super_partition" || key=="androidboot.forceencrypt")
            return false;
    }
    return (found&15U)==15U;
}
static uint32_t le32(const uint8_t* p) {
    return uint32_t(p[0]) | (uint32_t(p[1])<<8) | (uint32_t(p[2])<<16) | (uint32_t(p[3])<<24);
}
static bool clean(const uint8_t* b,size_t count) {
    if(!b || count!=512 || b[56]!=0x53 || b[57]!=0xef || b[58]!=1 || b[59]!=0)return false;
    auto feat=le32(b+96);
    if((feat & (0x4U|0x8U|0x80U|0x10000U|0x20000U)) || !(feat&0x40U) ||
       le32(b+24)!=2 || !(le32(b+92)&4U) || le32(b+336)!=0)return false;
    constexpr uint64_t size=5823774720ULL;
    uint64_t bytes=uint64_t(le32(b+4))*4096ULL;
    return bytes<=size && size-bytes<=16ULL*1024ULL*1024ULL;
}
} // namespace ctc_gate

