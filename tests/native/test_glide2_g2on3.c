/* test_glide2_g2on3.c - the decisions of OUR glide2x.dll for the Voodoo 4/5
 * ("g2on3": the Glide 2 API over our h5 Glide 3; clean-room lane, fork
 * voidsstr/retro3dfx-glide branch retro3dfx-g2on3, glide2x/g2on3/).
 *
 * Every translation the DLL makes - LOD/aspect numbering, the zero-copy vertex
 * layout and when TMU1's s/t or a TMU's own 1/w must be enabled, fog modes,
 * grConstantColorValue4 packing, the gu* combine tables, the hardware
 * configuration, the GrState side table, the resolution table, polygon limits -
 * is a function in g2on3.h. This test includes THAT file: the fork clone's copy
 * when the checkout has one (true source), else tests/native/g2on3_pin.h, which
 * tests/python/test_glide2_g2on3.py keeps byte-identical to it and to the
 * vendored copy in voodoo-cleanroom/patches/glide2-g2on3/.
 *
 * Expected values come from 3dfx's GPL release, read independently of g2on3.h:
 * glide2x/h3/glide/src/glide.h (Glide 2 enums, GrVertex), gu.c
 * (guColorCombineFunction, guAlphaSource), digutex.c (guTexCombineFunction),
 * glide3x/h5/glide3/src/glide.h (Glide 3 enums), gtex.c (tmuMaskShadow), and
 * gglide.c _grUpdateParamIndex (a disabled ST1/Q0/Q1 is broadcast).
 * Design: voodoo-cleanroom/docs/glide2-h5-plan.md.
 */
#include <string.h>
#include <math.h>
#include <stddef.h>
#include "munit.h"

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide2x/g2on3/g2on3.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide2x/g2on3/g2on3.h"
#    define G2ON3_FROM "true source: voodoo-cleanroom/build/retro3dfx-glide glide2x/g2on3/g2on3.h"
#  endif
#endif
#ifndef G2ON3_H
#  include "g2on3_pin.h"
#  define G2ON3_FROM "pinned copy: tests/native/g2on3_pin.h"
#endif

/* ---- 3. LOD and aspect: GR_LOD_256(0)..GR_LOD_1(8) -> LOG2 8..0 --------- */
TEST(lod_and_aspect_are_renumbered_both_ways)
{
    int i, bad = 0;
    CHECK_EQ_I(g2_lod_to_g3(0, &bad), 8);          /* GR_LOD_256 -> GR_LOD_LOG2_256 */
    CHECK_EQ_I(g2_lod_to_g3(1, &bad), 7);          /* GR_LOD_128 */
    CHECK_EQ_I(g2_lod_to_g3(8, &bad), 0);          /* GR_LOD_1 -> GR_LOD_LOG2_1 */
    CHECK_EQ_I(bad, 0);
    CHECK_EQ_I(g2_aspect_to_g3(0, &bad), 3);       /* GR_ASPECT_8x1 -> LOG2_8x1 */
    CHECK_EQ_I(g2_aspect_to_g3(3, &bad), 0);       /* 1x1 */
    CHECK_EQ_I(g2_aspect_to_g3(6, &bad), -3);      /* 1x8 */
    CHECK_EQ_I(bad, 0);
    for (i = 0; i <= 8; i++) CHECK_EQ_I(g3_lod_to_g2(g2_lod_to_g3(i, NULL)), i);
    for (i = 0; i <= 6; i++) CHECK_EQ_I(g3_aspect_to_g2(g2_aspect_to_g3(i, NULL)), i);
    /* the old bug this guards: passing Glide 2's number straight through gives
     * the mirror-image size - a 256 texture asked for as LOG2 0, i.e. 1x1 */
    CHECK(g2_lod_to_g3(0, NULL) != 0, "GR_LOD_256 must not reach Glide 3 as 0 (= LOG2_1)");
}

TEST(out_of_range_lod_is_flagged_not_invented)
{
    int bad = 0;
    CHECK_EQ_I(g2_lod_to_g3(9, &bad), 9);  CHECK_EQ_I(bad, 1);
    bad = 0; CHECK_EQ_I(g2_lod_to_g3(-1, &bad), -1); CHECK_EQ_I(bad, 1);
    bad = 0; CHECK_EQ_I(g2_aspect_to_g3(7, &bad), 7); CHECK_EQ_I(bad, 1);
    CHECK_EQ_I(g2_lod_to_g3(4, NULL), 4);          /* NULL bad pointer is allowed */
}

