/* test_h5_partialrow_4bit.c
 *
 * OUR h5 (Voodoo 4/5) Glide's partial-row texture download - fork
 * voidsstr/retro3dfx-glide, branch retro3dfx-asm-104fa84, commit
 * "h5: PARTIALROW-4BIT" (clean-room lane, NOT the vintage retro-3dfx Glide).
 * This file compiles glide3x/h5/glide3/src/h5partialrow.h - the true source
 * when this checkout's fork clone carries it, else the byte-identical pinned
 * copy h5partialrow_pin.h beside this file (tests/python/
 * test_h5_glide_asm_build.py keeps the two equal).
 *
 * The defect (found 2026-12-16 by the review of the asm A/B build):
 * grTexDownloadMipMapLevelPartialRowExt (gtexdl.c) picks
 * texDownloadProcs[formatSel][widthSel] with widthSel = width >> 1 for every
 * format. For FXT1/DXT1 the width is the whole level's and max_s = width >> 3,
 * clamped to 1, so the 4- and 8-wide levels reached columns 2..4 with
 * max_s = 1. The C build runs _grTexDownload_Default_4_WideS there (s < max_s:
 * one dword). The asm build (glide3x_h5_x86.dll) runs _grTexDownload_3DNow_MMX
 * on an Athlon, _grTexDownload_MMX on a Pentium III (xtexdl.asm): two dwords a
 * step, stop at exactly zero bytes - from 4 bytes, never.
 *
 * The fix (h5partialrow.h h5PartialRowWidthSel): an ODD max_s of a 4-bit
 * level goes to column 1 - _grTexDownload_Default_4_8, the Default (C) proc
 * there in every table; everything else keeps its column. A column of the
 * dispatch table, not a direct call: while the context is lost the table is
 * the null one, and its column 1 is _grTexDownload_null.
 *
 * Model: gtexdl.c's selection arithmetic (104fa84, replicated below; the lines
 * it copies are pinned in the source by the python test) and the proc tables
 * of gpci.c (the four CPU tables and the null one), each routine reduced to
 * how many dwords it writes for a single row and whether it ends. Asserted,
 * fixed AND old values:
 *  (a) the old rule sends max_s = 1 into the asm routines (endless);
 *  (b) the fixed rule ends, with max_s dwords, in every table we build (C,
 *      3DNow!, MMX) for every 4-bit level width; the only odd max_s a level
 *      has is 1, and a hypothetical larger odd one is bounded too;
 *  (c) the C build writes the same dwords as before for every 4-bit width,
 *      and an even max_s keeps its column in every table;
 *  (d) every 8/16/32-bit partial row - what our ICD sends - picks the same
 *      routine as before, and in the C, 3DNow! and MMX tables none of them
 *      can loop (exhaustive); in the SSE2 table - never built - about half
 *      of them would, and a 16-wide 4-bit level still would (an SSE2 build
 *      needs this function's column choice reworked first);
 *  (e) the moved row stays in the table: the null table's column 1 is null;
 *  (f) KNOWN BUG, OPEN (voodoo-cleanroom README 16.1 H9), both builds, not
 *      fixed here: a 32-bit row patch two texels wide goes to column 1,
 *      _grTexDownload_Default_32_1, which sends ONE texel.
 */
#include "munit.h"
#include <string.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/h5partialrow.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/h5partialrow.h"
#    define H5PR_FROM "true source: voodoo-cleanroom/build/retro3dfx-glide h5partialrow.h"
#  endif
#endif
#ifndef H5PARTIALROW_H
#  include "h5partialrow_pin.h"
#  define H5PR_FROM "pinned copy: tests/native/h5partialrow_pin.h"
#endif

/* ---- the routines (xtexdl_def.c, xtexdl.asm), one row, t == max_t -------- */
enum rk {
    D4_4, D4_8, D4_WIDE,            /* 4-bit: 2 dwords / 1 dword / max_s, step 1 */
    D8_1, D8_2, D8_4, D8_WIDE,      /* 8-bit: narrow ones ignore max_s; WIDE steps 2 */
    D16_1, D16_2, D16_WIDE,
    D32_1, D32_WIDE,                /* 32_1 writes ONE dword whatever max_s says */
    ASM_X2,                         /* _grTexDownload_3DNow_MMX / _MMX / _SSE2_64: 2 a step, stop at 0 */
    ASM_X4,                         /* _grTexDownload_SSE2_128: 4 a step, stop at 0 */
    NULLP                           /* _grTexDownload_null: the lost-context table */
};
enum tab { T_C, T_3DNOW, T_MMX, T_SSE2, NTAB };
static const char *const tab_name[NTAB] = { "C", "3DNow!", "MMX", "SSE2" };

