/* test_icd_tnlreuse.c
 *
 * Guards voodoo-cleanroom ICD 0.1.94's RETROGL_TNL_REUSE (fork retro3dfx-gl,
 * branch retro3dfx-094-reuse: src/mesa/tnl/t_reuse.h, used by tnl/t_array_api.c
 * (the key each array draw arms), tnl/t_vb_vertex.c (the hit check and the
 * replay), main/bufferobj.c (the data generation) and the fx driver (switch,
 * log, capability markers)).
 *
 * The defect it answers: DOOM 3 draws every light interaction of a surface in
 * two or three passes over the same vertex-buffer range with the same
 * modelview-projection, and Mesa 6.2 transforms, clip-tests and divides every
 * vertex again for each pass (research voodoo-cleanroom/docs/research/
 * doom3-v5/ r07 T4a, r14). With the switch on, a draw whose KEY equals the key
 * of what the vertex stage's store holds gets the stored outputs instead.
 *
 * What is pinned here: the switch words; which draws may be keyed; that the
 * data generation never repeats; that every input of the vertex stage is in
 * the key and nothing it does not read; that the key compares BITS (a float
 * compare would call -0.0 and +0.0 equal); the store protocol (record before
 * a compute, hit only on an armed draw against a kept key); and, on a model of
 * the stage and of Mesa's clipper (which ORs plane bits into the clip codes of
 * the vertices it visits), that reuse ON hands every draw the same outputs as
 * reuse OFF, bit for bit.
 *
 * TRUE SOURCE when this checkout's fork clone (voodoo-cleanroom/build/
 * retro3dfx-gl) carries tnl/t_reuse.h and main/retrogen.h (the buffer data
 * generation), else the pinned byte-identical copies t_reuse_pin.h and
 * retrogen_pin.h; tests/python/test_icd_tnlreuse_source.py keeps them equal
 * and ties the call sites, the switch and the capability markers to the
 * source.
 *
 * Review fixes pinned here (2026-12-16): the switch's "doom3" value (on only
 * in RETROGL_EMULATE's scope - a value left in the environment cannot touch
 * another title), 64-bit counters (a long session wrapped the 32-bit ones)
 * printed without %llu (Windows 98 / XP msvcrt has none), and a 64-bit data
 * generation that moved from tnl/ to main/ (core Mesa does not include tnl/).
 */
#include "munit.h"
#include <string.h>
#include <stdlib.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/tnl/t_reuse.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/tnl/t_reuse.h"
#    define TNLR_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl tnl/t_reuse.h"
#  endif
#endif
#ifndef T_REUSE_H
#  include "t_reuse_pin.h"
#  define TNLR_FROM "pinned copy: tests/native/t_reuse_pin.h"
#endif
#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/main/retrogen.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/main/retrogen.h"
#    define RGEN_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl main/retrogen.h"
#  endif
#endif
#ifndef RETROGEN_H
#  include "retrogen_pin.h"
#  define RGEN_FROM "pinned copy: tests/native/retrogen_pin.h"
#endif

#define T_GL_FLOAT   0x1406u
#define T_GL_SHORT   0x1402u
#define T_GL_RENDER  0x1C00u
#define T_GL_SELECT  0x1C02u
#define T_MAT_GENERAL 0u
#define T_MAT_3D      5u

/* the bits of a float, and a float from bits */
static unsigned int
fbits(float f)
{
   unsigned int u;
   memcpy(&u, &f, sizeof(u));
   return u;
}

static float
bitsf(unsigned int u)
{
   float f;
   memcpy(&f, &u, sizeof(f));
   return f;
}

/* store bits into a float slot without a float register in between (a
 * 32-bit x87 return would quieten a signalling NaN) */
static void
setbits(float *dst, unsigned int u)
{
   memcpy(dst, &u, sizeof(u));
}

/* One draw's inputs, as plain values: what tnlr_arm reads from the GL state */
struct inputs {
   const void *buf, *data, *offset;
   unsigned long long gen;
   unsigned int name, stride, size, type, first, count;
   int gathered;
   float mvp[16];
   unsigned int mvp_type;
   int need_eye;
   float mv[16];
   unsigned int mv_type;
   int need_ndc;
   unsigned int planes;
   float plane[TNLR_MAX_PLANES][4];
   float win[16];
   unsigned int render_mode, x87, mxcsr;
};

static char obj_a, obj_b, data_a, data_b;

