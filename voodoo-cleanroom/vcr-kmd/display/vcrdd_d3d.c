/*
 * vcrdd_d3d.c - the Direct3D HAL (DX7-level NT DDI) on the Voodoo 3D engine.
 *
 * Shape: a DX7 "DrawPrimitives2" driver without transform and lighting. The
 * runtime transforms, lights and clips; everything reaching us is
 * pre-transformed vertices (D3DFVF_XYZRHW) and the command stream that draws
 * them. The pieces:
 *
 *   registration  DD_HALINFO's D3D global data (the DX5 caps) and callbacks;
 *                 GetDriverInfo answers GUID_D3DCallbacks3 (DrawPrimitives2,
 *                 Clear2), GUID_D3DExtendedCaps, GUID_ZPixelFormats and
 *                 GUID_Miscellaneous2Callbacks (CreateSurfaceEx - how DX7
 *                 names surfaces by handle - GetDriverState, DestroyDDLocal).
 *   contexts      ContextCreate/Destroy(All): a render target, a Z buffer and
 *                 the state the command stream sets.
 *   surfaces      a (DirectDraw local, handle) -> surface table, filled by
 *                 CreateSurfaceEx and emptied by DestroySurface/DestroyDDLocal.
 *   DP2           every DX7 opcode is parsed (so the walk never loses its
 *                 place); state, triangles, clears, TEXBLT and render-target
 *                 switches are executed, the rest is skipped by its size or
 *                 handed to the runtime's parse-unknown callback.
 *   state         D3D render and texture-stage state -> fbzColorPath, fbzMode,
 *                 alphaMode, textureMode, tLOD, texBaseAddr (integer only here;
 *                 the register writer vcrdd_3d.c owns the floats).
 *
 * Every walk is bounds-checked against the command length and the vertex
 * count: a malformed stream stops the walk, it never reads past a buffer.
 * The runtime's buffers are system-memory surfaces of the calling process,
 * locked by dxg for the duration of the call.
 */
/* the DX7 DDI: the D3D headers hide its records below this version */
#define DIRECT3D_VERSION 0x0700
#include "vcrdd.h"

#ifdef VCR_HAVE_DDI
#include <d3dnthal.h>
#include "vcrdd_3d.h"
#include "../include/vcr_texlod.h"
#include "../include/vcr_fog.h"
#include "../include/vcr_fifoguard.h"  /* the stale command FIFO guard (G01) */
#include "../include/vcr_3dseq.h"      /* the Direct3D baseline's residue rule (G03) */
#include "../include/vcr_legacyrs.h"
#include "../include/vcr_tiledrt.h"     /* tiled render targets (D3DFeat bit 0) */
#include "../include/vcr_vtxplan.h"     /* what a vertex carries (D3DFastSetup bits 0, 4) */
#include "../include/vcr_htab.h"        /* the surface names (handle_set/get/forget) */
#include "../include/vcr_3dstrip.h"     /* G49's strip and fan planner: the census's shadow */

/* the DX5 execute buffer's last instruction (d3dtypes.h D3DOP_EXIT) */
#define VCR_D3DOP_EXIT 11

#define MAX_CTX         32
#define HANDLES_BASE    4096            /* the static first table (power of two) */
#define HANDLES_MAX     65536           /* growth stops here: 768 KB of session pool */
#define TEXREFUSE_LOGGED 32             /* "texture N refused" lines per context */
#define RS_MAX          256
#define TSS_MAX         32

typedef struct vcr_d3dctx {
    ULONG               in_use;
    VCR_PDEV           *pd;
    PDD_DIRECTDRAW_LOCAL ddlcl;
    DWORD               pid;
    PDD_SURFACE_LOCAL   rt, zb;
    DWORD               rs[RS_MAX];
    DWORD               tss[TSS_MAX];   /* stage 0 */
    DWORD               tex_handle;     /* stage 0 texture */
    DWORD               tss1[TSS_MAX];  /* stage 1 (the second TMU) */
    DWORD               tex_handle1;
    DWORD               tex_refused;    /* last handle logged as unusable */
    ULONG               tex_refusals;   /* refusals seen (logged: the first TEXREFUSE_LOGGED) */
    DWORD               mip_logged;
    PDD_SURFACE_LOCAL   tex_surf0, tex_surf1;   /* the bound textures, for the dirty check */
    ULONG               tex_writes_seen;
    ULONG               fog_vertex;     /* vertex fog: needs the specular colour */
    ULONG               dirty;
    vcr3d_regs          regs;
    vcr3d_target        target;
    ULONG               target_why;     /* VCR_RT_WHY_* when target_of left it empty */
    ULONG               lab[14];        /* the tiled buffer lab (vcrdd_lab.c): what this context logged */
    ULONG               tex_w, tex_h, tex_ok;     /* TMU0's texture */
    ULONG               tex1_w, tex1_h;            /* TMU1's, with two stages */
    PVOID               fpu;            /* EngSaveFloatingPointState buffer */
    ULONG               tris, clears, dp2s, unparsed, tex_flushes;
    ULONG               combo_seen[64], combos;     /* log_combo: what was logged */
    /* the stale command FIFO guard (G01): the engine resets this context has
     * re-sent its state after (g_vcr_eng_resets), the calls it skipped
     * because a Glide command FIFO stayed on, and whether that was logged */
    ULONG               eng_resets_seen, fifo_skipped, fifo_logged;
    /* the Direct3D baseline (G03, baseline()): the baselines this context's
     * calls wrote, and whether its first one read the residue (once) */
    ULONG               baselines, residue_read;
    /* the vertex transport (Diag\\D3DFastSetup, G48/G58; fast_log()): the
     * setup dwords its triangles' vertices really wrote (payload(),
     * saturating) and the PDEV's FIFO counters (pd->cr) when it was created,
     * so its context-gone lines say what THIS context cost */
    ULONG               payload;
    ULONG               cr_reads0, cr_waits0, cr_entries0, cr_misses0;
    /* G49's census (always on, log only; census_log, 513 what 45-50): per DP2
     * drawing family (VCR_CS_*, 8 of them) its commands and the triangles
     * that reached the chip; what the strip and fan planner, run in SHADOW,
     * would have sent - part A (st_*: explicit strips and fans) and part B
     * (au_*: autostripped indexed lists); and how often prepare() sent target
     * + state (G53): the first time in a DP2 call, or again within it.
     * Saturating, so hours of play stay a lower bound, never a wrap */
    ULONG               cs_cmds[8], cs_tris[8];
    ULONG               st_prims, st_tris, st_verts, st_modes, st_ref_state, st_ref_range;
    ULONG               au_tris, au_start, au_cont, au_modes, au_cull, au_refused;
    ULONG               cs_first, cs_mid;
    /* G49 part A on the chip (Diag\D3DFastSetup bit 2; strip_a): what it
     * SENT - primitives, triangles, vertices (3 a START, 1 a CONT) and the
     * S/W guard's trips - for 513 what 51. Saturating, zero unarmed */
    ULONG               st_live_prims, st_live_tris, st_live_verts, st_live_trips;
    /* G49 part B on the chip (Diag\D3DFastSetup bit 3; strip_b): what it
     * SENT - lists, triangles, vertices (3 a START, 1 a CONT) and the S/W
     * guard's trips - for 513 what 53. Saturating, zero unarmed */
    ULONG               au_live_prims, au_live_tris, au_live_verts, au_live_trips;
} vcr_d3dctx;

static vcr_d3dctx g_ctx[MAX_CTX];
static ULONG g_tex_writes;              /* textures written since boot (VcrDdD3dTexWritten) */
static vcr_hent g_h_base[HANDLES_BASE];  /* the surface names, until they outgrow it */
static vcr_htab g_h;                     /* zero until the first name (ht()) */
static PFND3DNTPARSEUNKNOWNCOMMAND g_parse_unknown;
static ULONG g_fpu_size;

/* ---- surfaces by handle ------------------------------------------------------------- */

/* The runtime's names for surfaces (vcr_htab.h). The table starts in
 * g_h_base and doubles into session pool past half full, up to HANDLES_MAX:
 * Counter-Strike: Source on de_dust2 names more than 6,000 surfaces, and the
 * old fixed 4096 slots drew its world white (2026-12-23). Every caller runs
 * under the DirectDraw lock, as the old table's did */
static void *h_alloc(vcr_u32 bytes, void *ctx)
{
    (void)ctx;
    return EngAllocMem(FL_ZERO_MEMORY, bytes, VCRDD_TAG);
}

static void h_free(void *p, void *ctx)
{
    (void)ctx;
    EngFreeMem(p);
}

static vcr_htab *ht(void)
{
    if (!g_h.e)
        vcr_htab_init(&g_h, g_h_base, HANDLES_BASE, HANDLES_MAX, h_alloc, h_free, NULL);
    return &g_h;
}

/* how the counters moved: growth (41), a growth the pool refused (42) and a
 * full table (9), the last two at 1, 2, 4, 8... so a pool that stays empty
 * cannot flood the ring */
static void handle_log(const vcr_htab *t, DWORD h, ULONG cap, ULONG failed, ULONG refused)
{
    if (t->cap != cap)
        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 41, h, t->cap, t->live,
              "surface handle table grew to %u slots (%u live)", t->cap, t->live);
    if (t->grow_failed != failed && !(t->grow_failed & (t->grow_failed - 1)))
        VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 42, h, t->cap, t->grow_failed,
              "surface handle table could not grow past %u slots (%u failed)", t->cap,
              t->grow_failed);
    if (t->refused != refused && !(t->refused & (t->refused - 1)))
        VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 9, h, t->cap, t->refused,
              "surface handle table full: %u slots, handle %u refused (%u so far)", t->cap, h,
              t->refused);
}

static void handle_set(PDD_DIRECTDRAW_LOCAL l, DWORD h, PDD_SURFACE_LOCAL s)
{
    vcr_htab *t = ht();
    ULONG cap = t->cap, failed = t->grow_failed, refused = t->refused;
    vcr_htab_set(t, l, h, s);
    handle_log(t, h, cap, failed, refused);
}

static PDD_SURFACE_LOCAL handle_get(PDD_DIRECTDRAW_LOCAL l, DWORD h)
{
    return (PDD_SURFACE_LOCAL)vcr_htab_get(ht(), l, h);
}

/* forget a whole DirectDraw local (l), or one surface (s): by its own handle,
 * as the runtime named it (one run of the table), and by a sweep of the whole
 * table only when that found nothing - so no name can outlive its surface */
static ULONG handle_forget(PDD_DIRECTDRAW_LOCAL l, PDD_SURFACE_LOCAL s)
{
    vcr_htab *t = ht();
    ULONG n;
    if (l)
        return vcr_htab_remove_if(t, l, NULL);
    if (!s)
        return 0;
    n = s->lpSurfMore && s->lpSurfMore->dwSurfaceHandle
            ? vcr_htab_remove(t, s->lpSurfMore->dwSurfaceHandle, s) : 0;
    return n ? n : vcr_htab_remove_if(t, NULL, s);
}

/* A context keeps its bound textures' surfaces (tex_surf0/1) for prepare()'s
 * flush, which runs BEFORE compute_regs looks the handles up again when the
 * context is not dirty. A surface that leaves the table must leave every
 * context too, or that flush reads and WRITES (dwReserved1) a freed surface in
 * session pool (G42 Fix 1; the 2026-12-23 table makes every texture of a big
 * map bindable). Drop the pointer and recompute: the lookup then finds what
 * the handle names now, or nothing. */
static void ctx_texture_gone(PDD_SURFACE_LOCAL s)
{
    ULONG i;
    for (i = 0; i < MAX_CTX; i++) {
        vcr_d3dctx *c = &g_ctx[i];
        if (!c->in_use)
            continue;
        if (c->tex_surf0 == s) {
            c->tex_surf0 = NULL;
            c->dirty = 1;
        }
        if (c->tex_surf1 == s) {
            c->tex_surf1 = NULL;
            c->dirty = 1;
        }
    }
}

/* CreateSurfaceEx named handle h of local l again, or announced it gone: a
 * context with h bound recomputes before its next flush and draw, so both
 * follow the surface the handle names now and never the one it named when
 * the state was last computed (G42 Fix 2) */
static void ctx_handle_changed(PDD_DIRECTDRAW_LOCAL l, DWORD h)
{
    ULONG i;
    for (i = 0; i < MAX_CTX; i++) {
        vcr_d3dctx *c = &g_ctx[i];
        if (c->in_use && c->ddlcl == l && (c->tex_handle == h || c->tex_handle1 == h))
            c->dirty = 1;
    }
}

void VcrDdD3dSurfaceGone(PDD_SURFACE_LOCAL s)
{
    ULONG i;
    for (i = 0; i < MAX_CTX; i++) {
        if (!g_ctx[i].in_use)
            continue;
        if (g_ctx[i].rt == s)
            g_ctx[i].rt = NULL;
        if (g_ctx[i].zb == s)
            g_ctx[i].zb = NULL;
    }
    ctx_texture_gone(s);
    handle_forget(NULL, s);
}

/* does the surface carry its own pixel format? On NT DDRAWISURF_HASPIXELFORMAT
 * is NOT set on a Direct3D texture whose ddpfSurface is filled in (measured
 * on the 86Box Voodoo3: a 64x64 R5G6B5 managed texture, dwFlags 0) - the
 * format itself is the evidence */
static int has_pixfmt(PDD_SURFACE_LOCAL s)
{
    return (s->dwFlags & DDRAWISURF_HASPIXELFORMAT) || s->lpGbl->ddpfSurface.dwRGBBitCount;
}

static ULONG surf_bpp(VCR_PDEV *pd, PDD_SURFACE_LOCAL s)
{
    if (has_pixfmt(s))
        return s->lpGbl->ddpfSurface.dwRGBBitCount;
    return pd->bpp;
}

static int in_vidmem(PDD_SURFACE_LOCAL s)
{
    return s && s->lpGbl && !(s->ddsCaps.dwCaps & DDSCAPS_SYSTEMMEMORY);
}

/* a Z buffer's bits a pixel: its pixel format, else its pitch (bytes a row
 * over the width) - the storage size is what the aux buffer must match */
static ULONG surf_zbits(PDD_SURFACE_LOCAL z)
{
    if (!z || !z->lpGbl)
        return 0;
    if (z->lpGbl->ddpfSurface.dwZBufferBitDepth)
        return z->lpGbl->ddpfSurface.dwZBufferBitDepth;
    if (z->lpGbl->wWidth && (ULONG)z->lpGbl->lPitch >= 4u * z->lpGbl->wWidth)
        return 32;
    return 16;
}

/* ---- mipmap chains ------------------------------------------------------------------------
 * The TMU finds level n of a texture by adding the sizes of the levels above
 * it to the base, so a chain must be ONE block with its levels packed back to
 * back - the runtime would place every level separately. So the driver
 * allocates a chain itself, from DirectDraw's own heap (HeapVidMemAllocAligned
 * on the VIDEOMEMORY entry the heap was built in), and frees it in
 * DestroySurface. The surface-local dwReserved1 marks what is ours. */

/* DD_SURFACE_LOCAL.dwReserved1 (the display driver's): a magic in the top
 * half, flags below. */
#define SF_MAGIC    0x76630000u         /* 'vc' */
#define SF_MIP_TOP  0x1u                /* the level that owns the block */
#define SF_MIP_LVL  0x2u                /* a level inside someone's block */
#define SF_DIRTY    0x4u                /* the CPU wrote it since the TMU last looked */
#define SF_IS(s, f) (((s)->dwReserved1 & 0xffff0000u) == SF_MAGIC && ((s)->dwReserved1 & (f)))
#define MIP_TOP     (SF_MAGIC | SF_MIP_TOP)
#define MIP_LEVEL   (SF_MAGIC | SF_MIP_LVL)

typedef struct { DWORD dwStartAlignment, dwPitchAlignment, dwFlags, dwReserved2; } vcr_surfalign;
FLATPTR APIENTRY HeapVidMemAllocAligned(VIDEOMEMORY *vm, DWORD w, DWORD h, vcr_surfalign *a,
                                        LONG *pitch);
void APIENTRY VidMemFree(PVOID heap, FLATPTR ptr);

static ULONG big_side(ULONG w, ULONG h)
{
    return w > h ? w : h;
}

static ULONG ilog2(ULONG v)
{
    ULONG l = 0;
    while (v > 1) {
        v >>= 1;
        l++;
    }
    return l;
}

/* bytes before level k of a w x h 16 bpp chain (levels shrink to 1 x 1) */
static ULONG mip_offset(ULONG w, ULONG h, ULONG k)
{
    ULONG off = 0, i;
    for (i = 0; i < k; i++) {
        ULONG lw = w >> i, lh = h >> i;
        off += (lw ? lw : 1) * (lh ? lh : 1) * 2;
    }
    return off;
}

/* ---- the VSA-100 texture path (Diag\\D3DBigTex, include/vcr_texlod.h) ------------------
 * Reached only with pd->tex_ext - a VSA-100 whose miniport armed one of the
 * three bits. Without it (the default, and every Banshee/Voodoo3) the
 * functions above and tex_view below are the texture path, unchanged:
 *   bit 0  textures wider than 256, up to 2048 (tLOD TBIG);
 *   bit 1  DXT1/DXT3/DXT5 - FOURCC surfaces DirectDraw allocates as blocks we
 *          size, the TMU's compressed formats (textureMode bit 31);
 *   bit 2  A8R8G8B8 (ARGB8888, format 15).
 * Any of them gives texBaseAddr its whole 26 bits: on a 64 MB VSA-100 a
 * texture above 16 MB is otherwise sampled 16 MB lower. */

#define FCC(a, b, c, d) ((DWORD)(UCHAR)(a) | ((DWORD)(UCHAR)(b) << 8) | \
                         ((DWORD)(UCHAR)(c) << 16) | ((DWORD)(UCHAR)(d) << 24))
#define FCC_DXT1        FCC('D', 'X', 'T', '1')
#define FCC_DXT2        FCC('D', 'X', 'T', '2')
#define FCC_DXT3        FCC('D', 'X', 'T', '3')
#define FCC_DXT4        FCC('D', 'X', 'T', '4')
#define FCC_DXT5        FCC('D', 'X', 'T', '5')

/* DXT2 and DXT4 are DXT3's and DXT5's blocks with premultiplied colour - the
 * same bits, the same hardware formats (h5 h3defs.h: format 2 = DXT2/3, 3 =
 * DXT4/5). Halo 1.10 stores its compressed alpha textures as DXT2/DXT4
 * (halo.exe 0x65e040), and with only DXT1/3/5 listed they came back NULL and
 * its menu drew white (.124, 2026-09-28). 0 = not a DXT code, else the
 * TF_CMP_* the TMU is given. */
static ULONG dxt_class(DWORD fcc)
{
    return fcc == FCC_DXT1 ? TF_CMP_DXT1
         : fcc == FCC_DXT2 || fcc == FCC_DXT3 ? TF_CMP_DXT23
         : fcc == FCC_DXT4 || fcc == FCC_DXT5 ? TF_CMP_DXT45 : 0;
}
#define KIND_NONE       0xffu
#define TMFMT_NONE      0xffffffffu

/* a surface's FOURCC, 0 for none */
static DWORD surf_fcc(PDD_SURFACE_LOCAL s)
{
    return s && s->lpGbl && (s->lpGbl->ddpfSurface.dwFlags & DDPF_FOURCC) ?
           s->lpGbl->ddpfSurface.dwFourCC : 0;
}

int VcrDdD3dIsFourCC(PDD_SURFACE_LOCAL s)
{
    return surf_fcc(s) != 0;
}

/* the storage (VCR_TEXK_*) of a texture format on this PDEV: KIND_NONE for a
 * format the armed bits do not offer */
static ULONG pf_kind(VCR_PDEV *pd, const DDPIXELFORMAT *pf)
{
    if (pf->dwFlags & DDPF_FOURCC) {
        if (!pd->tex_dxt)
            return KIND_NONE;
        if (pf->dwFourCC == FCC_DXT1)
            return VCR_TEXK_DXT1;
        if (dxt_class(pf->dwFourCC))
            return VCR_TEXK_DXT35;
        return KIND_NONE;
    }
    if (pf->dwRGBBitCount == 16)
        return VCR_TEXK_RGB16;
    if (pf->dwRGBBitCount == 32 && pd->tex_32)
        return VCR_TEXK_ARGB32;
    return KIND_NONE;
}

/* textureMode's format bits (and the compressed bit) for a format of a kind */
static ULONG pf_tmfmt(const DDPIXELFORMAT *pf, ULONG kind)
{
    switch (kind) {
    case VCR_TEXK_RGB16:
        return pf->dwRBitMask == 0xf800 ? TM_FORMAT(TF_RGB565)
             : pf->dwRBitMask == 0x7c00 ? TM_FORMAT(TF_ARGB1555)
             : pf->dwRBitMask == 0x0f00 ? TM_FORMAT(TF_ARGB4444) : TMFMT_NONE;
    case VCR_TEXK_ARGB32:
        return pf->dwRBitMask == 0x00ff0000 && pf->dwRGBAlphaBitMask == 0xff000000u ?
               TM_FORMAT(TF_ARGB8888) : TMFMT_NONE;
    case VCR_TEXK_DXT1:
        return TM_COMPRESSED | TM_FORMAT(TF_CMP_DXT1);
    case VCR_TEXK_DXT35:
        return TM_COMPRESSED | TM_FORMAT(dxt_class(pf->dwFourCC));
    default:
        return TMFMT_NONE;
    }
}

static ULONG ext_flags(VCR_PDEV *pd)
{
    return VCR_TEXF_NAPALM | (pd->tex_big ? VCR_TEXF_BIG : 0);
}

/* a DXT level as D3D stores it: whole 4x4 blocks, row after row */
static ULONG dxt_block(DWORD fcc)
{
    return fcc == FCC_DXT1 ? 8 : 16;
}

static ULONG dxt_d3d_bytes(DWORD fcc, ULONG w, ULONG h)
{
    return ((w + 3) / 4) * ((h + 3) / 4) * dxt_block(fcc);
}

/* the TMU's view of a texture surface on this path: its storage, textureMode
 * format bits and layout (vcr_texlod_compute_ext). FALSE: not sampleable */
static BOOL ext_layout(VCR_PDEV *pd, PDD_SURFACE_LOCAL s, ULONG *kind, ULONG *tmfmt,
                       vcr_texlod_ext *t)
{
    DDPIXELFORMAT *pf;
    if (!in_vidmem(s) || (!has_pixfmt(s) && !surf_fcc(s)))
        return FALSE;
    pf = &s->lpGbl->ddpfSurface;
    *kind = pf_kind(pd, pf);
    if (*kind == KIND_NONE || (*tmfmt = pf_tmfmt(pf, *kind)) == TMFMT_NONE)
        return FALSE;
    return !vcr_texlod_compute_ext(s->lpGbl->wWidth, s->lpGbl->wHeight, *kind,
                                   (ULONG)s->lpGbl->lPitch, (ULONG)s->lpGbl->fpVidMem,
                                   ext_flags(pd), t);
}

/* a mipmap chain on this path: the Voodoo3 function's rules (one block, from
 * DirectDraw's heap, levels halving back to back), with the level sizes the
 * TMU walks for the storage - 16/32 bpp, or the compressed units */
