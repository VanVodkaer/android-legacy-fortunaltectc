// SPDX-License-Identifier: Apache-2.0
// CPU-accessible 4:2:0 planes for the ctcvirt64 software graphics module.
// The guest has no Qualcomm display or physical graphics allocator.
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace ctc {
struct Layout {
    size_t ystride, cstride, cr, cb, bytes;
};
static inline bool make420(int width, int height, bool flexible, Layout* p) {
    // Both transported dimensions fit in uint16_t. Bound aggregate storage
    // below the signed private_handle_t capacity on either ABI.
    if (!p || width <= 0 || height <= 0 || width > 16384 || height > 16384 ||
            (!flexible && ((width | height) & 1))) return false;
    const size_t y = (static_cast<size_t>(width) + 15) & ~size_t(15);
    const size_t c = (y/2 + 15) & ~size_t(15);
    const size_t lum = y * height;
    const size_t chroma = c * ((height+1)/2);
    *p = {y, c, lum, lum + chroma, lum + chroma * 2};
    return true;
}
static inline bool contains(int width, int height, int left, int top, int w, int h) {
    return left >= 0 && top >= 0 && w >= 0 && h >= 0 &&
           w <= width && h <= height && left <= width - w && top <= height - h;
}
}
