// Linux SDK functional check, using a fake downstream Vulkan dispatch table.
#include <vulkan/vk_layer.h>
#include <cassert>
#include <cstring>
#include <sys/prctl.h>

static void *parent, *child;
static VkResult instance(const VkInstanceCreateInfo *, const VkAllocationCallbacks *, VkInstance *out) {
    *out = (VkInstance)&parent;
    return VK_SUCCESS;
}
static VkResult device(VkPhysicalDevice, const VkDeviceCreateInfo *, const VkAllocationCallbacks *, VkDevice *out) {
    *out = (VkDevice)&child;
    return VK_SUCCESS;
}
static void properties(VkPhysicalDevice, VkPhysicalDeviceProperties2 *out) {
    ((VkPhysicalDeviceDriverProperties *)out->pNext)->driverID = VK_DRIVER_ID_MESA_VENUS;
}
static VkResult begin(VkCommandBuffer, const VkCommandBufferBeginInfo *) { return VK_SUCCESS; }
static VkResult end(VkCommandBuffer) { return VK_SUCCESS; }
static VkResult submit(VkQueue, uint32_t, const VkSubmitInfo *, VkFence) { return VK_SUCCESS; }
static VkResult submit2(VkQueue, uint32_t, const VkSubmitInfo2 *, VkFence) { return VK_SUCCESS; }
static PFN_vkVoidFunction gdpa(VkDevice, const char *name) {
    if (!strcmp(name, "vkBeginCommandBuffer")) return (PFN_vkVoidFunction)begin;
    if (!strcmp(name, "vkEndCommandBuffer")) return (PFN_vkVoidFunction)end;
    if (!strcmp(name, "vkQueueSubmit")) return (PFN_vkVoidFunction)submit;
    if (!strcmp(name, "vkQueueSubmit2KHR")) return (PFN_vkVoidFunction)submit2;
    return nullptr;
}
static PFN_vkVoidFunction gipa(VkInstance, const char *name) {
    if (!strcmp(name, "vkCreateInstance")) return (PFN_vkVoidFunction)instance;
    if (!strcmp(name, "vkCreateDevice")) return (PFN_vkVoidFunction)device;
    if (!strcmp(name, "vkGetPhysicalDeviceProperties2")) return (PFN_vkVoidFunction)properties;
    return gdpa(nullptr, name);
}
int main() {
    assert(!prctl(PR_SET_NAME, "TheCrewMotorF"));
    parent = &parent;
    child = &child;
    VkLayerInstanceLink il{nullptr, gipa, nullptr};
    VkLayerInstanceCreateInfo ic{};
    ic.sType = VK_STRUCTURE_TYPE_LOADER_INSTANCE_CREATE_INFO;
    ic.u.pLayerInfo = &il;
    VkInstanceCreateInfo ci{};
    ci.pNext = &ic;
    VkInstance i;
    assert(((PFN_vkCreateInstance)vkGetInstanceProcAddr(nullptr, "vkCreateInstance"))(&ci, nullptr, &i) == VK_SUCCESS);
    VkLayerDeviceLink dl{nullptr, gipa, gdpa};
    VkLayerDeviceCreateInfo dc{};
    dc.sType = VK_STRUCTURE_TYPE_LOADER_DEVICE_CREATE_INFO;
    dc.u.pLayerInfo = &dl;
    VkDeviceCreateInfo cd{};
    cd.pNext = &dc;
    VkDevice d;
    assert(((PFN_vkCreateDevice)vkGetInstanceProcAddr(i, "vkCreateDevice"))((VkPhysicalDevice)i, &cd, nullptr, &d) == VK_SUCCESS);
    assert(!vkGetDeviceProcAddr(d, "vkQueueSubmit2"));
    assert(!ic.u.pLayerInfo && !dc.u.pLayerInfo);
    assert(((PFN_vkBeginCommandBuffer)vkGetInstanceProcAddr(i, "vkBeginCommandBuffer"))((VkCommandBuffer)d, nullptr) == VK_SUCCESS);
    assert(((PFN_vkEndCommandBuffer)vkGetDeviceProcAddr(d, "vkEndCommandBuffer"))((VkCommandBuffer)d) == VK_SUCCESS);
    VkCommandBuffer buffer = (VkCommandBuffer)d;
    VkSubmitInfo submitInfo{};
    submitInfo.commandBufferCount = 1;
    submitInfo.pCommandBuffers = &buffer;
    assert(((PFN_vkQueueSubmit)vkGetDeviceProcAddr(d, "vkQueueSubmit"))((VkQueue)d, 1, &submitInfo, nullptr) == VK_SUCCESS);
    assert(((PFN_vkQueueSubmit2)vkGetDeviceProcAddr(d, "vkQueueSubmit2KHR"))((VkQueue)d, 0, nullptr, nullptr) == VK_SUCCESS);
}
