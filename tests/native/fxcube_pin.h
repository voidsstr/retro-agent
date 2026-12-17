/* fxcube.h - [retro3dfx 0.1.94] RETROGL_CUBEMAP=face: a cube map drawn on the
 * card as six 2D textures, the decisions only. Pure C: no GL headers, no
 * Glide, no Win32 - the host tests (retro-agent tests/native/
 * test_icd_cubeface.c) compile this file as it is. The driver side is
 * fxcube.c; research: voodoo-cleanroom/docs/research/doom3-v5/r03 (T1),
 * r01 sections 8 and 10.B, r11 section 3.2; the design note is
 * docs/research/doom3-v5/impl-cubeface.md.
 *
 * The VSA-100 has no cube sampler, but a cube FACE is a projective 2D
 * texture (ARB_texture_cube_map table 3.21): on face F, with sc, tc and ma
 * the signed copies of the direction's components the table names,
 *
 *     s = (sc / |ma| + 1) / 2 = s_h / q,   s_h = (sc + |ma|) / 2,  q = |ma|
 *
 * and s_h, t_h and q are LINEAR in the direction r. A TMU interpolates
 * (s_h, t_h, q) / w in screen space and divides per pixel (the per-TMU q,
 * GR_PARAM_Q0/Q1), so it samples a face exactly where GL would - perspective
 * correct, with the mip level from the post-face (s, t) as the ARB spec asks.
 * Only the choice of face moves to the CPU:
 *
 *   - a triangle whose three directions share a face stays inside it (each
 *     face is a convex cone): drawn as it is, with that face's (s_h, t_h, q);
 *   - any other triangle is SPLIT along the face boundaries (the planes
 *     r_i = +-r_j, linear in r and so in the clip-space barycentrics), each
 *     piece drawn with its own face: exact per pixel, the period-correct
 *     seams of a non-seamless cube map, no extra fill.
 *
 * The split works in the triangle's clip-space barycentrics (l0, l1, l2): the
 * direction, the clip coordinates and every other attribute are linear in
 * them, so a piece is a convex polygon of (l, r) vertices and the driver
 * makes its GrVertex from the parent's three. A piece vertex on an ORIGINAL
 * edge is always computed from that edge's two original vertices in a fixed
 * order - an order of the two endpoints' VALUES (fxcf_first), never of their
 * element indices, which differ when two triangles reach one edge through
 * separate copies of its vertices (glDrawArrays and immediate mode, the
 * compaction's gather chunks, two draws) - so every triangle that shares an
 * edge cuts it at bit-identical points: no crack, no double hit under
 * additive blending. Directions are used as (s, t, r); q is ignored,
 * as a cube-mapping GPU does (DOOM 3's reflection texture matrix leaves q =
 * t.r + 1, which may be negative).
 */
#ifndef FXCUBE_H
#define FXCUBE_H

/* the six faces, in GL_TEXTURE_CUBE_MAP_POSITIVE_X + f order */
#define FXCF_NFACES   6
/* a triangle cut by a convex cone's 4 planes has at most 3 + 4 vertices */
#define FXCF_MAXPOLY  10
/* the smallest q (after the draw's scale): a direction of zero length has no
 * face; its texel is whatever this gives, never a division by zero */
#define FXCF_QMIN     1e-6f
/* depth steps a SPLIT piece is drawn nearer under GL_EQUAL and GL_LEQUAL
 * (fxcf_relax). [0.1.97] 256, measured: the chip sets up a thin sliver's z
 * plane in its own fixed point, so across the sliver its depth can miss the
 * whole triangle's by far more than the few steps float rounding alone gives
 * (the replay of the true binner, which rasterises exactly, passes at 16).
 * DOOM 3 demo1 on .124 against the llvmpipe reference (evidence
 * perf_1217/d3ref): at 16 frame 1700's glass shows 1,014 of the reference's
 * 2,506 -X pixels and frame 1400's pane two black wedges; at 64, 2,303 and
 * the wedges filled; at 256, 2,487 and both panes as the reference draws
 * them, and no frame shows a reflection through a nearer surface. 256 steps
 * of the 24-bit Z is 1.5e-5 of its range. */
#define FXCF_SPLIT_BIAS 256

