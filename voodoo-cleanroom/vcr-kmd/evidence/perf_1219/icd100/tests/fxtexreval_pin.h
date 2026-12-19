/* fxtexreval.h - [retro3dfx 0.1.100] RETROGL_TEXREVAL: the validation a
 * texture-state update that changed nothing it reads does not repeat.
 *
 * Mesa raises _NEW_TEXTURE for state the fx driver never reads: glTexGen's
 * planes (DOOM 3's ARB path sets them for every surface it lights - the
 * light's projection in that surface's space) and glActiveTexture (every
 * unit switch). fxRunPipeline answers every _NEW_TEXTURE with all three of
 * fxCheckIsInHardware (the hardware check and fxd3_classify),
 * fxDDChooseRenderState and fxChooseVertexState.
 *
 * RETROGL_TEXREVAL (on unless "0" / "off" / "false" / "no": fxstatetex.h's
 * fxst_shadow_switch reads it, as it does RETROGL_EXT_SHADOW) compares the
 * texture state those three read - struct gl_texture_attrib less the planes,
 * the active unit, the glPushAttrib copies and the proxies (fxdd.c
 * fxtr_segments) - with the copy taken the last time a changed one reached
 * them. An update whose texture state is that copy, with no texture setup
 * pending (FX_NEW_TEXTURING) and no texture hook run since the copy
 * (fxtr_stamp: an image, sub-image, parameter, palette, bind, environment or
 * delete), is CLEAN: its texture bit triggers none of the three.
 *
 * Exact against 0.1.99, which ran all three at every texture bit and so also
 * picked up, at the next one, any input that had changed without the state
 * bit its own function waits for. Those cases are HELD (fxtr_holds_after,
 * and fxdd.c's FXTR_HOLD_* bits): a held function takes the texture bit as
 * 0.1.99 did, until it runs.
 *
 * Win32-free and Mesa-free, so tests/native/test_icd_texreval.c compiles the
 * code the ICD runs.
 */
#ifndef FXTEXREVAL_H
#define FXTEXREVAL_H

#include <stddef.h>

/* the three validations fxRunPipeline gives the texture bit to */
#define FXTR_IIH 0   /* fxCheckIsInHardware: fx_check_IsInHardware + fxd3_classify */
#define FXTR_RS  1   /* fxDDChooseRenderState */
#define FXTR_VS  2   /* fxChooseVertexState */
#define FXTR_NFUNC 3
#define FXTR_BIT(f) (1u << (f))

/* the parts of the texture attributes the copy holds: byte ranges, packed one
 * after another in the copy */
typedef struct {
   size_t off;
   size_t len;
} fxtr_seg;

/* the size of the copy the segments make */
static __inline size_t
fxtr_snap_size(const fxtr_seg *seg, int nseg)
{
   size_t n = 0;
   int i;
   for (i = 0; i < nseg; i++)
      n += seg[i].len;
   return n;
}

/* whether the live attributes equal the copy - words where both are aligned,
 * the rest byte by byte (msvcrt's memcmp walks bytes) */
static __inline int
fxtr_same(const unsigned char *snap, const unsigned char *live,
          const fxtr_seg *seg, int nseg)
{
   int i;
   for (i = 0; i < nseg; i++) {
      const unsigned char *a = snap, *b = live + seg[i].off;
      size_t n = seg[i].len, k = 0;
      if ((((size_t) a | (size_t) b) & 3) == 0) {
         const unsigned int *wa = (const unsigned int *) a;
         const unsigned int *wb = (const unsigned int *) b;
         for (; k + 4 <= n; k += 4)
            if (*wa++ != *wb++)
               return 0;
      }
      for (; k < n; k++)
         if (a[k] != b[k])
            return 0;
      snap += n;
   }
   return 1;
}

static __inline void
fxtr_take(unsigned char *snap, const unsigned char *live,
          const fxtr_seg *seg, int nseg)
{
   int i;
   for (i = 0; i < nseg; i++) {
      const unsigned char *b = live + seg[i].off;
      size_t k;
      for (k = 0; k < seg[i].len; k++)
         snap[k] = b[k];
      snap += seg[i].len;
   }
}

/* an update that carries the texture bit: whether the validations' texture
 * inputs are what they were the last time one ran on a changed state. A copy
 * that was never taken, a texture setup still pending or a texture hook run
 * since the copy says they may not be. */
