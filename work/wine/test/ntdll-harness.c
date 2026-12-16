/*
 * Runs the NtRaiseHardError code copied unchanged out of dlls/ntdll/unix/system.c
 * (extract.py -> hard-error.inc) against Wine's own headers, with the Unix-side
 * helpers it calls replaced by checked fakes. Only synthetic strings are used.
 *
 * Build without PATCHED for the unmodified tree (stub), with PATCHED for the patch.
 */
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define NtCurrentTeb wine_header_NtCurrentTeb /* the header version reads %gs */
#include "ntstatus.h"
#define WIN32_NO_STATUS
#include "windef.h"
#include "winbase.h"
#include "winternl.h"
#include "ntuser.h"
#include "wine/unixlib.h"
#include "wine/debug.h"
#undef NtCurrentTeb

WINE_DEFAULT_DEBUG_CHANNEL(ntdll);
#ifdef PATCHED
WINE_DECLARE_DEBUG_CHANNEL(harderror);
#endif

/* fake process state */
static TEB teb;
static PEB peb;
static BOOL wow64;
static UINT process_mode;
static void *callback_table[256];
static TEB *NtCurrentTeb(void) { return &teb; }
static inline BOOL is_wow64(void) { return wow64; }

/* fake user memory: only registered ranges can be read or written */
struct region { const char *base; SIZE_T size; BOOL writable; };
static struct region regions[16];
static int region_count;

static void add_region( const void *base, SIZE_T size, BOOL writable )
{
    regions[region_count++] = (struct region){ base, size, writable };
}

static const struct region *find_region( const void *addr, SIZE_T size )
{
    for (int i = 0; i < region_count; i++)
    {
        UINT_PTR start = (UINT_PTR)regions[i].base, pos = (UINT_PTR)addr;
        if (size <= regions[i].size && pos >= start && pos - start <= regions[i].size - size)
            return &regions[i];
    }
    return NULL;
}

SIZE_T virtual_uninterrupted_read_memory( const void *addr, void *buffer, SIZE_T size )
{
    if (!size || !find_region( addr, size )) return 0;
    memcpy( buffer, addr, size );
    return size;
}

BOOL virtual_check_buffer_for_write( void *ptr, SIZE_T size )
{
    const struct region *r;
    if (!size) return TRUE;
    return (r = find_region( ptr, size )) && r->writable;
}

NTSTATUS virtual_uninterrupted_write_memory( void *addr, const void *buffer, SIZE_T size )
{
    if (!virtual_check_buffer_for_write( addr, size )) return STATUS_ACCESS_VIOLATION;
    memcpy( addr, buffer, size );
    return STATUS_SUCCESS;
}

NTSTATUS WINAPI NtQueryInformationProcess( HANDLE handle, PROCESSINFOCLASS class, void *info,
                                           ULONG size, ULONG *ret_len )
{
    if (handle != NtCurrentProcess() || class != ProcessDefaultHardErrorMode || size != sizeof(UINT))
        return STATUS_INVALID_PARAMETER;
    *(UINT *)info = process_mode;
    return STATUS_SUCCESS;
}

/* fake user32 callback: records the packet and answers like MessageBox would */
static struct
{
    int calls;
    ULONG id, len;
    char packet[16384];
    NTSTATUS status;
    ULONG ret_len;
    void (*hook)(void);
} cb;
static INT cb_result;

NTSTATUS KeUserModeCallback( ULONG id, const void *args, ULONG len, void **ret_ptr, ULONG *ret_len )
{
    cb.calls++;
    cb.id = id;
    cb.len = len;
    memcpy( cb.packet, args, len < sizeof(cb.packet) ? len : sizeof(cb.packet) );
    if (cb.hook) cb.hook();
    *ret_ptr = &cb_result;
    *ret_len = cb.ret_len;
    return cb.status;
}

/* debug output: channel switches like WINEDEBUG, output kept in memory */
static BOOL trace_on;
static char logbuf[1 << 20];
static size_t log_pos;

unsigned char __cdecl __wine_dbg_get_channel_flags( struct __wine_debug_channel *channel )
{
    unsigned char flags = (1 << __WINE_DBCL_ERR) | (1 << __WINE_DBCL_FIXME);
    if (trace_on && !strcmp( channel->name, "harderror" )) flags |= 1 << __WINE_DBCL_TRACE;
    return flags;
}