/* the GL enums the decisions read (GL/gl.h, GL/glext.h) */
#define FXCF_GL_NEVER                0x0200u
#define FXCF_GL_LESS                 0x0201u
#define FXCF_GL_EQUAL                0x0202u
#define FXCF_GL_LEQUAL               0x0203u
#define FXCF_GL_GREATER              0x0204u
#define FXCF_GL_NOTEQUAL             0x0205u
#define FXCF_GL_GEQUAL               0x0206u
#define FXCF_GL_ALWAYS               0x0207u
#define FXCF_GL_ZERO                 0x0000u
#define FXCF_GL_ONE                  0x0001u
#define FXCF_GL_SRC_COLOR            0x0300u
#define FXCF_GL_ONE_MINUS_SRC_COLOR  0x0301u
#define FXCF_GL_SRC_ALPHA            0x0302u
#define FXCF_GL_ONE_MINUS_SRC_ALPHA  0x0303u
#define FXCF_GL_DST_ALPHA            0x0304u
#define FXCF_GL_ONE_MINUS_DST_ALPHA  0x0305u
#define FXCF_GL_DST_COLOR            0x0306u
#define FXCF_GL_ONE_MINUS_DST_COLOR  0x0307u
#define FXCF_GL_SRC_ALPHA_SATURATE   0x0308u
#define FXCF_GL_CONSTANT_COLOR       0x8001u
#define FXCF_GL_ONE_MINUS_CONSTANT_COLOR 0x8002u
#define FXCF_GL_CONSTANT_ALPHA       0x8003u
#define FXCF_GL_ONE_MINUS_CONSTANT_ALPHA 0x8004u
#define FXCF_GL_FUNC_ADD             0x8006u
#define FXCF_GL_KEEP                 0x1E00u

/* the face of direction r by its major axis: 0..5 = +X -X +Y -Y +Z -Z, ties
 * to X, then Y; a positive zero is +. The same rule as fxdoom3.h
 * fxcm_select; a zero vector is face 0 (it lies in every face's cone). */
static __inline int
fxcf_face(const float r[3])
{
   float ax = r[0] < 0 ? -r[0] : r[0];
   float ay = r[1] < 0 ? -r[1] : r[1];
   float az = r[2] < 0 ? -r[2] : r[2];

   if (ax >= ay && ax >= az)
      return r[0] >= 0 ? 0 : 1;
   if (ay >= az)
      return r[1] >= 0 ? 2 : 3;
   return r[2] >= 0 ? 4 : 5;
}

/* Face f's cone is { r : g_p(r) >= 0, p = 0..3 }: ma >= |each other
 * component|. g = a rx + b ry + c rz with a, b, c in {-1, 0, 1}. A boundary
 * two faces share is one plane with opposite signs, so the two faces cut an
 * edge at the same t (fxcf_edge_point): -(x - y) == (-x) + y exactly. */
static const signed char fxcf_planes[FXCF_NFACES][4][3] = {
   { {  1, -1,  0 }, {  1,  1,  0 }, {  1,  0, -1 }, {  1,  0,  1 } },  /* +X */
   { { -1, -1,  0 }, { -1,  1,  0 }, { -1,  0, -1 }, { -1,  0,  1 } },  /* -X */
   { { -1,  1,  0 }, {  1,  1,  0 }, {  0,  1, -1 }, {  0,  1,  1 } },  /* +Y */
   { { -1, -1,  0 }, {  1, -1,  0 }, {  0, -1, -1 }, {  0, -1,  1 } },  /* -Y */
   { { -1,  0,  1 }, {  1,  0,  1 }, {  0, -1,  1 }, {  0,  1,  1 } },  /* +Z */
   { { -1,  0, -1 }, {  1,  0, -1 }, {  0, -1, -1 }, {  0,  1, -1 } },  /* -Z */
};

/* g_p of face f at r: only additions and negations of r's components, so
 * the value is exact up to one rounding and a shared plane is the exact
 * negation of its neighbour's */
static __inline float
fxcf_plane(int f, int p, const float r[3])
{
   const signed char *c = fxcf_planes[f][p];
   float g = 0.0f;
   int i;
   for (i = 0; i < 3; i++) {
      if (c[i] > 0)
         g += r[i];
      else if (c[i] < 0)
         g -= r[i];
   }
   return g;
}

/* whether face f can be left out for the triangle (r0, r1, r2): one of its
 * planes has all three directions outside. Conservative: a face it keeps
 * may still clip to nothing. */
static __inline int
fxcf_reject(int f, const float *r0, const float *r1, const float *r2)
{
   int p;
   for (p = 0; p < 4; p++)
      if (fxcf_plane(f, p, r0) < 0.0f && fxcf_plane(f, p, r1) < 0.0f
          && fxcf_plane(f, p, r2) < 0.0f)
         return 1;
   return 0;
}

