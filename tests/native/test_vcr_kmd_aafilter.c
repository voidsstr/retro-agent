/* test_vcr_kmd_aafilter.c
 *
 * `vcrctl aafilter` (vcr-kmd tools/vcrctl.c, include/vcr_aafilter.h; the
 * clean-room lane) reads every chip's overlay scaler while a game runs and
 * says whether the anti-aliasing RESOLVE filter of our h5 Glide's
 * FX_GLIDE_AA_FILTER is on - the proof no screenshot can give, since the
 * filter acts at scan-out. This test feeds the decoder the words the Glide
 * header itself computes (glide3x/h5/minihwc/h5aafilter.h: the true source
 * when this checkout's fork clone carries it, else the pin
 * tests/native/h5aafilter_pin.h), so the reader and the writer cannot drift:
 *   - every resolve word Glide writes, at every resolution, decodes RESOLVE;
 *   - the point-filter diagnostic and a moved phase decode as what they are;
 *   - the stock overlay of a 4-chip 4x session on .124 (vidProcCfg 026e0181,
 *     traced) decodes STOCK, an up-scaled overlay OTHER, and the 2x-mode bit
 *     is reported.
 */
#include "munit.h"
#include <string.h>

#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_aafilter.h"

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/minihwc/h5aafilter.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/minihwc/h5aafilter.h"
#    define AAF_FROM "true source: voodoo-cleanroom/build/retro3dfx-glide h5aafilter.h"
#  endif
#endif
#ifndef H5AAFILTER_H_INCLUDED
#  include "h5aafilter_pin.h"
#  define AAF_FROM "pinned copy: tests/native/h5aafilter_pin.h"
#endif

#define CFG_124_4X 0x026e0181UL         /* traced: q2aa4x.trace.gz */

static vcr_u32
size_of(vcr_u32 w, vcr_u32 h)
{
   return w | (h << 12);
}

TEST(the_reader_and_the_writer_share_the_register_fields)
{
   printf("    (%s)\n", AAF_FROM);
   CHECK_EQ_U(VCR_AAF_VPC_HSCALE, H5AAF_VPC_HSCALE_EN);
   CHECK_EQ_U(VCR_AAF_VPC_VSCALE, H5AAF_VPC_VSCALE_EN);
   CHECK_EQ_U(VCR_AAF_VPC_FILTER_MASK, H5AAF_VPC_FILTER_MASK);
   CHECK_EQ_U(VCR_AAF_VPC_2X, H5AAF_VPC_2X_MODE);
   CHECK_EQ_U(VCR_AAF_STEP_1TO1, H5AAF_DDA_STEP);
   CHECK_EQ_U(VCR_AAF_HALF_PHASE, H5AAF_HALF_PHASE);
   CHECK_EQ_U(VCR_AAF_DELTA_OFFSET, H5AAF_DELTA_OFFSET);
}

TEST(every_resolve_word_glide_writes_decodes_resolve)
{
   static const unsigned long modes[][2] = { { 512, 384 }, { 640, 480 }, { 800, 600 },
                                             { 1024, 768 }, { 1152, 864 }, { 1280, 960 },
                                             { 1280, 1024 }, { 1600, 1200 } };
   unsigned long i;
   for (i = 0; i < sizeof modes / sizeof modes[0]; i++) {
      h5AafScalerT s;
      vcr_aaf_chip a;
      const unsigned long w = modes[i][0], h = modes[i][1];
      h5AafScaler(CFG_124_4X, (w * 4) << 19, w, h, H5AAF_FILTER_BILINEAR, -1, -1, &s);
      CHECK_EQ_U(vcr_aaf_decode(s.procCfg, size_of(w, h), s.dudx, s.dudxOffsetSrcWidth, s.dvdy,
                                s.dvdyOffset, &a), VCR_AAF_RESOLVE);
      CHECK_EQ_U(a.filter, 3u);
      CHECK_EQ_U(a.phasex, 0x40000u + w / 2);
      CHECK_EQ_U(a.phasey, 0x40000u + h / 2);
      CHECK_EQ_U(a.width, w);
      CHECK_EQ_U(a.height, h);
      CHECK(strcmp(vcr_aaf_kind_name(a.kind), "RESOLVE (bilinear, 1:1, half phase)") == 0, "named");
      /* the point-filter diagnostic: the same scaler, filter mode 0 */
      h5AafScaler(CFG_124_4X, (w * 4) << 19, w, h, H5AAF_FILTER_POINT, -1, -1, &s);
      CHECK_EQ_U(vcr_aaf_decode(s.procCfg, size_of(w, h), s.dudx, s.dudxOffsetSrcWidth, s.dvdy,
                                s.dvdyOffset, &a), VCR_AAF_RESOLVE_POINT);
   }
}

