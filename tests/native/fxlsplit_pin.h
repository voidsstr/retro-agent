/* fxlsplit.h - [retro3dfx 0.1.100] RETROGL_LIGHTSPLIT: DOOM 3's per-vertex
 * light term, split where Glide's linear interpolation of it misses.
 *
 * In RETROGL_DOT3=vertex (fxsetup.c fxd3PaletteForDraw) a DOT3 draw's light
 * term - the flat normal's dot with the normalised light vector, max(0, z/|L|)
 * on DOOM 3's normalisation cube (fxd3pal.h fxd3p_norm_term) - is computed at
 * each vertex and put in the iterated alpha, which the chip interpolates
 * linearly across the triangle. GL computes it per pixel from the light vector
 * interpolated first. On a big triangle near a light the two part: under a
 * light above the middle of a wall the corners see it at a grazing angle and
 * the middle head on, so the middle comes out dark (a host model,
 * retro-agent tests/native/test_d3_lightterm_split.c: 0.73 of the reference
 * over the lit area); with the light close to one corner the far side comes
 * out bright (up to 1.40).
 *
 * The fix cuts such triangles at their edge midpoints and gives each new
 * vertex the term of the light vector THERE, up to FXLS_DEPTH times. The
 * decision is made per EDGE from that edge's two vertices alone, so the two
 * triangles that share an edge cut it alike, at the same point, with the same
 * bits: no T-junction, no crack. A cut edge's halves are decided again one
 * level down; an edge that was not cut never is (same inputs).
 *
 * An edge is cut when it is at least FXLS_MIN_LEN2 long (squared pixels) and
 * either its two terms differ by more than FXLS_SPREAD, or the term at its
 * midpoint differs from their mean - what the chip draws there - by more than
 * FXLS_RISE.
 *
 * Every pixel the draw covers is drawn exactly once, by its triangle or by one
 * piece of it - nothing is drawn under the pieces - so the cut is right under
 * any blend. DOOM 3 needs that: its DOT3 pass is GL_DST_ALPHA, GL_ZERO (it
 * multiplies the falloff the pass before it stored in the destination alpha),
 * where a pixel drawn twice would be multiplied twice. The chip rounds a
 * midpoint to its own grid, off the line between the edge's ends, and the
 * pixels between the line and the rounded midpoint change hands. Across a
 * shared edge the triangle there rounds the same midpoint, so they only move
 * from one triangle to the other and are still drawn once. At an outline edge
 * - no triangle across it in the draw, or one that faces the other way, i.e. a
 * silhouette whose other side is culled - they would be drawn twice or missed,
 * so an outline edge is never cut (fxls_start_level). Nor is an edge that
 * more than one triangle of the draw runs the same way (a fin, a doubled
 * face): one side would gain what two lose. Nor an edge of a triangle thinner
 * than FXLS_MIN_ALT, whose rounded pieces could fold over. The draw's
 * triangles are gathered into an edge set (fxls_set) before any of them is
 * decided.
 *
 * Cost (revision 3). Most of a frame's DOT3 triangles have nothing to cut, so
 * the work that proves it is kept small. Only a CANDIDATE edge
 * (fxls_edge_cand: long, and light vectors far enough apart that the edge
 * could be off - a bound, square-root free, that never refuses an edge the
 * full test would cut) is filed in the edge set or asked about, and a
 * triangle with none, or with no long edge at all, goes straight to the
 * draw's own batch: nobody cuts it, and it changes no neighbour's cut. So
 * revision 3 cuts exactly what revision 2 cut. A shared edge's midpoint term
 * is computed once, by whichever of its two triangles is decided first, and
 * kept in the edge set for the other (fxls_set's tm).
 *
 * Everything here is Win32-free and Glide-free (a vertex is 16 words, the
 * GrVertex layout of fxglidew.h with FX_PACKEDCOLOR; fxlsplit.c checks the
 * layout at compile time), so the host test includes this header as it is.
 */
#ifndef FXLSPLIT_H
#define FXLSPLIT_H

#include <math.h>
#include <stddef.h>

#define FXLS_DEPTH    2        /* levels of edge halving */
#define FXLS_MIN_LEN2 64.0f    /* an edge shorter than 8 px stays whole */
#define FXLS_SPREAD   0.25f    /* the two terms along the edge differ by more */
#define FXLS_RISE     0.05f    /* the midpoint's term is off the drawn mean by more */
#define FXLS_MIN_ALT  2.0f     /* a triangle lower than this over its longest edge stays whole */
/* The bounds (revision 3). Along an edge the light vector stays a positive
 * mix of its two ends, so its direction stays on the arc between theirs, and
 * the term - max(0, z) of that direction - moves at most as far as the
 * direction turns. So the midpoint's term lies within theta/2 of the mean of
 * the two ends' terms (theta the angle between the ends' light vectors), and
 * the two terms within theta of each other; the alpha bytes add 1/510 to the
 * mean. An edge whose ends' light vectors part by less than
 * 2 x (FXLS_RISE - 1/510) = 0.09608 rad can pass neither FXLS_SPREAD nor
 * FXLS_RISE. FXLS_CAND_COS2 is cos^2 of a slightly smaller angle (0.09608
 * gives 0.990797), rounded up, so the bound errs towards asking. A light
 * vector of no length (term 0 whatever its direction), or one long enough for
 * the products to overflow, is always asked about: FXLS_L2_MIN, FXLS_L2_MAX. */
