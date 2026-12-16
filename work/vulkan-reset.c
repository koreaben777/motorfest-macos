// 같은 명령을 macOS 드라이버, SteamOS의 Venus, Windows용 Wine Vulkan에서 비교한다.
#define VK_NO_PROTOTYPES
#include <vulkan_core.h>
#if defined(FX_TRIAL_DRIVER) && defined(FX_VENUS_BIND)
#include <mvk_private_api.h>
#endif
#ifdef _WIN32
#include <windows.h>
#else
#include <dlfcn.h>
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define FX "/Applications/FX Steam Launcher.app/Contents/Frameworks/"
#define REQUIRE(cond) do { if (!(cond)) { fprintf(stderr, "failed: %s\n", #cond); return 1; } } while (0)
#define LOAD(fn) PFN_##fn fn = (PFN_##fn)lookup(instance, #fn); REQUIRE(fn)
#define CHECK(call) do { VkResult r = (call); if (r != VK_SUCCESS) { \
    fprintf(stderr, "%s: VkResult %d\n", #call, r); return 1; } } while (0)

#ifdef FX_SETS
#include "mvk/dispatch.h"
#endif

#if defined(FX_TRIAL_DRIVER) && defined(FX_SETS)
static int check_cache_export(PFN_vkGetInstanceProcAddr lookup, VkInstance instance, VkDevice device,
                              VkPipelineCache source, size_t *exported_size) {
    LOAD(vkCreatePipelineCache);
    LOAD(vkGetPipelineCacheData);
    LOAD(vkDestroyPipelineCache);
    size_t size = 0;
    CHECK(vkGetPipelineCacheData(device, source, &size, NULL));
    REQUIRE(size >= sizeof(VkPipelineCacheHeaderVersionOne));
    unsigned char *original = malloc(size), *restored = malloc(size);
    REQUIRE(original && restored);
    size_t written = size;
    CHECK(vkGetPipelineCacheData(device, source, &written, original));
    REQUIRE(written == size);

    const VkPipelineCacheCreateInfo info = {.sType = VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO,
        .initialDataSize = size, .pInitialData = original};
    VkPipelineCache cache;
    CHECK(vkCreatePipelineCache(device, &info, NULL, &cache));
    // 방금 저장한 캐시의 크기를 아는 호출자는 크기 조회 없이 바로 읽을 수 있다.
    CHECK(vkGetPipelineCacheData(device, cache, &written, restored));
    REQUIRE(written == size && memcmp(original, restored, size) == 0);
    unsigned char small = 0xa5;
    written = sizeof(small);
    REQUIRE(vkGetPipelineCacheData(device, cache, &written, &small) == VK_INCOMPLETE);
    REQUIRE(written == 0 && small == 0xa5);
    vkDestroyPipelineCache(device, cache, NULL);
    free(restored);
    free(original);
    *exported_size = size;
    return 0;
}
#endif

int main(int argc, char **argv) {
    (void)argv;
#ifdef __APPLE__
    REQUIRE(argc == 2);
    const char *name = argv[1];
    const char *lib;
    if (!strcmp(argv[1], "kosmickrisp")) lib = FX "libvulkan_kosmickrisp.dylib";
    else if (!strcmp(argv[1], "moltenvk")) lib = FX "libMoltenVK.dylib";
#ifdef FX_TRIAL_DRIVER
    else if (!strcmp(argv[1], "trial")) lib = FX_TRIAL_DRIVER;
#endif
    else return 2;

    void *driver = dlopen(lib, RTLD_NOW | RTLD_LOCAL);
    if (!driver) { fprintf(stderr, "%s\n", dlerror()); return 1; }
    PFN_vkGetInstanceProcAddr lookup = (PFN_vkGetInstanceProcAddr)dlsym(driver, "vk_icdGetInstanceProcAddr");
#elif defined(_WIN32)
    REQUIRE(argc == 1);
    const char *name = "windows";
    // Proton의 상위 프로세스가 표준 출력을 전달하지 않는 경우에도 검사 결과를 남긴다.
    wchar_t output[MAX_PATH];
    DWORD length = GetModuleFileNameW(NULL, output, MAX_PATH);
    REQUIRE(length && length + 4 < MAX_PATH);
    wcscpy(output + length, L".out");
    REQUIRE(_wfreopen(output, L"wb", stdout));
    HMODULE driver = LoadLibraryExW(L"vulkan-1.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
    REQUIRE(driver);
    FARPROC entry = GetProcAddress(driver, "vkGetInstanceProcAddr");
    PFN_vkGetInstanceProcAddr lookup;
    _Static_assert(sizeof(entry) == sizeof(lookup), "Vulkan function pointer size");
    memcpy(&lookup, &entry, sizeof(lookup));
#else
    REQUIRE(argc == 1);
    const char *name = "linux";
    void *driver = dlopen("libvulkan.so.1", RTLD_NOW | RTLD_LOCAL);
    if (!driver) { fprintf(stderr, "%s\n", dlerror()); return 1; }
    PFN_vkGetInstanceProcAddr lookup = (PFN_vkGetInstanceProcAddr)dlsym(driver, "vkGetInstanceProcAddr");
#endif
    setvbuf(stdout, NULL, _IONBF, 0);
    REQUIRE(lookup);
    VkInstance instance = VK_NULL_HANDLE;
    LOAD(vkCreateInstance);
    const VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .apiVersion = VK_API_VERSION_1_1};
    const VkInstanceCreateInfo ci = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app};
    CHECK(vkCreateInstance(&ci, NULL, &instance));
    LOAD(vkDestroyInstance);
    LOAD(vkEnumeratePhysicalDevices);
    LOAD(vkGetPhysicalDeviceProperties);
    LOAD(vkGetPhysicalDeviceMemoryProperties);
    LOAD(vkGetPhysicalDeviceQueueFamilyProperties);
    LOAD(vkCreateDevice);
    LOAD(vkDestroyDevice);
    LOAD(vkCreateCommandPool);
    LOAD(vkDestroyCommandPool);
    LOAD(vkAllocateCommandBuffers);
    LOAD(vkBeginCommandBuffer);
    LOAD(vkEndCommandBuffer);
    LOAD(vkResetCommandPool);
    LOAD(vkCreateBuffer);
    LOAD(vkGetBufferMemoryRequirements);
    LOAD(vkAllocateMemory);
    LOAD(vkBindBufferMemory);
    LOAD(vkGetDeviceQueue);
    LOAD(vkMapMemory);
    LOAD(vkCmdFillBuffer);
    LOAD(vkCmdPipelineBarrier);
    LOAD(vkQueueSubmit);
    LOAD(vkQueueWaitIdle);
    LOAD(vkUnmapMemory);
    LOAD(vkDestroyBuffer);
    LOAD(vkFreeMemory);

    VkPhysicalDevice gpus[8];
    uint32_t count = 8;
    CHECK(vkEnumeratePhysicalDevices(instance, &count, gpus));
    REQUIRE(count > 0);
    VkPhysicalDeviceProperties props;
    vkGetPhysicalDeviceProperties(gpus[0], &props);
    printf("%s: GPU %.128s, maxBoundDescriptorSets=%u\n", name, props.deviceName,
           props.limits.maxBoundDescriptorSets);
    REQUIRE(props.deviceType != VK_PHYSICAL_DEVICE_TYPE_CPU);
    VkQueueFamilyProperties families[32];
    count = 32;
    vkGetPhysicalDeviceQueueFamilyProperties(gpus[0], &count, families);
    uint32_t family = 0;
    const VkQueueFlags needed = VK_QUEUE_GRAPHICS_BIT | VK_QUEUE_COMPUTE_BIT;
    while (family < count && (families[family].queueFlags & needed) != needed) ++family;
    REQUIRE(family < count);
    const float priority = 1.0f;
    const VkDeviceQueueCreateInfo qi = {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex = family, .queueCount = 1, .pQueuePriorities = &priority};
    const VkDeviceCreateInfo di = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
        .queueCreateInfoCount = 1, .pQueueCreateInfos = &qi};
    VkDevice device;
    CHECK(vkCreateDevice(gpus[0], &di, NULL, &device));
