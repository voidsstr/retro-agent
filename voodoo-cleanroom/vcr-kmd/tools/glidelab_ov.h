/*
 * glidelab_ov.h - the arithmetic of glidelab's overlap mode (2026-12-22): its two option
 * lists, its cells, the TSC spin, the hidden time and the RESULT's "k", "spin_us" and
 * "cells". Win32-free, so tests/native/test_glidelab_overlap.c compiles and runs the code
 * glidelab.exe runs (the comment above do_overlap() in glidelab.c says what is measured).
 *
 * A cell is (K, S): groups of K triangles (grDrawTriangle, 3dfx's one packet each), each
 * group followed by S microseconds of spin that touches registers only. Per cell, over
 * --tris-rounds rounds, us a group:
 *   comb    the groups with their spins, timed to grFinish
 *   tri     the same K's S = 0 cell's comb: the triangles alone
 *   spin    the same number of spins with no triangle
 *   hidden  tri + spin - comb: the time the CPU's spin and the bus's draining overlapped
 * As a fraction of the shorter of tri and spin (1 = all of it hidden, 0 = none), and as
 * bus bytes: hidden x (bytes a group / tri) - the bytes the bus moved while the CPU
 * spun, which levels off at the CPU's real lead on the bus.
 *
 * Limits, all explicit and refused (never clamped or dropped) by the parsers:
 *   --ov-k     1..OV_MAX_LIST entries, each a divisor of the OV_TRIS_BATCH-triangle batch
 *              (1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128, ..., 768, 1536), so a
 *              batch is always 1536 triangles; strictly ascending
 *   --ov-spin  1..OV_MAX_LIST entries, decimal microseconds with at most 3 decimals (ns),
 *              0 to OV_MAX_SPIN_NS; strictly ascending; the FIRST is 0 - the S = 0 cell is
 *              the triangles-alone time every other cell of its K is compared with
 */
#ifndef GLIDELAB_OV_H
#define GLIDELAB_OV_H

#include <stdint.h>
#include <stdio.h>
#include <string.h>

/* glidelab.c sets this to _snprintf (msvcrt), as every other RESULT there is written;
 * either way a write that does not fit with its NUL is a failure here */
#ifndef OV_SNPRINTF
#define OV_SNPRINTF snprintf
#endif

#define OV_API static __inline__

#define OV_TRIS_BATCH   1536        /* triangles a batch: glidelab.c TRIS_BATCH */
#define OV_MAX_LIST     8           /* entries a list (--ov-k, --ov-spin) */
#define OV_MAX_CELLS    (OV_MAX_LIST * OV_MAX_LIST)
#define OV_MAX_K        OV_TRIS_BATCH   /* a group is at most the whole batch */
#define OV_MAX_SPIN_NS  100000u     /* 100 us */
#define OV_MAX_ROUNDS   32          /* --tris-rounds' own limit */
#define OV_MIN_MHZ      50.0        /* a calibration outside these is not a TSC rate */
#define OV_MAX_MHZ      20000.0
/* the RESULT up to "cells", inclusive: the worst case - 64 cells x 32 rounds, every value
 * at 10 characters - fits (tests/native/test_glidelab_overlap.c); the default sweep (30
 * cells x 5 rounds) takes about 9 KB */
#define OV_OUT_BYTES    98304

