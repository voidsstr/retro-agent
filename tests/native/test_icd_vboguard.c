/* test_icd_vboguard.c
 *
 * Guards voodoo-cleanroom ICD 0.1.95's vertex-buffer guard and RETROGL_VBO
 * (fork retro3dfx-gl, src/mesa/tnl/t_vboguard.h: the decisions; used by
 * tnl/t_array_api.c - the guard at the three draw entry points - and by the fx
 * driver: fxsetup.c reads the switch, fxdd.c offers or withholds
 * GL_ARB_vertex_buffer_object, fxapi.c logs, fxcaps.h declares the values).
 *
 * The defect it answers (2026-12-17, .124, ICD 0.1.94): DOOM 3's ARB
 * interaction path (draw_arb.cpp RB_ARB_DrawInteraction) sets its vertex-colour
 * pointer, &ac->color - offset 56 at stride 60 in the surface's AMBIENT cache -
 * while the light's LIGHTING cache (12 bytes a vertex) is the bound buffer. Our
 * software T&L read that buffer's store past its end and DOOM 3 died at two
 * outdoor viewpoints: in the compaction's gather (TNLC_GATHER) and in Mesa's
 * colour import (_trans_4_GLubyte_4f_raw). evidence: retro-agent voodoo-
 * cleanroom/vcr-kmd/evidence/perf_1217/d3sky.
 *
 * What is pinned here: the bytes a draw needs from a buffer (64-bit: hi x
 * stride passes 2^32), the three outcomes (client memory never checked; an
 * array past its buffer reads its current value; positions past theirs drop
 * the draw), a store-less buffer and an unsizable type counted as past the
 * end, the exact boundary, that Mesa's own bound (_MaxElement) wraps where the
 * guard does not, the type sizes (GL_DOUBLE included: Mesa's
 * _mesa_sizeof_type does not know it), and the RETROGL_VBO words and who is
 * offered vertex buffers.
 *
 * TRUE SOURCE when this checkout's fork clone (voodoo-cleanroom/build/
 * retro3dfx-gl) carries tnl/t_vboguard.h, else the pinned byte-identical copy
 * t_vboguard_pin.h; tests/python/test_icd_vboguard_source.py keeps them equal
 * and ties the call sites, the switch and the markers to the source, and
 * tests/python/test_icd_vboguard_real_mesa.py runs the TRUE t_array_api.c over
 * a buffer whose store ends at a PROT_NONE page.
 */
#include "munit.h"
#include <string.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/tnl/t_vboguard.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/tnl/t_vboguard.h"
#    define TNLV_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl tnl/t_vboguard.h"
#  endif
#endif
#ifndef T_VBOGUARD_H
#  include "t_vboguard_pin.h"
#  define TNLV_FROM "pinned copy: tests/native/t_vboguard_pin.h"
#endif

#define T_GL_BYTE           0x1400u
#define T_GL_UNSIGNED_BYTE  0x1401u
#define T_GL_SHORT          0x1402u
#define T_GL_UNSIGNED_SHORT 0x1403u
#define T_GL_INT            0x1404u
#define T_GL_UNSIGNED_INT   0x1405u
#define T_GL_FLOAT          0x1406u
#define T_GL_2_BYTES        0x1407u
#define T_GL_DOUBLE         0x140Au
#define T_GL_HALF_FLOAT_ARB 0x140Bu
#define T_GL_BITMAP         0x1A00u

/* DOOM 3's numbers: idDrawVert is 60 bytes with its colour at +56; a lighting
 * cache holds one 12-byte vector a vertex */
#define D3_STRIDE  60u
#define D3_COLOUR  56u
#define D3_LIGHT   12u
#define D3_VERTS   4000u

TEST(header_under_test)
{
   printf("    (%s)\n", TNLV_FROM);
   CHECK(TNLV_OK == 0 && TNLV_CURRENT != TNLV_OK && TNLV_DROP != TNLV_OK
         && TNLV_DROP != TNLV_CURRENT, "three distinct outcomes, OK = 0");
}

TEST(a_draw_needs_offset_plus_hi_strides_plus_one_element)
{
   CHECK_EQ_U(tnlv_need(0, 0, 60, 12), 12);
   CHECK_EQ_U(tnlv_need(56, 0, 60, 4), 60);
   CHECK_EQ_U(tnlv_need(56, 799, 60, 4), 48000);
   CHECK_EQ_U(tnlv_need(1000, 9, 16, 16), 1000 + 9 * 16 + 16);
}