/* The homogeneous (s_h, t_h, q) of direction r on face f, times k (the draw's
 * scale: 1 / its largest component, so q <= 1 - the per-TMU W stays in the
 * range of an ordinary texture's). s_h / q and t_h / q are table 3.21's
 * (sc / |ma| + 1) / 2 and (tc / |ma| + 1) / 2 in [0, 1]. */
static __inline void
fxcf_coords(int f, const float r[3], float k, float out[3])
{
   float sc, tc, ma, q;

   switch (f) {
   case 0:  sc = -r[2]; tc = -r[1]; ma =  r[0]; break;
   case 1:  sc =  r[2]; tc = -r[1]; ma = -r[0]; break;
   case 2:  sc =  r[0]; tc =  r[2]; ma =  r[1]; break;
   case 3:  sc =  r[0]; tc = -r[2]; ma = -r[1]; break;
   case 4:  sc =  r[0]; tc = -r[1]; ma =  r[2]; break;
   default: sc = -r[0]; tc = -r[1]; ma = -r[2]; break;
   }
   q = ma * k;
   if (!(q >= FXCF_QMIN))
      q = FXCF_QMIN;
   out[0] = (sc * k + q) * 0.5f;
   out[1] = (tc * k + q) * 0.5f;
   out[2] = q;
}

/* the draw's scale: 1 / the largest |component| of its directions (1 for
 * none) - n directions, stride in floats */
static __inline float
fxcf_scale_of(const float *r, int n, int stride)
{
   float m = 0.0f;
   int i, c;
   for (i = 0; i < n; i++, r += stride)
      for (c = 0; c < 3; c++) {
         float a = r[c] < 0 ? -r[c] : r[c];
         if (a > m)
            m = a;
      }
   return m > 0.0f ? 1.0f / m : 1.0f;
}

/* A piece vertex: the parent triangle's clip-space barycentrics, the
 * direction there, and the ORIGINAL edges it lies on (bit e = the edge from
 * slot e to slot (e + 1) % 3): an original vertex lies on two, a point cut
 * from an original edge on one, an interior point on none. */
typedef struct {
   float l[3];
   float r[3];
   unsigned on;
} fxcf_pv;

#define FXCF_ON_SLOT(i) ((1u << (i)) | (1u << (((i) + 2) % 3)))

/* [0.1.94 review] whether original direction ra is the end an edge is cut
 * from, before rb: their bits, component by component, compared as unsigned -
 * a total order on the VALUES (safe for -0, NaN and -ffast-math: no float
 * compare), the same in every triangle and every draw that holds the two
 * vertices. The element indices (ka, kb) only break a full tie, which no cut
 * edge reaches: equal directions give equal plane values, so no crossing.
 * 0.1.94 as integrated ordered by the element index alone - the same edge
 * through separate vertex copies (glDrawArrays / immediate mode: a neighbour
 * lists it the other way round at higher indices; the compaction's gather
 * renumbers each chunk; two draws) was cut from opposite ends, t against
 * 1 - t, which almost never gives the same bits: a crack or a double hit
 * along the seam. */
static __inline int
fxcf_first(const float *ra, const float *rb, unsigned ka, unsigned kb)
{
   int c;
   for (c = 0; c < 3; c++) {
      union { float f; unsigned u; } x, y;
      x.f = ra[c];
      y.f = rb[c];
      if (x.u != y.u)
         return x.u < y.u;
   }
   return ka <= kb;
}

/* the point where original edge e (slots e and (e + 1) % 3) crosses face f's
 * plane p, computed from the edge's two ORIGINAL vertices in a fixed order of
 * their values (fxcf_first; rank, a key unique to each original vertex - the
 * element index - breaks a tie only), so every triangle sharing that edge -
 * whichever way round it lists it, at whichever indices, whichever of the two
 * faces across the plane it is cutting for - gets the same bits */
