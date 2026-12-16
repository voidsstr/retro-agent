/* fxdoom3.h - [retro3dfx 0.1.93] DOOM 3-class features on the VSA-100, the
 * decisions only. Pure C: no GL headers, no Glide, no Win32 - the host tests
 * (retro-agent tests/native/test_icd_doom3.c) compile this file as it is.
 *
 * DOOM 3 1.3 refuses to start without GL_ARB_texture_cube_map and
 * GL_ARB_texture_env_dot3 (RenderSystem_init.cpp R_CheckPortableExtensions),
 * and the VSA-100 has neither a cube-map sampler nor a dot product (its
 * combiners are per channel: (A op + B op) x C + D, nothing sums R+G+B).
 * What this build does instead (research: voodoo-cleanroom/docs/research/
 * doom3-v5/, r01 r04 r06 r07 r11):
 *
 *   RETROGL_EMULATE    which process sees the emulated extensions:
 *                        unset / "doom3" = a process whose image name starts
 *                          with "doom3" and ends in ".exe" (DOOM3.exe,
 *                          DOOM3_V5.exe, ...) - the default;
 *                        "all" / "1"     = every process;
 *                        "0" / "off" / "none" = none (the 0.1.92 strings).
 *                      Every other OpenGL game keeps 0.1.92's extension
 *                      string unless "all": a game that finds cube maps or
 *                      DOT3 takes a path this emulation may not serve.
 *   RETROGL_DOT3       GL_ARB_texture_env_dot3 + GL_EXT_texture_env_dot3:
 *                        unset / "vertex" = advertised; as "draw" below, and
 *                          the light's cosine on the flat normal is computed
 *                          PER VERTEX (the cube sampled at each vertex's own
 *                          light vector) into the iterated alpha, while the
 *                          palette carries only the bump detail - each
 *                          normal's term as a ratio to the flat normal's,
 *                          halved, the combine doubling it back. One light
 *                          direction per draw cannot light a curved, skinned
 *                          model: its vertices' light vectors are each in
 *                          their own tangent frame, their mean is short and
 *                          points nowhere, and "draw" rendered DOOM 3's
 *                          player hand and weapon black (.124, 2026-12-15).
 *                          Where the vectors disagree (fxd3_coherent) the
 *                          palette is flat and the per-vertex term lights
 *                          the draw alone. The default.
 *                        "draw" / "palette" = advertised; a DOT3 draw of the
 *                          DOOM 3 shape (unit 1: COMBINE DOT3_RGBA of a cube
 *                          texture and PREVIOUS; unit 0: an 8-bit PALETTED
 *                          texture) is drawn in ONE pass on the card: the
 *                          palette of unit 0 is replaced, for that draw, by
 *                          clamp(4 x (N_i - .5).(L - .5)) - GL's own DOT3
 *                          formula on each palette normal N_i - in the
 *                          palette's ALPHA (ARGB 6666), where L is the cube
 *                          texel sampled at the draw's mean texture-coordinate
 *                          direction. Exact where L is constant over a draw
 *                          (ambient lights; DOOM 3's ambient cube is one
 *                          colour), one L per draw elsewhere (point lights).
 *                          DOOM 3 sends its normal maps paletted only with
 *                          image_useNormalCompression 1; a DOT3 draw whose
 *                          unit-0 texture is not paletted is dropped (counted).
 *                        "skip" / "flat" = advertised; every DOT3 draw is
 *                          dropped before T&L - the look of the 0.1.92 bypass
 *                          exe (no bump pass), the stock exe starts.
 *                        "0" / "off" = not advertised (DOOM 3 will not start).
 *   RETROGL_CUBEMAP    GL_ARB_texture_cube_map + GL_EXT_texture_cube_map:
 *                        unset / "skip" = advertised; faces are stored in
 *                          system memory (level 0, RGBA8, at most 256 x 256 -
 *                          a larger face is kept as its dimensions only) for
 *                          the DOT3 lookups; a draw that samples a cube map
 *                          any other way (skies, reflections) is dropped
 *                          before T&L - 0.1.92 drew those untextured or not
 *                          at all, and never with the cube.
 *                        "face" = [0.1.94] as "skip" for the DOT3 lookups,
 *                          and every face is ALSO stored as a hidden 2D
 *                          texture (each level, the internal format the game
 *                          asked for - compressed when it asked) that
 *                          reaches texture memory at its first face draw; a
 *                          draw sampling a cube map any other way is drawn
 *                          on the card face by face (fxcube.h: each triangle
 *                          on its directions' face with projective
 *                          coordinates, split along the face boundaries when
 *                          its directions disagree). The DOT3 pattern is
 *                          decided first and is unchanged.
 *                        "0" / "off" = not advertised.
 *   RETROGL_STENCIL2S  GL_EXT_stencil_two_side (hardware stencil only):
 *                        unset / "1" / "on" = advertised; a two-sided draw is
 *                          transformed ONCE and walked twice over the same
 *                          vertices (Mesa's multipass hook): GL back faces
 *                          with the back stencil state, then front faces with
 *                          the front state, the card culling the other facing
 *                          each time. Exact when the two walks commute
 *                          (fxs2_exact below - DOOM 3's shadow volumes do);
 *                          any other two-sided state goes to software.
 *                        "0" / "off" = not advertised.
 *   RETROGL_ZBIAS      glPolygonOffset(0, units) - a constant offset, which
 *                      every DOOM 3 offset is - as the chip's own depth bias
 *                      (grDepthBiasLevel(units): one unit = one depth-buffer
 *                      step, which is what Mesa's software offset adds, MRD
 *                      1.0) instead of Mesa's per-triangle offset template:
 *                      the draw stays on the batched grDrawVertexArray path.
 *                        unset / "1" / "on" = on, in EVERY process (the
 *                          result is the same depth; nothing is advertised);
 *                        "0" / "off" = the 0.1.92 per-triangle path.
 *                      A factor other than 0, unfilled polygons, or offset
 *                      lines/points keep the software path.
 *
 * Each value word matches in either case with blanks around it ignored (a
 * batch file's `set X=0 ` keeps its space); an empty value is unset; a value
 * that is none of the words means the default and C:\retrogl.log says so.
 * Read ONCE at the first board open with the other switches (fxsetup.c
 * fxSetupShadowReset), from the process environment (getenv) - the 3dfx
 * Control Panel's Emulation rows write HKCU\Environment.
 */