static void
inputs_default(struct inputs *in)
{
   int i, j;
   memset(in, 0, sizeof(*in));
   in->buf = &obj_a;
   in->data = &data_a;
   in->offset = (const void *) (unsigned long) 1200;   /* an offset in the VBO */
   in->name = 7;
   in->gen = 41;
   in->stride = 60;                 /* DOOM 3's idDrawVert */
   in->size = 3;
   in->type = T_GL_FLOAT;
   in->first = 0;
   in->count = 96;
   for (i = 0; i < 16; i++) {
      in->mvp[i] = 0.25f * (float) (i + 1) - 1.5f;
      in->mv[i] = (i % 5 == 0) ? 1.0f : 0.0f;
      in->win[i] = (i % 5 == 0) ? 1.0f : 0.0f;
   }
   in->win[0] = 320.0f; in->win[5] = 240.0f; in->win[10] = 32767.5f;
   in->win[12] = 320.0f; in->win[13] = 240.0f; in->win[14] = 32767.5f;
   in->mvp_type = T_MAT_GENERAL;
   in->mv_type = T_MAT_3D;
   in->need_ndc = 1;
   for (i = 0; i < TNLR_MAX_PLANES; i++)
      for (j = 0; j < 4; j++)
         in->plane[i][j] = (float) (i * 4 + j) + 0.5f;
   in->render_mode = T_GL_RENDER;
   in->x87 = 0x027f;                 /* 53-bit precision, nearest, masked */
   in->mxcsr = 0x1f80;               /* the reset value: nearest, all masked */
}

static void
build(struct tnlr_key *k, const struct inputs *in)
{
   tnlr_key_clear(k);
   tnlr_key_source(k, in->buf, in->data, in->name, in->gen, in->offset,
                   in->stride, in->size, in->type, in->first, in->count,
                   in->gathered);
   tnlr_key_transform(k, in->mvp, in->mvp_type, in->need_eye, in->mv,
                      in->mv_type, in->need_ndc, in->planes,
                      (const float (*)[4]) in->plane, in->win,
                      in->render_mode, in->x87, in->mxcsr);
}

static int
same(const struct inputs *a, const struct inputs *b)
{
   struct tnlr_key ka, kb;
   build(&ka, a);
   build(&kb, b);
   return tnlr_key_equal(&ka, NULL, &kb, NULL);
}

TEST(header_under_test)
{
   printf("    (%s)\n", TNLR_FROM);
   printf("    (%s)\n", RGEN_FROM);
   CHECK(TNLR_OFF == 0 && TNLR_ON == 1 && TNLR_DOOM3 == 2, "RETROGL_TNL_REUSE values");
   CHECK(TNLR_MAX_PLANES == 6, "Mesa 6.2's MAX_CLIP_PLANES");
   CHECK(TNLR_N_NUM == 8, "the counters");
   CHECK(sizeof(tnlr_u64) == 8, "the counters and the generation are 64-bit");
}

TEST(the_switch_is_off_unless_asked)
{
   int k;
   CHECK_EQ_I(tnlr_mode(NULL, &k), TNLR_OFF);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(tnlr_mode("", &k), TNLR_OFF);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(tnlr_mode("  ", &k), TNLR_OFF);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(tnlr_mode("0", &k), TNLR_OFF);      CHECK_EQ_I(k, 1);
   CHECK_EQ_I(tnlr_mode("Off", &k), TNLR_OFF);    CHECK_EQ_I(k, 1);
   CHECK_EQ_I(tnlr_mode("no", &k), TNLR_OFF);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(tnlr_mode("FALSE", &k), TNLR_OFF);  CHECK_EQ_I(k, 1);
   CHECK_EQ_I(tnlr_mode("1", &k), TNLR_ON);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(tnlr_mode(" 1 ", &k), TNLR_ON);     CHECK_EQ_I(k, 1);   /* `set X=1 ` */
   CHECK_EQ_I(tnlr_mode("\tON", &k), TNLR_ON);    CHECK_EQ_I(k, 1);
   CHECK_EQ_I(tnlr_mode("yes", &k), TNLR_ON);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(tnlr_mode("True", &k), TNLR_ON);    CHECK_EQ_I(k, 1);
   /* doom3: on only in RETROGL_EMULATE's scope (tnlr_active) */
   CHECK_EQ_I(tnlr_mode("doom3", &k), TNLR_DOOM3);   CHECK_EQ_I(k, 1);
   CHECK_EQ_I(tnlr_mode(" DOOM3\t", &k), TNLR_DOOM3); CHECK_EQ_I(k, 1);
   CHECK_EQ_I(tnlr_mode("doom", &k), TNLR_OFF);      CHECK_EQ_I(k, 0);
   CHECK_EQ_I(tnlr_mode("doom3.exe", &k), TNLR_OFF); CHECK_EQ_I(k, 0);
   /* anything else is the default, and said to be unknown */
   CHECK_EQ_I(tnlr_mode("2", &k), TNLR_OFF);      CHECK_EQ_I(k, 0);
   CHECK_EQ_I(tnlr_mode("onn", &k), TNLR_OFF);    CHECK_EQ_I(k, 0);
   CHECK_EQ_I(tnlr_mode("1 1", &k), TNLR_OFF);    CHECK_EQ_I(k, 0);
   CHECK_EQ_I(tnlr_mode("on", NULL), TNLR_ON);    /* known is optional */
}

