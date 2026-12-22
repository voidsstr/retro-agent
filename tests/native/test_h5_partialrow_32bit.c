/* test_h5_partialrow_32bit.c
 *
 * OUR h5 (Voodoo 4/5) Glide's partial-row texture download - fork
 * voidsstr/retro3dfx-glide, branch retro3dfx-094k-h9, commit 83a06f2
 * "h5: PARTIALROW-32BIT (H9)" on top of 094i (2b5366c). Clean-room lane, NOT
 * the vintage retro-3dfx Glide. Shared C code: the C build (glide3x_h5.dll)
 * and the asm build (glide3x_h5_x86.dll) both carry it.
 *
 * This file compiles h5partialrow_h9_pin.h beside it: a byte-identical copy of
 * the fix commit's glide3x/h5/glide3/src/h5partialrow.h
 * (tests/python/test_h5_partialrow_32bit.py keeps the two equal, and also runs
 * the TRUE gtexdl.c / xtexdl_def.c / gpci.c code over a simulated texture
 * memory - this file is the model; that one is the proof on real code).
 *
 * The defect (voodoo-cleanroom README 16.1 H9, OPEN in 094i and in every
 * build before it): grTexDownloadMipMapLevelPartialRowExt (gtexdl.c) aligns
 * min_s down to an even texel at 32 bpp, rounds a width above one up to even,
 * and picks the column as width >> 1. A 32-bit row patch that is two texels
 * wide after the alignment - two texels at an even s, or ONE texel at an odd s
 * (aligned down to s - 1) - went to column 1. Column 1 of the 32-bit row is
 * _grTexDownload_Default_32_1 in every table (C, 3DNow!, MMX, SSE2): ONE
 * dword a row. The second texel was never sent. Our MesaFX ICD sends every
 * glTexSubImage2D patch narrower than its level this way, a row a call
 * (fxtexman.c fxTMReloadSubRect, ICD 0.1.74+): Quake II's dynamic lightmaps.
 *
 * The fix (h5partialrow.h h5PartialRow32WidthSel): a 32-bit row of two
 * dwords goes to column 2 - the column the whole-level download
 * (grTexDownloadMipmapLevelPartial: max_s = widthSel = width at 32 bpp) gives
 * a 2-wide 32-bit level: _grTexDownload_Default_32_WideS (C table),
 * _grTexDownload_3DNow_MMX / _grTexDownload_MMX (asm build), two dwords a
 * step, so one step. Every other row keeps its column.
 *
 * Model: gtexdl.c's selection arithmetic (094i 2b5366c + the fix, replicated
 * below) and gpci.c's proc tables (the four CPU tables and the null one), each
 * routine reduced to which texels of the row it writes. Asserted, fixed AND
 * old (094i) values:
 *  (a) the rule moves only a 32-bit row of exactly two dwords, to column 2,
 *      and column 2 of the 32-bit row writes two dwords in every table;
 *  (b) FIXED: every texel of every 8/16/32-bit row patch [s0, s1] is sent,
 *      nothing past the row's end, every row ends - C, 3DNow! and MMX tables,
 *      exhaustive for level widths 1..256 (and every 1-texel patch to 2048);
 *  (c) OLD: the misses are EXACTLY the H9 rows (32 bpp, two texels after the
 *      alignment) - 510 of them for widths 2..256, in all three tables - and
 *      no 8/16-bit row misses;
 *  (d) only those rows change routine; 8/16-bit and every other 32-bit row
 *      keep their (formatSel, widthSel, max_s);
 *  (e) a full 32-bit row picks the routine and dword count the whole-level
 *      download picks for that level (the packet layout the chip is sent
 *      everywhere else), and so does the moved 2-dword row;
 *  (f) the moved row stays in the table: the null table's column 2 is null;
 *  (g) the texBytes counter (PARTIALROW-TEXBYTES) is unchanged: it counted
 *      max_s = 2 dwords for an H9 row before the fix, while one was sent.
 */
#include "munit.h"
#include <string.h>