/* "1,2,4" -> k[]: the count, or -1 and *why (JSON-safe text) */
OV_API int ov_parse_k(const char *s, int *k, const char **why)
{
    int n = 0;
    long prev = 0;
    if (!s || !*s) {
        *why = "--ov-k needs a list: triangles a group, e.g. 1,2,4,8,16,32";
        return -1;
    }
    for (;;) {
        long v = 0;
        int digits = 0;
        if (*s < '1' || *s > '9') {             /* no sign, no leading zero, no empty entry */
            *why = "--ov-k: entries are whole numbers dividing 1536 (1 to 1536), comma-separated";
            return -1;
        }
        while (*s >= '0' && *s <= '9') {
            if (++digits > 4) {                 /* 5 digits: above 1536 */
                *why = "--ov-k: entries are whole numbers dividing 1536 (1 to 1536), comma-separated";
                return -1;
            }
            v = v * 10 + (*s++ - '0');
        }
        if (v > OV_MAX_K || OV_TRIS_BATCH % v) {
            *why = "--ov-k: entries are whole numbers dividing 1536 (1 to 1536), comma-separated";
            return -1;
        }
        if (v <= prev) {
            *why = "--ov-k: entries strictly ascending, no repeats";
            return -1;
        }
        if (n >= OV_MAX_LIST) {
            *why = "--ov-k: at most 8 entries";
            return -1;
        }
        k[n++] = (int)v;
        prev = v;
        if (!*s)
            return n;
        if (*s != ',' || !s[1]) {               /* "1;2", "1,": nothing else, no trailing comma */
            *why = "--ov-k: entries are whole numbers dividing 1536 (1 to 1536), comma-separated";
            return -1;
        }
        s++;
    }
}

/* "0,0.5,1" -> ns[] in nanoseconds: the count, or -1 and *why (JSON-safe text) */
OV_API int ov_parse_spin(const char *s, unsigned *ns, const char **why)
{
    static const char bad[] = "--ov-spin: entries are microseconds 0 to 100 with at most 3 "
                              "decimals (0.5, 12.25), comma-separated";
    int n = 0;
    unsigned long prev = 0;
    if (!s || !*s) {
        *why = "--ov-spin needs a list: microseconds of spin after each group, e.g. 0,0.5,1,2,4";
        return -1;
    }
    for (;;) {
        unsigned long whole = 0, frac = 0, v;
        int digits = 0, fd = 0;
        if (*s < '0' || *s > '9' || (*s == '0' && s[1] >= '0' && s[1] <= '9')) {
            *why = bad;                         /* no sign, no ".5", no leading zero */
            return -1;
        }
        while (*s >= '0' && *s <= '9') {
            if (++digits > 3) {                 /* 4 digits: above 100 us */
                *why = bad;
                return -1;
            }
            whole = whole * 10 + (unsigned long)(*s++ - '0');
        }
        if (*s == '.') {
            s++;
            while (*s >= '0' && *s <= '9') {
                if (++fd > 3) {                 /* below a nanosecond */
                    *why = bad;
                    return -1;
                }
                frac = frac * 10 + (unsigned long)(*s++ - '0');
            }
            if (!fd) {                          /* "1." */
                *why = bad;
                return -1;
            }
            while (fd++ < 3)
                frac *= 10;
        }
        v = whole * 1000 + frac;
        if (v > OV_MAX_SPIN_NS) {
            *why = bad;
            return -1;
        }
        if (!n && v) {
            *why = "--ov-spin: the first entry is 0 - the cell with no spin is the "
                   "triangles-alone time the others are compared with";
            return -1;
        }
        if (n && v <= prev) {
            *why = "--ov-spin: entries strictly ascending, no repeats";
            return -1;
        }
        if (n >= OV_MAX_LIST) {
            *why = "--ov-spin: at most 8 entries";
            return -1;
        }
        ns[n++] = (unsigned)v;
        prev = v;
        if (!*s)
            return n;
        if (*s != ',' || !s[1]) {
            *why = bad;
            return -1;
        }
        s++;
    }
}

/* TSC ticks in a spin of ns nanoseconds at mhz: ns x MHz / 1000, rounded; 0 spins none */
OV_API uint32_t ov_ticks(unsigned ns, double mhz)
{
    const double t = (double)ns * mhz / 1000.0 + 0.5;
    if (!(t >= 1.0))                            /* 0 ns, or no rate */
        return 0;
    if (t >= 4294967295.0)
        return 0xffffffffu;
    return (uint32_t)t;
}

/* the TSC's rate, in MHz, from its ticks across a stretch the performance counter timed;
 * 0 when the stretch is empty or the counter's rate unknown */