static __inline int
fxtr_update_clean(int snap_valid, int texturing_pending, int stamp_moved, int same)
{
   return snap_valid && !texturing_pending && !stamp_moved && same;
}

/* fxDDUpdateDDPointers, an update without the texture bit under which Mesa
 * still rewrote the texture attributes' derived fields - _EnabledUnits,
 * _ReallyEnabled, _Current, _TexMatEnabled: main/state.c runs
 * _mesa_update_texture at _NEW_PROGRAM and _NEW_TEXTURE_MATRIX as well. A copy
 * the attributes no longer match is dropped (the next texture bit takes a new
 * one, and its pipeline runs all three) and the texture bits waiting in
 * new_gl_state are not clean. It is dropped, not retaken: retaking it would
 * also take the hook stamp, and this update's pipeline need not carry a
 * texture bit that runs the three on what the hooks changed. Returns whether
 * the copy goes. */
static __inline int
fxtr_derived_drops_copy(int snap_valid, int same)
{
   return snap_valid && !same;
}

/* fxRunPipeline: whether the texture bits in new_gl_state are all clean. An
 * update's verdict covers the state as it was at that update, and the bit can
 * wait in new_gl_state past it - across a glClear (validated, no pipeline) or a
 * draw the classifier dropped (fxdoom3.h: new_gl_state is kept) - so it holds
 * only while no texture hook has run since (the stamp) and no texture setup is
 * pending: glColorTable reaches fxDDTexPalette with _NEW_PIXEL alone, and the
 * setup it leaves pending resets the STW hint the vertex state sends. */
static __inline int
fxtr_pipeline_clean(int texture_bit, int dirty, int stamp_moved, int texturing_pending)
{
   return texture_bit && !dirty && !stamp_moved && !texturing_pending;
}

/* fxRunPipeline: whether validation f runs on the accumulated bits b, its
 * trigger bits trig. `clean` = every texture bit in b came from a clean update
 * (and the switch is on). The texture bit is taken out only for a function
 * that holds nothing, and - for the render and vertex state - only when the
 * hardware check did not run in this pipeline: 0.1.99 ran all three at a
 * texture bit, so when the check runs the other two follow it, as they did. */
static __inline int
fxtr_runs(unsigned int b, unsigned int trig, unsigned int texbit,
          int clean, unsigned int holds, int f, int iih_ran)
{
   if (clean && !(holds & FXTR_BIT(f)) && !(f != FXTR_IIH && iih_ran))
      b &= ~texbit;
   return (b & trig) != 0;
}

/* the holds after one pipeline. A function that ran is up to date. When the
 * hardware check ran (its outputs - fallback, the DOT3 state - feed the other
 * two) and, out of software fallback, one of them did not, that one is held:
 * 0.1.99 would have run it at the next texture bit. In fallback neither is
 * used, and fxCheckIsInHardware runs both when the fallback ends. */
static __inline unsigned int
fxtr_holds_after(unsigned int holds, int iih_ran, int rs_ran, int vs_ran, int fallback)
{
   if (iih_ran) holds &= ~FXTR_BIT(FXTR_IIH);
   if (rs_ran)  holds &= ~FXTR_BIT(FXTR_RS);
   if (vs_ran)  holds &= ~FXTR_BIT(FXTR_VS);
   if (iih_ran && !fallback) {
      if (!rs_ran) holds |= FXTR_BIT(FXTR_RS);
      if (!vs_ran) holds |= FXTR_BIT(FXTR_VS);
   }
   return holds;
}

/* the holds an update raises: each function's bits are the state it reads
 * that does not trigger it (fxdd.c FXTR_HOLD_IIH / _RS / _VS) */
static __inline unsigned int
fxtr_holds_raise(unsigned int holds, unsigned int new_state,
                 unsigned int hold_iih, unsigned int hold_rs, unsigned int hold_vs)
{
   if (new_state & hold_iih) holds |= FXTR_BIT(FXTR_IIH);
   if (new_state & hold_rs)  holds |= FXTR_BIT(FXTR_RS);
   if (new_state & hold_vs)  holds |= FXTR_BIT(FXTR_VS);
   return holds;
}

#endif /* FXTEXREVAL_H */