#if defined(FX_TRIAL_DRIVER) && defined(FX_VENUS_BIND)
    if (!strcmp(name, "trial")) {
        LOAD(vkGetMoltenVKConfigurationMVK);
        MVKConfiguration config;
        size_t size = sizeof(config);
        CHECK(vkGetMoltenVKConfigurationMVK(instance, &config, &size));
        const char *sync = getenv("MVK_CONFIG_SYNCHRONOUS_QUEUE_SUBMITS");
        REQUIRE(!sync || config.synchronousQueueSubmits == (VkBool32)atoi(sync));
        printf("trial: synchronousQueueSubmits=%u\n", config.synchronousQueueSubmits);
    }
#endif
#ifdef FX_IMAGE_PROBE
    LOAD(vkCreateImage);
    LOAD(vkGetImageMemoryRequirements);
    LOAD(vkBindImageMemory);
    LOAD(vkCreateImageView);
    LOAD(vkDestroyImageView);
    LOAD(vkDestroyImage);
    for (int i=0; i<8; ++i) {
        VkImage image;
        VkImageView views[2];
        VkDeviceMemory storage;
        VkImageCreateInfo info = {.sType=VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,
            .imageType=VK_IMAGE_TYPE_2D, .format=VK_FORMAT_R8G8B8A8_UNORM,
            .extent={128,128,1}, .mipLevels=1, .arrayLayers=1, .samples=VK_SAMPLE_COUNT_1_BIT,
            .tiling=VK_IMAGE_TILING_OPTIMAL, .usage=VK_IMAGE_USAGE_SAMPLED_BIT,
            .sharingMode=VK_SHARING_MODE_EXCLUSIVE, .initialLayout=VK_IMAGE_LAYOUT_UNDEFINED};
        CHECK(vkCreateImage(device, &info, NULL, &image));
        VkMemoryRequirements requirements;
        vkGetImageMemoryRequirements(device, image, &requirements);
        REQUIRE(requirements.memoryTypeBits);
        VkMemoryAllocateInfo alloc = {.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
            .allocationSize=requirements.size, .memoryTypeIndex=(uint32_t)__builtin_ctz(requirements.memoryTypeBits)};
        CHECK(vkAllocateMemory(device, &alloc, NULL, &storage));
        CHECK(vkBindImageMemory(device, image, storage, 0));
        VkImageViewCreateInfo vi = {.sType=VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO,
            .image=image, .viewType=VK_IMAGE_VIEW_TYPE_2D, .format=info.format,
            .subresourceRange={VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}};
        CHECK(vkCreateImageView(device, &vi, NULL, &views[0]));
        CHECK(vkCreateImageView(device, &vi, NULL, &views[1]));
        vkDestroyImageView(device, views[1], NULL);
        vkDestroyImageView(device, views[0], NULL);
        vkDestroyImage(device, image, NULL);
        vkFreeMemory(device, storage, NULL);
    }
    puts("D31-IMAGE-OK");
