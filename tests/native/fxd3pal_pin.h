/* fxd3pal.h - [retro3dfx 0.1.94] the DOT3 palette of 0.1.93 (fxdoom3.h holds
 * what the palette is and why) built and sent cheaply. Pure C: no GL headers,
 * no Glide, no Win32 - the host tests (retro-agent
 * tests/native/test_icd_d3palspeed.c) compile this file as it is.
 *
 * Why. On .124 DOOM 3's bump pass with the palette (image_useNormalCompression
 * 1) ran 7 % below the per-vertex-only path (640x480: 11.3 against 12.1 fps),
 * and nearly every DOT3 draw downloads its own palette (790,099 downloads in
 * 794,785 draws: the light texel changes from draw to draw, ~370 a frame).
 * 0.1.93 rebuilt each palette from the source table's bytes: fxd3_dot8 per
 * entry (the compiler turns its /255 into a multiply) and, in the vertex mode,
 * a hardware DIVISION by 2z per entry (divl, ~40 cycles on the Athlon XP) -
 * about 60 cycles an entry, 15,000 a palette, ~3 % of the frame.
 *
 *   RETROGL_DOT3PAL   how a DOT3 palette is built and sent:
 *     unset / "fast" / "1" / "on" = the default:
 *       1. each SOURCE palette's normals are decoded once (2c - 255 per
 *          channel), in a 4-entry cache keyed by the table's address and a
 *          generation counter (fxd3p_gen) that every palette change, texture
 *          deletion and context teardown bumps (fxddtex.c, fxapi.c);
 *       2. an entry is three integer multiplies, x / 255 by the identity
 *          (x + 1 + (x >> 8)) >> 8 and the ratio's division by ONE reciprocal
 *          per palette - BIT-EXACT to 0.1.93's builders: the test proves each
 *          identity over every value it can be given, and the builders equal
 *          for every DOOM 3 normal against every light texel;
 *       3. a draw whose light vectors disagree has the FLAT palette (every
 *          entry 1.0, fxd3_build_palette_ratio) whatever its light texel or
 *          source table: its key carries neither, so a run of such draws (a
 *          skinned model, each vertex in its own tangent frame) shares one
 *          download where 0.1.93 sent one per draw;
 *       4. a palette the table already holds at the precision the card keeps
 *          (Glide's 6666 download takes the top six bits of each channel,
 *          gtexdl.c _grTexDownloadPaletteExt) is not sent again.
 *       The card samples the same table 0.1.93 sent, entry for entry; a
 *       per-texture palette changed in place now reaches the DOT3 palette
 *       (0.1.93 kept the old one while the key matched).
 *     "0" / "off" / "ref" = 0.1.93's builders and its download policy (a
 *       download whenever the light texel changes, the flat palette too) -
 *       for an A/B in one boot. Only the stale-table fix is shared with
 *       "fast": a source table changed in place or freed since the table's
 *       palette was built is never taken for it (the generation is compared
 *       in both; 0.1.93 compared the table's address and the key alone).
 *     "nodl" = MEASUREMENT ONLY: as "fast", but a palette is sent only when
 *       none is in the table, so every later draw keeps a stale one and the
 *       bump shading is WRONG. "fast" against "nodl" in one boot is what the
 *       remaining downloads cost (CPU, bus and card).
 *   Each word matches in either case with blanks around it ignored; an empty
 *   value is unset; any other value means the default and C:\retrogl.log says
 *   so. Read once with the other switches (fxsetup.c fxDoom3ReadSwitches).
 *
 * The rest of a DOT3 draw's CPU work, in every RETROGL_DOT3PAL mode (exact,
 * so no switch: the same values reach the card):
 *   - the per-vertex term (RETROGL_DOT3=vertex, fxd3p_vertex_terms): 0.1.93's
 *     expression unchanged (-ffast-math compiles its v[2] / sqrt(|v|^2) to
 *     rsqrtss and one Newton step), but the loop no longer re-tests the array
 *     size and the cube kind at every vertex, no longer spills the vector to
 *     the stack (its address went to the cube sampler on the third kind), and
 *     writes the alpha alone - the scratch holds 1.0 in R, G and B from its
 *     allocation (fxd3p_col_grow) - where 0.1.93 wrote four floats a vertex:
 *     about 45 instructions a vertex down to about 20 (mingw gcc 13 -O2);
 *   - a constant light vector (a stride-0 array: fxdoom3.h fxd3_mean_dir) has
 *     its term computed once for the draw;
 *   - the scratch grows into a new block before the old one is freed: a
 *     failed allocation keeps the old block (0.1.93's _mesa_realloc freed it
 *     and kept the pointer - the 0.1.93 audit).
 */
