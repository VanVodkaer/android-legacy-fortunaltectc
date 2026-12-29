// SPDX-License-Identifier: Apache-2.0
// Compile the production frame bridge with stand-ins only at the Android ABI.
#include <dirent.h>
#include <fcntl.h>
#include <unistd.h>
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <unordered_map>
#include <vector>
#include "../CtcFrame.h"
#include "../CtcModes.h"

static unsigned checks;
#define CHECK(c) do { ++checks; if (!(c)) { \
    std::fprintf(stderr, "line %d: %s\n", __LINE__, #c); std::abort(); \
} } while (0)
#define ALOGI(...) ((void)0)
#define ALOGE(...) ((void)0)

using nsecs_t = int64_t;
enum DataCallbackMsg { VIDEO = 32 };
struct camera_device_t { struct { struct Module {const char* name;} *module; } common; };
struct native_handle_t { int version, numFds, numInts; int data[0]; };
static bool failAllocation;
static int handles;
static native_handle_t* native_handle_create(int fds, int ints) {
    if (failAllocation) return nullptr;
    auto p = static_cast<native_handle_t*>(std::calloc(1, sizeof(native_handle_t) +
                                                      (fds + ints) * sizeof(int)));
    CHECK(p);
    p->version = sizeof(native_handle_t);
    p->numFds = fds;
    p->numInts = ints;
    ++handles;
    return p;
}
static void native_handle_delete(native_handle_t* p) { std::free(p); --handles; }
static void native_handle_close(native_handle_t* h) {
    CHECK(h->numFds == 1);
    CHECK(::close(h->data[0]) == 0);
}
static native_handle_t* transfer(native_handle_t* h) {
    auto result = native_handle_create(h->numFds, h->numInts);
    std::memcpy(result->data, h->data, (h->numFds + h->numInts) * sizeof(int));
    result->data[0] = fcntl(h->data[0], F_DUPFD_CLOEXEC, 0);
    CHECK(result->data[0] >= 0);
    return result;
}
struct VideoNativeHandleMetadata {int32_t eType; native_handle_t* pHandle;};
constexpr int kMetadataBufferTypeCameraSource = 0, kMetadataBufferTypeNativeHandleSource = 3;
template<class T> struct sp {
    T* p;
    sp(T* x = nullptr): p(x) {}
    T* operator->() const {return p;}
    T* get() const {return p;}
    bool operator==(std::nullptr_t) const {return !p;}
    bool operator!=(std::nullptr_t) const {return p;}
};
struct Mutex {
    bool held = false;
    struct Autolock {
        Mutex& ref;
        explicit Autolock(Mutex& m) : ref(m) {CHECK(!ref.held); ref.held = true;}
        ~Autolock() {CHECK(ref.held); ref.held = false;}
    };
};
#include "../CtcLegacy.h"