TEST(texinfo_converts_enums_and_keeps_format)
{
    g2_texinfo_enums in = { 8, 0, 2, 0xd }, out;  /* small GR_LOD_1, large GR_LOD_256, 2x1, ARGB_4444 */
    CHECK_EQ_I(g2_texinfo_to_g3(&in, &out), 0);
    CHECK_EQ_I(out.smallLod, 0);
    CHECK_EQ_I(out.largeLod, 8);
    CHECK_EQ_I(out.aspect, 1);                     /* GR_ASPECT_LOG2_2x1 */
    CHECK_EQ_I(out.format, 0xd);
    in.largeLod = 12;
    CHECK_EQ_I(g2_texinfo_to_g3(&in, &out), 1);
}

/* ---- 4. the vertex layout ------------------------------------------------- */
/* Glide 2's GrVertex (glide2x/h3/glide/src/glide.h, GLIDE_NUM_TMU 2), rebuilt
 * here from the header's member order - not from g2on3.h's offsets. */
typedef struct { float sow, tow, oow; } t_tmuvtx;
typedef struct { float x, y, z, r, g, b, ooz, a, oow; t_tmuvtx tmuvtx[2]; } t_grvertex;

TEST(vertex_offsets_match_glide2_grvertex)
{
    CHECK_EQ_U(sizeof(t_grvertex), G2_VERTEX_SIZE);
    CHECK_EQ_U(offsetof(t_grvertex, x), G2V_OFF_XY);
    CHECK_EQ_U(offsetof(t_grvertex, r), G2V_OFF_RGB);
    CHECK_EQ_U(offsetof(t_grvertex, ooz), G2V_OFF_OOZ);
    CHECK_EQ_U(offsetof(t_grvertex, a), G2V_OFF_A);
    CHECK_EQ_U(offsetof(t_grvertex, oow), G2V_OFF_OOW);
    CHECK_EQ_U(offsetof(t_grvertex, tmuvtx[0].sow), G2V_OFF_ST0);
    CHECK_EQ_U(offsetof(t_grvertex, tmuvtx[0].oow), G2V_OFF_Q0);
    CHECK_EQ_U(offsetof(t_grvertex, tmuvtx[1].sow), G2V_OFF_ST1);
    CHECK_EQ_U(offsetof(t_grvertex, tmuvtx[1].oow), G2V_OFF_Q1);
    /* z (offset 8) is NOT the depth Glide 2 iterates: ooz is */
    CHECK(G2V_OFF_OOZ != 8, "depth must come from ooz, not z");
}

TEST(tmu_uses_local_follows_gtex_tmumaskshadow)
{
    /* pass-through (SCALE_OTHER x ONE) and ZERO use no local texture */
    CHECK_EQ_I(g2_tmu_uses_local(GC_FUNCTION_SCALE_OTHER, GC_FACTOR_ONE, GC_FUNCTION_SCALE_OTHER, GC_FACTOR_ONE), 0);
    CHECK_EQ_I(g2_tmu_uses_local(GC_FUNCTION_ZERO, GC_FACTOR_NONE, GC_FUNCTION_ZERO, GC_FACTOR_NONE), 0);
    /* DECAL (LOCAL) uses it */
    CHECK_EQ_I(g2_tmu_uses_local(GC_FUNCTION_LOCAL, GC_FACTOR_NONE, GC_FUNCTION_LOCAL, GC_FACTOR_NONE), 1);
    /* MULTIPLY (SCALE_OTHER x LOCAL): factor reads local */
    CHECK_EQ_I(g2_tmu_uses_local(GC_FUNCTION_SCALE_OTHER, GC_FACTOR_LOCAL, GC_FUNCTION_SCALE_OTHER, GC_FACTOR_LOCAL), 1);
    /* ONE_MINUS_LOCAL_ALPHA (0xb) masks to LOCAL_ALPHA */
    CHECK_EQ_I(g2_tmu_uses_local(GC_FUNCTION_SCALE_OTHER, 0xb, GC_FUNCTION_ZERO, GC_FACTOR_NONE), 1);
    /* the alpha half alone is enough */
    CHECK_EQ_I(g2_tmu_uses_local(GC_FUNCTION_ZERO, GC_FACTOR_NONE, GC_FUNCTION_LOCAL, GC_FACTOR_NONE), 1);
    /* trilinear blend uses the local texture */
    CHECK_EQ_I(g2_tmu_uses_local(GC_FUNCTION_BLEND, GC_FACTOR_LOD_FRACTION, GC_FUNCTION_BLEND, GC_FACTOR_LOD_FRACTION), 1);
}

