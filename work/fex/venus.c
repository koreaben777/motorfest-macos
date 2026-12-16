// SteamOS X11 probe. Use the same source for native ARM64, FEX and FEX Vulkan thunks.
#define VK_USE_PLATFORM_XLIB_KHR
#include <vulkan/vulkan.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>

#define REQUIRE(expr) do { if (!(expr)) { printf("FAIL %s\n", #expr); return 1; } } while (0)
#define VK(fn, ...) do { puts("STEP " #fn); VkResult r = fn(__VA_ARGS__); \
    if (r == VK_SUBOPTIMAL_KHR) puts("SUBOPTIMAL " #fn); \
    else if (r != VK_SUCCESS) { printf("FAIL %s %d\n", #fn, r); return 1; } } while (0)

static unsigned long long boot_ns(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_BOOTTIME, &t)) return 0;
    return t.tv_sec * 1000000000ULL + t.tv_nsec;
}

int main(void) {
    setbuf(stdout, NULL);
    puts("STEP start");
    const char *ext[] = {VK_KHR_SURFACE_EXTENSION_NAME, VK_KHR_XLIB_SURFACE_EXTENSION_NAME};
    VkApplicationInfo app = {.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO, .apiVersion=VK_API_VERSION_1_2};
    VkInstanceCreateInfo ic = {.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
        .pApplicationInfo=&app, .enabledExtensionCount=2, .ppEnabledExtensionNames=ext};
    VkInstance instance;
    VK(vkCreateInstance, &ic, NULL, &instance);
    uint32_t n = 8;
    VkPhysicalDevice devices[8], gpu = VK_NULL_HANDLE;
    VK(vkEnumeratePhysicalDevices, instance, &n, devices);
    for (uint32_t i=0; i<n; i++) {
        VkPhysicalDeviceDriverProperties driver = {.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES};
        VkPhysicalDeviceProperties2 props = {.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2, .pNext=&driver};
        vkGetPhysicalDeviceProperties2(devices[i], &props);
        printf("DRIVER %u %s\n", driver.driverID, driver.driverName);
        if (driver.driverID == VK_DRIVER_ID_MESA_VENUS) gpu = devices[i];
    }
    REQUIRE(gpu != VK_NULL_HANDLE);
    Display *d = XOpenDisplay(NULL);
    REQUIRE(d);
    Window w = XCreateSimpleWindow(d, DefaultRootWindow(d), 10, 10, 320, 240, 0, 0, 0);
    XMapWindow(d, w);
    XSync(d, False);
    VkXlibSurfaceCreateInfoKHR sc = {.sType=VK_STRUCTURE_TYPE_XLIB_SURFACE_CREATE_INFO_KHR, .dpy=d, .window=w};
    VkSurfaceKHR surface;
    VK(vkCreateXlibSurfaceKHR, instance, &sc, NULL, &surface);
    VkQueueFamilyProperties families[32];
    n = 32;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &n, families);
    uint32_t q = 0;
    for (; q<n; q++) {
        VkBool32 ok;
        VK(vkGetPhysicalDeviceSurfaceSupportKHR, gpu, q, surface, &ok);
        if (ok && (families[q].queueFlags & VK_QUEUE_GRAPHICS_BIT)) break;
    }
    REQUIRE(q<n);
    float priority = 1;
    VkDeviceQueueCreateInfo qc = {.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex=q, .queueCount=1, .pQueuePriorities=&priority};
    const char *swap = VK_KHR_SWAPCHAIN_EXTENSION_NAME;
    VkDeviceCreateInfo dc = {.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .queueCreateInfoCount=1,
        .pQueueCreateInfos=&qc, .enabledExtensionCount=1, .ppEnabledExtensionNames=&swap};
    VkDevice device;
    VK(vkCreateDevice, gpu, &dc, NULL, &device);
    VkQueue queue;
    vkGetDeviceQueue(device, q, 0, &queue);
    VkSurfaceCapabilitiesKHR caps;
    VK(vkGetPhysicalDeviceSurfaceCapabilitiesKHR, gpu, surface, &caps);
    VkSurfaceFormatKHR formats[64];
    n = 64;
    VK(vkGetPhysicalDeviceSurfaceFormatsKHR, gpu, surface, &n, formats);
    REQUIRE(n && (caps.supportedUsageFlags & VK_IMAGE_USAGE_TRANSFER_DST_BIT));
    VkSwapchainCreateInfoKHR ci = {.sType=VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR,
        .surface=surface, .minImageCount=caps.minImageCount, .imageFormat=formats[0].format,
        .imageColorSpace=formats[0].colorSpace, .imageExtent=caps.currentExtent, .imageArrayLayers=1,
        .imageUsage=VK_IMAGE_USAGE_TRANSFER_DST_BIT, .preTransform=caps.currentTransform,
        .compositeAlpha=VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR, .presentMode=VK_PRESENT_MODE_FIFO_KHR};
    VkSwapchainKHR chain;
    VK(vkCreateSwapchainKHR, device, &ci, NULL, &chain);
    VkImage images[16];
    n = 16;
    VK(vkGetSwapchainImagesKHR, device, chain, &n, images);
    VkCommandPoolCreateInfo pc = {.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
        .queueFamilyIndex=q, .flags=VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT};
    VkCommandPool pool;
    VK(vkCreateCommandPool, device, &pc, NULL, &pool);
    VkCommandBufferAllocateInfo alloc = {.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool=pool, .commandBufferCount=1};
    VkCommandBuffer cmd;
    VK(vkAllocateCommandBuffers, device, &alloc, &cmd);
    VkFenceCreateInfo fc = {.sType=VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    VkFence fence;
    VK(vkCreateFence, device, &fc, NULL, &fence);
    for (int i=0; i<3; i++) {
        uint32_t idx;
        VK(vkAcquireNextImageKHR, device, chain, 5000000000ULL, VK_NULL_HANDLE, fence, &idx);
        VK(vkWaitForFences, device, 1, &fence, VK_TRUE, 5000000000ULL);
        VK(vkResetFences, device, 1, &fence);
        REQUIRE(idx<n);
        VkCommandBufferBeginInfo begin = {.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        VK(vkBeginCommandBuffer, cmd, &begin);
        VkImageMemoryBarrier b = {.sType=VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
            .image=images[idx], .srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,
            .newLayout=VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, .dstAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT,
            .subresourceRange={VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1}};
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,0,0,NULL,0,NULL,1,&b);
        VkClearColorValue color = {.float32={0,0,0,1}};
        color.float32[i] = 1;
        vkCmdClearColorImage(cmd, images[idx], b.newLayout, &color, 1, &b.subresourceRange);
        b.oldLayout=b.newLayout;
        b.newLayout=VK_IMAGE_LAYOUT_PRESENT_SRC_KHR;
        b.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;
        b.dstAccessMask=0;
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,0,0,NULL,0,NULL,1,&b);
        VK(vkEndCommandBuffer, cmd);
        VkSubmitInfo submit = {.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount=1, .pCommandBuffers=&cmd};
        puts("STEP vkQueueSubmit");
        unsigned long long start = boot_ns();
        VkResult submitted = vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE);
        unsigned long long end = boot_ns();
        REQUIRE(submitted == VK_SUCCESS && start && end >= start);
        VkPresentInfoKHR present = {.sType=VK_STRUCTURE_TYPE_PRESENT_INFO_KHR,
            .swapchainCount=1, .pSwapchains=&chain, .pImageIndices=&idx};
        VK(vkQueuePresentKHR, queue, &present);
        VK(vkQueueWaitIdle, queue);
        printf("P6 submit-ns %llu %llu\n", start, end);
        usleep(250000);
    }
    vkDestroyFence(device,fence,NULL);
    vkDestroyCommandPool(device,pool,NULL);
    vkDestroySwapchainKHR(device,chain,NULL);
    vkDestroyDevice(device,NULL);
    vkDestroySurfaceKHR(instance,surface,NULL);
    vkDestroyInstance(instance,NULL);
    XDestroyWindow(d,w);
    XCloseDisplay(d);
    puts("PASS Venus 3");
}