#define FXLS_CAND_COS2 0.9908f
#define FXLS_L2_MIN    1e-12f   /* fxls_term's own */
#define FXLS_L2_MAX    1e15f

/* RETROGL_LIGHTSPLIT is read with fxdoom3.h fxdm_offon (opt-in: unset is off) in fxsetup.c */

/* a draw's depth plan (fxls_depth_plan) */
#define FXLS_NO     0   /* drawn whole: the pieces' depth could change the result */
#define FXLS_PLAIN  1   /* split; the pieces under the draw's own depth state */
#define FXLS_RELAX  2   /* split; the pieces LEQUAL FXCF_SPLIT_BIAS nearer, depth writes off */

/* the GL enums the plan and the blend test read (GL/gl.h) */
#define FXLS_GL_EQUAL   0x0202u
#define FXLS_GL_LEQUAL  0x0203u
#define FXLS_GL_ALWAYS  0x0207u

/* why a candidate draw is drawn as 0.1.99 drew it (fxls_refusal); 0 = it is cut */
#define FXLS_WHY_CUT    0
#define FXLS_WHY_WALKS  1   /* its vertices are walked twice (two-sided stencil, colour sum) */
#define FXLS_WHY_DEPTH  2   /* a stencil write, or a depth state the pieces could change */
#define FXLS_WHY_RGB    3   /* it writes colour */
#define FXLS_WHY_ATEST  4   /* the alpha test */
#define FXLS_WHY_ARRAYS 5   /* the light vectors cannot be held (fxlsplit.c: memory, too many vertices) */
#define FXLS_WHY_N      6

/* a GrVertex as 16 words (fxglidew.h, FX_PACKEDCOLOR): x, y, ooz, oow, the
 * packed B G R A colour, the two TMUs' sow/tow/oow, fog, the packed specular,
 * the point size, two words of padding */
#define FXLS_X      0
#define FXLS_Y      1
#define FXLS_OOW    3
#define FXLS_PARGB  4
#define FXLS_PSPEC  12
#define FXLS_WORDS  16
typedef union {
   float f[FXLS_WORDS];
   unsigned char b[FXLS_WORDS * 4];
} fxls_vtx;

/* a vertex of a triangle being cut: its GrVertex, its light vector (the cube
 * unit's s, t, r - unnormalised, as tnl left it) and the term the chip draws
 * at it (the alpha byte / 255) */
typedef struct {
   const fxls_vtx *v;
   float l[3];
   float term;
} fxls_node;

/* the triangles a cut makes: corners 0, 1, 2; 3 = mid(0,1), 4 = mid(1,2),
 * 5 = mid(2,0). Indexed by the mask of cut edges (bit 0 = edge 0-1, bit 1 =
 * edge 1-2, bit 2 = edge 2-0). Every piece keeps the triangle's winding, so
 * culling treats it as the triangle. */
static const unsigned char fxls_pattern[8][4][3] = {
   { {0, 1, 2} },                                        /* 0: none */
   { {0, 3, 2}, {3, 1, 2} },                             /* 1: 0-1 */
   { {0, 1, 4}, {0, 4, 2} },                             /* 2: 1-2 */
   { {3, 1, 4}, {0, 3, 4}, {0, 4, 2} },                  /* 3: 0-1, 1-2 */
   { {0, 1, 5}, {5, 1, 2} },                             /* 4: 2-0 */
   { {0, 3, 5}, {3, 1, 2}, {3, 2, 5} },                  /* 5: 0-1, 2-0 */
   { {5, 4, 2}, {0, 1, 4}, {0, 4, 5} },                  /* 6: 1-2, 2-0 */
   { {0, 3, 5}, {3, 1, 4}, {5, 4, 2}, {3, 4, 5} },       /* 7: all three */
};
static const unsigned char fxls_npieces[8] = { 1, 2, 2, 3, 2, 3, 3, 4 };

/* which edge of the parent each piece edge lies on (0..2), or 3 for an edge
 * inside the parent - a piece edge k joins its corners k and k+1 */
static __inline int
fxls_piece_edge(int a, int b)
{
   /* corner/midpoint slot -> the parent edges it lies on, as a bit set */
   static const unsigned char on[6] = { 5, 3, 6, 1, 2, 4 };
   int common = on[a] & on[b];
   if (common & 1) return 0;
   if (common & 2) return 1;
   if (common & 4) return 2;
   return 3;
}