#ifndef FXD3PAL_H
#define FXD3PAL_H

#ifndef FXDOOM3_H
#include "fxdoom3.h"      /* fxdm_word, fxdm_unset */
#endif

#define FXD3P_REF   0
#define FXD3P_FAST  1
#define FXD3P_NODL  2

/* the DOT3 key (fxsetup.c): the light texel R<<16 | G<<8 | B, and in the
 * vertex mode whether the draw's light vectors agreed (= FXD3_KEY_COHERENT) */
#define FXD3P_KEY_RGB      0x00ffffffu
#define FXD3P_KEY_VALID    0x01000000u   /* = fxdrv.h FXD3_KEY_VALID: the table holds a key */
#define FXD3P_KEY_COHERENT 0x02000000u   /* = fxsetup.c FXD3_KEY_COHERENT */

/* Glide's 6666 palette download keeps these bits of each 0xAARRGGBB entry */
#define FXD3P_6666_MASK    0xFCFCFCFCu

/* fxd3p_prepare's answers */
#define FXD3P_KEEP 0   /* the table holds this palette: nothing built */
#define FXD3P_SAME 1   /* built; the table holds it at 6666 precision (or nodl): not sent */
#define FXD3P_SEND 2   /* built into out[]: download it */

/* RETROGL_DOT3PAL -> FXD3P_*; default FXD3P_FAST */
static __inline int
fxd3p_mode(const char *e, int *known)
{
   int mode = FXD3P_FAST, k = 1;

   if (fxdm_unset(e) || fxdm_word(e, "fast") || fxdm_word(e, "1") || fxdm_word(e, "on"))
      mode = FXD3P_FAST;
   else if (fxdm_word(e, "0") || fxdm_word(e, "off") || fxdm_word(e, "ref"))
      mode = FXD3P_REF;
   else if (fxdm_word(e, "nodl"))
      mode = FXD3P_NODL;
   else
      k = 0;
   if (known)
      *known = k;
   return mode;
}

static __inline const char *
fxd3p_mode_name(int mode)
{
   return mode == FXD3P_REF ? "0" : mode == FXD3P_NODL ? "nodl" : "fast";
}

/* floor(x / 255) for 0 <= x <= 65534 (65535 is the first x it misses) */
static __inline unsigned int
fxd3p_div255(unsigned int x)
{
   return (x + 1u + (x >> 8)) >> 8;
}

/* a palette's normals decoded: 2c - 255 per channel, as fxd3_dot8 reads them */
static __inline void
fxd3p_decode(const unsigned int src[256], int out[256][4])
{
   int i;
   for (i = 0; i < 256; i++) {
      unsigned int c = src[i];
      out[i][0] = 2 * (int) ((c >> 16) & 0xff) - 255;
      out[i][1] = 2 * (int) ((c >> 8) & 0xff) - 255;
      out[i][2] = 2 * (int) (c & 0xff) - 255;
      out[i][3] = 0;
   }
}

/* fxd3_dot8 of a decoded normal n with a decoded light (lx, ly, lz): the same
 * sum s, clamped to [0, 65025] (s <= 0 -> (0 + 127) / 255 = 0, s >= 65025 ->
 * 65152 / 255 = 255, as fxd3_dot8's early returns), rounded by the identity:
 * s + 127 <= 65152 is inside its range. */
