/* test_ringcost_logic.c - TRUE-SOURCE test of voodoo-cleanroom/vcr-kmd/tools/ringcost_logic.h, the
 * Win32-free half of ringcost.exe (the shadow FIFO's P0 microbench on .124, 2026-12-22).
 *
 * What rides on it: ringcost runs MMX, PREFETCHW and FEMMS only behind a CPUID bit decoded here. An
 * instruction the CPU lacks is #UD - the process dies before its end line - and a bit decoded too
 * strictly silently drops the PREFETCHW rows the design asks for. So, asserted:
 *   - .124's Athlon XP 2400+ (Thoroughbred, CPUID 0x681; register values in AMD's CPUID layout):
 *     AuthenticAMD family 6 model 8 stepping 1, MMX and SSE but NO SSE2, MMXExt, 3DNow!, 3DNowExt,
 *     PREFETCHW (from 3DNow! - its PRFCHW bit, 0x80000001 ECX 8, is CLEAR on this CPU: a decode that
 *     read only that bit would skip every PREFETCHW row on .124), FEMMS, L1D 64 KB 2-way 64 B lines,
 *     L2 256 KB 64 B lines;
 *   - an Intel CPU (the dev host's, from the Wine run): PREFETCHW from the PRFCHW bit, no FEMMS (no
 *     3DNow!), the displayed model with the extended model folded in (198);
 *   - a CPU without extended leaves (a Pentium, max_ext 0): no extended feature at all, whatever the
 *     unused registers hold - a decode that ignored max_ext would run PREFETCHW on it;
 *   - the packet stream: sums exactly to the frame (a whole number of dwords), every packet a whole
 *     number of dwords between 4 and 8 KB, the same stream for the same seed (the exe's default seed
 *     gives the 1,523 packets its Wine run reported), refused (0) when the array is too small;
 *   - the ring wrap: a packet that would come within 64 bytes of the end starts at 0 (MakeRoom's
 *     rule), one that ends 64 bytes short stays;
 *   - the median (lower middle) and the JSON escaping (quotes, backslashes, control bytes, truncation).
 */
#include <stdio.h>
#include <string.h>

#include "munit.h"
#include "../../voodoo-cleanroom/vcr-kmd/tools/ringcost_logic.h"

/* AuthenticAMD in leaf 0's EBX, EDX, ECX */
static const uint32_t AMD0[4] = { 1u, 0x68747541u, 0x444D4163u, 0x69746E65u };
static const uint32_t K7_L1[4] = { 0x00000681u, 0u, 0u, 0x0383FBFFu };      /* fpu..pse36, mmx fxsr sse */
static const uint32_t K7_E1[4] = { 0x00000781u, 0u, 0u, 0xC1C3FBFFu };      /* + MMXExt, 3DNowExt, 3DNow! */
static const uint32_t K7_E5[4] = { 0x0408FF08u, 0xFF20FF10u, 0x40020140u, 0x40020140u };
static const uint32_t K7_E6[4] = { 0u, 0x41004100u, 0x01008140u, 0u };

