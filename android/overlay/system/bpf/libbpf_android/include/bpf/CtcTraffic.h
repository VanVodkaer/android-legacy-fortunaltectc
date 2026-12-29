// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <sys/utsname.h>
#include <android-base/properties.h>
#include "bpf/CtcTarget.h"

namespace ctc_legacy {
inline bool useQtaguid() {
    static const bool selected = [] {
        struct utsname uts = {};
        if (uname(&uts) != 0) return false;
        const std::string device = android::base::GetProperty("ro.product.device", "");
        return isTarget(device, uts.release) ||
               isVirtualTarget(device, uts.release, android::base::GetProperty("ro.hardware", ""));
    }();
    return selected;
}
}  // namespace ctc_legacy
