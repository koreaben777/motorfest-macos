/*
 * One synthetic service notification, for a manual check in a patched Wine (64-bit PE).
 * Refuses to run outside Wine. Exit code: 0 shown and answered OK, 1 not shown
 * (old behaviour), 3 anything else.
 *
 *   x86_64-w64-mingw32-clang -O2 -Wall -o notify.exe notify.c
 */
#include <windows.h>
#include <winternl.h>
#include <stdio.h>

typedef NTSTATUS (WINAPI *raise_hard_error)( NTSTATUS, ULONG, ULONG, ULONG_PTR *, ULONG, ULONG * );

static void set_string( UNICODE_STRING *str, const WCHAR *s )
{
    str->Buffer = (WCHAR *)s;
    str->Length = lstrlenW( s ) * sizeof(WCHAR);
    str->MaximumLength = str->Length + sizeof(WCHAR);
}

int main(void)
{
    HMODULE ntdll = GetModuleHandleW( L"ntdll.dll" );
    raise_hard_error raise = (raise_hard_error)(void *)GetProcAddress( ntdll, "NtRaiseHardError" );
    UNICODE_STRING text, caption;
    ULONG_PTR params[4];
    ULONG response = 0x55;
    NTSTATUS status;

    if (!GetProcAddress( ntdll, "wine_get_version" ) || !raise)
    {
        printf( "not Wine, nothing done\n" );
        return 3;
    }
    if (!LoadLibraryW( L"user32.dll" )) return 3;

    set_string( &text, L"SYNTH-BODY-7A3D 합성 오류 본문입니다. 확인을 누르세요." );
    set_string( &caption, L"SYNTH-CAPTION-51C9 합성 제목" );
    params[0] = (ULONG_PTR)&text;
    params[1] = (ULONG_PTR)&caption;
    params[2] = MB_OK;
    params[3] = INFINITE;
    status = raise( 0x50000018, 4, 3, params, 1 /* OptionOk */, &response );

    printf( "status %#lx response %lu\n", (unsigned long)status, response );
    if (status == 0 && response == 6 /* ResponseOk */) return 0;
    if (status == (NTSTATUS)0xc0000002 /* STATUS_NOT_IMPLEMENTED */ && response == 0x55) return 1;
    return 3;
}
