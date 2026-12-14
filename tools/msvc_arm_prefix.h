/* Force-included only by the MSVC ARM cl.exe build.  clang does not see this file.
 * On ARM32, thiscall/fastcall are the ordinary AAPCS, so dropping the attributes
 * does not change the calls the host makes into the game. */
#ifndef MSVC_ARM_PREFIX_H
#define MSVC_ARM_PREFIX_H
#ifdef _MSC_VER
#include <intrin.h>
#define __builtin_offsetof(t, m) ((unsigned)&((t *)0)->m)
typedef char *msvc_arm_va_list;
#define __builtin_va_list msvc_arm_va_list
#define __builtin_va_start(ap, last) ((void)((ap) = (msvc_arm_va_list)(&(last)) + sizeof(last)))
#define __builtin_va_end(ap) ((void)((ap) = 0))
#define __builtin_va_arg(ap, type) (*(type *)(((ap) += sizeof(type)) - sizeof(type)))
#define __builtin_return_address(n) _ReturnAddress()
#define __builtin_frame_address(n) ((void *)0)
#define __builtin_choose_expr(c, a, b) (a)
#define __builtin_types_compatible_p(a, b) 1
#define __typeof__(x) void
#define __attribute__(x)
#define __sync_synchronize() __dmb(0xF)
#define __sync_val_compare_and_swap(p, oldv, newv) \
    _InterlockedCompareExchange((long volatile *)(p), (long)(newv), (long)(oldv))
#define __sync_bool_compare_and_swap(p, oldv, newv) \
    (_InterlockedCompareExchange((long volatile *)(p), (long)(newv), (long)(oldv)) == (long)(oldv))
#define __sync_add_and_fetch(p, v) \
    (_InterlockedExchangeAdd((long volatile *)(p), (long)(v)) + (long)(v))
#define __ATOMIC_RELAXED 0
#define __ATOMIC_CONSUME 1
#define __ATOMIC_ACQUIRE 2
#define __ATOMIC_RELEASE 3
#define __ATOMIC_ACQ_REL 4
#define __ATOMIC_SEQ_CST 5
#define __atomic_load_n(p, o) (*(p))
#define __atomic_store_n(p, v, o) ((void)(*(p) = (v)))
#define __atomic_exchange_n(p, v, o) _InterlockedExchange((long volatile *)(p), (long)(v))
#define __atomic_add_fetch(p, v, o) (_InterlockedExchangeAdd((long volatile *)(p), (long)(v)) + (long)(v))
#define __atomic_sub_fetch(p, v, o) (_InterlockedExchangeAdd((long volatile *)(p), (long)-(v)) - (long)(v))
#endif
#endif
