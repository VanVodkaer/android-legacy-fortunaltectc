// SPDX-License-Identifier: Apache-2.0
// SM-G5309W: the 3.10 kernel sometimes cannot resolve an on-link gateway in
// Android's per-network table. Do not change global routing or VPN selection.
#pragma once
#include <arpa/inet.h>
#include <errno.h>
#include <ifaddrs.h>
#include <initializer_list>
#include <linux/rtnetlink.h>
#include <net/if.h>
#include <stdint.h>
#include <string.h>

namespace ctc_wifi {
inline bool candidate(int rc, uint16_t op, const rtmsg& route, uint32_t table, uint32_t offset,
                      const char* iface, uint32_t index, const char* nexthop) {
    return rc == -ENETUNREACH && op == RTM_NEWROUTE && route.rtm_family == AF_INET &&
           route.rtm_type == RTN_UNICAST && route.rtm_dst_len == 0 &&
           route.rtm_protocol == RTPROT_STATIC && route.rtm_scope == RT_SCOPE_UNIVERSE &&
           route.rtm_flags == 0 && iface && !strcmp(iface, "wlan0") && nexthop &&
           index != 0 && table > offset && table - offset == index;
}

// Host-order addresses. Limit retries to ordinary, contiguous broadcast subnets.
inline bool inSubnet(uint32_t local, uint32_t mask, uint32_t via) {
    const uint32_t host = ~mask;
    if (!mask || host < 3 || (host & (host + 1)) != 0 || ((local ^ via) & mask)) return false;
    for (uint32_t ip : {local, via}) {
        if (ip < 0x01000000u || ip >= 0xe0000000u || (ip >> 24) == 127 ||
            !(ip & host) || (ip & host) == host) return false;
    }
    return local != via;
}

inline bool directlyConnected(const char* iface, uint32_t index, const uint8_t* rawGateway) {
    uint32_t gw;
    memcpy(&gw, rawGateway, sizeof(gw));
    ifaddrs* head = nullptr;
    if (getifaddrs(&head) != 0) return false;
    bool found = false;
    for (const ifaddrs* p = head; p; p = p->ifa_next) {
        if (!p->ifa_name || strcmp(iface, p->ifa_name) != 0 || !(p->ifa_flags & IFF_UP) ||
            !(p->ifa_flags & IFF_BROADCAST) || (p->ifa_flags & (IFF_LOOPBACK | IFF_POINTOPOINT)) ||
            !p->ifa_addr || !p->ifa_netmask || p->ifa_addr->sa_family != AF_INET ||
            p->ifa_netmask->sa_family != AF_INET) continue;
        const auto* addr = reinterpret_cast<const sockaddr_in*>(p->ifa_addr);
        const auto* mask = reinterpret_cast<const sockaddr_in*>(p->ifa_netmask);
        if (inSubnet(ntohl(addr->sin_addr.s_addr), ntohl(mask->sin_addr.s_addr), ntohl(gw))) {
            found = true;
            break;
        }
    }
    freeifaddrs(head);
    return found && if_nametoindex(iface) == index;
}
}  // namespace ctc_wifi