#include "h5partialrow_h9_pin.h"
#define H5PR_FROM "pinned copy: tests/native/h5partialrow_h9_pin.h (fork 83a06f2)"

/* ---- the routines (xtexdl_def.c, xtexdl.asm), one row, t == max_t -------- */
enum rk {
    D4_4, D4_8, D4_WIDE,
    D8_1, D8_2, D8_4, D8_WIDE,      /* 8_1: one byte (masked); 8_2: two bytes (mask 0x0C) */
    D16_1, D16_2, D16_WIDE,         /* 16_1: one texel (mask 0x0C); 16_2: one dword */
    D32_1, D32_WIDE,                /* 32_1 writes ONE dword whatever max_s says */
    ASM_X2,                         /* _grTexDownload_3DNow_MMX / _MMX / _SSE2_64: 2 a step, stop at 0 */
    ASM_X4,                         /* _grTexDownload_SSE2_128: 4 a step, stop at 0 */
    NULLP                           /* _grTexDownload_null: the lost-context table */
};
enum tab { T_C, T_3DNOW, T_MMX, T_SSE2, NTAB };
static const char *const tab_name[NTAB] = { "C", "3DNow!", "MMX", "SSE2" };

/* gpci.c _texDownloadProcs[table][formatSel][widthSel] (094i, unchanged by the fix) */
static const enum rk procs[NTAB][4][5] = {
    { { D4_4, D4_8, D4_WIDE, D4_WIDE, D4_WIDE }, { D8_1, D8_2, D8_4, D8_WIDE, D8_WIDE },
      { D16_1, D16_2, D16_WIDE, D16_WIDE, D16_WIDE }, { D32_1, D32_1, D32_WIDE, D32_WIDE, D32_WIDE } },
    { { D4_4, D4_8, ASM_X2, ASM_X2, ASM_X2 }, { D8_1, D8_2, D8_4, ASM_X2, ASM_X2 },
      { D16_1, D16_2, ASM_X2, ASM_X2, ASM_X2 }, { D32_1, D32_1, ASM_X2, ASM_X2, ASM_X2 } },
    { { D4_4, D4_8, ASM_X2, ASM_X2, ASM_X2 }, { D8_1, D8_2, D8_4, ASM_X2, ASM_X2 },
      { D16_1, D16_2, ASM_X2, ASM_X2, ASM_X2 }, { D32_1, D32_1, ASM_X2, ASM_X2, ASM_X2 } },
    { { D4_4, D4_8, ASM_X2, ASM_X4, ASM_X4 }, { D8_1, D8_2, D8_4, ASM_X2, ASM_X4 },
      { D16_1, D16_2, ASM_X2, ASM_X4, ASM_X4 }, { D32_1, D32_1, ASM_X2, ASM_X4, ASM_X4 } },
};
static const enum rk null_procs[4][5] = {
    { NULLP, NULLP, NULLP, NULLP, NULLP }, { NULLP, NULLP, NULLP, NULLP, NULLP },
    { NULLP, NULLP, NULLP, NULLP, NULLP }, { NULLP, NULLP, NULLP, NULLP, NULLP },
};

#define ENDLESS  (-1)   /* never reaches zero: runs on through the FIFO */
#define OVERRUN  (-2)   /* bounded, but writes one dword past its packet */

/* how many TEXELS of the row one call writes, from the aligned min_s on, or
 * ENDLESS / OVERRUN. The narrow routines (8_1, 8_2, 16_1) mask their dword
 * down to the texels they own; the others write whole dwords. */
static int row_texels(enum rk r, int max_s, int bpp)
{
    const int per_dword = 32 / bpp;
    switch (r) {
    case D8_1:  case D16_1: return 1;
    case D8_2:  return 2;
    case D16_2: case D32_1: return per_dword;           /* one dword */
    case D8_4:  return max_s * per_dword;               /* s < maxS, step 1 */
    case D8_WIDE: case D16_WIDE: case D32_WIDE:         /* s < maxS, s += 2 */
        return (max_s & 1) ? OVERRUN : max_s * per_dword;
    case ASM_X2:  return (max_s & 1) ? ENDLESS : max_s * per_dword;
    case ASM_X4:  return (max_s & 3) ? ENDLESS : max_s * per_dword;
    case NULLP:   return 0;
    default:      return ENDLESS;                       /* 4-bit: not this test */
    }
}