/* gpci.c _texDownloadProcs[table][formatSel][widthSel] */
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
/* the NULL download procs (gpci.c, the table's last row): what
 * gc->archDispatchProcs.texDownloadProcs points at while the context is lost */
static const enum rk null_procs[4][5] = {
    { NULLP, NULLP, NULLP, NULLP, NULLP }, { NULLP, NULLP, NULLP, NULLP, NULLP },
    { NULLP, NULLP, NULLP, NULLP, NULLP }, { NULLP, NULLP, NULLP, NULLP, NULLP },
};

#define ENDLESS  (-1)   /* never reaches zero: runs on through the FIFO */
#define OVERRUN  (-2)   /* bounded, but writes one dword past its packet */

/* dwords one row writes (t == max_t), or ENDLESS / OVERRUN */
static int row_dwords(enum rk r, int max_s)
{
    switch (r) {
    case D4_4:    return 2;                        /* one 4x4 DXT1 block */
    case D4_8: case D8_2: case D16_2: case D32_1: return 1;
    case D8_1: case D16_1: return 1;
    case D4_WIDE: case D8_4: return max_s;         /* s < maxS, step 1 */
    case D8_WIDE: case D16_WIDE: case D32_WIDE:    /* s < maxS, s += 2 */
        return (max_s & 1) ? OVERRUN : max_s;
    case ASM_X2:  return (max_s & 1) ? ENDLESS : max_s;
    case ASM_X4:  return (max_s & 3) ? ENDLESS : max_s;
    case NULLP:   return 0;
    }
    return ENDLESS;
}

/* ---- gtexdl.c grTexDownloadMipMapLevelPartialRowExt, the selection only --- */
typedef struct { int download; unsigned formatSel, widthSel; int max_s; unsigned width; } sel_t;

/* bpp: _grBitsPerTexel; compressed: FXT1/DXT1 (4) or DXT2-5 (8), for which the
 * source takes the LEVEL's width and ignores s; real_width: the level's width
 * (_grMipMapHostWH*); s0/s1: the caller's min_s/max_s (inclusive). */
static sel_t pr_select(int bpp, int compressed, int real_width, int s0, int s1, int fixed)
{
    sel_t r = { 1, 0, 0, 0, 0 };
    int min_s = s0, max_s = s1;
    unsigned width;

    max_s++;                                   /* "We increment this" */
    if (compressed) {
        width = (unsigned) real_width;
    } else {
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
    }
    r.widthSel = width >> 1;
    switch (bpp) {
    case 4:  r.formatSel = 0; max_s = (int) (width >> 3); break;
    case 8:  r.formatSel = 1; max_s = (int) (width >> 2); break;
    case 16: r.formatSel = 2; max_s = (int) (width >> 1); break;
    case 32: r.formatSel = 3; max_s = (int) width; break;
    }
    if (max_s <= 0) max_s = 1;
    if (r.widthSel > 3) r.widthSel = 4;
    if (fixed)                                 /* [retro3dfx PARTIALROW-4BIT] */
        r.widthSel = (unsigned) h5PartialRowWidthSel(r.formatSel, r.widthSel, (unsigned long) max_s);
    r.max_s = max_s;
    r.width = width;
    return r;
}

static int dwords(enum tab t, sel_t s) { return row_dwords(procs[t][s.formatSel][s.widthSel], s.max_s); }

/* ---- tests ------------------------------------------------------------------ */
TEST(the_rule_moves_only_an_odd_4bit_row_to_column_1)
{
    unsigned long f, w, m;
    for (w = 0; w <= 4; w++)
        for (m = 1; m <= 4096; m++) {
            CHECK_EQ_U(h5PartialRowWidthSel(0, w, m), (w > 1 && (m & 1)) ? 1 : w);
            for (f = 1; f <= 3; f++)
                CHECK_EQ_U(h5PartialRowWidthSel(f, w, m), w);
        }
    /* column 1 of the 4-bit row is the Default proc _grTexDownload_Default_4_8
     * in every CPU table, and the null proc in the lost-context table */
    {
        int t;
        for (t = 0; t < NTAB; t++)
            CHECK_EQ_I(procs[t][0][1], D4_8);
        CHECK_EQ_I(null_procs[0][1], NULLP);
    }
}

