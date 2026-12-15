/* fxstatetex.h - [retro3dfx 0.1.88] the decisions behind two switches:
 *
 *   RETROGL_EXT_SHADOW    skip a Napalm combine-extension call (and the
 *                         grVertexLayout STW hints) whose arguments equal the
 *                         last ones that reached Glide. ON BY DEFAULT since
 *                         0.1.89 (Quake III on .124's V5 6000, 2026-12-15:
 *                         107.8 / 108.4 fps on 0.1.86, 109.7 with 0.1.88's
 *                         RETROGL_EXT_SHADOW=1; 0.1.89 109.7 against 107.8
 *                         with RETROGL_EXT_SHADOW=0): unset, or any value but
 *                         the off words "0", "off", "false", "no", is on
 *                         (fxst_shadow_switch below; a value that is none of
 *                         its words is named in C:\retrogl.log). Off is the
 *                         0.1.86 code path, call for call.
 *   RETROGL_EAGER_TEX=1   download a texture once its specification is done
 *                         (glTexImage / glCopyTexImage / mipmap levels /
 *                         filters, coalesced until the application binds or
 *                         specifies another texture or swaps) instead of at
 *                         its first bind inside the frame loop. Opt-in: on
 *                         only when set to exactly "1" (no gain measured).
 *
 * Off, the ICD runs exactly the code it ran before: fxsetup.c reads the
 * variables once, at the first board open, and every call site tests one int
 * before falling through to the unchanged Glide call.
 *
 * Pure C - no Win32, no Glide headers - so the host test compiles this same
 * file (retro-agent tests/native/test_icd_statetex.c; a byte-identical pinned
 * copy lives beside it as fxstatetex_pin.h and
 * tests/python/test_icd_statetex_source.py keeps the two equal).
 *
 * WHY THESE CALLS, AND WHY THE TEXTURE PAIR IS SHADOWED AS A PAIR
 * ----------------------------------------------------------------
 * Every glBindTexture raises FX_NEW_TEXTURING, and on a Voodoo4/5 every
 * texture setup re-sends grColorCombineExt + grAlphaCombineExt +
 * grTexAlphaCombineExt + grTexColorCombineExt (per TMU) and three
 * grVertexLayout calls (FX_grHints_NoLock), even when only the texture object
 * changed. In our h5 Glide (retro3dfx-glide 104fa84) each of them is lazy: it
 * stores its arguments and INVALIDATEs fbzColorPath / combineMode /
 * tmuConfig / the TMU's textureMode / vtxlayout, and the next draw runs
 * _grValidateState, which rewrites every invalidated register into the command
 * FIFO (plus two chip-mask writes in SLI and _grUpdateParamIndex) without
 * comparing against what the card already holds. A repeated call therefore
 * costs CPU AND command-FIFO bytes for nothing.
 *
 * Skipping a call is only safe if Glide's state is already a fixed point of
 * it. grColorCombineExt / grAlphaCombineExt / grConstantColorValueExt / a
 * grVertexLayout of one parameter are pure "store the arguments" calls, so a
 * per-call shadow is exact. grTexAlphaCombineExt and grTexColorCombineExt are
 * not: besides their own register fields they rebuild Glide's per-TMU
 * "texture in use" mask (tmuMaskShadow, which decides whether
 * _grValidateTMUState forces a TMU's LOD to 1x1 and whether Napalm runs two
 * pixels per clock), each resetting the TMU's bit and OR-ing in the other's
 * contribution. Skipping one of the two alone can leave that mask different
 * from the sequence the ICD would have sent (e.g. a constant-colour TCC whose
 * TAC changed). After a TAC+TCC PAIR on a TMU the mask bit equals
 * (tactmuMask | tcctmuMask) for that TMU, because every way a TAC sets the bit
 * also marks it as requiring texture; so re-sending an identical pair is a
 * no-op, and the pair is shadowed as a unit (fxst_tpair). A classic
 * grTexCombine resets the bit without that property, so it drops BOTH TMUs'
 * pairs (fxst_classic_tcomb); and an extended pair that reaches Glide drops
 * the ICD's own classic grTexCombine shadow on both TMUs (fxsetup.c), because
 * it ORs the other TMU's masks into that TMU's bit. The host test runs a model
 * of those Glide routines against random ICD call sequences and checks the
 * shadowed and the unshadowed streams leave identical state.
 */
#ifndef FXSTATETEX_H
#define FXSTATETEX_H

/* 1 when e, with the blanks (space, tab) around it ignored, is the lower-case
 * word w in either case. w = "" matches an empty or all-blank value.
 * (fxtexcomp.h's fxtc_word is the same matcher; each header is compiled on
 * its own by its host test, and test_icd_statetex_source.py keeps the two
 * bodies identical.) */
