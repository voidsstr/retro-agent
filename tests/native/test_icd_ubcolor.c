/* test_icd_ubcolor.c
 *
 * ICD candidate RETROGL_UBCOLOR (0.1.103 candidate, 2026-12-20, clean-room
 * lane; fork retro3dfx-gl branch retro3dfx-0103-ubcolor, src/mesa/drivers/glide/
 * fxubcol.h). A vertex colour array of GL_UNSIGNED_BYTE goes into the Glide
 * vertex as its own bytes, instead of being converted to floats by tnl
 * (math/m_translate.c: UBYTE_TO_FLOAT, i / 255.0f) and packed back by the emit
 * (fxvbtmp.h fx_pack_ub: f * 255 + 0.5, clamped, truncated). This test asserts
 * what makes the copy safe and what keeps it rare:
 *
 * - the round trip it replaces is the identity: fx_pack_ub(UBYTE_TO_FLOAT(b))
 *   == b for all 256 bytes, with the table made by division (as written in
 *   main/context.c) AND by the reciprocal multiply -ffast-math may turn it
 *   into, and rounded through volatile floats so the host computes what the
 *   ICD does;
 * - so fxubcol_pack writes the same four bytes the emit's FX_PACK_UBYTE lines
 *   write - pargb[2] = R, [1] = G, [0] = B, [3] = A, an alpha of 255 for a
 *   3-component array - for every value of every channel;
 * - fxubcol_accept stands the bytes in for the floats only when nothing but the
 *   emit reads them: the switch on, packed colour, no software fallback, no
 *   lighting, no vertex program, GL_RENDER, and no DOOM 3 state - each fact
 *   alone refuses, over every combination;
 * - RETROGL_UBCOLOR is on by default since ICD 0.1.104: unset and the on words
 *   are on; the off words are off; anything else is on and marked unknown
 *   (fxdm_onoff). Until 0.1.104 it was opt-in (fxdm_offon), and this test
 *   asserted unset = off.
 *
 * fx_pack_ub is copied here from fxvbtmp.h; tests/python/
 * test_icd_ubcolor_source.py checks the fork still has exactly this body.
 *
 * TRUE SOURCE: fxubcol.h when this checkout's fork clone carries it, else the
 * pinned copy tests/native/fxubcol_pin.h (byte for byte the fork's header,
 * checked by test_icd_ubcolor_source.py).
 */
#include "munit.h"
#include <string.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxubcol.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxubcol.h"
#    define UBCOL_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxubcol.h"
#  endif
#endif
#ifndef UBCOL_FROM
#  include "fxdoom3_pin.h"
#  include "fxubcol_pin.h"
#  define UBCOL_FROM "pinned copy: tests/native/fxubcol_pin.h"
#endif

typedef float GLfloat;
typedef int GLint;
typedef unsigned char GLubyte;

/* fxvbtmp.h, the __SSE__ branch the shipping build compiles (-march=pentium3) */
static GLubyte fx_pack_ub(GLfloat f)
{
   f = f * 255.0f + 0.5f;
   if (f > 255.0f) f = 255.0f;   /* minss */
   if (f < 0.0f)   f = 0.0f;     /* maxss */
   return (GLubyte)(GLint)f;     /* cvttss2si */
}

static GLfloat tab_div[256], tab_rcp[256];

static void make_tables(void)
{
   int i;
   for (i = 0; i < 256; i++) {
      volatile float fi = (float) i, d = 255.0F, r = 1.0F / 255.0F;
      tab_div[i] = fi / d;     /* main/context.c: (float) i / 255.0F */
      tab_rcp[i] = fi * r;     /* what -freciprocal-math may make of it */
   }
}

/* the emit's float branch for one vertex (fxvbtmp.h TAG(emit), FX_PACKEDCOLOR) */
static void old_emit(GLubyte pargb[4], const GLubyte *c, unsigned size, const GLfloat *tab)
{
   GLfloat col[4];
   col[0] = tab[c[0]];
   col[1] = tab[c[1]];
   col[2] = tab[c[2]];
   col[3] = size == 4 ? tab[c[3]] : 1.0f;   /* trans_3_GLubyte_4f: alpha 1.0, unused below */
   pargb[2] = fx_pack_ub(col[0]);
   pargb[1] = fx_pack_ub(col[1]);
   pargb[0] = fx_pack_ub(col[2]);
   if (size == 4)
      pargb[3] = fx_pack_ub(col[3]);
   else
      pargb[3] = 255;
}

