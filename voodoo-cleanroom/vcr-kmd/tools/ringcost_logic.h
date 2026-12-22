/* ringcost_logic.h - the Win32-free half of ringcost.c (clean-room lane, V5 6000, 2026-12-22).
 *
 * Ours (MIT). No Glide code, no 3dfx code: CPUID decoding from the vendors' public manuals, a
 * deterministic packet stream, the ring placement and the statistics. Kept apart so that
 * tests/native/test_ringcost_logic.c compiles exactly this on the host.
 *
 * What depends on it on the box: whether ringcost.exe may execute MMX, PREFETCHW and FEMMS at all.
 * An instruction the CPU lacks is #UD - the process dies - so every one of them runs only behind a
 * bit decoded here, and the test pins the decode on the Athlon XP 2400+'s own CPUID values.
 */
#ifndef RINGCOST_LOGIC_H
#define RINGCOST_LOGIC_H

#include <stddef.h>
#include <stdint.h>
#include <string.h>

/* ---- CPUID ---------------------------------------------------------------------------------- */
typedef struct {
    char vendor[13];
    unsigned family, model, stepping;      /* the displayed values (base + extended, as the vendors define) */
    int tsc, mmx, sse, sse2;               /* leaf 1 EDX bits 4, 23, 25, 26 */
    unsigned max_ext;                      /* the highest extended leaf, 0 when there is none */
    int mmxext, amd3dnow, amd3dnowext;     /* 0x80000001 EDX bits 22, 31, 30 (AMD) */
    int prefetch_bit;                      /* 0x80000001 ECX bit 8 (3DNowPrefetch / PRFCHW) */
    int prefetchw;                         /* PREFETCHW may run: 3DNow! implies it, or the ECX bit */
    int femms;                             /* FEMMS may run: 3DNow! only */
    unsigned l1d_kb, l1d_assoc, l1d_line;  /* 0x80000005 ECX (AMD's L1 data cache); 0 = not reported */
    unsigned l2_kb, l2_assoc_code, l2_line;/* 0x80000006 ECX; the associativity field is an encoding */
} rc_cpu;

/* r0: leaf 0, r1: leaf 1, e1/e5/e6: leaves 0x80000001/5/6 (each {eax, ebx, ecx, edx});
 * max_ext: leaf 0x80000000's eax. Leaves past max_ext are ignored whatever they hold. */
static void rc_cpu_decode(rc_cpu *c, const uint32_t r0[4], const uint32_t r1[4], uint32_t max_ext,
                          const uint32_t e1[4], const uint32_t e5[4], const uint32_t e6[4])
{
    unsigned bfam, bmod;
    memset(c, 0, sizeof(*c));
    memcpy(c->vendor, &r0[1], 4);          /* EBX, EDX, ECX: "AuthenticAMD" */
    memcpy(c->vendor + 4, &r0[3], 4);
    memcpy(c->vendor + 8, &r0[2], 4);
    c->vendor[12] = 0;
    if (r0[0] >= 1) {
        bfam = (r1[0] >> 8) & 0xF;
        bmod = (r1[0] >> 4) & 0xF;
        c->stepping = r1[0] & 0xF;
        c->family = bfam == 0xF ? bfam + ((r1[0] >> 20) & 0xFF) : bfam;
        c->model = (bfam == 0xF || bfam == 0x6) ? (bmod | (((r1[0] >> 16) & 0xF) << 4)) : bmod;
        c->tsc = (r1[3] >> 4) & 1;
        c->mmx = (r1[3] >> 23) & 1;
        c->sse = (r1[3] >> 25) & 1;
        c->sse2 = (r1[3] >> 26) & 1;
    }
    c->max_ext = (max_ext & 0x80000000u) ? max_ext : 0;
    if (c->max_ext >= 0x80000001u) {
        c->mmxext = (e1[3] >> 22) & 1;
        c->amd3dnow = (e1[3] >> 31) & 1;
        c->amd3dnowext = (e1[3] >> 30) & 1;
        c->prefetch_bit = (e1[2] >> 8) & 1;
    }
    c->prefetchw = c->amd3dnow || c->prefetch_bit;
    c->femms = c->amd3dnow;
    if (c->max_ext >= 0x80000005u) {
        c->l1d_kb = e5[2] >> 24;
        c->l1d_assoc = (e5[2] >> 16) & 0xFF;
        c->l1d_line = e5[2] & 0xFF;
    }
    if (c->max_ext >= 0x80000006u) {
        c->l2_kb = e6[2] >> 16;
        c->l2_assoc_code = (e6[2] >> 12) & 0xF;
        c->l2_line = e6[2] & 0xFF;
    }
}