static int mipchain_ext(VCR_PDEV *pd, PDD_CREATESURFACEDATA p)
{
    VIDEOMEMORY *vm = (VIDEOMEMORY *)pd->pvmList;
    PDD_SURFACE_LOCAL top;
    DDSURFACEDESC *sd = (DDSURFACEDESC *)p->lpDDSurfaceDesc;
    DDPIXELFORMAT pf;
    ULONG i, w0, h0, levels = 0, kind, total;
    FLATPTR base;
    vcr_surfalign al;
    vcr_texlod_ext t;
    LONG pitch = 0;
    if (!p->dwSCnt || !pd->pjRegs || !pd->g2d_ok || pd->d3d_disabled)
        return 0;
    top = p->lplpSList[0];
    /* Every texture, not only a mipmap chain: a single level is a chain of
     * one. DirectDraw's linear heap places a surface on a 4-byte boundary
     * (dwTextureAlign is not applied there), and texBaseAddr holds bits
     * 25:4 - a texture at ...4 is sampled from 4 bytes before it. On .124,
     * UT2003's single-level DXT5 font pages (0x91d6b4, 0x93d6b4) and a 1024x512
     * A8R8G8B8 drew as noise (2026-11-08); every chain this allocated was
     * aligned and drew right. A render-target texture keeps DirectDraw's
     * placement (its pitch follows the 3D target rules, not w x bytes). */
    if (!(top->ddsCaps.dwCaps & DDSCAPS_TEXTURE) ||
        (top->ddsCaps.dwCaps & (DDSCAPS_SYSTEMMEMORY | DDSCAPS_3DDEVICE)))
        return 0;
    /* The storage the chain is PACKED as must be the one every later reader
     * takes: ext_layout (sampling), texblt / texblt_dxt_level (the copies) and
     * the Blt guard all read the surface's OWN ddpfSurface (surf_fcc,
     * has_pixfmt). So that comes first; the CreateSurface descriptor only when
     * the surface carries no format of its own. A DXT chain created without
     * DDSD_PIXELFORMAT was packed from the desktop's depth - as R5G6B5 at 16
     * bpp, 2 bytes a 1x1 level - while TEXBLT copied whole 8/16-byte blocks
     * into it: past the end of the chain's block (integration review,
     * 2026-09-28). */
    if (top->lpGbl && ((top->lpGbl->ddpfSurface.dwFlags & DDPF_FOURCC) ||
                       top->lpGbl->ddpfSurface.dwRGBBitCount)) {
        pf = top->lpGbl->ddpfSurface;
    } else if (sd && (sd->dwFlags & DDSD_PIXELFORMAT)) {
        pf = sd->ddpfPixelFormat;
    } else {
        memset(&pf, 0, sizeof pf);              /* no format: the desktop's depth, as before */
        pf.dwFlags = DDPF_RGB;
        pf.dwRGBBitCount = pd->bpp;
    }
    kind = pf_kind(pd, &pf);
    w0 = top->lpGbl->wWidth;
    h0 = top->lpGbl->wHeight;
    if (kind == KIND_NONE ||
        vcr_texlod_compute_ext(w0, h0, kind, kind == VCR_TEXK_RGB16 ? w0 * 2 :
                               kind == VCR_TEXK_ARGB32 ? w0 * 4 : 0, 0, ext_flags(pd), &t))
        return 0;                       /* the chip cannot sample it: the runtime places it */
    if (!vm || !vm->lpHeap) {
        VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 10, (ULONG)(ULONG_PTR)vm, 0, 0,
              "mipmap chain: no DirectDraw heap to allocate from (list %p)", vm);
        return 0;
    }
    for (i = 0; i < p->dwSCnt; i++) {   /* every level must be a halving of the top */
        PDD_SURFACE_LOCAL s = p->lplpSList[i];
        ULONG k = ilog2(big_side(w0, h0)) - ilog2(big_side(s->lpGbl->wWidth, s->lpGbl->wHeight));
        ULONG ew = w0 >> k, eh = h0 >> k;
        if (s->lpGbl->wWidth != (ew ? ew : 1) || s->lpGbl->wHeight != (eh ? eh : 1) || k >= 12)
            return 0;
        /* ...and stored as the chain is packed: a level whose own FOURCC is
         * not the chain's would be copied block-wise into a slot sized for
         * another storage. Not placed here: the runtime places it. */
        if (surf_fcc(s) != ((pf.dwFlags & DDPF_FOURCC) ? pf.dwFourCC : 0))
            return 0;
        if (k + 1 > levels)
            levels = k + 1;
    }
    total = vcr_tex_chain_offset(kind, w0, h0, levels);
    memset(&al, 0, sizeof al);
    al.dwStartAlignment = 16;
    al.dwPitchAlignment = 16;
    base = HeapVidMemAllocAligned(vm, total, 1, &al, &pitch);
    if (!base) {
        VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 10, w0, h0, levels,
              "mipmap chain %ux%u x%u (%u bytes): out of video memory", w0, h0, levels, total);
        p->ddRVal = DDERR_OUTOFVIDEOMEMORY;
        return 1;
    }
    for (i = 0; i < p->dwSCnt; i++) {
        PDD_SURFACE_LOCAL s = p->lplpSList[i];
        ULONG k = ilog2(big_side(w0, h0)) - ilog2(big_side(s->lpGbl->wWidth, s->lpGbl->wHeight));
        ULONG w = s->lpGbl->wWidth, h = s->lpGbl->wHeight;
        s->lpGbl->fpVidMem = base + vcr_tex_chain_offset(kind, w0, h0, k);
        /* a compressed level's "pitch" is its linear size (DDSD_LINEARSIZE) */
        s->lpGbl->lPitch = (LONG)(kind == VCR_TEXK_RGB16 ? w * 2 : kind == VCR_TEXK_ARGB32 ? w * 4
                                  : dxt_d3d_bytes(pf.dwFourCC, w, h));
        s->lpGbl->dwReserved1 = (ULONG_PTR)vm->lpHeap;
        s->dwReserved1 = s == top ? MIP_TOP : MIP_LEVEL;
        s->ddsCaps.dwCaps = (s->ddsCaps.dwCaps & ~DDSCAPS_SYSTEMMEMORY) | DDSCAPS_VIDEOMEMORY |
                            DDSCAPS_LOCALVIDMEM;
    }
    VcrDd(VCR_LV_DEBUG, VCR_EV_DD_D3D, 20, (ULONG)base, (w0 << 16) | h0, (kind << 16) | levels,
          "mipmap chain %ux%u, %u levels, kind %u, %u bytes at %x (tbig %u)", w0, h0, levels,
          kind, total, (ULONG)base, t.tbig);
    p->ddRVal = DD_OK;
    return 1;
}

/* A compressed texture DirectDraw allocates (not a chain mipchain_ext took):
 * DirectDraw cannot size a FOURCC surface, so each one gets a linear block of
 * the larger of D3D's size and the TMU's (DDHAL_PLEASEALLOC_BLOCKSIZE,
 * dwBlockSizeY 1) and its linear size as the "pitch". The caller then returns
 * DDHAL_DRIVER_NOTHANDLED: DirectDraw's own heap does the allocation. */
int VcrDdD3dCreateTexSurface(VCR_PDEV *pd, PDD_CREATESURFACEDATA p)
{
    ULONG i, n = 0;
    if (!pd || !pd->tex_dxt || !p->dwSCnt)
        return 0;
    for (i = 0; i < p->dwSCnt; i++) {
        PDD_SURFACE_LOCAL s = p->lplpSList[i];
        DWORD fcc = surf_fcc(s);
        ULONG w, h, d3d, hw;
        if (!dxt_class(fcc) || (s->ddsCaps.dwCaps & DDSCAPS_SYSTEMMEMORY))
            continue;
        w = s->lpGbl->wWidth;
        h = s->lpGbl->wHeight;
        d3d = dxt_d3d_bytes(fcc, w, h);
        hw = vcr_tex_level_bytes(fcc == FCC_DXT1 ? VCR_TEXK_DXT1 : VCR_TEXK_DXT35, w, h);
        s->lpGbl->dwBlockSizeX = ((hw > d3d ? hw : d3d) + 15) & ~15u;
        s->lpGbl->dwBlockSizeY = 1;
        s->lpGbl->lPitch = (LONG)d3d;
        s->lpGbl->fpVidMem = DDHAL_PLEASEALLOC_BLOCKSIZE;
        n++;
        VcrDd(VCR_LV_DEBUG, VCR_EV_DD_D3D, 19, fcc, (w << 16) | h, s->lpGbl->dwBlockSizeX,
              "compressed texture %ux%u: %u bytes (DirectDraw allocates)", w, h,
              s->lpGbl->dwBlockSizeX);
    }
    if (!n)
        return 0;
    if (p->lpDDSurfaceDesc) {
        p->lpDDSurfaceDesc->lPitch = p->lplpSList[0]->lpGbl->lPitch;
        p->lpDDSurfaceDesc->dwFlags |= DDSD_LINEARSIZE;
    }
    p->ddRVal = DD_OK;
    return 1;
}

/* the FOURCC codes DirectDraw lists: DXT1-5 with bit 1, none otherwise */
ULONG VcrDdD3dFourCC(VCR_PDEV *pd, DWORD *codes)
{
    if (!pd || !pd->tex_dxt || !pd->pjRegs || !pd->g2d_ok || pd->d3d_disabled)
        return 0;
    if (codes) {
        codes[0] = FCC_DXT1;
        codes[1] = FCC_DXT2;
        codes[2] = FCC_DXT3;
        codes[3] = FCC_DXT4;
        codes[4] = FCC_DXT5;
    }
    return 5;
}

int VcrDdD3dCreateMipChain(VCR_PDEV *pd, PDD_CREATESURFACEDATA p)
{
    VIDEOMEMORY *vm = (VIDEOMEMORY *)pd->pvmList;
    PDD_SURFACE_LOCAL top;
    DDSURFACEDESC *sd = (DDSURFACEDESC *)p->lpDDSurfaceDesc;
    ULONG i, w0, h0, levels = 0, bpp;
    FLATPTR base;
    vcr_surfalign al;
    vcr_texlod t;
    LONG pitch = 0;
    if (pd->tex_ext)
        return mipchain_ext(pd, p);     /* the VSA-100 texture path (Diag\\D3DBigTex) */
    if (!p->dwSCnt || !pd->pjRegs || !pd->g2d_ok || pd->d3d_disabled)
        return 0;
    top = p->lplpSList[0];
    if ((top->ddsCaps.dwCaps & (DDSCAPS_TEXTURE | DDSCAPS_MIPMAP)) !=
            (DDSCAPS_TEXTURE | DDSCAPS_MIPMAP) || (top->ddsCaps.dwCaps & DDSCAPS_SYSTEMMEMORY))
        return 0;
    bpp = sd && (sd->dwFlags & DDSD_PIXELFORMAT) ? sd->ddpfPixelFormat.dwRGBBitCount : pd->bpp;
    w0 = top->lpGbl->wWidth;
    h0 = top->lpGbl->wHeight;
    if (bpp != 16 || vcr_texlod_compute(w0, h0, 2, w0 * 2, 0, &t))
        return 0;                       /* the chip cannot sample it: the runtime places it */
    if (!vm || !vm->lpHeap) {
        VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 10, (ULONG)(ULONG_PTR)vm, 0, 0,
              "mipmap chain: no DirectDraw heap to allocate from (list %p)", vm);
        return 0;
    }
    for (i = 0; i < p->dwSCnt; i++) {   /* every level must be a halving of the top */
        PDD_SURFACE_LOCAL s = p->lplpSList[i];
        ULONG k = ilog2(big_side(w0, h0)) - ilog2(big_side(s->lpGbl->wWidth, s->lpGbl->wHeight));
        ULONG ew = w0 >> k, eh = h0 >> k;
        if (s->lpGbl->wWidth != (ew ? ew : 1) || s->lpGbl->wHeight != (eh ? eh : 1))
            return 0;
        if (k + 1 > levels)
            levels = k + 1;
    }
    memset(&al, 0, sizeof al);
    al.dwStartAlignment = 16;
    al.dwPitchAlignment = 16;
    base = HeapVidMemAllocAligned(vm, mip_offset(w0, h0, levels), 1, &al, &pitch);
    if (!base) {
        VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 10, w0, h0, levels,
              "mipmap chain %ux%u x%u: out of video memory", w0, h0, levels);
        p->ddRVal = DDERR_OUTOFVIDEOMEMORY;
        return 1;
    }
    for (i = 0; i < p->dwSCnt; i++) {
        PDD_SURFACE_LOCAL s = p->lplpSList[i];
        ULONG k = ilog2(big_side(w0, h0)) - ilog2(big_side(s->lpGbl->wWidth, s->lpGbl->wHeight));
        s->lpGbl->fpVidMem = base + mip_offset(w0, h0, k);
        s->lpGbl->lPitch = s->lpGbl->wWidth * 2;
        s->lpGbl->dwReserved1 = (ULONG_PTR)vm->lpHeap;
        s->dwReserved1 = s == top ? MIP_TOP : MIP_LEVEL;
        s->ddsCaps.dwCaps = (s->ddsCaps.dwCaps & ~DDSCAPS_SYSTEMMEMORY) | DDSCAPS_VIDEOMEMORY |
                            DDSCAPS_LOCALVIDMEM;
    }
    VcrDd(VCR_LV_DEBUG, VCR_EV_DD_D3D, 11, (ULONG)base, (w0 << 16) | h0, levels,
          "mipmap chain %ux%u, %u levels at %x (desc flags %x mipcount %u)", w0, h0, levels,
          (ULONG)base, sd ? sd->dwFlags : 0, sd && (sd->dwFlags & DDSD_MIPMAPCOUNT) ? sd->dwMipMapCount : 0);
    p->ddRVal = DD_OK;
    return 1;
}

int VcrDdD3dFreeMipChain(VCR_PDEV *pd, PDD_SURFACE_LOCAL s)
{
    (void)pd;
    if (!s || !s->lpGbl)
        return 0;
    if (SF_IS(s, SF_MIP_TOP)) {
        VidMemFree((PVOID)s->lpGbl->dwReserved1, s->lpGbl->fpVidMem);
        s->dwReserved1 = 0;
        return 1;
    }
    if (SF_IS(s, SF_MIP_LVL)) {
        s->dwReserved1 = 0;
        return 1;
    }
    return 0;
}

/* a texture was written by the CPU (Unlock, a HEL blit) or by TEXBLT: the
 * TMU's texture cache does not see that - flag it, and the next draw that
 * samples it flushes first. Every level of a chain is flagged on its top. */
void VcrDdD3dTexWritten(PDD_SURFACE_LOCAL s)
{
    if (!s || !(s->ddsCaps.dwCaps & DDSCAPS_TEXTURE) || !in_vidmem(s))
        return;
    if ((s->dwReserved1 & 0xffff0000u) != SF_MAGIC)
        s->dwReserved1 = SF_MAGIC;
    s->dwReserved1 |= SF_DIRTY;
    g_tex_writes++;
}

/* the next smaller level of a mipmap chain (attached to this one) */
static PDD_SURFACE_LOCAL next_mip(PDD_SURFACE_LOCAL s)
{
    PDD_ATTACHLIST a;
    for (a = s->lpAttachList; a; a = a->lpLink)
        if (a->lpAttached && (a->lpAttached->ddsCaps.dwCaps & DDSCAPS_MIPMAP) &&
            a->lpAttached->lpGbl && a->lpAttached->lpGbl->wWidth * a->lpAttached->lpGbl->wHeight <
                                        s->lpGbl->wWidth * s->lpGbl->wHeight)
            return a->lpAttached;
    return NULL;
}

/* ---- state -> registers ------------------------------------------------------------------ */

static ULONG blend_src(DWORD b)
{
    switch (b) {
    case D3DBLEND_ZERO:          return BF_ZERO;
    case D3DBLEND_SRCALPHA:      return BF_SRCALPHA;
    case D3DBLEND_INVSRCALPHA:   return BF_INVSRCALPHA;
    case D3DBLEND_DESTALPHA:     return BF_DSTALPHA;
    case D3DBLEND_INVDESTALPHA:  return BF_INVDSTALPHA;
    case D3DBLEND_DESTCOLOR:     return BF_COLOR;       /* a source factor's COLOR is the destination's */
    case D3DBLEND_INVDESTCOLOR:  return BF_INVCOLOR;
    case D3DBLEND_SRCALPHASAT:   return BF_SATURATE;
    case D3DBLEND_BOTHSRCALPHA:  return BF_SRCALPHA;
    case D3DBLEND_BOTHINVSRCALPHA: return BF_INVSRCALPHA;
    default:                     return BF_ONE;         /* ONE, and SRCCOLOR the chip cannot */
    }
}

static ULONG blend_dst(DWORD b, DWORD src)
{
    if (src == D3DBLEND_BOTHSRCALPHA)
        return BF_INVSRCALPHA;
    if (src == D3DBLEND_BOTHINVSRCALPHA)
        return BF_SRCALPHA;
    switch (b) {
    case D3DBLEND_ZERO:          return BF_ZERO;
    case D3DBLEND_SRCCOLOR:      return BF_COLOR;       /* a destination factor's COLOR is the source's */
    case D3DBLEND_INVSRCCOLOR:   return BF_INVCOLOR;
    case D3DBLEND_SRCALPHA:      return BF_SRCALPHA;
    case D3DBLEND_INVSRCALPHA:   return BF_INVSRCALPHA;
    case D3DBLEND_DESTALPHA:     return BF_DSTALPHA;
    case D3DBLEND_INVDESTALPHA:  return BF_INVDSTALPHA;
    default:                     return BF_ONE;         /* ONE, and DESTCOLOR the chip cannot */
    }
}

static ULONG cmp(DWORD f)
{
    return f >= D3DCMP_NEVER && f <= D3DCMP_ALWAYS ? f - 1 : 7;     /* D3DCMP_* - 1 = LT|EQ|GT bits */
}

/* is this argument the texture / the diffuse colour / the texture factor? */
#define ARG_KIND(a)     ((a) & D3DTA_SELECTMASK)

/* the colour combine for stage 0: other = texture (or c1 for TFACTOR),
 * local = the iterated (diffuse) colour. Unsupported ops degrade to the
 * nearest one the chip has, never to nothing. */
static ULONG color_path(vcr_d3dctx *c, int tex)
{
    DWORD op = c->tss[D3DTSS_COLOROP], a1 = ARG_KIND(c->tss[D3DTSS_COLORARG1]),
          a2 = ARG_KIND(c->tss[D3DTSS_COLORARG2]);
    DWORD aop = c->tss[D3DTSS_ALPHAOP], b1 = ARG_KIND(c->tss[D3DTSS_ALPHAARG1]),
          b2 = ARG_KIND(c->tss[D3DTSS_ALPHAARG2]);
    ULONG cp = 0, sel;
    int uses_tex = 0;

    /* ---- RGB */
    if (op == D3DTOP_SELECTARG2) {
        a1 = a2;
        op = D3DTOP_SELECTARG1;
    }
    if (op == D3DTOP_DISABLE || (!tex && (a1 == D3DTA_TEXTURE || a2 == D3DTA_TEXTURE))) {
        cp |= CP_RGBSEL_ITER | CP_CC_M(CC_M_ONE);                       /* diffuse */
    } else if (op == D3DTOP_SELECTARG1) {
        sel = a1 == D3DTA_TEXTURE ? CP_RGBSEL_TMU : a1 == D3DTA_TFACTOR ? CP_RGBSEL_C1
                                                                        : CP_RGBSEL_ITER;
        cp |= sel | CP_CC_M(CC_M_ONE);                                  /* pass other */
        uses_tex = a1 == D3DTA_TEXTURE;
    } else {
        /* two-argument ops: the texture (or TFACTOR) is "other", diffuse "local" */
        DWORD o = a1 == D3DTA_TEXTURE || a2 == D3DTA_TEXTURE ? D3DTA_TEXTURE
                : a1 == D3DTA_TFACTOR || a2 == D3DTA_TFACTOR ? D3DTA_TFACTOR : D3DTA_DIFFUSE;
        cp |= o == D3DTA_TEXTURE ? CP_RGBSEL_TMU : o == D3DTA_TFACTOR ? CP_RGBSEL_C1
                                                                      : CP_RGBSEL_ITER;
        uses_tex = o == D3DTA_TEXTURE;
        switch (op) {
        case D3DTOP_ADD:
            cp |= CP_CC_M(CC_M_ONE) | CP_CC_ADD_CLOCAL;
            break;
        case D3DTOP_BLENDTEXTUREALPHA:          /* (other - local) * a_tex + local */
            cp |= CP_CC_SUB_CLOCAL | CP_CC_M(CC_M_ATMU) | CP_CC_REVERSE | CP_CC_ADD_CLOCAL;
            break;
        case D3DTOP_BLENDDIFFUSEALPHA:          /* (other - local) * a_diffuse + local */
            cp |= CP_CC_SUB_CLOCAL | CP_CC_M(CC_M_ALOCAL) | CP_CC_REVERSE | CP_CC_ADD_CLOCAL;
            break;
        default:                                /* MODULATE, MODULATE2X/4X, and the rest */
            cp |= CP_CC_M(CC_M_CLOCAL) | CP_CC_REVERSE;
            break;
        }
    }

    /* ---- alpha: the same, on the alpha channel */
    if (aop == D3DTOP_SELECTARG2) {
        b1 = b2;
        aop = D3DTOP_SELECTARG1;
    }
    if (aop == D3DTOP_DISABLE || (!tex && (b1 == D3DTA_TEXTURE || b2 == D3DTA_TEXTURE))) {
        cp |= CP_ASEL_ITER | CP_CCA_M(CC_M_ONE);
    } else if (aop == D3DTOP_SELECTARG1) {
        cp |= (b1 == D3DTA_TEXTURE ? CP_ASEL_TMU : b1 == D3DTA_TFACTOR ? CP_ASEL_C1
                                                                      : CP_ASEL_ITER) |
              CP_CCA_M(CC_M_ONE);
        uses_tex |= b1 == D3DTA_TEXTURE;
    } else {
        DWORD o = b1 == D3DTA_TEXTURE || b2 == D3DTA_TEXTURE ? D3DTA_TEXTURE
                : b1 == D3DTA_TFACTOR || b2 == D3DTA_TFACTOR ? D3DTA_TFACTOR : D3DTA_DIFFUSE;
        cp |= o == D3DTA_TEXTURE ? CP_ASEL_TMU : o == D3DTA_TFACTOR ? CP_ASEL_C1 : CP_ASEL_ITER;
        uses_tex |= o == D3DTA_TEXTURE;
        if (aop == D3DTOP_ADD)
            cp |= CP_CCA_M(CC_M_ONE) | CP_CCA_ADD_CLOCAL;
        else
            cp |= CP_CCA_M(CC_M_CLOCAL) | CP_CCA_REVERSE;
    }
    if (uses_tex && tex)
        cp |= CP_TEXTURE;
    return cp;
}

/* the TMU view of a texture surface (common/vcr_texlod.c: LOD, aspect, and
 * the base the chip wants - where LOD 0 would be) under one stage's filter
 * and address state. FALSE: the chip cannot sample it. */
typedef struct tmu_view {
    ULONG textureMode, tLOD, texBaseAddr, w, h;
} tmu_view;