#else
    VkQueue queue;
    vkGetDeviceQueue(device, family, 0, &queue);

    VkBuffer buffer;
    const VkBufferCreateInfo bc = {.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .size = 4096, .usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT | VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,
        .sharingMode = VK_SHARING_MODE_EXCLUSIVE};
    CHECK(vkCreateBuffer(device, &bc, NULL, &buffer));
    VkMemoryRequirements req;
    vkGetBufferMemoryRequirements(device, buffer, &req);
    VkPhysicalDeviceMemoryProperties mem;
    vkGetPhysicalDeviceMemoryProperties(gpus[0], &mem);
    const VkMemoryPropertyFlags flags = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    uint32_t type = 0;
    for (; type < mem.memoryTypeCount; ++type)
        if ((req.memoryTypeBits & (1u << type)) && (mem.memoryTypes[type].propertyFlags & flags) == flags) break;
    REQUIRE(type < mem.memoryTypeCount);
    const VkMemoryAllocateInfo alloc = {.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .allocationSize = req.size, .memoryTypeIndex = type};
    VkDeviceMemory memory;
    CHECK(vkAllocateMemory(device, &alloc, NULL, &memory));
    CHECK(vkBindBufferMemory(device, buffer, memory, 0));
    void *mapping;
    CHECK(vkMapMemory(device, memory, 0, bc.size, 0, &mapping));
    const volatile uint32_t *words = mapping;

    const VkCommandPoolCreateInfo pi = {.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
        .queueFamilyIndex = family};
    VkCommandPool pool;
    CHECK(vkCreateCommandPool(device, &pi, NULL, &pool));
    const VkCommandBufferAllocateInfo ai = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool = pool, .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1};
    VkCommandBuffer cmd;
    CHECK(vkAllocateCommandBuffers(device, &ai, &cmd));
    const VkCommandBufferBeginInfo bi = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    const VkMemoryBarrier barrier = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER,
        .srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT, .dstAccessMask = VK_ACCESS_HOST_READ_BIT};
    const VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO,
        .commandBufferCount = 1, .pCommandBuffers = &cmd};
    // 먼저 제출하지 않은 버퍼의 초기화를 검사해 기존 검사 조건을 보존한다.
    for (int n = 0; n < 64; ++n) {
        CHECK(vkBeginCommandBuffer(cmd, &bi));
        CHECK(vkEndCommandBuffer(cmd));
        CHECK(vkResetCommandPool(device, pool, n % 2 ? VK_COMMAND_POOL_RESET_RELEASE_RESOURCES_BIT : 0));
    }
    printf("%s: 64 empty resets OK\n", name);
    for (int n = 0; n < 64; ++n) {
        const uint32_t expected = 0x513a0000u + n;
        CHECK(vkBeginCommandBuffer(cmd, &bi));
        vkCmdFillBuffer(cmd, buffer, 0, bc.size, expected);
        vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_HOST_BIT,
                             0, 1, &barrier, 0, NULL, 0, NULL);
        CHECK(vkEndCommandBuffer(cmd));
        CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
        CHECK(vkQueueWaitIdle(queue));
        for (size_t j = 0; j < bc.size / sizeof(*words); ++j) REQUIRE(words[j] == expected);
        CHECK(vkResetCommandPool(device, pool, n % 2 ? VK_COMMAND_POOL_RESET_RELEASE_RESOURCES_BIT : 0));
    }
    printf("%s: 64 checked fills and resets OK\n", name);