/* ---- gtexdl.c grTexDownloadMipMapLevelPartialRowExt, the selection only --- */
typedef struct { int download; unsigned formatSel, widthSel; int max_s; unsigned width; int min_s; } sel_t;

/* uncompressed 8/16/32 bpp (what our ICD sends); real_width: the level's
 * width; s0/s1: the caller's min_s/max_s (inclusive). fixed = 0: 094i (H10
 * rule only); fixed = 1: + the H9 rule (h5PartialRow32WidthSel). */
static sel_t pr_select(int bpp, int real_width, int s0, int s1, int fixed)
{
    sel_t r = { 1, 0, 0, 0, 0, 0 };
    int min_s = s0, max_s = s1;
    unsigned width;

    max_s++;                                   /* "We increment this" */
    width = (unsigned) max_s;
    if (bpp == 8) min_s &= ~7;
    else if (bpp == 16) min_s &= ~3;
    else if (bpp == 32) min_s &= ~1;
    width -= (unsigned) min_s;
    if (bpp == 8 && width == 3) width = (width + 3) & ~3u;
    else if (bpp == 8 && width > 4) width = (width + 7) & ~7u;
    else if (bpp == 16 && width > 2) width = (width + 3) & ~3u;
    else if (bpp == 32 && width > 1) width = (width + 1) & ~1u;
    if (min_s + (int) width > real_width && real_width > min_s)
        width = (unsigned) (real_width - min_s);
    if (!width) { r.download = 0; return r; }
    r.min_s = min_s;
    r.widthSel = width >> 1;
    switch (bpp) {
    case 8:  r.formatSel = 1; max_s = (int) (width >> 2); break;
    case 16: r.formatSel = 2; max_s = (int) (width >> 1); break;
    case 32: r.formatSel = 3; max_s = (int) width; break;
    }
    if (max_s <= 0) max_s = 1;
    if (r.widthSel > 3) r.widthSel = 4;
    /* [retro3dfx PARTIALROW-4BIT] (094i and the fix alike) */
    r.widthSel = (unsigned) h5PartialRowWidthSel(r.formatSel, r.widthSel, (unsigned long) max_s);
    if (fixed)                                 /* [retro3dfx PARTIALROW-32BIT] H9 */
        r.widthSel = (unsigned) h5PartialRow32WidthSel(r.formatSel, r.widthSel, (unsigned long) max_s);
    r.max_s = max_s;
    r.width = width;
    return r;
}

/* grTexDownloadMipmapLevelPartial (the whole-level download), uncompressed:
 * the routine and dword count it gives a level of this width */
static sel_t level_select(int bpp, int width)
{
    sel_t r = { 1, 0, 0, 0, (unsigned) width, 0 };
    switch (bpp) {
    case 32: r.formatSel = 3; r.max_s = width; r.widthSel = (unsigned) width; break;
    case 8:  r.formatSel = 1; r.widthSel = (width == 8) ? 3u : (unsigned) (width >> 1);
             r.max_s = width >> 2; break;
    default: r.formatSel = 2; r.max_s = width >> 1; r.widthSel = (unsigned) (width >> 1); break;
    }
    if (r.max_s < 1) r.max_s = 1;
    if (r.widthSel > 4) r.widthSel = 4;
    return r;
}

static enum rk routine(enum tab t, sel_t s) { return procs[t][s.formatSel][s.widthSel]; }

/* 1: every texel of [s0, s1] is written and nothing past the row; 0: a texel
 * is missed; -1: the routine overruns or never ends; -2: past the row */
static int covers(enum tab t, sel_t s, int bpp, int real_width, int s0, int s1)
{
    int n;
    if (!s.download) return 0;
    n = row_texels(routine(t, s), s.max_s, bpp);
    if (n < 0) return -1;
    if (s.min_s + n > real_width) return -2;
    return (s.min_s <= s0 && s.min_s + n - 1 >= s1) ? 1 : 0;
}