static BOOL tex_view(const DWORD *tss, PDD_SURFACE_LOCAL s, tmu_view *v)
{
    DDPIXELFORMAT *pf;
    vcr_texlod t;
    ULONG fmt;
    if (!in_vidmem(s) || !has_pixfmt(s))
        return FALSE;
    pf = &s->lpGbl->ddpfSurface;
    if (pf->dwRGBBitCount != 16)
        return FALSE;
    if (pf->dwRBitMask == 0xf800)
        fmt = TF_RGB565;
    else if (pf->dwRBitMask == 0x7c00)
        fmt = TF_ARGB1555;
    else if (pf->dwRBitMask == 0x0f00)
        fmt = TF_ARGB4444;
    else
        return FALSE;
    if (vcr_texlod_compute(s->lpGbl->wWidth, s->lpGbl->wHeight, 2, (ULONG)s->lpGbl->lPitch,
                           (ULONG)s->lpGbl->fpVidMem, &t))
        return FALSE;
    v->texBaseAddr = t.base;
    v->tLOD = t.tlod;
    /* a chain we packed: sample down to its smallest level, unless mipmapping
     * is off (MIPFILTER none: the top level only) */
    if (SF_IS(s, SF_MIP_TOP) && tss[D3DTSS_MIPFILTER] > D3DTFP_NONE) {
        PDD_SURFACE_LOCAL m = s;
        ULONG n = 1, lodmax;
        while ((m = next_mip(m)) != NULL && n < 9)
            n++;
        lodmax = t.lod + n - 1 > 8 ? 8 : t.lod + n - 1;
        v->tLOD = (v->tLOD & ~(0x3fu << 6)) | TL_LODMAX(lodmax);
    }
    v->textureMode = TM_PERSPECTIVE | TM_CLAMPW | TM_FORMAT(fmt);
    if (tss[D3DTSS_MAGFILTER] >= D3DTFG_LINEAR)
        v->textureMode |= TM_MAGFILTER;
    if (tss[D3DTSS_MINFILTER] >= D3DTFN_LINEAR)
        v->textureMode |= TM_MINFILTER;
    if (tss[D3DTSS_ADDRESSU] == D3DTADDRESS_CLAMP)
        v->textureMode |= TM_CLAMPS;
    if (tss[D3DTSS_ADDRESSV] == D3DTADDRESS_CLAMP)
        v->textureMode |= TM_CLAMPT;
    v->w = s->lpGbl->wWidth;
    v->h = s->lpGbl->wHeight;
    return TRUE;
}

/* tex_view on the VSA-100 texture path (Diag\\D3DBigTex): the same state
 * mapping, with ext_layout's storage, TBIG and 26-bit base, and a chain's
 * sampled levels bounded by what the TMU can walk (vcr_tex_chain_usable: a
 * DXT1 level narrower than 8 is not D3D's layout) and by its last LOD
 * (8, or 11 with TBIG) */
static BOOL tex_view_ext(VCR_PDEV *pd, const DWORD *tss, PDD_SURFACE_LOCAL s, tmu_view *v)
{
    vcr_texlod_ext t;
    ULONG kind, tmfmt;
    if (!ext_layout(pd, s, &kind, &tmfmt, &t))
        return FALSE;
    v->texBaseAddr = t.t.base;
    v->tLOD = t.t.tlod;
    if (SF_IS(s, SF_MIP_TOP) && tss[D3DTSS_MIPFILTER] > D3DTFP_NONE) {
        PDD_SURFACE_LOCAL m = s;
        ULONG n = 1, lodmax;
        while ((m = next_mip(m)) != NULL && n < 12)
            n++;
        n = vcr_tex_chain_usable(kind, s->lpGbl->wWidth, s->lpGbl->wHeight, n);
        lodmax = t.t.lod + (n ? n - 1 : 0);
        if (lodmax > t.lod_limit)
            lodmax = t.lod_limit;
        v->tLOD = (v->tLOD & ~(0x3fu << 6)) | TL_LODMAX(lodmax);
    }
    v->textureMode = TM_PERSPECTIVE | TM_CLAMPW | tmfmt;
    if (tss[D3DTSS_MAGFILTER] >= D3DTFG_LINEAR)
        v->textureMode |= TM_MAGFILTER;
    if (tss[D3DTSS_MINFILTER] >= D3DTFN_LINEAR)
        v->textureMode |= TM_MINFILTER;
    if (tss[D3DTSS_ADDRESSU] == D3DTADDRESS_CLAMP)
        v->textureMode |= TM_CLAMPS;
    if (tss[D3DTSS_ADDRESSV] == D3DTADDRESS_CLAMP)
        v->textureMode |= TM_CLAMPT;
    v->w = s->lpGbl->wWidth;
    v->h = s->lpGbl->wHeight;
    return TRUE;
}

/* which view: the proven one, or the VSA-100 path's with its switch */
static BOOL view_of(VCR_PDEV *pd, const DWORD *tss, PDD_SURFACE_LOCAL s, tmu_view *v)
{
    return pd->tex_ext ? tex_view_ext(pd, tss, s, v) : tex_view(tss, s, v);
}

/* stage 1 on TMU0, combining its texture (local) with TMU1's = stage 0's
 * (other). D3D's CURRENT also carries stage 0's diffuse term; here the
 * diffuse is applied after, in the colour combine - identical for MODULATE,
 * and for the usual lightmap stages. */
static ULONG stage1_combine(const DWORD *tss)
{
    DWORD op = tss[D3DTSS_COLOROP], aop = tss[D3DTSS_ALPHAOP];
    DWORD a1 = ARG_KIND(tss[D3DTSS_COLORARG1]), a2 = ARG_KIND(tss[D3DTSS_COLORARG2]);
    DWORD b1 = ARG_KIND(tss[D3DTSS_ALPHAARG1]), b2 = ARG_KIND(tss[D3DTSS_ALPHAARG2]);
    ULONG tc, tca;
    if (op == D3DTOP_SELECTARG1)
        tc = a1 == D3DTA_TEXTURE ? TM_TC_REPLACE : TM_TC_PASS;
    else if (op == D3DTOP_SELECTARG2)
        tc = a2 == D3DTA_TEXTURE ? TM_TC_REPLACE : TM_TC_PASS;
    else if (op == D3DTOP_ADD)
        tc = TM_TC_ADD;
    else
        tc = TM_TC_MULT;                            /* MODULATE(2X/4X) and the rest */
    if (aop == D3DTOP_DISABLE)
        tca = TM_TCA_PASS;
    else if (aop == D3DTOP_SELECTARG1)
        tca = b1 == D3DTA_TEXTURE ? TM_TCA_REPLACE : TM_TCA_PASS;
    else if (aop == D3DTOP_SELECTARG2)
        tca = b2 == D3DTA_TEXTURE ? TM_TCA_REPLACE : TM_TCA_PASS;
    else if (aop == D3DTOP_ADD)
        tca = TM_TCA_ADD;
    else
        tca = TM_TCA_MULT;
    return tc | tca;
}

/* Each distinct texture/combine set-up a context draws with, logged ONCE
 * (the first 64; a texture shape counts): the stage ops and arguments as the app set
 * them and the registers they became (INFO: LogLevel 2 keeps them while
 * dropping the per-draw debug events). A game whose surfaces come out wrong
 * while every d3dprobe check passes (UT2003's menu text, 2026-11-08) is
 * using a combination no check does - this names it. */
static void log_combo(vcr_d3dctx *c, PDD_SURFACE_LOCAL t, int tex, int two)
{
    const vcr3d_regs *r = &c->regs;
    ULONG h = r->fbzColorPath * 31u + r->alphaMode, i, fmt = 0, wh = 0;
    h = h * 31u + (tex ? r->textureMode : 0) + (two ? r->textureMode1 * 7u : 0);
    h = h * 31u + c->tss[D3DTSS_COLOROP] + (c->tss[D3DTSS_COLORARG1] << 4) +
        (c->tss[D3DTSS_COLORARG2] << 10) + (c->tss[D3DTSS_ALPHAOP] << 16) +
        (c->tss[D3DTSS_ALPHAARG1] << 21) + (c->tss[D3DTSS_ALPHAARG2] << 26);
    h = h * 31u + c->tss1[D3DTSS_COLOROP] + (c->tss1[D3DTSS_ALPHAOP] << 8);
    if (t && t->lpGbl)                  /* each texture shape too: a font page is its own */
        h = h * 31u + (surf_fcc(t) ^ t->lpGbl->ddpfSurface.dwRGBBitCount) +
            ((ULONG)t->lpGbl->wWidth << 16) + t->lpGbl->wHeight;
    for (i = 0; i < c->combos; i++)
        if (c->combo_seen[i] == h)
            return;
    if (c->combos >= sizeof c->combo_seen / sizeof c->combo_seen[0])
        return;
    c->combo_seen[c->combos++] = h;
    if (t && t->lpGbl) {
        fmt = surf_fcc(t) ? surf_fcc(t) : t->lpGbl->ddpfSurface.dwRGBBitCount;
        wh = ((ULONG)t->lpGbl->wWidth << 16) | t->lpGbl->wHeight;
    }
    /* two events: a ring message holds 95 characters (VCR_LOG_MSG_LEN) */
    VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 21, r->fbzColorPath, tex ? r->textureMode : 0,
          r->alphaMode, "combine %u: cp %x tm %x tm1 %x am %x fmt %x %ux%u two %u",
          c->combos, r->fbzColorPath, tex ? r->textureMode : 0, two ? r->textureMode1 : 0,
          r->alphaMode, fmt, wh >> 16, wh & 0xffff, two);
    VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 22, c->tss[D3DTSS_COLOROP], c->tss[D3DTSS_ALPHAOP],
          c->tss1[D3DTSS_COLOROP], "combine %u ops: s0 %u %x %x a %u %x %x s1 %u a %u",
          c->combos, c->tss[D3DTSS_COLOROP], c->tss[D3DTSS_COLORARG1],
          c->tss[D3DTSS_COLORARG2], c->tss[D3DTSS_ALPHAOP], c->tss[D3DTSS_ALPHAARG1],
          c->tss[D3DTSS_ALPHAARG2], c->tss1[D3DTSS_COLOROP], c->tss1[D3DTSS_ALPHAOP]);
    if (tex && t && t->lpGbl)
        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 23, (ULONG)t->lpGbl->fpVidMem, r->texBaseAddr, r->tLOD,
              "combine %u tex: at %x pitch %d base %x tlod %x mip %x caps %x", c->combos,
              (ULONG)t->lpGbl->fpVidMem, t->lpGbl->lPitch, r->texBaseAddr, r->tLOD,
              (ULONG)t->dwReserved1, t->ddsCaps.dwCaps);
}

static void compute_regs(vcr_d3dctx *c)
{
    vcr3d_regs *r = &c->regs;
    PDD_SURFACE_LOCAL t = handle_get(c->ddlcl, c->tex_handle),
                      t1 = handle_get(c->ddlcl, c->tex_handle1);
    tmu_view v0, v1;
    int tex = c->tex_handle && view_of(c->pd, c->tss, t, &v0);
    int two = tex && c->tss1[D3DTSS_COLOROP] != D3DTOP_DISABLE && c->tex_handle1 &&
              view_of(c->pd, c->tss1, t1, &v1);
    DWORD cull = c->rs[D3DRENDERSTATE_CULLMODE];

    if (c->tex_handle && !tex && c->tex_handle != c->tex_refused) {
        /* once per texture, and only a context's first TEXREFUSE_LOGGED:
         * why the chip cannot use it. The rest are counted and ctx_free says
         * how many - 112,000 of these lines once wrapped the ring and buried
         * their cause, a full handle table (2026-12-23) */
        c->tex_refused = c->tex_handle;
        if (c->tex_refusals++ < TEXREFUSE_LOGGED)
            VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 7, c->tex_handle,
                  t ? t->ddsCaps.dwCaps : 0xffffffffu,
                  t && t->lpGbl ? ((ULONG)t->lpGbl->wWidth << 16) | t->lpGbl->wHeight : 0,
                  "texture %u refused: surf %p caps %x %ux%u pitch %d flags %x bpp %u rmask %x",
                  c->tex_handle, t, t ? t->ddsCaps.dwCaps : 0,
                  t && t->lpGbl ? t->lpGbl->wWidth : 0, t && t->lpGbl ? t->lpGbl->wHeight : 0,
                  t && t->lpGbl ? t->lpGbl->lPitch : 0, t ? t->dwFlags : 0,
                  t && t->lpGbl ? t->lpGbl->ddpfSurface.dwRGBBitCount : 0,
                  t && t->lpGbl ? t->lpGbl->ddpfSurface.dwRBitMask : 0);
    }
    c->tex_surf0 = tex ? t : NULL;
    c->tex_surf1 = two ? t1 : NULL;
    /* one texture: TMU0 samples stage 0 and passes it on. Two: TMU1 samples
     * stage 0, TMU0 samples stage 1 and combines the two */
    r->textured1 = two;
    if (two) {
        r->textureMode1 = v0.textureMode | TM_TC_REPLACE | TM_TCA_REPLACE;
        r->tLOD1 = v0.tLOD;
        r->texBaseAddr1 = v0.texBaseAddr;
        r->textureMode = v1.textureMode | stage1_combine(c->tss1);
        r->tLOD = v1.tLOD;
        r->texBaseAddr = v1.texBaseAddr;
        c->tex_w = v1.w;
        c->tex_h = v1.h;
        c->tex1_w = v0.w;
        c->tex1_h = v0.h;
    } else if (tex) {
        r->textureMode = v0.textureMode | TM_TC_REPLACE | TM_TCA_REPLACE;
        r->tLOD = v0.tLOD;
        r->texBaseAddr = v0.texBaseAddr;
        c->tex_w = v0.w;
        c->tex_h = v0.h;
    }
    r->textured = tex;
    c->tex_ok = tex;
    /* PARMADJUST always, as 3dfx's h5 Glide does (gsst.c: the context's
     * fbzColorPath starts as SST_PARMADJUST and is never cleared): without
     * it the VSA-100 silicon on .124 iterated every DECREASING parameter as
     * a constant - a gouraud channel falling from its first vertex stayed at
     * that vertex's value across the whole triangle (d3dprobe gouraud /
     * gouraudb, 2026-09-26), while rising ones were right; 86Box does not
     * reproduce it. */
    r->fbzColorPath = color_path(c, tex) | CP_PARMADJUST;
    r->fbzMode = FZ_RECTCLIP | FZ_RGBWRITE;
    if (c->rs[D3DRENDERSTATE_DITHERENABLE])
        r->fbzMode |= FZ_DITHER;
    /* depth only with an aux buffer target_of accepted (z_on): a Z surface
     * not in video memory, or one that does not fit, leaves the target empty
     * - depth enabled for it would read and write whatever sits at the aux
     * address. NOT a test of z_off: offset 0 is a Z the heap can hand out
     * (vcrdd_3d.h), and the proven HAL tested depth there */
    if (c->target.z_on && c->rs[D3DRENDERSTATE_ZENABLE] == D3DZB_TRUE) {
        r->fbzMode |= FZ_DEPTH | FZ_ZFUNC(cmp(c->rs[D3DRENDERSTATE_ZFUNC]));
        if (c->rs[D3DRENDERSTATE_ZWRITEENABLE])
            r->fbzMode |= FZ_ZAWRITE;
    }
    r->alphaMode = 0;
    if (c->rs[D3DRENDERSTATE_ALPHATESTENABLE])
        r->alphaMode |= AM_ATEST | AM_AFUNC(cmp(c->rs[D3DRENDERSTATE_ALPHAFUNC])) |
                        AM_AREF(c->rs[D3DRENDERSTATE_ALPHAREF] & 0xff);
    if (c->rs[D3DRENDERSTATE_ALPHABLENDENABLE]) {
        DWORD s = c->rs[D3DRENDERSTATE_SRCBLEND], d = c->rs[D3DRENDERSTATE_DESTBLEND];
        r->alphaMode |= AM_BLEND | AM_RGBSRC(blend_src(s)) | AM_RGBDST(blend_dst(d, s)) |
                        AM_ASRC(BF_ONE) | AM_ADST(BF_ZERO);
    }
    /* fog: table fog on W, or vertex fog carried in the specular alpha
     * (vcr_fog.h); FOGSTART/END/DENSITY are float bit patterns */
    r->fogMode = 0;
    c->fog_vertex = 0;
    if (c->rs[D3DRENDERSTATE_FOGENABLE]) {
        DWORD tm = c->rs[D3DRENDERSTATE_FOGTABLEMODE];
        r->fogMode = FM_ENABLE | FM_DITHER;
        if (tm == D3DFOG_LINEAR || tm == D3DFOG_EXP || tm == D3DFOG_EXP2) {
            r->fog_table[0] = tm == D3DFOG_LINEAR ? VCR_FOG_LINEAR
                            : tm == D3DFOG_EXP ? VCR_FOG_EXP : VCR_FOG_EXP2;
            r->fog_table[1] = c->rs[D3DRENDERSTATE_FOGSTART];
            r->fog_table[2] = c->rs[D3DRENDERSTATE_FOGEND];
            r->fog_table[3] = c->rs[D3DRENDERSTATE_FOGDENSITY];
        } else {
            memset(r->fog_table, 0, sizeof r->fog_table);   /* VCR_FOG_RAMP */
            c->fog_vertex = 1;
        }
    }
    r->fogColor = c->rs[D3DRENDERSTATE_FOGCOLOR] & 0xffffff;
    r->c0 = 0;
    r->c1 = c->rs[D3DRENDERSTATE_TEXTUREFACTOR];
    r->setupMode = SM_RGB | SM_A | SM_Z | SM_WFBI | (tex ? SM_W0 | SM_ST0 : 0) |
                   (two ? SM_W1 | SM_ST1 : 0);
    if (cull == D3DCULL_CCW)
        r->setupMode |= SM_CULL | SM_CULL_NEGATIVE;
    else if (cull == D3DCULL_CW)
        r->setupMode |= SM_CULL;
    log_combo(c, tex ? t : NULL, tex, two);
    c->dirty = 0;
}

/* the render target (and Z) the engine draws into, read from the surfaces.
 * A colour/Z pair the 3D engine cannot render leaves the target EMPTY (and
 * c->target_why says why), so nothing is drawn into memory laid out another
 * way:
 *   - the sizes (vcr_rt_format): 32 bpp without Diag\\D3D32 or on a
 *     Banshee/Voodoo3, a Z of the other size, 8/24 bpp;
 *   - the target's own pitch (vcr_rt_rtcheck): short of a row, not 16-byte
 *     aligned or past the 14-bit stride field - the rule the Z has, so
 *     ContextCreate, SETRENDERTARGET, DP2 and Clear2 give one answer (DP2
 *     alone refused an unaligned target before, and Clear2 fastfilled it);
 *   - the Z (vcr_rt_zcheck): a Z surface is attached but is not in video
 *     memory, its pitch is short of a target row, not 16-byte aligned or past
 *     the 14-bit stride field, or it is smaller than the target.
 * An accepted target has fmt set and an accepted Z has z_on set; either may
 * sit at video-memory offset 0 (vcrdd_3d.h). Returns the rt's bits a pixel
 * with the Z's in the high half, for the callers' logs. */
static ULONG target_of(vcr_d3dctx *c)
{
    vcr3d_target *t = &c->target;
    ULONG rtb, zb, fmt, z_vid = 0, z_off = 0, z_pitch = 0, z_w = 0, z_h = 0, why;
    memset(t, 0, sizeof *t);
    c->target_why = VCR_RT_OK;
    if (!in_vidmem(c->rt))
        return 0;
    rtb = surf_bpp(c->pd, c->rt);
    zb = c->zb ? surf_zbits(c->zb) : 0;
    fmt = vcr_rt_format(c->pd->rt32, rtb, zb);
    if (fmt == VCR_RT_REFUSED) {
        c->target_why = VCR_RT_WHY_FORMAT;
        return (zb << 16) | rtb;
    }
    if (c->zb && c->zb->lpGbl) {
        z_vid = in_vidmem(c->zb);
        z_off = z_vid ? (ULONG)c->zb->lpGbl->fpVidMem : 0;
        z_pitch = (ULONG)c->zb->lpGbl->lPitch;
        z_w = c->zb->lpGbl->wWidth;
        z_h = c->zb->lpGbl->wHeight;
    }
    why = vcr_rt_rtcheck(fmt, c->rt->lpGbl->wWidth, (ULONG)c->rt->lpGbl->lPitch);
    if (why == VCR_RT_OK)
        why = vcr_rt_zcheck(fmt, c->rt->lpGbl->wWidth, c->rt->lpGbl->wHeight, c->zb != NULL,
                            z_vid, z_pitch, z_w, z_h);
    if (why != VCR_RT_OK) {
        c->target_why = why;
        return (zb << 16) | rtb;
    }
    t->fmt = fmt;
    t->rt_off = (ULONG)c->rt->lpGbl->fpVidMem;
    t->rt_pitch = (ULONG)c->rt->lpGbl->lPitch;
    t->width = c->rt->lpGbl->wWidth;
    t->height = c->rt->lpGbl->wHeight;
    /* a Z exists when one is attached and zcheck took it - its offset may be
     * 0 (the heap starts there), so z_on says it, never z_off */
    t->z_on = c->zb && z_vid;
    t->z_off = z_off;
    t->z_pitch = t->z_on ? z_pitch : 0;
    /* the tiled buffer lab (vcrdd_lab.c, measurement only): off - the
     * default, and after every reboot - both stride words stay 0 from the
     * memset above, the proven linear writes. A colour target that is a
     * texture is never tiled (the TMU reads it linear); the Z's own bytes
     * bound its last tile row; the context goes by its handle (1-based) */
    if (g_vcr_lab)
        VcrDdLabTarget(c->pd, t, (c->rt->ddsCaps.dwCaps & DDSCAPS_TEXTURE) != 0,
                       t->z_on ? z_pitch * z_h : 0, (ULONG)(c - g_ctx) + 1, c->lab,
                       sizeof c->lab / sizeof c->lab[0]);
    /* Diag\\D3DFeat bit 0, tiled render targets (vcrdd_trt.c): the 3D engine
     * draws a flip-chain buffer, and its Z, into a private TILED shadow - the
     * stride words the tiled buffer lab used, on the shadow's own memory. The
     * surface's linear block is brought up to date before anything else looks
     * at it (trt_check, and Flip / Lock / Blt in vcrdd_ddraw.c). Off: nothing
     * here runs, every target linear as before */
    else if (c->pd->trt) {
        ULONG sh, tiles;
        if (VcrDdTrtShadow(c->pd, c->rt, rtb / 8, 0, &sh, &tiles)) {
            t->rt_off = sh;
            t->col_word = VCR_BS_TILED | tiles;
            /* the Z only beside a TILED colour buffer: a tiled Z under a
             * linear colour buffer drew 2 of d3dprobe's 42 windowed checks
             * right on .124 (2026-12-06) - Glide never mixes the two either.
             * A windowed target (no flip chain) keeps both linear */
            if (t->z_on && VcrDdTrtShadow(c->pd, c->zb, zb / 8, 1, &sh, &tiles)) {
                t->z_off = sh;
                t->aux_word = VCR_BS_TILED | tiles;
            }
        }
    }
    return (zb << 16) | rtb;
}

/* the one log line for an empty target: the sizes (what 12), the target's
 * own pitch (17) or the Z (15) */
