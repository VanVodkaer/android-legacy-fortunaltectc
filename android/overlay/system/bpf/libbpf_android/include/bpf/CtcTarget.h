// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <string>
namespace ctc_legacy {
inline bool isTarget(const std::string& device, const std::string& release) {
    return device == "fortunaltectc" && release == "3.10.28-g5309w-r";
}
// The offline test kernel uses the same netfilter code, a separate machine
// model and a distinct release. Never select it from ro.product.device alone.
inline bool isVirtualTarget(const std::string& device, const std::string& release,
                            const std::string& hardware) {
    return device == "fortunaltectc" && release == "3.10.28-ctc32-virt" &&
           hardware == "ctcvirt";
}
}  // namespace ctc_legacy