TEST(the_athlon_xp_2400)
{
    rc_cpu c;
    rc_cpu_decode(&c, AMD0, K7_L1, 0x80000008u, K7_E1, K7_E5, K7_E6);
    CHECK(strcmp(c.vendor, "AuthenticAMD") == 0, "vendor AuthenticAMD");
    CHECK_EQ_U(c.family, 6);
    CHECK_EQ_U(c.model, 8);
    CHECK_EQ_U(c.stepping, 1);
    CHECK_EQ_U(c.tsc, 1);
    CHECK_EQ_U(c.mmx, 1);
    CHECK_EQ_U(c.sse, 1);
    CHECK_EQ_U(c.sse2, 0);
    CHECK_EQ_U(c.mmxext, 1);
    CHECK_EQ_U(c.amd3dnow, 1);
    CHECK_EQ_U(c.amd3dnowext, 1);
    CHECK_EQ_U(c.prefetch_bit, 0);   /* the PRFCHW bit is clear on the K7 ... */
    CHECK_EQ_U(c.prefetchw, 1);      /* ... and PREFETCHW is there all the same: 3DNow! has it */
    CHECK_EQ_U(c.femms, 1);
    CHECK_EQ_U(c.max_ext, 0x80000008u);
    CHECK_EQ_U(c.l1d_kb, 64);
    CHECK_EQ_U(c.l1d_assoc, 2);
    CHECK_EQ_U(c.l1d_line, 64);
    CHECK_EQ_U(c.l2_kb, 256);
    CHECK_EQ_U(c.l2_line, 64);
    /* the old-buggy decode this guards against: PREFETCHW from the ECX bit alone */
    CHECK(c.prefetch_bit != c.prefetchw, "a PRFCHW-bit-only decode would say no PREFETCHW on .124");
}

TEST(an_intel_cpu_has_prefetchw_from_its_prfchw_bit_and_no_femms)
{
    /* the dev host's Core Ultra 9 285K, as Wine reported it (wine_check/wine.jsonl's raw values) */
    static const uint32_t i0[4] = { 0x23u, 0x756e6547u, 0x6c65746eu, 0x49656e69u };
    static const uint32_t i1[4] = { 0x000c0662u, 0x12800800u, 0x7ffafbffu, 0xbfebfbffu };
    static const uint32_t ie1[4] = { 0u, 0u, 0x00000121u, 0x2c100000u };
    static const uint32_t z[4] = { 0u, 0u, 0u, 0u };
    rc_cpu c;
    rc_cpu_decode(&c, i0, i1, 0x80000008u, ie1, z, z);
    CHECK(strcmp(c.vendor, "GenuineIntel") == 0, "vendor GenuineIntel");
    CHECK_EQ_U(c.family, 6);
    CHECK_EQ_U(c.model, 198);        /* 0xC6: the extended model folded in for family 6 */
    CHECK_EQ_U(c.stepping, 2);
    CHECK_EQ_U(c.sse2, 1);
    CHECK_EQ_U(c.amd3dnow, 0);
    CHECK_EQ_U(c.prefetch_bit, 1);
    CHECK_EQ_U(c.prefetchw, 1);
    CHECK_EQ_U(c.femms, 0);          /* EMMS ends ringcost's MMX there */
    CHECK_EQ_U(c.l1d_kb, 0);         /* Intel reports no 0x80000005 cache data */
}

TEST(no_extended_leaves_means_no_extended_feature)
{
    /* a Pentium (P54C, family 5 model 2): leaf 0x80000000 answers below 0x80000000 */
    static const uint32_t p0[4] = { 1u, 0x756e6547u, 0x6c65746eu, 0x49656e69u };
    static const uint32_t p1[4] = { 0x0000052Cu, 0u, 0u, 0x000001BFu };
    static const uint32_t junk[4] = { 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu };
    rc_cpu c;
    rc_cpu_decode(&c, p0, p1, 0x00000001u, junk, junk, junk);
    CHECK_EQ_U(c.family, 5);
    CHECK_EQ_U(c.model, 2);
    CHECK_EQ_U(c.mmx, 0);
    CHECK_EQ_U(c.max_ext, 0);
    CHECK_EQ_U(c.amd3dnow, 0);
    CHECK_EQ_U(c.prefetchw, 0);      /* a decode that ignored max_ext would say 1 here: #UD */
    CHECK_EQ_U(c.femms, 0);
    CHECK_EQ_U(c.l1d_kb, 0);
    CHECK_EQ_U(c.l2_kb, 0);
    /* an AMD whose extended leaves stop at 0x80000001: its caches stay unreported */
    rc_cpu_decode(&c, AMD0, K7_L1, 0x80000001u, K7_E1, K7_E5, K7_E6);
    CHECK_EQ_U(c.prefetchw, 1);
    CHECK_EQ_U(c.l1d_kb, 0);
    CHECK_EQ_U(c.l2_kb, 0);
}