static void target_refused(vcr_d3dctx *c, ULONG bits, const char *where)
{
    if (c->target_why == VCR_RT_WHY_RTPITCH)
        VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 17, c->rt && c->rt->lpGbl ? (ULONG)c->rt->lpGbl->lPitch : 0,
              c->rt && c->rt->lpGbl ? c->rt->lpGbl->wWidth : 0, bits & 0xffff,
              "%s refused: a %u bpp target %u wide with a pitch of %u bytes (the 3D engine "
              "takes a 16-byte multiple up to 0x3fff)", where, bits & 0xffff,
              c->rt && c->rt->lpGbl ? c->rt->lpGbl->wWidth : 0,
              c->rt && c->rt->lpGbl ? (ULONG)c->rt->lpGbl->lPitch : 0);
    else if (c->target_why == VCR_RT_WHY_FORMAT)
        VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 12, bits & 0xffff, bits >> 16, c->pd->napalm,
              "%s refused: %u bpp target with a %u-bit Z on %s", where, bits & 0xffff,
              bits >> 16, !c->pd->napalm ? "a Banshee/Voodoo3 (16 bpp 3D only)"
                         : c->pd->rt32 ? "a VSA-100 (16/16 or 32/32 only)"
                                       : "a VSA-100 without Diag\\D3D32 (16 bpp 3D only)");
    else
        VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 15, c->target_why,
              c->zb && c->zb->lpGbl ? (ULONG)c->zb->lpGbl->lPitch : 0,
              c->zb && c->zb->lpGbl ? (ULONG)c->zb->lpGbl->fpVidMem : 0,
              "%s refused: the Z buffer (%s) does not fit a %u bpp target", where,
              c->target_why == VCR_RT_WHY_ZOFF ? "not in video memory"
              : c->target_why == VCR_RT_WHY_ZPITCH ? "pitch" : "smaller than the target",
              bits & 0xffff);
}

/* ---- contexts --------------------------------------------------------------------------- */

static vcr_d3dctx *ctx_of(ULONG_PTR h)
{
    if (h < 1 || h > MAX_CTX || !g_ctx[h - 1].in_use)
        return NULL;
    return &g_ctx[h - 1];
}

/* the contexts open now, on every PDEV: the tiled buffer lab (vcrdd_lab.c)
 * changes its bits only while there are none */
ULONG VcrDdD3dContexts(void)
{
    ULONG i, n = 0;
    for (i = 0; i < MAX_CTX; i++)
        n += g_ctx[i].in_use != 0;
    return n;
}

static void ctx_defaults(vcr_d3dctx *c)
{
    memset(c->rs, 0, sizeof c->rs);
    memset(c->tss, 0, sizeof c->tss);
    c->rs[D3DRENDERSTATE_ZENABLE] = c->zb ? D3DZB_TRUE : D3DZB_FALSE;
    c->rs[D3DRENDERSTATE_ZWRITEENABLE] = TRUE;
    c->rs[D3DRENDERSTATE_ZFUNC] = D3DCMP_LESSEQUAL;
    c->rs[D3DRENDERSTATE_SRCBLEND] = D3DBLEND_ONE;
    c->rs[D3DRENDERSTATE_DESTBLEND] = D3DBLEND_ZERO;
    c->rs[D3DRENDERSTATE_CULLMODE] = D3DCULL_CCW;
    c->rs[D3DRENDERSTATE_ALPHAFUNC] = D3DCMP_ALWAYS;
    c->rs[D3DRENDERSTATE_TEXTUREFACTOR] = 0xffffffff;
    c->tss[D3DTSS_COLOROP] = D3DTOP_MODULATE;
    c->tss[D3DTSS_COLORARG1] = D3DTA_TEXTURE;
    c->tss[D3DTSS_COLORARG2] = D3DTA_CURRENT;
    c->tss[D3DTSS_ALPHAOP] = D3DTOP_SELECTARG1;
    c->tss[D3DTSS_ALPHAARG1] = D3DTA_TEXTURE;
    c->tss[D3DTSS_ALPHAARG2] = D3DTA_CURRENT;
    c->tss[D3DTSS_ADDRESSU] = c->tss[D3DTSS_ADDRESSV] = D3DTADDRESS_WRAP;
    c->tss[D3DTSS_MAGFILTER] = D3DTFG_POINT;
    c->tss[D3DTSS_MINFILTER] = D3DTFN_POINT;
    c->tex_handle = 0;
    memset(c->tss1, 0, sizeof c->tss1);
    c->tss1[D3DTSS_COLOROP] = D3DTOP_DISABLE;
    c->tss1[D3DTSS_ALPHAOP] = D3DTOP_DISABLE;
    c->tss1[D3DTSS_COLORARG1] = D3DTA_TEXTURE;
    c->tss1[D3DTSS_COLORARG2] = D3DTA_CURRENT;
    c->tss1[D3DTSS_ALPHAARG1] = D3DTA_TEXTURE;
    c->tss1[D3DTSS_ALPHAARG2] = D3DTA_CURRENT;
    c->tss1[D3DTSS_TEXCOORDINDEX] = 1;
    c->tss1[D3DTSS_ADDRESSU] = c->tss1[D3DTSS_ADDRESSV] = D3DTADDRESS_WRAP;
    c->tss1[D3DTSS_MAGFILTER] = D3DTFG_POINT;
    c->tss1[D3DTSS_MINFILTER] = D3DTFN_POINT;
    c->tex_handle1 = 0;
    c->dirty = 1;
}

static DWORD APIENTRY D3d_ContextCreate(LPD3DNTHAL_CONTEXTCREATEDATA p)
{
    PDD_DIRECTDRAW_LOCAL l = p->lpDDLcl;
    VCR_PDEV *pd = (VCR_PDEV *)l->lpGbl->dhpdev;
    ULONG i, bits, fg;
    /* the stale command FIFO guard (G01, vcrdd_2d.c): with a Glide command
     * FIFO on, every triangle is dropped. One the guard could not clear - a
     * live owner, SLI/AA, a reset that failed - refuses the context,
     * visibly, rather than handing out one that draws nothing. Diag\\D3DSafe
     * bit 0 only: unarmed, no call and no register read */
    if (pd->fifo_guard) {
        fg = VcrDdFifoGuard(pd, VCR_FG_AT_CONTEXT);
        if (vcr_fifo_blocked(fg)) {
            VcrDd(VCR_LV_WARN, VCR_EV_DD_ENGINE, VCR_DDE_FG_CTX_REFUSED, fg, pd->fg_bs,
                  pd->fg_owner,
                  "ContextCreate refused (DDERR_SURFACEBUSY), pid %u: a Glide command FIFO is "
                  "on - %s (owner %u, cmdFifo0 baseSize %x, cmdFifo1 %x)", p->dwPID,
                  VcrDdFifoAnswer(fg), pd->fg_owner, pd->fg_bs & 0xffff, pd->fg_bs >> 16);
            p->ddrval = DDERR_SURFACEBUSY;
            return DDHAL_DRIVER_HANDLED;
        }
    }
    for (i = 0; i < MAX_CTX && g_ctx[i].in_use; i++)
        ;
    if (i == MAX_CTX) {
        p->ddrval = DDERR_OUTOFMEMORY;
        return DDHAL_DRIVER_HANDLED;
    }
    if (!g_fpu_size)
        g_fpu_size = EngSaveFloatingPointState(NULL, 0);
    memset(&g_ctx[i], 0, sizeof g_ctx[i]);
    g_ctx[i].fpu = EngAllocMem(FL_ZERO_MEMORY, g_fpu_size ? g_fpu_size : 512, VCRDD_TAG);
    if (!g_ctx[i].fpu) {
        p->ddrval = DDERR_OUTOFMEMORY;
        return DDHAL_DRIVER_HANDLED;
    }
    g_ctx[i].in_use = 1;
    g_ctx[i].pd = pd;
    g_ctx[i].ddlcl = l;
    g_ctx[i].pid = p->dwPID;
    g_ctx[i].rt = p->lpDDSLcl;
    g_ctx[i].zb = p->lpDDSZLcl;
    g_ctx[i].eng_resets_seen = g_vcr_eng_resets;    /* nothing sent yet to re-send */
    g_ctx[i].cr_reads0 = pd->cr.reads;              /* D3DFastSetup: this context's FIFO */
    g_ctx[i].cr_waits0 = pd->cr.waits;              /* counts start here (fast_log) */
    g_ctx[i].cr_entries0 = pd->cr.entries;
    g_ctx[i].cr_misses0 = pd->cr.misses;
    ctx_defaults(&g_ctx[i]);
    bits = target_of(&g_ctx[i]);
    if (in_vidmem(g_ctx[i].rt) && !g_ctx[i].target.fmt) {
        /* a target the 3D engine cannot render: refused, not drawn wrong */
        target_refused(&g_ctx[i], bits, "ContextCreate");
        EngFreeMem(g_ctx[i].fpu);
        memset(&g_ctx[i], 0, sizeof g_ctx[i]);
        p->ddrval = DDERR_INVALIDPIXELFORMAT;
        return DDHAL_DRIVER_HANDLED;
    }
    p->dwhContext = i + 1;
    p->ddrval = DD_OK;
    /* the offsets say where the first surfaces landed (0 is a place: the
     * heap starts there - the text says whether the Z is in use) */
    VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 1, i + 1, g_ctx[i].target.rt_off, g_ctx[i].target.z_off,
          "ContextCreate %u: target %x (%ux%u pitch %u, %u bpp 3D), z %x%s, pid %u", i + 1,
          g_ctx[i].target.rt_off, g_ctx[i].target.width, g_ctx[i].target.height,
          g_ctx[i].target.rt_pitch, g_ctx[i].target.fmt, g_ctx[i].target.z_off,
          g_ctx[i].target.z_on ? "" : " (none)", p->dwPID);
    return DDHAL_DRIVER_HANDLED;
}

/* Diag\\D3DFastSetup (G48/G58) or the profile counters (D3DFeat bit 1) armed:
 * what this context's vertex transport cost - the 3D emitters' status reads
 * (the reads that found too little room), the FIFO entries they reserved and,
 * with VCR_FS_VERIFY, the credit misses (513 what 34); and the setup dwords
 * its triangles carried (513 what 35) - the post-condition of the switch: a
 * ring that says bits 0x11 are armed while a two-stage triangle sends 45
 * dwords says the arming is broken. Per triangle, divide by the triangles of
 * the "context N gone" line before them (the host divides: no 64-bit
 * division here). Both lines unarmed: nothing, the ring is what it was */
static void fast_log(vcr_d3dctx *c)
{
    VCR_PDEV *pd = c->pd;
    ULONG id = (ULONG)(c - g_ctx) + 1;
    if (!pd || !(pd->d3d_fast || pd->prof_on))
        return;
    VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 34, id, pd->cr.reads - c->cr_reads0,
          pd->cr.entries - c->cr_entries0,
          "context %u FIFO: %u reads, %u waits, %u entries, %u misses", id,
          pd->cr.reads - c->cr_reads0, pd->cr.waits - c->cr_waits0,
          pd->cr.entries - c->cr_entries0, pd->cr.misses - c->cr_misses0);
    VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 35, id, c->payload, c->tris,
          "context %u payload: %u setup words for %u triangles (D3DFastSetup %x)", id,
          c->payload, c->tris, pd->d3d_fast);
}

/* ---- G49's census: the strip and fan planner in SHADOW (always on, 2026-12-23) -------------
 * Design evidence/d3dplan_1112/designs/G49.md section 4.6. Per context: what
 * each DP2 drawing family drew, and what the planner (include/vcr_3dstrip.h)
 * would have sent for it - run BESIDE the walk, which (D3DFastSetup bit 2
 * clear, the default) sends every triangle as three vertices through
 * tri()/imm_tri(). Nothing here writes a register, calls prepare(), reaches
 * the chip or reads a switch. With bit 2 (VCR_FS_STRIP, G49 part A,
 * 2026-12-24) strip_a() drives the chip with the SAME planner state (cs_prim's
 * st) for the part A primitives it takes, and with bit 3 (VCR_FS_AUTOSTRIP,
 * G49 part B, 2026-12-24) strip_b() for the indexed lists it takes, so for
 * those the counts are what was sent - and the sent lines, strip_a_log and
 * strip_b_log (513 what 51 and 53), say so on their own.
 *   - Part A (explicit strips and fans: S, F, IS, IF, IMM) would take a
 *     primitive strip_ok() allows with every vertex in range (each of
 *     IS/IF's n + 2 indices, checked first); part B (indexed lists: IL, IL2)
 *     would autostrip any list strip_ok() allows, culling as compute_regs
 *     sets SM_CULL. TRIANGLELIST is never stripped (4.3).
 *   - The planner sees the triangles that reached the chip (c->tris moved);
 *     one that did not - out of range, or the engine gone - breaks the strip,
 *     as it will on the real path.
 *   - NOT modelled: the continuation guard (4.2: a vertex whose S/W or T/W
 *     passes 256 restarts the primitive), so the vertex counts are an UPPER
 *     BOUND on that axis - except for the primitives strip_a() (bit 2) and
 *     strip_b() (bit 3) took, whose guard restarts reach the planner and are
 *     counted as sent. Nor part B's y-tie rule (vcr_3dstrip.h: a triangle
 *     with two vertices on one y the chip's sort would order otherwise is a
 *     START): the shadow sees no vertex (cs_b_tri passes no y), so part B's
 *     counts are an upper bound on that axis too - again except for the
 *     lists strip_b() took, which apply it.
 *   - A primitive that draws nothing - n = 0, an IMM with no stride, no
 *     target - is counted in neither column (its command still is).
 * Integer only - a few compares a triangle, no FPU, no chip, no allocation.
 * ctx_free logs it (census_log, 513 what 45-50) when the context drew. */
#define VCR_CS_L        0       /* TRIANGLELIST */
#define VCR_CS_S        1       /* TRIANGLESTRIP */
#define VCR_CS_F        2       /* TRIANGLEFAN */
#define VCR_CS_IL       3       /* INDEXEDTRIANGLELIST */
#define VCR_CS_IL2      4       /* INDEXEDTRIANGLELIST2 */
#define VCR_CS_IS       5       /* INDEXEDTRIANGLESTRIP */
#define VCR_CS_IF       6       /* INDEXEDTRIANGLEFAN */
#define VCR_CS_IMM      7       /* TRIANGLEFAN_IMM */
#define VCR_CS_FAMILIES 8       /* vcr_d3dctx's cs_cmds[8], cs_tris[8] */

static ULONG cs_sat(ULONG a, ULONG b)       /* a + b, saturating */
{
    return a > 0xffffffffu - b ? 0xffffffffu : a + b;
}

static ULONG cs_x3(ULONG a)                 /* 3a, saturating: vertices at three a triangle */
{
    return a > 0x55555555u ? 0xffffffffu : 3u * a;
}

/* the census at a context's end, INFO, only when it drew (b is the context,
 * as on 513 what 2):
 *   45 each family it used: c=commands d=triangles (the family in the text)
 *   46 part A, if it had S/F/IS/IF/IMM: c=triangles taken d=their vertices
 *   47 part B, if it had IL/IL2: c=STARTs d=CONTs
 *   48 the refusals, if any: c=part A primitives d=part B triangles
 *   49 c=vertices today (three a triangle) d=with parts A and B, an upper bound
 *   50 G53: c=target + state sent first in a call d=again mid-call */
static void census_log(vcr_d3dctx *c)
{
    static const char *const fam[VCR_CS_FAMILIES] = { "L", "S", "F", "IL", "IL2", "IS", "IF",
                                                      "IMM" };
    ULONG id = (ULONG)(c - g_ctx) + 1, f, t = 0, keep, sent;
    for (f = 0; f < VCR_CS_FAMILIES; f++)
        t = cs_sat(t, c->cs_tris[f]);
    if (!t)
        return;                             /* drew nothing: no lines */
    for (f = 0; f < VCR_CS_FAMILIES; f++)
        if (c->cs_cmds[f])
            VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 45, id, c->cs_cmds[f], c->cs_tris[f],
                  "context %u census %s: %u commands, %u triangles", id, fam[f], c->cs_cmds[f],
                  c->cs_tris[f]);
    if (c->cs_cmds[VCR_CS_S] || c->cs_cmds[VCR_CS_F] || c->cs_cmds[VCR_CS_IS] ||
        c->cs_cmds[VCR_CS_IF] || c->cs_cmds[VCR_CS_IMM])
        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 46, id, c->st_tris, c->st_verts,
              "context %u part A: %u tris -> %u vertices, %u prims, %u mode writes", id,
              c->st_tris, c->st_verts, c->st_prims, c->st_modes);
    if (c->cs_cmds[VCR_CS_IL] || c->cs_cmds[VCR_CS_IL2])
        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 47, id, c->au_start, c->au_cont,
              "context %u part B: %u START + %u CONT, %u mode writes, %u cull starts", id,
              c->au_start, c->au_cont, c->au_modes, c->au_cull);
    if (c->st_ref_state || c->st_ref_range || c->au_refused)
        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 48, id, cs_sat(c->st_ref_state, c->st_ref_range),
              c->au_refused,
              "context %u refused: part A %u by state + %u by range prims, part B %u tris", id,
              c->st_ref_state, c->st_ref_range, c->au_refused);
    /* sent: three for each triangle neither part takes, the shadow's own
     * count for the rest. Under saturation the parts may exceed the whole */
    keep = t - (c->st_tris < t ? c->st_tris : t);
    keep -= c->au_tris < keep ? c->au_tris : keep;
    sent = cs_sat(cs_sat(cs_x3(keep), c->st_verts), cs_sat(cs_x3(c->au_start), c->au_cont));
    VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 49, id, cs_x3(t), sent,
          "context %u vertices %u -> %u by parts A+B, an upper bound: no S/W guard", id, cs_x3(t),
          sent);
    VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 50, id, c->cs_first, c->cs_mid,
          "context %u state sent %u times first in a call, %u again mid-call", id, c->cs_first,
          c->cs_mid);
}

/* G49 part A on the chip (Diag\D3DFastSetup bit 2, strip_a below): what it
 * SENT this context - 513 what 51, only when it took a primitive (never with
 * the bit clear). Beside the census's part A line (46): for the primitives
 * taken here the census's planner IS the one that drove the chip, so 46
 * counts what was sent for them, the S/W guard's starts included */
static void strip_a_log(vcr_d3dctx *c)
{
    ULONG id = (ULONG)(c - g_ctx) + 1;
    if (c->st_live_prims)
        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 51, id, c->st_live_tris, c->st_live_verts,
              "context %u part A sent: %u tris -> %u vertices, %u prims, %u S/W trips", id,
              c->st_live_tris, c->st_live_verts, c->st_live_prims, c->st_live_trips);
}

/* G49 part B on the chip (Diag\D3DFastSetup bit 3, strip_b below): what it
 * SENT this context - 513 what 53, only when it took a list (never with the
 * bit clear). Beside the census's part B line (47): for the lists taken here
 * the census's planner IS the one that drove the chip, so 47 counts what was
 * sent for them, the S/W guard's starts included */
static void strip_b_log(vcr_d3dctx *c)
{
    ULONG id = (ULONG)(c - g_ctx) + 1;
    if (c->au_live_prims)
        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 53, id, c->au_live_tris, c->au_live_verts,
              "context %u part B sent: %u tris -> %u vertices, %u lists, %u S/W trips", id,
              c->au_live_tris, c->au_live_verts, c->au_live_prims, c->au_live_trips);
}

static void ctx_free(vcr_d3dctx *c)
{
    /* the Direct3D baseline (G03), armed: its count, right after the
     * "%u DrawPrimitives2, %u triangles" a host script parses - that part
     * stays byte for byte. Unarmed the line is the one it always was: the
     * ring keeps 95 characters, and real runs already reach the end */
    char bl[24];
    bl[0] = 0;
    if (c->pd && c->pd->d3d_base)
        vcr_snprintf(bl, sizeof bl, ", %u baselines", c->baselines);
    VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 2, (ULONG)(c - g_ctx) + 1, c->dp2s, c->tris,
          "context %u gone: %u DrawPrimitives2, %u triangles%s, %u clears, %u unparsed, "
          "%u texture flushes", (ULONG)(c - g_ctx) + 1, c->dp2s, c->tris, bl, c->clears,
          c->unparsed, c->tex_flushes);
    census_log(c);              /* G49's census and shadow planner (45-50): only if it drew */
    strip_a_log(c);             /* G49 part A, D3DFastSetup bit 2 (51): only if it sent */
    strip_b_log(c);             /* G49 part B, D3DFastSetup bit 3 (53): only if it sent */
    if (c->tex_refusals)        /* textures the chip could not use; 0 on a clean run */
        VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 43, (ULONG)(c - g_ctx) + 1, c->tex_refusals,
              c->tex_refusals < TEXREFUSE_LOGGED ? c->tex_refusals : TEXREFUSE_LOGGED,
              "context %u: %u texture refusals (%u logged)", (ULONG)(c - g_ctx) + 1,
              c->tex_refusals, c->tex_refusals < TEXREFUSE_LOGGED ? c->tex_refusals
                                                                  : TEXREFUSE_LOGGED);
    if (c->fifo_skipped)        /* the stale command FIFO guard (G01); 0 when unarmed */
        VcrDd(VCR_LV_WARN, VCR_EV_DD_ENGINE, VCR_DDE_FG_CTX_GONE, c->fifo_skipped,
              (ULONG)(c - g_ctx) + 1, 0,
              "context %u gone after %u call(s) skipped: a Glide command FIFO was on",
              (ULONG)(c - g_ctx) + 1, c->fifo_skipped);
    fast_log(c);                /* D3DFastSetup / D3DFeat bit 1; unarmed: one test */
    if (c->pd)
        VcrDd2dSync(c->pd);
    if (c->pd && c->pd->trt)    /* tiled targets: the last image to DirectDraw's memory */
        VcrDdTrtCtxGone(c->pd, (ULONG)(c - g_ctx) + 1);
    if (c->pd)                  /* D3DFeat bit 1: the profile so far; unarmed: one test */
        VcrDdProfLog(c->pd, "context gone");
    if (c->fpu)
        EngFreeMem(c->fpu);
    memset(c, 0, sizeof *c);
}

/* Diag\\D3DCmdFifo (vcrdd_cmdfifo.c): the PDEV's LAST Direct3D context gone -
 * its command FIFO drained and off, and its counters said (515 what 6-8).
 * Another context of the PDEV still open: nothing */
static void cf_ctx_gone(VCR_PDEV *pd)
{
    ULONG i;
    if (!pd || !pd->cf.on)
        return;
    for (i = 0; i < MAX_CTX; i++)
        if (g_ctx[i].in_use && g_ctx[i].pd == pd)
            return;
    VcrDdCfIdle(pd, VCR_CF_D_CTXGONE);
}

static DWORD APIENTRY D3d_ContextDestroy(LPD3DNTHAL_CONTEXTDESTROYDATA p)
{
    vcr_d3dctx *c = ctx_of(p->dwhContext);
    VCR_PDEV *pd = c ? c->pd : NULL;
    if (c)
        ctx_free(c);
    cf_ctx_gone(pd);
    p->ddrval = c ? DD_OK : D3DNTHAL_CONTEXT_BAD;
    return DDHAL_DRIVER_HANDLED;
}

