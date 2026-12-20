/* test_h5_tlsfast.c
 *
 * h5 Glide TLSFAST (2026-12-20, clean-room lane; fork retro3dfx-glide branch
 * retro3dfx-094g-tlsfast, glide3x/h5/glide3/src/h5tlsfast.h). Every Glide
 * entry point fetches the current context with GR_DCL_GC, which the mingw
 * build did with TlsGetValue: a kernel32 call on every API entry and twice per
 * triangle on the C triangle path - 3.4 % of an RtCW frame on the V5 6000
 * (vcr-kmd/evidence/perf_1219/cull). On NT the same value is one load,
 * fs:[0xE10 + 4 * index], for an index below 64; initThreadStorage() decides
 * once whether that load may be used (h5tls_fast_ok). This test runs that
 * decision and the offset arithmetic against a model of the 32-bit NT TEB:
 *
 * - the decision: on only for an NT index 0..63 and FX_GLIDE_TLSFAST anything
 *   but "0"; off for Windows 9x at every index, for every index from 64 up
 *   (TLS_OUT_OF_INDEXES among them), and for FX_GLIDE_TLSFAST=0 everywhere;
 * - the offset is gthread.c's WNT_TLS_INDEX_TO_OFFSET for every index the
 *   decision allows, and slot 63 ends exactly where TlsSlots ends (0xF10);
 * - the model: where the decision allows the read, the TEB load returns what
 *   TlsGetValue returns (every slot, distinct values, two threads); for an
 *   index of 64 or more the same load reads OTHER TEB fields - TlsLinks, then
 *   whatever follows - never the value TlsSetValue stored. That is the fault
 *   the h3 port recorded (a high index read at TEB + tlsOffset), so the guard
 *   is what keeps it away;
 * - the old code - TlsGetValue for every lookup - is the decision's answer
 *   whenever it says no, so FX_GLIDE_TLSFAST=0 is exactly the old build.
 *
 * TRUE SOURCE: h5tlsfast.h when this checkout's fork clone has it checked out,
 * else the pinned copy tests/native/h5tlsfast_pin.h (tests/python/
 * test_h5_glide_tlsfast.py checks the pin is the fork's header byte for byte).
 */
#include "munit.h"
#include <string.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/h5tlsfast.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/h5tlsfast.h"
#    define H5TLS_FROM "true source: voodoo-cleanroom/build/retro3dfx-glide h5tlsfast.h"
#  endif
#endif
#ifndef H5TLSFAST_H
#  include "h5tlsfast_pin.h"
#  define H5TLS_FROM "pinned copy: tests/native/h5tlsfast_pin.h"
#endif

/* fxglide.h, the !USE_STANDARD_TLS_FUNC block (unchanged by TLSFAST) */
#define WNT_TEB_TLS_OFFSET          0xE10
#define WNT_TLS_INDEX_TO_OFFSET(i)  ((i) * 4UL + WNT_TEB_TLS_OFFSET)
#define TLS_OUT_OF_INDEXES_         0xFFFFFFFFUL

/* ---- a 32-bit NT TEB, the fields around the TLS slots (XP SP3 layout) ---- */
#define TEB_SIZE             0x1000
#define TEB_TLSSLOTS         0xE10   /* PVOID TlsSlots[64] */
#define TEB_TLSLINKS         0xF10   /* LIST_ENTRY TlsLinks */
#define TEB_EXPANSION_SLOTS  0xF94   /* PVOID TlsExpansionSlots (-> 1024 more) */

typedef struct {
    unsigned char b[TEB_SIZE];
    unsigned long expansion[1024];
} teb_t;

static unsigned long teb_load(const teb_t *t, unsigned long off) {
    unsigned long v = 0;
    if (off + 4 <= TEB_SIZE) memcpy(&v, t->b + off, 4);
    else v = 0xDEADDEADUL;           /* outside the page: the fault */
    return v;
}
static void teb_store(teb_t *t, unsigned long off, unsigned long v) { memcpy(t->b + off, &v, 4); }

/* kernel32 TlsSetValue / TlsGetValue on NT: an inline slot below 64, the
 * expansion array from 64 */
static void nt_tls_set(teb_t *t, unsigned long idx, unsigned long v) {
    if (idx < 64) teb_store(t, TEB_TLSSLOTS + 4 * idx, v);
    else t->expansion[idx - 64] = v;
}
static unsigned long nt_tls_get(const teb_t *t, unsigned long idx) {
    return idx < 64 ? teb_load(t, TEB_TLSSLOTS + 4 * idx) : t->expansion[idx - 64];
}

/* the lookup TLSFAST builds: getThreadValueFast() with _grTlsFast decided */
static unsigned long lookup(const teb_t *t, unsigned long idx, int fast) {
    return fast ? teb_load(t, h5tls_nt_slot_offset(idx)) : nt_tls_get(t, idx);
}

static void teb_fill(teb_t *t, unsigned long seed) {
    unsigned long i;
    for (i = 0; i < TEB_SIZE; i += 4) teb_store(t, i, 0xA5000000UL ^ (seed << 12) ^ i);
    teb_store(t, TEB_TLSLINKS, 0x7FFDE000UL ^ seed);          /* Flink */
    teb_store(t, TEB_TLSLINKS + 4, 0x7FFDF000UL ^ seed);      /* Blink */
    teb_store(t, TEB_EXPANSION_SLOTS, 0);                     /* no expansion array yet */
    for (i = 0; i < 1024; i++) t->expansion[i] = 0;
}

