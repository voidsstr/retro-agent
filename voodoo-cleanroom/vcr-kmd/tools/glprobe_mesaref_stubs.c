/*
 * glprobe_mesaref_stubs.c - compiled INTO the Mesa 6.2.2 software reference that
 * tools/glprobe_mesaref.sh builds from our ICD's fork (the GDI opengl32 of its
 * Makefile.mgw, no FX), and into nothing that is deployed. It changes nothing
 * the renderer does; it supplies what the fork's core expects from the Glide
 * driver this build leaves out:
 *
 *   - the profiling counters tnl/t_vtx_api.c counts into (their home is
 *     drivers/glide/fxprof.c): fxp_enabled stays 0, so they stay off;
 *   - tnl/t_array_api.c's RETROGL_TNL_COMPACT word. The fx driver sets
 *     tnl_compact_mode at its first board open (fxsetup.c, fxdm_onoff); here it
 *     is read when the DLL loads: "0" / "off" / "none" off, "1" / "on" on, unset
 *     or anything else leaves the core's own -1 (on) - so glprobe_mesaref.sh can
 *     draw the same scenes with the compaction off and on;
 *   - a count of the tnl pipeline RUNS (below), the DOT3 bump runs apart;
 *   - and, when the DLL unloads, what the compaction did - tnl_compact_n[] - and
 *     those run counts into the file GLPROBE_MESAREF_STATS names (one line), so
 *     the script can tell that the two compaction arms really took different
 *     paths before it holds their frames equal, and that each DOT3 test drew
 *     the pipeline runs it means to.
 *
 * THE RUN COUNT. Our ICD gives a DOT3 bump draw ONE palette per pipeline run
 * (fxvb.c fxCheckTexSizes -> fxsetup.c fxd3PaletteForDraw: the light texel at
 * the mean of the run's unit-1 vectors), so what a "draw" is decides what the
 * card shows: sixteen glBegin/glEnd cells with no state change between them
 * are ONE run in this core (t_vtx_api.c, up to TNL_MAX_PRIM primitives a
 * buffer) and get one palette for sixteen lights. The make line links with
 * -Wl,--wrap=_tnl_run_pipeline, so the one reference to it outside t_pipeline.c
 * - wmesa.c's tnl->Driver.RunPipeline = _tnl_run_pipeline, through which every
 * draw path runs (t_vtx_exec.c, t_array_api.c, t_save_playback.c) - lands in
 * __wrap__tnl_run_pipeline below, which counts and calls the real one. A LINK
 * option: no source of the fork's core is changed. A run is a DOT3 bump run
 * when unit 1 is a cube map through COMBINE DOT3_RGBA - DOOM 3's bump pass
 * (unit 0 the normal map, unit 1 DOT3_RGBA(cube, PREVIOUS)), the draws the ICD
 * palettizes; its vertex and primitive counts are kept too.
 */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "glheader.h"
#include "context.h"
#include "mtypes.h"
#include "tnl/t_context.h"

unsigned long fxp_fixup, fxp_choose, fxp_begins, fxp_vsize;
unsigned long long fxp_imm_cycles;
int fxp_enabled;

extern int tnl_compact_mode;
extern unsigned long tnl_compact_n[5], tnl_compact_idx, tnl_compact_uniq, tnl_compact_range;

/* the word, blanks around it ignored, any case */
static int word_is(const char *v, const char *w)
{
    size_t n = strlen(w);
    while (*v == ' ' || *v == '\t')
        v++;
    if (_strnicmp(v, w, n))
        return 0;
    v += n;
    while (*v == ' ' || *v == '\t')
        v++;
    return *v == 0;
}

__attribute__((constructor)) static void mesaref_load(void)
{
    const char *e = getenv("RETROGL_TNL_COMPACT");
    if (!e)
        return;
    if (word_is(e, "0") || word_is(e, "off") || word_is(e, "none"))
        tnl_compact_mode = 0;
    else if (word_is(e, "1") || word_is(e, "on"))
        tnl_compact_mode = 1;
}

/* ---- the pipeline runs (-Wl,--wrap=_tnl_run_pipeline) ---------------------------------- */
extern void __real__tnl_run_pipeline(GLcontext *ctx);

static unsigned long g_runs, g_dot3_runs, g_dot3_verts, g_dot3_verts_min = ~0ul, g_dot3_verts_max,
                     g_dot3_prims_max;

/* DOOM 3's bump pass, as the ICD's emulation classifies it: unit 1 a cube map
 * through COMBINE, its RGB function DOT3_RGBA (ARB or EXT token) */
static int dot3_bump_state(const GLcontext *ctx)
{
    const struct gl_texture_unit *u = &ctx->Texture.Unit[1];
    return (u->_ReallyEnabled & TEXTURE_CUBE_BIT) && u->EnvMode == GL_COMBINE_EXT &&
           (u->Combine.ModeRGB == GL_DOT3_RGBA_ARB || u->Combine.ModeRGB == GL_DOT3_RGBA_EXT);
}

void __wrap__tnl_run_pipeline(GLcontext *ctx)
{
    const struct vertex_buffer *vb = &TNL_CONTEXT(ctx)->vb;
    g_runs++;
    if (dot3_bump_state(ctx)) {
        g_dot3_runs++;
        g_dot3_verts += vb->Count;
        if (vb->Count < g_dot3_verts_min)
            g_dot3_verts_min = vb->Count;
        if (vb->Count > g_dot3_verts_max)
            g_dot3_verts_max = vb->Count;
        if (vb->PrimitiveCount > g_dot3_prims_max)
            g_dot3_prims_max = vb->PrimitiveCount;
    }
    __real__tnl_run_pipeline(ctx);
}

__attribute__((destructor)) static void mesaref_unload(void)
{
    const char *path = getenv("GLPROBE_MESAREF_STATS");
    char line[512];
    HANDLE f;
    DWORD put;
    int n;
    if (!path || !*path)
        return;
    n = _snprintf(line, sizeof line - 1,
                  "tnl_compact mode=%d range=%lu rebase=%lu gather=%lu loopback=%lu chunks=%lu "
                  "indices=%lu unique=%lu runs=%lu dot3_runs=%lu dot3_verts=%lu dot3_verts_min=%lu "
                  "dot3_verts_max=%lu dot3_prims_max=%lu\r\n", tnl_compact_mode, tnl_compact_n[0],
                  tnl_compact_n[1], tnl_compact_n[2], tnl_compact_n[3], tnl_compact_n[4],
                  tnl_compact_idx, tnl_compact_uniq, g_runs, g_dot3_runs, g_dot3_verts,
                  g_dot3_runs ? g_dot3_verts_min : 0ul, g_dot3_verts_max, g_dot3_prims_max);
    if (n < 0)
        return;
    f = CreateFileA(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f == INVALID_HANDLE_VALUE)
        return;
    WriteFile(f, line, (DWORD)n, &put, NULL);
    CloseHandle(f);
}
