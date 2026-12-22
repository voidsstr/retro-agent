/* test_glidelab_overlap.c - TRUE-SOURCE test of voodoo-cleanroom/vcr-kmd/tools/glidelab_ov.h,
 * the arithmetic of glidelab's overlap mode (2026-12-22).
 *
 * Why the mode exists: on .124 (V5 6000, PCI-66 behind the HiNT bridge) our Glide sends its
 * commands by write-combined CPU stores into a FIFO in card memory, ~230 MB/s
 * (perf_1220/tris), and in RtCW 27.6 % of a frame is the CPU stalled on those stores
 * (perf_1221/rtstk). The chip cannot bus-master (docs/research/v5-1221/host-fifo.md), so
 * the transfer can only be hidden under CPU work - and only as far as the CPU can get
 * ahead of the bus. overlap measures that lead: groups of K triangles, each followed by S
 * us of register-only spin; hidden = triangles alone + spin alone - the two together.
 *
 * Compiled here against an msvcrt-style _snprintf (glidelab.c's OV_SNPRINTF: -1 when the
 * output does not fit, no NUL when it fits exactly), and asserted:
 *   - --ov-k / --ov-spin parse as documented and refuse everything else - a repeat, an
 *     order, a sign, a leading zero, a K that does not divide the 1536-triangle batch, a
 *     spin above 100 us or finer than 1 ns, a spin list not starting at 0, a 9th entry -
 *     never clamped, never dropped;
 *   - the cells run K-major, S-minor, each pointing at its own K's S = 0 cell;
 *   - the TSC arithmetic: ticks = ns x MHz / 1000 rounded, 0 spins none, the MHz from a
 *     timed stretch, 0 for an empty one; the spin waits at least what it is asked;
 *   - the hidden time: tri + spin - comb, the fraction of the shorter, the bus bytes -
 *     full overlap reads 1, none reads 0, a cell without spin reads null;
 *   - the RESULT's cells array fits OV_OUT_BYTES in the worst case (64 cells x 32 rounds)
 *     and a buffer one byte short of any output is refused, never written past.
 */
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "munit.h"

/* msvcrt's _snprintf, which glidelab.exe's OV_SNPRINTF is: at most n characters, the
 * length when it fits (no NUL when it is exactly n), else -1 */
static int ms_snprintf(char *buf, size_t n, const char *fmt, ...)
{
    char tmp[4096];
    va_list ap;
    int len;
    va_start(ap, fmt);
    len = vsnprintf(tmp, sizeof tmp, fmt, ap);
    va_end(ap);
    if (len < 0 || (size_t)len >= sizeof tmp)
        return -1;
    if ((size_t)len > n) {
        memcpy(buf, tmp, n);
        return -1;
    }
    memcpy(buf, tmp, (size_t)len);
    if ((size_t)len < n)
        buf[len] = 0;
    return len;
}
#define OV_SNPRINTF ms_snprintf
#include "../../voodoo-cleanroom/vcr-kmd/tools/glidelab_ov.h"

static int near(double a, double b) { return fabs(a - b) < 1e-9; }

TEST(k_lists_parse_and_refuse_as_documented)
{
    int k[OV_MAX_LIST + 2];
    const char *why = NULL;
    static const char *const bad[] = {
        "", "0", "01", "-1", "+1", "5", "7", "10", "1537", "3072", "12345", "99999999999",
        "1,1", "2,1", "1,,2", "1,", ",1", "1;2", "1 ,2", " 1", "1, 2", "1,2,3,4,6,8,12,16,24",
        "1.0", "0x10", NULL };
    int i;
    CHECK_EQ_I(ov_parse_k("1,2,4,8,16,32", k, &why), 6);
    CHECK(k[0] == 1 && k[1] == 2 && k[2] == 4 && k[3] == 8 && k[4] == 16 && k[5] == 32,
          "the default K list");
    CHECK_EQ_I(ov_parse_k("1536", k, &why), 1);
    CHECK_EQ_I(k[0], 1536);
    CHECK_EQ_I(ov_parse_k("3,96,768", k, &why), 3);
    CHECK(k[0] == 3 && k[1] == 96 && k[2] == 768, "3, 96, 768 divide 1536");
    CHECK_EQ_I(ov_parse_k("1,2,3,4,6,8,12,16", k, &why), 8);      /* the most a list holds */
    for (i = 0; bad[i]; i++) {
        why = NULL;
        if (ov_parse_k(bad[i], k, &why) != -1 || !why) {
            fprintf(stderr, "    --ov-k \"%s\" was not refused\n", bad[i]);
            CHECK(0, "a bad --ov-k list is refused, with a reason");
        } else if (strchr(why, '"') || strchr(why, '\\')) {
            CHECK(0, "the reason goes into a RESULT string: no quote, no backslash");
        }
    }
    why = NULL;
    CHECK_EQ_I(ov_parse_k(NULL, k, &why), -1);
    CHECK(why != NULL, "no list at all is refused");
}