/* ---- the packet stream ---------------------------------------------------------------------- */
/* A frame of FIFO packets as RtCW makes them (shadow-fifo.md sec. 5.2 and 7.1: ~700 KB a frame in
 * about 1,500 sessions; the largest packet the design sizes the aliased mirror for is 8 KB). The mix
 * is ours [I]: state packets, triangles of RtCW's 112-byte vertex, and grDrawVertexArray chunks.
 * Mean 470.56 B, every size a whole number of dwords. */
#define RC_NSIZES 9
static const uint32_t rc_size_tab[RC_NSIZES]   = { 32, 64, 112, 224, 448, 896, 1792, 4096, 8192 };
static const uint32_t rc_weight_tab[RC_NSIZES] = { 20, 15, 25, 15, 10, 6, 5, 3, 1 };   /* sum 100 */
#define RC_MAX_PACKET 8192u

static uint32_t rc_lcg(uint32_t *s)
{
    *s = *s * 1664525u + 1013904223u;
    return *s;
}

/* Fill sizes[] with packets summing EXACTLY to total (rounded down to a whole dword); returns the
 * count, or 0 when max is too small to hold them. The last packet is the remainder (>= 4 B). */
static size_t rc_packets(uint32_t *sizes, size_t max, uint32_t total, uint32_t seed)
{
    uint32_t left = total & ~3u, s = seed ? seed : 1u;
    size_t n = 0;
    while (left) {
        uint32_t r = (rc_lcg(&s) >> 8) % 100u, acc = 0, b = rc_size_tab[0];
        int i;
        for (i = 0; i < RC_NSIZES; i++) {
            acc += rc_weight_tab[i];
            if (r < acc) { b = rc_size_tab[i]; break; }
        }
        if (b > left)
            b = left;
        if (n >= max)
            return 0;
        sizes[n++] = b;
        left -= b;
    }
    return n;
}

/* Where a packet of b bytes starts when the ring's write position is pos: MakeRoom's wrap - a
 * packet that would come within 64 bytes of the ring's end starts at 0 instead (as the h5 FIFO and
 * the FIFOSTAT harness wrap: off + b + 64 > size). The next position is the start + b. */
static uint32_t rc_place(uint32_t pos, uint32_t b, uint32_t size)
{
    return (pos + b + 64u > size) ? 0u : pos;
}

/* ---- statistics ----------------------------------------------------------------------------- */
static void rc_sort_u64(uint64_t *v, size_t n)
{
    size_t i, j;
    for (i = 1; i < n; i++) {
        uint64_t x = v[i];
        for (j = i; j > 0 && v[j - 1] > x; j--)
            v[j] = v[j - 1];
        v[j] = x;
    }
}

/* the median of v[0..n) (sorted in place); the lower middle for an even n; 0 for n == 0 */
static uint64_t rc_median_u64(uint64_t *v, size_t n)
{
    if (!n)
        return 0;
    rc_sort_u64(v, n);
    return v[(n - 1) / 2];
}

/* JSON: copy s into out (at most cap bytes with the terminator) with " and \ escaped and every
 * byte outside printable ASCII replaced by '?'. Returns out. */
static char *rc_json_str(char *out, size_t cap, const char *s)
{
    size_t o = 0;
    if (!cap)
        return out;
    for (; *s; s++) {
        unsigned char ch = (unsigned char)*s;
        if (ch == '"' || ch == '\\') {
            if (o + 2 >= cap)                  /* the escape and the terminator must fit */
                break;
            out[o++] = '\\';
            out[o++] = (char)ch;
        } else {
            if (o + 1 >= cap)
                break;
            out[o++] = (ch >= 0x20 && ch < 0x7F) ? (char)ch : '?';
        }
    }
    out[o] = 0;
    return out;
}

#endif /* RINGCOST_LOGIC_H */
