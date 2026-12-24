/* test_vcr_kmd_vtxplan.c - TRUE-SOURCE test of voodoo-cleanroom/vcr-kmd/
 * include/vcr_vtxplan.h: which triangle-setup parameters a Direct3D vertex
 * carries, and in which registers (Diag\D3DFastSetup bits 0 and 4, design
 * G58 parts A and B, 2026-12-07).
 *
 * The FROZEN OLD PAYLOAD: display/vcrdd_3d.c vertex() of c41a4608 (the build
 * before G48/G58), transcribed register for register - sVx sVy sRed sGreen
 * sBlue sAlpha sVz sOowfbi [sOow0 sSow0 sTow0] [sOow1 sSow1 sTow1], under a
 * VcrDdRoom(9 + 3 + 3) that counts the command after it.
 * What it proves:
 *   - D3DFastSetup 0 is that payload, for every stage count, with and without
 *     vertex fog, any cull bits: vcr_vtx_setup returns its input, the layout is
 *     the old register list in the old order, the room is 9/12/15;
 *   - bit 0 sends ONE sARGB (0x26c) in the colour's place and none of
 *     0x270-0x27c; bit 4 clears sSetupMode W1 and drops sOow1 TOGETHER (the
 *     one-owner rule: the setup unit and the payload cannot disagree), only
 *     where W0 is sent and no TMU needs a W of its own;
 *   - writes per triangle 45 -> 36 -> 33 (two stages; 27 -> 18 -> 18 with
 *     none, 36 -> 27 -> 27 with one);
 *   - nothing but W1 is ever touched, and the cull/fan bits pass through.
 * The values (the float expressions) are pinned against the old build by
 * tests/python/test_vcr_kmd_fastsetup.py, which runs the true builder.
 */
#include <string.h>
#include "munit.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_vtxplan.h"

/* c41a4608 vertex(): what it wrote, in order (the command came after, under
 * the same VcrDdRoom) */
static const unsigned OLD0[] = { 0x264, 0x268, 0x270, 0x274, 0x278, 0x27c, 0x280, 0x284 };
static const unsigned OLD1[] = { 0x264, 0x268, 0x270, 0x274, 0x278, 0x27c, 0x280, 0x284,
                                 0x288, 0x28c, 0x290 };
static const unsigned OLD2[] = { 0x264, 0x268, 0x270, 0x274, 0x278, 0x27c, 0x280, 0x284,
                                 0x288, 0x28c, 0x290, 0x294, 0x298, 0x29c };

/* compute_regs' sSetupMode for 0/1/2 stages (vcrdd_d3d.c, unchanged) */
static unsigned sm_of(unsigned stages)
{
    return SM_RGB | SM_A | SM_Z | SM_WFBI | (stages ? SM_W0 | SM_ST0 : 0) |
           (stages > 1 ? SM_W1 | SM_ST1 : 0);
}

static int has(const unsigned *r, unsigned n, unsigned reg)
{
    unsigned i;
    for (i = 0; i < n; i++)
        if (r[i] == reg)
            return 1;
    return 0;
}

TEST(the_register_offsets_are_the_gpl_headers) {
    /* offsetof(SstRegs, ...) over glide3x/h3 AND h5 incsrc/h3regs.h (computed
     * for this change; both chips have the same setup block) */
    CHECK_EQ_U(V3D_SSETUPMODE, 0x260);
    CHECK_EQ_U(V3D_SARGB, 0x26c);
    CHECK_EQ_U(V3D_SRED, 0x270);
    CHECK_EQ_U(V3D_SALPHA, 0x27c);
    CHECK_EQ_U(V3D_SOOW1, 0x294);
    CHECK_EQ_U(V3D_SDRAWTRICMD, 0x2a0);
    CHECK_EQ_U(V3D_SBEGINTRICMD, 0x2a4);
    /* sSetupMode [7:0] (spec 8.59): RGB A Z Wb W0 ST0 W1 ST1 */
    CHECK_EQ_U(SM_RGB | SM_A | SM_Z | SM_WFBI | SM_W0 | SM_ST0 | SM_W1 | SM_ST1, VCR_SM_PARAMS);
    CHECK_EQ_U(VCR_VTX_SEQ_MAX, 15);
}

