/*
 * fxubcol.h - [retro3dfx 0.1.104] RETROGL_UBCOLOR: a vertex colour array of
 * GL_UNSIGNED_BYTE goes into the Glide vertex as its own bytes. On by default
 * since 0.1.104 (0.1.103-ubcolor1 was the opt-in candidate, measured on the
 * V5 6000 2026-12-20: Quake III +2.8 %, RtCW +2.9 % at 1024x768x16 and +4.7 %
 * at 640x480, Serious Sam TSE about +1.5 %, DOOM 3 and Quake II unchanged, the
 * same pixels - retro-agent vcr-kmd/evidence/perf_1220/ubcolor).
 *
 * Without it, _tnl_vb_bind_arrays (tnl/t_array_import.c) converts every
 * colour of every draw to four floats (math/m_translate.c
 * trans_4_GLubyte_4f_raw, b / 255.0f), and the emit (fxvbtmp.h) packs each
 * float back into a byte (fx_pack_ub, f * 255 + 0.5). For Quake III-engine
 * games, which hand every draw a GL_UNSIGNED_BYTE RGBA array, that round trip
 * was about 3 % of a Return to Castle Wolfenstein frame on the V5 6000
 * (retro-agent vcr-kmd/evidence/perf_1219/cull, prof_c16_ref:
 * trans_4_GLubyte_4f_raw 2.4 %, plus four packs a vertex in emit_wgt0*).
 * It gives back the byte it started from for all 256 values, so the bytes can
 * be copied instead (retro-agent tests/native/test_icd_ubcolor.c checks all
 * 256 against this file's pack).
 *
 * With the switch on, _tnl_vb_bind_arrays leaves such an array unconverted and
 * records it in the vertex buffer (VB->ColorUB). The float copy is still made
 * whenever anything but this driver's emit could read the colours: the driver
 * says, just before the pipeline runs (fxtris.c fxRunPipeline), whether this
 * draw is one where only the emit reads them (fxubcol_accept below), and
 * _tnl_run_pipeline (tnl/t_pipeline.c) makes the floats when it was not said.
 * The emit takes the bytes only while VB->ColorPtr[0] is still the vector the
 * deferral left there: a stage that replaced it (lighting, DOOM 3's vertex
 * term) is read as before.
 *
 * Needs fxdoom3.h first (fxdm_onoff); fxdrv.h includes it right after. No
 * #include of its own, so the native test compiles exactly this file.
 */
#ifndef FXUBCOL_H
#define FXUBCOL_H

/* RETROGL_UBCOLOR: unset or an on word = on (0.1.104's default); 0 or an off
 * word = off (the float round trip, as 0.1.100); anything else is on and named
 * in the log (fxdm_onoff's rule: an unknown value is the default). */
static __inline int
fxubcol_mode(const char *e, int *known)
{
   return fxdm_onoff(e, known) == FXDM_ON;
}

/* What the decision reads, gathered by fxRunPipeline from the validated
 * state of this draw. */
typedef struct {
   int on;          /* RETROGL_UBCOLOR */
   int packed;      /* FX_PACKEDCOLOR: the emit writes pargb bytes */
   int fallback;    /* fxMesa->fallback: swrast_setup reads the floats */
   int lighting;    /* ctx->Light.Enabled: the lighting stage reads them (ColorMaterial) and replaces them */
   int vprogram;    /* ctx->VertexProgram._Enabled: the program stage reads them */
   int render;      /* ctx->RenderMode == GL_RENDER (feedback and select read the floats) */
   int d3state;     /* fxMesa->d3state: FXD3S_NONE (0) is the only state whose render start does not read them */
} fxubcol_facts;

/* Only the emit reads the colours of this draw: the bytes may stand in for
 * the floats. */
static __inline int
fxubcol_accept(const fxubcol_facts *f)
{
   return f->on && f->packed && !f->fallback && !f->lighting && !f->vprogram
       && f->render && f->d3state == 0;
}

/* One vertex's colour bytes (GL order R, G, B[, A]) into the Glide vertex's
 * packed colour (pargb[0] = B, [1] = G, [2] = R, [3] = A - what the emit's
 * FX_PACK_UBYTE lines write). A 3-component array has an alpha of 255, as the
 * emit gives one. */
static __inline void
fxubcol_pack(unsigned char pargb[4], const unsigned char *c, unsigned size)
{
   pargb[2] = c[0];
   pargb[1] = c[1];
   pargb[0] = c[2];
   pargb[3] = size == 4 ? c[3] : 255;
}

#endif /* FXUBCOL_H */
