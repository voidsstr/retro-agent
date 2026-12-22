/* test_v2dither.c - the dither bits our Voodoo 2 Glides write for grDitherMode
 * (Voodoo 2 lane; fork voidsstr/retro3dfx-glide branch voodoo2-g3-dither, eb967c4).
 *
 * grDitherMode in BOTH cvg Glides (glide2x/cvg/glide/src/gglide.c and
 * glide3x/cvg/glide3/src/gglide.c) now writes
 *     v2dither_fbz(fbzMode, _GlideRoot.environment.ditherPolicy, mode)
 * and each gpci.c _GlideInitEnvironment sets ditherPolicy with
 * v2dither_policy_g2(GETENV("SSTH3_ALPHADITHERMODE")) or
 * v2dither_policy_g3(GETENV("FX_GLIDE_NO_DITHER_SUB")). All three functions
 * are in swlibs/fxmisc/v2dither.h. This test includes THAT file: the fork
 * clone's copy when the checkout has one (true source), else
 * tests/native/v2dither_pin.h, which tests/python/test_voodoo2_dither.py keeps
 * byte-identical to the fork's at eb967c4.
 *
 * The expected values are what 3dfx's own 3.02.02 Glide drew on .243
 * (2026-12-22, black-box, voodoo-cleanroom/voodoo2/results/dither1222):
 *   GR_DITHER_4x4      4x4 with alpha-blend dither subtraction (EN|SUB)
 *   GR_DITHER_2x2      2x2 without subtraction                 (EN|2x2)
 *   GR_DITHER_DISABLE  neither                                  (0)
 * The OLD default (fork 9b594e6 and before) answered every request with
 * EN|2x2. old_fbz() below is that code, copied from 9b594e6's gglide.c and
 * gpci.c, so the test asserts the new value AND the old buggy one, and that
 * the overrides still give exactly what they gave before.
 */
#include <stdlib.h>
#include "munit.h"

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-glide-v2/swlibs/fxmisc/v2dither.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-glide-v2/swlibs/fxmisc/v2dither.h"
#    define V2DITHER_FROM "true source: voodoo-cleanroom/build/retro3dfx-glide-v2 swlibs/fxmisc/v2dither.h"
#  endif
#endif
#ifndef V2DITHER_H
#  include "v2dither_pin.h"
#  define V2DITHER_FROM "pinned copy: tests/native/v2dither_pin.h"
#endif

/* 3dfx's GPL cvgdefs.h and glide.h values, written out independently */
#define SST_ENDITHER          (1UL << 8)
#define SST_DITHER2x2         (1UL << 11)
#define SST_ENDITHERSUBTRACT  (1UL << 19)
#define GR_DITHER_DISABLE     0
#define GR_DITHER_2x2         1
#define GR_DITHER_4x4         2

/* fork 9b594e6 glide2x gpci.c: switch (GLIDE_GETENV("SSTH3_ALPHADITHERMODE", 1L))
 * { default: case 1: case 2: disableDitherSub = TRUE; case 3: FALSE; } */
static int old_g2_disable_sub(const char *v)
{
    long n = v ? atol(v) : 1L;
    return n == 3 ? 0 : 1;
}

/* fork 9b594e6 glide3x gpci.c: unset -> TRUE, else (atol(envStr) != 0) */
static int old_g3_disable_sub(const char *v)
{
    return v ? atol(v) != 0 : 1;
}

/* fork 9b594e6 gglide.c grDitherMode (both trees) */
static unsigned long old_fbz(unsigned long fbz, int disableDitherSub, int mode)
{
    fbz &= ~(SST_ENDITHER | SST_DITHER2x2 | SST_ENDITHERSUBTRACT);
    switch (mode) {
    case GR_DITHER_DISABLE:
        break;
    case GR_DITHER_2x2:
    case GR_DITHER_4x4:
        fbz |= (SST_ENDITHER | SST_ENDITHERSUBTRACT);
        if (disableDitherSub) {
            fbz |= SST_DITHER2x2;
            fbz &= ~(SST_ENDITHERSUBTRACT);
        }
        break;
    }
    return fbz;
}

/* the frames 3dfx's 3.02.02 drew, as dither bits */
static unsigned long measured_3dfx(int mode)
{
    if (mode == GR_DITHER_4x4) return SST_ENDITHER | SST_ENDITHERSUBTRACT;
    if (mode == GR_DITHER_2x2) return SST_ENDITHER | SST_DITHER2x2;
    return 0;
}

TEST(bits_and_modes_are_3dfx_values)
{
    CHECK_EQ_U(V2DITHER_EN, SST_ENDITHER);
    CHECK_EQ_U(V2DITHER_2x2, SST_DITHER2x2);
    CHECK_EQ_U(V2DITHER_SUB, SST_ENDITHERSUBTRACT);
    CHECK_EQ_U(V2DITHER_BITS, SST_ENDITHER | SST_DITHER2x2 | SST_ENDITHERSUBTRACT);
    CHECK_EQ_I(V2DITHER_MODE_DISABLE, GR_DITHER_DISABLE);
    CHECK_EQ_I(V2DITHER_MODE_2x2, GR_DITHER_2x2);
    CHECK_EQ_I(V2DITHER_MODE_4x4, GR_DITHER_4x4);
}

TEST(unset_means_the_application_decides)
{
    CHECK_EQ_I(v2dither_policy_g2(NULL), V2DITHER_ASKED);
    CHECK_EQ_I(v2dither_policy_g3(NULL), V2DITHER_ASKED);
}