TEST(off_is_the_proven_payload) {
    static const unsigned *old[3] = { OLD0, OLD1, OLD2 };
    static const unsigned oldn[3] = { 8, 11, 14 };
    static const unsigned cull[3] = { 0, SM_CULL, SM_CULL | SM_CULL_NEGATIVE };
    unsigned st, cu, fog, i, n, reg[VCR_VTX_WORDS_MAX], sm, got;
    for (st = 0; st < 3; st++)
        for (cu = 0; cu < 3; cu++)
            for (fog = 0; fog < 2; fog++) {
                vcr_vtx_facts f;
                f.wfbi_is_rhw = !fog;
                f.tmu_own_w = 0;
                sm = sm_of(st) | cull[cu];
                got = vcr_vtx_setup(sm, 0, &f);
                CHECK_EQ_U(got, sm);                     /* off: the input, untouched */
                n = vcr_vtx_layout(got, 0, reg);
                CHECK_EQ_U(n, oldn[st]);
                for (i = 0; i < n && i < oldn[st]; i++)
                    CHECK_EQ_U(reg[i], old[st][i]);
                CHECK_EQ_U(vcr_vtx_words(got, 0) + 1, 9 + 3 * st);   /* VcrDdRoom(9/12/15) */
            }
}

TEST(packed_sends_one_sargb_not_four_floats) {
    unsigned st, n0, n1, r0[VCR_VTX_WORDS_MAX], r1[VCR_VTX_WORDS_MAX], i;
    for (st = 0; st < 3; st++) {
        unsigned sm = sm_of(st);
        /* old: the four floats, no sARGB */
        n0 = vcr_vtx_layout(sm, 0, r0);
        CHECK(has(r0, n0, 0x270) && has(r0, n0, 0x274) && has(r0, n0, 0x278) && has(r0, n0, 0x27c),
              "the float path sends sRed..sAlpha");
        CHECK(!has(r0, n0, V3D_SARGB), "the float path sends no sARGB");
        /* fixed: sARGB third, after sVx sVy, and none of the four */
        n1 = vcr_vtx_layout(sm, 1, r1);
        CHECK_EQ_U(r1[0], V3D_SVX);
        CHECK_EQ_U(r1[1], V3D_SVY);
        CHECK_EQ_U(r1[2], V3D_SARGB);
        for (i = 0x270; i <= 0x27c; i += 4)
            CHECK(!has(r1, n1, i), "packed: no colour float");
        CHECK_EQ_U(n1, n0 - 3);                          /* 5 / 8 / 11 against 8 / 11 / 14 */
        /* everything after the colour is the same list */
        for (i = 3; i < n1; i++)
            CHECK_EQ_U(r1[i], r0[i + 3]);
    }
    CHECK_EQ_U(vcr_vtx_words(sm_of(0), 1), 5);
    CHECK_EQ_U(vcr_vtx_words(sm_of(1), 1), 8);
    CHECK_EQ_U(vcr_vtx_words(sm_of(2), 1), 11);
    /* sARGB carries alpha too: one write for either bit, none for neither */
    CHECK(has(r1, vcr_vtx_layout(SM_A | SM_Z, 1, r1), V3D_SARGB), "alpha alone still packs");
    CHECK(!has(r1, vcr_vtx_layout(SM_Z | SM_WFBI, 1, r1), V3D_SARGB), "no colour bit: no sARGB");
    CHECK_EQ_U(vcr_vtx_layout(SM_A, 0, r0), 3);          /* the float path: sAlpha alone */
    CHECK_EQ_U(r0[2], V3D_SALPHA);
}

