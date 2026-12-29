// SPDX-License-Identifier: Apache-2.0
// Included in CanvasContext.cpp on ARM32 Android only.
namespace {

// A process has one HWUI RenderThread. The counter is only touched by that
// thread. A thread mismatch disarms this optional optimization for the process.
ctc_idle::IdleState sCtcIdle;
std::atomic<bool> sCtcWrongThread{false};

int64_t ctcIdleDelay() {
    static const int64_t delay = []() -> int64_t {
        const auto target = ctc_idle::delayNanos(getprogname());
        if (!target) return 0;
        if (android::base::GetProperty("ro.product.device", "") != "fortunaltectc" ||
            android::base::GetProperty("ro.product.model", "") != "SM-G5309W" ||
            !android::base::GetBoolProperty("ro.config.low_ram", false)) {
            return 0;
        }
        return target;
    }();
    return delay;
}

// HWUI owns this single, process-lifetime thread and its work queue.
// Only capture its reference, never the window or the CanvasContext.
void ctcWake(RenderThread& rt) {
    if (sCtcWrongThread.load(std::memory_order_relaxed) || !RenderThread::isCurrent()) return;
    const auto action = sCtcIdle.wake(WorkQueue::clock::now());
    if (action.kind == ctc_idle::Action::Post) {
        rt.queue().postAt(action.when, [&rt]() { ctcWake(rt); });
        return;
    }
    if (action.kind != ctc_idle::Action::Trim || !rt.getGrContext() ||
        Properties::getRenderPipelineType() != RenderPipelineType::SkiaGL ||
        !android::base::GetBoolProperty("debug.hwui.ctc_idle_trim", true)) return;
    // Same cleanup as Android's existing full graphics trim. Don't signal
    // low memory to Java apps, clear their state or touch their lifecycles.
    CanvasContext::trimMemory(rt, TRIM_MEMORY_COMPLETE);
    if (android::base::GetBoolProperty("debug.hwui.ctc_idle_trace", false)) {
        ALOGI("CTC idle graphics trim, context released=%d", rt.getGrContext() == nullptr);
    }
}

void ctcSurfaceChange(RenderThread& rt, bool before, bool after) {
    const int64_t delay = ctcIdleDelay();
    if (!delay || sCtcWrongThread.load(std::memory_order_relaxed)) return;
    if (!RenderThread::isCurrent()) {
        sCtcWrongThread.store(true, std::memory_order_relaxed);
        return;
    }
    const auto action = sCtcIdle.surface(before, after, WorkQueue::clock::now(), delay);
    if (action.kind == ctc_idle::Action::Post) {
        rt.queue().postAt(action.when, [&rt]() { ctcWake(rt); });
    }
}

}  // namespace