TEST(nt_takes_it_for_every_inline_slot_and_nothing_else) {
    unsigned long i;
    for (i = 0; i < 64; i++) {
        CHECK(h5tls_fast_ok(i, 0, NULL) == 1, "an NT index below 64 reads the TEB");
        CHECK(h5tls_fast_ok(i, 0, "1") == 1, "FX_GLIDE_TLSFAST=1 is on");
    }
    for (i = 64; i < 64 + 1024; i++)
        CHECK(h5tls_fast_ok(i, 0, NULL) == 0, "an expansion slot keeps TlsGetValue");
    CHECK(h5tls_fast_ok(TLS_OUT_OF_INDEXES_, 0, NULL) == 0, "a failed TlsAlloc never takes it");
    CHECK(h5tls_fast_ok(0x80000000UL, 0, NULL) == 0, "a wild index never takes it");
    CHECK_EQ_U(H5TLS_SLOTS_INLINE, 64UL);
}

TEST(windows_9x_keeps_tlsgetvalue_at_every_index) {
    unsigned long i;
    for (i = 0; i < 64 + 1024; i++)
        CHECK(h5tls_fast_ok(i, 1, NULL) == 0, "Windows 9x lays its thread data out differently");
    CHECK(h5tls_fast_ok(0, 1, "1") == 0, "the switch cannot force it on 9x");
}

TEST(only_zero_switches_it_off) {
    static const char *const on[] = { "", "1", "00", "0 ", " 0", "01", "off", "no", "true" };
    unsigned long i, k;
    for (i = 0; i < 64 + 8; i++) {
        CHECK(h5tls_fast_ok(i, 0, "0") == 0, "FX_GLIDE_TLSFAST=0 is the old build at every index");
        CHECK(h5tls_fast_ok(i, 1, "0") == 0, "... and on 9x");
    }
    /* the documented rule, the one FX_GLIDE_TRILIST uses: only the value "0" */
    for (k = 0; k < sizeof on / sizeof on[0]; k++)
        CHECK(h5tls_fast_ok(5, 0, on[k]) == 1, "a value other than \"0\" leaves it on");
}

TEST(the_offset_is_gthread_s_and_stays_inside_tlsslots) {
    unsigned long i;
    for (i = 0; i < 64; i++)
        CHECK_EQ_U(h5tls_nt_slot_offset(i), WNT_TLS_INDEX_TO_OFFSET(i));
    CHECK_EQ_U(H5TLS_NT_SLOTS_OFFSET, (unsigned long)WNT_TEB_TLS_OFFSET);
    CHECK_EQ_U(h5tls_nt_slot_offset(0), 0xE10UL);
    CHECK_EQ_U(h5tls_nt_slot_offset(63) + 4, (unsigned long)TEB_TLSLINKS);   /* the array's end */
}

TEST(where_allowed_the_teb_load_is_tlsgetvalue) {
    static teb_t a, b;                 /* two threads */
    unsigned long i;
    teb_fill(&a, 1); teb_fill(&b, 2);
    for (i = 0; i < 64; i++) {
        nt_tls_set(&a, i, 0x10000000UL + 0x100 * i);
        nt_tls_set(&b, i, 0x20000000UL + 0x100 * i);
    }
    for (i = 0; i < 64; i++) {
        int fast = h5tls_fast_ok(i, 0, NULL);
        CHECK(fast == 1, "the slot is inline");
        CHECK_EQ_U(lookup(&a, i, fast), nt_tls_get(&a, i));
        CHECK_EQ_U(lookup(&b, i, fast), nt_tls_get(&b, i));
        CHECK(lookup(&a, i, fast) != lookup(&b, i, fast), "each thread reads its own TEB");
    }
    /* a GC pointer set, then cleared (gsfc.c setThreadValue(0)): the load follows it */
    nt_tls_set(&a, 7, 0x00C0FFEEUL);
    CHECK_EQ_U(lookup(&a, 7, h5tls_fast_ok(7, 0, NULL)), 0x00C0FFEEUL);
    nt_tls_set(&a, 7, 0);
    CHECK_EQ_U(lookup(&a, 7, h5tls_fast_ok(7, 0, NULL)), 0UL);
}

TEST(a_high_index_read_at_the_slot_offset_is_the_h3_fault_the_guard_prevents) {
    static teb_t t;
    unsigned long idx, wrong = 0, n = 0;
    teb_fill(&t, 3);
    for (idx = 64; idx < 64 + 1024; idx++) {
        unsigned long gc = 0x30000000UL + idx;
        nt_tls_set(&t, idx, gc);
        /* the guarded lookup: TlsGetValue, the right value */
        CHECK_EQ_U(lookup(&t, idx, h5tls_fast_ok(idx, 0, NULL)), gc);
        /* the unguarded TEB load at the same offset (the h3 build's): never the value */
        if (teb_load(&t, WNT_TLS_INDEX_TO_OFFSET(idx)) != gc) wrong++;
        n++;
    }
    CHECK_EQ_U(wrong, n);
    /* index 64 lands on TlsLinks.Flink - a list pointer, not a GC */
    CHECK_EQ_U(teb_load(&t, WNT_TLS_INDEX_TO_OFFSET(64)), 0x7FFDE000UL ^ 3);
}

MUNIT_MAIN("h5 Glide TLSFAST: GR_DCL_GC's TEB read (" H5TLS_FROM ")", {
   RUN(nt_takes_it_for_every_inline_slot_and_nothing_else);
   RUN(windows_9x_keeps_tlsgetvalue_at_every_index);
   RUN(only_zero_switches_it_off);
   RUN(the_offset_is_gthread_s_and_stays_inside_tlsslots);
   RUN(where_allowed_the_teb_load_is_tlsgetvalue);
   RUN(a_high_index_read_at_the_slot_offset_is_the_h3_fault_the_guard_prevents);
})