static DWORD APIENTRY D3d_ContextDestroyAll(LPD3DNTHAL_CONTEXTDESTROYALLDATA p)
{
    ULONG i;
    for (i = 0; i < MAX_CTX; i++)
        if (g_ctx[i].in_use && g_ctx[i].pid == p->dwPID) {
            VCR_PDEV *pd = g_ctx[i].pd;
            ctx_free(&g_ctx[i]);
            cf_ctx_gone(pd);
        }
    p->ddrval = DD_OK;
    return DDHAL_DRIVER_HANDLED;
}

/* ---- drawing ------------------------------------------------------------------------------ */

typedef struct dp2walk {
    vcr_d3dctx   *c;
    const UCHAR  *vb;           /* vertex 0 */
    ULONG         nverts, stride;
    vcr3d_draw    d;
    int           drawable;     /* a target, pre-transformed vertices, the engine */
    int           prepared;     /* target + state sent since the last change */
    ULONG         set_off[8], nsets;    /* texture coordinate sets in a vertex */
    int           fifo_checked, fifo_skip;  /* this call's stale-FIFO answer (fifo_blocked) */
    int           based;        /* this call's Direct3D baseline was attempted (baseline(), G03) */
    int           flip_ok;      /* this call's target was checked against a pending flip
                                 * (flip_check, Diag\\D3DSafe bit 4); SETRENDERTARGET clears it */
    int           trt_ok;       /* this call's target and Z had their DRAW use (trt_check,
                                 * Diag\\D3DFeat bit 0); SETRENDERTARGET clears it */
    int           state_sent;   /* G49's census for G53: prepare() sent target + state in
                                 * this call already (c->cs_first, then c->cs_mid) */
} dp2walk;

static BOOL fvf_layout(DWORD fvf, ULONG *stride, ULONG *diff, ULONG *tex, ULONG *spec,
                       ULONG *set_off, ULONG *nsets)
{
    ULONG off = 16, ntex = (fvf & D3DFVF_TEXCOUNT_MASK) >> D3DFVF_TEXCOUNT_SHIFT, i;
    if ((fvf & D3DFVF_POSITION_MASK) != D3DFVF_XYZRHW)
        return FALSE;
    if (fvf & D3DFVF_RESERVED1)
        off += 4;
    *diff = 0;
    if (fvf & D3DFVF_DIFFUSE) {
        *diff = off;
        off += 4;
    }
    *spec = 0;
    if (fvf & D3DFVF_SPECULAR) {
        *spec = off;
        off += 4;
    }
    *tex = off;
    for (i = 0; i < ntex; i++) {
        ULONG sz = (fvf >> (16 + 2 * i)) & 3;       /* 0: 2 floats, 1: 3, 2: 4, 3: 1 */
        if (i < 8)
            set_off[i] = off;
        off += sz == 0 ? 8 : sz == 1 ? 12 : sz == 2 ? 16 : 4;
    }
    *nsets = ntex;
    *stride = off;
    if (!ntex)
        *tex = 0;
    return TRUE;
}

/* a bound texture the CPU wrote (any level of it): flush the TMU's cache */
static void flush_written(vcr_d3dctx *c, PDD_SURFACE_LOCAL s)
{
    PDD_SURFACE_LOCAL m;
    vcr_texlod t;
    int dirty = 0, n = 0;
    if (!s || !s->lpGbl)
        return;
    for (m = s; m && n < 12; m = next_mip(m), n++)
        if (SF_IS(m, SF_DIRTY)) {
            dirty = 1;
            m->dwReserved1 &= ~SF_DIRTY;
        }
    if (!dirty)
        return;
    if (c->pd->tex_ext) {
        /* the VSA-100 path: the register base (munged), and the texture-port
         * write-back only for what it has always been proven on - a 16 bpp
         * texture no wider than 256, below 16 MB (~0: none; include/
         * vcr_texlod.h vcr_tex_writeback_addr) */
        vcr_texlod_ext x;
        ULONG kind, tmfmt;
        if (!ext_layout(c->pd, s, &kind, &tmfmt, &x))
            return;
        VcrDd3dTexFlush(c->pd, x.t.base,
                        vcr_tex_writeback_addr(kind, x.tbig, (ULONG)s->lpGbl->fpVidMem));
        c->tex_flushes++;
        return;
    }
    if (vcr_texlod_compute(s->lpGbl->wWidth, s->lpGbl->wHeight, 2,
                           (ULONG)s->lpGbl->lPitch, (ULONG)s->lpGbl->fpVidMem, &t))
        return;
    VcrDd3dTexFlush(c->pd, t.base, (ULONG)s->lpGbl->fpVidMem);
    c->tex_flushes++;
}

/* The stale command FIFO guard (G01, vcrdd_2d.c VcrDdFifoGuard) at a
 * drawable decision - DrawPrimitives2, Clear2, SETRENDERTARGET: a Glide
 * command FIFO that is on drops every triangle sent through the setup unit,
 * so a call the guard could not clear is skipped, as exclusive_pid's always
 * was. ONE check per call, never per triangle: the first decision that gets
 * this far asks, and a SETRENDERTARGET later in the same call keeps that
 * answer. Diag\\D3DSafe bit 0 only: unarmed it answers 0 before any read. */
static int fifo_blocked(dp2walk *w, ULONG where)
{
    vcr_d3dctx *c = w->c;
    ULONG r;
    if (!c->pd->fifo_guard)
        return 0;
    if (w->fifo_checked)
        return w->fifo_skip;
    w->fifo_checked = 1;
    r = VcrDdFifoGuard(c->pd, where);
    w->fifo_skip = vcr_fifo_blocked(r) ? 1 : 0;
    if (w->fifo_skip) {
        c->fifo_skipped++;
        if (!c->fifo_logged) {
            c->fifo_logged = 1;
            VcrDd(VCR_LV_WARN, VCR_EV_DD_ENGINE, VCR_DDE_FG_SKIPPED, where, r,
                  (ULONG)(c - g_ctx) + 1,
                  "context %u: %s skipped, a Glide command FIFO is on - %s (owner %u, "
                  "cmdFifo0 baseSize %x, cmdFifo1 %x); once per context", (ULONG)(c - g_ctx) + 1,
                  where == VCR_FG_AT_CLEAR2 ? "Clear2" : where == VCR_FG_AT_SETRT ?
                  "SETRENDERTARGET" : "DrawPrimitives2", VcrDdFifoAnswer(r), c->pd->fg_owner,
                  c->pd->fg_bs & 0xffff, c->pd->fg_bs >> 16);
        }
    }
    return w->fifo_skip;
}

/* The Direct3D baseline (G03, Diag\\D3DSafe bit 1; include/vcr_3dseq.h has
 * the 22 writes and why): the 3D state the HAL draws through but never
 * programs - chip mask, sliCtrl, the 2PPC exit, the TMU chroma range,
 * combineMode, aaCtrl, stencil at every depth, the FBI chroma range, clip
 * rectangle 1 - put back to what the legacy path assumes. Measured on .124:
 * after an OpenGL title, System Shock 2's Direct3D drew only its lightmaps,
 * through the extended combine MesaFX left in combineMode.
 *
 * ONCE PER CALL THAT DRAWS, before the call's first 3D register write:
 * prepare() and clear_rects() ask first, and between them they cover every
 * 3D write the HAL makes (the texture flush, the target, the state, the
 * clears and the triangles all come after one of them). A call that never
 * draws (state only, or not drawable) writes nothing, and nothing foreign
 * runs inside one call - the DDI holds the display lock, and while a Glide
 * owner holds the chip nothing is drawable.
 *
 * Per call, not once at ContextCreate: what runs BETWEEN two calls of a live
 * context can rewrite these registers under it. A Glide (or OpenGL) session
 * that starts and ends while a D3D context stays open does exactly that, and
 * so does a PDEV swap - XP builds a new PDEV at every mode change and every
 * Glide session runs on a PDEV of its own, so ownership remembered at
 * creation is not the chip's after one. A write made once at ContextCreate
 * would be stale by the next draw. Cost: 22 posted writes and 3 status reads
 * per drawing call (design G03 2.7: ~4-6 us).
 *
 * OFF MEANS OFF: unarmed (pd->d3d_base 0 - the default, and always on a
 * Banshee/Voodoo3) this returns TRUE at its first test, before any register
 * read or write, and the HAL's register traffic is the proven driver's.
 * Armed, `based` is set BEFORE the write - one attempt per call. A write that
 * fails is VcrDdRoom's give-up: acceleration is already off (every later
 * VcrDdRoom in the call answers FALSE at once), or - with the FIFO guard
 * armed - the engine was reset and only that operation was dropped. FALSE
 * takes the path a failed state write always took: prepare() skips this
 * primitive, clear_rects() this clear. The rest of the call is NOT baselined
 * again; after a guard reset its remaining draws see the reset engine's
 * registers, and the next call baselines again (not yet measured on
 * silicon). The context's FIRST baseline also reads
 * what the last writer left (log-only, vcr_3dseq.h): one WARN, with the six
 * values, once per context. */
static BOOL baseline(dp2walk *w)
{
    vcr_d3dctx *c = w->c;
    ULONG v[6], found;
    if (!c->pd->d3d_base || w->based)   /* unarmed: out here, nothing read or written */
        return TRUE;
    w->based = 1;
    if (!c->residue_read) {
        c->residue_read = 1;
        if (VcrDd3dResidue(c->pd, v)) {
            found = vcr_3d_residue_found(v[0], v[1], v[2], v[4], v[5]);
            if (found)
                VcrDd(VCR_LV_WARN, VCR_EV_DD_ENGINE, VCR_DDE_G03_RESIDUE, found, (ULONG)(c - g_ctx) + 1, v[2],
                      "context %u residue: rm %x fbz %x stencil %x/%x clip1 %x/%x",
                      (ULONG)(c - g_ctx) + 1, v[0], v[1], v[2], v[3], v[4], v[5]);
        }
    }
    if (!VcrDd3dBaseline(c->pd))
        return FALSE;
    c->baselines++;
    return TRUE;
}

/* Diag\\D3DSafe bit 4: before the call's first write into its target, wait
 * while that target is the front a pending flip is taking off the screen
 * (include/vcr_flip.h; the wait is VcrDdFlipWaitTarget's). ONCE per call and
 * target: SETRENDERTARGET clears flip_ok, so a new target is checked too.
 * Unarmed (pd->flip_wait 0, the default) it costs one test and calls nothing. */
/* Diag\\D3DFeat bit 0: before the call's first 3D write, the DRAW use of the
 * target's and the Z's linear blocks - a copy back into the shadow when the
 * CPU or the 2D engine wrote the block since (vcr_tiledrt.h). Once per call
 * and target; unarmed it costs one test. */
static void trt_check(dp2walk *w)
{
    vcr_d3dctx *c = w->c;
    if (w->trt_ok)
        return;
    w->trt_ok = 1;
    if (!c->pd->trt)
        return;
    if (c->rt && c->rt->lpGbl)
        VcrDdTrtUse(c->pd, c->rt, VCR_TRT_USE_DRAW);
    /* a Z drawn LINEAR this call (beside a linear colour buffer) that has a
     * shadow from another target: its linear block is the one written, so it
     * gets the shadow's image first and counts as newer after (a 2D write) */
    if (c->target.z_on && c->zb && c->zb->lpGbl)
        VcrDdTrtUse(c->pd, c->zb, c->target.aux_word ? VCR_TRT_USE_DRAW : VCR_TRT_USE_BLT_DST);
}

static void flip_check(dp2walk *w)
{
    if (w->flip_ok)
        return;
    w->flip_ok = 1;
    if (w->c->pd->flip_wait)
        VcrDdFlipWaitTarget(w->c->pd, w->c->target.rt_off);
}

/* Diag\\D3DFastSetup bits 0 and 4 (G58 parts A and B, include/vcr_vtxplan.h):
 * the parameters this draw sets up and how its colour travels, decided in the
 * ONE place every state send passes - prepare(), right before VcrDd3dState -
 * so the sSetupMode the chip is given and the payload vertex_seq() sends
 * cannot disagree. With the bits clear vcr_vtx_setup returns its input: sm is
 * compute_regs' bits as prepare() left them, packed 0 - the proven vertex of
 * 8/11/14 words and its command. f.tmu_own_w is 0: no texture here is
 * projected (G92 sets it) */
static void vtx_plan(dp2walk *w)
{
    vcr_d3dctx *c = w->c;
    ULONG fast = c->pd->d3d_fast;
    vcr_vtx_facts f;
    f.wfbi_is_rhw = !w->d.fog_vertex;
    f.tmu_own_w = 0;
    c->regs.setupMode = vcr_vtx_setup(c->regs.setupMode, fast, &f);
    w->d.sm = c->regs.setupMode & VCR_SM_PARAMS;
    w->d.packed = (fast & VCR_FS_PACKED) != 0;
}

static BOOL prepare(dp2walk *w)
{
    vcr_d3dctx *c = w->c;
    if (!w->drawable)
        return FALSE;
    trt_check(w);                                   /* D3DFeat bit 0, before any 3D write */
    flip_check(w);                                  /* D3DSafe bit 4, before any 3D write */
    if (!baseline(w))                               /* G03, before any 3D write; unarmed: TRUE */
        return FALSE;
    if (g_vcr_eng_resets != c->eng_resets_seen) {   /* G01: the guard reset the engine */
        c->eng_resets_seen = g_vcr_eng_resets;
        w->prepared = 0;                            /* target + state are not the chip's now */
    }
    if (g_tex_writes != c->tex_writes_seen) {       /* one compare per triangle */
        c->tex_writes_seen = g_tex_writes;
        if (c->dirty)
            compute_regs(c);                        /* the surfaces about to be bound */
        flush_written(c, c->tex_surf0);
        flush_written(c, c->tex_surf1);
        w->prepared = 0;                            /* the flush moved texBaseAddr */
    }
    if (w->prepared && !c->dirty)
        return TRUE;
    compute_regs(c);
    {
        ULONG i0 = c->tss[D3DTSS_TEXCOORDINDEX] & 7, i1 = c->tss1[D3DTSS_TEXCOORDINDEX] & 7;
        /* TMU0 reads stage 1's set when there are two stages, else stage 0's */
        ULONG s0 = c->regs.textured1 ? i1 : i0;
        if (c->tex_ok && s0 < w->nsets && (!c->regs.textured1 || i0 < w->nsets)) {
            w->d.textured = 1;
            w->d.tex_off = w->set_off[s0];
            VcrDd3dTexScale(&w->d, c->tex_w, c->tex_h);
            w->d.textured1 = c->regs.textured1;
            if (w->d.textured1) {
                w->d.tex1_off = w->set_off[i0];
                VcrDd3dTexScale1(&w->d, c->tex1_w, c->tex1_h);
            }
        } else {
            w->d.textured = w->d.textured1 = 0;
            c->regs.textured = c->regs.textured1 = 0;
            c->regs.fbzColorPath &= ~CP_TEXTURE;
            c->regs.setupMode &= ~(SM_W0 | SM_ST0 | SM_W1 | SM_ST1);
        }
    }
    w->d.fog_vertex = c->fog_vertex && w->d.spec_off;
    if (c->fog_vertex && !w->d.spec_off)
        c->regs.fogMode = 0;            /* vertex fog without a factor: none */
    vtx_plan(w);                        /* D3DFastSetup bits 0, 4: sm, packed */
    if (!VcrDd3dTarget(c->pd, &c->target) || !VcrDd3dState(c->pd, &c->regs))
        return FALSE;
    w->prepared = 1;
    /* G49's census, for G53: target + state really sent - the call's first,
     * or again mid-call. Counts only; saturating */
    if (!w->state_sent) {
        w->state_sent = 1;
        if (c->cs_first != 0xffffffffu)
            c->cs_first++;
    } else if (c->cs_mid != 0xffffffffu) {
        c->cs_mid++;
    }
    return TRUE;
}

/* the setup dwords a triangle's vertices really WROTE (fast_log's payload
 * line, 513 what 35): what vcrdd_3d.c emit() counted into pd->vtx_sent since
 * `before` - the writes, not the plan, so a builder that sent other words
 * than vtx_plan decided shows; a give-up part-way counts what did go out.
 * pd->vtx_sent moves only with D3DFastSetup or D3DFeat bit 1 armed (else
 * this adds 0). Saturating: a 26 M-triangle Halo session at 45 a triangle is
 * 1.17 G, which still fits */
static void payload(dp2walk *w, ULONG before)
{
    ULONG add = w->c->pd->vtx_sent - before;
    w->c->payload = w->c->payload > 0xffffffffu - add ? 0xffffffffu : w->c->payload + add;
}

static void tri(dp2walk *w, ULONG a, ULONG b, ULONG cc)
{
    ULONG sent;
    if (a >= w->nverts || b >= w->nverts || cc >= w->nverts || !prepare(w))
        return;
    sent = w->c->pd->vtx_sent;
    if (VcrDd3dTriangle(w->c->pd, &w->d, w->vb + a * w->stride, w->vb + b * w->stride,
                        w->vb + cc * w->stride)) {
        w->c->tris++;
        if (w->c->pd->prof_on)          /* D3DFeat bit 1 */
            w->c->pd->prof.tris++;
    }
    payload(w, sent);
}

static const UCHAR *imm_tri(dp2walk *w, const UCHAR *v0, const UCHAR *v1, const UCHAR *v2)
{
    ULONG sent;
    if (!prepare(w))
        return v2;
    sent = w->c->pd->vtx_sent;
    if (VcrDd3dTriangle(w->c->pd, &w->d, v0, v1, v2)) {
        w->c->tris++;
        if (w->c->pd->prof_on)          /* D3DFeat bit 1 */
            w->c->pd->prof.tris++;
    }
    payload(w, sent);
    return v2;
}

static WORD rw(const UCHAR *p)
{
    return (WORD)(p[0] | (p[1] << 8));
}

static DWORD rd(const UCHAR *p)
{
    return (DWORD)p[0] | ((DWORD)p[1] << 8) | ((DWORD)p[2] << 16) | ((DWORD)p[3] << 24);
}

/* ---- G49's census, the walk's side (see census_log): one primitive's shadow ---------------- */
#define VCR_CS_NONE      0      /* a TRIANGLELIST: no part takes it */
#define VCR_CS_A         1      /* part A takes it */
#define VCR_CS_A_STATE   2      /* part A refuses it: strip_ok() */
#define VCR_CS_A_RANGE   3      /* part A refuses it: a vertex or index out of range */
#define VCR_CS_B         4      /* part B autostrips it */
#define VCR_CS_B_STATE   5      /* part B refuses it: strip_ok() */

typedef struct cs_prim {
    vcr_strip     st;           /* the planner */
    ULONG         part;         /* VCR_CS_NONE ... VCR_CS_B_STATE */
    ULONG         fan;          /* part A: a fan (F, IF, IMM) */
    ULONG         cull;         /* part B: culling on - compute_regs' SM_CULL */
    ULONG         t0;           /* c->tris when the primitive began */
    ULONG         tris, verts, starts, conts, modes, culls;  /* its steps (< 2^16 triangles) */
    ULONG         live;         /* strip_a (part A, bit 2) or strip_b (part B, bit 3) took it */
    ULONG         mode;         /* ... with the state's sSetupMode, which their ends put back */
} cs_prim;

/* the planner may continue on this state (G49 4.3): Gouraud shading and a
 * solid fill - an unset 0 counts as both (ctx_defaults leaves them 0). Flat
 * is drawn Gouraud on either path today; this is where a feature that needs
 * per-triangle setup (G24 flat, wireframe, G25's two passes) will refuse */
static int strip_ok(const vcr_d3dctx *c)
{
    DWORD fill = c->rs[D3DRENDERSTATE_FILLMODE];
    return c->rs[D3DRENDERSTATE_SHADEMODE] != D3DSHADE_FLAT && fill != D3DFILL_POINT &&
           fill != D3DFILL_WIREFRAME;
}

/* each of the n relative indices at p names a vertex of the buffer */
static int cs_idx_ok(const UCHAR *p, ULONG n, ULONG s, ULONG nverts)
{
    ULONG j;
    for (j = 0; j < n; j++)
        if (s + rw(p + j * 2) >= nverts)
            return 0;
    return 1;
}

static void cs_begin(vcr_d3dctx *c, cs_prim *cp, ULONG part)
{
    cp->part = part;
    cp->t0 = c->tris;
    cp->tris = cp->verts = cp->starts = cp->conts = cp->modes = cp->culls = 0;
    vcr_strip_open(&cp->st);
}

/* a primitive's end: its family's command and the triangles it drew */
static ULONG cs_family(vcr_d3dctx *c, const cs_prim *cp, ULONG f)
{
    ULONG drew = c->tris - cp->t0;
    c->cs_cmds[f] = cs_sat(c->cs_cmds[f], 1);
    c->cs_tris[f] = cs_sat(c->cs_tris[f], drew);
    return drew;
}

/* part A (S, F, IS, IF, IMM): would the strip path take it. One that draws
 * nothing (n = 0 among them) is counted by cs_a_end in neither column */
static void cs_a_begin(vcr_d3dctx *c, cs_prim *cp, int in_range, ULONG fan)
{
    cs_begin(c, cp, !strip_ok(c) ? VCR_CS_A_STATE : !in_range ? VCR_CS_A_RANGE : VCR_CS_A);
    cp->fan = fan;
}

/* a part A step that reached the chip, counted: three vertices for a START,
 * one for a CONT, and a mode write when it had one */
static void cs_a_count(cs_prim *cp, const vcr_strip_step *o)
{
    cp->tris++;
    cp->verts += o->kind == VCR_ST_START ? 3 : 1;
    cp->modes += o->set_mode;
}

/* triangle k of a part A primitive, its D3D vertices (tri()'s order) and
 * whether it reached the chip */
static void cs_a_tri(cs_prim *cp, ULONG k, ULONG v0, ULONG v1, ULONG v2, int drawn)
{
    vcr_strip_step o;
    if (cp->part != VCR_CS_A)
        return;
    if (!drawn) {
        vcr_strip_break(&cp->st);
        return;
    }
    vcr_strip_seq(&cp->st, cp->fan, k, v0, v1, v2, &o);
    cs_a_count(cp, &o);
}

static void cs_a_end(vcr_d3dctx *c, cs_prim *cp, ULONG f)
{
    if (!cs_family(c, cp, f))
        return;                             /* drew nothing: neither taken nor refused */
    if (cp->part == VCR_CS_A) {
        c->st_prims = cs_sat(c->st_prims, 1);
        c->st_tris = cs_sat(c->st_tris, cp->tris);
        c->st_verts = cs_sat(c->st_verts, cp->verts);
        c->st_modes = cs_sat(c->st_modes, cp->modes + vcr_strip_close(&cp->st));
    } else if (cp->part == VCR_CS_A_STATE) {
        c->st_ref_state = cs_sat(c->st_ref_state, 1);
    } else if (cp->part == VCR_CS_A_RANGE) {
        c->st_ref_range = cs_sat(c->st_ref_range, 1);
    }
}

/* part B (IL, IL2): culling as compute_regs sets SM_CULL - the state the
 * triangles are drawn with, constant within a primitive */
static void cs_b_begin(vcr_d3dctx *c, cs_prim *cp)
{
    DWORD cull = c->rs[D3DRENDERSTATE_CULLMODE];
    cs_begin(c, cp, strip_ok(c) ? VCR_CS_B : VCR_CS_B_STATE);
    cp->cull = cull == D3DCULL_CCW || cull == D3DCULL_CW;
}

