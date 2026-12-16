// 게임 종료 뒤 전용 Connect에만 세션 종료 의사를 묻는다. 거부 또는 무응답이면 취소한다.
#include <windows.h>
#include <tlhelp32.h>
#include <wchar.h>

static DWORD target;
static HWND agreed[128];
static unsigned count, refused, stalled;

static BOOL CALLBACK query(HWND window, LPARAM unused)
{
    DWORD pid;
    if (!GetWindowThreadProcessId(window, &pid) || pid != target) return TRUE;
    DWORD_PTR accepted = 0;
    if (count == ARRAYSIZE(agreed) ||
        !SendMessageTimeoutW(window, WM_QUERYENDSESSION, 0, ENDSESSION_CLOSEAPP,
                             SMTO_ABORTIFHUNG | SMTO_BLOCK, 2000, &accepted))
        ++stalled;
    else if (!accepted) ++refused;
    else agreed[count++] = window;
    return !stalled && !refused;
}

int main(int argc, char **argv)
{
    BOOL finish = argc == 2 && !strcmp(argv[1], "--finish");
    if (argc != 1 && !finish) return 1;
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    PROCESSENTRY32W p = {.dwSize = sizeof(p)};
    if (snap == INVALID_HANDLE_VALUE || !Process32FirstW(snap, &p)) return 1;
    do {
        if (!_wcsnicmp(p.szExeFile, L"TheCrewMotorfest", 16)) return 2;
        if (!_wcsicmp(p.szExeFile, L"upc.exe")) {
            if (target) return 3;
            target = p.th32ProcessID;
        }
    } while (Process32NextW(snap, &p));
    CloseHandle(snap);
    if (!target) return 4;
    DWORD access = SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION;
    HANDLE app = OpenProcess(access | (finish ? PROCESS_TERMINATE : 0), FALSE, target);
    WCHAR name[MAX_PATH];
    DWORD len = MAX_PATH;
    if (!app || !QueryFullProcessImageNameW(app, 0, name, &len) ||
        _wcsicmp(name, L"C:\\Program Files (x86)\\Ubisoft\\Ubisoft Game Launcher\\upc.exe")) return 5;
    BOOL complete = EnumWindows(query, 0);
    for (unsigned i = 0; i < count; ++i) {
        DWORD pid;
        if (!GetWindowThreadProcessId(agreed[i], &pid) || pid != target ||
            !SendMessageTimeoutW(agreed[i], WM_ENDSESSION, complete, ENDSESSION_CLOSEAPP,
                                 SMTO_ABORTIFHUNG | SMTO_BLOCK, 3000, NULL))
            ++stalled;
    }
    if (stalled) return 9;
    if (refused) return 10;
    if (!complete || !count) return 6;
    DWORD status = WaitForSingleObject(app, finish ? 0 : 30000);
    if (status == WAIT_OBJECT_0) return 0;
    if (status != WAIT_TIMEOUT) return 11;
    if (!finish) return 8;
    if (!TerminateProcess(app, 0)) return 13;
    return WaitForSingleObject(app, 10000) == WAIT_OBJECT_0 ? 12 : 14;
}