static __inline unsigned int
fxd3p_dot(const int *n, int lx, int ly, int lz)
{
   int s = n[0] * lx + n[1] * ly + n[2] * lz;
   if (s < 0)
      s = 0;
   if (s > 65025)
      s = 65025;
   return fxd3p_div255((unsigned int) s + 127u);
}

/* ceil(2^32 / d) for 2 <= d < 2^32: the reciprocal of the ratio's 2z */
static __inline unsigned int
fxd3p_recip(unsigned int d)
{
   return 0xFFFFFFFFu / d + 1u;
}

/* fxd3_build_palette_ratio's entry, min(255, (n x 255 + z) / (2z)), with
 * m = fxd3p_recip(2z): exact for n <= 255 and 32 <= z <= 255 because the
 * numerator N <= 65280 and the reciprocal's excess e = m x 2z - 2^32 < 2z
 * <= 510 keep N x e below 2^32 (floor(N x m / 2^32) = floor(N / 2z)) */
static __inline unsigned int
fxd3p_ratio(unsigned int n, unsigned int z, unsigned int m)
{
   unsigned int v = (unsigned int) (((unsigned long long) (n * 255u + z) * m) >> 32);
   return v > 255u ? 255u : v;
}

/* the flat normal's term (fxd3_dot8(128, 128, 255, l)) floored at 32, as
 * fxd3_build_palette_ratio computes z */
static __inline unsigned int
fxd3p_flat_z(int lx, int ly, int lz)
{
   static const int flat[4] = { 1, 1, 255, 0 };   /* (128, 128, 255) decoded */
   unsigned int z = fxd3p_dot(flat, lx, ly, lz);
   return z < 32u ? 32u : z;
}

/* fxd3_build_palette from decoded normals: d in A, R, G and B */
static __inline void
fxd3p_build(const int n[256][4], unsigned int lr, unsigned int lg, unsigned int lb,
            unsigned int dst[256])
{
   int lx = 2 * (int) lr - 255, ly = 2 * (int) lg - 255, lz = 2 * (int) lb - 255;
   int i;
   for (i = 0; i < 256; i++)
      dst[i] = fxd3p_dot(n[i], lx, ly, lz) * 0x01010101u;
}

/* fxd3_build_palette_ratio from decoded normals; n is not read when !coherent
 * (the flat palette: may be NULL) */
static __inline void
fxd3p_build_ratio(const int n[256][4], unsigned int lr, unsigned int lg, unsigned int lb,
                  int coherent, unsigned int dst[256])
{
   int lx = 2 * (int) lr - 255, ly = 2 * (int) lg - 255, lz = 2 * (int) lb - 255;
   unsigned int z, m;
   int i;
   if (!coherent) {
      for (i = 0; i < 256; i++)
         dst[i] = 0x80808080u;
      return;
   }
   z = fxd3p_flat_z(lx, ly, lz);
   m = fxd3p_recip(2u * z);
   for (i = 0; i < 256; i++)
      dst[i] = fxd3p_ratio(fxd3p_dot(n[i], lx, ly, lz), z, m) * 0x01010101u;
}

/* whether a key is the FLAT palette's: the vertex mode, light vectors that
 * disagreed - every entry 1.0 whatever the light texel and the source table */
static __inline int
fxd3p_flat(unsigned int key, int vertex_mode)
{
   return vertex_mode && !(key & FXD3P_KEY_COHERENT);
}

/* a key as the cache of the table compares it: a flat palette's without its
 * light texel, so two flat draws share it */
static __inline unsigned int
fxd3p_canon(unsigned int key, int vertex_mode)
{
   return fxd3p_flat(key, vertex_mode) ? (key & ~(FXD3P_KEY_RGB | FXD3P_KEY_COHERENT)) : key;
}

/* whether the table already holds the palette of (key, source table src at
 * generation gen) - nothing to build: the same key, and unless the palette is
 * flat (it reads neither) the same source table at the same generation.
 * hwkey/key compare whole (the caller's valid bit included). */
