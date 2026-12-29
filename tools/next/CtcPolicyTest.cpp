// SPDX-License-Identifier: Apache-2.0
// Host-side validation and inputs for isolated, NIC-free tests on the virtual ARM kernel.
#include "CtcLegacyPolicy.h"
#include "CtcTarget.h"
#include <cassert>
#include <fstream>
#include <iostream>

static void put(const std::string& name, const std::string& text) {
    std::ofstream f("root/ctc/" + name);
    f << text;
    f.close();
    assert(f.good());
}
int main() {
    using namespace ctc_legacy;
    assert(isTarget("fortunaltectc","3.10.28-g5309w-r"));
    assert(!isTarget("fortunalteub","3.10.28-g5309w-r"));
    assert(!isTarget("fortunaltectc","5.10.0"));
    assert(!isTarget("fortunaltectc","3.10.28-g5309w-r-extra"));
    assert(!isTarget("fortunaltectc","3.10.28-ctc32-virt"));
    assert(isVirtualTarget("fortunaltectc","3.10.28-ctc32-virt","ctcvirt"));
    assert(!isVirtualTarget("fortunaltectc","3.10.28-ctc32-virt","qcom"));
    assert(!isVirtualTarget("fortunalteub","3.10.28-ctc32-virt","ctcvirt"));
    assert(!isVirtualTarget("fortunaltectc","3.10.28-g5309w-r","ctcvirt"));
    assert(!isVirtualTarget("fortunaltectc","5.10.0","ctcvirt"));
    assert(!safeInterface("") && !safeInterface("lo\n") && !safeInterface("wlan+") &&
           !safeInterface("-o") && !safeInterface("abcdefghijklmnop"));
    assert(ingress({{123,"bad name"}}).empty());
    assert(safeInterface("tun0") && safeInterface("rmnet_data1"));
    std::string base="*filter\n";
    for (const char* n : {"bw_INPUT","bw_OUTPUT","bw_global_alert","bw_costly_shared",
            "bw_penalty_box","bw_happy_box","bw_data_saver","fw_ctc_in"}) {
        base += ":" + std::string(n) + " -\n";
    }
    base += "-A INPUT -j bw_INPUT\n-A INPUT -j fw_ctc_in\n-A OUTPUT -j bw_OUTPUT\n";
    base += "-A OUTPUT -o lo -j bw_costly_shared\nCOMMIT\n";
    base += "*raw\n:bw_raw_PREROUTING -\n-A PREROUTING -j bw_raw_PREROUTING\nCOMMIT\n";
    base += "*mangle\n:bw_mangle_POSTROUTING -\n-A POSTROUTING -j bw_mangle_POSTROUTING\nCOMMIT\n";
    auto rules=accounting(1u << 20,9999,1029);
    assert(rules.size()==29);
    std::string accounting;
    for (const auto& rule : rules) accounting+=rule+"\n";
    assert(accounting.find("object-pinned")==std::string::npos);
    const auto initial=metered({},{},9999);
    const auto changed=metered({10105,10105},{10105,10106},9999);
    assert(changed.find("--uid-owner 10105 -j REJECT")<changed.find("bw_penalty_box -j bw_happy_box"));
    std::vector<std::string> calls;
    bool rollback=true;
    auto retry=[&](const auto& s){calls.push_back(s);return s==initial ? 0 : -EREMOTEIO;};
    assert(applyPolicy(initial,initial,retry,&rollback)==0 && calls.empty() && !rollback);
    assert(applyPolicy(initial,{},retry,&rollback)==-EINVAL && calls.empty());
    assert(applyPolicy(initial,changed,retry,&rollback)==-EREMOTEIO && !rollback);
    assert(calls.size()==2 && calls[0]==changed && calls[1]==initial);
    assert(applyPolicy(initial,changed,[](const auto&){return -EIO;},&rollback)==-EIO && rollback);
    assert(applyPolicy(initial,changed,[](const auto&){return 0;},&rollback)==0 && !rollback);
    put("base",base);
    put("account",accounting);
    put("metered",changed);
    put("ingress",ingress({{10106,"tun0"},{10107,"tun0"}}));
    put("saver","*filter\n-R bw_data_saver 1 -j REJECT\nCOMMIT\n");
    put("reset",initial+ingress({})+"*filter\n-R bw_data_saver 1 -j RETURN\nCOMMIT\n");
    std::cout << "HOST_POLICY target, validation, ordering, deduplication and rollback PASS\n";
}