/* a part B step that reached the chip, counted: a START or a CONT, its
 * vertices (three, or one), a mode write when it had one, a culling restart */
static void cs_b_count(cs_prim *cp, const vcr_strip_step *o)
{
    cp->tris++;
    if (o->kind == VCR_ST_START)
        cp->starts++;
    else
        cp->conts++;
    cp->verts += o->kind == VCR_ST_START ? 3 : 1;
    cp->modes += o->set_mode;
    cp->culls += o->why == VCR_ST_WHY_CULL;
}

static void cs_b_tri(cs_prim *cp, ULONG a, ULONG b, ULONG cc, int drawn)
{
    vcr_strip_step o;
    if (cp->part != VCR_CS_B)
        return;
    if (!drawn) {
        vcr_strip_break(&cp->st);
        return;
    }
    vcr_strip_tri(&cp->st, a, b, cc, cp->cull, NULL, &o);   /* no y: the shadow sees no vertex */
    cs_b_count(cp, &o);
}

static void cs_b_end(vcr_d3dctx *c, cs_prim *cp, ULONG f)
{
    ULONG drew = cs_family(c, cp, f);
    if (cp->part == VCR_CS_B) {
        c->au_tris = cs_sat(c->au_tris, cp->tris);
        c->au_start = cs_sat(c->au_start, cp->starts);
        c->au_cont = cs_sat(c->au_cont, cp->conts);
        c->au_modes = cs_sat(c->au_modes, cp->modes + vcr_strip_close(&cp->st));
        c->au_cull = cs_sat(c->au_cull, cp->culls);
    } else {
        c->au_refused = cs_sat(c->au_refused, drew);
    }
}

/* ---- G49 part A on the chip: explicit strips and fans continued (D3DFastSetup bit 2) --------
 * Design evidence/d3dplan_1112/designs/G49.md 4.3; default OFF. strip_a() runs
 * at the head of each part A case's loop and answers where today's loop
 * starts:
 *   0 - unarmed (bit 2 clear: nothing read, written or counted - today's
 *       walk, register for register), refused, or nothing to draw: the case
 *       draws every triangle as it always did;
 *   1 - prepare() failed: today's first tri() would have skipped triangle 0
 *       after that very call, so today's loop draws the rest;
 *   n - it drew them all, or the engine was given up (FAIL with g2d_ok 0:
 *       the primitive stops, as every later write would fail at once);
 *   k + 1 - the G01 FIFO guard RECOVERED a stall at triangle k (FAIL with
 *       g2d_ok still 1: the engine was reset and the stalled operation
 *       dropped): triangle k is lost, as on today's path, and today's
 *       tri()/imm_tri() draw k + 1..n-1, three vertices each - their
 *       prepare() re-sends target and state first (g_vcr_eng_resets moved);
 *   k - the S/W guard stopped continuation at triangle k (RESTART, nothing
 *       of it written): today's tri()/imm_tri() draw k..n-1, three vertices
 *       each, and the planner is `single` for them.
 * It takes what the census's part A takes - strip_ok() and every vertex in
 * range: cp->part == VCR_CS_A - with a triangle to draw, a stride, and the
 * command FIFO off (its ring carries independent triangles: G47's packet 3
 * takes this plan in P6, 4.7). prepare() ONCE: nothing between two
 * triangles of one primitive can change the state (4.3). The planner is the
 * census's own (cp->st), so the shadow's counts for a primitive taken here
 * are what was sent. strip_a_end() after the case's loop puts SM_FAN back:
 * outside a strip or fan primitive the chip's sSetupMode is the state's */

/* vertex j of a part A primitive - s + j (S, F), s + index j (IS, IF: idx),
 * or inline vertex j (IMM: imm) - its data, and its id for the planner (a
 * vertex number; an IMM's inline position, as the census names it) */
static const UCHAR *st_vtx(const dp2walk *w, ULONG s, const UCHAR *idx, const UCHAR *imm,
                           ULONG j, ULONG *id)
{
    if (imm) {
        *id = j;
        return imm + j * w->stride;
    }
    *id = idx ? s + rw(idx + j * 2) : s + j;
    return w->vb + *id * w->stride;
}

static ULONG strip_a(dp2walk *w, cs_prim *cp, ULONG n, ULONG s, const UCHAR *idx,
                     const UCHAR *imm)
{
    vcr_d3dctx *c = w->c;
    VCR_PDEV *pd = c->pd;
    vcr_strip_step o;
    ULONG k, r, sent, trips = 0, next = n;
    cp->live = 0;
    if (!(pd->d3d_fast & VCR_FS_STRIP))
        return 0;
    if (pd->cf.on || pd->cf.armed || cp->part != VCR_CS_A || !n || !w->stride)
        return 0;
    if (!prepare(w)) {                      /* today's tri(0) after the same call */
        vcr_strip_break(&cp->st);           /* ... and the census's cs_a_tri(0, not drawn) */
        return 1;
    }
    cp->live = 1;
    cp->mode = c->regs.setupMode;           /* what prepare() sent: SM_FAN clear */
    sent = pd->vtx_sent;
    for (k = 0; k < n; k++) {
        /* triangle k in D3D order - tri()'s: a strip's odd one swaps its first
         * two, a fan's is (0, k + 1, k + 2) - so its new vertex is the third */
        ULONG j0 = cp->fan ? 0 : (k & 1) ? k + 1 : k, j1 = cp->fan || !(k & 1) ? k + 1 : k;
        ULONG i0, i1, i2, smode;
        const UCHAR *v0 = st_vtx(w, s, idx, imm, j0, &i0), *v1 = st_vtx(w, s, idx, imm, j1, &i1),
                    *v2 = st_vtx(w, s, idx, imm, k + 2, &i2);
        vcr_strip_seq(&cp->st, cp->fan, k, i0, i1, i2, &o);
        smode = !o.set_mode ? VCR3D_NO_MODE : o.fan ? cp->mode | SM_FAN : cp->mode;
        if (o.kind == VCR_ST_START)
            r = VcrDd3dStripStart(pd, &w->d, smode, v0, v1, v2);
        else
            r = VcrDd3dStripNext(pd, &w->d, smode, v2);
        if (r == VCR3D_ST_FAIL || r == VCR3D_ST_RESTART) {
            vcr_strip_break(&cp->st);       /* not drawn here */
            if (r == VCR3D_ST_RESTART) {
                cp->st.single = 1;          /* the rest: today's three-vertex triangles */
                trips++;
                next = k;
            } else if (pd->g2d_ok) {
                /* the G01 guard RECOVERED the stall (the engine reset,
                 * acceleration on): triangle k is lost, as on today's path,
                 * and today's loop draws the rest - prepare() re-sends the
                 * state first */
                cp->st.single = 1;
                next = k + 1;
            }
            break;
        }
        c->tris++;
        if (pd->prof_on)                    /* D3DFeat bit 1 */
            pd->prof.tris++;
        cs_a_count(cp, &o);                 /* the census counts what was sent */
        if (r == VCR3D_ST_BIG && !cp->st.single) {  /* drawn; no continuation from here */
            vcr_strip_break(&cp->st);
            cp->st.single = 1;
            trips++;
        }
    }
    payload(w, sent);
    c->st_live_prims = cs_sat(c->st_live_prims, 1);
    c->st_live_trips = cs_sat(c->st_live_trips, trips);
    return next;
}

/* a part A primitive is over. One strip_a took: its triangles and vertices
 * as SENT - the census's own count for it, today's loop's three-vertex rest
 * after a RESTART or a recovered stall included - and a fan's SM_FAN put
 * back, after that rest. Not put back (the engine given up, or a stall the
 * guard recovered right here): the next draw sends the whole state */
static void strip_a_end(dp2walk *w, cs_prim *cp)
{
    vcr_d3dctx *c = w->c;
    VCR_PDEV *pd = c->pd;
    ULONG sent;
    if (!cp->live)
        return;
    c->st_live_tris = cs_sat(c->st_live_tris, cp->tris);
    c->st_live_verts = cs_sat(c->st_live_verts, cp->verts);
    if (!cp->st.fan)
        return;
    sent = pd->vtx_sent;
    if (!VcrDd3dSetupMode(pd, cp->mode))
        w->prepared = 0;
    payload(w, sent);
}

/* ---- G49 part B on the chip: indexed lists autostripped (D3DFastSetup bit 3) ---------------
 * Design evidence/d3dplan_1112/designs/G49.md 4.3; default OFF, and
 * independent of bit 2 (section 5): bit 3 alone arms part B alone. 3dfx's NT
 * HAL autostripped exactly these two opcodes (design 3.2): a triangle that
 * shares the edge the setup unit keeps goes as one vertex and sDrawTriCMD.
 * strip_b() runs at the head of IL's and IL2's loops and answers where
 * today's loop starts, as strip_a() does:
 *   0 - unarmed (bit 3 clear: nothing read, written or counted - today's
 *       walk, register for register), refused (strip_ok(): VCR_CS_B_STATE),
 *       the command FIFO on or armed, nothing to draw, no stride;
 *   n - it drew them all, or the engine was given up (FAIL with g2d_ok 0);
 *   k + 1 - prepare() failed at triangle k, the first in range: today's
 *       tri(k) would have skipped it after that very call, and today's loop
 *       draws the rest (the planner `single`, so the census counts STARTs);
 *   k + 1 - the G01 FIFO guard RECOVERED a stall at triangle k (FAIL with
 *       g2d_ok still 1): triangle k is lost, as on today's path, and today's
 *       tri() draws k + 1..n-1 - its prepare() re-sends target and state;
 *   k - the S/W guard stopped continuation at triangle k (RESTART, nothing
 *       of it written): today's tri() draws k..n-1, three vertices each.
 * The triangles are tri()'s, in D3D order: IL's absolute indices (base 0),
 * IL2's start + relative ones, `rec` bytes a triangle. One out of range is
 * skipped, as tri() skips it, and breaks the strip (vcr_strip_break). The
 * range is checked first and prepare() runs ONCE, at the first triangle in
 * range - tri()'s own order, so a list with none in range sends nothing.
 * Culling as the state SENT: SM_CULL in the sSetupMode prepare() left
 * (compute_regs sets it for CW and CCW - the census's cull too). Each DP2
 * command opens the planner (cs_b_begin): no autostrip across commands
 * (4.9). The planner is the census's (cp->st), so for a list taken here 47
 * counts what was sent; strip_b_end() puts SM_FAN back after the case's loop.
 * The y-tie rule (2026-12-24 review): the planner gets the three sVy words
 * the builder writes (VcrDd3dStripY - the FPU file; the walk runs inside the
 * FP bracket) and continues no triangle whose two vertices on one y the
 * setup unit's y sort would take in another order than a START - its start
 * values and gradients would be another vertex's, a LSB apart */
static ULONG strip_b(dp2walk *w, cs_prim *cp, ULONG n, const UCHAR *t, ULONG rec, ULONG base)
{
    vcr_d3dctx *c = w->c;
    VCR_PDEV *pd = c->pd;
    vcr_strip_step o;
    ULONG i, q, r, fan0, smode, id[3], before = 0, trips = 0, next = n;
    unsigned yk[3];                             /* the planner's y keys: its own type */
    cp->live = 0;
    if (!(pd->d3d_fast & VCR_FS_AUTOSTRIP))
        return 0;
    if (cp->part != VCR_CS_B || pd->cf.on || pd->cf.armed || !n || !w->stride)
        return 0;
    for (i = 0; i < n; i++) {
        for (q = 0; q < 3; q++)
            id[q] = base + rw(t + i * rec + q * 2);
        if (id[0] >= w->nverts || id[1] >= w->nverts || id[2] >= w->nverts) {
            vcr_strip_break(&cp->st);           /* skipped, as tri() skips it */
            continue;
        }
        if (!cp->live) {                        /* the first triangle in range */
            if (!prepare(w)) {
                /* today's tri(i) after the same call; today's loop draws the
                 * rest, three vertices each (after a stall the G01 guard
                 * recovered, its prepare() succeeds again), so the census's
                 * planner is single for them: it counts what is sent */
                vcr_strip_break(&cp->st);
                cp->st.single = 1;
                return i + 1;
            }
            cp->live = 1;
            cp->mode = c->regs.setupMode;       /* what prepare() sent: SM_FAN clear */
            cp->cull = (cp->mode & SM_CULL) != 0;
            before = pd->vtx_sent;
        }
        fan0 = cp->st.fan;                      /* what the chip holds */
        for (q = 0; q < 3; q++)                 /* the y sort's keys: the sVy words */
            yk[q] = VcrDd3dStripY(&w->d, w->vb + id[q] * w->stride);
        vcr_strip_tri(&cp->st, id[0], id[1], id[2], cp->cull, yk, &o);
        smode = o.set_mode ? cp->mode | (o.fan ? SM_FAN : 0) : VCR3D_NO_MODE;
        if (o.kind == VCR_ST_CONT)
            r = VcrDd3dStripNext(pd, &w->d, smode, w->vb + o.v[0] * w->stride);
        else
            r = VcrDd3dStripStart(pd, &w->d, smode, w->vb + o.v[0] * w->stride,
                                  w->vb + o.v[1] * w->stride, w->vb + o.v[2] * w->stride);
        if (r == VCR3D_ST_RESTART) {
            /* the S/W guard: nothing of this step was written, its mode
             * write neither - the chip keeps the fan bit it had - and
             * today's tri() draws triangle i and the rest */
            vcr_strip_break(&cp->st);
            cp->st.fan = fan0;
            cp->st.single = 1;
            trips++;
            next = i;
            break;
        }
        if (r == VCR3D_ST_FAIL) {
            /* not drawn here. Whether its mode write reached the chip is
             * not known - a give-up can stop part-way through the step -
             * so the fan bit counts as on if the chip had it or the step
             * set it: strip_b_end then puts the state's sSetupMode back, or
             * (the engine given up) leaves the walk unprepared */
            vcr_strip_break(&cp->st);
            cp->st.fan |= fan0;
            if (pd->g2d_ok) {
                /* the G01 guard RECOVERED the stall (the engine reset, on):
                 * triangle i is lost, as on today's path, and today's loop
                 * draws the rest - prepare() re-sends the state first */
                cp->st.single = 1;
                next = i + 1;
            }
            break;
        }
        c->tris++;
        if (pd->prof_on)                        /* D3DFeat bit 1 */
            pd->prof.tris++;
        cs_b_count(cp, &o);                     /* the census counts what was sent */
        if (r == VCR3D_ST_BIG && !cp->st.single) {  /* drawn; no continuation from here */
            trips++;
            vcr_strip_break(&cp->st);
            cp->st.single = 1;
        }
    }
    if (!cp->live)
        return next;                            /* none in range: nothing sent */
    payload(w, before);
    c->au_live_prims = cs_sat(c->au_live_prims, 1);
    c->au_live_trips = cs_sat(c->au_live_trips, trips);
    return next;
}

/* a part B list is over. One strip_b took: its triangles and vertices as
 * SENT - the census's own count, today's loop's three-vertex rest after a
 * RESTART or a recovered stall included - and, when the chip holds SM_FAN
 * (vcr_strip_close says so), the state's sSetupMode put back after that
 * rest, the write counted where cs_b_end would count it. Not put back (the
 * engine given up, or a stall the guard recovered right here): the next
 * draw sends the whole state */
static void strip_b_end(dp2walk *w, cs_prim *cp)
{
    vcr_d3dctx *c = w->c;
    VCR_PDEV *pd = c->pd;
    ULONG before;
    if (!cp->live)
        return;
    c->au_live_tris = cs_sat(c->au_live_tris, cp->tris);
    c->au_live_verts = cs_sat(c->au_live_verts, cp->verts);
    if (vcr_strip_close(&cp->st)) {
        cp->modes++;
        before = pd->vtx_sent;
        if (!VcrDd3dSetupMode(pd, cp->mode))
            w->prepared = 0;
        payload(w, before);
    }
}

static void set_rs(dp2walk *w, DWORD st, DWORD v, LPDWORD rstates)
{
    vcr_d3dctx *c = w->c;
    if (st >= RS_MAX)
        return;
    if (rstates)
        rstates[st] = v;
    if (st == D3DRENDERSTATE_TEXTUREHANDLE)     /* the legacy spelling of stage 0's texture */
        c->tex_handle = v;
    if (c->rs[st] != v || st == D3DRENDERSTATE_TEXTUREHANDLE) {
        c->rs[st] = v;
        c->dirty = 1;
    }
    {
        /* DirectX 5's texture render states (TEXTUREMAG/MIN, TEXTUREADDRESS/U/V)
         * onto stage 0, which is all the HAL draws from: without this every
         * DX5 title (Jedi Knight, MotS) drew point-sampled (vcr_legacyrs.h) */
        unsigned long ts_st[VCR_LEGACYRS_MAX], ts_v[VCR_LEGACYRS_MAX];
        int k, n = vcr_legacy_rs_to_tss(st, v, ts_st, ts_v);
        for (k = 0; k < n; k++)
            if (ts_st[k] < TSS_MAX && c->tss[ts_st[k]] != ts_v[k]) {
                c->tss[ts_st[k]] = ts_v[k];
                c->dirty = 1;
            }
    }
}

static void clear_rects(dp2walk *w, DWORD flags, DWORD color, DWORD zbits, const RECTL *r,
                        ULONG n)
{
    vcr_d3dctx *c = w->c;
    ULONG what = (flags & D3DCLEAR_TARGET ? VCR3D_CLEAR_COLOR : 0) |
                 (flags & D3DCLEAR_ZBUFFER ? VCR3D_CLEAR_Z : 0);
    if (!w->drawable || !what)
        return;
    trt_check(w);                       /* D3DFeat bit 0, before the clear writes the target */
    flip_check(w);                      /* D3DSafe bit 4, before the clear writes the target */
    if (baseline(w) &&                  /* G03, before the target; unarmed: TRUE */
        VcrDd3dTarget(c->pd, &c->target) &&
        VcrDd3dClear(c->pd, &c->target, what, color, zbits, r, n))
        c->clears++;
    c->dirty = 1;               /* the clear rewrote fbzMode and c1 */
    w->prepared = 0;
}

/* copy one level's rectangle (TEXBLT): system or video memory to video memory */
static void texblt_level(VCR_PDEV *pd, PDD_SURFACE_LOCAL d, PDD_SURFACE_LOCAL s, LONG dx, LONG dy,
                         const RECTL *r)
{
    PUCHAR dp, sp;
    ULONG bpp, rows, bytes, y;
    LONG sx = r->left, sy = r->top;
    bpp = surf_bpp(pd, d) / 8;
    if (!bpp || bpp != surf_bpp(pd, s) / 8 || r->right <= sx || r->bottom <= sy ||
        r->right > (LONG)s->lpGbl->wWidth || r->bottom > (LONG)s->lpGbl->wHeight ||
        dx < 0 || dy < 0 || dx + (r->right - sx) > (LONG)d->lpGbl->wWidth ||
        dy + (r->bottom - sy) > (LONG)d->lpGbl->wHeight)
        return;
    rows = (ULONG)(r->bottom - sy);
    bytes = (ULONG)(r->right - sx) * bpp;
    if ((ULONG)d->lpGbl->fpVidMem + (dy + rows - 1) * (ULONG)d->lpGbl->lPitch + dx * bpp + bytes >
        pd->cjVram)
        return;
    dp = (PUCHAR)pd->pvRamBase + (ULONG)d->lpGbl->fpVidMem + dy * d->lpGbl->lPitch + dx * bpp;
    if (in_vidmem(s))
        sp = (PUCHAR)pd->pvRamBase + (ULONG)s->lpGbl->fpVidMem;
    else
        sp = (PUCHAR)s->lpGbl->fpVidMem;        /* system memory: a pointer in the caller */
    sp += sy * s->lpGbl->lPitch + sx * bpp;
    for (y = 0; y < rows; y++)
        memcpy(dp + y * d->lpGbl->lPitch, sp + y * s->lpGbl->lPitch, bytes);
}

/* one level of a compressed TEXBLT (Diag\\D3DBigTex bit 1): whole 4x4 blocks
 * in D3D's order on both sides - the rectangle rounded out to blocks, the
 * destination moved by the same amount, every row bounded by both levels and
 * by video memory. A rectangle whose destination is not block-aligned with
 * its source is not copied (never at a wrong place). */
static void texblt_dxt_level(VCR_PDEV *pd, PDD_SURFACE_LOCAL d, PDD_SURFACE_LOCAL s, LONG dx,
                             LONG dy, const RECTL *r)
{
    DWORD fcc = surf_fcc(d);
    ULONG blk = dxt_block(fcc), dbw, dbh, sbw, sbh, rows, bytes, dstride, sstride, y;
    LONG bx0, by0, bx1, by1, dbx, dby;
    PUCHAR dp, sp;
    if (fcc != surf_fcc(s) || !dxt_class(fcc) ||
        r->left < 0 || r->top < 0 || r->right <= r->left || r->bottom <= r->top ||
        r->right > (LONG)s->lpGbl->wWidth || r->bottom > (LONG)s->lpGbl->wHeight ||
        dx < 0 || dy < 0 || ((dx - r->left) & 3) || ((dy - r->top) & 3))
        return;
    dbw = (d->lpGbl->wWidth + 3) / 4;
    dbh = (d->lpGbl->wHeight + 3) / 4;
    sbw = (s->lpGbl->wWidth + 3) / 4;
    sbh = (s->lpGbl->wHeight + 3) / 4;
    bx0 = r->left / 4;
    by0 = r->top / 4;
    bx1 = (r->right + 3) / 4;
    by1 = (r->bottom + 3) / 4;
    dbx = dx / 4;
    dby = dy / 4;
    if (bx1 > (LONG)sbw || by1 > (LONG)sbh || dbx + (bx1 - bx0) > (LONG)dbw ||
        dby + (by1 - by0) > (LONG)dbh)
        return;
    rows = (ULONG)(by1 - by0);
    bytes = (ULONG)(bx1 - bx0) * blk;
    dstride = dbw * blk;
    sstride = sbw * blk;
    if ((ULONG)d->lpGbl->fpVidMem + (dby + rows - 1) * dstride + dbx * blk + bytes > pd->cjVram)
        return;
    dp = (PUCHAR)pd->pvRamBase + (ULONG)d->lpGbl->fpVidMem + dby * dstride + dbx * blk;
    if (in_vidmem(s))
        sp = (PUCHAR)pd->pvRamBase + (ULONG)s->lpGbl->fpVidMem;
    else
        sp = (PUCHAR)s->lpGbl->fpVidMem;        /* system memory: a pointer in the caller */
    sp += by0 * sstride + bx0 * blk;
    for (y = 0; y < rows; y++)
        memcpy(dp + y * dstride, sp + y * sstride, bytes);
}

/* TEXBLT copies the rectangle of the top level and the matching rectangle of
 * every smaller level the two chains share */