static __inline int
fxst_word(const char *e, const char *w)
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

/* [retro3dfx 0.1.89] RETROGL_EXT_SHADOW's value (NULL = unset) -> 1 = on,
 * 0 = off. ON unless the value is one of the off words "0", "off", "false",
 * "no" - in either case, the blanks (space, tab) around it ignored, since a
 * batch file's `set X=0 ` keeps its trailing space. Unset, empty and the on
 * words "1", "on", "true", "yes" are on. *known (may be NULL) = 0 for a value
 * that is none of those words: it means the default, ON, and C:\retrogl.log
 * says so at context creation - 0.1.88 had it the other way round (on only
 * for exactly "1"), so a spelling left set to mean "off" there must not turn
 * the shadow on unnoticed; the natural ones ("false", "no") still mean off. */
static __inline int
fxst_shadow_switch(const char *e, int *known)
{
   static const char *const off_w[4] = { "0", "off", "false", "no" };
   static const char *const on_w[5] = { "", "1", "on", "true", "yes" };
   int i, on = 1, k = (e == 0);

   for (i = 0; e && !k && i < 4; i++)
      if (fxst_word(e, off_w[i]))
         on = 0, k = 1;
   for (i = 0; e && !k && i < 5; i++)
      if (fxst_word(e, on_w[i]))
         k = 1;
   if (known)
      *known = k;
   return on;
}

/* (a, a_mode, b, b_mode, c, c_invert, d, d_invert, shift, invert) - the ten
 * arguments every Napalm combine-extension call takes after its TMU */
#define FXST_NARG 10

/* call families, for the issued/skipped counters */
enum {
   FXST_F_CC = 0,      /* grColorCombineExt */
   FXST_F_AC,          /* grAlphaCombineExt */
   FXST_F_TPAIR,       /* grTexAlphaCombineExt + grTexColorCombineExt, one TMU */
   FXST_F_CCV,         /* grConstantColorValueExt */
   FXST_F_HINT,        /* FX_grHints_NoLock(GR_HINT_STWHINT): three grVertexLayout */
   FXST_NFAM
};

typedef struct {
   int cc_ok, ac_ok;                          /* a recorded call is valid */
   unsigned int cc[FXST_NARG], ac[FXST_NARG];
   int pair_ok[2];
   unsigned int pair_a[2][FXST_NARG];         /* grTexAlphaCombineExt args */
   unsigned int pair_c[2][FXST_NARG];         /* grTexColorCombineExt args */
   int ccv_ok[2];
   unsigned int ccv[2];
   int hint_ok;
   unsigned int hint;
   unsigned long issued[FXST_NFAM], skipped[FXST_NFAM];
} fxst_shadow;

static __inline int
fxst_same(const unsigned int *x, const unsigned int *y, int n)
{
   int i;
   for (i = 0; i < n; i++)
      if (x[i] != y[i])
         return 0;
   return 1;
}

static __inline void
fxst_copy(unsigned int *d, const unsigned int *s, int n)
{
   int i;
   for (i = 0; i < n; i++)
      d[i] = s[i];
}

/* Forget everything: a board open (grSstWinOpen[Ext], or the windowed path's
 * grSelectContext + grSurfaceSetRenderingSurface, both of which run Glide's
 * assertDefaultState) or a grGlideSetState (MakeCurrent) replaced Glide's
 * state behind the shadow. The counters are kept. */
static __inline void
fxst_reset(fxst_shadow *s)
{
   s->cc_ok = s->ac_ok = 0;
   s->pair_ok[0] = s->pair_ok[1] = 0;
   s->ccv_ok[0] = s->ccv_ok[1] = 0;
   s->hint_ok = 0;
}

/* Each fxst_<call>() returns 1 when the call must reach Glide - it then
 * records the arguments as the last ones sent - and 0 when Glide already
 * holds exactly that call's effect. */
static __inline int
fxst_cc(fxst_shadow *s, const unsigned int a[FXST_NARG])
{
   if (s->cc_ok && fxst_same(s->cc, a, FXST_NARG)) {
      s->skipped[FXST_F_CC]++;
      return 0;
   }
   fxst_copy(s->cc, a, FXST_NARG);
   s->cc_ok = 1;
   s->issued[FXST_F_CC]++;
   return 1;
}