#ifndef FXDOOM3_H
#define FXDOOM3_H

#include <math.h>
#include <stdlib.h>

/* RETROGL_EMULATE */
#define FXEM_NONE    0
#define FXEM_DOOM3   1
#define FXEM_ALL     2
/* RETROGL_DOT3 */
#define FXD3_OFF     0
#define FXD3_SKIP    1
#define FXD3_DRAW    2
#define FXD3_VERTEX  3
/* RETROGL_CUBEMAP */
#define FXCM_OFF     0
#define FXCM_SKIP    1
#define FXCM_FACE    2   /* [0.1.94] skies/reflections drawn face by face (fxcube.h) */
/* RETROGL_STENCIL2S / RETROGL_ZBIAS */
#define FXDM_OFF     0
#define FXDM_ON      1

/* the largest cube face stored (texels per side); larger faces keep their
 * dimensions (Mesa's completeness test) and no data */
#define FXCM_MAX_STORED 256

/* the GL enums the decisions read */
#define FXDM_GL_NEVER      0x0200u
#define FXDM_GL_ALWAYS     0x0207u
#define FXDM_GL_KEEP       0x1E00u
#define FXDM_GL_INCR_WRAP  0x8507u
#define FXDM_GL_DECR_WRAP  0x8508u

/* 1 when e, with the blanks (space, tab) around it ignored, is the lower-case
 * word w in either case; w = "" matches an empty or all-blank value. The same
 * matcher as fxtexcomp.h's fxtc_word (each header is compiled on its own). */