const char * __cdecl __wine_dbg_strdup( const char *str )
{
    static char ring[64][1024];
    static int next;
    char *ret = ring[next++ % 64];
    snprintf( ret, sizeof(ring[0]), "%s", str );
    return ret;
}

int __cdecl __wine_dbg_output( const char *str )
{
    size_t len = strlen( str );
    if (log_pos + len < sizeof(logbuf)) { memcpy( logbuf + log_pos, str, len + 1 ); log_pos += len; }
    return len;
}

int __cdecl __wine_dbg_header( enum __wine_debug_class cls, struct __wine_debug_channel *channel,
                               const char *function )
{
    static const char * const classes[] = { "fixme", "err", "warn", "trace" };
    char header[128];
    if (!(__wine_dbg_get_channel_flags( channel ) & (1 << cls))) return -1;
    snprintf( header, sizeof(header), "%s:%s:%s ", classes[cls], channel->name, function );
    return __wine_dbg_output( header );
}

/* the code under test */
#include "hard-error.inc"

/* checks */
static int failures, checks;
#define CHECK(cond) do { checks++; if (!(cond)) { failures++; \
    printf( "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond ); } } while (0)

#define SENTINEL ((HARDERROR_RESPONSE)0x55)
#define TEXT_ID u"SYNTH-BODY-7A3D"
#define CAPTION_ID u"SYNTH-CAPTION-51C9"
static const WCHAR *text = (const WCHAR *)(TEXT_ID u" 합성 오류 본문, 실제 메시지가 아닙니다");
static const WCHAR *caption = (const WCHAR *)(CAPTION_ID u" 합성 제목");

struct call
{
    UNICODE_STRING text, caption;
    ULONG_PTR params[5];
    HARDERROR_RESPONSE response;
};

static size_t wlen( const WCHAR *s ) { size_t n = 0; while (s[n]) n++; return n; }

static void set_string( UNICODE_STRING *str, const WCHAR *s, size_t len )
{
    str->Buffer = (WCHAR *)s;
    str->Length = len * sizeof(WCHAR);
    str->MaximumLength = str->Length + sizeof(WCHAR);
}

/* a standard four-parameter service notification with every pointer valid */
static void setup( struct call *c, const WCHAR *t, const WCHAR *cap, UINT style, UINT timeout )
{
    memset( c, 0, sizeof(*c) );
    set_string( &c->text, t, wlen( t ));
    set_string( &c->caption, cap, wlen( cap ));
    c->params[0] = (ULONG_PTR)&c->text;
    c->params[1] = (ULONG_PTR)&c->caption;
    c->params[2] = style;
    c->params[3] = timeout;
    c->response = SENTINEL;

    region_count = 0;
    add_region( c->params, sizeof(c->params), FALSE );
    add_region( &c->text, sizeof(c->text), FALSE );
    add_region( &c->caption, sizeof(c->caption), FALSE );
    add_region( t, (wlen( t ) + 1) * sizeof(WCHAR), FALSE );
    add_region( cap, (wlen( cap ) + 1) * sizeof(WCHAR), FALSE );
    add_region( &c->response, sizeof(c->response), TRUE );
    add_region( callback_table, sizeof(callback_table), FALSE );
    add_region( &cb_result, sizeof(cb_result), FALSE );

    memset( &cb, 0, sizeof(cb) );
    cb.ret_len = sizeof(INT);
    cb_result = IDOK;
    log_pos = 0;
    logbuf[0] = 0;
    wow64 = FALSE;
    process_mode = 0;
    teb.HardErrorMode = 0;
    teb.Peb = &peb;
    peb.KernelCallbackTable = (void *)callback_table;
}

static NTSTATUS raise( struct call *c, NTSTATUS status, ULONG count, ULONG mask )
{
    return NtRaiseHardError( status, count, mask, (void **)c->params, OptionOk, &c->response );
}

/* message contents must not leave the process unless the trace channel is on */
static BOOL log_has_message(void)
{
    return strstr( logbuf, "SYNTH-" ) || strstr( logbuf, "\\d569" ) /* 합 */;
}

/* the harderror trace pieces of `name`, decoded back to UTF-16 */
static size_t decode_trace( const char *name, WCHAR *out, size_t max )
{
    char key[32];
    size_t n = 0;
    const char *p = logbuf;

    snprintf( key, sizeof(key), "%s[", name );
    while ((p = strstr( p, key )))
    {
        unsigned int pos = strtoul( p + strlen( key ), NULL, 10 );
        if (pos != n || !(p = strstr( p, "L\"" ))) return (size_t)-1;
        for (p += 2; *p && *p != '"'; p++)
        {
            WCHAR ch = *p;
            if (*p == '\\')
            {
                switch (*++p)
                {
                case 'n': ch = '\n'; break;
                case 'r': ch = '\r'; break;
                case 't': ch = '\t'; break;
                case '"': ch = '"'; break;
                case '\\': ch = '\\'; break;
                default:
                {
                    char hex[5] = { p[0], p[1], p[2], p[3], 0 };
                    ch = strtoul( hex, NULL, 16 );
                    p += 3;
                }
                }
            }
            if (n < max) out[n] = ch;
            n++;
        }
    }
    return n;
}

static void test_fixme_line(void)
{
    /* the same unsupported call must print the same line before and after the patch */
    NTSTATUS status;
    log_pos = 0;
    status = NtRaiseHardError( STATUS_DLL_NOT_FOUND, 0, 0, NULL, OptionOk, NULL );
    CHECK( status == STATUS_NOT_IMPLEMENTED );
    printf( "unsupported-call log: %s", logbuf );
}

#ifndef PATCHED

static void test_stub(void)
{
    struct call c;

    trace_on = TRUE;
    setup( &c, text, caption, MB_OK, 0xffffffff );
    CHECK( raise( &c, 0x50000018, 4, 3 ) == STATUS_NOT_IMPLEMENTED );
    CHECK( c.response == SENTINEL );
    CHECK( cb.calls == 0 );
    CHECK( !log_has_message() );
    CHECK( strstr( logbuf, "fixme:ntdll:NtRaiseHardError 0x50000018 4 0x3" ) != NULL );
    trace_on = FALSE;
}

#else

static void check_packet( const WCHAR *t, const WCHAR *cap, UINT style )
{
    const struct service_notification_params *p = (const void *)cb.packet;
    size_t tl = wlen( t ), cl = wlen( cap );

    CHECK( cb.id == NtUserServiceNotification );
    CHECK( cb.len == offsetof( struct service_notification_params, strings[tl + cl + 2] ));
    CHECK( p->style == style );
    CHECK( p->text_len == tl && p->caption_len == cl );
    CHECK( !memcmp( p->strings, t, (tl + 1) * sizeof(WCHAR) ));
    CHECK( !memcmp( p->strings + tl + 1, cap, (cl + 1) * sizeof(WCHAR) ));
}

static void test_shown(void)
{
    static const struct { INT id; HARDERROR_RESPONSE response; } answers[] =
    {
        { IDOK, ResponseOk }, { IDCANCEL, ResponseCancel }, { IDABORT, ResponseAbort },
        { IDRETRY, ResponseRetry }, { IDIGNORE, ResponseIgnore }, { IDYES, ResponseYes },
        { IDNO, ResponseNo }, { IDTRYAGAIN, ResponseTryAgain }, { IDCONTINUE, ResponseContinue },
    };
    struct call c;

    /* the usual call: both statuses, default log stays free of message contents */
    setup( &c, text, caption, MB_OK | MB_ICONERROR, 0xffffffff );
    CHECK( raise( &c, 0x50000018, 4, 3 ) == STATUS_SUCCESS );
    CHECK( c.response == ResponseOk );
    CHECK( cb.calls == 1 );
    check_packet( text, caption, MB_OK | MB_ICONERROR );
    CHECK( log_pos == 0 );

    setup( &c, text, caption, MB_YESNO, 0xffffffff );
    cb_result = IDNO;
    CHECK( raise( &c, STATUS_SERVICE_NOTIFICATION, 4, 3 ) == STATUS_SUCCESS );
    CHECK( c.response == ResponseNo );
    CHECK( !log_has_message() );

    for (unsigned int i = 0; i < ARRAY_SIZE(answers); i++)
    {
        setup( &c, text, caption, MB_CANCELTRYCONTINUE, 0xffffffff );
        cb_result = answers[i].id;
        CHECK( raise( &c, 0x50000018, 4, 3 ) == STATUS_SUCCESS );
        CHECK( c.response == answers[i].response );
    }

    /* the response option does not pick the buttons */
    for (int option = OptionAbortRetryIgnore; option <= OptionYesNoCancel; option++)
    {
        setup( &c, text, caption, MB_OKCANCEL, 0xffffffff );
        CHECK( NtRaiseHardError( 0x50000018, 4, 3, (void **)c.params, option, &c.response ) == STATUS_SUCCESS );
        check_packet( text, caption, MB_OKCANCEL );
    }

    /* two or three parameters: MB_OK and no timeout */
    setup( &c, text, caption, MB_YESNO, 0xffffffff );
    CHECK( raise( &c, 0x50000018, 2, 3 ) == STATUS_SUCCESS );
    check_packet( text, caption, MB_OK );
    setup( &c, text, caption, MB_YESNO, 5000 );
    cb_result = IDYES;
    CHECK( raise( &c, 0x50000018, 3, 3 ) == STATUS_SUCCESS );
    CHECK( c.response == ResponseYes );
    check_packet( text, caption, MB_YESNO );

    /* empty strings, also with a null buffer */
    setup( &c, (const WCHAR *)u"", (const WCHAR *)u"", MB_OK, 0xffffffff );
    c.text.Buffer = NULL;
    CHECK( raise( &c, 0x50000018, 4, 3 ) == STATUS_SUCCESS );
    check_packet( (const WCHAR *)u"", (const WCHAR *)u"", MB_OK );

    /* the high timeout half of a pointer-sized slot is ignored */
    setup( &c, text, caption, MB_OK, 0 );
    c.params[3] = ~(ULONG_PTR)0;
    CHECK( raise( &c, 0x50000018, 4, 3 ) == STATUS_SUCCESS );

    /* SEM_FAILCRITICALERRORS is overridden by 0x10000000 */
    setup( &c, text, caption, MB_OK, 0xffffffff );
    process_mode = 1;
    teb.HardErrorMode = 0x10;
    CHECK( raise( &c, 0x50000018, 4, 3 ) == STATUS_SUCCESS );
}

/* every case below must keep the old answer: STATUS_NOT_IMPLEMENTED, response untouched, no box */
#define CHECK_NOT_SHOWN(c, expr, shown) do { \
    CHECK( (expr) == STATUS_NOT_IMPLEMENTED ); \
    CHECK( (c)->response == SENTINEL ); \
    CHECK( cb.calls == (shown) ); \
    CHECK( strstr( logbuf, "fixme:ntdll:NtRaiseHardError" ) != NULL ); } while (0)