/* the term the vertex mode draws at light vector (x, y, z): fxd3pal.h
 * fxd3p_norm_term's expression, repeated so this header stands alone (the
 * host test asserts the two agree) */
static __inline float
fxls_term(float x, float y, float z)
{
   float l2 = x * x + y * y + z * z;
   if (z > 0.0f && l2 > FXLS_L2_MIN)
      return z / (float) sqrt((double) l2);
   return 0.0f;
}

/* a term as the alpha byte: fxvbtmp.h fx_pack_ub's rounding */
static __inline unsigned char
fxls_pack(float t)
{
   t = t * 255.0f + 0.5f;
   if (t > 255.0f) t = 255.0f;
   if (t < 0.0f) t = 0.0f;
   return (unsigned char) (int) t;
}

/* the light vector at an edge's screen midpoint: perspective-correct, from
 * each end weighted by its 1/w. Symmetric in a and b bit for bit (IEEE
 * addition commutes), so both triangles of an edge get the same vector. */
static __inline void
fxls_mid_l(const float la[3], float wa, const float lb[3], float wb, float lm[3])
{
   const float s = wa + wb;
   int c;
   if (s > 0.0f) {
      for (c = 0; c < 3; c++)
         lm[c] = (la[c] * wa + lb[c] * wb) / s;
   }
   else {
      for (c = 0; c < 3; c++)
         lm[c] = (la[c] + lb[c]) * 0.5f;
   }
}

/* Whether the edge (a, b) at halving level `level` may be cut at all: a level
 * left and at least FXLS_MIN_LEN2 long. Cheap - no square root - so it runs
 * first; most triangles of a frame fail it on all three edges. */
static __inline int
fxls_edge_long(const fxls_node *a, const fxls_node *b, int level)
{
   float dx, dy;

   if (level >= FXLS_DEPTH)
      return 0;
   dx = b->v->f[FXLS_X] - a->v->f[FXLS_X];
   dy = b->v->f[FXLS_Y] - a->v->f[FXLS_Y];
   return dx * dx + dy * dy >= FXLS_MIN_LEN2;
}

/* Whether the chip's linear term along a long edge is off: its two terms
 * differ by more than FXLS_SPREAD, or tm, the term at its midpoint, is more
 * than FXLS_RISE from their mean. */
static __inline int
fxls_edge_off(const fxls_node *a, const fxls_node *b, float tm)
{
   float s = a->term - b->term, d = tm - 0.5f * (a->term + b->term);

   if (s < 0.0f) s = -s;
   if (d < 0.0f) d = -d;
   return s > FXLS_SPREAD || d > FXLS_RISE;
}

/* the two together: whether the edge (a, b) at `level` is cut, tm the term at
 * its midpoint (fxls_term of fxls_mid_l). Symmetric in a and b. */
static __inline int
fxls_edge_cut(const fxls_node *a, const fxls_node *b, float tm, int level)
{
   return fxls_edge_long(a, b, level) && fxls_edge_off(a, b, tm);
}

/* Whether the long edge (a, b) is a CANDIDATE: one the full test
 * (fxls_edge_off) might cut. Square-root free, and it never says no to an
 * edge fxls_edge_off would cut (FXLS_CAND_COS2): a light vector is of no
 * length or too long, its light vectors meet at a right angle or more, or
 * they part by more than the bound's angle. A spread over FXLS_SPREAD needs
 * no test of its own: each term is its own light vector's (fxd3PaletteForDraw,
 * fxls_interp, a midpoint's fxls_split), and two terms 0.25 apart are two
 * vectors at least 0.246 rad apart. Symmetric in a and b to the bit: each
 * product is the same product (IEEE multiplication commutes), the dot product
 * sums them in the same order, and the squared lengths are multiplied smaller
 * first. Were a compiler to break that (-ffast-math may reassociate), one
 * triangle of an edge could ask and the other not - which leaves the edge
 * whole (fxls_start_level needs both filings) - and only for an edge at the
 * bound's own angle, which the full test never cuts (the bound sits below the
 * cut's angle). */
static __inline int
fxls_edge_cand(const fxls_node *a, const fxls_node *b)
{
   const float *la = a->l, *lb = b->l;
   const float aa = la[0] * la[0] + la[1] * la[1] + la[2] * la[2];
   const float bb = lb[0] * lb[0] + lb[1] * lb[1] + lb[2] * lb[2];
   float d;

   if (!(aa > FXLS_L2_MIN) || !(bb > FXLS_L2_MIN) || !(aa < FXLS_L2_MAX) || !(bb < FXLS_L2_MAX))
      return 1;
   d = la[0] * lb[0] + la[1] * lb[1] + la[2] * lb[2];
   if (!(d > 0.0f))
      return 1;
   return !(d * d >= FXLS_CAND_COS2 * (aa < bb ? aa * bb : bb * aa));
}