TEST(a_moved_phase_and_other_scaling_are_told_apart)
{
   h5AafScalerT s;
   vcr_aaf_chip a;
   /* FX_GLIDE_AA_FILTER_PHASE_X=0x40000: still inside the half-phase band */
   h5AafScaler(CFG_124_4X, 4096UL << 19, 1024, 768, H5AAF_FILTER_BILINEAR, 0x40000, -1, &s);
   CHECK_EQ_U(vcr_aaf_decode(s.procCfg, size_of(1024, 768), s.dudx, s.dudxOffsetSrcWidth, s.dvdy,
                             s.dvdyOffset, &a), VCR_AAF_RESOLVE);
   /* a phase near a whole pixel: the scaler is there, the half phase is not */
   h5AafScaler(CFG_124_4X, 4096UL << 19, 1024, 768, H5AAF_FILTER_BILINEAR, 0x7FFFF, -1, &s);
   CHECK_EQ_U(vcr_aaf_decode(s.procCfg, size_of(1024, 768), s.dudx, s.dudxOffsetSrcWidth, s.dvdy,
                             s.dvdyOffset, &a), VCR_AAF_RESOLVE_PHASE);
   /* the stock overlay .124's Glide left in a 4x session */
   CHECK_EQ_U(vcr_aaf_decode(CFG_124_4X, size_of(1024, 768), 0, 4096UL << 19, 0, 0, &a),
              VCR_AAF_STOCK);
   CHECK(strcmp(vcr_aaf_filter_name(a.filter), "4x1 dither") == 0, "Glide's 4-chip 4x filter");
   CHECK_EQ_U(a.processor, 1u);
   CHECK_EQ_U(a.video2x, 0u);
   /* an up-scaled overlay (a 640x480 Glide mode on a 1024x768 screen) */
   CHECK_EQ_U(vcr_aaf_decode(CFG_124_4X | VCR_AAF_VPC_HSCALE | VCR_AAF_VPC_VSCALE,
                             size_of(1024, 768), 0xA0000, 0, 0xA0000, 0, &a), VCR_AAF_OTHER);
   /* the 2x video mode bit is reported (no bilinear filter exists there) */
   vcr_aaf_decode(CFG_124_4X | VCR_AAF_VPC_2X, size_of(1600, 1200), 0, 0, 0, 0, &a);
   CHECK_EQ_U(a.video2x, 1u);
   CHECK(strcmp(vcr_aaf_filter_name(0), "point") == 0 && strcmp(vcr_aaf_filter_name(1), "2x2 dither") == 0 &&
         strcmp(vcr_aaf_filter_name(3), "bilinear") == 0, "filter names");
}

MUNIT_MAIN("vcr-kmd vcrctl aafilter decode (against our Glide's AA filter words)", {
   RUN(the_reader_and_the_writer_share_the_register_fields);
   RUN(every_resolve_word_glide_writes_decodes_resolve);
   RUN(a_moved_phase_and_other_scaling_are_told_apart);
})
