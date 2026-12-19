// Explicit x86-64 Linux Vulkan layer for the P22 trial only.
#include <vulkan/vk_layer.h>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <unordered_map>
#include <unistd.h>
#include <time.h>
#ifdef TCM_P23
#include <fcntl.h>
#include <type_traits>
#include <algorithm>
#endif

namespace {
struct Instance {
    VkInstance handle;
    PFN_vkGetInstanceProcAddr get;
};
struct Device {
    PFN_vkGetDeviceProcAddr get;
    PFN_vkBeginCommandBuffer begin;
    PFN_vkEndCommandBuffer end;
    PFN_vkQueueSubmit submit;
    PFN_vkQueueSubmit2 submit2, khr;
    bool trace;
};

std::mutex lock;
std::unordered_map<void*, Instance> instances;
std::unordered_map<void*, Device> devices;

// Dispatchable children share the parent's loader dispatch table.
void *key(void *handle) { return *static_cast<void **>(handle); }

template<class T>
T lookup(const std::unordered_map<void*, T>& table, void *handle) {
    std::lock_guard<std::mutex> guard(lock);
    return table.at(key(handle));
}

uint64_t now() {
    timespec ts;
    if (clock_gettime(CLOCK_BOOTTIME, &ts)) return 0;
    return uint64_t(ts.tv_sec) * 1000000000 + ts.tv_nsec;
}

FILE *output(const char *prefix = "p22") {
    char name[128], comm[16] = {};
    FILE *f = fopen("/proc/self/comm", "r");
    if (!f) return nullptr;
    bool game = fgets(comm, sizeof comm, f) && !strncasecmp(comm, "thecrewmotorf", 13);
    fclose(f);
    if (!game) return nullptr;
    snprintf(name, sizeof name, "/home/steamos/mf32/%s-%d-%lu.bin", prefix, getpid(), now());
    f = fopen(name, "wex");
    return f;
}

#ifdef TCM_P23
#include "p23.h"
#endif

struct Trace {
#ifdef TCM_P23
    Links links;
#endif
    FILE *file = output();
    char buffer[65536];
    uint32_t count = 0;
    Trace() { if (file) setvbuf(file, buffer, _IOFBF, sizeof buffer); }
    ~Trace() { if (file) fclose(file); }