TEST(default_writes_what_3dfx_drew)
{
    int mode;
    for (mode = GR_DITHER_DISABLE; mode <= GR_DITHER_4x4; mode++) {
        CHECK_EQ_U(v2dither_fbz(0, v2dither_policy_g2(NULL), mode), measured_3dfx(mode));
        CHECK_EQ_U(v2dither_fbz(0, v2dither_policy_g3(NULL), mode), measured_3dfx(mode));
    }
    /* grSstWinOpen calls grDitherMode(GR_DITHER_4x4): a game that never sets it gets 4x4 + sub */
    CHECK_EQ_U(v2dither_fbz(0, V2DITHER_ASKED, GR_DITHER_4x4), SST_ENDITHER | SST_ENDITHERSUBTRACT);
}

TEST(old_default_was_2x2_for_every_request)
{
    /* the bug: unset, 9b594e6 wrote 2x2 without subtraction where 3dfx writes 4x4 with it */
    CHECK_EQ_U(old_fbz(0, old_g2_disable_sub(NULL), GR_DITHER_4x4), SST_ENDITHER | SST_DITHER2x2);
    CHECK_EQ_U(old_fbz(0, old_g3_disable_sub(NULL), GR_DITHER_4x4), SST_ENDITHER | SST_DITHER2x2);
    CHECK(old_fbz(0, old_g2_disable_sub(NULL), GR_DITHER_4x4) != measured_3dfx(GR_DITHER_4x4),
          "the old Glide 2 default must differ from 3dfx at 4x4 (that was the bug)");
    CHECK(v2dither_fbz(0, v2dither_policy_g2(NULL), GR_DITHER_4x4)
              != old_fbz(0, old_g2_disable_sub(NULL), GR_DITHER_4x4),
          "the new default must not be the old one at 4x4");
    /* where the old default already agreed with 3dfx, the new one still does */
    CHECK_EQ_U(old_fbz(0, old_g2_disable_sub(NULL), GR_DITHER_2x2), measured_3dfx(GR_DITHER_2x2));
    CHECK_EQ_U(old_fbz(0, old_g2_disable_sub(NULL), GR_DITHER_DISABLE), 0);
}

TEST(glide2_override_keeps_its_old_meanings)
{
    static const char *vals[] = { "1", "2", "3", "0", "4", "", "x", "3x", "-1", "03" };
    unsigned i;
    int mode;
    CHECK_EQ_I(v2dither_policy_g2("1"), V2DITHER_2X2);
    CHECK_EQ_I(v2dither_policy_g2("2"), V2DITHER_2X2);
    CHECK_EQ_I(v2dither_policy_g2("3"), V2DITHER_4X4SUB);
    for (i = 0; i < sizeof vals / sizeof vals[0]; i++)
        for (mode = GR_DITHER_DISABLE; mode <= GR_DITHER_4x4; mode++)
            CHECK_EQ_U(v2dither_fbz(0, v2dither_policy_g2(vals[i]), mode),
                       old_fbz(0, old_g2_disable_sub(vals[i]), mode));
}

TEST(glide3_override_keeps_its_old_meanings)
{
    static const char *vals[] = { "1", "0", "2", "", "x", "-1", "00" };
    unsigned i;
    int mode;
    CHECK_EQ_I(v2dither_policy_g3("1"), V2DITHER_2X2);
    CHECK_EQ_I(v2dither_policy_g3("0"), V2DITHER_4X4SUB);
    for (i = 0; i < sizeof vals / sizeof vals[0]; i++)
        for (mode = GR_DITHER_DISABLE; mode <= GR_DITHER_4x4; mode++)
            CHECK_EQ_U(v2dither_fbz(0, v2dither_policy_g3(vals[i]), mode),
                       old_fbz(0, old_g3_disable_sub(vals[i]), mode));
}

TEST(other_fbz_bits_are_kept_and_stale_dither_bits_cleared)
{
    const unsigned long others = 0xFFFFFFFFUL & ~(SST_ENDITHER | SST_DITHER2x2 | SST_ENDITHERSUBTRACT);
    const unsigned long stale = SST_ENDITHER | SST_DITHER2x2 | SST_ENDITHERSUBTRACT;
    int policy, mode;
    for (policy = V2DITHER_ASKED; policy <= V2DITHER_4X4SUB; policy++)
        for (mode = GR_DITHER_DISABLE; mode <= GR_DITHER_4x4; mode++) {
            unsigned long a = v2dither_fbz(others, policy, mode);
            unsigned long b = v2dither_fbz(stale, policy, mode);
            CHECK_EQ_U(a & others, others);
            CHECK_EQ_U(a & ~others, b);   /* the old dither bits never survive the call */
        }
    /* 4x4 then 2x2 (what Quake's MiniGL never does, but scene 5 of the test does) */
    CHECK_EQ_U(v2dither_fbz(v2dither_fbz(0, V2DITHER_ASKED, GR_DITHER_4x4), V2DITHER_ASKED,
                            GR_DITHER_2x2), SST_ENDITHER | SST_DITHER2x2);
    /* a mode glide.h does not define clears the bits, as the switch did */
    CHECK_EQ_U(v2dither_fbz(stale, V2DITHER_ASKED, 7), 0);
    CHECK_EQ_U(old_fbz(stale, 1, 7), 0);
}

MUNIT_MAIN("v2dither (" V2DITHER_FROM ")",
    RUN(bits_and_modes_are_3dfx_values);
    RUN(unset_means_the_application_decides);
    RUN(default_writes_what_3dfx_drew);
    RUN(old_default_was_2x2_for_every_request);
    RUN(glide2_override_keeps_its_old_meanings);
    RUN(glide3_override_keeps_its_old_meanings);
    RUN(other_fbz_bits_are_kept_and_stale_dither_bits_cleared);
)