OV_API double ov_mhz(uint64_t tsc_delta, int64_t qpc_delta, int64_t qpc_freq)
{
    if (qpc_delta <= 0 || qpc_freq <= 0)
        return 0.0;
    return (double)tsc_delta * (double)qpc_freq / (double)qpc_delta / 1e6;
}

/* the median of n (0..OV_MAX_ROUNDS) values; 0 for none */
OV_API double ov_median(const double *v, int n)
{
    double s[OV_MAX_ROUNDS];
    int i, j;
    if (n <= 0)
        return 0.0;
    if (n > OV_MAX_ROUNDS)
        n = OV_MAX_ROUNDS;
    for (i = 0; i < n; i++) {
        const double x = v[i];
        for (j = i; j > 0 && s[j - 1] > x; j--)
            s[j] = s[j - 1];
        s[j] = x;
    }
    return (n & 1) ? s[n / 2] : (s[n / 2 - 1] + s[n / 2]) / 2.0;
}

typedef struct {
    int k;                          /* triangles a group */
    int groups;                     /* groups a batch: OV_TRIS_BATCH / k */
    int base;                       /* this K's S = 0 cell: its triangles-alone time */
    unsigned s_ns;                  /* the spin after each group, ns, as asked */
    double comb[OV_MAX_ROUNDS];     /* us a group: the groups with their spins, per round */
    double spin[OV_MAX_ROUNDS];     /* us a group: the spins alone, per round */
} ov_cell_t;

/* the cells in the order they run: K-major, S-minor - for each K, every spin, S = 0
 * first (ov_parse_spin makes the first 0). -> the count, nk x ns */
OV_API int ov_cells(const int *k, int nk, const unsigned *s_ns, int ns, ov_cell_t *c)
{
    int i, j, n = 0;
    for (i = 0; i < nk; i++)
        for (j = 0; j < ns; j++, n++) {
            memset(&c[n], 0, sizeof c[n]);
            c[n].k = k[i];
            c[n].groups = OV_TRIS_BATCH / k[i];
            c[n].base = i * ns;
            c[n].s_ns = s_ns[j];
        }
    return n;
}

typedef struct {
    double comb_us, tri_us, spin_us;    /* medians over the rounds run, us a group */
    double hidden_us;                   /* tri + spin - comb */
    double frac;                        /* hidden / min(tri, spin) */
    double bytes;                       /* hidden x bytes a group / tri */
    int frac_ok, bytes_ok;              /* 0: null - no spin in this cell, or no time */
} ov_row_t;

/* one cell's numbers over the rounds run; base is its K's S = 0 cell */
OV_API void ov_row(const ov_cell_t *c, const ov_cell_t *base, int rounds,
                   double bytes_per_group, ov_row_t *r)
{
    double m;
    memset(r, 0, sizeof *r);
    r->comb_us = ov_median(c->comb, rounds);
    r->tri_us = ov_median(base->comb, rounds);
    r->spin_us = ov_median(c->spin, rounds);
    r->hidden_us = r->tri_us + r->spin_us - r->comb_us;
    m = r->tri_us < r->spin_us ? r->tri_us : r->spin_us;
    if (c->s_ns && m > 0) {
        r->frac = r->hidden_us / m;
        r->frac_ok = 1;
    }
    if (c->s_ns && r->tri_us > 0) {
        r->bytes = r->hidden_us * bytes_per_group / r->tri_us;
        r->bytes_ok = 1;
    }
}

/* append to out (cap bytes, *at used): 0, or -1 when it did not fit with its NUL */
#define OV_PUT(...) do {                                                        \
        const int w_ = OV_SNPRINTF(out + at, cap - at, __VA_ARGS__);            \
        if (w_ < 0 || (size_t)w_ >= cap - at)                                   \
            return -1;                                                          \
        at += (size_t)w_;                                                       \
    } while (0)

