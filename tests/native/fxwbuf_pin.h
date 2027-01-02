/* fxwbuf.h - [retro3dfx 0.1.106-wbuf16 candidate] RETROGL_WBUFFER: a 16-bit
 * colour, 16-bit depth context depth-tests with the chip's W-buffer instead of
 * its Z-buffer. Opt-in, default off (the user's decision, 2027-01-02: it is to
 * be judged by hardware captures and a comparison against a full-OpenGL
 * reference before anything else happens to it).
 *
 * WHY. A 16-bit Z-buffer stores GL's window z, which is hyperbolic in the eye
 * distance: with Quake III's near plane (4 units) nearly all 65,536 steps sit
 * in the first few hundred units and a far wall gets a handful, so coplanar-ish
 * far geometry z-fights. The Voodoo's W-buffer stores the distance itself as a
 * 16-bit float (4-bit exponent, 12-bit mantissa, of 1/W), about 1/4096 of the
 * distance per step at ANY distance up to 65,536 units.
 *
 * WHAT THE DRIVER DOES WITH IT (fxdd.c, fxtris.c, fxsetup.c):
 *   - fxDDInitFxMesaContext asks grDepthBufferMode(GR_DEPTHBUFFER_WBUFFER).
 *     The depth then comes from the vertex oow (GR_PARAM_Q, 1/clip w), which
 *     every fx vertex setup already writes; ooz is ignored. Glide moves that
 *     depth to the chip's float-Z iterator by itself while the fog coordinate
 *     is in the layout (GR_PARAM_FOG_EXT), but only when grDepthBufferMode is
 *     called, so fxSetupFog calls it again whenever that layout changes.
 *   - a fill polygon offset goes to the chip's depth bias (fxwb_offset_level),
 *     because Mesa's software offset moves ooz, which a W-buffer never reads.
 *   - glDepthFunc, glDepthMask and glClearDepth(1.0) / (0.0) behave as with
 *     Z: the W-float grows with distance, 0xffff is the farthest value.
 *
 * WHAT DIFFERS FROM GL (the switch is opt-in for these reasons):
 *   - glDepthRange has NO effect: it scales window z, and W is the eye distance.
 *     Quake III / RtCW draw the view weapon with glDepthRange(0, 0.3) so it stays
 *     in front of the world; under W it can pass into a wall it touches.
 *   - glPolygonOffset: units and factor are each one W-float step
 *     (fxwb_offset_level), a RELATIVE offset (about 1/4096 of the distance per
 *     step), not GL's factor x slope + units x one depth step. Line and point
 *     offsets, unfilled polygons and the swrast fallbacks get none.
 *   - glClearDepth(d) for 0 < d < 1 clears to the W-float d x 65535, which is a
 *     distance, not window z = d.
 *   - anything that reads or writes the depth buffer through the LFB - the
 *     swrast fallbacks (stippled and smooth polygons, wide lines),
 *     glReadPixels / glDrawPixels / glCopyPixels of GL_DEPTH_COMPONENT - sees
 *     the raw W-float as if it were window z.
 *   - an orthographic projection (w = 1 everywhere) gives every vertex the same
 *     depth; any w below 1 (a near plane under 1 unit) saturates to the nearest
 *     value. Engines with a near plane of 1 unit or more (Quake II/III, RtCW:
 *     4) keep the whole range.
 *   - DOOM 3's cube-face and light-split pieces (fxcube.c, fxlsplit.c) are
 *     pulled FXCF_SPLIT_BIAS steps nearer: under W those are W-float steps.
 *
 * APPLIES only to a context with 16 depth bits and 15/16-bit colour, without
 * anti-aliasing, that Glide renders at 16 bits per pixel (FX_GLIDE_BPP=32
 * promotes a 16-bit open to 32 bpp, whose W-buffer is another format). In any
 * other context the switch changes nothing and C:\retrogl.log says why.
 *
 *   unset, 0, off, no, false   - the Z-buffer (0.1.106 and earlier)
 *   1, on, yes, true           - the W-buffer, where it applies
 *
 * Read once with the other switches (fxsetup.c fxSetupShadowReset). Needs
 * fxdoom3.h (fxdm_offon) first. Our own code (MIT, as the ICD).
 */
