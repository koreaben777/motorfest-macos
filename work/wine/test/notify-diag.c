/* Build twice, as an EXE and a DLL. Both use the same synthetic notification. */
#define main notify_test
#include "notify.c"
#undef main

#ifdef DIAG_DLL
__declspec(dllexport) int notify_from_dll(void)
{
    return notify_test();
}
#else
__declspec(dllimport) int notify_from_dll(void);

static DWORD WINAPI answer_test_boxes( void *arg )
{
    DWORD pid, start = GetTickCount();
    HWND box;
    (void)arg;
    while (GetTickCount() - start < 60000)
    {
        box = FindWindowW( L"#32770", L"SYNTH-CAPTION-51C9 합성 제목" );
        if (box && GetWindowThreadProcessId( box, &pid ) && pid == GetCurrentProcessId())
            PostMessageW( box, WM_COMMAND, IDOK, 0 );
        Sleep( 100 );
    }
    return 0;
}

int main(void)
{
    HANDLE thread;
    DWORD old;
    void *page;

    if (!GetProcAddress( GetModuleHandleW( L"ntdll.dll" ), "wine_get_version" )) return 2;
    page = VirtualAlloc( NULL, 4096, MEM_RESERVE, PAGE_READWRITE );
    if (!page || VirtualProtect( page, 4096, PAGE_READONLY, &old )) return 3;
    if (!VirtualAlloc( page, 4096, MEM_COMMIT, PAGE_READWRITE ) ||
        !VirtualProtect( page, 4096, PAGE_READONLY, &old ) ||
        !VirtualFree( page, 0, MEM_RELEASE )) return 4;
    thread = CreateThread( NULL, 0, answer_test_boxes, NULL, 0, NULL );
    if (!thread) return 5;
    CloseHandle( thread );
    if (notify_test() || notify_from_dll()) return 6;
    puts( "DIAG-CONTROL-PASS" );
    return 0;
}
#endif