static __inline int
fxst_ac(fxst_shadow *s, const unsigned int a[FXST_NARG])
{
   if (s->ac_ok && fxst_same(s->ac, a, FXST_NARG)) {
      s->skipped[FXST_F_AC]++;
      return 0;
   }
   fxst_copy(s->ac, a, FXST_NARG);
   s->ac_ok = 1;
   s->issued[FXST_F_AC]++;
   return 1;
}

/* the TAC+TCC pair of one TMU: skipped only when BOTH halves repeat */
static __inline int
fxst_tpair(fxst_shadow *s, int tmu,
           const unsigned int al[FXST_NARG], const unsigned int co[FXST_NARG])
{
   if (tmu < 0 || tmu > 1) {          /* never shadow what we cannot index */
      s->issued[FXST_F_TPAIR]++;
      return 1;
   }
   if (s->pair_ok[tmu] && fxst_same(s->pair_a[tmu], al, FXST_NARG)
                       && fxst_same(s->pair_c[tmu], co, FXST_NARG)) {
      s->skipped[FXST_F_TPAIR]++;
      return 0;
   }
   fxst_copy(s->pair_a[tmu], al, FXST_NARG);
   fxst_copy(s->pair_c[tmu], co, FXST_NARG);
   s->pair_ok[tmu] = 1;
   s->issued[FXST_F_TPAIR]++;
   return 1;
}

static __inline int
fxst_ccv(fxst_shadow *s, int tmu, unsigned int value)
{
   if (tmu < 0 || tmu > 1) {
      s->issued[FXST_F_CCV]++;
      return 1;
   }
   if (s->ccv_ok[tmu] && s->ccv[tmu] == value) {
      s->skipped[FXST_F_CCV]++;
      return 0;
   }
   s->ccv[tmu] = value;
   s->ccv_ok[tmu] = 1;
   s->issued[FXST_F_CCV]++;
   return 1;
}

/* FX_grHints_NoLock(GR_HINT_STWHINT, mask): its three grVertexLayout calls
 * (Q0, ST1, Q1) are a pure function of the mask */
static __inline int
fxst_hint(fxst_shadow *s, unsigned int mask)
{
   if (s->hint_ok && s->hint == mask) {
      s->skipped[FXST_F_HINT]++;
      return 0;
   }
   s->hint = mask;
   s->hint_ok = 1;
   s->issued[FXST_F_HINT]++;
   return 1;
}

/* A classic grColorCombine or grAlphaCombine reached Glide: it disabled
 * GR_COMBINEEXT_MODE, so the next extended colour/alpha combine must be sent
 * even if its arguments repeat. */
static __inline void
fxst_classic_ccac(fxst_shadow *s)
{
   s->cc_ok = s->ac_ok = 0;
}

/* A classic grTexCombine reached Glide (on either TMU): it cleared that TMU's
 * extended combine bits and reset its tmuMaskShadow bit without the property
 * the pair shadow relies on, so both TMUs' pairs are dropped. */
static __inline void
fxst_classic_tcomb(fxst_shadow *s)
{
   s->pair_ok[0] = s->pair_ok[1] = 0;
}

/* grReset(GR_VERTEX_PARAMETER), or a grVertexLayout of Q0/ST1/Q1 outside
 * FX_grHints_NoLock */
static __inline void
fxst_layout(fxst_shadow *s)
{
   s->hint_ok = 0;
}