TEST(layout_follows_the_stw_hint)
{
    g2_layout l;
    /* no hint, both TMUs texturing: everything broadcast (one s/t, one w) */
    l = g2_layout_plan(0, 1, 1);
    CHECK_EQ_I(l.st1, 0); CHECK_EQ_I(l.q0, 0); CHECK_EQ_I(l.q1, 0);
    /* Quake-style multitexture: TMU1 has its own s/t */
    l = g2_layout_plan(G2_STWHINT_ST_DIFF_TMU1, 1, 1);
    CHECK_EQ_I(l.st1, 1); CHECK_EQ_I(l.q0, 0); CHECK_EQ_I(l.q1, 0);
    /* per-TMU w */
    l = g2_layout_plan(G2_STWHINT_W_DIFF_TMU0 | G2_STWHINT_W_DIFF_TMU1, 1, 1);
    CHECK_EQ_I(l.st1, 0); CHECK_EQ_I(l.q0, 1); CHECK_EQ_I(l.q1, 1);
    /* W_DIFF_FBI and the TMU2 bits change nothing (oow is always sent; there is no TMU2) */
    l = g2_layout_plan(G2_STWHINT_W_DIFF_FBI | G2_STWHINT_ST_DIFF_TMU2 | G2_STWHINT_W_DIFF_TMU2, 1, 1);
    CHECK_EQ_I(l.st1, 0); CHECK_EQ_I(l.q0, 0); CHECK_EQ_I(l.q1, 0);
}

TEST(layout_keeps_tmu1_st_when_only_tmu1_textures)
{
    /* TMU0 in pass-through, TMU1 textures, no hint: Glide 2 still sends
     * TMU1's s/t. Glide 3 with ST1 disabled would prune them - no texture
     * coordinates at all. The layout must enable ST1 here. */
    g2_layout l = g2_layout_plan(0, 0, 1);
    CHECK_EQ_I(l.st1, 1);
    /* only TMU0 textures: ST1 stays off */
    l = g2_layout_plan(0, 1, 0);
    CHECK_EQ_I(l.st1, 0);
    /* neither: off */
    l = g2_layout_plan(0, 0, 0);
    CHECK_EQ_I(l.st1, 0);
}

/* ---- 5. fog ------------------------------------------------------------------ */
TEST(fog_modes_map_to_glide3)
{
    CHECK_EQ_U(g2_fogmode_to_g3(G2_FOG_DISABLE), 0x0);
    CHECK_EQ_U(g2_fogmode_to_g3(G2_FOG_WITH_ITERATED_ALPHA), 0x4);   /* GR_FOG_WITH_ITERATED_ALPHA_EXT */
    CHECK_EQ_U(g2_fogmode_to_g3(G2_FOG_WITH_TABLE), 0x2);            /* GR_FOG_WITH_TABLE_ON_Q */
    CHECK_EQ_U(g2_fogmode_to_g3(G2_FOG_WITH_ITERATED_Z), 0x3);
    CHECK_EQ_U(g2_fogmode_to_g3(G2_FOG_WITH_ITERATED_ALPHA | G2_FOG_ADD2), 0x204);
    CHECK_EQ_U(g2_fogmode_to_g3(G2_FOG_WITH_TABLE | G2_FOG_MULT2), 0x102);
    /* the old-buggy pass-through: Glide 3's 0x1 is not iterated alpha */
    CHECK(g2_fogmode_to_g3(G2_FOG_WITH_ITERATED_ALPHA) != 0x1, "iterated-alpha fog must be renumbered");
}