static void texblt(dp2walk *w, const D3DNTHAL_DP2TEXBLT *t)
{
    vcr_d3dctx *c = w->c;
    VCR_PDEV *pd = c->pd;
    PDD_SURFACE_LOCAL d = handle_get(c->ddlcl, t->dwDDDestSurface),
                      s = handle_get(c->ddlcl, t->dwDDSrcSurface);
    RECTL r = t->rSrc;
    LONG dx = t->pDest.x, dy = t->pDest.y;
    ULONG n = 0;
    if (!d || !s || !in_vidmem(d) || !d->lpGbl || !s->lpGbl)
        return;                                 /* dest 0 = a preload hint */
    if (pd->tex_dxt && (surf_fcc(d) || surf_fcc(s))) {
        /* compressed (Diag\\D3DBigTex bit 1): by blocks, level by level; the
         * rectangle halves as below, the blocks round it out */
        VcrDd2dSync(pd);
        VcrDdD3dTexWritten(d);
        while (d && s && n++ < 12) {
            texblt_dxt_level(pd, d, s, dx, dy, &r);
            d = next_mip(d);
            s = next_mip(s);
            r.left >>= 1;
            r.top >>= 1;
            r.right = r.right > 1 ? r.right >> 1 : 1;
            r.bottom = r.bottom > 1 ? r.bottom >> 1 : 1;
            if (r.right <= r.left)
                r.right = r.left + 1;
            if (r.bottom <= r.top)
                r.bottom = r.top + 1;
            dx >>= 1;
            dy >>= 1;
        }
        return;
    }
    VcrDd2dSync(pd);                            /* queued triangles may still sample it */
    VcrDdD3dTexWritten(d);
    while (d && s && n++ < 12) {
        texblt_level(pd, d, s, dx, dy, &r);
        d = next_mip(d);
        s = next_mip(s);
        r.left >>= 1;
        r.top >>= 1;
        r.right = r.right > 1 ? r.right >> 1 : 1;
        r.bottom = r.bottom > 1 ? r.bottom >> 1 : 1;
        if (r.right <= r.left)
            r.right = r.left + 1;
        if (r.bottom <= r.top)
            r.bottom = r.top + 1;
        dx >>= 1;
        dy >>= 1;
    }
}

/* the fixed record size of an opcode we skip, or 0 for "variable / unknown" */
static ULONG rec_size(BYTE op)
{
    switch (op) {
    case D3DNTDP2OP_VIEWPORTINFO:     return sizeof(D3DNTHAL_DP2VIEWPORTINFO);
    case D3DNTDP2OP_WINFO:            return sizeof(D3DNTHAL_DP2WINFO);
    case D3DNTDP2OP_SETPALETTE:       return sizeof(D3DNTHAL_DP2SETPALETTE);
    case D3DNTDP2OP_ZRANGE:           return sizeof(D3DNTHAL_DP2ZRANGE);
    case D3DNTDP2OP_SETMATERIAL:      return sizeof(D3DNTHAL_DP2SETMATERIAL);
    case D3DNTDP2OP_CREATELIGHT:      return sizeof(D3DNTHAL_DP2CREATELIGHT);
    case D3DNTDP2OP_SETTRANSFORM:     return sizeof(D3DNTHAL_DP2SETTRANSFORM);
    case D3DNTDP2OP_STATESET:         return sizeof(D3DNTHAL_DP2STATESET);
    case D3DNTDP2OP_SETPRIORITY:      return sizeof(D3DNTHAL_DP2SETPRIORITY);
    case D3DNTDP2OP_SETTEXLOD:        return sizeof(D3DNTHAL_DP2SETTEXLOD);
    case D3DNTDP2OP_SETCLIPPLANE:     return sizeof(D3DNTHAL_DP2SETCLIPPLANE);
    default:                        return 0;
    }
}

#define NEED(n)  do { if ((ULONG)(end - p) < (ULONG)(n)) goto bad; } while (0)
/* to the stream's next DWORD (cmds-relative: an IMM's vertex data starts
 * there), NEEDing the pad like any other bytes. Aligning first stepped p past
 * end when the stream ended inside the pad, and NEED reads a negative
 * remainder as a huge one: every later check passed, and a 14-byte stream
 * drew 100 triangles from the 3,264 bytes after it (2026-12-23) */
#define NEED_PAD4() do { ULONG pad_ = (0u - (ULONG)(p - cmds)) & 3; NEED(pad_); p += pad_; } while (0)

static HRESULT walk(dp2walk *w, const UCHAR *cmds, ULONG len, LPDWORD rstates, DWORD *erroff)
{
    const UCHAR *p = cmds, *end = cmds + len;
    vcr_d3dctx *c = w->c;
    cs_prim cp;                 /* G49's census: the drawing case's shadow (counts only) */
    BYTE op = 0;                /* the command being walked: bad: logs it, never p[0] (p may be end) */
    while (p < end) {
        const UCHAR *hdr = p;
        ULONG n, i, sz;
        op = p[0];              /* p < end: in the stream, even when the header is not */
        NEED(sizeof(D3DNTHAL_DP2COMMAND));
        n = rw(p + 2);
        p += sizeof(D3DNTHAL_DP2COMMAND);
        switch (op) {
        case D3DNTDP2OP_RENDERSTATE:
            NEED(n * 8);
            for (i = 0; i < n; i++)
                set_rs(w, rd(p + i * 8), rd(p + i * 8 + 4), rstates);
            p += n * 8;
            break;
        case D3DNTDP2OP_TEXTURESTAGESTATE:
            NEED(n * 8);
            for (i = 0; i < n; i++) {
                WORD stage = rw(p + i * 8), st = rw(p + i * 8 + 2);
                DWORD v = rd(p + i * 8 + 4);
                DWORD *ts = stage == 0 ? c->tss : stage == 1 ? c->tss1 : NULL;
                DWORD *th = stage == 0 ? &c->tex_handle : &c->tex_handle1;
                if (!ts || st >= TSS_MAX)
                    continue;
                if (st == D3DTSS_TEXTUREMAP) {
                    *th = v;
                    c->dirty = 1;
                    VcrDd(VCR_LV_DEBUG, VCR_EV_DD_D3D, 14, stage, v, 0, "stage %u texture %u",
                          stage, v);
                } else if (ts[st] != v) {
                    ts[st] = v;
                    c->dirty = 1;
                }
            }
            p += n * 8;
            break;
        case D3DNTDP2OP_TRIANGLELIST: {
            ULONG s;
            NEED(2);
            s = rw(p);
            p += 2;
            cs_begin(c, &cp, VCR_CS_NONE);          /* census: counted, never stripped */
            for (i = 0; i < n; i++)
                tri(w, s + 3 * i, s + 3 * i + 1, s + 3 * i + 2);
            cs_family(c, &cp, VCR_CS_L);
            break;
        }
        case D3DNTDP2OP_TRIANGLESTRIP: {
            ULONG s;
            NEED(2);
            s = rw(p);
            p += 2;
            cs_a_begin(c, &cp, s + n + 1 < w->nverts, 0);       /* census: part A */
            for (i = strip_a(w, &cp, n, s, NULL, NULL); i < n; i++) {     /* G49 A: bit 2 */
                ULONG t0 = c->tris;
                if (i & 1)
                    tri(w, s + i + 1, s + i, s + i + 2);    /* keep the winding */
                else
                    tri(w, s + i, s + i + 1, s + i + 2);
                cs_a_tri(&cp, i, (i & 1) ? s + i + 1 : s + i, (i & 1) ? s + i : s + i + 1,
                         s + i + 2, c->tris != t0);
            }
            strip_a_end(w, &cp);
            cs_a_end(c, &cp, VCR_CS_S);
            break;
        }
        case D3DNTDP2OP_TRIANGLEFAN: {
            ULONG s;
            NEED(2);
            s = rw(p);
            p += 2;
            cs_a_begin(c, &cp, s + n + 1 < w->nverts, 1);       /* census: part A */
            for (i = strip_a(w, &cp, n, s, NULL, NULL); i < n; i++) {     /* G49 A: bit 2 */
                ULONG t0 = c->tris;
                tri(w, s, s + i + 1, s + i + 2);
                cs_a_tri(&cp, i, s, s + i + 1, s + i + 2, c->tris != t0);
            }
            strip_a_end(w, &cp);
            cs_a_end(c, &cp, VCR_CS_F);
            break;
        }
        case D3DNTDP2OP_INDEXEDTRIANGLELIST:          /* absolute v1 v2 v3 wFlags */
            NEED(n * 8);
            cs_b_begin(c, &cp);                     /* census: part B */
            for (i = strip_b(w, &cp, n, p, 8, 0); i < n; i++) {           /* G49 B: bit 3 */
                ULONG t0 = c->tris;
                tri(w, rw(p + i * 8), rw(p + i * 8 + 2), rw(p + i * 8 + 4));
                cs_b_tri(&cp, rw(p + i * 8), rw(p + i * 8 + 2), rw(p + i * 8 + 4), c->tris != t0);
            }
            strip_b_end(w, &cp);
            cs_b_end(c, &cp, VCR_CS_IL);
            p += n * 8;
            break;
        case D3DNTDP2OP_INDEXEDTRIANGLELIST2: {       /* start, then v1 v2 v3 relative */
            ULONG s;
            NEED(2 + n * 6);
            s = rw(p);
            p += 2;
            cs_b_begin(c, &cp);                     /* census: part B */
            for (i = strip_b(w, &cp, n, p, 6, s); i < n; i++) {           /* G49 B: bit 3 */
                ULONG t0 = c->tris;
                tri(w, s + rw(p + i * 6), s + rw(p + i * 6 + 2), s + rw(p + i * 6 + 4));
                cs_b_tri(&cp, s + rw(p + i * 6), s + rw(p + i * 6 + 2), s + rw(p + i * 6 + 4),
                         c->tris != t0);
            }
            strip_b_end(w, &cp);
            cs_b_end(c, &cp, VCR_CS_IL2);
            p += n * 6;
            break;
        }
        case D3DNTDP2OP_INDEXEDTRIANGLESTRIP:
        case D3DNTDP2OP_INDEXEDTRIANGLEFAN: {         /* start, then n + 2 relative indices */
            ULONG s, fan = op == D3DNTDP2OP_INDEXEDTRIANGLEFAN;
            NEED(2 + (n + 2) * 2);
            s = rw(p);
            p += 2;
            cs_a_begin(c, &cp, cs_idx_ok(p, n + 2, s, w->nverts), fan);    /* census: part A */
            for (i = strip_a(w, &cp, n, s, p, NULL); i < n; i++) {        /* G49 A: bit 2 */
                ULONG a = s + rw(p + i * 2), b = s + rw(p + (i + 1) * 2),
                      cc = s + rw(p + (i + 2) * 2);
                ULONG t0 = c->tris;
                if (op == D3DNTDP2OP_INDEXEDTRIANGLEFAN)
                    tri(w, s + rw(p), b, cc);
                else if (i & 1)
                    tri(w, b, a, cc);
                else
                    tri(w, a, b, cc);
                cs_a_tri(&cp, i, fan ? s + rw(p) : (i & 1) ? b : a, fan ? b : (i & 1) ? a : b, cc,
                         c->tris != t0);
            }
            strip_a_end(w, &cp);
            cs_a_end(c, &cp, fan ? VCR_CS_IF : VCR_CS_IS);
            p += (n + 2) * 2;
            break;
        }
        case D3DNTDP2OP_TRIANGLEFAN_IMM: {            /* edge flags, then n + 2 inline vertices */
            const UCHAR *v;
            NEED(4);
            p += 4;
            NEED_PAD4();                            /* vertex data is DWORD aligned */
            NEED((n + 2) * w->stride);
            v = p;
            cs_a_begin(c, &cp, 1, 1);               /* census: part A, inline: in range */
            for (i = strip_a(w, &cp, n, 0, NULL, v); i < n && w->stride; i++) {  /* G49 A */
                ULONG t0 = c->tris;
                imm_tri(w, v, v + (i + 1) * w->stride, v + (i + 2) * w->stride);
                cs_a_tri(&cp, i, 0, i + 1, i + 2, c->tris != t0);  /* ids: the inline positions */
            }
            strip_a_end(w, &cp);
            cs_a_end(c, &cp, VCR_CS_IMM);
            p += (n + 2) * w->stride;
            break;
        }
        case D3DNTDP2OP_LINELIST_IMM:                 /* 2n inline vertices: not drawn yet */
            NEED_PAD4();
            NEED(2 * n * w->stride);
            p += 2 * n * w->stride;
            break;
        case D3DNTDP2OP_POINTS:                       /* n x {wCount, wVStart}: not drawn yet */
            NEED(n * 4);
            p += n * 4;
            break;
        case D3DNTDP2OP_LINELIST:
        case D3DNTDP2OP_LINESTRIP:
            NEED(2);
            p += 2;
            break;
        case D3DNTDP2OP_INDEXEDLINELIST:
            NEED(n * 4);
            p += n * 4;
            break;
        case D3DNTDP2OP_INDEXEDLINELIST2:
            NEED(2 + n * 4);
            p += 2 + n * 4;
            break;
        case D3DNTDP2OP_INDEXEDLINESTRIP:
            NEED(2 + (n + 1) * 2);
            p += 2 + (n + 1) * 2;
            break;
        case D3DNTDP2OP_UPDATEPALETTE:
            for (i = 0; i < n; i++) {
                NEED(8);
                sz = rw(p + 6);
                p += 8;
                NEED(sz * 4);
                p += sz * 4;
            }
            break;
        case D3DNTDP2OP_SETRENDERTARGET:
            NEED(n * 8);
            for (i = 0; i < n; i++) {
                PDD_SURFACE_LOCAL rt = handle_get(c->ddlcl, rd(p + i * 8)),
                                  zb = handle_get(c->ddlcl, rd(p + i * 8 + 4));
                if (!rt)
                    VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 4, rd(p + i * 8), rd(p + i * 8 + 4), 0,
                          "SETRENDERTARGET: no surface for handle %u", rd(p + i * 8));
                if (rt) {
                    ULONG bits;
                    c->rt = rt;
                    c->zb = zb;
                    bits = target_of(c);
                    if (in_vidmem(rt) && !c->target.fmt)
                        target_refused(c, bits, "SETRENDERTARGET (not drawn)");
                    VcrDd3dDrawTarget(&w->d, &c->target);   /* the Z scale follows it */
                    c->dirty = 1;
                    w->prepared = 0;
                    w->flip_ok = 0;     /* the new target is checked against a flip too */
                    w->trt_ok = 0;      /* and has its own DRAW use (tiled targets) */
                    /* drawable follows the NEW target: one refused (or not in
                     * video memory) is empty (fmt 0), and a walk that could
                     * draw into the old one must not carry on into it. An
                     * accepted target at offset 0 IS drawable - the heap
                     * starts there (vcrdd_3d.h) */
                    w->drawable = c->pd->g2d_ok && !c->pd->exclusive_pid &&
                                  c->target.fmt && (c->target.rt_pitch & 0xf) == 0;
                    w->drawable = w->drawable && !fifo_blocked(w, VCR_FG_AT_SETRT);
                }
            }
            p += n * 8;
            break;
        case D3DNTDP2OP_CLEAR: {                      /* flags color depth stencil, n RECTs */
            NEED(16 + n * sizeof(RECT));
            clear_rects(w, rd(p), rd(p + 4), rd(p + 8), (const RECTL *)(p + 16), n);
            p += 16 + n * sizeof(RECT);
            break;
        }
        case D3DNTDP2OP_TEXBLT:
            NEED(n * sizeof(D3DNTHAL_DP2TEXBLT));
            for (i = 0; i < n; i++) {
                D3DNTHAL_DP2TEXBLT t;
                memcpy(&t, p + i * sizeof t, sizeof t);
                VcrDd(VCR_LV_DEBUG, VCR_EV_DD_D3D, 13, t.dwDDDestSurface, t.dwDDSrcSurface,
                      ((ULONG)t.rSrc.right << 16) | (ULONG)t.rSrc.bottom,
                      "TEXBLT %u <- %u (%dx%d)", t.dwDDDestSurface, t.dwDDSrcSurface,
                      t.rSrc.right - t.rSrc.left, t.rSrc.bottom - t.rSrc.top);
                texblt(w, &t);
            }
            p += n * sizeof(D3DNTHAL_DP2TEXBLT);
            break;
        case VCR_D3DOP_EXIT:
            /* DX5 execute-buffer EXIT (D3DOP_EXIT = 11): DP2 reuses the execute
             * buffer's opcode numbers (1/2/3/8 are the same instructions), so
             * an execute-buffer title's stream arrives here ending in EXIT.
             * It ends the stream - it is not an unknown command. Answering
             * COMMAND_UNPARSED at it sent Jedi Knight (DX5) down D3DIM's
             * fallback, which reallocated the buffer and crashed in a rep
             * movsd to 0xbf7ffffc (.124, V5 6000, 2026-09-28); every one of
             * the 47 "unparsed" was 4 bytes before the end of its stream. */
            return DD_OK;
        case D3DNTDP2OP_EXT:
            NEED(8);
            sz = rd(p + 4);
            NEED(8 + sz);
            p += 8 + sz;
            break;
        default:
            sz = rec_size(op);
            if (sz) {
                NEED(n * sz);
                p += n * sz;
                break;
            }
            /* unknown: the runtime parses it, and tells us where to resume */
            if (g_parse_unknown) {
                PVOID next = NULL;
                HRESULT hr = g_parse_unknown((LPVOID)hdr, &next);
                c->unparsed++;
                if (SUCCEEDED(hr) && next && (const UCHAR *)next > hdr &&
                    (const UCHAR *)next <= end) {
                    p = (const UCHAR *)next;
                    break;
                }
            }
            *erroff = (DWORD)(hdr - cmds);
            VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 5, op, *erroff, len, "DP2: opcode %u unparsed at %u",
                  op, *erroff);
            return D3DNTERR_COMMAND_UNPARSED;
        }
    }
    return DD_OK;
bad:
    VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 6, op, (ULONG)(p - cmds), len,
          "DP2: stream ends inside a command at %u of %u", (ULONG)(p - cmds), len);
    *erroff = (DWORD)(p - cmds);
    return D3DNTERR_COMMAND_UNPARSED;
}

static DWORD APIENTRY D3d_DrawPrimitives2(LPD3DNTHAL_DRAWPRIMITIVES2DATA p)
{
    vcr_d3dctx *c = ctx_of(p->dwhContext);
    dp2walk w;
    const UCHAR *cmds;
    ULONG diff = 0, tex = 0, spec = 0, nsets = 0;
    HRESULT hr;

    /* the Direct3D credit (D3DFastSetup bit 1, G48) is earned and spent INSIDE
     * one call: dropped at its entry and at its exit, because between two
     * calls anything may write the PCI FIFO (each call then pays one refill
     * read). The bad-context return between writes nothing */
    if (c)
        vcr_cr_drop(&c->pd->cr);
    p->dwErrorOffset = 0;
    if (!c || !p->lpDDCommands || !p->lpDDCommands->lpGbl) {
        p->ddrval = D3DNTHAL_CONTEXT_BAD;
        return DDHAL_DRIVER_HANDLED;
    }
    c->dp2s++;
    memset(&w, 0, sizeof w);
    w.c = c;
    if (fvf_layout(p->dwVertexType, &w.stride, &diff, &tex, &spec, w.set_off, &nsets)) {
        if (p->dwFlags & D3DNTHALDP2_USERMEMVERTICES)
            w.vb = (const UCHAR *)p->lpVertices;
        else if (p->lpDDVertex && p->lpDDVertex->lpGbl)
            w.vb = (const UCHAR *)p->lpDDVertex->lpGbl->fpVidMem;
        if (w.vb) {
            w.vb += p->dwVertexOffset;
            w.nverts = p->dwVertexLength;
        }
    }
    cmds = (const UCHAR *)p->lpDDCommands->lpGbl->fpVidMem + p->dwCommandOffset;
    /* a flip swaps the video memory of the flip chain's surfaces: the target
     * is read from the surface at every call, never kept from the last one */
    {
        ULONG was = c->target.rt_off;
        target_of(c);
        if (c->target.rt_off != was)
            VcrDd(VCR_LV_DEBUG, VCR_EV_DD_D3D, 8, was, c->target.rt_off, c->dp2s,
                  "DP2 %u: target %x -> %x (surface %p)", c->dp2s, was, c->target.rt_off, c->rt);
    }
    /* a target exists when target_of accepted one (fmt), whatever its offset:
     * the heap starts at 0 (vcrdd_3d.h) */
    w.drawable = c->pd->g2d_ok && !c->pd->exclusive_pid && c->target.fmt &&
                 (c->target.rt_pitch & 0xf) == 0;
    w.drawable = w.drawable && !fifo_blocked(&w, VCR_FG_AT_DP2);  /* G01; unarmed: 0, no read */
    EngSaveFloatingPointState(c->fpu, g_fpu_size);
    VcrDd3dDrawInit(&w.d, &c->target);
    w.d.diff_off = diff;
    w.d.tex_off = tex;
    w.d.spec_off = spec;
    w.nsets = nsets;
    hr = walk(&w, cmds, p->dwCommandLength, p->lpdwRStates, &p->dwErrorOffset);
    EngRestoreFloatingPointState(c->fpu);
    if (c->pd->cf.armed)                        /* Diag\\D3DCmdFifo: nothing left behind */
        VcrDdCfFlush(c->pd);
    vcr_cr_drop(&c->pd->cr);                    /* G48: the credit ends with the call */
    p->ddrval = hr;
    return DDHAL_DRIVER_HANDLED;
}

static DWORD APIENTRY D3d_Clear2(LPD3DNTHAL_CLEAR2DATA p)
{
    vcr_d3dctx *c = ctx_of(p->dwhContext);
    dp2walk w;
    ULONG i;
    if (c)                                      /* G48: as DrawPrimitives2 - entry ... */
        vcr_cr_drop(&c->pd->cr);
    if (!c) {
        p->ddrval = D3DNTHAL_CONTEXT_BAD;
        return DDHAL_DRIVER_HANDLED;
    }
    memset(&w, 0, sizeof w);
    w.c = c;
    target_of(c);
    /* the DP2 walk's rule, word for word: target_of already empties a target
     * whose pitch the engine cannot take, and this says so here as well */
    w.drawable = c->pd->g2d_ok && !c->pd->exclusive_pid && c->target.fmt &&
                 (c->target.rt_pitch & 0xf) == 0;
    w.drawable = w.drawable && !fifo_blocked(&w, VCR_FG_AT_CLEAR2);   /* G01; unarmed: 0 */
    EngSaveFloatingPointState(c->fpu, g_fpu_size);
    for (i = 0; i < p->dwNumRects; i++) {
        RECTL r;
        DWORD z;
        r.left = p->lpRects[i].x1;
        r.top = p->lpRects[i].y1;
        r.right = p->lpRects[i].x2;
        r.bottom = p->lpRects[i].y2;
        memcpy(&z, &p->dvFillDepth, 4);
        clear_rects(&w, p->dwFlags, p->dwFillColor, z, &r, 1);
    }
    EngRestoreFloatingPointState(c->fpu);
    if (c->pd->cf.armed)                        /* Diag\\D3DCmdFifo: as DrawPrimitives2 */
        VcrDdCfFlush(c->pd);
    vcr_cr_drop(&c->pd->cr);                    /* ... and exit */
    p->ddrval = DD_OK;
    return DDHAL_DRIVER_HANDLED;
}

/* Diag\\D3DFeat bit 1: the Direct3D calls timed whole - the FIFO waits, the
 * shadows' copies and the FPU save/restore inside them included
 * (include/vcr_prof.h). A call on a context the HAL does not know is not
 * timed (there is no PDEV to count it in). Unarmed: one test. */