static __inline void
fxcf_edge_point(int f, int p, int e, const float *const rr[3],
                const unsigned rank[3], fxcf_pv *out)
{
   int a = e, b = (e + 1) % 3;
   int lo = fxcf_first(rr[a], rr[b], rank[a], rank[b]) ? a : b;
   int hi = lo == a ? b : a;
   float glo = fxcf_plane(f, p, rr[lo]);
   float ghi = fxcf_plane(f, p, rr[hi]);
   float t = glo != ghi ? glo / (glo - ghi) : 0.0f;
   int c;

   /* a crossing found between two rounded points of the edge may lie a hair
    * past an end of it: the point stays on the edge */
   if (!(t >= 0.0f))
      t = 0.0f;
   if (t > 1.0f)
      t = 1.0f;
   out->l[0] = out->l[1] = out->l[2] = 0.0f;
   out->l[lo] = 1.0f - t;
   out->l[hi] = t;
   for (c = 0; c < 3; c++)
      out->r[c] = rr[lo][c] + t * (rr[hi][c] - rr[lo][c]);
   out->on = 1u << e;
}

/* the index of the one original edge a set holds, or -1 */
static __inline int
fxcf_one_edge(unsigned on)
{
   if (on == 1u) return 0;
   if (on == 2u) return 1;
   if (on == 4u) return 2;
   return -1;
}

/* The piece of the triangle (r0, r1, r2) - directions at its three vertices,
 * rank[] their element indices (a tie-break only, fxcf_first) - that face f's
 * cone holds: Sutherland-Hodgman
 * against the face's 4 planes in direction space. out[] receives the polygon
 * (at most FXCF_MAXPOLY vertices, the parent's winding); returns its vertex
 * count, 0 when it has no area. A cut between two points of one original edge
 * is made from that edge (fxcf_edge_point); any other cut is interpolated. */
static __inline int
fxcf_clip(int f, const float *r0, const float *r1, const float *r2,
          const unsigned rank[3], fxcf_pv out[FXCF_MAXPOLY])
{
   fxcf_pv buf[2][FXCF_MAXPOLY + 1];
   const float *rr[3];
   fxcf_pv *in = buf[0], *o = buf[1], *tmp;
   int n = 3, p, i, c;

   rr[0] = r0; rr[1] = r1; rr[2] = r2;
   for (i = 0; i < 3; i++) {
      in[i].l[0] = in[i].l[1] = in[i].l[2] = 0.0f;
      in[i].l[i] = 1.0f;
      for (c = 0; c < 3; c++)
         in[i].r[c] = rr[i][c];
      in[i].on = FXCF_ON_SLOT(i);
   }
   for (p = 0; p < 4; p++) {
      int m = 0;
      fxcf_pv *prev = &in[n - 1];
      float gprev = fxcf_plane(f, p, prev->r);
      for (i = 0; i < n; i++) {
         fxcf_pv *cur = &in[i];
         float gcur = fxcf_plane(f, p, cur->r);
         int pin = gprev >= 0.0f, cin = gcur >= 0.0f;
         if (pin != cin) {
            int e = fxcf_one_edge(prev->on & cur->on);
            if (m >= FXCF_MAXPOLY)
               return 0;
            if (e >= 0)
               fxcf_edge_point(f, p, e, rr, rank, &o[m]);
            else {
               float t = gprev / (gprev - gcur);
               for (c = 0; c < 3; c++) {
                  o[m].l[c] = prev->l[c] + t * (cur->l[c] - prev->l[c]);
                  o[m].r[c] = prev->r[c] + t * (cur->r[c] - prev->r[c]);
               }
               o[m].on = 0;
            }
            m++;
         }
         if (cin) {
            if (m >= FXCF_MAXPOLY)
               return 0;
            o[m++] = *cur;
         }
         prev = cur;
         gprev = gcur;
      }
      if (m < 3)
         return 0;
      tmp = in; in = o; o = tmp;
      n = m;
   }
   for (i = 0; i < n; i++)
      out[i] = in[i];
   return n;
}

/* RETROGL_CUBEMAP=face: which texture unit a draw's cube is on, or -1 when
 * the draw is not one the binner can do. Each unit is described as 0 off,
 * 1 a 1D/2D texture, 2 a cube map, 3 anything else (3D, rectangle); dot3 = the
 * unit combines with DOT3 (the DOOM 3 bump pattern is decided before this).
 * Exactly one cube, the other unit off or 1D/2D, no DOT3 anywhere; two_tmus =
 * 0 refuses two enabled units (the board has one TMU). */
#define FXCF_U_OFF   0
#define FXCF_U_PLAIN 1
#define FXCF_U_CUBE  2
#define FXCF_U_OTHER 3
static __inline int
fxcf_cube_unit(int u0, int u1, int dot3_0, int dot3_1, int two_tmus)
{
   int unit;
   if (dot3_0 || dot3_1)
      return -1;
   if (u0 == FXCF_U_CUBE && (u1 == FXCF_U_OFF || u1 == FXCF_U_PLAIN))
      unit = 0;
   else if (u1 == FXCF_U_CUBE && (u0 == FXCF_U_OFF || u0 == FXCF_U_PLAIN))
      unit = 1;
   else
      return -1;
   if (!two_tmus && u0 != FXCF_U_OFF && u1 != FXCF_U_OFF)
      return -1;
   return unit;
}