TEST(doom3_keys_only_inside_the_emulation_scope)
{
   /* tnlr_active(mode, fxem_scope) -> the value tnl_reuse_mode takes */
   CHECK_EQ_I(tnlr_active(TNLR_OFF, 0), TNLR_OFF);
   CHECK_EQ_I(tnlr_active(TNLR_OFF, 1), TNLR_OFF);
   CHECK_EQ_I(tnlr_active(TNLR_ON, 0), TNLR_ON);       /* "1": every process */
   CHECK_EQ_I(tnlr_active(TNLR_ON, 1), TNLR_ON);
   CHECK_EQ_I(tnlr_active(TNLR_DOOM3, 1), TNLR_ON);    /* doom3*.exe, or RETROGL_EMULATE=all */
   CHECK_EQ_I(tnlr_active(TNLR_DOOM3, 0), TNLR_OFF);   /* Quake II with the value left set */
   CHECK_EQ_I(tnlr_active(-1, 1), TNLR_OFF);
   CHECK_EQ_I(tnlr_active(7, 1), TNLR_OFF);
   /* and an active value is one tnlr_nokey keys with */
   CHECK_EQ_I(tnlr_nokey(tnlr_active(TNLR_DOOM3, 1), 0, 0, 1, 7, 0, 96, 3025), 0);
   CHECK_EQ_I(tnlr_nokey(tnlr_active(TNLR_DOOM3, 0), 0, 0, 1, 7, 0, 96, 3025), TNLR_NOKEY_OFF);
   /* the raw value is never handed to tnlr_nokey: doom3 itself is "off" there */
   CHECK_EQ_I(tnlr_nokey(TNLR_DOOM3, 0, 0, 1, 7, 0, 96, 3025), TNLR_NOKEY_OFF);
}

TEST(a_draw_is_keyed_only_from_a_buffer_object_nothing_writes_without_a_call)
{
   /* mode, locked, program, array, name, mapped, count, capacity */
   CHECK_EQ_I(tnlr_nokey(TNLR_ON, 0, 0, 1, 7, 0, 96, 3025), 0);
   CHECK_EQ_I(tnlr_nokey(TNLR_ON, 0, 0, 1, 7, 0, 3025, 3025), 0);
   CHECK_EQ_I(tnlr_nokey(TNLR_OFF, 0, 0, 1, 7, 0, 96, 3025), TNLR_NOKEY_OFF);
   CHECK_EQ_I(tnlr_nokey(-1, 0, 0, 1, 7, 0, 96, 3025), TNLR_NOKEY_OFF);   /* never read */
   CHECK_EQ_I(tnlr_nokey(TNLR_ON, 1, 0, 1, 7, 0, 96, 3025), TNLR_NOKEY_LOCKED);
   CHECK_EQ_I(tnlr_nokey(TNLR_ON, 0, 1, 1, 7, 0, 96, 3025), TNLR_NOKEY_PROGRAM);
   CHECK_EQ_I(tnlr_nokey(TNLR_ON, 0, 0, 0, 7, 0, 96, 3025), TNLR_NOKEY_NOARRAY);
   /* client memory can change between two draws without a single GL call */
   CHECK_EQ_I(tnlr_nokey(TNLR_ON, 0, 0, 1, 0, 0, 96, 3025), TNLR_NOKEY_CLIENT);
   /* a mapped buffer can be written through its pointer, also without a call */
   CHECK_EQ_I(tnlr_nokey(TNLR_ON, 0, 0, 1, 7, 1, 96, 3025), TNLR_NOKEY_MAPPED);
   CHECK_EQ_I(tnlr_nokey(TNLR_ON, 0, 0, 1, 7, 0, 0, 3025), TNLR_NOKEY_COUNT);
   CHECK_EQ_I(tnlr_nokey(TNLR_ON, 0, 0, 1, 7, 0, 3026, 3025), TNLR_NOKEY_COUNT);
}