/* the term at the midpoint of the edge (a, b): fxls_term of fxls_mid_l, the
 * same bits whichever end is first */
static __inline float
fxls_edge_tm(const fxls_node *a, const fxls_node *b)
{
   float lm[3];

   fxls_mid_l(a->l, a->v->f[FXLS_OOW], b->l, b->v->f[FXLS_OOW], lm);
   return fxls_term(lm[0], lm[1], lm[2]);
}

/* The halving level of a piece's edge from slot sa to slot sb (fxls_pattern):
 * on a parent edge that was cut, one level down from it; on a parent edge that
 * was not, FXLS_DEPTH - it is never cut (its two vertices decided that already,
 * and decide it alike in the triangle across it); inside the parent,
 * `inner`. */
static __inline int
fxls_piece_level(int sa, int sb, int mask, const int lev[3], int inner)
{
   int e = fxls_piece_edge(sa, sb);
   if (e == 3)
      return inner;
   return (mask >> e) & 1 ? lev[e] + 1 : FXLS_DEPTH;
}

/* The vertex at an edge's screen midpoint: every screen-linear word the mean
 * of the two (position, depth, 1/w, each TMU's s/w, t/w, q/w, fog), the
 * colour bytes rounded to the mean, and the alpha the term tm - the light
 * vector there, not the chip's interpolation. Symmetric in a and b. */
static __inline void
fxls_mid_vertex(const fxls_vtx *a, const fxls_vtx *b, float tm, fxls_vtx *m)
{
   int k;

   for (k = 0; k < FXLS_WORDS; k++)
      m->f[k] = (a->f[k] + b->f[k]) * 0.5f;
   for (k = 0; k < 4; k++) {
      m->b[FXLS_PARGB * 4 + k] = (unsigned char)
         ((a->b[FXLS_PARGB * 4 + k] + b->b[FXLS_PARGB * 4 + k] + 1) >> 1);
      m->b[FXLS_PSPEC * 4 + k] = (unsigned char)
         ((a->b[FXLS_PSPEC * 4 + k] + b->b[FXLS_PSPEC * 4 + k] + 1) >> 1);
   }
   m->b[FXLS_PARGB * 4 + 3] = fxls_pack(tm);   /* B, G, R, A: the alpha is byte 3 */
}

/* Whether a candidate draw is cut, by its state: FXLS_WHY_CUT, or the first
 * reason it is not. The blend is not asked: every pixel is drawn once
 * (above). Colour is: a piece drawn relaxed (fxls_depth_plan) can pass where a
 * nearer surface lies within FXCF_SPLIT_BIAS of it. DOOM 3's pass writes the
 * alpha alone, which it uses as scratch - every interaction stores it in its
 * falloff pass and reads it in its diffuse pass, both GL_EQUAL on whole
 * triangles, over the same pixels - so a relaxed piece's write there is never
 * read; in a colour it would show. The alpha test is not wanted: no DOT3 draw
 * of DOOM 3's uses it. */
static __inline int
fxls_refusal(int walks_twice, int plan, int write_rgb, int alpha_test)
{
   if (walks_twice)
      return FXLS_WHY_WALKS;
   if (plan == FXLS_NO)
      return FXLS_WHY_DEPTH;
   if (write_rgb)
      return FXLS_WHY_RGB;
   if (alpha_test)
      return FXLS_WHY_ATEST;
   return FXLS_WHY_CUT;
}

/* A draw's depth plan: whether its triangles may be cut, and how the pieces'
 * depth is drawn. The chip sets up a piece's depth plane from new vertices, so
 * it can miss the depth an earlier pass of the same surface stored (fxcube.h
 * FXCF_SPLIT_BIAS). Under GL_EQUAL, and GL_LEQUAL without depth writes - DOOM
 * 3's interaction passes - a piece is drawn LEQUAL that many steps nearer with
 * depth writes off, as the face binner draws its split pieces (under GL_EQUAL a
 * depth write stores what was there, so leaving it off changes nothing). A
 * draw that writes depth under any other test - the pieces would store their
 * own rounding of it, which a later GL_EQUAL pass of whole triangles can miss -
 * or writes the stencil (a piece could pass where the triangle would not), is
 * drawn whole. */
static __inline int
fxls_depth_plan(int depth_test, int depth_mask, unsigned depth_func, int stencil_writes)
{
   if (stencil_writes)
      return FXLS_NO;
   if (!depth_test)
      return FXLS_PLAIN;
   if (depth_func == FXLS_GL_EQUAL)
      return FXLS_RELAX;
   if (depth_func == FXLS_GL_LEQUAL && !depth_mask)
      return FXLS_RELAX;
   if (depth_func == FXLS_GL_ALWAYS && !depth_mask)
      return FXLS_PLAIN;
   return FXLS_NO;
}