TEST(old_rule_sends_max_s_1_into_the_asm_routines)
{
    /* DXT1's 4- and 8-wide levels, FXT1's 8-wide level (its smallest) */
    static const int widths[] = { 4, 8 };
    unsigned i;
    for (i = 0; i < 2; i++) {
        sel_t old = pr_select(4, 1, widths[i], 0, 0, 0);
        CHECK_EQ_U(old.formatSel, 0);
        CHECK_EQ_I(old.max_s, 1);
        CHECK(old.widthSel >= 2, "the old rule picks a wide column for a 1-dword row");
        CHECK_EQ_I(dwords(T_3DNOW, old), ENDLESS);     /* the Athlon XP */
        CHECK_EQ_I(dwords(T_MMX, old), ENDLESS);       /* a Pentium III */
        CHECK_EQ_I(dwords(T_C, old), 1);               /* the C build: bounded */
    }
    /* and the SSE2 table (not built) with a 16-wide level: max_s 2, 4 a step */
    CHECK_EQ_I(dwords(T_SSE2, pr_select(4, 1, 16, 0, 0, 0)), ENDLESS);
}

TEST(fixed_rule_ends_in_every_built_table_for_every_4bit_level)
{
    int w, t, odd = 0;
    for (w = 4; w <= 2048; w <<= 1) {
        sel_t s = pr_select(4, 1, w, 0, 0, 1);
        CHECK(s.widthSel != 0, "a partial row never takes the 4x4-block column");
        if (s.max_s & 1) {
            /* level widths are powers of two: the only odd dword count is 1 */
            CHECK_EQ_I(s.max_s, 1);
            CHECK_EQ_U(s.widthSel, 1);
            odd++;
        }
        for (t = T_C; t <= T_MMX; t++) {      /* the tables build-stack.sh compiles */
            char msg[96];
            sprintf(msg, "4-bit width %d, %s table: the row must end and send max_s dwords", w, tab_name[t]);
            CHECK(dwords((enum tab) t, s) == s.max_s, msg);
        }
        /* while the context is lost the same column is the null proc */
        CHECK_EQ_I(row_dwords(null_procs[s.formatSel][s.widthSel], s.max_s), 0);
    }
    CHECK_EQ_I(odd, 2);                         /* DXT1 4 and 8 wide, FXT1 8 wide */
    /* a larger odd dword count (no level has one) still ends - one dword a
     * row, short, but never an endless FIFO write */
    {
        unsigned long m;
        for (m = 3; m <= 257; m += 2)
            for (t = 0; t < NTAB; t++) {
                CHECK_EQ_U(h5PartialRowWidthSel(0, 4, m), 1);
                CHECK(row_dwords(procs[t][0][h5PartialRowWidthSel(0, 4, m)], (int) m) > 0,
                      "an odd 4-bit row always ends");
            }
    }
    /* the SSE2 table (USE_SSE2, never built) still loops on a 16-wide level */
    CHECK_EQ_I(dwords(T_SSE2, pr_select(4, 1, 16, 0, 0, 1)), ENDLESS);
}

TEST(c_build_writes_the_same_dwords_as_before)
{
    int w;
    for (w = 4; w <= 2048; w <<= 1) {
        sel_t old = pr_select(4, 1, w, 0, 0, 0), now = pr_select(4, 1, w, 0, 0, 1);
        CHECK_EQ_I(dwords(T_C, now), dwords(T_C, old));
        CHECK_EQ_I(now.max_s, old.max_s);
        /* an even dword count keeps its column - its routine in every table */
        if (!(old.max_s & 1))
            CHECK_EQ_U(now.widthSel, old.widthSel);
        else    /* max_s 1: _grTexDownload_Default_4_WideS before, 4_8 now -
                 * one dword a row at base + 4*t either way (xtexdl_def.c) */
            CHECK(procs[T_C][0][old.widthSel] == D4_WIDE && procs[T_C][0][now.widthSel] == D4_8,
                  "max_s 1: WideS before, 4_8 now");
    }
}