TEST(spin_lists_parse_and_refuse_as_documented)
{
    unsigned ns[OV_MAX_LIST + 2];
    const char *why = NULL;
    static const char *const bad[] = {
        "", "0.5", "1", "0,", ",0", "0,,1", ".5", "0,.5", "0,1.", "0,1.0001", "0,100.001",
        "0,101", "0,1000", "0,00.5", "0,01", "0,-1", "0,+1", "0,1e3", "0,1,1", "0,2,1",
        "0,0", "0;1", "0, 1", "0,1,2,3,4,5,6,7,8", "-0", "0,0.0", NULL };
    int i;
    CHECK_EQ_I(ov_parse_spin("0,0.5,1,2,4", ns, &why), 5);
    CHECK(ns[0] == 0 && ns[1] == 500 && ns[2] == 1000 && ns[3] == 2000 && ns[4] == 4000,
          "the default spin list, in ns");
    CHECK_EQ_I(ov_parse_spin("0", ns, &why), 1);
    CHECK_EQ_I(ov_parse_spin("0.000,0.001,0.01,0.1,12.25,99.999,100", ns, &why), 7);
    CHECK(ns[0] == 0 && ns[1] == 1 && ns[2] == 10 && ns[3] == 100 && ns[4] == 12250 &&
          ns[5] == 99999 && ns[6] == 100000, "decimals scale to ns; 100 us is the most");
    CHECK_EQ_I(ov_parse_spin("0,1,2,3,4,5,6,7", ns, &why), 8);
    for (i = 0; bad[i]; i++) {
        why = NULL;
        if (ov_parse_spin(bad[i], ns, &why) != -1 || !why) {
            fprintf(stderr, "    --ov-spin \"%s\" was not refused\n", bad[i]);
            CHECK(0, "a bad --ov-spin list is refused, with a reason");
        } else if (strchr(why, '"') || strchr(why, '\\')) {
            CHECK(0, "the reason goes into a RESULT string: no quote, no backslash");
        }
    }
    why = NULL;
    CHECK_EQ_I(ov_parse_spin("0.5,1", ns, &why), -1);
    CHECK(why && strstr(why, "first entry is 0"), "a list without the S = 0 cell says why");
}

TEST(cells_run_k_major_s_minor_each_with_its_own_base)
{
    static ov_cell_t c[OV_MAX_CELLS];
    const int k[] = { 1, 2, 4, 8, 16, 32 };
    const unsigned s[] = { 0, 500, 1000, 2000, 4000 };
    int i, n = ov_cells(k, 6, s, 5, c);
    CHECK_EQ_I(n, 30);
    for (i = 0; i < n; i++) {
        CHECK_EQ_I(c[i].k, k[i / 5]);
        CHECK_EQ_U(c[i].s_ns, s[i % 5]);
        CHECK_EQ_I(c[i].groups, 1536 / k[i / 5]);
        CHECK_EQ_I(c[i].groups * c[i].k, OV_TRIS_BATCH);     /* a batch is 1536 triangles */
        CHECK_EQ_I(c[i].base, (i / 5) * 5);
        CHECK_EQ_U(c[c[i].base].s_ns, 0);                    /* the base has no spin */
        CHECK_EQ_I(c[c[i].base].k, c[i].k);                  /* ... and the same K */
    }
}