/* the H9 rows: 32 bpp, two texels after the 64-bit alignment */
static int is_h9(int bpp, int real_width, int s0, int s1)
{
    sel_t s = pr_select(bpp, real_width, s0, s1, 0);
    return bpp == 32 && s.download && s.width == 2;
}

static const enum tab built[] = { T_C, T_3DNOW, T_MMX };   /* what build-stack.sh compiles */

/* ---- tests ------------------------------------------------------------------ */
TEST(h9_rule_moves_only_a_two_dword_32bit_row_to_column_2)
{
    unsigned long f, w, m;
    int t;
    for (f = 0; f <= 3; f++)
        for (w = 0; w <= 4; w++)
            for (m = 1; m <= 4096; m++)
                CHECK_EQ_U(h5PartialRow32WidthSel(f, w, m), (f == 3 && m == 2) ? 2 : w);
    /* the H10 rule is untouched: still only an odd 4-bit row moves */
    for (w = 0; w <= 4; w++)
        for (m = 1; m <= 64; m++) {
            CHECK_EQ_U(h5PartialRowWidthSel(0, w, m), (w > 1 && (m & 1)) ? 1 : w);
            CHECK_EQ_U(h5PartialRowWidthSel(3, w, m), w);
        }
    /* column 2 of the 32-bit row writes two dwords in every table (SSE2's
     * _grTexDownload_SSE2_64 included), column 1 one; the null table is null */
    for (t = 0; t < NTAB; t++) {
        CHECK_EQ_I(row_texels(procs[t][3][2], 2, 32), 2);
        CHECK_EQ_I(row_texels(procs[t][3][1], 2, 32), 1);
    }
    CHECK_EQ_I(row_texels(null_procs[3][2], 2, 32), 0);
}

TEST(fixed_every_texel_of_every_row_patch_is_sent)
{
    static const int bpps[] = { 8, 16, 32 };
    long rows = 0, bad = 0;
    unsigned b, k;
    for (b = 0; b < 3; b++) {
        int rw;
        for (rw = 1; rw <= 256; rw <<= 1) {
            int s0, s1;
            for (s0 = 0; s0 < rw; s0++)
                for (s1 = s0; s1 < rw; s1++) {
                    sel_t s = pr_select(bpps[b], rw, s0, s1, 1);
                    rows++;
                    for (k = 0; k < sizeof built / sizeof built[0]; k++)
                        if (covers(built[k], s, bpps[b], rw, s0, s1) != 1) {
                            if (bad < 10)
                                fprintf(stderr, "    %d bpp, level %d, [%d,%d], %s table: %d\n", bpps[b],
                                        rw, s0, s1, tab_name[built[k]],
                                        covers(built[k], s, bpps[b], rw, s0, s1));
                            bad++;
                        }
                }
        }
        /* wider levels: every one-texel patch (Quake II's lightmap rows) */
        for (rw = 512; rw <= 2048; rw <<= 1) {
            int s;
            for (s = 0; s < rw; s++) {
                sel_t one = pr_select(bpps[b], rw, s, s, 1);
                rows++;
                for (k = 0; k < sizeof built / sizeof built[0]; k++)
                    if (covers(built[k], one, bpps[b], rw, s, s) != 1)
                        bad++;
            }
        }
    }
    CHECK(rows > 140000, "the sweep covered the row patches");
    CHECK_EQ_I(bad, 0);
}