#ifndef FXWBUF_H
#define FXWBUF_H

#define FXWB_OFF 0
#define FXWB_ON  1
#define FXWB_DEFAULT FXWB_OFF

/* fxwb_applies: why the W-buffer is or is not used for a context */
#define FXWB_USED       0   /* the W-buffer */
#define FXWB_NOT_ASKED  1   /* RETROGL_WBUFFER is off */
#define FXWB_NO_DEPTH   2   /* the context has no depth buffer */
#define FXWB_NOT_Z16    3   /* its depth is not 16 bits (24-bit depth: 32-bit colour) */
#define FXWB_NOT_C16    4   /* its colour is not 15/16 bits */
#define FXWB_AA         5   /* it is anti-aliased */
#define FXWB_GLIDE_BPP  6   /* Glide renders it at other than 16 bpp, or did not say */

/* the largest bias the chip's zaColor depth field holds (a signed 16-bit value) */
#define FXWB_BIAS_MAX   32767L
#define FXWB_BIAS_MIN (-32768L)

static __inline int
fxwb_mode(const char *e, int *known)
{
   return fxdm_offon(e, known) == FXDM_ON ? FXWB_ON : FXWB_OFF;
}

/* mode: fxwb_mode's answer; depth_bits: the visual's; col_depth: fxMesa->colDepth
 * (15, 16 or 32); glide_depth_bits: grGet(GR_BITS_DEPTH) after the open (<= 0 =
 * Glide did not say); fsaa: fxMesa->fsaa (1 = no AA) */
static __inline int
fxwb_applies(int mode, int depth_bits, int col_depth, int glide_depth_bits, int fsaa)
{
   if (mode != FXWB_ON)
      return FXWB_NOT_ASKED;
   if (depth_bits <= 0)
      return FXWB_NO_DEPTH;
   if (depth_bits != 16)
      return FXWB_NOT_Z16;
   if (col_depth != 15 && col_depth != 16)
      return FXWB_NOT_C16;
   if (fsaa > 1)
      return FXWB_AA;
   if (glide_depth_bits != 16)
      return FXWB_GLIDE_BPP;
   return FXWB_USED;
}

/* The chip's depth bias for a polygon offset under the W-buffer, where Mesa's
 * software offset (which moves ooz) does nothing. Fill offsets only, as
 * fxzb_applies (fxdoom3.h): not for unfilled polygons, a line or point offset
 * or swrast's triangles (soft_tris). Each unit of factor and of units is one
 * W-float step nearer (negative) or farther: Quake III's decals,
 * glPolygonOffset(-1, -2), get -3 - about 3/4096 of their distance. Rounded
 * to the nearest step, clamped to the zaColor field. 1 = applies (*level set). */
static __inline int
fxwb_offset_level(float factor, float units, int offset_fill, int offset_line,
                  int offset_point, int unfilled, int soft_tris, long *level)
{
   double l;
   if (!offset_fill || offset_line || offset_point || unfilled || soft_tris)
      return 0;
   l = (double) factor + (double) units;
   l = l < 0 ? l - 0.5 : l + 0.5;
   if (l > (double) FXWB_BIAS_MAX) l = (double) FXWB_BIAS_MAX;
   if (l < (double) FXWB_BIAS_MIN) l = (double) FXWB_BIAS_MIN;
   *level = (long) l;
   return 1;
}

/* the creation log's reason text */
static __inline const char *
fxwb_why(int why)
{
   switch (why) {
   case FXWB_USED:      return "the W-buffer: depth is the chip's 16-bit float of 1/W (the vertex oow)";
   case FXWB_NOT_ASKED: return "the Z-buffer (0.1.106)";
   case FXWB_NO_DEPTH:  return "this context has no depth buffer: the switch does not apply";
   case FXWB_NOT_Z16:   return "this context's depth is not 16 bits: the Z-buffer";
   case FXWB_NOT_C16:   return "this context's colour is not 15/16 bits: the Z-buffer";
   case FXWB_AA:        return "this context is anti-aliased: the Z-buffer";
   case FXWB_GLIDE_BPP: return "Glide renders this context at other than 16 bits per pixel"
                               " (FX_GLIDE_BPP=32?): the Z-buffer";
   }
   return "?";
}

#endif /* FXWBUF_H */
