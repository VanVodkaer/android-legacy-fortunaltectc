// SPDX-License-Identifier: Apache-2.0
// Pure state transitions, called only on the process's HWUI RenderThread.
#pragma once

#include <cstdint>
#include <cstring>
#include <limits>

namespace ctc_idle {
constexpr int64_t kSecond = 1000000000LL;

// Never use a prefix. In particular, don't trim auxiliary/isolated processes
// of these apps, camera services, notification UI or third-party recorders.
inline int64_t delayNanos(const char* name) {
    if (name == nullptr) return 0;
    if (std::strcmp(name, "com.android.settings") == 0 ||
        std::strcmp(name, "com.android.settings.intelligence") == 0 ||
        std::strcmp(name, "org.fcitx.fcitx5.android") == 0) {
        return 20 * kSecond;
    }
    if (std::strcmp(name, "com.android.launcher3") == 0) return 60 * kSecond;
    return 0;
}

struct Action {
    enum Kind { Nothing, Post, Trim };
    Kind kind = Nothing;
    int64_t when = 0;
};

// All CanvasContexts on a RenderThread share a GrDirectContext. Count only
// transitions between zero and one native surface per CanvasContext. Treat
// a window replacement as a single live surface. Never retain app pointers.
class IdleState {
public:
    Action surface(bool had, bool has, int64_t now, int64_t delay) {
        if (!mValid || had == has) return {};
        if (has) {
            mDeadline = 0;
            if (mLive == std::numeric_limits<uint32_t>::max()) return disable();
            ++mLive;
            return {};
        }
        if (mLive == 0) return disable();
        if (--mLive != 0) return {};
        if (delay <= 0 || now < 0 || now > std::numeric_limits<int64_t>::max() - delay) {
            return disable();
        }
        mDeadline = now + delay;
        // Reuse any earlier wakeup. A rapid switch can't grow the queue.
        if (mPosted) return {};
        mPosted = true;
        return {Action::Post, mDeadline};
    }

    Action wake(int64_t now) {
        if (!mPosted) return {};
        mPosted = false;
        if (!mValid || mLive != 0 || mDeadline == 0 || now < 0) return {};
        if (now < mDeadline) {
            mPosted = true;
            return {Action::Post, mDeadline};
        }
        mDeadline = 0;
        return {Action::Trim, 0};
    }

    // Also used when Android already performed a full trim before our timer.
    void cancel() { mDeadline = 0; }

private:
    Action disable() {
        mValid = false;
        cancel();
        return {};
    }
    int64_t mDeadline = 0;
    uint32_t mLive = 0;
    bool mPosted = false;
    bool mValid = true;
};
}  // namespace ctc_idle