TEST(old_misses_exactly_the_h9_rows)
{
    static const int bpps[] = { 8, 16, 32 };
    long miss[NTAB] = { 0 }, h9 = 0, other = 0, h9_not_missed = 0;
    unsigned b, k;
    for (b = 0; b < 3; b++) {
        int rw;
        for (rw = 1; rw <= 256; rw <<= 1) {
            int s0, s1;
            for (s0 = 0; s0 < rw; s0++)
                for (s1 = s0; s1 < rw; s1++) {
                    sel_t old = pr_select(bpps[b], rw, s0, s1, 0);
                    const int hit = is_h9(bpps[b], rw, s0, s1);
                    h9 += hit;
                    for (k = 0; k < sizeof built / sizeof built[0]; k++) {
                        const int c = covers(built[k], old, bpps[b], rw, s0, s1);
                        if (c == 0)
                            miss[built[k]]++;
                        if (c != 1 && !hit)
                            other++;
                        if (c == 1 && hit)
                            h9_not_missed++;
                    }
                }
        }
    }
    /* per level width rw >= 2: rw/2 two-texel patches at an even s and rw/2
     * one-texel patches at an odd s - 2 + 4 + ... + 256 = 510 */
    CHECK_EQ_I(h9, 510);
    for (k = 0; k < sizeof built / sizeof built[0]; k++)
        CHECK_EQ_I(miss[built[k]], 510);
    CHECK_EQ_I(other, 0);           /* nothing but the H9 rows was ever wrong */
    CHECK_EQ_I(h9_not_missed, 0);   /* and every H9 row was, in every table */
    /* the witness: a 1-texel patch at s = 5 of a 128-wide 32-bit level */
    {
        sel_t old = pr_select(32, 128, 5, 5, 0), now = pr_select(32, 128, 5, 5, 1);
        CHECK_EQ_I(old.min_s, 4);
        CHECK_EQ_I(old.max_s, 2);
        CHECK_EQ_U(old.widthSel, 1);
        CHECK_EQ_I(routine(T_C, old), D32_1);
        CHECK_EQ_I(row_texels(routine(T_C, old), old.max_s, 32), 1);   /* texel 4 only */
        CHECK_EQ_I(covers(T_C, old, 32, 128, 5, 5), 0);
        CHECK_EQ_U(now.widthSel, 2);
        CHECK_EQ_I(routine(T_C, now), D32_WIDE);
        CHECK_EQ_I(routine(T_3DNOW, now), ASM_X2);
        CHECK_EQ_I(row_texels(routine(T_C, now), now.max_s, 32), 2);   /* texels 4 and 5 */
        CHECK_EQ_I(covers(T_C, now, 32, 128, 5, 5), 1);
    }
}

TEST(only_the_h9_rows_change_routine)
{
    static const int bpps[] = { 8, 16, 32 };
    long moved = 0, h9 = 0;
    unsigned b;
    for (b = 0; b < 3; b++) {
        int rw;
        for (rw = 1; rw <= 256; rw <<= 1) {
            int s0, s1;
            for (s0 = 0; s0 < rw; s0++)
                for (s1 = s0; s1 < rw; s1++) {
                    sel_t old = pr_select(bpps[b], rw, s0, s1, 0);
                    sel_t now = pr_select(bpps[b], rw, s0, s1, 1);
                    const int hit = is_h9(bpps[b], rw, s0, s1);
                    const int diff = old.download != now.download || old.formatSel != now.formatSel
                                     || old.widthSel != now.widthSel || old.max_s != now.max_s
                                     || old.min_s != now.min_s;
                    h9 += hit;
                    moved += diff;
                    if (hit) {
                        /* column 1 -> 2, the same dwords counted, the same address */
                        CHECK(old.widthSel == 1 && now.widthSel == 2, "an H9 row moves from column 1 to 2");
                        CHECK(old.max_s == 2 && now.max_s == 2, "max_s stays 2");
                        CHECK(routine(T_C, old) == D32_1 && routine(T_C, now) == D32_WIDE, "C: 32_1 -> 32_WideS");
                        CHECK(routine(T_3DNOW, old) == D32_1 && routine(T_3DNOW, now) == ASM_X2,
                              "3DNow!: 32_1 -> _grTexDownload_3DNow_MMX");
                        CHECK(routine(T_MMX, old) == D32_1 && routine(T_MMX, now) == ASM_X2,
                              "MMX: 32_1 -> _grTexDownload_MMX");
                    } else {
                        CHECK(!diff, "every other row keeps its selection");
                    }
                }
        }
    }
    CHECK_EQ_I(h9, 510);
    CHECK_EQ_I(moved, h9);
}