TEST(uncompressed_rows_pick_what_they_picked_and_never_loop)
{
    /* every row patch our ICD can send (fxtexman.c fxTMReloadSubRect: 8/16/32
     * bit, never compressed): exhaustive up to 256 texels wide */
    static const int bpps[] = { 8, 16, 32 };
    unsigned b;
    long rows = 0, bad = 0, moved = 0, sse2 = 0;
    for (b = 0; b < 3; b++) {
        int rw;
        for (rw = 1; rw <= 256; rw <<= 1) {
            int s0, s1, t;
            for (s0 = 0; s0 < rw; s0++)
                for (s1 = s0; s1 < rw; s1++) {
                    sel_t old = pr_select(bpps[b], 0, rw, s0, s1, 0);
                    sel_t now = pr_select(bpps[b], 0, rw, s0, s1, 1);
                    rows++;
                    if (old.download != now.download || old.widthSel != now.widthSel
                        || old.formatSel != now.formatSel || old.max_s != now.max_s)
                        moved++;
                    if (!now.download)
                        continue;
                    for (t = 0; t < NTAB; t++)
                        if (dwords((enum tab) t, now) < 0) {
                            if (t == T_SSE2)
                                sse2++;
                            else
                                bad++;
                        }
                }
        }
    }
    CHECK(rows > 30000, "the sweep covered the row patches");
    CHECK_EQ_I(moved, 0);       /* the fix changes nothing the ICD sends */
    CHECK_EQ_I(bad, 0);         /* and in the tables we build none of it can loop or overrun */
    /* ...but the SSE2 table (USE_SSE2, never built: no fleet Voodoo box has
     * SSE2) would: widthSel = width >> 1 sends an 8-texel 8-bit row (max_s 2)
     * to column 4, _grTexDownload_SSE2_128, four dwords a step. An SSE2 build
     * needs this function's column rule fixed for every format first. */
    CHECK(sse2 > 10000, "the SSE2 table would loop on uncompressed partial rows");
}

TEST(known_bug_h9_32bit_two_texel_row_sends_one_texel)
{
    /* OPEN in both builds (README 16.1 H9; not fixed here - fixing it in the
     * asm A/B arm alone would change the frames one arm draws). A 32-bit row
     * patch that is two texels wide after the 64-bit alignment - two texels at
     * an even s, or ONE texel at an odd s - gets width 2, widthSel 1, column 1:
     * _grTexDownload_Default_32_1 in every table, which writes one dword. The
     * second texel - for an odd-s single texel, the one that changed - is not
     * sent. Flip these assertions when it is fixed. */
    int t, s, hits = 0;
    for (s = 0; s < 128; s++) {
        sel_t one = pr_select(32, 0, 128, s, s, 1);
        if (s & 1) {
            CHECK_EQ_U(one.width, 2);
            CHECK_EQ_U(one.widthSel, 1);
            CHECK_EQ_I(one.max_s, 2);
            for (t = 0; t < NTAB; t++) {
                CHECK_EQ_I(procs[t][3][one.widthSel], D32_1);
                CHECK_EQ_I(dwords((enum tab) t, one), 1);   /* 1 of the 2 dwords */
            }
            hits++;
        } else {
            CHECK_EQ_U(one.width, 1);                       /* even s alone: fine */
            CHECK_EQ_I(dwords(T_C, one), 1);
        }
    }
    CHECK_EQ_I(hits, 64);
    /* two texels at an even s: the same column */
    CHECK_EQ_I(dwords(T_C, pr_select(32, 0, 128, 4, 5, 1)), 1);
    /* the full-level download of a 2-wide 32-bit level picks column 2 instead */
    CHECK_EQ_I(row_dwords(procs[T_C][3][2], 2), 2);
}

MUNIT_MAIN("h5 Glide partial-row 4-bit column (PARTIALROW-4BIT)",
    printf("  header: %s\n", H5PR_FROM);
    RUN(the_rule_moves_only_an_odd_4bit_row_to_column_1);
    RUN(old_rule_sends_max_s_1_into_the_asm_routines);
    RUN(fixed_rule_ends_in_every_built_table_for_every_4bit_level);
    RUN(c_build_writes_the_same_dwords_as_before);
    RUN(uncompressed_rows_pick_what_they_picked_and_never_loop);
    RUN(known_bug_h9_32bit_two_texel_row_sends_one_texel);
)
