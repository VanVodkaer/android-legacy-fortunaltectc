// SPDX-License-Identifier: Apache-2.0
#include "identity.h"
#include <array>
#include <iostream>
#include <utility>
#include <cassert>
using namespace ctc_gate;
int main(){
    unsigned tests=0;
    const char m[]="Samsung FORTUNA PROJECT Rev11";
    const std::string model(m,sizeof(m));
    const std::string args="androidboot.hardware=qcom androidboot.bootdevice=7824900.sdhci androidboot.bootloader=G5309WKEU1AOI1 buildvariant=userdebug";
    auto test=[&](bool predicate){assert(predicate);++tests;};
    test(board(model,args));test(board(model,args+"\n"));
    test(board(model,"console=null "+args+" androidboot.selinux=enforcing androidboot.mode=normal"));
    test(!board(m,args));test(!board(model+std::string(1,0),args));
    for(size_t i=0;i<model.size();++i){auto bad=model;bad[i]^=1;test(!board(bad,args));}
    for(size_t i=0;i<args.size();++i){
        if(args[i]==' ')continue;
        auto bad=args;bad[i]^=1;test(!board(model,bad));
    }
    for(auto flag:{"androidboot.selinux=permissive","androidboot.mode=charger","enforcing=0","androidboot.hardware=qcom",
          "androidboot.bootloader=unknown","skip_initramfs","androidboot.force_normal_boot=1","androidboot.init_fatal_panic=true",
          "androidboot.slot_suffix=_a","androidboot.bootdevice=vda","selinux=0","androidboot.super_partition=foo"})
        test(!board(model,args+" "+flag));
    test(!board(model,args+std::string(1,0)));
    std::array<uint8_t,512> b{};
    auto write=[&](int i,uint32_t x){for(int n=0;n<4;++n)b[i+n]=x>>(8*n);};
    auto valid=[&](){return clean(b.data(),b.size());};
    test(!valid());
    b[56]=0x53;b[57]=0xef;b[58]=1;
    write(24,2);write(92,4);write(96,0x42);write(4,5823774720ULL/4096);
    test(valid());
    test(!clean(nullptr,512));test(!clean(b.data(),510));
    for(auto [off,wrong]:{std::pair<int,uint32_t>{24,1},{92,0},{96,0x46},{96,0x4a},{96,0xc2},{96,2},{336,1},
            {4,0},{4,1421821},{4,1421820-4097},{4,UINT32_MAX},{56,0},{56,0x0000EF53},{56,0x0003EF53},{96,0x10042},{96,0x20042}}) {
        auto old=b;write(off,wrong);test(!valid());b=old;
    }
    for(int i=0;i<=4096;++i){write(4,1421820-i);test(valid());}
    std::cout<<"PASS "<<tests<<'\n';
}