static __inline int
fxd3p_keep(int inhw, unsigned int hwkey, const void *hwsrc, unsigned long hwgen,
           unsigned int key, const void *src, unsigned long gen, int flat)
{
   if (!inhw || hwkey != key)
      return 0;
   return flat || (hwsrc == src && hwgen == gen);
}

/* 1 when the card holds the same table after a and after b (6666 download) */
static __inline int
fxd3p_same6666(const unsigned int a[256], const unsigned int b[256])
{
   int i;
   for (i = 0; i < 256; i++)
      if ((a[i] ^ b[i]) & FXD3P_6666_MASK)
         return 0;
   return 1;
}

/* The decoded-normal cache: FXD3P_CACHE source tables, keyed by address and
 * generation, replaced round robin. DOOM 3 reads every normal map through ONE
 * shared palette (glColorTableEXT(GL_SHARED_TEXTURE_PALETTE_EXT) at init), so
 * it decodes once a process. */
#define FXD3P_CACHE 4
typedef struct {
   const void *src[FXD3P_CACHE];
   unsigned long gen[FXD3P_CACHE];
   int n[FXD3P_CACHE][256][4];
   int next;
} fxd3p_cache_t;

/* the decoded normals of source table src at generation gen; *decoded = 1
 * when it was not cached (decoded now into the next slot) */
static __inline const int (*
fxd3p_normals(fxd3p_cache_t *c, const unsigned int *src, unsigned long gen, int *decoded))[4]
{
   int i;
   for (i = 0; i < FXD3P_CACHE; i++)
      if (c->src[i] == (const void *) src && c->gen[i] == gen) {
         *decoded = 0;
         return (const int (*)[4]) c->n[i];
      }
   i = c->next;
   c->next = (c->next + 1) % FXD3P_CACHE;
   fxd3p_decode(src, c->n[i]);
   c->src[i] = (const void *) src;
   c->gen[i] = gen;
   *decoded = 1;
   return (const int (*)[4]) c->n[i];
}

/* One DOT3 palette, "fast" / "nodl": what the table needs for key (the light
 * texel | FXD3P_KEY_COHERENT, made canonical here; vertex_mode = RETROGL_DOT3=
 * vertex's ratio palette, else the plain one) from source table srcpal at
 * generation gen, given what the table holds: inhw, hwkey (as stored, with
 * FXD3P_KEY_VALID), hwsrc, hwgen, and hw = the entries last SENT. Returns
 * FXD3P_KEEP (nothing built), FXD3P_SAME (built into out, not to be sent: the
 * table holds it at 6666 precision - or, "nodl", holds any DOT3 palette) or
 * FXD3P_SEND (built into out: send it). After SAME or SEND the caller stores
 * fxd3p_canon(key) | FXD3P_KEY_VALID, srcpal and gen as what the table holds,
 * and after SEND out[] as hw. *decoded = 1 when srcpal was decoded now. */
static __inline int
fxd3p_prepare(int mode, int vertex_mode, unsigned int key,
              const unsigned int *srcpal, unsigned long gen,
              int inhw, unsigned int hwkey, const void *hwsrc, unsigned long hwgen,
              const unsigned int hw[256], fxd3p_cache_t *c, unsigned int out[256],
              int *decoded)
{
   int flat = fxd3p_flat(key, vertex_mode);
   unsigned int lr = (key >> 16) & 0xff, lg = (key >> 8) & 0xff, lb = key & 0xff;

   *decoded = 0;
   key = fxd3p_canon(key, vertex_mode);
   if (fxd3p_keep(inhw, hwkey, hwsrc, hwgen, key | FXD3P_KEY_VALID,
                  (const void *) srcpal, gen, flat))
      return FXD3P_KEEP;
   if (flat)
      fxd3p_build_ratio(0, lr, lg, lb, 0, out);
   else {
      const int (*n)[4] = fxd3p_normals(c, srcpal, gen, decoded);
      if (vertex_mode)
         fxd3p_build_ratio(n, lr, lg, lb, 1, out);
      else
         fxd3p_build(n, lr, lg, lb, out);
   }
   if (inhw && (mode == FXD3P_NODL || fxd3p_same6666(out, hw)))
      return FXD3P_SAME;
   return FXD3P_SEND;
}

