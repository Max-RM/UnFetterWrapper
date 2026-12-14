/* kernel32arm.lib does not export these; MSVC provides them as intrinsics.
 * win32_compat.h declares them as imports, so give the linker a definition. */
typedef long LONG;
LONG _InterlockedIncrement(LONG volatile *);
LONG _InterlockedDecrement(LONG volatile *);
LONG _InterlockedExchange(LONG volatile *, LONG);

LONG __stdcall InterlockedIncrement(LONG volatile *p)
{
    return _InterlockedIncrement(p);
}

LONG __stdcall InterlockedDecrement(LONG volatile *p)
{
    return _InterlockedDecrement(p);
}

LONG __stdcall InterlockedExchange(LONG volatile *p, LONG v)
{
    return _InterlockedExchange(p, v);
}