TEST(doom3s_colour_pointer_runs_past_the_lighting_cache)
{
   const tnlv_u64 lighting = (tnlv_u64) D3_VERTS * D3_LIGHT;   /* 48000 bytes */
   const unsigned int esz = 4;                                 /* 4 x GL_UNSIGNED_BYTE */
   /* vertex 799's colour ends exactly at the end of the store: in range */
   CHECK_EQ_I(tnlv_check(2, 1, lighting, D3_COLOUR, 799, D3_STRIDE, esz, 0), TNLV_OK);
   /* vertex 800 needs 60 bytes more: the colour reads its current value */
   CHECK_EQ_I(tnlv_check(2, 1, lighting, D3_COLOUR, 800, D3_STRIDE, esz, 0), TNLV_CURRENT);
   /* the whole surface (the draw that faulted on .124) */
   CHECK_EQ_I(tnlv_check(2, 1, lighting, D3_COLOUR, D3_VERTS - 1, D3_STRIDE, esz, 0),
              TNLV_CURRENT);
   /* the same pointer in the AMBIENT cache, where it belongs, is in range */
   CHECK_EQ_I(tnlv_check(1, 1, (tnlv_u64) D3_VERTS * D3_STRIDE, D3_COLOUR, D3_VERTS - 1,
                         D3_STRIDE, esz, 0), TNLV_OK);
   /* the light vector itself (stride 12 in the lighting cache) is in range */
   CHECK_EQ_I(tnlv_check(2, 1, lighting, 0, D3_VERTS - 1, D3_LIGHT, 12, 0), TNLV_OK);
}

TEST(positions_past_their_buffer_drop_the_draw)
{
   CHECK_EQ_I(tnlv_check(1, 1, 900u * 60u, 0, 3999, 60, 12, 1), TNLV_DROP);
   CHECK_EQ_I(tnlv_check(1, 1, 900u * 60u, 0, 899, 60, 12, 1), TNLV_OK);
   /* the same overrun on any other array keeps the draw */
   CHECK_EQ_I(tnlv_check(1, 1, 900u * 60u, 0, 3999, 60, 12, 0), TNLV_CURRENT);
}

TEST(client_memory_is_never_checked)
{
   /* buffer object 0 = the application's own pointer: the guard has no size
    * to check it against, and a pointer value is no offset */
   CHECK_EQ_I(tnlv_check(0, 0, 0, 0xdeadbeefu, 0xffffffffu, 60, 16, 1), TNLV_OK);
   CHECK_EQ_I(tnlv_check(0, 1, 12, 56, 4000, 60, 4, 0), TNLV_OK);
}

TEST(a_buffer_with_no_store_or_an_unsizable_type_is_past_its_end)
{
   /* glBindBuffer without glBufferData: a name, no store */
   CHECK_EQ_I(tnlv_check(3, 0, 0, 0, 0, 16, 16, 0), TNLV_CURRENT);
   CHECK_EQ_I(tnlv_check(3, 0, 0, 0, 0, 16, 16, 1), TNLV_DROP);
   /* a store-less buffer is past its end even if it claims a size */
   CHECK_EQ_I(tnlv_check(3, 0, 4096, 0, 0, 16, 16, 0), TNLV_CURRENT);
   /* an element of no known size cannot be checked: never read it */
   CHECK_EQ_I(tnlv_check(3, 1, 4096, 0, 0, 16, 0, 0), TNLV_CURRENT);
   CHECK_EQ_I(tnlv_check(3, 1, 4096, 0, 0, 16, 0, 1), TNLV_DROP);
}

TEST(the_boundary_is_exact)
{
   /* the last element ending on the last byte is in; one byte less is out */
   const tnlv_u64 need = tnlv_need(56, 99, 60, 4);
   CHECK_EQ_I(tnlv_check(5, 1, need, 56, 99, 60, 4, 0), TNLV_OK);
   CHECK_EQ_I(tnlv_check(5, 1, need - 1, 56, 99, 60, 4, 0), TNLV_CURRENT);
   CHECK_EQ_I(tnlv_check(5, 1, need + 1, 56, 99, 60, 4, 0), TNLV_OK);
   /* stride 0 (every vertex reads one element) */
   CHECK_EQ_I(tnlv_check(5, 1, 16, 0, 123456, 0, 16, 0), TNLV_OK);
   CHECK_EQ_I(tnlv_check(5, 1, 15, 0, 0, 0, 16, 0), TNLV_CURRENT);
}