TEST(a_data_generation_never_repeats_and_is_never_zero)
{
   /* main/retrogen.h: ONE 64-bit counter for every buffer object */
   unsigned long long c = 0, g1, g2, g3;
   g1 = retro_gen_next(&c);
   g2 = retro_gen_next(&c);
   CHECK(g1 != 0 && g2 != 0 && g2 > g1, "fresh, increasing");
   /* past 2^32 - where 0.1.94's first 32-bit counter wrapped - it goes on */
   c = 0xffffffffull;
   g1 = retro_gen_next(&c);
   CHECK(g1 == 0x100000000ull, "no wrap at 2^32");
   CHECK((unsigned int) g1 == 0u, "(the old 32-bit counter would have read 0 here)");
   /* and the one wrap there is (after 2^64 writes) skips 0 */
   c = 0xfffffffffffffffeull;
   g1 = retro_gen_next(&c);
   g2 = retro_gen_next(&c);
   g3 = retro_gen_next(&c);
   CHECK(g1 == 0xffffffffffffffffull, "the last value");
   CHECK(g2 == 1ull, "the wrap skips 0");
   CHECK(g3 == 2ull, "then counts on");
}

TEST(equal_inputs_make_equal_keys_whatever_was_in_the_memory_before)
{
   struct inputs a;
   struct tnlr_key k1, k2;
   inputs_default(&a);
   memset(&k1, 0xa5, sizeof(k1));     /* garbage in the padding a 64-bit host has */
   memset(&k2, 0x3c, sizeof(k2));
   build(&k1, &a);
   build(&k2, &a);
   CHECK(tnlr_key_equal(&k1, NULL, &k2, NULL), "same inputs, same key");
   CHECK(memcmp(&k1, &k2, sizeof(k1)) == 0, "byte for byte");
}

TEST(every_input_of_the_vertex_stage_is_in_the_key)
{
   struct inputs a, b;
   int i;
   inputs_default(&a);

#define DIFF(stmt, what) do { b = a; stmt; CHECK(!same(&a, &b), what); } while (0)
   /* the positions: which buffer, where in it, which bytes, which data */
   DIFF(b.buf = &obj_b, "another buffer object");
   DIFF(b.data = &data_b, "the buffer re-specified (new storage)");
   DIFF(b.name = 8, "another name");
   DIFF(b.gen = 42, "the buffer written (a new data generation)");
   DIFF(b.gen = a.gen + (1ull << 32), "a generation that differs only above bit 31");
   DIFF(b.offset = (const void *) (unsigned long) 1260, "another offset");
   DIFF(b.stride = 64, "another stride");
   DIFF(b.size = 4, "4-component positions (shadow volumes)");
   DIFF(b.type = T_GL_SHORT, "another type");
   DIFF(b.first = 1, "another first vertex (a rebase)");
   DIFF(b.count = 95, "another count");
   DIFF(b.gathered = 1, "a gathered VB is not the contiguous one");
   /* the transform: every bit of the matrix, and its type (the routine) */
   for (i = 0; i < 16; i++)
      DIFF(b.mvp[i] = bitsf(fbits(a.mvp[i]) ^ 1u), "one bit of the modelview-projection");
   DIFF(b.mvp_type = T_MAT_3D, "another matrix type picks another routine");
   DIFF(b.need_eye = 1, "eye coordinates wanted");
   DIFF(b.need_ndc = 0, "no projected coordinates");
   /* the user clip planes, when enabled */
   DIFF(b.planes = 1, "a plane enabled");
   a.planes = 0x5;                      /* planes 0 and 2 on */
   DIFF(b.planes = 0x4, "a plane disabled");
   DIFF(b.plane[0][3] = 9.0f, "an enabled plane moved");
   DIFF(b.plane[2][0] = bitsf(fbits(a.plane[2][0]) ^ 1u), "one bit of an enabled plane");
   a.planes = 0;
   /* the viewport / depth range and the render mode (task: in the key) */
   for (i = 0; i < 16; i++)
      DIFF(b.win[i] = bitsf(fbits(a.win[i]) ^ 1u), "one bit of the window map");
   DIFF(b.render_mode = T_GL_SELECT, "selection");
   /* the FPU controls the transform and the clip test run under */
   DIFF(b.x87 = 0x007f, "x87 24-bit precision");
   DIFF(b.x87 = 0x0e7f, "x87 rounding toward zero");
   DIFF(b.mxcsr = 0x9f80, "SSE flush-to-zero");
   DIFF(b.mxcsr = 0x7f80, "SSE rounding toward zero");
   DIFF(b.mxcsr = 0x1fc0, "SSE denormals-are-zero");
   /* with eye coordinates on, the modelview is an input */
   a.need_eye = 1;
   for (i = 0; i < 16; i++)
      DIFF(b.mv[i] = bitsf(fbits(a.mv[i]) ^ 1u), "one bit of the modelview (eye coordinates)");
   DIFF(b.mv_type = T_MAT_GENERAL, "the modelview's type");
#undef DIFF
}