/* "k":[...],"spin_us":[...], -> its length, or -1 when it did not fit */
OV_API int ov_format_lists(char *out, size_t cap, const int *k, int nk, const unsigned *s_ns,
                           int ns)
{
    size_t at = 0;
    int i;
    if (!cap)
        return -1;
    OV_PUT("\"k\":[");
    for (i = 0; i < nk; i++)
        OV_PUT("%s%d", i ? "," : "", k[i]);
    OV_PUT("],\"spin_us\":[");
    for (i = 0; i < ns; i++)
        OV_PUT("%s%.3f", i ? "," : "", s_ns[i] / 1000.0);
    OV_PUT("],");
    return (int)at;
}

/* "cells":[...] for the rounds run, a cell an object, in the order run -> its length, or
 * -1 when it did not fit (out is then not a RESULT) */
OV_API int ov_format_cells(char *out, size_t cap, const ov_cell_t *c, int n, int rounds,
                           double bytes_per_tri)
{
    size_t at = 0;
    int i, j;
    if (!cap)
        return -1;
    OV_PUT("\"cells\":[");
    for (i = 0; i < n; i++) {
        const double bpg = bytes_per_tri * c[i].k;
        ov_row_t r;
        ov_row(&c[i], &c[c[i].base], rounds, bpg, &r);
        OV_PUT("%s{\"k\":%d,\"spin_us\":%.3f,\"groups\":%d,\"bytes_per_group\":%.0f,"
               "\"comb_us\":%.4f,\"tri_us\":%.4f,\"spin_alone_us\":%.4f,\"hidden_us\":%.4f,",
               i ? "," : "", c[i].k, c[i].s_ns / 1000.0, c[i].groups, bpg, r.comb_us,
               r.tri_us, r.spin_us, r.hidden_us);
        if (r.frac_ok)
            OV_PUT("\"hidden_frac\":%.3f,", r.frac);
        else
            OV_PUT("\"hidden_frac\":null,");
        if (r.bytes_ok)
            OV_PUT("\"hidden_bytes\":%.0f,", r.bytes);
        else
            OV_PUT("\"hidden_bytes\":null,");
        OV_PUT("\"comb\":[");
        for (j = 0; j < rounds; j++)
            OV_PUT("%s%.4f", j ? "," : "", c[i].comb[j]);
        OV_PUT("],\"spin\":[");
        for (j = 0; j < rounds; j++)
            OV_PUT("%s%.4f", j ? "," : "", c[i].spin[j]);
        OV_PUT("]}");
    }
    OV_PUT("]");
    return (int)at;
}

#undef OV_PUT

#if defined(__GNUC__) && (defined(__i386__) || defined(__x86_64__))
#define OV_HAVE_TSC 1

OV_API uint64_t ov_rdtsc(void)
{
    uint32_t lo, hi;
    __asm__ __volatile__("rdtsc" : "=a"(lo), "=d"(hi));
    return ((uint64_t)hi << 32) | lo;
}

/* Spin `ticks` TSC ticks on registers alone: RDTSC, SUB, CMP, JB - no memory operand,
 * no LOCK, no CPUID, no fence, nothing uncached - so the stores to the command FIFO
 * before it keep draining while it runs (RDTSC waits for no store on the K7). The
 * "memory" clobber is for the COMPILER only: it keeps the triangle calls on either side
 * in program order and emits no instruction. The count is the low 32 bits, wrap-safe
 * (OV_MAX_SPIN_NS is ~0.3 M ticks at 3 GHz). 0 returns at once. */
OV_API void ov_spin(uint32_t ticks)
{
    if (!ticks)
        return;
    __asm__ __volatile__(
        "rdtsc\n\t"
        "movl %%eax, %%ecx\n"
        "1:\n\t"
        "rdtsc\n\t"
        "subl %%ecx, %%eax\n\t"
        "cmpl %0, %%eax\n\t"
        "jb 1b"
        : : "r"(ticks) : "eax", "ecx", "edx", "cc", "memory");
}
#endif

#endif /* GLIDELAB_OV_H */