TEST(a_full_32bit_row_and_the_moved_row_use_the_whole_level_layout)
{
    int rw, t;
    unsigned k;
    for (rw = 1; rw <= 2048; rw <<= 1) {
        sel_t full = pr_select(32, rw, 0, rw - 1, 1), lvl = level_select(32, rw);
        CHECK_EQ_I(full.max_s, lvl.max_s);
        /* the tables we build: columns 2..4 of the 32-bit row are one routine,
         * so the partial row's column (width >> 1) and the whole level's
         * (width, capped at 4) name the same code. The SSE2 table (never
         * built) does not: a 4-wide level is _grTexDownload_SSE2_64 one way
         * and _SSE2_128 the other - both send max_s dwords. */
        for (k = 0; k < sizeof built / sizeof built[0]; k++)
            CHECK_EQ_I(routine(built[k], full), routine(built[k], lvl));
        for (t = 0; t < NTAB; t++)
            CHECK_EQ_I(row_texels(routine((enum tab) t, full), full.max_s, 32),
                       row_texels(routine((enum tab) t, lvl), lvl.max_s, 32));
        if (rw == 2) {
            /* the 2-wide level: the whole-level download picks column 2 -
             * before the fix the partial row picked column 1 */
            sel_t old = pr_select(32, rw, 0, 1, 0);
            CHECK_EQ_U(lvl.widthSel, 2);
            CHECK_EQ_U(full.widthSel, 2);
            CHECK_EQ_U(old.widthSel, 1);
            CHECK(routine(T_C, old) != routine(T_C, lvl), "094i: not the whole-level routine");
        }
    }
    /* a two-texel patch inside any wider level gets the 2-wide level's routine */
    for (rw = 4; rw <= 2048; rw <<= 1) {
        sel_t two = pr_select(32, rw, rw / 2, rw / 2 + 1, 1), lvl2 = level_select(32, 2);
        for (t = 0; t < NTAB; t++)
            CHECK_EQ_I(routine((enum tab) t, two), routine((enum tab) t, lvl2));
        CHECK_EQ_I(two.max_s, lvl2.max_s);
    }
}

TEST(the_moved_row_stays_in_the_table_and_the_counter_is_unchanged)
{
    sel_t now = pr_select(32, 64, 9, 9, 1), old = pr_select(32, 64, 9, 9, 0);
    /* while the context is lost the same column is the null proc */
    CHECK_EQ_I(null_procs[now.formatSel][now.widthSel], NULLP);
    CHECK_EQ_I(row_texels(null_procs[now.formatSel][now.widthSel], now.max_s, 32), 0);
    /* PARTIALROW-TEXBYTES counts max_s * rows * 4: 8 bytes before and after -
     * before the fix 8 were counted and 4 sent; now 8 are counted and sent */
    CHECK_EQ_I(old.max_s * 4, 8);
    CHECK_EQ_I(now.max_s * 4, 8);
    CHECK_EQ_I(row_texels(routine(T_C, old), old.max_s, 32) * 4, 4);
    CHECK_EQ_I(row_texels(routine(T_C, now), now.max_s, 32) * 4, 8);
    /* the SSE2 table (USE_SSE2, never built): column 2 is _grTexDownload_SSE2_64,
     * which ends on max_s 2 - the H9 rows are fine there too */
    CHECK_EQ_I(covers(T_SSE2, now, 32, 64, 9, 9), 1);
}

MUNIT_MAIN("h5 Glide partial-row 32-bit column (PARTIALROW-32BIT, H9)",
    printf("  header: %s\n", H5PR_FROM);
    RUN(h9_rule_moves_only_a_two_dword_32bit_row_to_column_2);
    RUN(fixed_every_texel_of_every_row_patch_is_sent);
    RUN(old_misses_exactly_the_h9_rows);
    RUN(only_the_h9_rows_change_routine);
    RUN(a_full_32bit_row_and_the_moved_row_use_the_whole_level_layout);
    RUN(the_moved_row_stays_in_the_table_and_the_counter_is_unchanged);
)
