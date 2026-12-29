// SPDX-License-Identifier: Apache-2.0
// Included inside the HAL1 device implementation namespace and by host tests.
// This adapter is specific to the paired 32-bit C4.4 camera provider and HAL.
static bool ctcCamera(const camera_device_t* device) {
    return sizeof(void*) == 4 && device && device->common.module &&
            device->common.module->name &&
            !strcmp(device->common.module->name, "Samsung MSM8916 Camera Wrapper");
}

// Legacy video allocations are 8 private bytes. The producer writes a local
// native_handle_t* at offset 4. Never read a pointer out of a shared mapping.
// The framework receives only an empty type-3 header and a separate HIDL FD.
template<class Map, class Heap, class Callback>
static bool ctcSubmit(Map& pools, Mutex& lock, const sp<Heap>& source,
                      const Callback& callback, int32_t message, nsecs_t stamp) {
    static std::atomic<int> tickets{0};
    ctc_hd::Frame image{};
    VideoNativeHandleMetadata legacy{};
    static_assert(sizeof(legacy) == sizeof(source->ctcPayload), "metadata ABI");
    memcpy(&legacy, source->ctcPayload, sizeof(legacy));
    if (callback == nullptr || legacy.eType != kMetadataBufferTypeCameraSource ||
        !ctc_hd::parse(legacy.pHandle, &image, false)) {
        ALOGE("CtcHD rejected invalid producer metadata");
        return false;
    }
    image.cookie = ctc_hd::nextTicket(tickets);
    if (!image.cookie) return false;
    native_handle_t* wire = native_handle_create(1, 4);
    if (!wire) return false;
    const int fd = fcntl(image.fd, F_DUPFD_CLOEXEC, 0);
    if (fd < 0) {
        native_handle_delete(wire);
        return false;
    }
    ctc_hd::populate(wire, image, fd);

    sp<Heap> carrier;
    bool pending = false;
    {
        Mutex::Autolock guard(lock);
        pending = source->ctc.producer != 0;
        carrier = ctc_hd::reserve(pools, source.get(), image);
        if (carrier != nullptr) {
            VideoNativeHandleMetadata header{};
            header.eType = kMetadataBufferTypeNativeHandleSource;
            memcpy(carrier->mHidlHeapMemData, &header, sizeof(header));
        }
    }
    // No vendor or Binder call with mMemoryMapLock held. A borrowed handle
    // cannot be stashed in the HIDL batch vector after this callback.
    bool accepted = false;
    if (carrier != nullptr) {
        if (image.cookie <= 3 || image.cookie % 1800 == 0) {
            ALOGI("CtcHD video ticket=%d bytes=%d", image.cookie, image.size);
        }
        accepted = callback->handleCallbackTimestamp(
                static_cast<DataCallbackMsg>(message), wire,
                carrier->handle.mId, 0, stamp).isOk();
    }
    native_handle_close(wire);
    native_handle_delete(wire);
    if (accepted || pending) return true;
    if (carrier != nullptr) {
        Mutex::Autolock guard(lock);
        // A return racing a Binder failure may have already freed the frame.
        if (!ctc_hd::cancel(source.get(), carrier.get(), image.cookie)) return true;
    }
    ALOGE("CtcHD video submission failed");
    return false;
}

template<class Map, class Heap>
static sp<Heap> ctcReturn(Map& pools, Mutex& lock, const sp<Heap>& carrier,
                          const native_handle_t* borrowed) {
    // HIDL owns the incoming FD. No clone belongs to the legacy HAL.
    ctc_hd::Frame image{};
    if (!ctc_hd::parse(borrowed, &image, true)) return nullptr;
    Mutex::Autolock guard(lock);
    return sp<Heap>(ctc_hd::complete(pools, carrier.get(), image));
}