TEST(the_arithmetic_is_64_bit)
{
   /* 65537 vertices of 64 KB: hi x stride = 2^32. A 32-bit sum wraps to 12
    * bytes and would call a 4 GB claim in range - and read 4 GB */
   const unsigned int hi = 65536, stride = 65536, esz = 12;
   const tnlv_u64 size = 0xFFFFFF00u;
   CHECK_EQ_U(tnlv_need(0, hi, stride, esz), 0x10000000Cull);
   CHECK_EQ_U((unsigned int) ((unsigned int) hi * stride + esz), 12u);   /* the wrap */
   CHECK_EQ_I(tnlv_check(9, 1, size, 0, hi, stride, esz, 1), TNLV_DROP);
   /* the largest sum the types allow is exact */
   CHECK_EQ_U(tnlv_need(0xFFFFFFFFull, 0xFFFFFFFFu, 0xFFFFFFFFu, 32),
              0xFFFFFFFFull + 0xFFFFFFFFull * 0xFFFFFFFFull + 32);
   /* an offset past 4 GB (a 64-bit pointer value is never one, but the sum
    * must not care) */
   CHECK_EQ_I(tnlv_check(9, 1, 0xFFFFFFFFull, 0x100000000ull, 0, 4, 4, 0), TNLV_CURRENT);
}

TEST(mesas_own_bound_wraps_where_the_guard_does_not)
{
   /* main/varray.c update_array: _MaxElement = (size - offset) / stride, into
    * a GLuint. An ambient cache from DOOM 3's per-frame buffer sits at a large
    * offset; the same offset in a 48000-byte lighting cache: */
   const long size = 48000, offset = 100000 + 56, stride = 60;
   const unsigned int mesa = tnlv_mesa_max(size, offset, stride);
   CHECK(mesa > 4000000000u, "Mesa's count wraps to about 4 billion 'valid' vertices");
   CHECK_EQ_I(tnlv_check(2, 1, (tnlv_u64) size, (tnlv_u64) offset, 0, 60, 4, 0), TNLV_CURRENT);
   /* where the offset is inside, both agree on the count */
   CHECK_EQ_U(tnlv_mesa_max(48000, 56, 60), 799);
}

TEST(the_type_sizes_include_double)
{
   CHECK_EQ_U(tnlv_type_size(T_GL_BYTE), 1);
   CHECK_EQ_U(tnlv_type_size(T_GL_UNSIGNED_BYTE), 1);
   CHECK_EQ_U(tnlv_type_size(T_GL_SHORT), 2);
   CHECK_EQ_U(tnlv_type_size(T_GL_UNSIGNED_SHORT), 2);
   CHECK_EQ_U(tnlv_type_size(T_GL_INT), 4);
   CHECK_EQ_U(tnlv_type_size(T_GL_UNSIGNED_INT), 4);
   CHECK_EQ_U(tnlv_type_size(T_GL_FLOAT), 4);
   CHECK_EQ_U(tnlv_type_size(T_GL_DOUBLE), 8);           /* glVertexPointer takes it */
   CHECK_EQ_U(tnlv_type_size(T_GL_HALF_FLOAT_ARB), 2);
   /* Mesa's private GL_BOOLEAN, what glEdgeFlagPointer stores (main/varray.c):
    * one byte. The first 0.1.95 build (eac2117) said 0, and esz 0 counts as past
    * the end - so an edge-flag array of 900 flags in a 900-byte buffer, drawn
    * over its 900 vertices, read its current value (review, 2026-12-17) */
   CHECK_EQ_U(tnlv_type_size(0x9999u), 1);
   CHECK_EQ_I(tnlv_check(31, 1, 900, 0, 899, 1, 1u * tnlv_type_size(0x9999u), 0), TNLV_OK);
   CHECK_EQ_I(tnlv_check(31, 1, 900, 0, 899, 1, 0u /* eac2117's esz */, 0), TNLV_CURRENT);
   CHECK_EQ_I(tnlv_check(31, 1, 900, 0, 900, 1, 1u * tnlv_type_size(0x9999u), 0), TNLV_CURRENT);
   CHECK_EQ_U(tnlv_type_size(T_GL_2_BYTES), 0);          /* a glCallLists type, not an array's */
   CHECK_EQ_U(tnlv_type_size(T_GL_BITMAP), 0);
   CHECK_EQ_U(tnlv_type_size(0), 0);
}