static void test_refused(void)
{
    static WCHAR long_text[HARDERROR_MAX_TEXT + 2], long_caption[HARDERROR_MAX_CAPTION + 2];
    static const WCHAR nul_text[] = { 'a', 0, 'b', 0 };
    struct call c;

    /* other statuses */
    setup( &c, text, caption, MB_OK, 0xffffffff );
    CHECK_NOT_SHOWN( &c, raise( &c, STATUS_ACCESS_VIOLATION, 4, 3 ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    CHECK_NOT_SHOWN( &c, raise( &c, 0x20000018, 4, 3 ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    CHECK_NOT_SHOWN( &c, raise( &c, 0x40000019, 4, 3 ), 0 );

    /* shutdown and unknown response options, button sets MessageBox does not have */
    setup( &c, text, caption, MB_OK, 0xffffffff );
    CHECK_NOT_SHOWN( &c, NtRaiseHardError( 0x50000018, 4, 3, (void **)c.params, OptionShutdownSystem, &c.response ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    CHECK_NOT_SHOWN( &c, NtRaiseHardError( 0x50000018, 4, 3, (void **)c.params, 7, &c.response ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    CHECK_NOT_SHOWN( &c, NtRaiseHardError( 0x50000018, 4, 3, (void **)c.params, -1, &c.response ), 0 );
    setup( &c, text, caption, 7, 0xffffffff );
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );
    setup( &c, text, caption, MB_TYPEMASK | MB_ICONERROR, 0xffffffff );
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );

    /* parameter counts and masks */
    setup( &c, text, caption, MB_OK, 0xffffffff );
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 1, 1 ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 5, 3 ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 1 ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 7 ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 0 ), 0 );

    /* bad pointers */
    setup( &c, text, caption, MB_OK, 0xffffffff );
    CHECK_NOT_SHOWN( &c, NtRaiseHardError( 0x50000018, 4, 3, NULL, OptionOk, &c.response ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    CHECK_NOT_SHOWN( &c, NtRaiseHardError( 0x50000018, 4, 3, (void **)0x1000, OptionOk, &c.response ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    c.params[0] = 0x2000;
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    c.caption.Buffer = NULL;
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    c.text.Buffer = (WCHAR *)0x3000;
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    c.text.Length += 2 * sizeof(WCHAR); /* past the readable buffer */
    c.text.MaximumLength = c.text.Length;
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );

    /* malformed strings */
    setup( &c, text, caption, MB_OK, 0xffffffff );
    c.text.Length -= 1;
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    c.caption.MaximumLength = c.caption.Length - 2;
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );
    setup( &c, nul_text, caption, MB_OK, 0xffffffff );
    set_string( &c.text, nul_text, 3 );
    add_region( nul_text, sizeof(nul_text), FALSE );
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );

    /* length limits refuse, never cut */
    for (int i = 0; i < HARDERROR_MAX_TEXT + 1; i++) long_text[i] = 0xac00;
    setup( &c, long_text, caption, MB_OK, 0xffffffff );
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );
    long_text[HARDERROR_MAX_TEXT] = 0;
    setup( &c, long_text, caption, MB_OK, 0xffffffff );
    CHECK( raise( &c, 0x50000018, 4, 3 ) == STATUS_SUCCESS );
    for (int i = 0; i < HARDERROR_MAX_CAPTION + 1; i++) long_caption[i] = 0xac00;
    setup( &c, text, long_caption, MB_OK, 0xffffffff );
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );

    /* finite timeout: not shown rather than waiting forever */
    setup( &c, text, caption, MB_OK, 5000 );
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );
    setup( &c, text, caption, MB_OK, 0 );
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );

    /* error modes without the override flag */
    setup( &c, text, caption, MB_OK, 0xffffffff );
    process_mode = 1;
    CHECK_NOT_SHOWN( &c, raise( &c, STATUS_SERVICE_NOTIFICATION, 4, 3 ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    teb.HardErrorMode = 0x10;
    CHECK_NOT_SHOWN( &c, raise( &c, STATUS_SERVICE_NOTIFICATION, 4, 3 ), 0 );

    /* user32 not ready, an older user32 without the slot, wow64 */
    setup( &c, text, caption, MB_OK, 0xffffffff );
    peb.KernelCallbackTable = NULL;
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    callback_table[NtUserServiceNotification] = NULL;
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );
    callback_table[NtUserServiceNotification] = (void *)1;
    setup( &c, text, caption, MB_OK, 0xffffffff );
    wow64 = TRUE;
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );

    /* nowhere to put the answer */
    setup( &c, text, caption, MB_OK, 0xffffffff );
    CHECK_NOT_SHOWN( &c, NtRaiseHardError( 0x50000018, 4, 3, (void **)c.params, OptionOk, NULL ), 0 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    regions[5].writable = FALSE; /* the response */
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 0 );
}

static struct call *outer;
static void response_goes_away(void) { regions[5].writable = FALSE; }
static NTSTATUS nested_status;
static HARDERROR_RESPONSE nested_response = SENTINEL;
static void raise_again(void)
{
    cb.hook = NULL; /* one level, even if the guard is broken */
    nested_status = NtRaiseHardError( 0x50000018, 4, 3, (void **)outer->params, OptionOk, &nested_response );
}

static void test_no_answer(void)
{
    static const INT bad_ids[] = { 0, -1, 8 /* IDCLOSE */, 9 /* IDHELP */, 12, 32000 /* IDTIMEOUT */ };
    struct call c;

    /* the box failed */
    setup( &c, text, caption, MB_OK, 0xffffffff );
    cb.status = STATUS_UNSUCCESSFUL;
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 1 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    cb.status = STATUS_INVALID_PARAMETER;
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 1 );

    /* answers that are not a button */
    for (unsigned int i = 0; i < ARRAY_SIZE(bad_ids); i++)
    {
        setup( &c, text, caption, MB_OK, 0xffffffff );
        cb_result = bad_ids[i];
        CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 1 );
    }

    /* malformed callback replies */
    setup( &c, text, caption, MB_OK, 0xffffffff );
    cb.ret_len = 0;
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 1 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    cb.ret_len = 8;
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 1 );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    regions[7].size = 0; /* reply not readable */
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 1 );

    /* the response became read-only while the box was up */
    setup( &c, text, caption, MB_OK, 0xffffffff );
    cb.hook = response_goes_away;
    CHECK_NOT_SHOWN( &c, raise( &c, 0x50000018, 4, 3 ), 1 );
}