/* The edge set: the candidate edges (long at level 0 and fxls_edge_cand) of
 * the triangles gathered for one cut, each filed as (from, to, facing) with the number of
 * triangles that filed it, 1 or "more". A triangle's edge is shared when the
 * set holds it once, and once the other way round under the same facing - one
 * consistently wound neighbour that faces the same way. Open addressing,
 * slots stamped with the set's generation, so starting a set is one
 * increment. Vertex indices fit 15 bits each (fxlsplit.c refuses a draw with
 * more vertices).
 *
 * Revision 4: a set probes only the first 1 << bits slots, sized to the draw
 * (fxls_set_bits_for). The edges hash to random slots, so a draw of ~22
 * gathered triangles (DOOM 3's average) touched ~45 random lines of the whole
 * 64 KB and every probe missed the cache - on .124 the four probe loads were
 * 1,235 of the light split's 7,014 samples (2026-12-19 profile). Sized to the
 * draw, every small draw uses the same few KB, which stay in the cache. A set
 * holds fxls_set_cap triangles - one per 8 slots, so 3 edges each fill at most
 * 3/8 and a probe always ends - and one that must hold more (a frustum clip
 * made more triangles than the draw had) is grown with everything filed kept
 * (fxls_set_grow): the sets, and so the cuts, are the full range's. */
#define FXLS_SET_BITS     12      /* the largest range */
#define FXLS_SET_BITS_MIN 6       /* the smallest: 8 triangles */
#define FXLS_SET_SIZE  (1u << FXLS_SET_BITS)
#define FXLS_SET_TRIS  512u       /* the triangles of a set at the largest range */
#define FXLS_MAX_VERTS 32768u

#define FXLS_MANY 1u   /* filed more than once */
#define FXLS_HAVE 2u   /* tm holds the edge's midpoint term (fxls_edge_tm) */
typedef struct {
   unsigned int key;
   unsigned int gen;          /* the set's cur when filed; another value: empty */
   float tm;                  /* FXLS_HAVE: the edge's midpoint term */
   unsigned int many;         /* FXLS_MANY, FXLS_HAVE */
} fxls_slot_t;                /* one probe, one cache line */
typedef struct {
   fxls_slot_t slot[FXLS_SET_SIZE];
   unsigned int cur;
   unsigned int bits;         /* the range: the first 1 << bits slots */
} fxls_set;

static __inline unsigned int
fxls_edge_key(unsigned int from, unsigned int to, int facing)
{
   return (from << 16) | (to << 1) | (unsigned int) (facing & 1);
}

static __inline unsigned int
fxls_slot(unsigned int key, unsigned int bits)
{
   return (key * 2654435761u) >> (32 - bits);
}

/* the range for a set of up to tris triangles: 8 slots each, at least
 * FXLS_SET_BITS_MIN and at most FXLS_SET_BITS */
static __inline unsigned int
fxls_set_bits_for(unsigned int tris)
{
   unsigned int b = FXLS_SET_BITS_MIN;
   while (b < FXLS_SET_BITS && (1u << (b - 3)) < tris)
      b++;
   return b;
}

/* the triangles a set holds at its range */
static __inline unsigned int
fxls_set_cap(const fxls_set *s)
{
   return 1u << (s->bits - 3);
}

/* an empty set probing the first 1 << bits slots; a set never started is
 * zeroed, generation 0, which this moves off before anything is filed */
static __inline void
fxls_set_begin(fxls_set *s, unsigned int bits)
{
   if (++s->cur == 0) {
      unsigned int i;
      for (i = 0; i < FXLS_SET_SIZE; i++)
         s->slot[i].gen = 0;
      s->cur = 1;
   }
   s->bits = bits < FXLS_SET_BITS_MIN ? FXLS_SET_BITS_MIN
           : bits > FXLS_SET_BITS ? FXLS_SET_BITS : bits;
}

/* files key `times` times (1, or 2 to mark it "more" at once) */
static __inline void
fxls_set_add(fxls_set *s, unsigned int key, int times)
{
   const unsigned int mask = (1u << s->bits) - 1u;
   unsigned int i = fxls_slot(key, s->bits);
   while (s->slot[i].gen == s->cur) {
      if (s->slot[i].key == key) {
         s->slot[i].many |= FXLS_MANY;
         return;
      }
      i = (i + 1) & mask;
   }
   s->slot[i].gen = s->cur;
   s->slot[i].key = key;
   s->slot[i].many = times > 1 ? FXLS_MANY : 0u;
}

/* the slot holding key, or -1 */
static __inline int
fxls_set_find(const fxls_set *s, unsigned int key)
{
   const unsigned int mask = (1u << s->bits) - 1u;
   unsigned int i = fxls_slot(key, s->bits);
   while (s->slot[i].gen == s->cur) {
      if (s->slot[i].key == key)
         return (int) i;
      i = (i + 1) & mask;
   }
   return -1;
}

