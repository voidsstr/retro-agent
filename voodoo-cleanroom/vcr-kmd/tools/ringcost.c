/* ringcost.c - what a shadow FIFO's mirror costs the CPU: writing it, and copying it out.
 * Clean-room lane, V5 6000 on .124, 2026-12-22. Ours (MIT). No Glide, no 3dfx code, no driver.
 *
 * P0 of voodoo-cleanroom/docs/research/v5-1222/shadow-fifo.md (sec. 9.2's P0 row; sec. 3.1, 3.3-3.5):
 *  - the WRITE cost: one frame of RtCW-sized packets (~700 KB, ringcost_logic.h) written with 32-bit
 *    mov stores - as the h5 C writers build a packet - into
 *      base_16k   a 16 KB ring: L1-resident, the no-miss reference every other ring is read against
 *      plain_64k  VirtualAlloc, 64 KB
 *      alias_64k  one view of a 64 KB page-file section (the aliased mirror's own footprint)
 *      plain_1m   VirtualAlloc, 1 MB: the mirror of sec. 3.1 (larger than the K7's L2: every line misses)
 *      alias_1m   one 64 KB section mapped 16 times back to back over 1 MB (sec. 3.5's aliased mirror,
 *                 built as it says: reserve 1 MB to find a range, release it, map the views there)
 *    each cold (the caches emptied before the frame), warm (the frame before it written untimed) and
 *    polluted (warm, plus other work after every packet: a read-modify-write of --pollute bytes of a
 *    4 MB buffer for every byte of the packet - a stand-in for the ICD's own memory traffic [I]);
 *    each without PREFETCHW, with it at every packet start over the next --pfw-dist bytes (sec. 3.5's
 *    hook), and with it every 64-byte block --pfw-dist ahead (the most it can do) - PREFETCHW only when
 *    CPUID says it exists. Both rings get a 17th/2nd view (aliased) or a committed tail (plain), so a
 *    prefetch past the end lands on mapped memory.
 *  - the COPY-OUT's issue cost: whole lines from a warm 64 KB source into a destination, by 32-bit
 *    mov (16 loads + 16 stores a line) and by MMX movq (8 + 8, then FEMMS - or EMMS without 3DNow!),
 *    in slices of 64, 896 (the default slice) and 4096 bytes. Destinations: a cached 16 KB buffer
 *    (the issue cost alone), uncached (PAGE_NOCACHE) and write-combined (PAGE_WRITECOMBINE) when
 *    VirtualAlloc grants it - the card's FIFO is write-combined, and user mode cannot map the card
 *    itself. A destination's attribute is checked by VirtualQuery and by timing reads from it; one
 *    VirtualAlloc refuses is reported with its error, never replaced by another.
 *  - RDTSC's own cost, and a stand-in for a trickle site's fast path (RDTSC + the policy's
 *    arithmetic of sec. 5.2) - NOT P1's code, which does not exist yet.
 *
 * Output: JSON lines (--out, default ringcost.jsonl): one "header" (CPUID raw and decoded, the TSC
 * calibrated against QueryPerformanceCounter, the OS, every allocation and what it got), one line a
 * measurement, then "end". Each line is flushed as written: a run that dies leaves what it measured
 * and no "end" line, which rcstep.py read refuses. Stdout carries a short summary only.
 *
 *   ringcost.exe [--out FILE] [--reps N] [--pollute N] [--pfw-dist B] [--seed N] [--quick]
 *
 * Build (perf_1222/ringcost/build.sh): i686-w64-mingw32-gcc -O2 -Wall -Wextra -march=i586 ... -static.
 * -march=i586: no SSE2 (the Athlon XP has none) and no compiler-chosen MMX; MMX, PREFETCHW and FEMMS
 * appear only in inline asm, each behind its CPUID bit. Exit: 0 every measurement ran; 1 a required
 * allocation failed (the lines say which); 2 bad arguments or the output could not be opened.
 */
#define __USE_MINGW_ANSI_STDIO 1   /* printf from mingw's own static code: XP's msvcrt.dll has no %ll */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "ringcost_logic.h"

#ifndef PAGE_WRITECOMBINE
#define PAGE_WRITECOMBINE 0x400
#endif

#define RC_VERSION "1"
#ifndef RC_SRC_MD5
#define RC_SRC_MD5 "unknown"   /* build.sh passes the md5 of ringcost.c + ringcost_logic.h: no date in the exe,
                                  so a rebuild of the same sources is byte-identical */
#endif
#define KB 1024u
#define MB (1024u * 1024u)
#define FRAME_BYTES 699926u          /* RtCW's bytes a frame (shadow-fifo.md sec. 7.2) */
#define MAX_PACKETS 8192
#define MAX_REPS 64
#define EVICT_BYTES (4u * MB)
#define POLLUTE_BYTES (4u * MB)
#define TAIL_BYTES (64u * KB)       /* a plain ring's committed tail, for prefetches past its end */

static FILE *g_out;
static int g_lines;
static rc_cpu g_cpu;
static double g_hz;