static __inline int
fxdm_word(const char *e, const char *w)
{
   const char *end;

   if (!e)
      return 0;
   while (*e == ' ' || *e == '\t')
      e++;
   for (end = e; *end; end++)
      ;
   while (end > e && (end[-1] == ' ' || end[-1] == '\t'))
      end--;
   for (; *w; w++, e++) {
      char c;
      if (e == end)
         return 0;
      c = *e;
      if (c >= 'A' && c <= 'Z')
         c = (char) (c - 'A' + 'a');
      if (c != *w)
         return 0;
   }
   return e == end;
}

static __inline int
fxdm_unset(const char *e)
{
   return !e || fxdm_word(e, "");
}

static __inline int
fxdm_off_word(const char *e)
{
   return fxdm_word(e, "0") || fxdm_word(e, "off") || fxdm_word(e, "no")
       || fxdm_word(e, "false");
}

static __inline int
fxdm_on_word(const char *e)
{
   return fxdm_word(e, "1") || fxdm_word(e, "on") || fxdm_word(e, "yes")
       || fxdm_word(e, "true");
}

/* RETROGL_EMULATE (NULL = unset) -> FXEM_*; *known = 0 for a value that is
 * none of the words (that value means the default, FXEM_DOOM3) */
static __inline int
fxem_mode(const char *e, int *known)
{
   int mode = FXEM_DOOM3, k = 1;

   if (fxdm_unset(e) || fxdm_word(e, "doom3"))
      mode = FXEM_DOOM3;
   else if (fxdm_word(e, "all") || fxdm_word(e, "1"))
      mode = FXEM_ALL;
   else if (fxdm_word(e, "0") || fxdm_word(e, "off") || fxdm_word(e, "none"))
      mode = FXEM_NONE;
   else
      k = 0;
   if (known)
      *known = k;
   return mode;
}

/* RETROGL_DOT3 -> FXD3_*; default FXD3_VERTEX */
static __inline int
fxd3_mode(const char *e, int *known)
{
   int mode = FXD3_VERTEX, k = 1;

   if (fxdm_unset(e) || fxdm_word(e, "vertex"))
      mode = FXD3_VERTEX;
   else if (fxdm_word(e, "draw") || fxdm_word(e, "palette"))
      mode = FXD3_DRAW;
   else if (fxdm_word(e, "skip") || fxdm_word(e, "flat"))
      mode = FXD3_SKIP;
   else if (fxdm_word(e, "0") || fxdm_word(e, "off"))
      mode = FXD3_OFF;
   else
      k = 0;
   if (known)
      *known = k;
   return mode;
}

/* RETROGL_CUBEMAP -> FXCM_*; default FXCM_SKIP */
static __inline int
fxcm_mode(const char *e, int *known)
{
   int mode = FXCM_SKIP, k = 1;

   if (fxdm_unset(e) || fxdm_word(e, "skip") || fxdm_word(e, "stub"))
      mode = FXCM_SKIP;
   else if (fxdm_word(e, "face"))
      mode = FXCM_FACE;
   else if (fxdm_word(e, "0") || fxdm_word(e, "off"))
      mode = FXCM_OFF;
   else
      k = 0;
   if (known)
      *known = k;
   return mode;
}

/* RETROGL_STENCIL2S and RETROGL_ZBIAS -> FXDM_ON (default) or FXDM_OFF */
static __inline int
fxdm_onoff(const char *e, int *known)
{
   int mode = FXDM_ON, k = 1;

   if (fxdm_unset(e) || fxdm_on_word(e))
      mode = FXDM_ON;
   else if (fxdm_off_word(e))
      mode = FXDM_OFF;
   else
      k = 0;
   if (known)
      *known = k;
   return mode;
}