TEST(what_the_vertex_stage_does_not_read_is_not_in_the_key)
{
   struct inputs a, b;
   inputs_default(&a);

#define SAME(stmt, what) do { b = a; stmt; CHECK(same(&a, &b), what); } while (0)
   /* without eye coordinates the stage never reads the modelview (its
    * product is the modelview-projection, already in the key) */
   SAME(b.mv[3] = 123.0f, "the modelview without eye coordinates");
   SAME(b.mv_type = T_MAT_GENERAL, "its type without eye coordinates");
   /* a plane's coefficients matter only while it is enabled */
   SAME(b.plane[1][2] = -77.0f, "a disabled plane");
   a.planes = 0x1;
   SAME(b.plane[3][0] = 5.0f, "another disabled plane while one is on");
   a.planes = 0;
   /* FPU status flags and exception masks do not change a result */
   SAME(b.x87 = 0x0240, "x87 exception masks");
   SAME(b.mxcsr = 0x1fbf, "MXCSR status flags");
   SAME(b.mxcsr = 0x0000, "MXCSR exception masks (nothing traps under the ICD)");
#undef SAME
   /* a gathered VB is named by its source list, not by a first vertex */
   {
      struct tnlr_key ka, kb;
      unsigned int list[3] = { 4, 9, 2 };
      a.gathered = 1;
      a.count = 3;
      b = a;
      b.first = 900;
      build(&ka, &a);
      build(&kb, &b);
      CHECK(tnlr_key_equal(&ka, list, &kb, list), "the first vertex of a gathered VB");
   }
}

TEST(the_key_compares_bits_not_values)
{
   struct inputs a, b;
   inputs_default(&a);
   b = a;
   /* -0.0 == +0.0 as floats, yet a matrix entry of -0.0 can give a result of
    * another sign (x * -0 + -0); the key must call them different */
   a.mvp[3] = 0.0f;
   b.mvp[3] = -0.0f;
   CHECK(a.mvp[3] == b.mvp[3], "equal as floats");
   CHECK(!same(&a, &b), "different keys");
   /* NaN != NaN as floats, but the same NaN bits are the same input */
   setbits(&a.mvp[3], 0x7fc00001u);
   setbits(&b.mvp[3], 0x7fc00001u);
   CHECK(same(&a, &b), "the same NaN bits: the same key");
   setbits(&b.mvp[3], 0x7fc00002u);
   CHECK(!same(&a, &b), "another NaN payload: another key");
   /* a signalling NaN survives the copy (an x87 load would quieten it) */
   setbits(&a.mvp[3], 0x7f800001u);
   setbits(&b.mvp[3], 0x7fc00001u);
   CHECK(!same(&a, &b), "a signalling NaN is not its quiet twin");
}

TEST(a_gathered_list_is_compared_entry_by_entry)
{
   struct inputs a;
   struct tnlr_key k1, k2;
   unsigned int l1[5] = { 10, 12, 11, 40, 41 };
   unsigned int l2[5] = { 10, 12, 11, 40, 41 };
   unsigned int l3[5] = { 10, 12, 11, 41, 40 };   /* the same set, another order */
   inputs_default(&a);
   a.gathered = 1;
   a.count = 5;
   build(&k1, &a);
   build(&k2, &a);
   CHECK(tnlr_key_equal(&k1, l1, &k2, l2), "the same list");
   CHECK(!tnlr_key_equal(&k1, l1, &k2, l3), "another order is another VB");
   l2[4] = 42;
   CHECK(!tnlr_key_equal(&k1, l1, &k2, l2), "one entry differs");
   CHECK(!tnlr_key_equal(&k1, l1, &k2, NULL), "a missing list never matches");
}

