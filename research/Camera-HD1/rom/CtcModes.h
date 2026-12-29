// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <cstring>
#include <string>

namespace ctc_hd {
inline bool containsSize(const char* csv, const char* wanted) {
    if (!csv || !wanted || !*wanted) return false;
    const size_t n = std::strlen(wanted);
    while (*csv) {
        const char* end = std::strchr(csv, ',');
        size_t length = end ? static_cast<size_t>(end - csv) : std::strlen(csv);
        if (length == n && !std::memcmp(csv, wanted, n)) return true;
        if (!end) break;
        csv = end + 1;
    }
    return false;
}

inline std::string previewList(int id, const char* preview, const char* video, bool writing) {
    // Preserve both C4.4 compatibility lists including the write-only 528x432.
    // Read the vendor lists before applying the cap, never infer preview from
    // a camcorder profile or codec maxima. Do not promote the front camera.
    std::string result;
    if (id == 0) {
        for (const char* size : {"1920x1080", "1440x1080", "1280x720"}) {
            if (containsSize(preview, size) && containsSize(video, size)) {
                result += size;
                result += ',';
            }
        }
    }
    result += writing ? "640x360,640x480,528x432,352x288,320x240,176x144"
                      : "640x360,640x480,352x288,320x240,176x144";
    return result;
}

inline bool explicitVideoRate(int id, const char* hint, const char* mode, const char* range) {
    if (id || !hint || !mode || !range || std::strcmp(hint, "true")) return false;
    const bool hd = !std::strcmp(mode, "1920x1080") || !std::strcmp(mode, "1440x1080") ||
                    !std::strcmp(mode, "1280x720");
    return hd && (!std::strcmp(range, "30000,30000") || !std::strcmp(range, "15000,15000"));
}
} // namespace ctc_hd