struct Heap {
    ctc_hd::Slot ctc;
    alignas(void*) uint8_t ctcPayload[2 * sizeof(void*)]{};
    VideoNativeHandleMetadata wire{};
    void* mHidlHeapMemData = &wire;
    struct {int mId;} handle{};
    native_handle_t* vendor = nullptr;
    void init(int id, int bytes) {
        handle.mId = id;
        ctc.local = true;
        vendor = native_handle_create(1, 2);
        vendor->data[0] = ::open("/dev/null", O_RDONLY | O_CLOEXEC);
        CHECK(vendor->data[0] >= 0);
        vendor->data[1] = 0;
        vendor->data[2] = bytes;
        set(0, vendor);
    }
    void set(int type, native_handle_t* ptr) {
        VideoNativeHandleMetadata legacy{type, ptr};
        std::memcpy(ctcPayload, &legacy, sizeof(legacy));
    }
    void verify() const {
        VideoNativeHandleMetadata legacy{};
        std::memcpy(&legacy, ctcPayload, sizeof(legacy));
        CHECK(legacy.eType == 0 && legacy.pHandle == vendor);
        CHECK(::fcntl(vendor->data[0], F_GETFD) != -1);
    }
    ~Heap() {
        if (vendor) {
            native_handle_close(vendor);
            native_handle_delete(vendor);
        }
    }
};
using Pool = std::unordered_map<int, Heap*>;
struct Callback {
    struct Result {bool ok; bool isOk() const {return ok;}};
    Pool& pools;
    Mutex& lock;
    Heap* image = nullptr;
    std::vector<Heap*> stack{};
    struct Message { Heap* source; native_handle_t* frame; };
    std::vector<Message> messages{};
    bool fail = false;
    Result handleCallbackTimestamp(DataCallbackMsg msg, native_handle_t* wire, int id,
                                   unsigned index, nsecs_t time) {
        CHECK(!lock.held && msg == VIDEO && index == 0 && time > 0);
        auto* carrier = pools.at(id);
        CHECK(carrier->wire.eType == 3 && !carrier->wire.pHandle);
        CHECK(wire->numFds == 1 && wire->numInts == 4);
        CHECK(wire->data[0] != image->vendor->data[0]);
        CHECK(::fcntl(wire->data[0], F_GETFD) & FD_CLOEXEC);
        CHECK(!wire->data[1] && wire->data[2] == image->vendor->data[2] && !wire->data[3]);
        CHECK(wire->data[4] == image->ctc.producer && wire->data[4] == carrier->ctc.carrier);
        if (fail) return {false};
        stack.push_back(carrier);
        messages.push_back({image, transfer(wire)});
        // The camera server can overwrite its own mapping. The HAL cannot use
        // the pointer after the callback. Poison the slot to catch such reads.
        carrier->wire.pHandle = reinterpret_cast<native_handle_t*>(uintptr_t(1));
        return {true};
    }
    bool send(Heap* h) {
        image = h;
        return ctcSubmit(pools, lock, sp<Heap>(h), this, VIDEO, 1000000);
    }
    void take(size_t i, bool stopped = false) {
        CHECK(!stack.empty() && i < messages.size());
        auto* carrier = stack.back();
        stack.pop_back();
        auto message = messages.at(i);
        auto* inbound = transfer(message.frame);
        native_handle_close(message.frame);
        native_handle_delete(message.frame);
        messages.erase(messages.begin() + i);
        const sp<Heap> got = ctcReturn(pools, lock, sp<Heap>(carrier), inbound);
        CHECK(got.get() == (stopped ? nullptr : message.source));
        CHECK(ctcReturn(pools, lock, sp<Heap>(carrier), inbound) == nullptr);
        CHECK(::fcntl(inbound->data[0], F_GETFD) >= 0);
        native_handle_close(inbound);
        native_handle_delete(inbound);
        message.source->verify();
    }
};
static int fdCount() {
    DIR* dir = opendir("/proc/self/fd");
    CHECK(dir);
    int count = 0;
    while (::readdir(dir)) ++count;
    closedir(dir);
    return count;
}

