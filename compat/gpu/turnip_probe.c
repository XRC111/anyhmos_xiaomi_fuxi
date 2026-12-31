/* Minimal Vulkan ICD smoke probe for fuxi Turnip (libvulkan_freedreno.so).
 *
 * Loads libvulkan_freedreno.so directly via dlopen (no external loader needed), negotiates the
 * Vulkan ICD interface, creates a VkInstance and enumerates physical devices. Prints device
 * names / versions / vendor IDs to stdout AND /dev/kmsg so results reach both unixnu logs and
 * kernel ring buffer. Exit 0 iff >= 1 physical GPU device is reported.
 */
#include <dlfcn.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <vulkan/vulkan.h>

static void say(const char *s) {
    fputs(s, stdout);
    fputc('\n', stdout);
    fflush(stdout);
    int k = open("/dev/kmsg", O_WRONLY | O_CLOEXEC);
    if (k >= 0) {
        (void)write(k, s, strlen(s));
        (void)write(k, "\n", 1);
        close(k);
    }
}

static void sayf(const char *a, ...) {
    char buf[1024];
    va_list ap;
    va_start(ap, a);
    vsnprintf(buf, sizeof(buf), a, ap);
    va_end(ap);
    say(buf);
}

int main(int argc, char **argv) {
    const char *so_path = argc > 1 ? argv[1] : "/compat/lib64/libvulkan_freedreno.so";
    say("FUXI_TURNIP_PROBE_BEGIN");

    void *h = dlopen(so_path, RTLD_NOW | RTLD_LOCAL);
    if (!h) {
        sayf("FUXI_TURNIP_PROBE_DLOPEN_FAIL path=%s err=%s", so_path, dlerror());
        return 2;
    }

    void *np = dlsym(h, "vk_icdNegotiateLoaderICDInterfaceVersion");
    uint32_t icd_ver = 6;
    if (np) {
        VkResult (*neg)(uint32_t *) = NULL;
        memcpy(&neg, &np, sizeof(neg));
        if (neg) {
            VkResult nr = neg(&icd_ver);
            sayf("FUXI_TURNIP_ICD_NEGOTIATE rc=%d version=%u", (int)nr, icd_ver);
        }
    }

    void *gp = dlsym(h, "vk_icdGetInstanceProcAddr");
    if (!gp) gp = dlsym(h, "vkGetInstanceProcAddr");
    if (!gp) {
        say("FUXI_TURNIP_PROBE_NO_GIPA");
        return 3;
    }
    PFN_vkGetInstanceProcAddr gipa = NULL;
    memcpy(&gipa, &gp, sizeof(gipa));

    PFN_vkCreateInstance fnCreate = NULL;
    void *c1 = (void *)(uintptr_t)gipa(NULL, "vkCreateInstance");
    memcpy(&fnCreate, &c1, sizeof(fnCreate));
    if (!fnCreate) {
        say("FUXI_TURNIP_PROBE_NO_CREATE_INSTANCE");
        return 4;
    }

    VkApplicationInfo ai;
    memset(&ai, 0, sizeof(ai));
    ai.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO;
    ai.pApplicationName = "fuxi-turnip-probe";
    ai.applicationVersion = 1;
    ai.pEngineName = "fuxi-turnip";
    ai.engineVersion = 1;
    ai.apiVersion = VK_API_VERSION_1_1;

    VkInstanceCreateInfo ici;
    memset(&ici, 0, sizeof(ici));
    ici.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO;
    ici.pApplicationInfo = &ai;

    VkInstance inst = VK_NULL_HANDLE;
    VkResult r = fnCreate(&ici, NULL, &inst);
    if (r != VK_SUCCESS || !inst) {
        sayf("FUXI_TURNIP_PROBE_CREATE_INSTANCE_FAIL VkResult=%d (KGSL module missing? /dev/kgsl-3d0 absent?)", (int)r);
        return 5;
    }

    PFN_vkEnumeratePhysicalDevices fnEnum = NULL;
    PFN_vkGetPhysicalDeviceProperties fnProps = NULL;
    void *e1 = (void *)(uintptr_t)gipa(inst, "vkEnumeratePhysicalDevices");
    void *p1 = (void *)(uintptr_t)gipa(inst, "vkGetPhysicalDeviceProperties");
    memcpy(&fnEnum, &e1, sizeof(fnEnum));
    memcpy(&fnProps, &p1, sizeof(fnProps));
    if (!fnEnum || !fnProps) {
        say("FUXI_TURNIP_PROBE_MISSING_ENUM_OR_PROPS");
        return 6;
    }

    uint32_t count = 0;
    r = fnEnum(inst, &count, NULL);
    if (r != VK_SUCCESS && r != VK_INCOMPLETE) {
        sayf("FUXI_TURNIP_PROBE_ENUM_COUNT_FAIL VkResult=%d", (int)r);
        return 7;
    }
    if (count == 0) {
        say("FUXI_TURNIP_PROBE_ZERO_GPUS");
        return 8;
    }

    VkPhysicalDevice devs[8];
    memset(devs, 0, sizeof(devs));
    if (count > 8) count = 8;
    r = fnEnum(inst, &count, devs);
    sayf("FUXI_TURNIP_GPUS_FOUND count=%u rc=%d", count, (int)r);

    for (uint32_t i = 0; i < count; i++) {
        VkPhysicalDeviceProperties pr;
        memset(&pr, 0, sizeof(pr));
        fnProps(devs[i], &pr);
        sayf("FUXI_GPU_%u name='%s' vendor=0x%04x device=0x%04x driver=0x%x api=%u.%u.%u",
             i, pr.deviceName, pr.vendorID, pr.deviceID, pr.driverVersion,
             VK_VERSION_MAJOR(pr.apiVersion), VK_VERSION_MINOR(pr.apiVersion), VK_VERSION_PATCH(pr.apiVersion));
    }
    say("FUXI_TURNIP_PROBE_OK");
    return 0;
}
