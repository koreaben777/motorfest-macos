// 사용법은 모터페스트 P0·P1 기록 참조. GPU와 코어별 부하는 Mac 전체 값이다.
#import <Foundation/Foundation.h>
#import <IOKit/IOKitLib.h>
#include <libproc.h>
#include <mach/mach.h>
#include <mach/mach_time.h>
#include <sys/sysctl.h>

int main(int argc, char **argv) {
    int pid = argc == 2 ? atoi(argv[1]) : 0;
    if (pid <= 0) return 2;
    io_service_t gpu = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("AGXAccelerator"));
    if (!gpu) return 1;
    uint64_t lastTime = 0, lastCPU = 0;
    processor_cpu_load_info_t last = NULL;
    natural_t cores = 0;
    puts("epoch,process_cpu_pct,rss_mib,gpu_pct,renderer_pct,tiler_pct,thermal,pressure,swap_mib,core_pct...");
    for (;;) @autoreleasepool {
        struct proc_taskinfo task;
        if (proc_pidinfo(pid, PROC_PIDTASKINFO, 0, &task, sizeof task) != sizeof task)
            return last ? 0 : 1;
        uint64_t now = mach_absolute_time();
        uint64_t cpu = task.pti_total_user + task.pti_total_system;
        natural_t n;
        mach_msg_type_number_t count;
        processor_info_array_t info;
        if (host_processor_info(mach_host_self(), PROCESSOR_CPU_LOAD_INFO, &n, &info, &count)
            != KERN_SUCCESS || (last && n != cores)) return 1;
        processor_cpu_load_info_t ticks = (processor_cpu_load_info_t)info;
        if (last) {
            NSDictionary *g = CFBridgingRelease(IORegistryEntryCreateCFProperty(
                gpu, CFSTR("PerformanceStatistics"), kCFAllocatorDefault, 0));
            struct xsw_usage swap;
            int level;
            size_t len = sizeof swap, size = sizeof level;
            if (!g[@"Device Utilization %"] || !g[@"Renderer Utilization %"] || !g[@"Tiler Utilization %"]
                || sysctlbyname("vm.swapusage", &swap, &len, NULL, 0)
                || sysctlbyname("kern.memorystatus_vm_pressure_level", &level, &size, NULL, 0)) return 1;
            printf("%.3f,%.1f,%llu,%d,%d,%d,%ld,%d,%llu", NSDate.date.timeIntervalSince1970,
                   100.0 * (cpu - lastCPU) / (now - lastTime), task.pti_resident_size >> 20,
                   [g[@"Device Utilization %"] intValue], [g[@"Renderer Utilization %"] intValue],
                   [g[@"Tiler Utilization %"] intValue], (long)NSProcessInfo.processInfo.thermalState,
                   level, swap.xsu_used >> 20);
            for (unsigned i = 0; i < n; i++) {
                unsigned total = 0, idle = 0;
                for (int j = 0; j < CPU_STATE_MAX; j++) {
                    unsigned delta = ticks[i].cpu_ticks[j] - last[i].cpu_ticks[j];
                    total += delta;
                    if (j == CPU_STATE_IDLE) idle = delta;
                }
                printf(",%.1f", total ? 100.0 * (total - idle) / total : -1);
            }
            putchar('\n');
            fflush(stdout);
            vm_deallocate(mach_task_self(), (vm_address_t)last, count * sizeof(integer_t));
        }
        last = ticks;
        cores = n;
        lastTime = now;
        lastCPU = cpu;
        sleep(1);
    }
}
