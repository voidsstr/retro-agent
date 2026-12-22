/* SPDX-License-Identifier: MIT */
/*
 * mem.c - the four mem* functions gcc may emit, the heap wrappers and the string helpers
 * (WP0). Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * mglx links no C runtime (plan section 5.2). gcc still emits calls to memcpy, memset,
 * memmove and memcmp for struct copies and large initialisers, so the DLL build supplies
 * them here. They are written so that gcc cannot turn their own loops back into calls to
 * themselves (the optimize attribute below; the build test checks the disassembly).
 *
 * The heap wrappers keep an 8-byte header with the block's size, so that mgl_stats can
 * report the bytes held and the peak at every summary.
 *
 * On the host (the native tests) the heap is malloc and the mem* functions are the C
 * library's; the string helpers are the same code in both.
 */
#ifdef _WIN32
#  define MGL_WIN32_GLUE
#endif
#include "mgl.h"

#ifndef _WIN32
#  include <stdlib.h>
#endif

#define MGL_MEM_HDR 8u

/* ---- the C runtime functions (DLL build only) ------------------------------------------ */
#ifdef _WIN32
#define MGL_NOLOOPCALL __attribute__((__optimize__("no-tree-loop-distribute-patterns")))

MGL_NOLOOPCALL void *memcpy(void *dst, const void *src, size_t n)
{
    void *d = dst;
    const void *s = src;
    size_t c = n >> 2;
    __asm__ volatile("rep movsl" : "+D"(d), "+S"(s), "+c"(c) : : "memory");
    c = n & 3;
    __asm__ volatile("rep movsb" : "+D"(d), "+S"(s), "+c"(c) : : "memory");
    return dst;
}

MGL_NOLOOPCALL void *memset(void *dst, int value, size_t n)
{
    void *d = dst;
    size_t c = n >> 2;
    unsigned int v = (unsigned char)value;
    v |= v << 8;
    v |= v << 16;
    __asm__ volatile("rep stosl" : "+D"(d), "+c"(c) : "a"(v) : "memory");
    c = n & 3;
    __asm__ volatile("rep stosb" : "+D"(d), "+c"(c) : "a"(v) : "memory");
    return dst;
}

MGL_NOLOOPCALL void *memmove(void *dst, const void *src, size_t n)
{
    unsigned char *d = (unsigned char *)dst;
    const unsigned char *s = (const unsigned char *)src;
    if (d <= s || d >= s + n)
        return memcpy(dst, src, n);
    /* overlapping with dst above src: copy from the end, one byte at a time (rare) */
    d += n - 1;
    s += n - 1;
    __asm__ volatile("std\n\trep movsb\n\tcld" : "+D"(d), "+S"(s), "+c"(n) : : "memory", "cc");
    return dst;
}

MGL_NOLOOPCALL int memcmp(const void *a, const void *b, size_t n)
{
    const unsigned char *p = (const unsigned char *)a, *q = (const unsigned char *)b;
    for (; n; n--, p++, q++)
        if (*p != *q)
            return (int)*p - (int)*q;
    return 0;
}
#endif /* _WIN32 */

/* ---- the heap -------------------------------------------------------------------------- */
static void mem_account(long delta)
{
    mgl_stats.heap_now = (FxU32)((long)mgl_stats.heap_now + delta);
    if (mgl_stats.heap_now > mgl_stats.heap_peak)
        mgl_stats.heap_peak = mgl_stats.heap_now;
}

static void *mem_get(FxU32 bytes, int zero)
{
    unsigned char *p;
    if (bytes > 0x7fffffffu - MGL_MEM_HDR) {
        mgl_unsupported("mgl_alloc size", bytes);
        return 0;
    }
#ifdef _WIN32
    p = (unsigned char *)HeapAlloc(GetProcessHeap(), zero ? HEAP_ZERO_MEMORY : 0,
                                   bytes + MGL_MEM_HDR);
#else
    p = (unsigned char *)(zero ? calloc(1, bytes + MGL_MEM_HDR) : malloc(bytes + MGL_MEM_HDR));
#endif
    if (!p) {
        mgl_log("!!! out of memory: %u bytes (%u held)", bytes, mgl_stats.heap_now);
        return 0;
    }
    *(FxU32 *)p = bytes;
    mem_account((long)bytes);
    return p + MGL_MEM_HDR;
}

void *mgl_alloc(FxU32 bytes)
{
    return mem_get(bytes, 0);
}

void *mgl_zalloc(FxU32 bytes)
{
    return mem_get(bytes, 1);
}

void mgl_free(void *ptr)
{
    unsigned char *p;
    if (!ptr)
        return;
    p = (unsigned char *)ptr - MGL_MEM_HDR;
    mem_account(-(long)*(FxU32 *)p);
#ifdef _WIN32
    HeapFree(GetProcessHeap(), 0, p);
#else
    free(p);
#endif
}

/* ---- strings ----------------------------------------------------------------------------- */
int mgl_strlen(const char *s)
{
    int n = 0;
    if (s)
        while (s[n])
            n++;
    return n;
}

int mgl_strcmp(const char *a, const char *b)
{
    const unsigned char *p = (const unsigned char *)a, *q = (const unsigned char *)b;
    for (; *p && *p == *q; p++, q++)
        ;
    return (int)*p - (int)*q;
}

int mgl_stricmp(const char *a, const char *b)
{
    const unsigned char *p = (const unsigned char *)a, *q = (const unsigned char *)b;
    for (;; p++, q++) {
        int x = *p, y = *q;
        if (x >= 'A' && x <= 'Z')
            x += 'a' - 'A';
        if (y >= 'A' && y <= 'Z')
            y += 'a' - 'A';
        if (x != y || !x)
            return x - y;
    }
}

int mgl_strcpyn(char *dst, int cap, const char *src)
{
    int n = 0;
    if (cap <= 0)
        return 0;
    if (src)
        for (; src[n] && n < cap - 1; n++)
            dst[n] = src[n];
    dst[n] = 0;
    return n;
}