TEST(the_store_reuses_only_what_it_holds)
{
   struct inputs a, b;
   struct tnlr_pending p;
   struct tnlr_store s;
   unsigned int copy[8];

   memset(&p, 0, sizeof(p));
   memset(&s, 0, sizeof(s));
   s.src = copy;
   s.srcsize = 8;
   inputs_default(&a);
   b = a;
   b.gen = 99;

   /* nothing kept yet: no hit; computing an armed draw keeps its key */
   build(&p.key, &a);
   p.armed = 1;
   CHECK(!tnlr_hit(&p, &s), "an empty store");
   tnlr_record(&p, &s);
   CHECK(s.have, "kept");
   /* the same draw again: hit */
   CHECK(tnlr_hit(&p, &s), "the second pass");
   /* not armed (immediate mode, a locked range, a display list): never a hit */
   p.armed = 0;
   CHECK(!tnlr_hit(&p, &s), "an unarmed run");
   /* ... and when it computes, what the store holds is nothing reusable */
   tnlr_record(&p, &s);
   CHECK(!s.have, "an unkeyed compute");
   p.armed = 1;
   CHECK(!tnlr_hit(&p, &s), "so the next draw transforms");
   tnlr_record(&p, &s);
   /* the buffer written between two passes: another key, a miss */
   build(&p.key, &b);
   CHECK(!tnlr_hit(&p, &s), "a new data generation");
   tnlr_record(&p, &s);
   CHECK(tnlr_hit(&p, &s), "then that one is kept");
   /* only the LAST draw is kept: a, b, a - the third transforms */
   build(&p.key, &a);
   CHECK(!tnlr_hit(&p, &s), "one entry");
}

TEST(a_gathered_list_longer_than_the_copy_leaves_the_store_unkeyed)
{
   struct inputs a;
   struct tnlr_pending p;
   struct tnlr_store s;
   unsigned int copy[4], list[6] = { 1, 2, 3, 4, 5, 6 };

   memset(&p, 0, sizeof(p));
   memset(&s, 0, sizeof(s));
   s.src = copy;
   s.srcsize = 4;
   inputs_default(&a);
   a.gathered = 1;
   a.count = 6;
   build(&p.key, &a);
   p.src = list;
   p.armed = 1;
   tnlr_record(&p, &s);
   CHECK(!s.have, "6 entries do not fit 4: nothing kept");
   a.count = 4;
   build(&p.key, &a);
   tnlr_record(&p, &s);
   CHECK(s.have, "4 fit");
   CHECK(memcmp(copy, list, 4 * sizeof(unsigned int)) == 0, "copied");
   list[0] = 77;                      /* the compaction rewrites its list per chunk */
   CHECK(!tnlr_hit(&p, &s), "the next chunk's list is compared against the copy");
   s.src = NULL;
   tnlr_record(&p, &s);
   CHECK(!s.have, "no copy buffer: nothing kept");
}

TEST(the_recent_key_statistic_is_never_zero_and_tells_draws_apart)
{
   struct inputs a, b;
   struct tnlr_key ka, kb;
   unsigned int list[3] = { 5, 6, 7 };
   inputs_default(&a);
   b = a;
   b.offset = (const void *) (unsigned long) 1320;
   build(&ka, &a);
   build(&kb, &b);
   CHECK(tnlr_stat_hash(&ka, NULL) != 0, "never an empty slot");
   CHECK(tnlr_stat_hash(&ka, NULL) == tnlr_stat_hash(&ka, NULL), "stable");
   CHECK(tnlr_stat_hash(&ka, NULL) != tnlr_stat_hash(&kb, NULL), "another offset");
   a.gathered = 1;
   a.count = 3;
   build(&ka, &a);
   CHECK(tnlr_stat_hash(&ka, list) != tnlr_stat_hash(&ka, NULL), "the list counts");
}