/* RETROGL_AA_LOD_BIAS: the texture LOD bias forced while a context renders
 * with anti-aliasing (an explicit FX_LOD_BIAS wins; fxsetup.c
 * fxForcedLodBias). Supersampling's resolve averages the samples, which
 * softens textures; a negative bias gives the sharpness back at some fill
 * cost (research doom3-v5/r08 section 9):
 *   unset / "0" / "off" = none (the default);
 *   "auto"              = -0.5 at any sample count (r08's recommendation,
 *                         within the aliasing-safe -0.5 x log2(samples));
 *   a number            = that bias, clamped to [-2, 0]; a positive number
 *                         or anything else is unknown (= none).
 * *known = 0 for a value that is none of these. */
static __inline float
fxaalb_bias(const char *e, int *known)
{
   float b = 0.0f;
   int k = 1;

   if (fxdm_unset(e) || fxdm_off_word(e))
      b = 0.0f;
   else if (fxdm_word(e, "auto"))
      b = -0.5f;
   else {
      char *end;
      double v = strtod(e, &end);
      while (*end == ' ' || *end == '\t')
         end++;
      if (end == e || *end || v > 0.0)
         k = 0;
      else
         b = (float) (v < -2.0 ? -2.0 : v);
   }
   if (known)
      *known = k;
   return b;
}

/* 1 when the image path's base name starts with "doom3" and ends in ".exe",
 * either case: DOOM3.exe, DOOM3_V5.exe, Doom3Demo.exe. NULL / "" -> 0. */
static __inline int
fxem_exe_is_doom3(const char *path)
{
   const char *b, *p, *end;
   static const char pre[] = "doom3", ext[] = ".exe";
   int i;

   if (!path || !*path)
      return 0;
   b = path;
   for (p = path; *p; p++)
      if (*p == '\\' || *p == '/' || *p == ':')
         b = p + 1;
   end = p;
   if (end - b < (int) (sizeof(pre) - 1 + sizeof(ext) - 1))
      return 0;
   for (i = 0; pre[i]; i++) {
      char c = b[i];
      if (c >= 'A' && c <= 'Z')
         c = (char) (c - 'A' + 'a');
      if (c != pre[i])
         return 0;
   }
   for (i = 0; ext[i]; i++) {
      char c = end[-4 + i];
      if (c >= 'A' && c <= 'Z')
         c = (char) (c - 'A' + 'a');
      if (c != ext[i])
         return 0;
   }
   return 1;
}

/* whether this process gets the emulated extensions */
static __inline int
fxem_in_scope(int em_mode, int exe_is_doom3)
{
   return em_mode == FXEM_ALL || (em_mode == FXEM_DOOM3 && exe_is_doom3);
}

/* GL's DOT3 on two byte triplets (ARB_texture_env_dot3: 4 x sum((a - .5) x
 * (b - .5)), clamped to [0,1]), as a byte, rounded: with a = A/255,
 * 4(a - .5)(b - .5) = (2A - 255)(2B - 255) / 255^2. */
static __inline unsigned int
fxd3_dot8(unsigned int ar, unsigned int ag, unsigned int ab,
          unsigned int br, unsigned int bg, unsigned int bb)
{
   long s = (long) (2 * (int) ar - 255) * (2 * (int) br - 255)
          + (long) (2 * (int) ag - 255) * (2 * (int) bg - 255)
          + (long) (2 * (int) ab - 255) * (2 * (int) bb - 255);
   if (s <= 0)
      return 0;
   if (s >= 65025L)
      return 255;
   return (unsigned int) ((s + 127) / 255);
}

/* The DOT3 palette: src = the paletted texture's own palette (0xAARRGGBB, as
 * fxddtex.c convertPalette packs it), l = the cube texel (R,G,B bytes).
 * dst[i] = d in A, R, G and B (d = the DOT3 of entry i with l), for a
 * GR_TEXTABLE_PALETTE_6666_EXT download: the pass writes alpha only, and the
 * grey RGB keeps a debug capture readable. */