TEST(the_tsc_arithmetic)
{
    CHECK_EQ_U(ov_ticks(0, 2000.0), 0);
    CHECK_EQ_U(ov_ticks(500, 2000.0), 1000);
    CHECK_EQ_U(ov_ticks(4000, 2000.5), 8002);
    CHECK_EQ_U(ov_ticks(100000, 3000.0), 300000);
    CHECK_EQ_U(ov_ticks(1, 1999.4), 2);          /* 1.9994 rounds to 2 */
    CHECK_EQ_U(ov_ticks(1, 0.4), 0);             /* below a tick: no spin */
    CHECK_EQ_U(ov_ticks(500, 0.0), 0);           /* no rate: no spin */
    CHECK_EQ_U(ov_ticks(500, -5.0), 0);
    /* 100 ms of the PM timer (3.579545 MHz) across 200 M ticks: 2000 MHz */
    CHECK(near(ov_mhz(200000000ull, 357954, 3579545), 200000000.0 * 3579545 / 357954 / 1e6),
          "MHz = ticks x counter rate / counter ticks");
    CHECK(fabs(ov_mhz(200000000ull, 357954, 3579545) - 2000.0) < 0.01, "about 2000 MHz");
    CHECK_EQ_I((int)ov_mhz(12345, 0, 3579545), 0);
    CHECK_EQ_I((int)ov_mhz(12345, -1, 3579545), 0);
    CHECK_EQ_I((int)ov_mhz(12345, 100, 0), 0);
}

TEST(the_spin_waits_what_it_is_asked_and_zero_waits_nothing)
{
#ifdef OV_HAVE_TSC
    int i;
    for (i = 0; i < 5; i++) {
        uint64_t t0 = ov_rdtsc(), t1, t2;
        ov_spin(200000);
        t1 = ov_rdtsc();
        CHECK(t1 - t0 >= 200000, "a spin of 200000 ticks lasts at least 200000 ticks");
        ov_spin(0);
        t2 = ov_rdtsc();
        CHECK(t2 - t1 < 200000, "a spin of 0 returns at once");
    }
#else
    printf("    (no x86 TSC on this host: the spin itself not run)\n");
#endif
}

static void fill(ov_cell_t *c, int rounds, const double *comb, const double *spin)
{
    int r;
    for (r = 0; r < rounds; r++) {
        c->comb[r] = comb[r];
        c->spin[r] = spin[r];
    }
}

TEST(hidden_is_tri_plus_spin_minus_comb)
{
    static ov_cell_t c[OV_MAX_CELLS];
    const int k[] = { 4 };
    const unsigned s[] = { 0, 1000, 3000, 5000 };
    /* K 4 = 448 bytes a group; triangles alone 2 us a group, one round an outlier */
    const double tri[] = { 2.0, 2.0, 9.0 }, none[] = { 0.001, 0.001, 0.001 };
    const double c1[] = { 2.5, 2.5, 2.5 }, s1[] = { 1.0, 1.0, 1.0 };       /* half of 1 us hidden */
    const double c3[] = { 3.0, 3.0, 3.0 }, s3[] = { 3.0, 3.0, 3.0 };       /* all of 2 us hidden */
    const double c5[] = { 7.0, 7.0, 7.0 }, s5[] = { 5.0, 5.0, 5.0 };       /* none hidden */
    ov_row_t r;
    int n = ov_cells(k, 1, s, 4, c);
    CHECK_EQ_I(n, 4);
    fill(&c[0], 3, tri, none);
    fill(&c[1], 3, c1, s1);
    fill(&c[2], 3, c3, s3);
    fill(&c[3], 3, c5, s5);

    ov_row(&c[1], &c[c[1].base], 3, 448.0, &r);
    CHECK(near(r.tri_us, 2.0), "tri = the S = 0 cell's median (the 9.0 round is out)");
    CHECK(near(r.comb_us, 2.5) && near(r.spin_us, 1.0), "the medians");
    CHECK(near(r.hidden_us, 0.5), "hidden = 2 + 1 - 2.5");
    CHECK(r.frac_ok && near(r.frac, 0.5), "half of the shorter (the spin) hidden");
    CHECK(r.bytes_ok && near(r.bytes, 112.0), "0.5 us of a 448-byte, 2 us group = 112 bytes");

    ov_row(&c[2], &c[c[2].base], 3, 448.0, &r);
    CHECK(near(r.hidden_us, 2.0) && near(r.frac, 1.0), "comb = max(tri, spin): all hidden");
    CHECK(near(r.bytes, 448.0), "the whole group's bus time hidden");

    ov_row(&c[3], &c[c[3].base], 3, 448.0, &r);
    CHECK(near(r.hidden_us, 0.0) && near(r.frac, 0.0), "comb = tri + spin: none hidden");

    ov_row(&c[0], &c[c[0].base], 3, 448.0, &r);
    CHECK(near(r.tri_us, r.comb_us), "the S = 0 cell is its own triangles-alone time");
    CHECK(!r.frac_ok && !r.bytes_ok, "no spin, nothing to hide: null, not a number");

    /* no rounds run (the focus lost in round 0): zeros, and no division */
    ov_row(&c[1], &c[c[1].base], 0, 448.0, &r);
    CHECK(near(r.comb_us, 0) && !r.frac_ok && !r.bytes_ok, "no rounds: no fraction, no bytes");
}