static void testDispatch() {
    Mutex lock;
    std::array<Heap, 8> buffers;
    Pool pool;
    for (unsigned i = 0; i < buffers.size(); ++i) {
        buffers[i].init(i, (i % 2) ? 1425408 : 3145728);
        pool[i] = &buffers[i];
    }
    Callback client{pool, lock};
    auto* first = pool.at(0);
    auto* h = first->vendor;
    int initial = fdCount();
    CHECK(!ctcSubmit(pool, lock, sp<Heap>(first), static_cast<Callback*>(nullptr), VIDEO, 9));
    first->set(3, h);
    CHECK(!client.send(first));
    first->set(0, nullptr);
    CHECK(!client.send(first));
    first->set(0, h);
    for (int* field : {&h->version, &h->numFds, &h->numInts,
                        &h->data[0], &h->data[1], &h->data[2]}) {
        int old = *field;
        *field = -1;
        CHECK(!client.send(first));
        *field = old;
    }
    int saved = h->data[0];
    h->data[0] = 2000000000;
    CHECK(!client.send(first));
    h->data[0] = saved;
    int bytes = h->data[2];
    for (int bad : {0, 33554433}) {
        h->data[2] = bad;
        CHECK(!client.send(first));
    }
    h->data[2] = bytes;
    failAllocation = true;
    CHECK(!client.send(first));
    failAllocation = false;
    client.fail = true;
    CHECK(!client.send(first) && !first->ctc.producer && !first->ctc.carrier);
    client.fail = false;
    pool.erase(0);
    CHECK(!client.send(first));
    pool[0] = first;
    CHECK(client.send(first));
    CHECK(client.send(first) && client.messages.size() == 1);
    auto* copy = client.messages.at(0).frame;
    for (int* field : {&copy->version, &copy->numFds, &copy->numInts,
                       &copy->data[0], &copy->data[1], &copy->data[2],
                       &copy->data[3], &copy->data[4]}) {
        int old = *field;
        *field = -1;
        CHECK(ctcReturn(pool, lock, sp<Heap>(first), copy) == nullptr);
        *field = old;
    }
    ++copy->data[2];
    CHECK(ctcReturn(pool, lock, sp<Heap>(first), copy) == nullptr);
    --copy->data[2];
    auto* late = transfer(copy);
    client.take(0);
    CHECK(client.send(first));
    CHECK(ctcReturn(pool, lock, sp<Heap>(first), late) == nullptr);
    native_handle_close(late);
    native_handle_delete(late);
    client.take(0);
    CHECK(fdCount() == initial);
    unsigned word = 12345;
    // The framework returns arbitrary images with LIFO shared memory slots.
    // Reuse an original immediately, while its previous slot is still held.
    for (unsigned round = 0; round != 96; ++round) {
        for (auto& frame : buffers) CHECK(client.send(&frame));
        for (unsigned n = 0; n != 120; ++n) {
            word = word * 1664525U + 1013904223U;
            size_t at = (word >> 16) % client.messages.size();
            auto* src = client.messages.at(at).source;
            client.take(at);
            if (n % 21 == 0) {
                client.fail = true;
                CHECK(!client.send(src));
                client.fail = false;
            }
            CHECK(client.send(src));
            CHECK(client.messages.size() == buffers.size());
        }
        if (round % 3 == 0) for (auto& frame : buffers) frame.ctc.stop();
        while (!client.messages.empty()) client.take(0, round % 3 == 0);
        for (const auto& frame : buffers) {
            CHECK(!frame.ctc.producer && !frame.ctc.carrier && frame.ctc.local);
            frame.verify();
        }
        CHECK(fdCount() == initial);
    }
    CHECK(!lock.held);
}
static void testPolicies() {
    using namespace ctc_hd;
    const char* low = "640x360,640x480,352x288,320x240,176x144";
    const char* all = "640x480,1280x720,1440x1080,1920x1080";
    CHECK(previewList(1, all, all, false) == low);
    CHECK(previewList(0, nullptr, all, false) == low);
    CHECK(previewList(0, all, nullptr, false) == low);
    CHECK(previewList(0, "11920x1080,1280x7200", all, false) == low);
    CHECK(previewList(0, all, "1280x720", false) == std::string("1280x720,") + low);
    CHECK(previewList(0, all, all, false) == std::string("1920x1080,1440x1080,1280x720,") + low);
    CHECK(previewList(0, "1280x720", all, true) == "1280x720,640x360,640x480,528x432,352x288,320x240,176x144");
    CHECK(!explicitVideoRate(1, "true", "1280x720", "30000,30000"));
    CHECK(!explicitVideoRate(0, nullptr, "1920x1080", "30000,30000"));
    CHECK(!explicitVideoRate(0, "true", "640x480", "30000,30000"));
    CHECK(!explicitVideoRate(0, "true", "1280x720", "60000,60000"));
    CHECK(explicitVideoRate(0, "true", "1920x1080", "30000,30000"));
    CHECK(explicitVideoRate(0, "true", "1280x720", "15000,15000"));
    std::atomic<int> last{2147483646};
    CHECK(nextTicket(last) == 2147483647 && nextTicket(last) == 0);
    camera_device_t camera{};
    CHECK(!ctcCamera(nullptr) && !ctcCamera(&camera));
    decltype(camera.common)::Module info{"Other"};
    camera.common.module = &info;
    CHECK(!ctcCamera(&camera));
    info.name = "Samsung MSM8916 Camera Wrapper";
    CHECK(ctcCamera(&camera) == (sizeof(void*) == 4));
}
int main() {
    int before = fdCount();
    testPolicies();
    testDispatch();
    CHECK(!handles && fdCount() == before);
    std::printf("PASS checks=%u ptr=%zu metadata=%zu fd_delta=0 handles=0\n",
                checks, sizeof(void*), sizeof(VideoNativeHandleMetadata));
}