static __inline void
fxd3_build_palette(const unsigned int src[256], unsigned int lr,
                   unsigned int lg, unsigned int lb, unsigned int dst[256])
{
   int i;
   for (i = 0; i < 256; i++) {
      unsigned int c = src[i];
      unsigned int d = fxd3_dot8((c >> 16) & 0xff, (c >> 8) & 0xff, c & 0xff,
                                 lr, lg, lb);
      dst[i] = (d << 24) | (d << 16) | (d << 8) | d;
   }
}

/* RETROGL_DOT3=vertex: the bump detail as a ratio to the flat normal's term
 * (128, 128, 255 = +Z), HALVED - byte 255 is 2.0, so a bump facing the light
 * more than the flat normal keeps up to twice its light; the combine doubles
 * it back (fxsetup.h). The flat normal's own entry is 1.0 (byte 128). The
 * flat term is floored at 32 (1/8): a light grazing the surface does not blow
 * the ratio up. coherent = 0: every entry 1.0 - the per-vertex term alone
 * (a mean light direction of disagreeing vectors means nothing). */
static __inline void
fxd3_build_palette_ratio(const unsigned int src[256], unsigned int lr,
                         unsigned int lg, unsigned int lb, int coherent,
                         unsigned int dst[256])
{
   unsigned int z = fxd3_dot8(128, 128, 255, lr, lg, lb);
   int i;
   if (z < 32)
      z = 32;
   for (i = 0; i < 256; i++) {
      unsigned int d = 128;
      if (coherent) {
         unsigned int c = src[i];
         unsigned long n = fxd3_dot8((c >> 16) & 0xff, (c >> 8) & 0xff, c & 0xff,
                                     lr, lg, lb);
         unsigned long v = (n * 255 + z) / (2 * z);
         d = v > 255 ? 255 : (unsigned int) v;
      }
      dst[i] = (d << 24) | (d << 16) | (d << 8) | d;
   }
}

/* The per-vertex term of RETROGL_DOT3=vertex: the flat normal's DOT3 with the
 * light texel at that vertex, as a float in [0, 1] for the iterated alpha. */
static __inline float
fxd3_vertex_alpha(unsigned int lr, unsigned int lg, unsigned int lb)
{
   return (float) fxd3_dot8(128, 128, 255, lr, lg, lb) / 255.0f;
}

/* Whether the draw's light vectors agree enough for one direction to stand for
 * them: the length of the mean of n unit vectors (|sum| / n) at least 1/2. */
static __inline int
fxd3_coherent(const float sum[3], int n)
{
   float l2 = sum[0] * sum[0] + sum[1] * sum[1] + sum[2] * sum[2];
   return n > 0 && l2 * 4.0f >= (float) n * (float) n;
}

/* ARB_texture_cube_map table 3.21: the face (0..5 = +X -X +Y -Y +Z -Z, i.e.
 * GL_TEXTURE_CUBE_MAP_POSITIVE_X + face) and (s, t) in [0,1] for direction d.
 * Ties go to X, then Y. Returns 0 for a zero vector (no face). */
static __inline int
fxcm_select(const float d[3], int *face, float *s, float *t)
{
   float ax = d[0] < 0 ? -d[0] : d[0];
   float ay = d[1] < 0 ? -d[1] : d[1];
   float az = d[2] < 0 ? -d[2] : d[2];
   float sc, tc, ma;

   if (ax >= ay && ax >= az) {
      if (ax == 0.0f)
         return 0;
      ma = ax;
      if (d[0] >= 0) { *face = 0; sc = -d[2]; tc = -d[1]; }
      else           { *face = 1; sc =  d[2]; tc = -d[1]; }
   }
   else if (ay >= az) {
      ma = ay;
      if (d[1] >= 0) { *face = 2; sc =  d[0]; tc =  d[2]; }
      else           { *face = 3; sc =  d[0]; tc = -d[2]; }
   }
   else {
      ma = az;
      if (d[2] >= 0) { *face = 4; sc =  d[0]; tc = -d[1]; }
      else           { *face = 5; sc = -d[0]; tc = -d[1]; }
   }
   *s = (sc / ma + 1.0f) * 0.5f;
   *t = (tc / ma + 1.0f) * 0.5f;
   return 1;
}