TEST(the_round_trip_is_the_identity_for_every_byte) {
   int i;
   make_tables();
   for (i = 0; i < 256; i++) {
      volatile GLfloat a = tab_div[i], b = tab_rcp[i];
      CHECK_EQ_I(fx_pack_ub(a), i);
      CHECK_EQ_I(fx_pack_ub(b), i);
   }
   /* and what the clamp is for: out-of-range floats a lit colour can carry */
   CHECK_EQ_I(fx_pack_ub(1.5f), 255);
   CHECK_EQ_I(fx_pack_ub(-0.25f), 0);
}

TEST(pack_writes_what_the_emit_writes) {
   unsigned size, ch, v, t;
   make_tables();
   for (size = 3; size <= 4; size++)
      for (t = 0; t < 2; t++) {
         const GLfloat *tab = t ? tab_rcp : tab_div;
         for (ch = 0; ch < size; ch++)
            for (v = 0; v < 256; v++) {
               GLubyte c[4] = { 17, 128, 240, 99 }, a[4], b[4];
               memset(a, 0xcd, 4);
               memset(b, 0xab, 4);
               c[ch] = (GLubyte) v;
               old_emit(a, c, size, tab);
               fxubcol_pack(b, c, size);
               CHECK(!memcmp(a, b, 4), "the same four bytes as the float branch");
            }
      }
   /* the byte order spelled out: R, G, B, A in -> B, G, R, A in pargb */
   {
      const GLubyte c[4] = { 0x11, 0x22, 0x33, 0x44 };
      GLubyte b[4];
      fxubcol_pack(b, c, 4);
      CHECK_EQ_I(b[0], 0x33);
      CHECK_EQ_I(b[1], 0x22);
      CHECK_EQ_I(b[2], 0x11);
      CHECK_EQ_I(b[3], 0x44);
      fxubcol_pack(b, c, 3);
      CHECK_EQ_I(b[3], 255);
   }
   /* seeded random colours */
   {
      unsigned x = 12345u, n;
      for (n = 0; n < 100000; n++) {
         GLubyte c[4], a[4], b[4];
         unsigned k;
         for (k = 0; k < 4; k++) {
            x = x * 1103515245u + 12345u;
            c[k] = (GLubyte) (x >> 16);
         }
         old_emit(a, c, 4, tab_rcp);
         fxubcol_pack(b, c, 4);
         CHECK(!memcmp(a, b, 4), "the same four bytes as the float branch");
      }
   }
}

TEST(accept_only_when_nothing_else_reads) {
   unsigned m, accepted = 0;
   int d3;
   for (m = 0; m < 64; m++)
      for (d3 = 0; d3 <= 4; d3++) {
         fxubcol_facts f;
         int want;
         f.on = (m >> 0) & 1;
         f.packed = (m >> 1) & 1;
         f.fallback = (m >> 2) & 1;
         f.lighting = (m >> 3) & 1;
         f.vprogram = (m >> 4) & 1;
         f.render = (m >> 5) & 1;
         f.d3state = d3;
         want = f.on && f.packed && !f.fallback && !f.lighting && !f.vprogram && f.render
                && d3 == 0;
         CHECK_EQ_I(!!fxubcol_accept(&f), want);
         accepted += want;
      }
   CHECK_EQ_U(accepted, 1);   /* exactly one combination of 320 */
}

TEST(the_switch_is_on_by_default_and_names_what_it_does_not_know) {
   static const char *const off[] = { "0", "off", "no", "false", "OFF", " 0 " };
   static const char *const on[] = { NULL, "", " ", "1", "on", "yes", "true", "ON", " 1 ", "\ton" };
   static const char *const odd[] = { "2", "maybe", "01", "onn", "1x" };
   unsigned i;
   int known;
   for (i = 0; i < sizeof off / sizeof off[0]; i++) {
      known = -1;
      CHECK_EQ_I(fxubcol_mode(off[i], &known), 0);
      CHECK_EQ_I(known, 1);
   }
   for (i = 0; i < sizeof on / sizeof on[0]; i++) {
      known = -1;
      CHECK_EQ_I(fxubcol_mode(on[i], &known), 1);
      CHECK_EQ_I(known, 1);
   }
   for (i = 0; i < sizeof odd / sizeof odd[0]; i++) {
      known = -1;
      CHECK_EQ_I(fxubcol_mode(odd[i], &known), 1);   /* the default applies */
      CHECK_EQ_I(known, 0);
   }
}

MUNIT_MAIN("MesaFX RETROGL_UBCOLOR: colour bytes into the vertex (ICD 0.1.104, on by default, " UBCOL_FROM ")", {
   RUN(the_round_trip_is_the_identity_for_every_byte);
   RUN(pack_writes_what_the_emit_writes);
   RUN(accept_only_when_nothing_else_reads);
   RUN(the_switch_is_on_by_default_and_names_what_it_does_not_know);
})