    template<class... Args>
    void record(uint64_t start, uint64_t elapsed, char kind, VkResult result, Args... args) {
        struct Event {
            uint64_t start;
            uint32_t ns;
            char kind;
            uint8_t error;
            uint16_t sequence;
        };
        static_assert(sizeof(Event) == 16);
        flockfile(file);
#ifdef TCM_P23
        if (result == VK_SUCCESS) links.record(start, elapsed, kind, args...);
        if (kind != 'B' && kind != 'E' && kind != 'S') {
            funlockfile(file);
            return;
        }
#endif
        if (count < 8 * 1024 * 1024 && !ferror(file)) {
            Event event{start, uint32_t(elapsed), kind,
                        uint8_t(result != VK_SUCCESS || elapsed > UINT32_MAX), uint16_t(count++)};
            fwrite_unlocked(&event, sizeof event, 1, file);
        }
        funlockfile(file);
    }
};

Trace& trace() {
    static Trace t;
    return t;
}

template<class F, class... Args>
VkResult timed(bool enabled, char kind, F fn, Args... args) {
    if (!enabled) return fn(args...);
    auto& t = trace();
    if (!t.file) return fn(args...);
    uint64_t start = now();
    VkResult result = fn(args...);
    t.record(start, now() - start, kind, result, args...);
    return result;
}

VkResult begin(VkCommandBuffer c, const VkCommandBufferBeginInfo *info) {
    auto d = lookup(devices, c);
    return timed(d.trace, 'B', d.begin, c, info);
}
VkResult end(VkCommandBuffer c) {
    auto d = lookup(devices, c);
    return timed(d.trace, 'E', d.end, c);
}
VkResult submit(VkQueue q, uint32_t n, const VkSubmitInfo *info, VkFence fence) {
    auto d = lookup(devices, q);
    return timed(d.trace, 'S', d.submit, q, n, info, fence);
}
template<bool khr>
VkResult submit2(VkQueue q, uint32_t n, const VkSubmitInfo2 *info, VkFence fence) {
    auto d = lookup(devices, q);
    return timed(d.trace, 'S', khr ? d.khr : d.submit2, q, n, info, fence);
}

#ifdef TCM_P23
template<class F, class... Args>
VkResult waitFor(const char *name, char kind, VkDevice h, Args... args) {
    auto d = lookup(devices, h);
    return timed(d.trace, kind, (F)d.get(h, name), h, args...);
}
VkResult fences(VkDevice h, uint32_t n, const VkFence *f, VkBool32 all, uint64_t ns) {
    return waitFor<PFN_vkWaitForFences>("vkWaitForFences", 'F', h, n, f, all, ns);
}
template<bool khr>
VkResult sem(VkDevice h, const VkSemaphoreWaitInfo *i, uint64_t ns) {
    return waitFor<PFN_vkWaitSemaphores>(khr ? "vkWaitSemaphoresKHR" : "vkWaitSemaphores", 'W', h, i, ns);
}
VkResult acquire(VkDevice h, VkSwapchainKHR s, uint64_t ns, VkSemaphore a, VkFence f, uint32_t *p) {
    return waitFor<PFN_vkAcquireNextImageKHR>("vkAcquireNextImageKHR", 'A', h, s, ns, a, f, p);
}
#endif

template<class T>
T *chain(const void *next, VkStructureType type) {
    while (next) {
        auto link = (T *)next;
        if (link->sType == type && link->function == VK_LAYER_LINK_INFO) return link;
        next = link->pNext;
    }
    return nullptr;
}

VkResult createInstance(const VkInstanceCreateInfo *info, const VkAllocationCallbacks *a, VkInstance *out) {
    auto link = chain<VkLayerInstanceCreateInfo>(info->pNext, VK_STRUCTURE_TYPE_LOADER_INSTANCE_CREATE_INFO);
    if (!link || !link->u.pLayerInfo) return VK_ERROR_INITIALIZATION_FAILED;
    auto get = link->u.pLayerInfo->pfnNextGetInstanceProcAddr;
    link->u.pLayerInfo = link->u.pLayerInfo->pNext;
    auto create = (PFN_vkCreateInstance)get(nullptr, "vkCreateInstance");
    if (!create) return VK_ERROR_INITIALIZATION_FAILED;
    VkResult r = create(info, a, out);
    if (r == VK_SUCCESS) {
        std::lock_guard<std::mutex> guard(lock);
        instances[key(*out)] = {*out, get};
    }
    return r;
}

VkResult createDevice(VkPhysicalDevice p, const VkDeviceCreateInfo *info,
                      const VkAllocationCallbacks *a, VkDevice *out) {
    auto link = chain<VkLayerDeviceCreateInfo>(info->pNext, VK_STRUCTURE_TYPE_LOADER_DEVICE_CREATE_INFO);
    if (!link || !link->u.pLayerInfo) return VK_ERROR_INITIALIZATION_FAILED;
    auto i = lookup(instances, p);
    auto get = link->u.pLayerInfo->pfnNextGetDeviceProcAddr;
    auto create = (PFN_vkCreateDevice)link->u.pLayerInfo->pfnNextGetInstanceProcAddr(i.handle, "vkCreateDevice");
    if (!create) return VK_ERROR_INITIALIZATION_FAILED;
    link->u.pLayerInfo = link->u.pLayerInfo->pNext;
    VkResult r = create(p, info, a, out);
    if (r == VK_SUCCESS) {
        auto props = (PFN_vkGetPhysicalDeviceProperties2)i.get(i.handle, "vkGetPhysicalDeviceProperties2");
        VkPhysicalDeviceDriverProperties driver{};
        driver.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES;
        VkPhysicalDeviceProperties2 properties{};
        properties.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2;
        properties.pNext = &driver;
        if (props) props(p, &properties);
        Device d{get, (PFN_vkBeginCommandBuffer)get(*out, "vkBeginCommandBuffer"),
                 (PFN_vkEndCommandBuffer)get(*out, "vkEndCommandBuffer"),
                 (PFN_vkQueueSubmit)get(*out, "vkQueueSubmit"),
                 (PFN_vkQueueSubmit2)get(*out, "vkQueueSubmit2"),
                 (PFN_vkQueueSubmit2)get(*out, "vkQueueSubmit2KHR"),
                 driver.driverID == VK_DRIVER_ID_MESA_VENUS};
        std::lock_guard<std::mutex> guard(lock);
        devices[key(*out)] = d;
    }
    return r;
}

void destroyInstance(VkInstance h, const VkAllocationCallbacks *a) {
    auto i = lookup(instances, h);
    auto destroy = (PFN_vkDestroyInstance)i.get(h, "vkDestroyInstance");
    { std::lock_guard<std::mutex> guard(lock); instances.erase(key(h)); }
    destroy(h, a);
}
void destroyDevice(VkDevice h, const VkAllocationCallbacks *a) {
    auto d = lookup(devices, h);
    auto destroy = (PFN_vkDestroyDevice)d.get(h, "vkDestroyDevice");
    { std::lock_guard<std::mutex> guard(lock); devices.erase(key(h)); }
    destroy(h, a);
}

PFN_vkVoidFunction intercept(const char *name, PFN_vkVoidFunction next) {
    if (!next) return nullptr;
    if (!strcmp(name, "vkBeginCommandBuffer")) return (PFN_vkVoidFunction)begin;
    if (!strcmp(name, "vkEndCommandBuffer")) return (PFN_vkVoidFunction)end;
    if (!strcmp(name, "vkQueueSubmit")) return (PFN_vkVoidFunction)submit;
    if (!strcmp(name, "vkQueueSubmit2")) return (PFN_vkVoidFunction)submit2<false>;
    if (!strcmp(name, "vkQueueSubmit2KHR")) return (PFN_vkVoidFunction)submit2<true>;
#ifdef TCM_P23
    if (!strcmp(name, "vkWaitForFences")) return (PFN_vkVoidFunction)fences;
    if (!strcmp(name, "vkWaitSemaphores")) return (PFN_vkVoidFunction)sem<false>;
    if (!strcmp(name, "vkWaitSemaphoresKHR")) return (PFN_vkVoidFunction)sem<true>;
    if (!strcmp(name, "vkAcquireNextImageKHR")) return (PFN_vkVoidFunction)acquire;
#endif
    if (!strcmp(name, "vkDestroyDevice")) return (PFN_vkVoidFunction)destroyDevice;
    return next;
}
} // namespace

extern "C" PFN_vkVoidFunction vkGetDeviceProcAddr(VkDevice h, const char *name) {
    if (!strcmp(name, "vkGetDeviceProcAddr")) return (PFN_vkVoidFunction)vkGetDeviceProcAddr;
    return h ? intercept(name, lookup(devices, h).get(h, name)) : nullptr;
}

extern "C" PFN_vkVoidFunction vkGetInstanceProcAddr(VkInstance h, const char *name) {
    if (!strcmp(name, "vkGetInstanceProcAddr")) return (PFN_vkVoidFunction)vkGetInstanceProcAddr;
    if (!strcmp(name, "vkGetDeviceProcAddr")) return (PFN_vkVoidFunction)vkGetDeviceProcAddr;
    if (!strcmp(name, "vkCreateInstance")) return (PFN_vkVoidFunction)createInstance;
    if (!h) return nullptr;
    if (!strcmp(name, "vkCreateDevice")) return (PFN_vkVoidFunction)createDevice;
    if (!strcmp(name, "vkDestroyInstance")) return (PFN_vkVoidFunction)destroyInstance;
    return intercept(name, lookup(instances, h).get(h, name));
}