TEST(retrogl_vbo_words)
{
   int known = -1;
   CHECK_EQ_I(tnlv_vbo_mode(NULL, &known), TNLV_VBO_DOOM3);
   CHECK_EQ_I(known, 1);
   CHECK_EQ_I(tnlv_vbo_mode("", &known), TNLV_VBO_DOOM3);
   CHECK_EQ_I(known, 1);
   CHECK_EQ_I(tnlv_vbo_mode("   ", &known), TNLV_VBO_DOOM3);
   CHECK_EQ_I(known, 1);
   CHECK_EQ_I(tnlv_vbo_mode("doom3", &known), TNLV_VBO_DOOM3);
   CHECK_EQ_I(known, 1);
   CHECK_EQ_I(tnlv_vbo_mode(" DOOM3\t", &known), TNLV_VBO_DOOM3);
   CHECK_EQ_I(known, 1);
   {
      /* "all" and "none" are RETROGL_EMULATE's words (fxdoom3.h): every process,
       * no process. eac2117 read both as unknown, i.e. the doom3 default */
      static const char *const on[] = { "1", "on", "ON", " yes", "true ", "True", "all", "ALL" };
      static const char *const off[] = { "0", "off", "Off", "no", " FALSE ", "none", "None " };
      unsigned int i;
      for (i = 0; i < sizeof on / sizeof on[0]; i++) {
         known = -1;
         CHECK(tnlv_vbo_mode(on[i], &known) == TNLV_VBO_ON && known == 1, on[i]);
      }
      for (i = 0; i < sizeof off / sizeof off[0]; i++) {
         known = -1;
         CHECK(tnlv_vbo_mode(off[i], &known) == TNLV_VBO_OFF && known == 1, off[i]);
      }
   }
   /* anything else is the default, and says it is unknown */
   {
      static const char *const unk[] = { "auto", "2", "doom", "doom33", "o n", "onx", "-1" };
      unsigned int i;
      for (i = 0; i < sizeof unk / sizeof unk[0]; i++) {
         known = -1;
         CHECK(tnlv_vbo_mode(unk[i], &known) == TNLV_VBO_DOOM3 && known == 0, unk[i]);
      }
   }
   CHECK_EQ_I(tnlv_vbo_mode("on", NULL), TNLV_VBO_ON);   /* no known pointer: fine */
}

TEST(who_is_offered_vertex_buffers)
{
   CHECK_EQ_I(tnlv_vbo_advertised(TNLV_VBO_ON, 0), 1);
   CHECK_EQ_I(tnlv_vbo_advertised(TNLV_VBO_ON, 1), 1);
   CHECK_EQ_I(tnlv_vbo_advertised(TNLV_VBO_OFF, 0), 0);
   CHECK_EQ_I(tnlv_vbo_advertised(TNLV_VBO_OFF, 1), 0);
   /* the default: everyone but RETROGL_EMULATE's scope (doom3*.exe) */
   CHECK_EQ_I(tnlv_vbo_advertised(TNLV_VBO_DOOM3, 0), 1);
   CHECK_EQ_I(tnlv_vbo_advertised(TNLV_VBO_DOOM3, 1), 0);
   CHECK_EQ_I(tnlv_vbo_advertised(tnlv_vbo_mode(NULL, NULL), 1), 0);
   CHECK_EQ_I(tnlv_vbo_advertised(tnlv_vbo_mode(NULL, NULL), 0), 1);
}

MUNIT_MAIN("ICD 0.1.95 vertex-buffer guard + RETROGL_VBO (tnl/t_vboguard.h)", {
   RUN(header_under_test);
   RUN(a_draw_needs_offset_plus_hi_strides_plus_one_element);
   RUN(doom3s_colour_pointer_runs_past_the_lighting_cache);
   RUN(positions_past_their_buffer_drop_the_draw);
   RUN(client_memory_is_never_checked);
   RUN(a_buffer_with_no_store_or_an_unsizable_type_is_past_its_end);
   RUN(the_boundary_is_exact);
   RUN(the_arithmetic_is_64_bit);
   RUN(mesas_own_bound_wraps_where_the_guard_does_not);
   RUN(the_type_sizes_include_double);
   RUN(retrogl_vbo_words);
   RUN(who_is_offered_vertex_buffers);
})