/* ---------------------------------------------------------------------
 * RETROGL_EAGER_TEX: download a texture once its specification is done,
 * instead of at its first bind (inside a timedemo, a frame).
 *
 * WHEN - coalesced. The specification hooks (fxddtex.c: glTexImage1D/2D,
 * glCopyTexImage1D/2D through swrast's Driver.TexImage2D,
 * glCompressedTexImage2D, glTexParameter MIN_FILTER / BASE_LEVEL / MAX_LEVEL)
 * only NOTE the texture (fxst_pend_note). The download is decided once, when
 * the application has moved on: another texture is noted, any glBindTexture of
 * another texture, or SwapBuffers (fxst_pend_flush). Deciding at every hook,
 * as the first 0.1.88 build did, multiplied downloads: fxTexInvalidate moves a
 * resident texture out at every glTexImage, and the levels not yet replaced
 * still make it complete, so re-specifying an N-level texture level by level
 * downloaded the whole chain N times (the lazy path: once, at the next bind),
 * and every Quake III mipmapped image went down twice at load (its last level
 * completes it, then its MIN_FILTER moves it out again). A pending texture the
 * lazy path downloads first (it was drawn before any flush: fxTMMoveInTM_NoLock)
 * or that is deleted (fxDDTexDel) is forgotten (fxst_pend_forget): nothing
 * downloads it a second time and no pointer to a freed object survives.
 *
 * WHETHER AND WHERE - fxst_eager_where(). The answer must be the placement
 * fxSetupSingleTMU_NoLock gives a texture it finds non-resident (FX_TMU0; on a
 * two-TMU board without UMA, FX_TMU1 if TMU0 has no free range for it), minus
 * the one thing an eager download must never do: evict. fxTMFindStartAddr
 * evicts the oldest texture when no free range fits, so the caller passes the
 * largest free range of each pool and a texture that fits in none stays lazy.
 * Everything that would make the download differ from the one the first bind
 * would make also keeps it lazy:
 *   - GL_SGIS_generate_mipmap on the object (fxDDTexImage2D's recursion fills
 *     each new level after the inner call returns; swrast's glCopyTexImage path
 *     regenerates the levels after the driver call);
 *   - incomplete by Mesa's rule (the lazy path never sees such a texture);
 *   - a level the download reads lacks driver data or storage, or holds no
 *     TEXELS: an allocate-only glTexImage(NULL) leaves the storage
 *     uninitialised, and downloading it would send garbage AND make every
 *     later glTexSubImage that fills it an immediate card upload (a resident
 *     texture reloads on sub-image; a lazy one only updates its CPU copy).
 *     fxddtex.c keeps tfxMipMapLevel.fxstTexels per level: set when a
 *     glTexImage / glCompressedTexImage carried data or a glTexSubImage /
 *     glCompressedTexSubImage covered the whole level, cleared by an
 *     allocate-only specification (levels made by GL_SGIS_generate_mipmap
 *     count as empty - such a texture stays lazy anyway);
 *   - LODblend (lazy placement would be FX_TMU_SPLIT: two allocations);
 *   - FX_RESCALE_BIG_TEXURES_HACK would rewrite the images (or BaseLevel)
 *     at validation, which must happen with the parameters of the first use.
 * --------------------------------------------------------------------- */

/* the texture noted last and not yet decided about */
typedef struct {
   void *tex;                 /* NULL, or the gl_texture_object noted last */
   unsigned long noted;       /* specification hooks that noted a texture */
   unsigned long repeats;     /* ... the texture already pending: coalesced */
   unsigned long flushed;     /* pending textures handed to the decision */
   unsigned long forgotten;   /* pending textures downloaded by a bind first, or deleted */
} fxst_pending;

/* A specification hook ran for t (never NULL). Returns the texture that was
 * pending before, when it is ANOTHER one - decide about it now - else NULL;
 * t is pending afterwards. */
static __inline void *
fxst_pend_note(fxst_pending *p, void *t)
{
   void *prev = p->tex;
   p->noted++;
   p->tex = t;
   if (prev == t) {
      p->repeats++;
      return 0;
   }
   if (prev)
      p->flushed++;
   return prev;
}

/* glBindTexture(keep) or SwapBuffers (keep = NULL): the application has moved
 * on from a pending texture that is not `keep`. Returns it - no longer
 * pending - for the decision, else NULL. */
static __inline void *
fxst_pend_flush(fxst_pending *p, const void *keep)
{
   void *prev = p->tex;
   if (!prev || prev == keep)
      return 0;
   p->tex = 0;
   p->flushed++;
   return prev;
}

/* t is being downloaded by the lazy path, or deleted: not pending any more */
static __inline void
fxst_pend_forget(fxst_pending *p, const void *t)
{
   if (p->tex && p->tex == t) {
      p->tex = 0;
      p->forgotten++;
   }
}

/* the context is being destroyed: nothing pending survives it, nothing is
 * downloaded */
static __inline void
fxst_pend_drop(fxst_pending *p)
{
   p->tex = 0;
}

typedef struct {
   int on;             /* RETROGL_EAGER_TEX=1 */
   int target_ok;      /* GL_TEXTURE_1D or GL_TEXTURE_2D */
   int resident;       /* ti->isInTM */
   int genmip;         /* tObj->GenerateMipmap */
   int complete;       /* _mesa_test_texobj_completeness, evaluated now */
   int levels_ok;      /* every level the download reads has DriverData + Data */
   int have_pixels;    /* ... and holds texels (fxst_level.texels) */
   int lodblend;       /* ti->LODblend */
   int needs_rescale;  /* fxTexValidate's big-texture hack would fire */
   int two_tmus;       /* fxMesa->haveTwoTMUs */
   int uma;            /* fxMesa->HaveTexUma: one pool (TMU0's) for both TMUs */
   unsigned int size;  /* grTexTextureMemRequired(GR_MIPMAPLEVELMASK_BOTH) */
   unsigned int room0; /* largest free range in TMU0's pool */
   unsigned int room1; /* largest free range in TMU1's pool (unused with UMA) */
} fxst_eager_in;