static void test_reentry(void)
{
    struct call c;

    /* a second request from the box's own message loop is not shown */
    setup( &c, text, caption, MB_OK, 0xffffffff );
    add_region( &nested_response, sizeof(nested_response), TRUE );
    outer = &c;
    cb.hook = raise_again;
    CHECK( raise( &c, 0x50000018, 4, 3 ) == STATUS_SUCCESS );
    CHECK( c.response == ResponseOk );
    CHECK( cb.calls == 1 );
    CHECK( nested_status == STATUS_NOT_IMPLEMENTED );
    CHECK( nested_response == SENTINEL );

    /* released afterwards, also after a failed box */
    setup( &c, text, caption, MB_OK, 0xffffffff );
    cb.status = STATUS_UNSUCCESSFUL;
    CHECK( raise( &c, 0x50000018, 4, 3 ) == STATUS_NOT_IMPLEMENTED );
    setup( &c, text, caption, MB_OK, 0xffffffff );
    CHECK( raise( &c, 0x50000018, 4, 3 ) == STATUS_SUCCESS );
    CHECK( service_notification_active == 0 );
}

static void test_trace(void)
{
    static WCHAR long_text[400], decoded[HARDERROR_MAX_TEXT + 64];
    static const WCHAR tail[] = u"TAIL-ID-93E1";
    struct call c;
    size_t n, len;

    /* opt-in channel shows text and caption, also for a box that is not shown */
    trace_on = TRUE;
    setup( &c, text, caption, MB_OK | MB_ICONERROR, 5000 );
    CHECK( raise( &c, 0x50000018, 4, 3 ) == STATUS_NOT_IMPLEMENTED );
    CHECK( strstr( logbuf, "trace:harderror:" ) && strstr( logbuf, "style 0x10 timeout 0x1388" ));
    n = decode_trace( "text", decoded, ARRAY_SIZE(decoded) );
    CHECK( n == wlen( text ) && !memcmp( decoded, text, n * sizeof(WCHAR) ));
    n = decode_trace( "caption", decoded, ARRAY_SIZE(decoded) );
    CHECK( n == wlen( caption ) && !memcmp( decoded, caption, n * sizeof(WCHAR) ));

    /* long Korean text is printed in pieces, nothing lost up to the last identifier */
    for (len = 0; len < 330; len++) long_text[len] = 0xac00 + len; /* 가 ... */
    memcpy( long_text + len, tail, sizeof(tail) );
    len += ARRAY_SIZE(tail) - 1;
    setup( &c, long_text, caption, MB_OK, 0xffffffff );
    CHECK( raise( &c, 0x50000018, 4, 3 ) == STATUS_SUCCESS );
    CHECK( strstr( logbuf, "TAIL-ID-93E1" ) != NULL );
    n = decode_trace( "text", decoded, ARRAY_SIZE(decoded) );
    CHECK( n == len && !memcmp( decoded, long_text, n * sizeof(WCHAR) ));

    /* refused input is not traced */
    setup( &c, text, caption, MB_OK, 0xffffffff );
    c.text.Length -= 1;
    CHECK( raise( &c, 0x50000018, 4, 3 ) == STATUS_NOT_IMPLEMENTED );
    CHECK( !log_has_message() );
    trace_on = FALSE;

    /* channel off: nothing of the message anywhere, shown or not */
    setup( &c, long_text, caption, MB_OK, 5000 );
    CHECK( raise( &c, 0x50000018, 4, 3 ) == STATUS_NOT_IMPLEMENTED );
    CHECK( !log_has_message() && !strstr( logbuf, "TAIL-ID" ));
}

#endif

int main(void)
{
#ifdef PATCHED
    callback_table[NtUserServiceNotification] = (void *)1;
    test_shown();
    test_refused();
    test_no_answer();
    test_reentry();
    test_trace();
#else
    test_stub();
#endif
    test_fixme_line();
    printf( "%s: %d checks, %d failures\n", PATCHED_NAME, checks, failures );
    return failures != 0;
}