TEST(the_median)
{
    const double odd[] = { 5, 1, 4, 2, 3 }, even[] = { 4, 1, 3, 2 }, one[] = { 7 };
    CHECK(near(ov_median(odd, 5), 3.0), "odd count: the middle one");
    CHECK(near(ov_median(even, 4), 2.5), "even count: the mean of the middle two");
    CHECK(near(ov_median(one, 1), 7.0), "one value");
    CHECK(near(ov_median(odd, 0), 0.0), "none: 0");
}

static int count(const char *s, const char *sub)
{
    int n = 0;
    for (s = strstr(s, sub); s; s = strstr(s + 1, sub))
        n++;
    return n;
}

TEST(the_lists_echo_what_was_parsed)
{
    char out[256];
    int k[OV_MAX_LIST];
    unsigned ns[OV_MAX_LIST];
    const char *why = NULL;
    const int nk = ov_parse_k("1,2,4,8,16,32", k, &why), nn = ov_parse_spin("0,0.5,1,2,4", ns, &why);
    const int len = ov_format_lists(out, sizeof out, k, nk, ns, nn);
    const char *want = "\"k\":[1,2,4,8,16,32],\"spin_us\":[0.000,0.500,1.000,2.000,4.000],";
    CHECK_EQ_I(len, (int)strlen(want));
    CHECK(len > 0 && !strcmp(out, want), "\"k\" and \"spin_us\" as parsed");
}