/* the set at twice its range with everything filed in it kept - key, count,
 * a held midpoint term - so it answers exactly as before, at the new range.
 * Returns 0 at the largest range (the caller draws the set first). A set at
 * bits b < FXLS_SET_BITS holds at most 3 x 2^(b-3) edges, which keep holds. */
static __inline int
fxls_set_grow(fxls_set *s)
{
   static fxls_slot_t keep[3u * (FXLS_SET_TRIS / 2u)];
   const unsigned int size = 1u << s->bits;
   unsigned int i, n = 0, mask;

   if (s->bits >= FXLS_SET_BITS)
      return 0;
   for (i = 0; i < size; i++)
      if (s->slot[i].gen == s->cur && n < sizeof keep / sizeof keep[0])
         keep[n++] = s->slot[i];
   fxls_set_begin(s, s->bits + 1);
   mask = (1u << s->bits) - 1u;
   for (i = 0; i < n; i++) {
      unsigned int j = fxls_slot(keep[i].key, s->bits);
      while (s->slot[j].gen == s->cur)
         j = (j + 1) & mask;
      s->slot[j] = keep[i];
      s->slot[j].gen = s->cur;
   }
   return 1;
}

/* room for k more triangles in a set holding pend, growing it as needed:
 * the number of grows, or -1 at the largest range with no room (the caller
 * decides and draws the set first, as revision 3 did at FXLS_SET_TRIS) */
static __inline int
fxls_set_room(fxls_set *s, unsigned int pend, unsigned int k)
{
   int grown = 0;
   while (pend + k > fxls_set_cap(s) && fxls_set_grow(s))
      grown++;
   return pend + k <= fxls_set_cap(s) ? grown : -1;
}

/* how often key was filed: 0, 1, or 2 for more than once */
static __inline int
fxls_set_count(const fxls_set *s, unsigned int key)
{
   int i = fxls_set_find(s, key);
   return i < 0 ? 0 : s->slot[i].many & FXLS_MANY ? 2 : 1;
}

/* the way a triangle faces on screen: 1 or 0 by the sign of its area, -1 when
 * it has none (the chip draws nothing; its edges are not filed) */
static __inline int
fxls_facing(const fxls_vtx *a, const fxls_vtx *b, const fxls_vtx *c)
{
   const float ar = (b->f[FXLS_X] - a->f[FXLS_X]) * (c->f[FXLS_Y] - a->f[FXLS_Y])
                  - (c->f[FXLS_X] - a->f[FXLS_X]) * (b->f[FXLS_Y] - a->f[FXLS_Y]);
   return ar > 0.0f ? 1 : ar < 0.0f ? 0 : -1;
}

/* At least FXLS_MIN_ALT high over its longest edge: each cut at most halves
 * a triangle's least height, so after FXLS_DEPTH cuts every piece is still
 * FXLS_MIN_ALT / 4 high - far more than the chip moves a vertex rounding it
 * (1/16 px), so no rounded piece folds over its neighbours. */
static __inline int
fxls_thick(const fxls_vtx *a, const fxls_vtx *b, const fxls_vtx *c)
{
   const float abx = b->f[FXLS_X] - a->f[FXLS_X], aby = b->f[FXLS_Y] - a->f[FXLS_Y];
   const float bcx = c->f[FXLS_X] - b->f[FXLS_X], bcy = c->f[FXLS_Y] - b->f[FXLS_Y];
   const float cax = a->f[FXLS_X] - c->f[FXLS_X], cay = a->f[FXLS_Y] - c->f[FXLS_Y];
   const float ar = abx * (-cay) - (-cax) * aby;        /* twice the area */
   float m = abx * abx + aby * aby, t;

   t = bcx * bcx + bcy * bcy;
   if (t > m) m = t;
   t = cax * cax + cay * cay;
   if (t > m) m = t;
   return ar * ar >= FXLS_MIN_ALT * FXLS_MIN_ALT * m;
}

/* The candidate edges of the triangle a, b, c: bit k for the edge k to k+1
 * when it is long at level 0 and fxls_edge_cand says it might be cut. Only
 * these are filed and asked about; the others are never cut, whatever lies
 * across them - and the triangle across sees the same two vertices, so it
 * finds the same. */
static __inline int
fxls_cands(const fxls_node *a, const fxls_node *b, const fxls_node *c);

/* the long edges of the triangle a, b, c at level 0, bit k for the edge k to
 * k+1 - positions only (a node's v), so the driver asks this before it reads a
 * light vector */
static __inline int
fxls_longs(const fxls_node *a, const fxls_node *b, const fxls_node *c)
{
   return fxls_edge_long(a, b, 0) | fxls_edge_long(b, c, 0) << 1 | fxls_edge_long(c, a, 0) << 2;
}