/* the nearest texel of a w x h face at (s, t), clamped to the edge */
static __inline void
fxcm_texel(float s, float t, int w, int h, int *x, int *y)
{
   int ix = (int) (s * (float) w);
   int iy = (int) (t * (float) h);
   if (ix < 0) ix = 0;
   if (ix > w - 1) ix = w - 1;
   if (iy < 0) iy = 0;
   if (iy > h - 1) iy = h - 1;
   *x = ix;
   *y = iy;
}

/* The mean direction of up to FXD3_SAMPLES evenly spaced vectors of a
 * texture-coordinate array (stride in floats, 3 components read; a 2-
 * component array has r = 0), each normalised first so a long vector does
 * not outweigh a short one: out = their SUM. Returns how many were used
 * (0 when nothing usable was found). */
#define FXD3_SAMPLES 32
static __inline int
fxd3_mean_dir(const float *data, int count, int stride, int size, float out[3])
{
   float sx = 0, sy = 0, sz = 0;
   int i, step, n = 0;

   if (!data || count <= 0 || stride <= 0)
      return 0;
   step = count > FXD3_SAMPLES ? count / FXD3_SAMPLES : 1;
   for (i = 0; i < count; i += step) {
      const float *v = data + i * stride;
      float x = v[0], y = size > 1 ? v[1] : 0.0f, z = size > 2 ? v[2] : 0.0f;
      float l2 = x * x + y * y + z * z;
      if (l2 > 1e-12f) {
         float inv = (float) (1.0 / sqrt((double) l2));
         sx += x * inv; sy += y * inv; sz += z * inv;
         n++;
      }
   }
   if (!n || (sx * sx + sy * sy + sz * sz) < 1e-12f)
      return 0;
   out[0] = sx; out[1] = sy; out[2] = sz;
   return n;
}

/* The two-sided stencil split is exact - walking every back face of a draw
 * before every front face gives the stencil the one-sided primitive order
 * would - when the stencil updates of the two faces commute and nothing else
 * is written: each face's function is ALWAYS or NEVER (the reference and value
 * mask then do not matter), each write mask is all ones, each op is KEEP,
 * INCR_WRAP or DECR_WRAP (addition mod 2^n commutes), and neither depth nor
 * colour is written. DOOM 3's shadow volumes satisfy it (r06 section 5.3).
 * func/wmask/sfail/zfail/zpass are [front, back]; full = the stencil's
 * all-ones write mask (0xff for 8 bits). */
static __inline int
fxs2_op_commutes(unsigned int op)
{
   return op == FXDM_GL_KEEP || op == FXDM_GL_INCR_WRAP || op == FXDM_GL_DECR_WRAP;
}

static __inline int
fxs2_exact(const unsigned int func[2], const unsigned int wmask[2],
           const unsigned int sfail[2], const unsigned int zfail[2],
           const unsigned int zpass[2], unsigned int full,
           int depth_writes, int colour_writes)
{
   int f;
   if (depth_writes || colour_writes)
      return 0;
   for (f = 0; f < 2; f++) {
      if (func[f] != FXDM_GL_ALWAYS && func[f] != FXDM_GL_NEVER)
         return 0;
      if ((wmask[f] & full) != full)
         return 0;
      if (!fxs2_op_commutes(sfail[f]) || !fxs2_op_commutes(zfail[f])
          || !fxs2_op_commutes(zpass[f]))
         return 0;
   }
   return 1;
}

/* RETROGL_ZBIAS: whether a polygon offset can be the chip's constant depth
 * bias, and the level. Applies only to a constant offset (factor 0) on
 * filled polygons with no line/point offset and no unfilled mode; the level
 * is units x MRD (1.0) depth steps, rounded to nearest, clamped to the
 * signed 24-bit field. Returns 1 and sets *level when it applies. */
