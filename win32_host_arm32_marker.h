/* Both hosts set the working directory to the game folder before creating the window.
 * The optional UTF-8 marker only supplies a display name, never a game profile. */
static LPCWSTR unfetter_window_title(LPCWSTR fallback)
{
    static wchar_t title[160];
    char bytes[512];
    DWORD size, start, end;
    int count;
    HANDLE file = CreateFileW(L".UnFetterWrapper", 0x80000000u, 7, NULL, 3, 0x80, NULL);
    if (file == INVALID_HANDLE_VALUE) return fallback;
    if (!ReadFile(file, bytes, sizeof(bytes), &size, NULL)) size = 0;
    CloseHandle(file);
    start = size >= 3 && (BYTE)bytes[0] == 0xef && (BYTE)bytes[1] == 0xbb && (BYTE)bytes[2] == 0xbf ? 3 : 0;
    for (end = start; end < size && bytes[end] != '\r' && bytes[end] != '\n'; ++end)
        if ((BYTE)bytes[end] < 32) return fallback;
    if (end == sizeof(bytes) || end == start) return fallback;
    count = MultiByteToWideChar(65001, 8, bytes + start, (int)(end - start), title, 128);
    if (!count) return fallback;
    title[count] = 0;
    return lstrcatW(title, L" (UnFetterWrapper)");
}