TEST(w1_shared_clears_sm_w1_and_drops_soow1_together) {
    vcr_vtx_facts f;
    unsigned sm2 = sm_of(2), got, n, reg[VCR_VTX_WORDS_MAX];
    f.wfbi_is_rhw = 1;
    f.tmu_own_w = 0;
    /* old: W1 set and sOow1 sent */
    got = vcr_vtx_setup(sm2, 0, &f);
    CHECK(got & SM_W1, "off: W1 set");
    n = vcr_vtx_layout(got, 0, reg);
    CHECK(has(reg, n, V3D_SOOW1), "off: sOow1 sent");
    /* fixed: W1 clear, ST1 still set; no 0x294, 0x298/0x29c still there */
    got = vcr_vtx_setup(sm2, VCR_FS_W1SHARE, &f);
    CHECK(!(got & SM_W1), "W1 cleared");
    CHECK(got & SM_ST1, "ST1 kept");
    CHECK(got & SM_W0, "W0 kept: TMU1 takes it");
    CHECK_EQ_U(got, sm2 & ~SM_W1);
    n = vcr_vtx_layout(got, 0, reg);
    CHECK(!has(reg, n, V3D_SOOW1), "no sOow1");
    CHECK(has(reg, n, V3D_SSOW1) && has(reg, n, V3D_STOW1), "TMU1's S and T still sent");
    CHECK_EQ_U(n, 13);
    /* with vertex fog too (the design's rule; G58 U3 decides it on silicon) */
    f.wfbi_is_rhw = 0;
    CHECK_EQ_U(vcr_vtx_setup(sm2, VCR_FS_W1SHARE, &f), sm2 & ~SM_W1);
    /* untextured and one stage: nothing to share, unchanged */
    CHECK_EQ_U(vcr_vtx_setup(sm_of(0), VCR_FS_W1SHARE, &f), sm_of(0));
    CHECK_EQ_U(vcr_vtx_setup(sm_of(1), VCR_FS_W1SHARE, &f), sm_of(1));
    /* W1 without W0 (never made by compute_regs) is never cleared: TMU1 would
     * have no W at all */
    CHECK_EQ_U(vcr_vtx_setup(SM_RGB | SM_W1 | SM_ST1, VCR_FS_W1SHARE, &f), SM_RGB | SM_W1 | SM_ST1);
}

TEST(w1_kept_when_a_tmu_needs_its_own_w) {
    /* projected textures (G92): every bit, W1 and W0 stay */
    vcr_vtx_facts f;
    unsigned fast;
    f.wfbi_is_rhw = 1;
    f.tmu_own_w = 1;
    for (fast = 0; fast < 0x100; fast++)
        CHECK_EQ_U(vcr_vtx_setup(sm_of(2), fast, &f), sm_of(2));
}

TEST(only_w1_is_ever_touched) {
    /* exhaustive: every parameter mask, every switch word, both facts - the
     * result differs from the input in W1 at most, only with bit 4, only
     * where W0 is sent; the cull/fan bits always pass through */
    unsigned p, fast, fog, own, extra[3] = { 0, SM_FAN | SM_CULL, SM_CULL | SM_CULL_NEGATIVE |
                                                                 SM_NO_PINGPONG };
    unsigned e, bad = 0;
    for (p = 0; p < 0x100; p++)
        for (fast = 0; fast < 0x100; fast++)
            for (fog = 0; fog < 2; fog++)
                for (own = 0; own < 2; own++)
                    for (e = 0; e < 3; e++) {
                        vcr_vtx_facts f;
                        unsigned sm = p | extra[e], got;
                        f.wfbi_is_rhw = !fog;
                        f.tmu_own_w = own;
                        got = vcr_vtx_setup(sm, fast, &f);
                        if ((got ^ sm) & ~SM_W1)
                            bad++;
                        if (got != sm && !((fast & VCR_FS_W1SHARE) && (sm & SM_W0) && !own))
                            bad++;
                        if ((got & ~VCR_SM_PARAMS) != extra[e])
                            bad++;
                    }
    CHECK_EQ_U(bad, 0);
}

