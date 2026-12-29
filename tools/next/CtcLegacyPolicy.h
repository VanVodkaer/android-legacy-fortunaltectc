// SPDX-License-Identifier: Apache-2.0
// Netfilter policy for the Samsung MSM8916 3.10.28 Android kernel.
// Accounting order follows AOSP netd's Android R XT_QTAGUID backend.
#pragma once
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace ctc_legacy {
using Uids = std::set<uint32_t>;
using Interfaces = std::map<uint32_t, std::string>;

inline bool safeInterface(const std::string& name) {
    static const std::string chars =
            "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-";
    return !name.empty() && name.size() < 16 && name.front() != '-' &&
           name.find_first_not_of(chars) == std::string::npos;
}

inline std::string ingress(const Interfaces& allowed) {
    std::string s = "*filter\n:fw_ctc_in -\n-A fw_ctc_in -i lo -j RETURN\n";
    for (const auto& entry : allowed) {
        if (!safeInterface(entry.second)) return {};
        s += "-A fw_ctc_in ! -i " + entry.second + " -m owner --uid-owner " +
                std::to_string(entry.first) + " -j DROP\n";
    }
    return s + "COMMIT\n";
}

// Replacing both chains in a single transaction for each address family makes
// repeated add/remove calls idempotent. A deny always precedes an exception.
inline std::string metered(const Uids& deny, const Uids& allow, uint32_t maxSystemUid) {
    std::string s = "*filter\n:bw_penalty_box -\n:bw_happy_box -\n";
    for (uint32_t uid : deny) {
        s += "-A bw_penalty_box -m owner --uid-owner " + std::to_string(uid) + " -j REJECT\n";
    }
    s += "-A bw_penalty_box -j bw_happy_box\n";
    s += "-A bw_happy_box -m owner --uid-owner 0-" + std::to_string(maxSystemUid) + " -j RETURN\n";
    for (uint32_t uid : allow) {
        s += "-A bw_happy_box -m owner --uid-owner " + std::to_string(uid) + " -j RETURN\n";
    }
    return s + "-A bw_happy_box -j bw_data_saver\nCOMMIT\n";
}

inline std::vector<std::string> accounting(uint32_t billing, uint32_t maxSystemUid,
                                           uint32_t clatUid) {
    char number[16];
    std::snprintf(number, sizeof(number), "0x%x", billing);
    const std::string mask(number);
    const std::string clat = std::to_string(clatUid);
    return {
        "*filter",
        "-A bw_INPUT -j bw_global_alert",
        "-A bw_INPUT -p esp -j RETURN",
        "-A bw_INPUT -m mark --mark " + mask + "/" + mask + " -j RETURN",
        "-A bw_INPUT -m owner --socket-exists",
        "-A bw_INPUT -j MARK --or-mark " + mask,
        "-A bw_OUTPUT -j bw_global_alert",
        "-A bw_OUTPUT -o ipsec+ -j RETURN",
        "-A bw_OUTPUT -m policy --pol ipsec --dir out -j RETURN",
        "-A bw_OUTPUT -m owner --uid-owner " + clat + " -j RETURN",
        "-A bw_OUTPUT -m owner --socket-exists",
        "-A bw_costly_shared -j bw_penalty_box",
        "-A bw_penalty_box -j bw_happy_box",
        "-A bw_happy_box -m owner --uid-owner 0-" + std::to_string(maxSystemUid) + " -j RETURN",
        "-A bw_happy_box -j bw_data_saver",
        "-A bw_data_saver -j RETURN",
        "COMMIT",
        "*raw",
        "-A bw_raw_PREROUTING -i ipsec+ -j RETURN",
        "-A bw_raw_PREROUTING -m policy --pol ipsec --dir in -j RETURN",
        "-A bw_raw_PREROUTING -m owner --socket-exists",
        "COMMIT",
        "*mangle",
        "-A bw_mangle_POSTROUTING -o ipsec+ -j RETURN",
        "-A bw_mangle_POSTROUTING -m policy --pol ipsec --dir out -j RETURN",
        "-A bw_mangle_POSTROUTING -j MARK --set-mark 0x0/" + mask,
        "-A bw_mangle_POSTROUTING -m owner --uid-owner " + clat + " -j RETURN",
        "-A bw_mangle_POSTROUTING -m owner --socket-exists",
        "COMMIT\n",
    };
}

// Restoring rules for V4V6 is two separate kernel operations. If one fails,
// attempt to restore the last accepted policy on both, then report the error.
template <typename Install>
inline int applyPolicy(const std::string& prior, const std::string& desired,
                       Install apply, bool* rollbackFailed) {
    *rollbackFailed = false;
    if (desired.empty() || prior.empty()) return -EINVAL;
    if (prior == desired) return 0;
    const int res = apply(desired);
    if (res != 0) *rollbackFailed = (apply(prior) != 0);
    return res;
}
}  // namespace ctc_legacy