/* ---- the rest of a DOT3 draw: the per-vertex term and its scratch ------- */

/* RETROGL_DOT3=vertex's per-vertex term on DOOM 3's normalisation cube
 * (fxsetup.c FXCM_KIND_NORM: 128 + 127 x normalize(dir) per texel) at light
 * vector (x, y, z): the flat normal's DOT3 with it, max(0, z / |v|) - 0.1.93's
 * expression as it was. */
static __inline float
fxd3p_norm_term(float x, float y, float z)
{
   float l2 = x * x + y * y + z * z;
   if (__builtin_expect(z > 0.0f && l2 > 1e-12f, 1))
      return z / (float) sqrt((double) l2);
   return 0.0f;
}

/* A draw's per-vertex terms into the ALPHA of col (four floats a vertex; R, G
 * and B are not touched - fxd3p_col_grow fills them with 1.0 once): on DOOM
 * 3's normalisation cube (norm) the term of each of count light vectors, a
 * stride-float array of size components (fewer than three: no z, so every
 * term is 0 - 0.1.93 read the missing components as 0), else konst for every
 * vertex (a cube of one colour on every face: its one texel's term). stride 0
 * (Mesa's constant vector): one vector, its term computed once. Bit for bit
 * 0.1.93's per-vertex loop, which re-tested the array size and the cube kind
 * at every vertex and rewrote R, G and B as well. */
static __inline void
fxd3p_vertex_terms(const float *t, unsigned int count, int stride, int size,
                   int norm, float konst, float (*col)[4])
{
   unsigned int i;

   if (!count)
      return;
   if (norm) {
      if (size < 3)
         konst = 0.0f;
      else if (stride == 0)
         konst = fxd3p_norm_term(t[0], t[1], t[2]);
      else {
         for (i = 0; i < count; i++, t += stride)
            col[i][3] = fxd3p_norm_term(t[0], t[1], t[2]);
         return;
      }
   }
   for (i = 0; i < count; i++)
      col[i][3] = konst;
}

/* The per-vertex colour scratch (fxsetup.c fxd3_col_data: *size entries of
 * four floats) made to hold count vertices. Too small (or none yet): a NEW
 * block of count + slack entries, every component 1.0 (white RGB - the pass
 * writes alpha only, and fxd3p_vertex_terms writes nothing else), and the old
 * block freed only once the new one is there. A failed allocation leaves the
 * old block and *size as they were, so the draw skips its per-vertex term
 * (count > *size) and the next draw that fits still has a live block. 0.1.93
 * grew it with _mesa_realloc, which frees the old block even when the
 * allocation fails, and kept the pointer and the size: the next smaller draw
 * wrote through freed memory and handed it to the vertex emit, and a later
 * larger one freed it again (the 0.1.93 audit). The old contents are dead
 * (every draw rewrites what it reads), so nothing is copied. Returns the block
 * to use (data when it already fits or the allocation failed). */
static __inline void *
fxd3p_col_grow(void *data, unsigned int *size, unsigned int count, unsigned int slack,
               void *(*alloc)(size_t), void (*release)(void *))
{
   float (*q)[4];
   unsigned int want, i;

   if (data && count <= *size)
      return data;
   /* count + slack entries of 16 bytes stay below 4 GB (size_t on the box) */
   if (slack > 0x0FFFFFFFu || count > 0x0FFFFFFFu - slack)
      return data;
   want = count + slack;
   q = (float (*)[4]) alloc((size_t) want * sizeof(*q));
   if (!q)
      return data;
   for (i = 0; i < want; i++)
      q[i][0] = q[i][1] = q[i][2] = q[i][3] = 1.0f;
   if (data)
      release(data);
   *size = want;
   return q;
}

#endif /* FXD3PAL_H */
