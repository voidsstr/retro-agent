/* test_vcr_kmd_legacyrs.c
 *
 * DirectX 5's texture render states mapped onto stage 0 by the vcr-kmd
 * Direct3D HAL (voodoo-cleanroom/vcr-kmd/include/vcr_legacyrs.h, called from
 * display/vcrdd_d3d.c set_rs, 2026-12-05). Before it the HAL read only the
 * stage states, so a DX5 game's D3DRENDERSTATE_TEXTUREMAG/MIN never reached
 * the chip: Jedi Knight drew point-sampled on .124 (every combine logged
 * textureMode ..09, no filter bit). Both the fixed and the old (unmapped)
 * outcome are asserted.
 */
#include "munit.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_legacyrs.h"

static unsigned long st[VCR_LEGACYRS_MAX], v[VCR_LEGACYRS_MAX];

TEST(mag_linear_reaches_the_stage) {
    CHECK_EQ_U((unsigned)vcr_legacy_rs_to_tss(VCR_RS_TEXTUREMAG, VCR_FILTER_LINEAR, st, v), 1u);
    CHECK_EQ_U((unsigned)st[0], 16u);           /* D3DTSS_MAGFILTER */
    CHECK_EQ_U((unsigned)v[0], 2u);             /* D3DTFG_LINEAR - the old HAL left POINT */
    CHECK_EQ_U((unsigned)vcr_legacy_rs_to_tss(VCR_RS_TEXTUREMAG, VCR_FILTER_NEAREST, st, v), 1u);
    CHECK_EQ_U((unsigned)v[0], 1u);             /* D3DTFG_POINT */
}

TEST(min_spells_in_level_and_between_levels) {
    static const unsigned want[7][2] = {
        {0, 0}, {1, 1}, {2, 1}, {1, 2}, {2, 2}, {1, 3}, {2, 3}   /* {MINFILTER, MIPFILTER} */
    };
    unsigned f;
    for (f = 1; f <= 6; f++) {
        CHECK_EQ_U((unsigned)vcr_legacy_rs_to_tss(VCR_RS_TEXTUREMIN, f, st, v), 2u);
        CHECK_EQ_U((unsigned)st[0], 17u);
        CHECK_EQ_U((unsigned)st[1], 18u);
        CHECK_EQ_U((unsigned)v[0], want[f][0]);
        CHECK_EQ_U((unsigned)v[1], want[f][1]);
    }
}

TEST(address_states_reach_both_axes) {
    CHECK_EQ_U((unsigned)vcr_legacy_rs_to_tss(VCR_RS_TEXTUREADDRESS, 3, st, v), 2u);  /* CLAMP */
    CHECK(st[0] == 13 && v[0] == 3 && st[1] == 14 && v[1] == 3, "U and V clamp");
    CHECK_EQ_U((unsigned)vcr_legacy_rs_to_tss(VCR_RS_TEXTUREADDRESSV, 1, st, v), 1u);
    CHECK(st[0] == 14 && v[0] == 1, "V wrap");
}

TEST(everything_else_is_left_alone) {
    CHECK_EQ_U((unsigned)vcr_legacy_rs_to_tss(VCR_RS_TEXTUREMAG, 0, st, v), 0u);
    CHECK_EQ_U((unsigned)vcr_legacy_rs_to_tss(VCR_RS_TEXTUREMIN, 7, st, v), 0u);
    CHECK_EQ_U((unsigned)vcr_legacy_rs_to_tss(VCR_RS_TEXTUREADDRESS, 9, st, v), 0u);
    CHECK_EQ_U((unsigned)vcr_legacy_rs_to_tss(21, 2, st, v), 0u);   /* TEXTUREMAPBLEND: not mapped */
    CHECK_EQ_U((unsigned)vcr_legacy_rs_to_tss(7, 1, st, v), 0u);    /* ZENABLE */
}

MUNIT_MAIN("vcr-kmd DX5 legacy texture states", {
    RUN(mag_linear_reaches_the_stage);
    RUN(min_spells_in_level_and_between_levels);
    RUN(address_states_reach_both_axes);
    RUN(everything_else_is_left_alone);
})