/* ---- 6. colour ------------------------------------------------------------ */
TEST(constant_color4_packs_per_format_and_clamps)
{
    CHECK_EQ_U(g2_pack_color(G2_COLORFORMAT_ARGB, 0x11, 0x22, 0x33, 0x44), 0x11223344u);
    CHECK_EQ_U(g2_pack_color(G2_COLORFORMAT_ABGR, 0x11, 0x22, 0x33, 0x44), 0x11443322u);
    CHECK_EQ_U(g2_pack_color(G2_COLORFORMAT_RGBA, 0x11, 0x22, 0x33, 0x44), 0x22334411u);
    CHECK_EQ_U(g2_pack_color(G2_COLORFORMAT_BGRA, 0x11, 0x22, 0x33, 0x44), 0x44332211u);
    CHECK_EQ_U(g2_pack_color(G2_COLORFORMAT_ARGB, 300.0f, -5.0f, 254.9f, (float)NAN), 0xff00fe00u);
}

/* ---- 7. combine tables (gu.c / digutex.c rows) -------------------------- */
typedef struct { int fnc; int fn, factor, local, other, inv; } cc_row;
TEST(color_combine_table_matches_gu_c)
{
    /* glide2x/h3/glide/src/gu.c guColorCombineFunction, every case */
    static const cc_row rows[] = {
        { 0x0, 0x0, 0x0, 0x1, 0x2, 0 }, { 0x1, 0x1, 0x0, 0x1, 0x2, 0 },
        { 0x2, 0x1, 0x0, 0x0, 0x2, 0 }, { 0x3, 0x1, 0x0, 0x0, 0x2, 0 },
        { 0x4, 0x3, 0x8, 0x1, 0x1, 0 }, { 0x5, 0x3, 0x1, 0x1, 0x1, 0 },
        { 0x6, 0x3, 0x1, 0x0, 0x1, 0 }, { 0x7, 0x3, 0x1, 0x0, 0x1, 0 },
        { 0x8, 0x5, 0x1, 0x0, 0x1, 0 }, { 0x9, 0x3, 0x3, 0x1, 0x1, 0 },
        { 0xa, 0x4, 0x3, 0x0, 0x1, 0 }, { 0xb, 0x4, 0x8, 0x0, 0x1, 0 },
        { 0xc, 0x6, 0x8, 0x0, 0x1, 0 }, { 0xd, 0x7, 0x4, 0x1, 0x0, 0 },
        { 0xe, 0x4, 0x3, 0x0, 0x1, 0 }, { 0xf, 0x5, 0x1, 0x0, 0x1, 0 },
        { 0x10, 0x0, 0x0, 0x1, 0x2, 1 },
    };
    unsigned i; int d;
    for (i = 0; i < sizeof rows / sizeof rows[0]; i++) {
        g2_cc_args a = g2_color_combine_fn(rows[i].fnc, &d);
        CHECK_EQ_I(a.valid, 1);
        CHECK_EQ_I(a.fn, rows[i].fn);     CHECK_EQ_I(a.factor, rows[i].factor);
        CHECK_EQ_I(a.local, rows[i].local); CHECK_EQ_I(a.other, rows[i].other);
        CHECK_EQ_I(a.invert, rows[i].inv);
        CHECK_EQ_I(d, rows[i].fnc == 0x3 || rows[i].fnc == 0x7);
    }
    CHECK_EQ_I(g2_color_combine_fn(0x11, &d).valid, 0);
    CHECK_EQ_I(g2_color_combine_fn(-1, NULL).valid, 0);
}

TEST(alpha_source_table_matches_gu_c)
{
    g2_cc_args a;
    a = g2_alpha_source(0); CHECK_EQ_I(a.fn, 0x1); CHECK_EQ_I(a.factor, 0x0); CHECK_EQ_I(a.local, 0x1); CHECK_EQ_I(a.other, 0x2);
    a = g2_alpha_source(1); CHECK_EQ_I(a.fn, 0x1); CHECK_EQ_I(a.local, 0x0);
    a = g2_alpha_source(2); CHECK_EQ_I(a.fn, 0x3); CHECK_EQ_I(a.factor, 0x8); CHECK_EQ_I(a.other, 0x1);
    a = g2_alpha_source(3); CHECK_EQ_I(a.fn, 0x3); CHECK_EQ_I(a.factor, 0x1); CHECK_EQ_I(a.local, 0x0); CHECK_EQ_I(a.other, 0x1);
    CHECK_EQ_I(g2_alpha_source(4).valid, 0);
}