static void emit(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void emit(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vfprintf(g_out, fmt, ap);
    va_end(ap);
    fputc('\n', g_out);
    fflush(g_out);
    g_lines++;
}

static inline uint64_t rdtsc(void)
{
    uint32_t lo, hi;
    __asm__ __volatile__("rdtsc" : "=a"(lo), "=d"(hi));
    return ((uint64_t)hi << 32) | lo;
}

static void cpuid(uint32_t leaf, uint32_t r[4])
{
    __asm__ __volatile__("cpuid" : "=a"(r[0]), "=b"(r[1]), "=c"(r[2]), "=d"(r[3]) : "a"(leaf), "c"(0));
}

/* ---- the store loops (inline asm: what is measured must not depend on the compiler) ---------- */
/* ndw dwords at p: 16 mov stores a 64-byte block, then single dwords */
static __attribute__((noinline)) void wr_mov(uint32_t *p, uint32_t ndw)
{
    uint32_t nblk = ndw >> 4, rest = ndw & 15, v = 0x5A5A1234u;
    if (nblk)
        __asm__ __volatile__(
            "1:\n\t"
            "movl %2,0(%0)\n\tmovl %2,4(%0)\n\tmovl %2,8(%0)\n\tmovl %2,12(%0)\n\t"
            "movl %2,16(%0)\n\tmovl %2,20(%0)\n\tmovl %2,24(%0)\n\tmovl %2,28(%0)\n\t"
            "movl %2,32(%0)\n\tmovl %2,36(%0)\n\tmovl %2,40(%0)\n\tmovl %2,44(%0)\n\t"
            "movl %2,48(%0)\n\tmovl %2,52(%0)\n\tmovl %2,56(%0)\n\tmovl %2,60(%0)\n\t"
            "addl $64,%0\n\t"
            "decl %1\n\t"
            "jnz 1b"
            : "+r"(p), "+r"(nblk) : "r"(v) : "memory", "cc");
    while (rest--) {
        __asm__ __volatile__("movl %1,(%0)" : : "r"(p), "r"(v) : "memory");
        p++;
    }
}

/* the same, with PREFETCHW dist bytes ahead at every block (only when the CPU has it) */
static __attribute__((noinline)) void wr_mov_pfw(uint32_t *p, uint32_t ndw, uint32_t dist)
{
    uint32_t nblk = ndw >> 4, rest = ndw & 15, v = 0x5A5A1234u;
    if (nblk)
        __asm__ __volatile__(
            "1:\n\t"
            "prefetchw (%0,%3)\n\t"
            "movl %2,0(%0)\n\tmovl %2,4(%0)\n\tmovl %2,8(%0)\n\tmovl %2,12(%0)\n\t"
            "movl %2,16(%0)\n\tmovl %2,20(%0)\n\tmovl %2,24(%0)\n\tmovl %2,28(%0)\n\t"
            "movl %2,32(%0)\n\tmovl %2,36(%0)\n\tmovl %2,40(%0)\n\tmovl %2,44(%0)\n\t"
            "movl %2,48(%0)\n\tmovl %2,52(%0)\n\tmovl %2,56(%0)\n\tmovl %2,60(%0)\n\t"
            "addl $64,%0\n\t"
            "decl %1\n\t"
            "jnz 1b"
            : "+r"(p), "+r"(nblk) : "r"(v), "r"(dist) : "memory", "cc");
    while (rest--) {
        __asm__ __volatile__("movl %1,(%0)" : : "r"(p), "r"(v) : "memory");
        p++;
    }
}

static inline void pfw_line(const void *p)
{
    __asm__ __volatile__("prefetchw (%0)" : : "r"(p));
}

/* copy nlines 64-byte lines: 16 x (load, store) with two registers in flight */
static void cp_mov(void *dst, const void *src, uint32_t nlines)
{
    uint32_t a, b;
    __asm__ __volatile__(
        "1:\n\t"
        "movl 0(%2),%0\n\tmovl 4(%2),%1\n\tmovl %0,0(%3)\n\tmovl %1,4(%3)\n\t"
        "movl 8(%2),%0\n\tmovl 12(%2),%1\n\tmovl %0,8(%3)\n\tmovl %1,12(%3)\n\t"
        "movl 16(%2),%0\n\tmovl 20(%2),%1\n\tmovl %0,16(%3)\n\tmovl %1,20(%3)\n\t"
        "movl 24(%2),%0\n\tmovl 28(%2),%1\n\tmovl %0,24(%3)\n\tmovl %1,28(%3)\n\t"
        "movl 32(%2),%0\n\tmovl 36(%2),%1\n\tmovl %0,32(%3)\n\tmovl %1,36(%3)\n\t"
        "movl 40(%2),%0\n\tmovl 44(%2),%1\n\tmovl %0,40(%3)\n\tmovl %1,44(%3)\n\t"
        "movl 48(%2),%0\n\tmovl 52(%2),%1\n\tmovl %0,48(%3)\n\tmovl %1,52(%3)\n\t"
        "movl 56(%2),%0\n\tmovl 60(%2),%1\n\tmovl %0,56(%3)\n\tmovl %1,60(%3)\n\t"
        "addl $64,%2\n\t"
        "addl $64,%3\n\t"
        "decl %4\n\t"
        "jnz 1b"
        : "=&r"(a), "=&r"(b), "+r"(src), "+r"(dst), "+r"(nlines) : : "memory", "cc");
}

/* copy nlines lines with MMX movq, 8 loads then 8 stores a line (MMX only; the caller ends with
 * mmx_done(), FEMMS or EMMS, after each slice as the copy-out would) */
static __attribute__((noinline)) void cp_movq(void *dst, const void *src, uint32_t nlines)
{
    __asm__ __volatile__(
        "1:\n\t"
        "movq 0(%1),%%mm0\n\tmovq 8(%1),%%mm1\n\tmovq 16(%1),%%mm2\n\tmovq 24(%1),%%mm3\n\t"
        "movq 32(%1),%%mm4\n\tmovq 40(%1),%%mm5\n\tmovq 48(%1),%%mm6\n\tmovq 56(%1),%%mm7\n\t"
        "movq %%mm0,0(%0)\n\tmovq %%mm1,8(%0)\n\tmovq %%mm2,16(%0)\n\tmovq %%mm3,24(%0)\n\t"
        "movq %%mm4,32(%0)\n\tmovq %%mm5,40(%0)\n\tmovq %%mm6,48(%0)\n\tmovq %%mm7,56(%0)\n\t"
        "addl $64,%1\n\t"
        "addl $64,%0\n\t"
        "decl %2\n\t"
        "jnz 1b"
        : "+r"(dst), "+r"(src), "+r"(nlines) : : "memory", "cc");
}
/* (No MMX clobbers: -march=i586 has no MMX for GCC to name. The MMX registers are the x87 stack, which
 *  the i386 ABI empties at every call - so cp_movq and mmx_done stay noinline, and every caller calls
 *  mmx_done() straight after cp_movq with no floating point between.) */

static __attribute__((noinline)) void mmx_done(void)
{
    if (g_cpu.femms)
        __asm__ __volatile__("femms" : : : "memory");
    else
        __asm__ __volatile__("emms" : : : "memory");
}

/* one load a line over nlines lines: the cycles a load from this memory takes */
static uint64_t read_lines(const volatile uint8_t *p, uint32_t nlines)
{
    uint64_t t0 = rdtsc();
    uint32_t i, sink = 0;
    for (i = 0; i < nlines; i++)
        sink += *(const volatile uint32_t *)(p + (size_t)i * 64);
    (void)sink;
    return rdtsc() - t0;
}

/* ---- memory ------------------------------------------------------------------------------- */
typedef struct {
    const char *name;
    uint8_t *base;           /* where the ring starts */
    uint32_t size;           /* the ring's size: packets wrap inside it */
    int aliased, views;      /* views: mapped views of the section (aliased), incl. the guard view */
    HANDLE section;
    int ok;
    DWORD err;
    char how[160];
} ring_t;

static void ring_plain(ring_t *r, const char *name, uint32_t size)
{
    memset(r, 0, sizeof(*r));
    r->name = name;
    r->size = size;
    r->base = VirtualAlloc(NULL, size + TAIL_BYTES, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    r->ok = r->base != NULL;
    r->err = r->ok ? 0 : GetLastError();
    snprintf(r->how, sizeof(r->how), "VirtualAlloc %u KB + a %u KB committed tail, PAGE_READWRITE",
             size / KB, TAIL_BYTES / KB);
}

/* sec. 3.5: one 64 KB page-file section, mapped (size / 64 KB) + 1 times back to back - the extra
 * view aliases the first, so an access just past the end is the wrap target's own line. XP cannot
 * map a view into reserved memory: reserve the range to find it, release it, map there; a view
 * that fails (something took part of the range) unmaps them all and tries another range. */
static void ring_alias(ring_t *r, const char *name, uint32_t size)
{
    uint32_t nview = size / (64 * KB) + 1, i;
    int attempt;
    memset(r, 0, sizeof(*r));
    r->name = name;
    r->size = size;
    r->aliased = 1;
    r->section = CreateFileMappingA(INVALID_HANDLE_VALUE, NULL, PAGE_READWRITE, 0, 64 * KB, NULL);
    if (!r->section) {
        r->err = GetLastError();
        snprintf(r->how, sizeof(r->how), "CreateFileMapping 64 KB failed");
        return;
    }
    for (attempt = 0; attempt < 16 && !r->ok; attempt++) {
        uint8_t *va = VirtualAlloc(NULL, nview * 64 * KB, MEM_RESERVE, PAGE_NOACCESS);
        if (!va) {
            r->err = GetLastError();
            break;
        }
        VirtualFree(va, 0, MEM_RELEASE);
        for (i = 0; i < nview; i++) {
            void *v = MapViewOfFileEx(r->section, FILE_MAP_WRITE, 0, 0, 64 * KB, va + (size_t)i * 64 * KB);
            if (v != va + (size_t)i * 64 * KB) {
                r->err = GetLastError();
                if (v)
                    UnmapViewOfFile(v);
                while (i--)
                    UnmapViewOfFile(va + (size_t)i * 64 * KB);
                break;
            }
        }
        if (i == nview) {
            r->base = va;
            r->views = (int)nview;
            r->ok = 1;
            r->err = 0;
        }
    }
    if (r->ok) {   /* prove the aliasing: a store through the first view reads back through the last */
        volatile uint32_t *a = (volatile uint32_t *)r->base;
        volatile uint32_t *z = (volatile uint32_t *)(r->base + (size_t)(nview - 1) * 64 * KB);
        a[1] = 0xA11A5ED1u;
        if (z[1] != 0xA11A5ED1u) {
            r->ok = 0;
            r->err = 0;
            snprintf(r->how, sizeof(r->how), "the views do NOT alias (a store through view 0 did not read back"
                     " through view %u)", nview - 1);
            return;
        }
    }
    snprintf(r->how, sizeof(r->how), "a 64 KB page-file section mapped %u times back to back (%s%u views "
             "+ 1 guard view aliasing the first)", nview, r->ok ? "" : "FAILED: ", nview - 1);
}

typedef struct {
    const char *name;
    DWORD protect;
    uint8_t *p;
    uint32_t size;
    int ok;
    DWORD err, got_protect;
    double read_cpl;          /* cycles a load (one a line), after a first touch */
    double ratio;             /* read_cpl over the cached destination's */
    int in_force;             /* the attribute asked for is really there: granted, and its reads not cached */
} dst_t;

static void dst_alloc(dst_t *d, const char *name, uint32_t size, DWORD protect)
{
    MEMORY_BASIC_INFORMATION mbi;
    memset(d, 0, sizeof(*d));
    d->name = name;
    d->size = size;
    d->protect = protect;
    d->p = VirtualAlloc(NULL, size, MEM_RESERVE | MEM_COMMIT, protect);
    d->ok = d->p != NULL;
    d->err = d->ok ? 0 : GetLastError();
    if (d->ok && VirtualQuery(d->p, &mbi, sizeof(mbi)) == sizeof(mbi))
        d->got_protect = mbi.Protect;
    if (d->ok) {
        uint32_t i;
        uint64_t t;
        for (i = 0; i < size; i += 4)
            *(volatile uint32_t *)(d->p + i) = 0;
        read_lines(d->p, size / 64);            /* first touch */
        t = read_lines(d->p, size / 64);
        d->read_cpl = (double)t / (double)(size / 64);
    }
}

/* ---- the frame ------------------------------------------------------------------------------ */
static uint32_t g_pk[MAX_PACKETS];
static size_t g_npk;
static uint8_t *g_evict, *g_pollute;
static uint32_t g_pollute_pos;

static void evict_caches(void)
{
    uint32_t i;
    for (i = 0; i < EVICT_BYTES; i += 64) {
        volatile uint32_t *q = (volatile uint32_t *)(g_evict + i);
        *q = *q + 1;
    }
}

static void pollute(uint32_t bytes)
{
    uint32_t i;
    for (i = 0; i < bytes; i += 64) {
        volatile uint32_t *q = (volatile uint32_t *)(g_pollute + g_pollute_pos);
        *q = *q + 1;
        g_pollute_pos += 64;
        if (g_pollute_pos >= POLLUTE_BYTES)
            g_pollute_pos = 0;
    }
}

enum { PFW_NONE, PFW_HOOK, PFW_BLOCK };
static const char *pfw_name[] = { "none", "hook", "block" };

/* one frame of packets into ring r from *pos; returns its cycles */
static __attribute__((noinline)) uint64_t write_frame(ring_t *r, uint32_t *pos, int pfw, uint32_t dist,
                                                      uint32_t pollute_x)
{
    uint64_t t0, t1;
    size_t k;
    uint32_t p = *pos;
    t0 = rdtsc();
    for (k = 0; k < g_npk; k++) {
        uint32_t b = g_pk[k];
        p = rc_place(p, b, r->size);
        if (pfw == PFW_HOOK) {   /* sec. 3.5: the hook prefetches the lines just past fifoPtr */
            uint32_t o;
            for (o = 0; o < dist; o += 64) {
                uint32_t a = p + o;
                if (a >= r->size)
                    a -= r->size;
                pfw_line(r->base + a);
            }
        }
        if (pfw == PFW_BLOCK)
            wr_mov_pfw((uint32_t *)(r->base + p), b >> 2, dist);
        else
            wr_mov((uint32_t *)(r->base + p), b >> 2);
        p += b;
        if (pollute_x)
            pollute(b * pollute_x);
    }
    t1 = rdtsc();
    *pos = p;
    return t1 - t0;
}

static const char *temp_name[] = { "warm", "cold", "polluted" };

static void measure_write(ring_t *r, int temp, int pfw, uint32_t dist, int reps, uint32_t pollute_x)
{
    uint64_t c[MAX_REPS], cmin = ~0ull, cmax = 0, med;
    uint32_t pos = 0, px = temp == 2 ? pollute_x : 0;
    int i;
    write_frame(r, &pos, pfw, dist, px);                    /* untimed: settles the pages and the TLB */
    for (i = 0; i < reps; i++) {
        Sleep(1);                                           /* the box's other threads get the CPU */
        if (temp == 1)
            evict_caches();
        c[i] = write_frame(r, &pos, pfw, dist, px);
        if (c[i] < cmin) cmin = c[i];
        if (c[i] > cmax) cmax = c[i];
    }
    med = rc_median_u64(c, (size_t)reps);
    emit("{\"type\":\"write\",\"ring\":\"%s\",\"ring_bytes\":%u,\"aliased\":%s,\"temp\":\"%s\",\"store\":\"mov\","
         "\"pfw\":\"%s\",\"pfw_dist\":%u,\"pollute_x\":%u,\"frame_bytes\":%u,\"packets\":%u,\"reps\":%d,"
         "\"cycles_min\":%llu,\"cycles_med\":%llu,\"cycles_max\":%llu,\"cpb_med\":%.4f,\"ms_med\":%.4f}",
         r->name, r->size, r->aliased ? "true" : "false", temp_name[temp], pfw_name[pfw],
         pfw == PFW_NONE ? 0 : dist, px, (unsigned)(FRAME_BYTES & ~3u), (unsigned)g_npk, reps,
         (unsigned long long)cmin, (unsigned long long)med, (unsigned long long)cmax,
         (double)med / (double)(FRAME_BYTES & ~3u), (double)med / g_hz * 1e3);
}

/* the copy-out: `total` bytes in slices of `slice` from a warm 64 KB source into d */
static void measure_copy(dst_t *d, uint8_t *src, const char *insn, uint32_t slice, int reps)
{
    uint64_t c[MAX_REPS], cmin = ~0ull, med;
    uint32_t total = 64 * KB, nsl = total / slice, i, so, doff;
    int r, mmx = insn[3] == 'q';
    for (r = -1; r < reps; r++) {                           /* r = -1: untimed, warms the source */
        uint64_t t0, t;
        if (r >= 0)
            Sleep(1);
        so = 0;
        doff = 0;
        t0 = rdtsc();
        for (i = 0; i < nsl; i++) {
            if (mmx) {
                cp_movq(d->p + doff, src + so, slice / 64);
                mmx_done();
            } else {
                cp_mov(d->p + doff, src + so, slice / 64);
            }
            so += slice;
            if (so >= 64 * KB) so = 0;
            doff += slice;
            if (doff + slice > d->size) doff = 0;
        }
        t = rdtsc() - t0;
        if (r >= 0) {
            c[r] = t;
            if (t < cmin) cmin = t;
        }
    }
    med = rc_median_u64(c, (size_t)reps);
    emit("{\"type\":\"copy\",\"dst\":\"%s\",\"dst_bytes\":%u,\"insn\":\"%s\",\"mmx_end\":\"%s\",\"slice\":%u,"
         "\"bytes\":%u,\"reps\":%d,\"cycles_min\":%llu,\"cycles_med\":%llu,\"cpb_med\":%.4f,"
         "\"mbps_med\":%.1f,\"cycles_per_slice_med\":%.1f}",
         d->name, d->size, insn, mmx ? (g_cpu.femms ? "femms" : "emms") : "none", slice, nsl * slice, reps,
         (unsigned long long)cmin, (unsigned long long)med, (double)med / (double)(nsl * slice),
         (double)(nsl * slice) / ((double)med / g_hz) / 1e6, (double)med / (double)nsl);
}

/* a stand-in for a trickle site's fast path (sec. 5.2): read the clock, age the bus model, find no
 * whole line to copy, return. NOT P1's code - it does not exist yet. */
static volatile uint32_t g_site_q = 900, g_site_back = 100;
static uint64_t g_site_last;

static __attribute__((noinline)) uint32_t site_check(void)
{
    uint64_t now = rdtsc();
    uint32_t dt = (uint32_t)(now - g_site_last), drained = (uint32_t)(((uint64_t)dt * 7520u) >> 16);  /* 230 MB/s at 2005 MHz */
    uint32_t q = g_site_q > drained ? g_site_q - drained : 0, free_, n;
    g_site_last = now;
    free_ = q < 896 ? 896 - q : 0;
    n = g_site_back < free_ ? g_site_back : free_;
    n &= ~63u;
    g_site_q = q + n;
    return n;
}

int main(int argc, char **argv)
{
    const char *out = "ringcost.jsonl";
    int reps = 9, quick = 0, i, bad_alloc = 0;
    uint32_t pollute_x = 1, dist = 512, seed = 20261222u;
    uint32_t r0[4], r1[4], rx[4], e1[4] = {0}, e5[4] = {0}, e6[4] = {0}, brand[12];
    char bstr[49], bjson[100], csd[140];
    LARGE_INTEGER qf, q0, q1;
    uint64_t t0, t1, cal[3];
    OSVERSIONINFOA osv;
    ring_t rings[5];
    dst_t dsts[3];
    uint8_t *src;
    DWORD start_ms = GetTickCount();

    for (i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--out") && i + 1 < argc) out = argv[++i];
        else if (!strcmp(argv[i], "--reps") && i + 1 < argc) reps = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--pollute") && i + 1 < argc) pollute_x = (uint32_t)atoi(argv[++i]);
        else if (!strcmp(argv[i], "--pfw-dist") && i + 1 < argc) dist = (uint32_t)atoi(argv[++i]);
        else if (!strcmp(argv[i], "--seed") && i + 1 < argc) seed = (uint32_t)strtoul(argv[++i], NULL, 0);
        else if (!strcmp(argv[i], "--quick")) quick = 1;
        else {
            fprintf(stderr, "ringcost: unknown argument %s\n", argv[i]);
            return 2;
        }
    }
    if (reps < 3 || reps > MAX_REPS || pollute_x > 8 || dist < 64 || dist > 4096 || (dist & 63)) {
        fprintf(stderr, "ringcost: --reps 3..%d, --pollute 0..8, --pfw-dist 64..4096 in whole lines\n", MAX_REPS);
        return 2;
    }
    g_out = fopen(out, "w");
    if (!g_out) {
        fprintf(stderr, "ringcost: cannot open %s\n", out);
        return 2;
    }

    /* ---- the CPU ---- */
    cpuid(0, r0);
    cpuid(1, r1);
    cpuid(0x80000000u, rx);
    if (rx[0] >= 0x80000001u && (rx[0] & 0x80000000u)) cpuid(0x80000001u, e1);
    if (rx[0] >= 0x80000005u && (rx[0] & 0x80000000u)) cpuid(0x80000005u, e5);
    if (rx[0] >= 0x80000006u && (rx[0] & 0x80000000u)) cpuid(0x80000006u, e6);
    rc_cpu_decode(&g_cpu, r0, r1, rx[0], e1, e5, e6);
    memset(bstr, 0, sizeof(bstr));
    if (g_cpu.max_ext >= 0x80000004u) {
        cpuid(0x80000002u, brand);
        cpuid(0x80000003u, brand + 4);
        cpuid(0x80000004u, brand + 8);
        memcpy(bstr, brand, 48);
    }
    rc_json_str(bjson, sizeof(bjson), bstr);

    /* ---- the TSC against QueryPerformanceCounter, three 200 ms windows ---- */
    QueryPerformanceFrequency(&qf);
    for (i = 0; i < 3; i++) {
        QueryPerformanceCounter(&q0);
        t0 = rdtsc();
        do QueryPerformanceCounter(&q1); while ((double)(q1.QuadPart - q0.QuadPart) < 0.2 * (double)qf.QuadPart);
        t1 = rdtsc();
        cal[i] = (uint64_t)((double)(t1 - t0) * (double)qf.QuadPart / (double)(q1.QuadPart - q0.QuadPart));
    }
    g_hz = (double)rc_median_u64(cal, 3);

    memset(&osv, 0, sizeof(osv));
    osv.dwOSVersionInfoSize = sizeof(osv);
    GetVersionExA(&osv);

    /* ---- memory ---- */
    g_npk = rc_packets(g_pk, MAX_PACKETS, FRAME_BYTES, seed);
    g_evict = VirtualAlloc(NULL, EVICT_BYTES, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    g_pollute = VirtualAlloc(NULL, POLLUTE_BYTES, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    src = VirtualAlloc(NULL, 64 * KB, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    ring_plain(&rings[0], "base_16k", 16 * KB);
    ring_plain(&rings[1], "plain_64k", 64 * KB);
    ring_alias(&rings[2], "alias_64k", 64 * KB);
    ring_plain(&rings[3], "plain_1m", 1 * MB);
    ring_alias(&rings[4], "alias_1m", 1 * MB);
    dst_alloc(&dsts[0], "cached_16k", 16 * KB, PAGE_READWRITE);
    dst_alloc(&dsts[1], "uncached_64k", 64 * KB, PAGE_READWRITE | PAGE_NOCACHE);
    dst_alloc(&dsts[2], "wc_64k", 64 * KB, PAGE_READWRITE | PAGE_WRITECOMBINE);
    if (!g_evict || !g_pollute || !src || !g_npk || !rings[0].ok || !rings[3].ok || !dsts[0].ok)
        bad_alloc = 1;
    if (g_evict) memset(g_evict, 1, EVICT_BYTES);
    if (g_pollute) memset(g_pollute, 2, POLLUTE_BYTES);
    if (src) memset(src, 3, 64 * KB);
    for (i = 0; i < 5; i++)
        if (rings[i].ok) {
            uint32_t o;
            for (o = 0; o < rings[i].size; o += 4096)
                rings[i].base[o] = 0;
        }

    emit("{\"type\":\"header\",\"tool\":\"ringcost\",\"version\":\"%s\",\"exe_build\":\"sources md5 %s\","
         "\"cpu\":{\"vendor\":\"%s\",\"brand\":\"%s\",\"family\":%u,\"model\":%u,\"stepping\":%u,"
         "\"tsc\":%d,\"mmx\":%d,\"sse\":%d,\"sse2\":%d,\"max_ext\":\"0x%08x\",\"mmxext\":%d,\"3dnow\":%d,"
         "\"3dnowext\":%d,\"prefetch_bit\":%d,\"prefetchw\":%d,\"femms\":%d,\"l1d_kb\":%u,\"l1d_assoc\":%u,"
         "\"l1d_line\":%u,\"l2_kb\":%u,\"l2_assoc_code\":%u,\"l2_line\":%u,"
         "\"raw\":{\"l0\":[\"0x%08x\",\"0x%08x\",\"0x%08x\",\"0x%08x\"],\"l1\":[\"0x%08x\",\"0x%08x\",\"0x%08x\",\"0x%08x\"],"
         "\"e1\":[\"0x%08x\",\"0x%08x\",\"0x%08x\",\"0x%08x\"]}},"
         "\"tsc_hz\":%.0f,\"tsc_cal_hz\":[%llu,%llu,%llu],\"qpc_hz\":%lld,"
         "\"os\":{\"major\":%lu,\"minor\":%lu,\"build\":%lu,\"csd\":\"%s\"},"
         "\"args\":{\"reps\":%d,\"pollute_x\":%u,\"pfw_dist\":%u,\"seed\":%u,\"quick\":%d},"
         "\"frame\":{\"bytes\":%u,\"packets\":%u,\"largest\":%u}}",
         RC_VERSION, RC_SRC_MD5, g_cpu.vendor, bjson, g_cpu.family, g_cpu.model, g_cpu.stepping,
         g_cpu.tsc, g_cpu.mmx, g_cpu.sse, g_cpu.sse2, g_cpu.max_ext, g_cpu.mmxext, g_cpu.amd3dnow,
         g_cpu.amd3dnowext, g_cpu.prefetch_bit, g_cpu.prefetchw, g_cpu.femms, g_cpu.l1d_kb, g_cpu.l1d_assoc,
         g_cpu.l1d_line, g_cpu.l2_kb, g_cpu.l2_assoc_code, g_cpu.l2_line,
         r0[0], r0[1], r0[2], r0[3], r1[0], r1[1], r1[2], r1[3], e1[0], e1[1], e1[2], e1[3],
         g_hz, (unsigned long long)cal[0], (unsigned long long)cal[1], (unsigned long long)cal[2],
         (long long)qf.QuadPart, (unsigned long)osv.dwMajorVersion, (unsigned long)osv.dwMinorVersion,
         (unsigned long)osv.dwBuildNumber, rc_json_str(csd, sizeof(csd), osv.szCSDVersion),
         reps, pollute_x, dist, seed, quick, (unsigned)(FRAME_BYTES & ~3u), (unsigned)g_npk, RC_MAX_PACKET);
    for (i = 0; i < 5; i++)
        emit("{\"type\":\"ring\",\"ring\":\"%s\",\"ring_bytes\":%u,\"aliased\":%s,\"ok\":%s,\"error\":%lu,"
             "\"views\":%d,\"how\":\"%s\"}", rings[i].name, rings[i].size, rings[i].aliased ? "true" : "false",
             rings[i].ok ? "true" : "false", (unsigned long)rings[i].err, rings[i].views, rings[i].how);
    /* a destination's reads tell cached from not: an uncached or write-combined load goes to memory
     * every time (hundreds of cycles a line), a cached one hits (a few) - more than 4x the cached
     * buffer's is "uncached". Reads cannot tell UC from WC: the copy rows' store rates do. */
    for (i = 0; i < 3; i++) {
        dst_t *d = &dsts[i];
        DWORD attr = d->protect & ~0xFFu;      /* PAGE_NOCACHE / PAGE_WRITECOMBINE */
        d->ratio = (d->ok && dsts[0].ok && dsts[0].read_cpl > 0) ? d->read_cpl / dsts[0].read_cpl : 0;
        d->in_force = d->ok && (!attr || ((d->got_protect & attr) == attr && d->ratio > 4.0));
        emit("{\"type\":\"dst\",\"dst\":\"%s\",\"dst_bytes\":%u,\"protect_asked\":\"0x%lx\",\"ok\":%s,\"error\":%lu,"
             "\"protect_got\":\"0x%lx\",\"read_cycles_per_line\":%.1f,\"read_vs_cached\":%.2f,\"reads_like\":\"%s\","
             "\"in_force\":%s}",
             d->name, d->size, (unsigned long)d->protect, d->ok ? "true" : "false", (unsigned long)d->err,
             (unsigned long)d->got_protect, d->read_cpl, d->ratio, !d->ok ? "none" : d->ratio > 4.0 ? "uncached" : "cached",
             d->in_force ? "true" : "false");
    }
    if (bad_alloc) {
        emit("{\"type\":\"error\",\"what\":\"a required allocation failed (evict, pollute, source, packets, base_16k, "
             "plain_1m or cached_16k) - nothing measured\"}");
        fclose(g_out);
        printf("ringcost: a required allocation failed - see %s\n", out);
        return 1;
    }

    SetPriorityClass(GetCurrentProcess(), HIGH_PRIORITY_CLASS);

    /* ---- RDTSC's own cost ---- */
    {
        uint64_t c[MAX_REPS];
        for (i = 0; i < reps; i++) {
            uint64_t a = rdtsc(), b = rdtsc();
            c[i] = b - a;
        }
        emit("{\"type\":\"rdtsc\",\"reps\":%d,\"cycles_med\":%llu}", reps, (unsigned long long)rc_median_u64(c, (size_t)reps));
    }

    /* ---- the write cost ---- */
    {
        int ri, temp, pfw;
        for (ri = 0; ri < 5; ri++) {
            if (!rings[ri].ok)
                continue;
            for (temp = 0; temp < 3; temp++) {
                if (quick && temp == 1 && ri != 0 && ri != 3)
                    continue;
                for (pfw = PFW_NONE; pfw <= PFW_BLOCK; pfw++) {
                    if (pfw != PFW_NONE && !g_cpu.prefetchw)
                        continue;
                    if (quick && pfw == PFW_BLOCK)
                        continue;
                    measure_write(&rings[ri], temp, pfw, dist, reps, pollute_x);
                }
            }
        }
        if (!g_cpu.prefetchw)
            emit("{\"type\":\"skipped\",\"what\":\"PREFETCHW\",\"why\":\"CPUID has neither 3DNow! (0x80000001 EDX 31) nor "
                 "PRFCHW (ECX 8)\"}");
    }

    /* ---- the copy-out's issue cost ---- */
    {
        static const uint32_t slices[] = { 64, 896, 4096 };
        int di, si;
        for (di = 0; di < 3; di++) {
            if (!dsts[di].in_force) {
                dst_t *d = &dsts[di];
                DWORD attr = d->protect & ~0xFFu;
                char why[200];
                if (!d->ok)
                    snprintf(why, sizeof(why), "VirtualAlloc with protect 0x%lx failed, error %lu",
                             (unsigned long)d->protect, (unsigned long)d->err);
                else if ((d->got_protect & attr) != attr)
                    snprintf(why, sizeof(why), "VirtualAlloc took protect 0x%lx and VirtualQuery says 0x%lx: the "
                             "attribute was not granted", (unsigned long)d->protect, (unsigned long)d->got_protect);
                else
                    snprintf(why, sizeof(why), "VirtualQuery says 0x%lx but its reads run at %.2fx the cached "
                             "buffer's: the attribute is not in force", (unsigned long)d->got_protect, d->ratio);
                emit("{\"type\":\"skipped\",\"what\":\"copy to %s\",\"why\":\"%s%s\"}", d->name, why,
                     d->protect & PAGE_WRITECOMBINE ? " - this Windows gives user mode no write-combined memory: the "
                     "copy's issue cost is the cached_16k rows" : " - no uncached rows: the copy's issue cost is the "
                     "cached_16k rows");
                continue;
            }
            for (si = 0; si < 3; si++) {
                if (quick && slices[si] != 896)
                    continue;
                measure_copy(&dsts[di], src, "mov", slices[si], reps);
                if (g_cpu.mmx)
                    measure_copy(&dsts[di], src, "movq", slices[si], reps);
            }
        }
        if (!g_cpu.mmx)
            emit("{\"type\":\"skipped\",\"what\":\"movq\",\"why\":\"CPUID has no MMX\"}");
    }

    /* ---- a site's fast path (stand-in) ---- */
    {
        uint64_t c[MAX_REPS];
        uint32_t k, sink = 0;
        for (i = 0; i < reps; i++) {
            uint64_t a;
            Sleep(1);
            g_site_last = rdtsc();
            a = rdtsc();
            for (k = 0; k < 2000; k++) {
                g_site_q = 900;                     /* the bus model full: no whole line to copy */
                sink += site_check();
            }
            c[i] = rdtsc() - a;
        }
        emit("{\"type\":\"site\",\"checks\":2000,\"reps\":%d,\"cycles_med_per_check\":%.1f,\"sink\":%u,"
             "\"note\":\"a stand-in for P1's fast path (RDTSC + sec. 5.2's arithmetic), not its code\"}",
             reps, (double)rc_median_u64(c, (size_t)reps) / 2000.0, sink);
    }

    SetPriorityClass(GetCurrentProcess(), NORMAL_PRIORITY_CLASS);
    emit("{\"type\":\"end\",\"ok\":true,\"lines\":%d,\"elapsed_ms\":%lu}", g_lines + 1,
         (unsigned long)(GetTickCount() - start_ms));
    fclose(g_out);
    printf("ringcost %s: %s, %.1f MHz, %d lines in %s (%lu ms)\n", RC_VERSION, bstr[0] ? bstr : g_cpu.vendor,
           g_hz / 1e6, g_lines, out, (unsigned long)(GetTickCount() - start_ms));
    return 0;
}
