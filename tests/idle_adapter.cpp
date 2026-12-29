// SPDX-License-Identifier: Apache-2.0
// Exercise the actual RenderThread adapter with a fake monotonic clock.
#include "../tools/next/ctc_memory12/IdleState.h"
#include <atomic>
#include <cassert>
#include <cstdlib>
#include <functional>
#include <string>

namespace android::base {
std::string device = "fortunaltectc", model = "SM-G5309W";
bool lowRam = true;
bool enabled = true;
std::string GetProperty(const std::string& name, const char*) {
    if (name == "ro.product.device") return device;
    assert(name == "ro.product.model");
    return model;
}
bool GetBoolProperty(const std::string& name, bool def) {
    if (name == "ro.config.low_ram") return lowRam;
    if (name == "debug.hwui.ctc_idle_trim") return enabled;
    assert(!def && name == "debug.hwui.ctc_idle_trace");
    return true;
}
}

const char* procName = "com.android.settings";
static int logCount = 0;
static int trims = 0;
constexpr int TRIM_MEMORY_COMPLETE = 80;
enum class RenderPipelineType { SkiaGL, SkiaVulkan };
struct Properties {
    inline static auto current = RenderPipelineType::SkiaGL;
    static auto getRenderPipelineType() { return current; }
};
struct WorkQueue {
    struct clock {
        inline static int64_t time = 0;
        static int64_t now() { return time; }
    };
    int64_t due = 0;
    std::function<void()> task;
    void postAt(int64_t when, std::function<void()> fn) {
        assert(!task && when > clock::time);
        task = fn;
        due = when;
    }
    void run() {
        assert(task);
        auto fn = task;
        task = nullptr;
        clock::time = due;
        fn();
    }
};
struct RenderThread {
    inline static bool current = true;
    WorkQueue work;
    bool context = true;
    WorkQueue& queue() { return work; }
    static bool isCurrent() { return current; }
    void* getGrContext() { return context ? this : nullptr; }
};
struct CanvasContext {
    static void trimMemory(RenderThread& rt, int level) {
        assert(level == 80 && rt.context && RenderThread::current);
        ++trims;
        rt.context = false;
    }
};
#define ALOGI(message, released) do { assert(released); ++logCount; } while (false)
#define getprogname() procName
#include "../tools/next/ctc_memory12/CtcIdle.inc"
#undef getprogname
#undef ALOGI

int main(int argc, char** argv) {
    assert(argc == 2);
    const std::string test = argv[1];
    RenderThread rt;
    WorkQueue& queue = rt.queue();
    if (test == "third-party") procName = "org.example.player";
    if (test == "camera") procName = "com.android.camera2";
    if (test == "systemui") procName = "com.android.systemui";
    if (test == "board") android::base::device = "fortuna";
    if (test == "model") android::base::model = "SM-G530F";
    if (test == "memory") android::base::lowRam = false;
    if (test == "wrong-thread") RenderThread::current = false;
    if (test == "home") procName = "com.android.launcher3";
    if (test == "input") procName = "org.fcitx.fcitx5.android";
    if (test == "search") procName = "com.android.settings.intelligence";

    ctcSurfaceChange(rt, false, true);
    ctcSurfaceChange(rt, false, true);
    ctcSurfaceChange(rt, true, false);
    assert(!queue.task);
    ctcSurfaceChange(rt, true, false);
    if (test == "third-party" || test == "camera" || test == "systemui" ||
        test == "board" || test == "model" || test == "memory" ||
        test == "wrong-thread") {
        assert(!queue.task && !trims);
        return 0;
    }
    assert(queue.task && queue.due == (test == "home" ? 60 : 20) * ctc_idle::kSecond);
    if (test == "late-thread") RenderThread::current = false;
    if (test == "resumed") ctcSurfaceChange(rt, false, true);
    if (test == "disabled") android::base::enabled = false;
    if (test == "vulkan") Properties::current = RenderPipelineType::SkiaVulkan;
    if (test == "gone") rt.context = false;
    if (test == "trimmed") sCtcIdle.cancel();
    if (test == "switch") {
        WorkQueue::clock::time += 9 * ctc_idle::kSecond;
        ctcSurfaceChange(rt, false, true);
        ctcSurfaceChange(rt, true, false);
        queue.run();
        assert(queue.task && queue.due == 29 * ctc_idle::kSecond && !trims);
    }
    queue.run();
    bool shouldTrim = test == "home" || test == "switch" || test == "input" ||
                      test == "search" || test == "settings";
    assert(trims == static_cast<int>(shouldTrim) && logCount == trims && !queue.task);
}