TEST(tex_combine_table_matches_digutex_c)
{
    static const int fn[]  = { 0x0, 0x1, 0x3, 0x4, 0x3, 0x6, 0x7, 0x7, 0x7, 0x7, 0x0 };
    static const int fac[] = { 0x0, 0x0, 0x8, 0x8, 0x1, 0x8, 0xc, 0x4, 0xd, 0x5, 0x0 };
    int i;
    for (i = 0; i <= 0xa; i++) {
        g2_tc_args t = g2_tex_combine_fn(i);
        CHECK_EQ_I(t.valid, 1);
        CHECK_EQ_I(t.rgb_fn, fn[i]);  CHECK_EQ_I(t.a_fn, fn[i]);
        CHECK_EQ_I(t.rgb_factor, fac[i]); CHECK_EQ_I(t.a_factor, fac[i]);
        CHECK_EQ_I(t.rgb_inv, i == 0xa); CHECK_EQ_I(t.a_inv, i == 0xa);
    }
    CHECK_EQ_I(g2_tex_combine_fn(0xb).valid, 0);
}

/* ---- 8. hardware configuration ------------------------------------------ */
TEST(hwconfig_is_148_bytes_and_filled_like_3dfx_h3)
{
    g2_hwconfig hc; g2_hwfacts f = { 1, 2, 64u << 20, 32u << 20, 4, 1, 0 };
    CHECK_EQ_U(sizeof hc, 148);
    memset(&hc, 0xa5, sizeof hc);
    g2_hwconfig_fill(&hc, &f);
    CHECK_EQ_I(hc.num_sst, 1);
    CHECK_EQ_I(hc.SSTs[0].type, G2_SSTTYPE_VOODOO);
    CHECK_EQ_I(hc.SSTs[0].board.fbRam, 64);
    CHECK_EQ_I(hc.SSTs[0].board.nTexelfx, 2);
    CHECK_EQ_I(hc.SSTs[0].board.tmuConfig[1].tmuRam, 32);
    CHECK_EQ_I(hc.SSTs[1].type, 0);                /* unused boards zeroed, not 0xa5 */
    f.num_tmu = 4; f.num_boards = 9;
    g2_hwconfig_fill(&hc, &f);
    CHECK_EQ_I(hc.num_sst, G2_MAX_NUM_SST);
    CHECK_EQ_I(hc.SSTs[3].board.nTexelfx, 2);      /* clamped to Glide 2's two TMUs */
}

/* ---- 9. the GrState side table ---------------------------------------- */
TEST(state_side_table_save_reuse_and_copy_restore)
{
    g2s_table t; g2s_tag a, b, copy; int s1, s2;
    memset(&t, 0, sizeof t); g2s_reset(&t);
    CHECK(G2_STATE_SIZE >= sizeof(g2s_tag), "tag must fit in a Glide 2 GrState");
    s1 = g2s_slot_for_save(&t, 0x1000); a = g2s_saved(&t, s1);
    s2 = g2s_slot_for_save(&t, 0x2000); b = g2s_saved(&t, s2);
    CHECK(s1 != s2, "two buffers, two slots");
    CHECK_EQ_I(g2s_slot_for_restore(&t, &a), s1);
    CHECK_EQ_I(g2s_slot_for_restore(&t, &b), s2);
    copy = a;                                       /* a by-value copy of the GrState */
    CHECK_EQ_I(g2s_slot_for_restore(&t, &copy), s1);
    /* saving into the same buffer again reuses its slot - no growth per frame */
    CHECK_EQ_I(g2s_slot_for_save(&t, 0x1000), s1);
    a = g2s_saved(&t, s1);
    CHECK_EQ_U(t.n, 2);
    CHECK_EQ_I(g2s_slot_for_restore(&t, &a), s1);
    /* the old copy now names a save that was overwritten: refused */
    CHECK_EQ_I(g2s_slot_for_restore(&t, &copy), -1);
}

