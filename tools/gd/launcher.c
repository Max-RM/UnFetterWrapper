/* The host runs on the initial thread, outside the loader lock. */
#include <windows.h>

__declspec(dllimport) void UnFetterRun(void);

void mainCRTStartup(void) {
    wchar_t dir[MAX_PATH];
    DWORD n = GetModuleFileNameW(NULL, dir, MAX_PATH);
    if (!n || n >= MAX_PATH) ExitProcess(1);
    while (n && dir[n-1] != L'\\') --n;
    dir[n] = 0;
    if (!SetCurrentDirectoryW(dir)) ExitProcess(1);
    UnFetterRun();
    ExitProcess(0);
}
