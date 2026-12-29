"""Apply only to the pinned AOSP software gralloc sources in a private build."""
from pathlib import Path
import shutil
def patch(d):
    def alter(n,a,b):
        p=d/n
        text=p.read_text()
        if text.count(a)!=1:raise ValueError((n,a))
        p.write_text(text.replace(a,b))
    shutil.copyfile(Path(__file__).with_name('ctc_420.h'),d/'ctc_420.h')
    h='gralloc_priv.h';g='gralloc.cpp'
    alter(h,'PRIV_FLAGS_FRAMEBUFFER = 0x00000001','PRIV_FLAGS_FRAMEBUFFER = 0x00000001,\n        PRIV_FLAGS_YV12 = 2,\n        PRIV_FLAGS_FLEX420 = 4')
    alter(h,'    int     pid;','''    int     pid;
    // The former tail padding is shared by both ABIs. Keep total size 48.
    uint16_t yuv_width;
    uint16_t yuv_height;''')
    alter(h,'base(0), pid(getpid())','base(0), pid(getpid()), yuv_width(0), yuv_height(0)')
    alter(g,'#include "gr.h"','''#include "gr.h"
#include "ctc_420.h"
static_assert(sizeof(private_handle_t) == 48, "32/64 transport size");
static_assert(sizeof(native_handle_t) == 12, "native transport prefix");

static int ctc_lock_420(gralloc_module_t const*, buffer_handle_t buffer, int,
        int left, int top, int width, int height, android_ycbcr* out) {
    if (!out || private_handle_t::validate(buffer) != 0) return -EINVAL;
    const private_handle_t* h = static_cast<const private_handle_t*>(buffer);
    const bool flex = h->flags == private_handle_t::PRIV_FLAGS_FLEX420;
    ctc::Layout info;
    if ((!flex && h->flags != private_handle_t::PRIV_FLAGS_YV12) ||
        !ctc::make420(h->yuv_width, h->yuv_height, flex, &info) ||
        !ctc::contains(h->yuv_width, h->yuv_height, left, top, width, height) ||
        h->offset != 0 || h->size <= 0 || info.bytes > static_cast<size_t>(h->size) ||
        !h->base || h->base > UINTPTR_MAX - info.bytes) return -EINVAL;
    uint8_t* p = reinterpret_cast<uint8_t*>(static_cast<uintptr_t>(h->base));
    *out = {};
    out->y = p;
    out->cr = p + info.cr;
    out->cb = p + info.cb;
    out->ystride = info.ystride;
    out->cstride = info.cstride;
    out->chroma_step = 1;
    return 0;
}''')
    alter(g,'.version_major = 1,','.version_major = GRALLOC_MODULE_API_VERSION_0_2,')
    alter(g,'.unlock = gralloc_unlock,','.unlock = gralloc_unlock,\n        .lock_ycbcr = ctc_lock_420,')
    alter(g,'    int bytesPerPixel = 0;', '''    if (format == HAL_PIXEL_FORMAT_YV12 || format == HAL_PIXEL_FORMAT_YCbCr_420_888) {
        const bool flex = format == HAL_PIXEL_FORMAT_YCbCr_420_888;
        ctc::Layout info;
        if (!ctc::make420(width, height, flex, &info)) return -EINVAL;
        int rc = gralloc_alloc_buffer(dev, info.bytes, usage & ~GRALLOC_USAGE_HW_FB, pHandle);
        if (rc) return rc;
        private_handle_t* h = static_cast<private_handle_t*>(const_cast<native_handle_t*>(*pHandle));
        h->flags = flex ? private_handle_t::PRIV_FLAGS_FLEX420 : private_handle_t::PRIV_FLAGS_YV12;
        h->yuv_width = static_cast<uint16_t>(width);
        h->yuv_height = static_cast<uint16_t>(height);
        *pStride = static_cast<int>(info.ystride);
        return 0;
    }

    int bytesPerPixel = 0;''')
    alter('mapper.cpp','    *vaddr = (void*)hnd->base;\n    return 0;\n}\n\nint gralloc_unlock','''    if (!vaddr || hnd->flags == private_handle_t::PRIV_FLAGS_FLEX420) return -EINVAL;
    *vaddr = (void*)hnd->base;
    return 0;
}

int gralloc_unlock''')
