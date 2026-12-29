// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <atomic>
#include <cstdint>
#include <limits>

// No Android dependencies. Slots live inside CameraHeapMemory and are guarded
// by CameraDevice::mMemoryMapLock. Never put a pointer value in the cookie.
namespace ctc_hd {

struct Frame {
    int fd;
    int offset;
    int size;
    int cookie;

    bool valid() const {
        // C4.4's pinned Samsung producer uses one whole ION allocation per
        // frame. Don't invent a packed size or strip the vendor's padding.
        return fd >= 0 && offset == 0 && size > 0 && size <= 32 * 1024 * 1024;
    }
};

struct Slot {
    bool local = false;
    bool video = false;
    int producer = 0;
    int carrier = 0;
    int length = 0;

    void stop() {
        video = false;
        producer = carrier = length = 0;
    }
};

inline int nextTicket(std::atomic<int>& sequence) {
    int n = sequence.load(std::memory_order_relaxed);
    while (n >= 0 && n < std::numeric_limits<int>::max()) {
        if (sequence.compare_exchange_weak(n, n + 1, std::memory_order_relaxed)) return n + 1;
    }
    return 0; // Never recycle the token for a late return.
}

// The shared callback memory and the actual ION image are two independent
// pools. CameraClient consumes the last available callback slot on return;
// that slot need not be the one originally used to send this ION image.
template<typename Heap, typename Map>
Heap* reserve(Map& heaps, Heap* source, const Frame& frame) {
    if (!source || !frame.valid() || frame.cookie <= 0 || !source->ctc.local ||
        source->ctc.producer) return nullptr;
    bool registered = false;
    Heap* target = nullptr;
    for (auto& it : heaps) {
        Heap* h = it.second;
        if (!h || !h->ctc.local) continue;
        if (h == source) registered = true;
        if (h->ctc.producer == frame.cookie || h->ctc.carrier == frame.cookie) return nullptr;
        if (h->ctc.video && !h->ctc.carrier) target = h;
    }
    if (!registered) return nullptr;
    if (!source->ctc.carrier) target = source;
    if (!target) return nullptr;
    source->ctc.video = true;
    source->ctc.producer = frame.cookie;
    source->ctc.length = frame.size;
    target->ctc.carrier = frame.cookie;
    return target;
}

template<typename Heap, typename Map>
Heap* complete(Map& heaps, Heap* carrier, const Frame& returned) {
    if (!carrier || !carrier->ctc.local || !carrier->ctc.carrier ||
        !returned.valid() || returned.cookie <= 0) return nullptr;
    Heap* source = nullptr;
    bool registered = false;
    for (auto& it : heaps) {
        Heap* h = it.second;
        if (!h || !h->ctc.local) continue;
        if (h == carrier) registered = true;
        if (h->ctc.producer == returned.cookie) {
            if (source || h->ctc.length != returned.size) return nullptr;
            source = h;
        }
    }
    if (!registered || !source) return nullptr;
    source->ctc.producer = 0;
    source->ctc.length = 0;
    carrier->ctc.carrier = 0;
    return source;
}

// Used only when submitting a callback fails. Do not unwind a newer use of
// either end if another Binder thread has already returned a different frame.
template<typename Heap>
bool cancel(Heap* source, Heap* carrier, int cookie) {
    if (!source || !carrier || cookie <= 0 || source->ctc.producer != cookie ||
        carrier->ctc.carrier != cookie) return false;
    source->ctc.producer = source->ctc.length = 0;
    carrier->ctc.carrier = 0;
    return true;
}

template<typename Handle>
bool parse(const Handle* h, Frame* frame, bool returned) {
    if (!h || !frame || h->version != static_cast<int>(sizeof(Handle)) ||
        h->numFds != 1 || h->numInts != (returned ? 4 : 2)) return false;
    if (returned && (h->data[3] != 0 || h->data[4] <= 0)) return false;
    *frame = {h->data[0], h->data[1], h->data[2], returned ? h->data[4] : 0};
    return frame->valid();
}

template<typename Handle>
void populate(Handle* h, const Frame& src, int transportFd) {
    h->data[0] = transportFd;
    h->data[1] = src.offset;
    h->data[2] = src.size;
    h->data[3] = 0; // QCOM usage flags, not an application ID.
    h->data[4] = src.cookie;
}
} // namespace ctc_hd
