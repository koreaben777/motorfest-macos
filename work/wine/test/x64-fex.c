/* Standalone x86-64 Windows smoke test. Only use our own non-executable data. */
#include <windows.h>
#include <stdio.h>

#ifndef __x86_64__
#error Build with x86_64-w64-mingw32-gcc
#endif

NTSYSAPI NTSTATUS NTAPI NtProtectVirtualMemory(HANDLE, PVOID *, PSIZE_T, ULONG, PULONG);

static BOOL protection(BYTE *p, DWORD expected)
{
    MEMORY_BASIC_INFORMATION region;
    return VirtualQuery(p, &region, sizeof(region)) == sizeof(region) &&
           region.State == MEM_COMMIT && region.Protect == expected;
}

/* Private data only. Leave the last page reserved to test failure atomicity. */
static unsigned int check_pages(SIZE_T size)
{
    BYTE *p = VirtualAlloc(NULL, 4 * size, MEM_RESERVE, PAGE_READWRITE);
    unsigned int failures = 0;
    DWORD old = 0;
    if (!p) return 16;
    if (!VirtualAlloc(p, 3 * size, MEM_COMMIT, PAGE_READWRITE)) {
        VirtualFree(p, 0, MEM_RELEASE);
        return 16;
    }
    p[0] = 37;
    if (!VirtualProtect(p, size, PAGE_READONLY, &old) ||
        old != PAGE_READWRITE || !protection(p, PAGE_READONLY) || p[0] != 37 ||
        !VirtualProtect(p, size, PAGE_READWRITE, &old) ||
        old != PAGE_READONLY || !protection(p, PAGE_READWRITE)) failures |= 8;

    PVOID base = p + size - 1;
    SIZE_T bytes = 2;
    NTSTATUS status = NtProtectVirtualMemory(GetCurrentProcess(), &base, &bytes,
                                            PAGE_READONLY, &old);
    printf("FXCHECK native %08lx\n", (unsigned long)status);
    if (status || old != PAGE_READWRITE || base != p || bytes != 2 * size ||
        !protection(p, PAGE_READONLY) || !protection(p + size, PAGE_READONLY) ||
        !protection(p + 2 * size, PAGE_READWRITE) || p[0] != 37) failures |= 32;

    base = p;
    bytes = 2 * size;
    status = NtProtectVirtualMemory(GetCurrentProcess(), &base, &bytes,
                                    PAGE_READWRITE, &old);
    printf("FXCHECK restore %08lx\n", (unsigned long)status);
    if (status || old != PAGE_READONLY || !protection(p, PAGE_READWRITE) ||
        !protection(p + size, PAGE_READWRITE)) failures |= 64;
    if (VirtualProtect(p + 3 * size - 1, 2, PAGE_READONLY, &old) ||
        !protection(p + 2 * size, PAGE_READWRITE)) failures |= 128;
    if (!VirtualFree(p, 0, MEM_RELEASE)) failures |= 16;
    return failures;
}

int main(void)
{
    const char *names[] = {"msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"};
    unsigned int failures = 0;
    for (unsigned int i = 0; i < 3; i++) {
        HMODULE dll = LoadLibraryExA(names[i], NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
        DWORD error = dll ? 0 : GetLastError();
        printf("FXCHECK dll%u %lu\n", i, error);
        if (dll) FreeLibrary(dll);
        else failures |= 1u << i;
    }

    SYSTEM_INFO info;
    GetSystemInfo(&info);
    printf("FXCHECK pagesize %lu\n", info.dwPageSize);
    failures |= check_pages(info.dwPageSize);
    printf("FXCHECK result %u\n", failures);
    return failures;
}
