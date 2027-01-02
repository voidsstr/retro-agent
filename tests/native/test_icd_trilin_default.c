/* test_icd_trilin_default.c
 *
 * ICD 0.1.107 (2027-01-02, clean-room lane; fork retro3dfx-gl branch
 * retro3dfx-0107-trilin 2a99f6b on 0.1.106 88d45a2, src/mesa/drivers/glide/
 * fxtrilin.h fxtri_mode): RETROGL_TRILINEAR=dither is the DEFAULT - the
 * user's decision. A GL_*_MIPMAP_LINEAR texture on a Voodoo 4/5 is drawn with
 * GR_MIPMAP_NEAREST_DITHER (fxddtex.c) and fxdd.c grEnable(GR_ALLOW_MIPMAP_
 * DITHER)s the chip's LOD dither at context creation, unless the switch is 0
 * or an off word. Measured with candidate 0.1.101-cull3 on .124: 1.5-8.6 %
 * slower, the hard mip line gone (vcr-kmd/evidence/perf_1219/trilin).
 *
 * This test asserts, for the parser the driver runs (fxsetup.c
 * fxDoom3ReadSwitches: fxtri_mode_cur = fxtri_mode(getenv(...))):
 *
 * - NEW DEFAULT: unset (NULL), empty and all-blank give FXTRI_DITHER, known;
 *   and FXTRI_DEFAULT is FXTRI_DITHER;
 * - THE OPT-OUT: 0, off, no, false (any case, blanks around them) give
 *   FXTRI_NEAREST, known - the nearest mip level of 0.1.106 and earlier;
 * - the on words and "dither" stay FXTRI_DITHER, known;
 * - an unknown value is the default (FXTRI_DITHER) with known = 0, so the
 *   log names it ("[unknown value: dither applies]");
 * - THE OLD VALUE: 0.1.106's fxtri_mode (copied verbatim below from 88d45a2)
 *   gave FXTRI_NEAREST for unset and for an unknown value, and the new parser
 *   differs from it on exactly those inputs and on no other.
 *
 * TRUE SOURCE: the pinned copy tests/native/fxtrilin_pin.h, byte for byte the
 * fork branch's header (tests/python/test_icd_trilin_default_source.py checks
 * it, and the rest of the switch's source). Deliberately NOT the clone's own
 * fxtrilin.h: a clone at 0.1.101-0.1.106 carries the opt-in header, against
 * which this test must fail, and the main tree's clone sits at 0.1.97.
 */
#include "munit.h"
#include <string.h>

#include "fxdoom3_pin.h"
#include "fxtrilin_pin.h"

/* 0.1.106's parser, fork 88d45a2 src/mesa/drivers/glide/fxtrilin.h, verbatim
 * but for its name */
static __inline int
old0106_fxtri_mode(const char *e, int *known)
{
   if (e && (!strcmp(e, "dither") || !strcmp(e, "DITHER") || !strcmp(e, "Dither"))) {
      if (known)
         *known = 1;
      return FXTRI_DITHER;
   }
   return fxdm_offon(e, known) == FXDM_ON ? FXTRI_DITHER : FXTRI_NEAREST;
}

static const char *const unset_v[] = { NULL, "", " ", "\t", "  \t " };
static const char *const off_v[] = { "0", "off", "no", "false", "OFF", "No", "FALSE", " 0 ", "\toff" };
static const char *const on_v[] = { "1", "on", "yes", "true", "ON", " 1 ", "\ton", "dither", "DITHER", "Dither" };
static const char *const odd_v[] = { "2", "nearest", "maybe", "01", "onn", "1x", "dith", " dither ", "dItHeR" };

#define N(a) (sizeof (a) / sizeof (a)[0])

TEST(the_default_is_the_dither) {
   unsigned i;
   int known;
   CHECK_EQ_I(FXTRI_DEFAULT, FXTRI_DITHER);
   CHECK(FXTRI_DITHER != FXTRI_NEAREST, "two modes");
   for (i = 0; i < N(unset_v); i++) {
      known = -1;
      CHECK_EQ_I(fxtri_mode(unset_v[i], &known), FXTRI_DITHER);
      CHECK_EQ_I(known, 1);
      CHECK_EQ_I(fxtri_mode(unset_v[i], NULL), FXTRI_DITHER);   /* known may be NULL */
   }
}

TEST(an_off_word_restores_the_nearest_mip_level) {
   unsigned i;
   int known;
   for (i = 0; i < N(off_v); i++) {
      known = -1;
      CHECK_EQ_I(fxtri_mode(off_v[i], &known), FXTRI_NEAREST);
      CHECK_EQ_I(known, 1);
   }
}

TEST(on_words_and_dither_stay_the_dither) {
   unsigned i;
   int known;
   for (i = 0; i < N(on_v); i++) {
      known = -1;
      CHECK_EQ_I(fxtri_mode(on_v[i], &known), FXTRI_DITHER);
      CHECK_EQ_I(known, 1);
   }
}

TEST(an_unknown_value_is_the_default_and_is_named) {
   unsigned i;
   int known;
   for (i = 0; i < N(odd_v); i++) {
      known = -1;
      CHECK_EQ_I(fxtri_mode(odd_v[i], &known), FXTRI_DITHER);
      CHECK_EQ_I(known, 0);
   }
}

TEST(the_old_default_was_the_nearest_mip_level_and_only_the_default_changed) {
   unsigned i;
   int k_old, k_new;
   /* 0.1.106: unset = nearest (the value this release changes) */
   for (i = 0; i < N(unset_v); i++) {
      k_old = -1;
      CHECK_EQ_I(old0106_fxtri_mode(unset_v[i], &k_old), FXTRI_NEAREST);
      CHECK_EQ_I(k_old, 1);
      CHECK(old0106_fxtri_mode(unset_v[i], NULL) != fxtri_mode(unset_v[i], NULL),
            "unset: 0.1.106 and 0.1.107 must differ");
   }
   /* 0.1.106: an unknown value fell back to nearest too; now to the dither */
   for (i = 0; i < N(odd_v); i++) {
      k_old = k_new = -1;
      CHECK_EQ_I(old0106_fxtri_mode(odd_v[i], &k_old), FXTRI_NEAREST);
      CHECK_EQ_I(fxtri_mode(odd_v[i], &k_new), FXTRI_DITHER);
      CHECK_EQ_I(k_old, 0);
      CHECK_EQ_I(k_new, 0);
   }
   /* every explicit word means what it meant */
   for (i = 0; i < N(off_v); i++) {
      k_old = k_new = -1;
      CHECK_EQ_I(old0106_fxtri_mode(off_v[i], &k_old), fxtri_mode(off_v[i], &k_new));
      CHECK_EQ_I(k_old, k_new);
   }
   for (i = 0; i < N(on_v); i++) {
      k_old = k_new = -1;
      CHECK_EQ_I(old0106_fxtri_mode(on_v[i], &k_old), fxtri_mode(on_v[i], &k_new));
      CHECK_EQ_I(k_old, k_new);
   }
}

MUNIT_MAIN("MesaFX RETROGL_TRILINEAR: the LOD dither by default, 0 restores the nearest mip (ICD 0.1.107, pinned copy tests/native/fxtrilin_pin.h)", {
   RUN(the_default_is_the_dither);
   RUN(an_off_word_restores_the_nearest_mip_level);
   RUN(on_words_and_dither_stay_the_dither);
   RUN(an_unknown_value_is_the_default_and_is_named);
   RUN(the_old_default_was_the_nearest_mip_level_and_only_the_default_changed);
})