TEST(a_counter_prints_whole_past_32_bits)
{
   char d[TNLR_DEC_LEN];
   CHECK(strcmp(tnlr_u64_dec(d, 0), "0") == 0, "0");
   CHECK(strcmp(tnlr_u64_dec(d, 7), "7") == 0, "7");
   CHECK(strcmp(tnlr_u64_dec(d, 10), "10") == 0, "10");
   CHECK(strcmp(tnlr_u64_dec(d, 1600000), "1600000") == 0, "1600000");
   CHECK(strcmp(tnlr_u64_dec(d, 4294967295ull), "4294967295") == 0, "2^32 - 1");
   /* DOOM 3 at ~770,000 reused vertices a second passes 2^32 in ~93 minutes:
    * 0.1.94's first 32-bit counter printed what is left after the wrap */
   CHECK(strcmp(tnlr_u64_dec(d, 4294967296ull + 5u), "4294967301") == 0, "2^32 + 5");
   CHECK((unsigned int) (4294967296ull + 5u) == 5u, "(the 32-bit counter would have said 5)");
   CHECK(strcmp(tnlr_u64_dec(d, 18446744073709551615ull), "18446744073709551615") == 0,
         "2^64 - 1 fits TNLR_DEC_LEN");
   CHECK(strlen(d) + 1 == TNLR_DEC_LEN, "exactly");
}

/* =====================================================================
 * A model of the vertex stage and of what runs after it, driven the way
 * t_vb_vertex.c drives t_reuse.h: record before a compute; on a hit, the
 * stored outputs with the clip codes as the clip test left them. The model's
 * "clipper" ORs plane bits into the codes of the vertices it visits, as Mesa's
 * POLY_CLIP does. Every draw's outputs with reuse ON must equal, bit for bit,
 * what a compute gives (reuse OFF).
 * ===================================================================== */
#define MV 16
struct model_vb {
   float clip[MV][4], ndc[MV][4];
   unsigned char codes[MV];
   unsigned char ormask, andmask;
};

/* the "transform + clip test": a pure function of the positions and the key */
static void
model_compute(const float (*pos)[3], unsigned int n, const struct tnlr_key *k,
              struct model_vb *out)
{
   unsigned int i, j;
   float m[16];
   memcpy(m, k->mvp, sizeof(m));
   out->ormask = 0;
   out->andmask = 0x3f;
   for (i = 0; i < n; i++) {
      unsigned char c = 0;
      for (j = 0; j < 4; j++)
         out->clip[i][j] = m[j] * pos[i][0] + m[4 + j] * pos[i][1]
                         + m[8 + j] * pos[i][2] + m[12 + j];
      out->ndc[i][3] = 1.0f / out->clip[i][3];
      for (j = 0; j < 3; j++) {
         out->ndc[i][j] = out->clip[i][j] / out->clip[i][3];
         if (out->clip[i][j] > out->clip[i][3])
            c |= (unsigned char) (1u << (2 * j));
         if (-out->clip[i][j] > out->clip[i][3])
            c |= (unsigned char) (2u << (2 * j));
      }
      out->codes[i] = c;
      out->ormask |= c;
      out->andmask &= c;
   }
}

/* Mesa's clipper visiting a vertex: |= PLANE then &= ~PLANE when inside -
 * modelled as leaving a bit set that the clip test did not (the "-0 is
 * negative" case of IS_NEGATIVE), which is what the pristine copy undoes */
static void
model_clipper(struct model_vb *vb, unsigned int n)
{
   unsigned int i;
   for (i = 0; i < n; i += 3)
      if (vb->codes[i])
         vb->codes[i] |= 0x40;
}

struct model_stage {
   struct model_vb store;       /* the stage's output arrays */
   unsigned char pristine[MV];  /* the codes as the clip test left them */
   struct tnlr_store reuse;
   unsigned int copy[MV];
};

static void
model_run(struct model_stage *st, const struct tnlr_pending *p,
          const float (*pos)[3], unsigned int n, struct model_vb *seen,
          int *hit)
{
   *hit = 0;
   if (tnlr_hit(p, &st->reuse)) {
      memcpy(st->store.codes, st->pristine, n);     /* tnlr_replay */
      *hit = 1;
   }
   else {
      tnlr_record(p, &st->reuse);                   /* tnlr_note_compute */
      model_compute(pos, n, &p->key, &st->store);
      if (st->reuse.have)
         memcpy(st->pristine, st->store.codes, n);
   }
   *seen = st->store;           /* what the later stages read */
   model_clipper(&st->store, n);
}