static uint32_t pk[8192];

TEST(the_packet_stream)
{
    size_t n = rc_packets(pk, 8192, 699926u, 20261222u), i;
    uint64_t sum = 0;
    int bad = 0;
    CHECK_EQ_U(n, 1523);             /* ringcost's default frame and seed: its Wine run said 1523 */
    for (i = 0; i < n; i++) {
        sum += pk[i];
        if (pk[i] < 4 || pk[i] > RC_MAX_PACKET || (pk[i] & 3))
            bad++;
    }
    CHECK_EQ_U(sum, 699924u);        /* 699926 rounded down to a whole dword */
    CHECK_EQ_I(bad, 0);
    {
        static uint32_t again[8192];
        size_t m = rc_packets(again, 8192, 699926u, 20261222u);
        CHECK_EQ_U(m, n);
        CHECK(memcmp(again, pk, n * sizeof(uint32_t)) == 0, "the same seed gives the same stream");
        m = rc_packets(again, 8192, 699926u, 7u);
        CHECK(m != n || memcmp(again, pk, n * sizeof(uint32_t)) != 0, "another seed gives another stream");
    }
    CHECK_EQ_U(rc_packets(pk, 100, 699926u, 1u), 0);     /* too small an array: refused, never overrun */
    CHECK_EQ_U(rc_packets(pk, 8192, 2u, 1u), 0);         /* under a dword: nothing to send */
    n = rc_packets(pk, 8192, 100u, 3u);                   /* a frame smaller than a packet: one remainder */
    sum = 0;
    for (i = 0; i < n; i++)
        sum += pk[i];
    CHECK_EQ_U(sum, 100u);
}

TEST(the_ring_wraps_as_makeroom_does)
{
    CHECK_EQ_U(rc_place(0, 896, 16384), 0);
    CHECK_EQ_U(rc_place(16384 - 896 - 64, 896, 16384), 16384 - 896 - 64);   /* ends 64 short: stays */
    CHECK_EQ_U(rc_place(16384 - 896 - 63, 896, 16384), 0);                  /* 63 short: wraps */
    CHECK_EQ_U(rc_place(1000, 8192, 8192), 0);
    CHECK_EQ_U(rc_place(65536 - 8192 - 64, 8192, 65536), 65536 - 8192 - 64);
}

TEST(the_median_and_the_json_text)
{
    uint64_t a[5] = { 9, 1, 7, 3, 5 }, b[4] = { 4, 1, 3, 2 };
    char out[16];
    CHECK_EQ_U(rc_median_u64(a, 5), 5);
    CHECK_EQ_U(rc_median_u64(b, 4), 2);   /* the lower middle */
    CHECK_EQ_U(rc_median_u64(a, 0), 0);
    rc_json_str(out, sizeof out, "a\"b\\c\x01\xe9");
    CHECK(strcmp(out, "a\\\"b\\\\c??") == 0, "quotes and backslashes escaped, other bytes '?'");
    rc_json_str(out, 8, "abcdefghijkl");
    CHECK(strlen(out) < 8, "truncated inside the buffer");
    rc_json_str(out, sizeof out, "Service Pack 3");
    CHECK(strcmp(out, "Service Pack 3") == 0, "plain text unchanged");
}

MUNIT_MAIN("ringcost logic (ringcost_logic.h)", {
    RUN(the_athlon_xp_2400);
    RUN(an_intel_cpu_has_prefetchw_from_its_prfchw_bit_and_no_femms);
    RUN(no_extended_leaves_means_no_extended_feature);
    RUN(the_packet_stream);
    RUN(the_ring_wraps_as_makeroom_does);
    RUN(the_median_and_the_json_text);
})