static __inline int
fxzb_applies(float factor, float units, int offset_fill, int offset_line,
             int offset_point, int unfilled, long *level)
{
   double l;
   if (!offset_fill || offset_line || offset_point || unfilled)
      return 0;
   if (factor != 0.0f)
      return 0;
   l = (double) units;
   l = l < 0 ? l - 0.5 : l + 0.5;
   if (l > 8388607.0) l = 8388607.0;
   if (l < -8388608.0) l = -8388608.0;
   *level = (long) l;
   return 1;
}

/* [0.1.93-fix] The GL texture units whose coordinates the vertex emit
 * (fxvb.c fxChooseVertexState) may carry, given the enabled units and the
 * draw's DOT3 state. A palette DOT3 draw (dot3) consumes unit 1: the cube's
 * light vectors are read on the CPU from VB->TexCoordPtr[1]
 * (fxd3PaletteForDraw) and only unit 0's normal map reaches the card, drawn
 * single-TMU - so it must get unit 0's own st on ST0. Emitting both units put
 * unit 1's light vector on ST0 (tmu_source {1,0}) and the normal map was read
 * at (L.x, L.y) times a stale scale instead of at st. A per-vertex DOT3 draw
 * (dot3v) is drawn untextured and needs no coordinates. */
static __inline unsigned int
fxd3_emit_units(unsigned int enabled, int dot3, int dot3v)
{
   if (dot3v)
      return 0u;
   if (dot3)
      return enabled & 0x1u;
   return enabled;
}

/* [0.1.94] What fxddtex.c fxcmStoreFace keeps of a cube face level for the
 * DOT3 lookups (fxsetup.c fxcm_sample):
 *   FXCM_KEEP_TEXELS - its texels, as R,G,B,A bytes (fxcm_store);
 *   FXCM_KEEP_ZERO   - zeroed storage: a glTexImage2D with NULL pixels leaves
 *                      the texels undefined until glTexSubImage2D or
 *                      glCopyTexSubImage2D define them, and those land only
 *                      where there is storage (0.1.93 kept none, so a face
 *                      filled that way was never seen by the lookups);
 *   FXCM_KEEP_BIG    - dimensions only: the base level, wider or taller than
 *                      FXCM_MAX_STORED;
 *   FXCM_KEEP_DIMS   - dimensions only: not the base level, or compressed
 *                      texels (glCompressedTexImage2D) this driver does not
 *                      decode - zeroed storage there would be read as a real
 *                      (black) face, which a missing one never is.
 * Mesa's completeness test reads the dimensions alone. */
#define FXCM_KEEP_DIMS    0
#define FXCM_KEEP_TEXELS  1
#define FXCM_KEEP_ZERO    2
#define FXCM_KEEP_BIG     3
static __inline int
fxcm_keep(int level, int base_level, int w, int h, int have_pixels, int compressed)
{
   if (level != base_level || compressed)
      return FXCM_KEEP_DIMS;
   if (w > FXCM_MAX_STORED || h > FXCM_MAX_STORED)
      return FXCM_KEEP_BIG;
   return have_pixels ? FXCM_KEEP_TEXELS : FXCM_KEEP_ZERO;
}

/* [0.1.94] Whether fxtris.c fxCheckIsInHardware must raise FX_NEW_TEXTURING
 * because the draw's DOT3 state changed (old -> now) with no texture setup
 * already pending (texturing_pending). The texture setup reads d3state - the
 * untextured combine of a per-vertex DOT3 draw, the DOT3 palette and the
 * paletted source of a palette DOT3 draw, the alpha shift - but a cube bind,
 * a cube face upload or a cube glTexParameter changes it through hooks that
 * return early for cube targets (fxddtex.c), so 0.1.93 drew the next draw on
 * the previous state's texture setup. */
static __inline int
fxd3_resetup(unsigned int old_state, unsigned int now_state, int texturing_pending)
{
   return old_state != now_state && !texturing_pending;
}

#endif /* FXDOOM3_H */