TEST(words_and_layout_agree_for_every_mask) {
    unsigned sm, packed, n, i, reg[VCR_VTX_WORDS_MAX], prev;
    for (sm = 0; sm < 0x100; sm++)
        for (packed = 0; packed < 2; packed++) {
            n = vcr_vtx_layout(sm, packed, reg);
            CHECK(n >= 2 && n <= VCR_VTX_WORDS_MAX, "two to fourteen words");
            CHECK_EQ_U(vcr_vtx_words(sm, packed), n);
            /* the registers ascend: the setup unit's order (sVx .. sTow1) */
            prev = 0;
            for (i = 0; i < n; i++) {
                CHECK(reg[i] > prev, "ascending");
                prev = reg[i];
            }
        }
}

TEST(writes_per_triangle_45_36_33) {
    /* the command included, three vertices: today, bit 0, bits 0 + 4 */
    static const unsigned want[3][3] = { { 27, 36, 45 }, { 18, 27, 36 }, { 18, 27, 33 } };
    static const unsigned fasts[3] = { 0, VCR_FS_PACKED, VCR_FS_PACKED | VCR_FS_W1SHARE };
    unsigned st, k;
    for (k = 0; k < 3; k++)
        for (st = 0; st < 3; st++) {
            vcr_vtx_facts f = { 1, 0 };
            unsigned sm = vcr_vtx_setup(sm_of(st), fasts[k], &f);
            CHECK_EQ_U(3 * (vcr_vtx_words(sm, (fasts[k] & VCR_FS_PACKED) != 0) + 1), want[k][st]);
        }
    /* the FIFO credit bit changes no write: the same payload with or without it */
    {
        vcr_vtx_facts f = { 1, 0 };
        CHECK_EQ_U(vcr_vtx_setup(sm_of(2), VCR_FS_CREDIT | VCR_FS_VERIFY | VCR_FS_NORESERVE, &f),
                   sm_of(2));
    }
}

TEST(the_switch_bits_are_the_allocation_tables) {
    /* include/vcr_ioctl.h M0.1: one bit each, the IMPLEMENTED and RESERVED
     * sets apart, G58 part C's 7 reserved; G49 part A's 2 and part B's 3
     * built (2026-12-24, both default off) with their test-only 8 */
    static const unsigned b[] = { VCR_FS_PACKED, VCR_FS_CREDIT, VCR_FS_STRIP, VCR_FS_AUTOSTRIP,
                                  VCR_FS_W1SHARE, VCR_FS_VERIFY, VCR_FS_NORESERVE, VCR_FS_PRUNE,
                                  VCR_FS_NOGUARD };
    unsigned i, seen = 0;
    for (i = 0; i < sizeof b / sizeof b[0]; i++) {
        CHECK(b[i] && !(b[i] & (b[i] - 1)), "one bit");
        CHECK(!(seen & b[i]), "no two share a bit");
        seen |= b[i];
        CHECK_EQ_U(b[i], 1u << i);                       /* bits 0..8 in perf.md P3's order */
    }
    CHECK_EQ_U(VCR_FS_IMPLEMENTED, 0x17fu);             /* 0x177 until G49 part B took bit 3 */
    CHECK_EQ_U(VCR_FS_RESERVED, 0x80u);                 /* 0x88 until then */
    CHECK_EQ_U(VCR_FS_IMPLEMENTED & VCR_FS_RESERVED, 0u);
    CHECK_EQ_U(VCR_FS_IMPLEMENTED | VCR_FS_RESERVED, 0x1ffu);
}

MUNIT_MAIN("vcr-kmd vertex payload (vcr_vtxplan.h, D3DFastSetup bits 0 and 4)", {
    RUN(the_register_offsets_are_the_gpl_headers);
    RUN(off_is_the_proven_payload);
    RUN(packed_sends_one_sargb_not_four_floats);
    RUN(w1_shared_clears_sm_w1_and_drops_soow1_together);
    RUN(w1_kept_when_a_tmu_needs_its_own_w);
    RUN(only_w1_is_ever_touched);
    RUN(words_and_layout_agree_for_every_mask);
    RUN(writes_per_triangle_45_36_33);
    RUN(the_switch_bits_are_the_allocation_tables);
})