/* Where a face draw's cube coordinates go in a GrVertex, from the units the
 * vertex emit carries (`units`: fxdoom3.h fxd3_emit_units - the one function
 * fxvb.c fxChooseVertexState takes them from; a face draw is neither DOT3
 * state, so every enabled unit). fxChooseVertexState feeds TMU0 (tmuvtx slot
 * 0) from unit 1 whenever unit 1 is carried - the Voodoo's TMU1 is upstream
 * of TMU0, so GL's first stage, unit 0, sits on TMU1 (slot 1) - and from unit
 * 0 otherwise. The binner writes its (s_h, t_h, q) into that slot; fxcf_single
 * = the cube's unit is the only one carried, and then both slots carry it
 * (the face texture may land on either TMU). -1 = the emit does not carry
 * `unit` at all: no slot to write. */
static __inline int
fxcf_slot(unsigned int units, int unit)
{
   if (unit < 0 || unit > 1 || !(units & (1u << unit)))
      return -1;
   if (units & 0x2u)
      return unit == 1 ? 0 : 1;
   return 0;
}

static __inline int
fxcf_single(unsigned int units, int unit)
{
   return unit >= 0 && unit <= 1 && (units & 0x3u) == (1u << unit);
}

/* Whether a face draw can show a cube whose faces are `paletted` (base format
 * GL_COLOR_INDEX, GL_EXT_paletted_texture). Its hidden faces carry the
 * indices, through the ordinary 2D path, but not the palette: glColorTableEXT
 * on the cube target reaches the cube's own object only (fxddtex.c
 * fxDDTexPalette), so with the shared palette off each face would be looked
 * up in its own, empty table and drawn black. With GL_SHARED_TEXTURE_PALETTE_EXT
 * on, the faces read the table every paletted 2D texture reads - the cube's
 * own sampling too. Otherwise the draw is dropped and counted, as under skip. */
static __inline int
fxcf_palette_ok(int paletted, int shared_palette)
{
   return !paletted || shared_palette;
}

/* whether a blend factor reads the destination */
static __inline int
fxcf_factor_reads_dst(unsigned f)
{
   return f == FXCF_GL_DST_COLOR || f == FXCF_GL_ONE_MINUS_DST_COLOR
       || f == FXCF_GL_DST_ALPHA || f == FXCF_GL_ONE_MINUS_DST_ALPHA
       || f == FXCF_GL_SRC_ALPHA_SATURATE;
}

/* whether a factor is in [0, 1] without reading the destination */
static __inline int
fxcf_factor_unit_src(unsigned f)
{
   return f == FXCF_GL_ZERO || f == FXCF_GL_ONE
       || f == FXCF_GL_SRC_COLOR || f == FXCF_GL_ONE_MINUS_SRC_COLOR
       || f == FXCF_GL_SRC_ALPHA || f == FXCF_GL_ONE_MINUS_SRC_ALPHA
       || f == FXCF_GL_CONSTANT_COLOR || f == FXCF_GL_ONE_MINUS_CONSTANT_COLOR
       || f == FXCF_GL_CONSTANT_ALPHA || f == FXCF_GL_ONE_MINUS_CONSTANT_ALPHA;
}

/* One channel group's blend gives the same result whatever order two
 * fragments arrive in: dst + S(src) (dst factor ONE, saturating adds
 * commute), dst x D(src) or src x dst (a product of factors in [0, 1] -
 * nothing to saturate), or dst + src x dst_alpha when the alpha does not
 * change during the draw (dst_alpha_const: DOOM 3's `blend gl_dst_alpha,
 * gl_one` with alpha writes off). For the ALPHA group DST_COLOR reads the
 * destination alpha, so DST_COLOR/DST_ALPHA x src with ZERO is a product. */
static __inline int
fxcf_blend_commutes(unsigned sf, unsigned df, int dst_alpha_const)
{
   if (df == FXCF_GL_ONE && fxcf_factor_unit_src(sf))
      return 1;
   if (df == FXCF_GL_ONE && dst_alpha_const && sf == FXCF_GL_DST_ALPHA)
      return 1;
   if (sf == FXCF_GL_ZERO && fxcf_factor_unit_src(df))
      return 1;
   if ((sf == FXCF_GL_DST_COLOR || sf == FXCF_GL_DST_ALPHA) && df == FXCF_GL_ZERO)
      return 1;
   return 0;
}