TEST(state_side_table_refuses_garbage_stale_and_full)
{
    g2s_table t; g2s_tag a, junk; int i;
    memset(&t, 0, sizeof t); g2s_reset(&t);
    memset(&junk, 0, sizeof junk);
    CHECK_EQ_I(g2s_slot_for_restore(&t, &junk), -1);               /* never saved */
    a = g2s_saved(&t, g2s_slot_for_save(&t, 0x10));
    g2s_reset(&t);                                                  /* grGlideShutdown */
    CHECK_EQ_I(g2s_slot_for_restore(&t, &a), -1);
    for (i = 0; i < G2S_MAX_SLOTS; i++) CHECK(g2s_slot_for_save(&t, 0x100 + (unsigned)i) >= 0, "slot");
    CHECK_EQ_I(g2s_slot_for_save(&t, 0x9999), -1);                  /* full: refused, not overwritten */
    CHECK_EQ_I(g2s_slot_for_save(&t, 0x100), 0);                    /* a known buffer still saves */
    a.magic = G2S_MAGIC; a.slot = G2S_MAX_SLOTS; a.gen = t.gen; a.serial = 1;
    CHECK_EQ_I(g2s_slot_for_restore(&t, &a), -1);                   /* slot out of range */
}

/* ---- 10/11/12 -------------------------------------------------------------- */
TEST(resolution_table_matches_sst1vid)
{
    g2_i32 w = 0, h = 0;
    CHECK(g2_res_size(7, &w, &h), "640x480"); CHECK_EQ_I(w, 640); CHECK_EQ_I(h, 480);
    CHECK(g2_res_size(0xc, &w, &h), "1024x768"); CHECK_EQ_I(w, 1024); CHECK_EQ_I(h, 768);
    CHECK(g2_res_size(0xe, &w, &h), "1600x1200"); CHECK_EQ_I(w, 1600); CHECK_EQ_I(h, 1200);
    CHECK(g2_res_size(0x11, &w, &h), "1280x960"); CHECK_EQ_I(w, 1280); CHECK_EQ_I(h, 960);
    CHECK_EQ_I(g2_res_size(0x18, &w, &h), 0);
    CHECK_EQ_I(g2_res_size(-1, &w, &h), 0);
}

TEST(polygon_count_limits_and_version)
{
    CHECK_EQ_I(g2_poly_count_ok(2), 0);
    CHECK_EQ_I(g2_poly_count_ok(3), 1);
    CHECK_EQ_I(g2_poly_count_ok(G2_POLY_MAX), 1);
    CHECK_EQ_I(g2_poly_count_ok(G2_POLY_MAX + 1), 0);
    CHECK_EQ_I(g2_poly_count_ok(-5), 0);
    CHECK(strncmp(G2_VERSION_PREFIX, "2.60.", 5) == 0, "Glide 2 apps parse the leading major.minor");
    CHECK(strlen(G2_VERSION_PREFIX) < 60, "room for the glide3 version within 80 bytes");
}

MUNIT_MAIN("glide2 g2on3 (" G2ON3_FROM ")",
    RUN(lod_and_aspect_are_renumbered_both_ways);
    RUN(out_of_range_lod_is_flagged_not_invented);
    RUN(texinfo_converts_enums_and_keeps_format);
    RUN(vertex_offsets_match_glide2_grvertex);
    RUN(tmu_uses_local_follows_gtex_tmumaskshadow);
    RUN(layout_follows_the_stw_hint);
    RUN(layout_keeps_tmu1_st_when_only_tmu1_textures);
    RUN(fog_modes_map_to_glide3);
    RUN(constant_color4_packs_per_format_and_clamps);
    RUN(color_combine_table_matches_gu_c);
    RUN(alpha_source_table_matches_gu_c);
    RUN(tex_combine_table_matches_digutex_c);
    RUN(hwconfig_is_148_bytes_and_filled_like_3dfx_h3);
    RUN(state_side_table_save_reuse_and_copy_restore);
    RUN(state_side_table_refuses_garbage_stale_and_full);
    RUN(resolution_table_matches_sst1vid);
    RUN(polygon_count_limits_and_version);
)
