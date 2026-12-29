// SPDX-License-Identifier: Apache-2.0
// Compile the production state machine on a host without a phone.
#include "../tools/next/ctc_memory12/IdleState.h"

#include <array>
#include <cassert>
#include <cstdio>
#include <cstdlib>

using namespace ctc_idle;

static void checkTargets() {
    assert(delayNanos(nullptr) == 0);
    for (const char* p : {"com.android.settings", "com.android.settings.intelligence",
                          "org.fcitx.fcitx5.android"}) {
        assert(delayNanos(p) == 20 * kSecond);
    }
    assert(delayNanos("com.android.launcher3") == 60 * kSecond);
    for (const char* p : {"", "com.android.settings:remote", "com.android.settings.faked",
                          "org.fcitx.fcitx5.android:plugin", "com.android.launcher3:quickstep",
                          "com.android.systemui", "android", "system_server", "surfaceflinger",
                          "com.android.camera2", "cameraserver", "media.codec", "mediaserver",
                          "com.topjohnwu.magisk", "org.example.player", "org.example.player:service"}) {
        assert(delayNanos(p) == 0);
    }
}

static void checkEdges() {
    constexpr int64_t d = 20 * kSecond;
    constexpr auto max = std::numeric_limits<int64_t>::max();
    IdleState state;
    assert(state.surface(false, false, 0, d).kind == Action::Nothing);
    assert(state.wake(0).kind == Action::Nothing);
    assert(state.surface(false, true, 1, d).kind == Action::Nothing);
    assert(state.surface(true, true, 2, d).kind == Action::Nothing);
    const auto start = state.surface(true, false, 100, d);
    assert(start.kind == Action::Post && start.when == 100 + d);
    const auto early = state.wake(99 + d);
    assert(early.kind == Action::Post && early.when == start.when);
    assert(state.wake(100 + d).kind == Action::Trim);
    assert(state.wake(101 + d).kind == Action::Nothing);
    for (int i = 0; i < 4; ++i) {
        IdleState invalid;
        if (i == 0) invalid.surface(true, false, 1, d);
        else {
            invalid.surface(false, true, 0, d);
            auto bad = invalid.surface(true, false, i == 1 ? max : i == 2 ? -1 : 0, i == 3 ? 0 : d);
            assert(bad.kind == Action::Nothing);
        }
        assert(invalid.surface(false, true, 1, d).kind == Action::Nothing);
        assert(invalid.surface(true, false, 2, d).kind == Action::Nothing);
        assert(invalid.wake(max).kind == Action::Nothing);
    }
    IdleState switcher;
    for (int i = 0; i < 10000; ++i) {
        assert(switcher.surface(false, true, i * 2, d).kind == Action::Nothing);
        assert(switcher.surface(true, false, i * 2 + 1, d).kind ==
               (i ? Action::Nothing : Action::Post));
    }
    auto last = switcher.wake(d + 1);
    assert(last.kind == Action::Post && last.when == d + 19999);
    switcher.cancel();
    assert(switcher.wake(last.when).kind == Action::Nothing);
}

// Reference model stores four independent surface flags. The production code
// must reproduce it with only a counter, a deadline and a single queued task.
struct Model {
    IdleState prod;
    std::array<bool, 4> live{};
    int64_t pending = 0, due = 0, now = 0;
    int trimmed = 0;
    static constexpr int64_t delay = 7;
    bool visible() const { return live[0] || live[1] || live[2] || live[3]; }
    void advance(int64_t delta) {
        now += delta;
        if (pending && now >= pending) {
            pending = 0;
            auto action = prod.wake(now);
            if (!due) assert(action.kind == Action::Nothing);
            else if (due > now) {
                assert(action.kind == Action::Post && action.when == due);
                pending = action.when;
            } else {
                assert(action.kind == Action::Trim && !visible());
                ++trimmed;
                due = 0;
            }
        }
    }
    void surface(int n, bool attached) {
        bool old = live[n];
        live[n] = attached;
        if (attached) due = 0;
        else if (old && !visible()) due = now + delay;
        auto a = prod.surface(old, attached, now, delay);
        if (!pending && due) {
            assert(a.kind == Action::Post && a.when == due);
            pending = a.when;
        } else assert(a.kind == Action::Nothing);
    }
    void systemTrim() { prod.cancel(); due = 0; }
};

int main() {
    checkTargets();
    checkEdges();
    int count = 0;
    uint32_t rng = 1;
    for (int n = 0; n < 2048; ++n) {
        Model m;
        for (int step = 0; step < 512; ++step) {
            rng = rng * 1664525u + 1013904223u;
            m.advance((rng >> 28) % 5);
            if ((rng >> 24) % 19 == 0) m.systemTrim();
            else m.surface((rng >> 16) & 3, ((rng >> 18) & 1) != 0);
        }
        for (int j = 0; j < 4; ++j) m.surface(j, false);
        m.advance(3 * Model::delay);
        assert(!m.pending && !m.due);
        count += m.trimmed;
    }
    assert(count > 0);
    std::printf("PASS 1048576 events, four windows, %d valid idle trims\n", count);
}