enum {
   FXST_EAGER_TMU0       =   0,   /* download into FX_TMU0 now */
   FXST_EAGER_TMU1       =   1,   /* download into FX_TMU1 now */
   FXST_EAGER_OFF        =  -1,
   FXST_EAGER_TARGET     =  -2,
   FXST_EAGER_RESIDENT   =  -3,
   FXST_EAGER_NOPIXELS   =  -4,
   FXST_EAGER_GENMIP     =  -5,
   FXST_EAGER_INCOMPLETE =  -6,
   FXST_EAGER_LEVELS     =  -7,
   FXST_EAGER_SPLIT      =  -8,
   FXST_EAGER_RESCALE    =  -9,
   FXST_EAGER_NOROOM     = -10,
   FXST_EAGER_NREASON    =  11    /* -1 .. -10, plus slot 0 for "loaded" */
};

/* one mipmap level, as fxsetup.c reads it from tObj->Image[0][l] */
typedef struct {
   int present;        /* tObj->Image[0][l] != NULL */
   int driver_data;    /* its DriverData (tfxMipMapLevel) != NULL */
   int data;           /* its Data (the texel storage) != NULL */
   int texels;         /* tfxMipMapLevel.fxstTexels: the storage holds texels */
   int width, height;  /* tfxMipMapLevel width / height (the stored size) */
   int max_log2;       /* gl_texture_image MaxLog2 */
} fxst_level;

/* Fills in->levels_ok, in->have_pixels and in->needs_rescale from the levels
 * fxTexValidate and fxTMMoveInTM_NoLock read: minl = base (BaseLevel), maxl =
 * MIN2(max_level, Image[0][0]->MaxLog2) - level 0's, as fxTexValidate does -
 * every level minl..maxl when the min filter mipmaps, else minl alone.
 * max_lod = fxMesa->textureMaxLod; rescale_hack = FX_RESCALE_BIG_TEXURES_HACK. */
static __inline void
fxst_eager_levels(fxst_eager_in *in, const fxst_level *lv, int nlv,
                  int base, int max_level, int mip, int max_lod, int rescale_hack)
{
   int maxl, last, l;

   in->levels_ok = in->have_pixels = in->needs_rescale = 0;
   if (nlv <= 0 || base < 0 || base >= nlv || !lv[0].present)
      return;
   maxl = (max_level < lv[0].max_log2) ? max_level : lv[0].max_log2;
   last = mip ? maxl : base;
   if (last < base || last >= nlv)
      return;
   for (l = base; l <= last; l++)
      if (!lv[l].present || !lv[l].driver_data || !lv[l].data)
         return;
   in->levels_ok = 1;
   in->have_pixels = 1;
   for (l = base; l <= last; l++)
      if (!lv[l].texels)
         in->have_pixels = 0;
   if (rescale_hack && max_lod >= 0 && max_lod < 30) {
      if (!mip)
         in->needs_rescale = (lv[base].width > (1 << max_lod) ||
                              lv[base].height > (1 << max_lod));
      else
         in->needs_rescale = (maxl - base > max_lod);
   }
}

/* everything but the room: decided before the texture is validated */
static __inline int
fxst_eager_gate(const fxst_eager_in *in)
{
   if (!in->on)            return FXST_EAGER_OFF;
   if (!in->target_ok)     return FXST_EAGER_TARGET;
   if (in->resident)       return FXST_EAGER_RESIDENT;
   if (in->genmip)         return FXST_EAGER_GENMIP;
   if (!in->complete)      return FXST_EAGER_INCOMPLETE;
   if (!in->levels_ok)     return FXST_EAGER_LEVELS;
   if (!in->have_pixels)   return FXST_EAGER_NOPIXELS;
   if (in->lodblend)       return FXST_EAGER_SPLIT;
   if (in->needs_rescale)  return FXST_EAGER_RESCALE;
   return 0;
}

/* the full decision: FXST_EAGER_TMU0 / FXST_EAGER_TMU1, or why not */
static __inline int
fxst_eager_where(const fxst_eager_in *in)
{
   int g = fxst_eager_gate(in);
   if (g < 0)
      return g;
   if (in->size == 0)
      return FXST_EAGER_LEVELS;
   if (in->room0 >= in->size)
      return FXST_EAGER_TMU0;
   if (in->two_tmus && !in->uma && in->room1 >= in->size)
      return FXST_EAGER_TMU1;
   return FXST_EAGER_NOROOM;
}

#endif /* FXSTATETEX_H */