TEST(model_reuse_on_hands_every_draw_the_bits_reuse_off_computes)
{
   /* vertices 3, 9 and 12 lie outside (codes 0x02, 0x3d, 0x2a): the model
    * clipper marks them, so a replay that kept the clipper's bits would fail */
   static const float verts[MV][3] = {
      { 0, 0, 0 }, { 1, 0, 0 }, { 0, 1, 0 }, { 100, 0, 0 }, { -9, 2, 1 },
      { 3, -4, 2 }, { 0, 100, 0 }, { 7, 7, 7 }, { -1, -1, -1 },
      { -100, -100, 0 }, { 9, -9, 0 }, { 0, 0, 9 }, { 0, 0, -100 }, { -3, 0, 2 },
      { 4, 4, -4 }, { 0.1f, 0.2f, 0.3f } };
   /* the draws: A = one surface's passes, B = another transform of the same
    * buffer (after a glBufferSubData), X = an UNKEYED draw (immediate mode)
    * with a third transform. B right after X is the trap: had X's compute
    * not dropped the key B, that B would be handed X's outputs. */
   static const char seq[] = "AAABXBAABB";
   struct model_stage on;
   struct model_vb got, want;
   struct tnlr_pending p;
   struct inputs in[3];
   int draw, hits = 0, hit;

   memset(&on, 0, sizeof(on));
   on.reuse.src = on.copy;
   on.reuse.srcsize = MV;
   memset(&p, 0, sizeof(p));
   inputs_default(&in[0]);
   in[0].count = MV;
   in[0].mvp[3] = 1.0f; in[0].mvp[7] = 0.5f; in[0].mvp[11] = 0.25f; in[0].mvp[15] = 4.0f;
   in[1] = in[0];
   in[1].gen = 77;
   in[1].mvp[12] += 1.0f;
   in[2] = in[0];
   in[2].mvp[13] -= 2.0f;

   for (draw = 0; seq[draw]; draw++) {
      const struct inputs *d = &in[seq[draw] == 'A' ? 0 : seq[draw] == 'B' ? 1 : 2];
      build(&p.key, d);
      p.armed = seq[draw] != 'X';
      model_run(&on, &p, verts, MV, &got, &hit);
      hits += hit;
      if (draw == 0) {
         unsigned int i, marked = 0;
         for (i = 0; i < MV; i++)
            marked += (on.store.codes[i] & 0x40) != 0;
         CHECK(marked == 3, "precondition: the model clipper marked the 3 outside vertices");
      }
      model_compute(verts, MV, &p.key, &want);     /* reuse OFF */
      CHECK(memcmp(got.clip, want.clip, sizeof(want.clip)) == 0, "clip coordinates");
      CHECK(memcmp(got.ndc, want.ndc, sizeof(want.ndc)) == 0, "projected coordinates");
      CHECK(memcmp(got.codes, want.codes, MV) == 0, "clip codes (the clipper's bits undone)");
      CHECK(got.ormask == want.ormask && got.andmask == want.andmask, "masks");
   }
   /* hits: the 2nd and 3rd A, the 2nd A after the gap, the 2nd B of the last
    * pair - never the B after X */
   CHECK_EQ_I(hits, 4);
}

MUNIT_MAIN("ICD 0.1.94 transformed-vertex reuse (tnl/t_reuse.h)", {
   RUN(header_under_test);
   RUN(the_switch_is_off_unless_asked);
   RUN(doom3_keys_only_inside_the_emulation_scope);
   RUN(a_draw_is_keyed_only_from_a_buffer_object_nothing_writes_without_a_call);
   RUN(a_data_generation_never_repeats_and_is_never_zero);
   RUN(equal_inputs_make_equal_keys_whatever_was_in_the_memory_before);
   RUN(every_input_of_the_vertex_stage_is_in_the_key);
   RUN(what_the_vertex_stage_does_not_read_is_not_in_the_key);
   RUN(the_key_compares_bits_not_values);
   RUN(a_gathered_list_is_compared_entry_by_entry);
   RUN(the_store_reuses_only_what_it_holds);
   RUN(a_gathered_list_longer_than_the_copy_leaves_the_store_unkeyed);
   RUN(the_recent_key_statistic_is_never_zero_and_tells_draws_apart);
   RUN(a_counter_prints_whole_past_32_bits);
   RUN(model_reuse_on_hands_every_draw_the_bits_reuse_off_computes);
})
