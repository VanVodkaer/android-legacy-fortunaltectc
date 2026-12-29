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
}