/* the candidates among the long edges `longs` (fxls_longs) */
static __inline int
fxls_cands_of(const fxls_node *a, const fxls_node *b, const fxls_node *c, int longs)
{
   return ((longs & 1) && fxls_edge_cand(a, b))
        | ((longs & 2) && fxls_edge_cand(b, c)) << 1
        | ((longs & 4) && fxls_edge_cand(c, a)) << 2;
}

static __inline int
fxls_cands(const fxls_node *a, const fxls_node *b, const fxls_node *c)
{
   return fxls_cands_of(a, b, c, fxls_longs(a, b, c));
}

/* Files the candidate edges `cands` (fxls_cands) of the triangle (ia, ib,
 * ic), vertices a, b, c, which faces `facing`. A thin one (fxls_thick) files
 * them as "more than once", so no triangle cuts an edge it shares with one -
 * nor does it cut its own. */
static __inline void
fxls_set_file_cands(fxls_set *s, unsigned int ia, unsigned int ib, unsigned int ic,
                    const fxls_node *a, const fxls_node *b, const fxls_node *c, int facing,
                    int cands)
{
   int times;

   if (facing < 0 || !cands)
      return;
   times = fxls_thick(a->v, b->v, c->v) ? 1 : 2;
   if (cands & 1)
      fxls_set_add(s, fxls_edge_key(ia, ib, facing), times);
   if (cands & 2)
      fxls_set_add(s, fxls_edge_key(ib, ic, facing), times);
   if (cands & 4)
      fxls_set_add(s, fxls_edge_key(ic, ia, facing), times);
}

/* the same, finding the candidates itself */
static __inline void
fxls_set_file(fxls_set *s, unsigned int ia, unsigned int ib, unsigned int ic,
              const fxls_node *a, const fxls_node *b, const fxls_node *c, int facing)
{
   fxls_set_file_cands(s, ia, ib, ic, a, b, c, facing, fxls_cands(a, b, c));
}

/* The level the edge (from, to) of a filed triangle starts at: 0 when it is
 * shared - this triangle alone runs it this way and one triangle the other
 * way, both thick (fxls_set_file), so the one across cuts it alike -
 * FXLS_DEPTH otherwise, never cut, so the pieces cover the pixels the
 * triangle did. The two triangles of an edge ask the same two questions, so
 * they always agree. Two gathered in different sets each find the edge they
 * share missing from their own, and both leave it whole. */
static __inline int
fxls_start_level(const fxls_set *s, unsigned int from, unsigned int to, int facing)
{
   if (facing < 0)
      return FXLS_DEPTH;
   return fxls_set_count(s, fxls_edge_key(from, to, facing)) == 1
       && fxls_set_count(s, fxls_edge_key(to, from, facing)) == 1 ? 0 : FXLS_DEPTH;
}

/* The start levels of a gathered triangle's edges (fxls_split's lev[]): an
 * edge that is not a candidate FXLS_DEPTH (never cut, whatever lies across
 * it), a candidate fxls_start_level's. Returns the mask of its candidates (bit
 * k = edge k to k+1), for the counters. */
static __inline int
fxls_start_levels(const fxls_set *s, unsigned int ia, unsigned int ib, unsigned int ic,
                  const fxls_node *a, const fxls_node *b, const fxls_node *c, int facing,
                  int lev[3])
{
   const int cands = fxls_cands(a, b, c);

   lev[0] = cands & 1 ? fxls_start_level(s, ia, ib, facing) : FXLS_DEPTH;
   lev[1] = cands & 2 ? fxls_start_level(s, ib, ic, facing) : FXLS_DEPTH;
   lev[2] = cands & 4 ? fxls_start_level(s, ic, ia, facing) : FXLS_DEPTH;
   return cands;
}

/* fxls_start_levels for the driver, with the candidates the gather found and
 * each shared edge's midpoint term: tm[k] for an edge that starts at 0. The
 * term is the one kept in the set when the triangle across was decided first
 * (the same bits: fxls_edge_tm is symmetric), else computed now and kept for
 * it. Only the edge's own slot is written. */
static __inline void
fxls_start_levels_tm(fxls_set *s, const unsigned int idx[3], const fxls_node *const n[3],
                     int facing, int cands, int lev[3], float tm[3])
{
   int k;

   for (k = 0; k < 3; k++) {
      const int k1 = k == 2 ? 0 : k + 1;
      int own, across;

      lev[k] = FXLS_DEPTH;
      if (facing < 0 || !((cands >> k) & 1))
         continue;
      own = fxls_set_find(s, fxls_edge_key(idx[k], idx[k1], facing));
      across = fxls_set_find(s, fxls_edge_key(idx[k1], idx[k], facing));
      if (own < 0 || across < 0 || (s->slot[own].many & FXLS_MANY)
          || (s->slot[across].many & FXLS_MANY))
         continue;
      lev[k] = 0;
      if (s->slot[across].many & FXLS_HAVE)
         tm[k] = s->slot[across].tm;
      else {
         tm[k] = fxls_edge_tm(n[k], n[k1]);
         s->slot[own].tm = tm[k];
         s->slot[own].many |= FXLS_HAVE;
      }
   }
}