TEST(the_result_fits_and_a_short_buffer_is_refused)
{
    static ov_cell_t c[OV_MAX_CELLS];
    static char out[OV_OUT_BYTES];
    static char small[4096];
    int k[OV_MAX_LIST];
    unsigned ns[OV_MAX_LIST];
    const char *why = NULL;
    int nk, nn, n, i, r, len, cap;

    /* the default sweep, 5 rounds, realistic numbers */
    nk = ov_parse_k("1,2,4,8,16,32", k, &why);
    nn = ov_parse_spin("0,0.5,1,2,4", ns, &why);
    n = ov_cells(k, nk, ns, nn, c);
    for (i = 0; i < n; i++)
        for (r = 0; r < 5; r++) {
            c[i].comb[r] = 0.49 * c[i].k + c[i].s_ns / 1000.0 * 0.8;
            c[i].spin[r] = c[i].s_ns / 1000.0 + 0.01;
        }
    len = ov_format_cells(out, sizeof out, c, n, 5, 112.0);
    CHECK(len > 0 && len < 12000, "the default sweep's cells: about 9 KB");
    CHECK_EQ_I(count(out, "{\"k\":"), 30);
    CHECK_EQ_I(count(out, "{"), count(out, "}"));
    CHECK_EQ_I(count(out, "["), count(out, "]"));
    CHECK_EQ_I(count(out, "\"hidden_frac\":null"), 6);       /* the six S = 0 cells */
    CHECK(!strncmp(out, "\"cells\":[{\"k\":1,\"spin_us\":0.000,", 31), "the first cell");
    CHECK(len > 0 && out[len - 1] == ']' && out[len] == 0, "ends the array");
    printf("    default sweep: %d bytes of cells\n", len);

    /* the worst case: 8 x 8 cells, 32 rounds, every number at its widest plausible */
    nk = ov_parse_k("1,2,3,4,6,8,12,16", k, &why);
    nn = ov_parse_spin("0,1.5,2.5,3.5,4.5,5.5,6.5,99.999", ns, &why);
    CHECK_EQ_I(nk * nn, OV_MAX_CELLS);
    n = ov_cells(k, nk, ns, nn, c);
    for (i = 0; i < n; i++)
        for (r = 0; r < OV_MAX_ROUNDS; r++) {
            c[i].comb[r] = 99999.9999;
            c[i].spin[r] = -9999.9999;
        }
    /* the RESULT's other fields take < 1 KB of the buffer before the cells */
    len = ov_format_cells(out, sizeof out - 1024, c, n, OV_MAX_ROUNDS, 112.0);
    CHECK(len > 0, "64 cells x 32 rounds fit OV_OUT_BYTES with 1 KB for the rest");
    printf("    worst case: %d bytes of cells, %d available\n", len, OV_OUT_BYTES - 1024);

    /* every buffer shorter than output + NUL is refused, whatever the cut */
    n = ov_cells(k, 2, ns, 2, c);
    for (i = 0; i < n; i++)
        for (r = 0; r < 3; r++) {
            c[i].comb[r] = 1.25 * (i + 1);
            c[i].spin[r] = 0.5 * i;
        }
    len = ov_format_cells(small, sizeof small, c, n, 3, 112.0);
    CHECK(len > 0 && len < (int)sizeof small - 1, "the small case fits the big buffer");
    for (cap = 0; cap <= len; cap++) {
        char *buf = malloc((size_t)cap + 8);
        memset(buf, 'Z', (size_t)cap + 8);
        if (ov_format_cells(buf, (size_t)cap, c, n, 3, 112.0) != -1) {
            fprintf(stderr, "    cap %d (output %d) was not refused\n", cap, len);
            CHECK(0, "a buffer without room for the NUL is refused");
        }
        for (i = cap; i < cap + 8; i++)
            if (buf[i] != 'Z')
                CHECK(0, "nothing is written past the buffer");
        free(buf);
    }
    {
        char *buf = malloc((size_t)len + 1);
        CHECK_EQ_I(ov_format_cells(buf, (size_t)len + 1, c, n, 3, 112.0), len);
        CHECK(!strcmp(buf, small), "with room for the NUL: the same text");
        free(buf);
    }
    for (cap = 0; cap <= 60; cap++) {
        char buf[64];
        const int w = ov_format_lists(buf, (size_t)cap, k, 2, ns, 2);
        const int full = ov_format_lists(small, sizeof small, k, 2, ns, 2);
        if (cap > full ? w != full : w != -1)
            CHECK(0, "the lists: refused exactly when they do not fit");
    }
}

MUNIT_MAIN("glidelab overlap (glidelab_ov.h)", {
    RUN(k_lists_parse_and_refuse_as_documented);
    RUN(spin_lists_parse_and_refuse_as_documented);
    RUN(cells_run_k_major_s_minor_each_with_its_own_base);
    RUN(the_tsc_arithmetic);
    RUN(the_spin_waits_what_it_is_asked_and_zero_waits_nothing);
    RUN(hidden_is_tri_plus_spin_minus_comb);
    RUN(the_median);
    RUN(the_lists_echo_what_was_parsed);
    RUN(the_result_fits_and_a_short_buffer_is_refused);
})