#if defined(FX_TRIAL_DRIVER) && defined(FX_VENUS_BIND)
    if (!strcmp(name, "trial")) {
        // 명령별 대기 없이 서로 다른 영역에 제출한 뒤 한 번만 기다린다.
        VkCommandBuffer pending[8];
        VkCommandBufferAllocateInfo batch = ai;
        batch.commandBufferCount = 8;
        CHECK(vkAllocateCommandBuffers(device, &batch, pending));
        for (uint32_t i = 0; i < 8; ++i) {
            VkSubmitInfo item = submit;
            item.pCommandBuffers = &pending[i];
            CHECK(vkBeginCommandBuffer(pending[i], &bi));
            vkCmdFillBuffer(pending[i], buffer, i * 256, 256, 100 + i);
            vkCmdPipelineBarrier(pending[i], VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_HOST_BIT,
                                 0, 1, &barrier, 0, NULL, 0, NULL);
            CHECK(vkEndCommandBuffer(pending[i]));
            CHECK(vkQueueSubmit(queue, 1, &item, VK_NULL_HANDLE));
        }
        CHECK(vkQueueWaitIdle(queue));
        for (uint32_t i = 0; i < 512; ++i) REQUIRE(words[i] == 100 + i / 64);
        CHECK(vkResetCommandPool(device, pool, 0));
        puts("trial: eight queued submissions OK");
    }
#endif
#ifdef FX_SETS
    VkPipelineCache cache = VK_NULL_HANDLE;