static DWORD APIENTRY D3d_DrawPrimitives2Timed(LPD3DNTHAL_DRAWPRIMITIVES2DATA p)
{
    vcr_d3dctx *c = ctx_of(p->dwhContext);
    vcr_cyc t0;
    DWORD rc;
    if (!c || !c->pd || !c->pd->prof_on)
        return D3d_DrawPrimitives2(p);
    t0 = vcr_rdtsc();
    rc = D3d_DrawPrimitives2(p);
    vcr_prof_add(&c->pd->prof, VCR_PROF_DP2, vcr_rdtsc() - t0);
    return rc;
}

static DWORD APIENTRY D3d_Clear2Timed(LPD3DNTHAL_CLEAR2DATA p)
{
    vcr_d3dctx *c = ctx_of(p->dwhContext);
    vcr_cyc t0;
    DWORD rc;
    if (!c || !c->pd || !c->pd->prof_on)
        return D3d_Clear2(p);
    t0 = vcr_rdtsc();
    rc = D3d_Clear2(p);
    vcr_prof_add(&c->pd->prof, VCR_PROF_DP2, vcr_rdtsc() - t0);
    return rc;
}

static DWORD APIENTRY D3d_ValidateTextureStageState(LPD3DNTHAL_VALIDATETEXTURESTAGESTATEDATA p)
{
    p->dwNumPasses = 1;
    p->ddrval = DD_OK;
    return DDHAL_DRIVER_HANDLED;
}

/* ---- DX7 surface handles -------------------------------------------------------------- */

/* The runtime names a COMPLEX surface once, by its root: every surface
 * attached to it - the rest of a flip chain, a mipmap's levels - carries its
 * own handle and is found through the attach lists. A flip chain is a ring,
 * so the walk stops at a surface it has seen. (Without this a fullscreen
 * back buffer is never found: XP does not move video memory between the flip
 * chain's surfaces, it re-targets rendering with SETRENDERTARGET by handle -
 * measured on the 86Box Voodoo3, alternate frames drawn into the front.) */
static void name_surface(PDD_DIRECTDRAW_LOCAL l, PDD_SURFACE_LOCAL s)
{
    PDD_SURFACE_LOCAL seen[32];
    ULONG n = 0, i, k;
    seen[n++] = s;
    for (i = 0; i < n; i++) {
        PDD_SURFACE_LOCAL cur = seen[i];
        PDD_ATTACHLIST a;
        if (cur->lpSurfMore && cur->lpSurfMore->dwSurfaceHandle) {
            /* CreateSurfaceEx doubles as the DESTROY notice: fpVidMem 0 means
             * the handle no longer names this surface */
            if (cur->lpGbl && !cur->lpGbl->fpVidMem) {
                ctx_texture_gone(cur);
                handle_forget(NULL, cur);
            } else
                handle_set(l, cur->lpSurfMore->dwSurfaceHandle, cur);
            ctx_handle_changed(l, cur->lpSurfMore->dwSurfaceHandle);
            VcrDd(VCR_LV_DEBUG, VCR_EV_DD_D3D, 3, cur->lpSurfMore->dwSurfaceHandle,
                  cur->ddsCaps.dwCaps, cur->lpGbl ? (ULONG)cur->lpGbl->fpVidMem : 0,
                  "CreateSurfaceEx %u", cur->lpSurfMore->dwSurfaceHandle);
        }
        for (a = cur->lpAttachList; a && n < 32; a = a->lpLink) {
            if (!a->lpAttached)
                continue;
            for (k = 0; k < n && seen[k] != a->lpAttached; k++)
                ;
            if (k == n)
                seen[n++] = a->lpAttached;
        }
    }
}

static DWORD APIENTRY Dd_CreateSurfaceEx(PDD_CREATESURFACEEXDATA p)
{
    if (p->lpDDSLcl)
        name_surface(p->lpDDLcl, p->lpDDSLcl);
    p->ddRVal = DD_OK;
    return DDHAL_DRIVER_HANDLED;
}

static DWORD APIENTRY Dd_GetDriverState(PDD_GETDRIVERSTATEDATA p)
{
    p->ddRVal = DDERR_UNSUPPORTED;
    return DDHAL_DRIVER_HANDLED;
}

/* A process's DirectDraw object is going away. Also the only point that sees
 * the END of a DirectDraw session that stayed in the desktop's own mode (XP
 * sends no SetExclusiveMode(0) for it and no mode leaves the screen): its flip
 * counters are logged here (vcrdd_ddraw.c VcrDdFlipLocalGone - log IOCTLs
 * only). This callback exists only where the Direct3D half answers
 * GUID_Miscellaneous2Callbacks; elsewhere the other log points remain. */
static DWORD APIENTRY Dd_DestroyDDLocal(PDD_DESTROYDDLOCALDATA p)
{
    ULONG n;
    if (p->pDDLcl && p->pDDLcl->lpGbl && p->pDDLcl->lpGbl->dhpdev)
        VcrDdFlipLocalGone((VCR_PDEV *)p->pDDLcl->lpGbl->dhpdev);
    n = handle_forget(p->pDDLcl, NULL);
    if (n)                      /* the names a game leaves: "left" returns to 0 when it exits */
        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 44, n, g_h.live, g_h.peak,
              "local gone: %u names forgotten, %u left, peak %u, %u slots", n,
              g_h.live, g_h.peak, g_h.cap);
    p->ddRVal = DD_OK;
    return DDHAL_DRIVER_HANDLED;
}

/* ---- registration ------------------------------------------------------------------------- */

static D3DNTHAL_GLOBALDRIVERDATA g_gd;
static D3DNTHAL_CALLBACKS g_cb;
static DDSURFACEDESC g_texfmt[9];          /* 3 16 bpp; + A8R8G8B8 and DXT1-5 (D3DBigTex) */

static void texfmt(DDSURFACEDESC *d, DWORD flags, DWORD r, DWORD g, DWORD b, DWORD a)
{
    memset(d, 0, sizeof *d);
    d->dwSize = sizeof *d;
    d->dwFlags = DDSD_CAPS | DDSD_PIXELFORMAT;
    d->ddsCaps.dwCaps = DDSCAPS_TEXTURE;
    d->ddpfPixelFormat.dwSize = sizeof(DDPIXELFORMAT);
    d->ddpfPixelFormat.dwFlags = DDPF_RGB | flags;
    d->ddpfPixelFormat.dwRGBBitCount = 16;
    d->ddpfPixelFormat.dwRBitMask = r;
    d->ddpfPixelFormat.dwGBitMask = g;
    d->ddpfPixelFormat.dwBBitMask = b;
    d->ddpfPixelFormat.dwRGBAlphaBitMask = a;
}

/* a compressed texture format, as DX7 HALs list them (DDPF_FOURCC) */
static void texfmt_fcc(DDSURFACEDESC *d, DWORD fcc)
{
    memset(d, 0, sizeof *d);
    d->dwSize = sizeof *d;
    d->dwFlags = DDSD_CAPS | DDSD_PIXELFORMAT;
    d->ddsCaps.dwCaps = DDSCAPS_TEXTURE;
    d->ddpfPixelFormat.dwSize = sizeof(DDPIXELFORMAT);
    d->ddpfPixelFormat.dwFlags = DDPF_FOURCC;
    d->ddpfPixelFormat.dwFourCC = fcc;
}

static void prim_caps(D3DPRIMCAPS *c)
{
    memset(c, 0, sizeof *c);
    c->dwSize = sizeof *c;
    c->dwMiscCaps = D3DPMISCCAPS_CULLNONE | D3DPMISCCAPS_CULLCW | D3DPMISCCAPS_CULLCCW |
                    D3DPMISCCAPS_MASKZ;
    c->dwRasterCaps = D3DPRASTERCAPS_DITHER | D3DPRASTERCAPS_ZTEST | D3DPRASTERCAPS_SUBPIXEL |
                      D3DPRASTERCAPS_FOGVERTEX | D3DPRASTERCAPS_FOGTABLE | D3DPRASTERCAPS_WFOG;
    c->dwZCmpCaps = D3DPCMPCAPS_NEVER | D3DPCMPCAPS_LESS | D3DPCMPCAPS_EQUAL |
                    D3DPCMPCAPS_LESSEQUAL | D3DPCMPCAPS_GREATER | D3DPCMPCAPS_NOTEQUAL |
                    D3DPCMPCAPS_GREATEREQUAL | D3DPCMPCAPS_ALWAYS;
    c->dwAlphaCmpCaps = c->dwZCmpCaps;
    c->dwSrcBlendCaps = D3DPBLENDCAPS_ZERO | D3DPBLENDCAPS_ONE | D3DPBLENDCAPS_SRCALPHA |
                        D3DPBLENDCAPS_INVSRCALPHA | D3DPBLENDCAPS_DESTCOLOR |
                        D3DPBLENDCAPS_INVDESTCOLOR | D3DPBLENDCAPS_SRCALPHASAT |
                        D3DPBLENDCAPS_BOTHSRCALPHA | D3DPBLENDCAPS_BOTHINVSRCALPHA;
    c->dwDestBlendCaps = D3DPBLENDCAPS_ZERO | D3DPBLENDCAPS_ONE | D3DPBLENDCAPS_SRCCOLOR |
                         D3DPBLENDCAPS_INVSRCCOLOR | D3DPBLENDCAPS_SRCALPHA |
                         D3DPBLENDCAPS_INVSRCALPHA;
    c->dwShadeCaps = D3DPSHADECAPS_COLORFLATRGB | D3DPSHADECAPS_COLORGOURAUDRGB |
                     D3DPSHADECAPS_ALPHAFLATBLEND | D3DPSHADECAPS_ALPHAGOURAUDBLEND;
    c->dwTextureCaps = D3DPTEXTURECAPS_PERSPECTIVE | D3DPTEXTURECAPS_POW2 |
                       D3DPTEXTURECAPS_ALPHA | D3DPTEXTURECAPS_TRANSPARENCY;
    c->dwTextureFilterCaps = D3DPTFILTERCAPS_NEAREST | D3DPTFILTERCAPS_LINEAR |
                             D3DPTFILTERCAPS_MIPNEAREST | D3DPTFILTERCAPS_LINEARMIPNEAREST |
                             D3DPTFILTERCAPS_MINFPOINT | D3DPTFILTERCAPS_MINFLINEAR |
                             D3DPTFILTERCAPS_MAGFPOINT | D3DPTFILTERCAPS_MAGFLINEAR |
                             D3DPTFILTERCAPS_MIPFPOINT;
    c->dwTextureBlendCaps = D3DPTBLENDCAPS_DECAL | D3DPTBLENDCAPS_MODULATE |
                            D3DPTBLENDCAPS_MODULATEALPHA | D3DPTBLENDCAPS_COPY |
                            D3DPTBLENDCAPS_ADD;
    c->dwTextureAddressCaps = D3DPTADDRESSCAPS_WRAP | D3DPTADDRESSCAPS_CLAMP |
                              D3DPTADDRESSCAPS_INDEPENDENTUV;
}

/* DrvGetDirectDrawInfo: the D3D half of the HAL - only with the 3D engine */
void VcrDdD3dHalInfo(VCR_PDEV *pd, DD_HALINFO *hal)
{
    D3DNTHALDEVICEDESC_V1 *d = &g_gd.hwCaps;
    /* the Z depths offered follow the Z list (GUID_ZPixelFormats), which
     * follows the RENDER depths: DDBD_16 always, DDBD_32 beside it where 32
     * bpp is armed - never by the desktop (vcr_rt_zlist) */
    ULONG zl = vcr_rt_zlist(pd->rt32);
    DWORD zbd = ((zl & VCR_ZL_D16) ? DDBD_16 : 0) |
                ((zl & (VCR_ZL_D24X8 | VCR_ZL_D24S8)) ? DDBD_32 : 0);
    if (!pd->pjRegs || !pd->g2d_ok || pd->d3d_disabled)
        return;
    memset(&g_gd, 0, sizeof g_gd);
    g_gd.dwSize = sizeof g_gd;
    d->dwSize = sizeof *d;
    d->dwFlags = D3DDD_COLORMODEL | D3DDD_DEVCAPS | D3DDD_LINECAPS | D3DDD_TRICAPS |
                 D3DDD_DEVICERENDERBITDEPTH | D3DDD_DEVICEZBUFFERBITDEPTH;
    d->dcmColorModel = D3DCOLOR_RGB;
    d->dwDevCaps = D3DDEVCAPS_FLOATTLVERTEX | D3DDEVCAPS_EXECUTESYSTEMMEMORY |
                   D3DDEVCAPS_TLVERTEXSYSTEMMEMORY | D3DDEVCAPS_TEXTUREVIDEOMEMORY |
                   D3DDEVCAPS_DRAWPRIMTLVERTEX | D3DDEVCAPS_CANRENDERAFTERFLIP |
                   D3DDEVCAPS_DRAWPRIMITIVES2 | D3DDEVCAPS_DRAWPRIMITIVES2EX |
                   D3DDEVCAPS_HWRASTERIZATION;
    prim_caps(&d->dpcTriCaps);
    prim_caps(&d->dpcLineCaps);
    /* 16 bpp targets on every chip; 32 bpp (X8R8G8B8 / A8R8G8B8, with a
     * 32-bit 24+8 Z) on the VSA-100 only - the Banshee/Voodoo3 3D engine has
     * no 32 bpp mode (vcr_rtfmt.h) - and only with Diag\\D3D32 = 1: without
     * it the caps are the proven 16 bpp HAL's, byte for byte. The RENDER
     * depths do not follow the desktop: a 16 bpp fullscreen device made from
     * .124's 32 bpp desktop is the proven lane */
    d->dwDeviceRenderBitDepth = DDBD_16 | (pd->rt32 ? DDBD_32 : 0);
    d->dwDeviceZBufferBitDepth = zbd;
    texfmt(&g_texfmt[0], 0, 0xf800, 0x07e0, 0x001f, 0);
    texfmt(&g_texfmt[1], DDPF_ALPHAPIXELS, 0x7c00, 0x03e0, 0x001f, 0x8000);
    texfmt(&g_texfmt[2], DDPF_ALPHAPIXELS, 0x0f00, 0x00f0, 0x000f, 0xf000);
    g_gd.dwNumTextureFormats = 3;
    /* the VSA-100 texture path, only with its bits (Diag\\D3DBigTex): without
     * them the list is the proven 16 bpp one, entry for entry */
    if (pd->tex_32) {
        texfmt(&g_texfmt[g_gd.dwNumTextureFormats], DDPF_ALPHAPIXELS, 0x00ff0000, 0x0000ff00,
               0x000000ff, 0xff000000u);
        g_texfmt[g_gd.dwNumTextureFormats++].ddpfPixelFormat.dwRGBBitCount = 32;
    }
    if (pd->tex_dxt) {
        texfmt_fcc(&g_texfmt[g_gd.dwNumTextureFormats++], FCC_DXT1);
        texfmt_fcc(&g_texfmt[g_gd.dwNumTextureFormats++], FCC_DXT2);
        texfmt_fcc(&g_texfmt[g_gd.dwNumTextureFormats++], FCC_DXT3);
        texfmt_fcc(&g_texfmt[g_gd.dwNumTextureFormats++], FCC_DXT4);
        texfmt_fcc(&g_texfmt[g_gd.dwNumTextureFormats++], FCC_DXT5);
    }
    g_gd.lpTextureFormats = g_texfmt;

    memset(&g_cb, 0, sizeof g_cb);
    g_cb.dwSize = sizeof g_cb;
    g_cb.ContextCreate = D3d_ContextCreate;
    g_cb.ContextDestroy = D3d_ContextDestroy;
    g_cb.ContextDestroyAll = D3d_ContextDestroyAll;

    hal->lpD3DGlobalDriverData = &g_gd;
    hal->lpD3DHALCallbacks = &g_cb;
    hal->ddCaps.dwCaps |= DDCAPS_3D;
    hal->ddCaps.ddsCaps.dwCaps |= DDSCAPS_3DDEVICE | DDSCAPS_TEXTURE | DDSCAPS_ZBUFFER |
                                  DDSCAPS_MIPMAP;
    hal->ddCaps.dwZBufferBitDepths = zbd;
}

static int geq(const GUID *a, const GUID *b)
{
    return memcmp(a, b, sizeof *a) == 0;
}

static void answer(PDD_GETDRIVERINFODATA p, const void *data, DWORD size)
{
    DWORD n = p->dwExpectedSize < size ? p->dwExpectedSize : size;
    memcpy(p->lpvData, data, n);
    p->dwActualSize = size;
    p->ddRVal = DD_OK;
}

/* GetDriverInfo's Direct3D queries: 1 = answered */
int VcrDdD3dDriverInfo(VCR_PDEV *pd, PDD_GETDRIVERINFODATA p)
{
    static const GUID cb3 = { 0xddf41230, 0xec0a, 0x11d0, { 0xa9, 0xb6, 0x00, 0xaa, 0x00, 0xc0, 0x99, 0x3e } };
    static const GUID ext = { 0x7de41f80, 0x9d93, 0x11d0, { 0x89, 0xab, 0x00, 0xa0, 0xc9, 0x05, 0x41, 0x29 } };
    static const GUID zpf = { 0x93869880, 0x36cf, 0x11d1, { 0x9b, 0x1b, 0x00, 0xaa, 0x00, 0xbb, 0xb8, 0xae } };
    static const GUID misc2 = { 0x406b2f00, 0x3e5a, 0x11d1, { 0xb6, 0x40, 0x00, 0xaa, 0x00, 0xa1, 0xf9, 0x6a } };
    static const GUID unk = { 0x2e04ffa0, 0x98e4, 0x11d1, { 0x8c, 0xe1, 0x00, 0xa0, 0xc9, 0x06, 0x29, 0xa8 } };
    if (!pd || !pd->pjRegs || !pd->g2d_ok || pd->d3d_disabled)
        return 0;
    if (geq(&p->guidInfo, &cb3)) {
        D3DNTHAL_CALLBACKS3 c;
        memset(&c, 0, sizeof c);
        c.dwSize = sizeof c;
        c.dwFlags = D3DNTHAL3_CB32_CLEAR2 | D3DNTHAL3_CB32_DRAWPRIMITIVES2 |
                    D3DNTHAL3_CB32_VALIDATETEXTURESTAGESTATE;
        c.Clear2 = D3d_Clear2Timed;             /* timed when D3DFeat bit 1 is armed */
        c.ValidateTextureStageState = D3d_ValidateTextureStageState;
        c.DrawPrimitives2 = D3d_DrawPrimitives2Timed;   /* timed when D3DFeat bit 1 is armed */
        answer(p, &c, sizeof c);
        return 1;
    }
    if (geq(&p->guidInfo, &ext)) {
        D3DNTHAL_D3DEXTENDEDCAPS x;
        DWORD guard = 0xc5000000u, guard_pos = 0x45000000u, maxw = 0x47800000u; /* -2048, 2048, 65536 */
        memset(&x, 0, sizeof x);
        x.dwSize = sizeof x;
        x.dwMinTextureWidth = x.dwMinTextureHeight = 1;
        /* the VSA-100's 2048 only with Diag\\D3DBigTex bit 0 (tLOD TBIG,
         * vcr_texlod_compute_ext); 256 - the Voodoo3's - otherwise */
        x.dwMaxTextureWidth = x.dwMaxTextureHeight = pd->tex_big ? 2048 : 256;
        x.dwMaxTextureAspectRatio = 8;
        x.dwMaxAnisotropy = 1;
        (void)guard;
        (void)guard_pos;
        memcpy(&x.dvMaxVertexW, &maxw, 4);
        x.dwFVFCaps = 2;
        x.dwTextureOpCaps = D3DTEXOPCAPS_DISABLE | D3DTEXOPCAPS_SELECTARG1 |
                            D3DTEXOPCAPS_SELECTARG2 | D3DTEXOPCAPS_MODULATE |
                            D3DTEXOPCAPS_ADD | D3DTEXOPCAPS_BLENDDIFFUSEALPHA |
                            D3DTEXOPCAPS_BLENDTEXTUREALPHA;
        x.wMaxTextureBlendStages = 2;
        x.wMaxSimultaneousTextures = 2;
        answer(p, &x, sizeof x);
        return 1;
    }
    if (geq(&p->guidInfo, &zpf)) {
        /* by the RENDER depths offered (vcr_rt_zlist), not the desktop's:
         * D16 always - on every Banshee/Voodoo3, and on a VSA-100 at any
         * desktop, because the D3D8 runtime checks a fullscreen device's
         * depth format against the list it read at the DESKTOP mode, and a
         * 16 bpp fullscreen device made from .124's 32 bpp desktop is the
         * proven lane. With Diag\\D3D32 the 32 bpp targets' aux buffer as
         * well - 24 bits of depth under 8 of stencil, D24X8 and D24S8 as
         * 3dfx's own V5 HAL lists them. A pair of the wrong sizes is refused
         * by ContextCreate before any write (a DX7-DDI Z must match the
         * target; D3D8's CheckDepthStencilMatch is expected to say so too -
         * unverified, d3dprobe caps zmatch reports it). D24S8's stencil is
         * never written or tested (vcr_rtfmt.h). */
        struct { DWORD n; DDPIXELFORMAT f[3]; } z;
        ULONG zl = vcr_rt_zlist(pd->rt32);
        memset(&z, 0, sizeof z);
        if (zl & VCR_ZL_D16) {
            z.f[z.n].dwSize = sizeof z.f[0];
            z.f[z.n].dwFlags = DDPF_ZBUFFER;
            z.f[z.n].dwZBufferBitDepth = 16;
            z.f[z.n].dwZBitMask = 0xffff;
            z.n++;
        }
        if (zl & VCR_ZL_D24X8) {
            z.f[z.n].dwSize = sizeof z.f[0];
            z.f[z.n].dwFlags = DDPF_ZBUFFER;
            z.f[z.n].dwZBufferBitDepth = 32;
            z.f[z.n].dwZBitMask = 0x00ffffff;
            z.n++;
        }
        if (zl & VCR_ZL_D24S8) {
            z.f[z.n].dwSize = sizeof z.f[0];
            z.f[z.n].dwFlags = DDPF_ZBUFFER | DDPF_STENCILBUFFER;
            z.f[z.n].dwZBufferBitDepth = 32;
            z.f[z.n].dwStencilBitDepth = 8;
            z.f[z.n].dwZBitMask = 0x00ffffff;
            z.f[z.n].dwStencilBitMask = 0xff000000;
            z.n++;
        }
        answer(p, &z, sizeof(DWORD) + z.n * sizeof(DDPIXELFORMAT));
        return 1;
    }
    if (geq(&p->guidInfo, &misc2)) {
        DD_MISCELLANEOUS2CALLBACKS m;
        memset(&m, 0, sizeof m);
        m.dwSize = sizeof m;
        m.dwFlags = DDHAL_MISC2CB32_CREATESURFACEEX | DDHAL_MISC2CB32_GETDRIVERSTATE |
                    DDHAL_MISC2CB32_DESTROYDDLOCAL;
        m.CreateSurfaceEx = Dd_CreateSurfaceEx;
        m.GetDriverState = Dd_GetDriverState;
        m.DestroyDDLocal = Dd_DestroyDDLocal;
        answer(p, &m, sizeof m);
        return 1;
    }
    if (geq(&p->guidInfo, &unk)) {
        g_parse_unknown = (PFND3DNTPARSEUNKNOWNCOMMAND)p->lpvData;
        p->ddRVal = DD_OK;
        return 1;
    }
    return 0;
}

#endif /* VCR_HAVE_DDI */