/* The most one triangle can make: 3 + 4 x 3 midpoint vertices (two children
 * that share an interior edge each make its midpoint - bit-identical copies,
 * fxls_mid_vertex being symmetric), 16 pieces. */
#define FXLS_TRI_MIDS 15
#define FXLS_TRI_PTRS 48

/* Where a cut puts what it makes: the midpoint vertices in pool, three
 * pointers a piece in out (as grDrawVertexArray takes them). The caller leaves
 * room for one triangle (FXLS_TRI_MIDS, FXLS_TRI_PTRS) before each call. */
typedef struct {
   fxls_vtx *pool;
   unsigned int pool_n;
   void **out;
   unsigned int out_n;
} fxls_sink;

/* Cuts the triangle (n0, n1, n2), its edges at halving levels lev[] (0, 0, 0
 * for a triangle as drawn), and puts its pieces in s. top: this is the
 * triangle as drawn, so an uncut one makes no piece (it is drawn as it is).
 * Returns the number of pieces made - 0 at the top when nothing was cut. Each
 * edge is decided from its own two vertices and its level alone
 * (fxls_edge_cut), so the triangle across it decides it alike. */
static int
fxls_split_tm(const fxls_node *n0, const fxls_node *n1, const fxls_node *n2,
              const int lev[3], int top, const float *tm0, fxls_sink *s);

/* revision 2's cut, every term computed where it is needed: the driver cuts
 * with fxls_split_tm since revision 3, and the tests keep this as the model
 * it must match bit for bit (inline: no unused-function warning in the ICD) */
static __inline int
fxls_split(const fxls_node *n0, const fxls_node *n1, const fxls_node *n2,
           const int lev[3], int top, fxls_sink *s)
{
   return fxls_split_tm(n0, n1, n2, lev, top, NULL, s);
}

/* fxls_split, the top level's midpoint terms given (tm0[k] for an edge at
 * level 0, fxls_start_levels_tm), or computed when tm0 is NULL */
static int
fxls_split_tm(const fxls_node *n0, const fxls_node *n1, const fxls_node *n2,
              const int lev[3], int top, const float *tm0, fxls_sink *s)
{
   const fxls_node *slot[6];
   fxls_node mid[3];
   int mask = 0, k, inner = 0, made = 0;

   slot[0] = n0;
   slot[1] = n1;
   slot[2] = n2;
   for (k = 0; k < 3; k++) {
      const fxls_node *a = slot[k], *b = slot[k == 2 ? 0 : k + 1];
      float lm[3], tm;
      fxls_vtx *m;

      if (!fxls_edge_long(a, b, lev[k]))
         continue;
      if (top && tm0) {
         tm = tm0[k];
         if (!fxls_edge_off(a, b, tm))
            continue;
         fxls_mid_l(a->l, a->v->f[FXLS_OOW], b->l, b->v->f[FXLS_OOW], lm);
      }
      else {
         fxls_mid_l(a->l, a->v->f[FXLS_OOW], b->l, b->v->f[FXLS_OOW], lm);
         tm = fxls_term(lm[0], lm[1], lm[2]);
         if (!fxls_edge_off(a, b, tm))
            continue;
      }
      m = s->pool + s->pool_n++;
      fxls_mid_vertex(a->v, b->v, tm, m);
      mid[k].v = m;
      mid[k].l[0] = lm[0];
      mid[k].l[1] = lm[1];
      mid[k].l[2] = lm[2];
      mid[k].term = (float) m->b[FXLS_PARGB * 4 + 3] * (1.0f / 255.0f);
      mask |= 1 << k;
      if (lev[k] + 1 > inner)
         inner = lev[k] + 1;
   }
   if (!mask) {
      if (top)
         return 0;
      s->out[s->out_n++] = (void *) n0->v;
      s->out[s->out_n++] = (void *) n1->v;
      s->out[s->out_n++] = (void *) n2->v;
      return 1;
   }
   slot[3] = &mid[0];
   slot[4] = &mid[1];
   slot[5] = &mid[2];
   for (k = 0; k < fxls_npieces[mask]; k++) {
      const unsigned char *p = fxls_pattern[mask][k];
      int pl[3];
      pl[0] = fxls_piece_level(p[0], p[1], mask, lev, inner);
      pl[1] = fxls_piece_level(p[1], p[2], mask, lev, inner);
      pl[2] = fxls_piece_level(p[2], p[0], mask, lev, inner);
      made += fxls_split_tm(slot[p[0]], slot[p[1]], slot[p[2]], pl, 0, NULL, s);
   }
   return made;
}

#endif /* FXLSPLIT_H */
