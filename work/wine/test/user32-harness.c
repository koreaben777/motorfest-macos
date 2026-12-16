/*
 * Runs User32ServiceNotification copied unchanged out of dlls/user32/user_main.c
 * (extract.py -> service-notification.inc) against Wine's own headers. MessageBoxW
 * and the window station query are fakes: nothing is shown. Synthetic strings only.
 */
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#include "ntstatus.h"
#define WIN32_NO_STATUS
#include "windef.h"
#include "winbase.h"
#include "winuser.h"
#include "ntuser.h"

static BOOL visible = TRUE, query_ok = TRUE;
static struct { int calls; HWND hwnd; WCHAR text[64], caption[64]; UINT type; INT result; } mb;
static struct { int calls; INT value; ULONG len; } reply;

HWINSTA WINAPI NtUserGetProcessWindowStation(void) { return (HWINSTA)0x40; }

BOOL WINAPI NtUserGetObjectInformation( HANDLE handle, INT index, void *info, DWORD len, DWORD *needed )
{
    USEROBJECTFLAGS *flags = info;
    if (!query_ok || handle != (HANDLE)0x40 || index != UOI_FLAGS || len != sizeof(*flags)) return FALSE;
    memset( flags, 0, sizeof(*flags) );
    if (visible) flags->dwFlags = WSF_VISIBLE;
    return TRUE;
}

INT WINAPI MessageBoxW( HWND hwnd, const WCHAR *text, const WCHAR *caption, UINT type )
{
    mb.calls++;
    mb.hwnd = hwnd;
    memcpy( mb.text, text, sizeof(mb.text) );
    memcpy( mb.caption, caption, sizeof(mb.caption) );
    mb.type = type;
    return mb.result;
}

NTSTATUS WINAPI NtCallbackReturn( void *ret_ptr, ULONG ret_len, NTSTATUS status )
{
    reply.calls++;
    reply.len = ret_len;
    memcpy( &reply.value, ret_ptr, sizeof(reply.value) );
    return status; /* the real one does not come back */
}

#include "service-notification.inc"

static int failures, checks;
#define CHECK(cond) do { checks++; if (!(cond)) { failures++; \
    printf( "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond ); } } while (0)

static union { struct service_notification_params p; char bytes[512]; } packet;
static const WCHAR text[] = u"SYNTH-BODY-7A3D 합성 본문", caption[] = u"합성 제목";

static ULONG build( UINT style )
{
    memset( &packet, 0, sizeof(packet) );
    packet.p.style = style;
    packet.p.text_len = ARRAY_SIZE(text) - 1;
    packet.p.caption_len = ARRAY_SIZE(caption) - 1;
    memcpy( packet.p.strings, text, sizeof(text) );
    memcpy( packet.p.strings + ARRAY_SIZE(text), caption, sizeof(caption) );
    memset( &mb, 0, sizeof(mb) );
    memset( &reply, 0, sizeof(reply) );
    visible = query_ok = TRUE;
    mb.result = IDOK;
    return offsetof( struct service_notification_params, strings[ARRAY_SIZE(text) + ARRAY_SIZE(caption)] );
}

int main(void)
{
    ULONG size;

    /* shown with no owner; the service flags never go back into MessageBox, MB_TOPMOST
     * (= Wine's NT 3.x MB_SERVICE_NOTIFICATION) stays */
    size = build( MB_YESNO | MB_ICONERROR | MB_TOPMOST | 0x00200000 /* MB_SERVICE_NOTIFICATION */ |
                  MB_DEFAULT_DESKTOP_ONLY );
    mb.result = IDNO;
    CHECK( User32ServiceNotification( &packet, size ) == STATUS_SUCCESS );
    CHECK( mb.calls == 1 && mb.hwnd == 0 );
    CHECK( mb.type == (MB_YESNO | MB_ICONERROR | MB_TOPMOST) );
    CHECK( !memcmp( mb.text, text, sizeof(text) ) && !memcmp( mb.caption, caption, sizeof(caption) ));
    CHECK( reply.calls == 1 && reply.len == sizeof(INT) && reply.value == IDNO );

    /* no interactive window station: nothing shown */
    size = build( MB_OK );
    visible = FALSE;
    CHECK( User32ServiceNotification( &packet, size ) == STATUS_UNSUCCESSFUL );
    CHECK( mb.calls == 0 && reply.calls == 0 );
    size = build( MB_OK );
    query_ok = FALSE;
    CHECK( User32ServiceNotification( &packet, size ) == STATUS_UNSUCCESSFUL );
    CHECK( mb.calls == 0 && reply.calls == 0 );

    /* MessageBox failed (no display driver, out of memory): no answer */
    size = build( MB_OK );
    mb.result = 0;
    CHECK( User32ServiceNotification( &packet, size ) == STATUS_UNSUCCESSFUL );
    CHECK( mb.calls == 1 && reply.calls == 0 );
    size = build( MB_OK );
    mb.result = -1;
    CHECK( User32ServiceNotification( &packet, size ) == STATUS_UNSUCCESSFUL );
    CHECK( reply.calls == 0 );

    /* malformed packets */
    size = build( MB_OK );
    CHECK( User32ServiceNotification( &packet, 4 ) == STATUS_INVALID_PARAMETER );
    CHECK( User32ServiceNotification( &packet, size - sizeof(WCHAR) ) == STATUS_INVALID_PARAMETER );
    packet.p.text_len = 0xffffffff;
    CHECK( User32ServiceNotification( &packet, size ) == STATUS_INVALID_PARAMETER );
    size = build( MB_OK );
    packet.p.strings[packet.p.text_len] = 'x';
    CHECK( User32ServiceNotification( &packet, size ) == STATUS_INVALID_PARAMETER );
    size = build( MB_OK );
    packet.p.caption_len--;
    CHECK( User32ServiceNotification( &packet, size ) == STATUS_INVALID_PARAMETER );
    CHECK( mb.calls == 0 && reply.calls == 0 );

    printf( "user32: %d checks, %d failures\n", checks, failures );
    return failures != 0;
}