#ifdef FX_TRIAL_DRIVER
    size_t empty_size = 0;
    LOAD(vkCreatePipelineCache);
    LOAD(vkDestroyPipelineCache);
    if (!strcmp(name, "trial")) {
        const VkPipelineCacheCreateInfo info = {.sType = VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO};
        CHECK(vkCreatePipelineCache(device, &info, NULL, &cache));
        REQUIRE(check_cache_export(lookup, instance, device, cache, &empty_size) == 0);
    }
#endif
    if (props.limits.maxBoundDescriptorSets >= 20) {
        REQUIRE(props.limits.minStorageBufferOffsetAlignment <= 256);
        REQUIRE(check_sets(lookup, instance, device, queue, pool, cmd, buffer, mapping, cache, 0, 0) == 0);
        printf("%s: 20 sets, 64 dispatches and resets OK\n", name);
#ifdef FX_VENUS_BIND
        if (cache) {
            REQUIRE(check_sets(lookup, instance, device, queue, pool, cmd, buffer, mapping, cache, 1, 0) == 0);
            printf("%s: sparse sets and dynamic offsets OK\n", name);
            REQUIRE(check_sets(lookup, instance, device, queue, pool, cmd, buffer, mapping, cache, 0, 1) == 0);
            puts("trial: mixed A-B-A bindings OK");
        }
#endif
    } else {
        printf("%s: 20 sets unsupported, skipped\n", name);
    }
#ifdef FX_TRIAL_DRIVER
    // 한도를 넘는 세트는 잘못된 사용이므로 설치된 배포판이 아니라 검사 대상 빌드에만 보낸다.
    if (!strcmp(name, "trial")) {
        REQUIRE(check_excess_sets(lookup, instance, device, queue, pool, cmd, buffer,
                                  props.limits.maxBoundDescriptorSets) == 0);
        printf("trial: sets past maxBoundDescriptorSets rejected without overwriting memory\n");
        REQUIRE(check_semaphore_values(lookup, instance, device, queue) == 0);
        printf("trial: timeline values past the semaphore count ignored\n");
    }
    if (cache) {
        size_t final_size;
        REQUIRE(check_cache_export(lookup, instance, device, cache, &final_size) == 0);
        REQUIRE(props.limits.maxBoundDescriptorSets < 20 || final_size > empty_size);
#ifdef FX_VENUS_BIND
        const char *tracking = getenv("MVK_CONFIG_PERFORMANCE_TRACKING");
        if (tracking && !strcmp(tracking, "1")) {
            LOAD(vkGetPerformanceStatisticsMVK);
            MVKPerformanceStatistics perf = {0};
            size_t size = sizeof(perf);
            CHECK(vkGetPerformanceStatisticsMVK(device, &perf, &size));
            REQUIRE(size == sizeof(perf) && perf.queue.waitSubmitCommandBuffers.count >= 72);
            REQUIRE(perf.pipelineCache.readPipelineCache.count > 0);
            printf("trial: submissions=%u acquire_us=%.3f wait_us=%.3f encode_us=%.3f completion_us=%.3f "
                   "cache_reads=%u extra_decodes=%u\n",
                   perf.queue.waitSubmitCommandBuffers.count,
                   perf.queue.retrieveMTLCommandBuffer.average * 1000,
                   perf.queue.waitSubmitCommandBuffers.average * 1000,
                   perf.queue.submitCommandBuffers.average * 1000,
                   perf.queue.mtlCommandBufferExecution.average * 1000,
                   perf.pipelineCache.readPipelineCache.count, perf.shaderCompilation.mslDecompress.count);
        }
#endif
        vkDestroyPipelineCache(device, cache, NULL);
        printf("trial: pipeline cache export and reload OK (%zu -> %zu bytes)\n", empty_size, final_size);
    }
#endif
#endif
    vkDestroyCommandPool(device, pool, NULL);
    vkUnmapMemory(device, memory);
    vkDestroyBuffer(device, buffer, NULL);
    vkFreeMemory(device, memory, NULL);
#endif
    vkDestroyDevice(device, NULL);
    vkDestroyInstance(instance, NULL);
    return 0;
}
