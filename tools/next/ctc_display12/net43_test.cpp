// SPDX-License-Identifier: Apache-2.0
#include "CtcWifiRoute.h"
#include <cassert>
#include <cstdio>
using ctc_wifi::candidate;
using ctc_wifi::inSubnet;
int main() {
    rtmsg route{};
    route.rtm_family=AF_INET; route.rtm_type=RTN_UNICAST;
    route.rtm_protocol=RTPROT_STATIC; route.rtm_scope=RT_SCOPE_UNIVERSE;
    auto allowed = [&](int rc=-ENETUNREACH, uint16_t op=RTM_NEWROUTE, uint32_t table=1009,
                       const char* iface="wlan0", uint32_t index=9, const char* hop="10.0.0.1") {
        return candidate(rc,op,route,table,1000,iface,index,hop);
    };
    assert(allowed());
    for (int rc : {0,-EACCES,-EPERM,-EINVAL,-ENODEV,-EEXIST,-ENETDOWN}) assert(!allowed(rc));
    assert(!allowed(-ENETUNREACH,RTM_DELROUTE));
    for (unsigned t : {0u,97u,98u,99u,254u,1000u,1008u,1010u}) assert(!allowed(-ENETUNREACH,RTM_NEWROUTE,t));
    for (auto n : {"wlan1","tun0","lo","rmnet0","eth0","p2p0","wlan0x",""})
        assert(!allowed(-ENETUNREACH,RTM_NEWROUTE,1009,n));
    assert(!allowed(-ENETUNREACH,RTM_NEWROUTE,1009,nullptr));
    assert(!allowed(-ENETUNREACH,RTM_NEWROUTE,1009,"wlan0",9,nullptr));
    assert(!allowed(-ENETUNREACH,RTM_NEWROUTE,1000,"wlan0",0));
    route.rtm_family=AF_INET6;assert(!allowed());route.rtm_family=AF_INET;
    route.rtm_type=RTN_THROW;assert(!allowed());route.rtm_type=RTN_UNICAST;
    route.rtm_dst_len=1;assert(!allowed());route.rtm_dst_len=0;
    route.rtm_flags=RTNH_F_ONLINK;assert(!allowed());route.rtm_flags=0;
    route.rtm_protocol=RTPROT_BOOT;assert(!allowed());route.rtm_protocol=RTPROT_STATIC;
    route.rtm_scope=RT_SCOPE_LINK;assert(!allowed());route.rtm_scope=RT_SCOPE_UNIVERSE;
    for (unsigned prefix=1;prefix<=30;prefix++) {
        uint32_t mask=0xffffffffu<<(32-prefix);
        uint32_t host=0xc0a80102u;
        if (prefix<3) host=0x0a0f0002u;
        assert(inSubnet(host,mask,host-1));
        assert(!inSubnet(host,mask,host));
        assert(!inSubnet(host,mask,host&mask));
        assert(!inSubnet(host,mask,host|~mask));
        assert(!inSubnet(host,mask,(host-1)^(1u<<(32-prefix))));
    }
    for (uint32_t mask : {0u,0xfffffffEu,0xffffffffu,0xff00ff00u,0xfffdff00u})
        assert(!inSubnet(0x0a000002u,mask,0x0a000001u));
    for (uint32_t gateway : {1u,0x7f000001u,0xe0000001u,0xf0000011u,0xfffffffeu})
        assert(!inSubnet(gateway-1,0xffffff00u,gateway));
    assert(allowed());
    puts("OK: route type, operation, error, table, interface, gateway and 30 subnet lengths");
}