/* Whether a draw's triangles may be drawn face by face (binned: at most six
 * texture switches) instead of in submission order: true when two fragments
 * of the draw landing on one pixel give the same result in either order.
 * The stencil must not be written (stencil_writes: a test with an op other
 * than KEEP); the depth either does not change (no test, no writes, or
 * EQUAL/NEVER) or decides alone (no blend, an ordering function - the
 * nearest fragment wins whatever the order, exact ties aside); and each
 * written channel group blends commutatively (fxcf_blend_commutes). Anything
 * else is drawn in submission order, switching faces as it goes. */
static __inline int
fxcf_order_free(int blend, unsigned eq_rgb, unsigned eq_a,
                unsigned src_rgb, unsigned dst_rgb, unsigned src_a, unsigned dst_a,
                int write_rgb, int write_a, int depth_test, int depth_mask,
                unsigned depth_func, int stencil_writes)
{
   int dchg = depth_test && depth_mask && depth_func != FXCF_GL_NEVER
           && depth_func != FXCF_GL_EQUAL;
   int dorder = depth_func == FXCF_GL_LESS || depth_func == FXCF_GL_LEQUAL
             || depth_func == FXCF_GL_GREATER || depth_func == FXCF_GL_GEQUAL;
   int aconst;

   if (stencil_writes)
      return 0;
   if (!write_rgb && !write_a)
      return !dchg || dorder;
   if (!blend)
      return dchg && dorder;
   if (dchg)
      return 0;
   if (eq_rgb != FXCF_GL_FUNC_ADD || eq_a != FXCF_GL_FUNC_ADD)
      return 0;
   aconst = !write_a || (src_a == FXCF_GL_ZERO && dst_a == FXCF_GL_ONE);
   if (write_rgb && !fxcf_blend_commutes(src_rgb, dst_rgb, aconst))
      return 0;
   if (write_a && !fxcf_blend_commutes(src_a, dst_a, 0))
      return 0;
   return 1;
}

/* A split piece's depth is set up by the chip from new vertices, so it may
 * miss the depth an earlier pass of the SAME surface stored (a thin sliver by
 * more than a hundred steps - FXCF_SPLIT_BIAS) -
 * the invariance multipass rests on - and leave holes wherever it comes out
 * behind: under GL_EQUAL (DOOM 3 draws its skies EQUAL against the depth
 * pass) and, [0.1.96], under GL_LEQUAL (DOOM 3's post-process glass draws its
 * reflection LEQUAL right after its "makealpha" stage wrote the same depth:
 * the frame-1700 window of demo1 lost the reflection of its split triangles
 * on .124, every unsplit one drawn). Such a piece is drawn LEQUAL with
 * FXCF_SPLIT_BIAS steps toward the viewer, with depth writes off - the bias
 * would be written. Writes off is GL's own result when the draw writes
 * nothing and under GL_EQUAL (a write stores the value already there); a
 * GL_LEQUAL draw that writes depth first draws each split triangle WHOLE,
 * depth only (fxcf_prime), so the depth GL writes is written exactly, by the
 * original vertices. Where that pass cannot stand in for the draw's own
 * writes - an alpha test decides which fragments write, its stencil writes
 * would be made twice - the pieces keep the exact test, as 0.1.94/0.1.95 drew
 * them.
 * Unsplit triangles always keep the exact test: their vertices and order are
 * the earlier pass's own. GL_LESS is never relaxed: a pass of the same
 * surface fails it in GL too. */
static __inline int
fxcf_prime(int depth_test, int depth_mask, unsigned depth_func, int alpha_test,
           int stencil_writes)
{
   return depth_test && depth_mask && depth_func == FXCF_GL_LEQUAL && !alpha_test
       && !stencil_writes;
}

static __inline int
fxcf_relax(int depth_test, int depth_mask, unsigned depth_func, int alpha_test,
           int stencil_writes)
{
   if (!depth_test || (depth_func != FXCF_GL_EQUAL && depth_func != FXCF_GL_LEQUAL))
      return 0;
   if (!depth_mask || depth_func == FXCF_GL_EQUAL)
      return 1;
   return fxcf_prime(depth_test, depth_mask, depth_func, alpha_test, stencil_writes);
}

#endif /* FXCUBE_H */
