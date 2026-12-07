/*
 * vcrdd_trt.c - tiled render targets through private shadows (Diag\D3DFeat
 * bit 0, VCR_D3DFEAT_TILEDRT). The decisions are include/vcr_tiledrt.h's;
 * this file keeps the table of shadows and does the copies.
 *
 * A flip-chain buffer (or the Z attached to the target) that the 3D engine
 * draws gets a private TILED shadow from DirectDraw's own heap, the first time
 * it is drawn: the 3D engine draws into the shadow at the tiled stride
 * (vcrdd_d3d.c target_of patches the stride words as the tiled buffer lab
 * did), and the surface's own LINEAR memory - which DirectDraw flips, locks
 * and blits - is brought up to date by one 2D copy before anything else looks
 * at it (vcrdd_ddraw.c: Flip, Lock, Blt). Shadows are keyed by the LINEAR
 * block (fpVidMem), not by the surface object: a flip swaps the blocks between
 * the chain's surface objects, and the shadow belongs to the memory.
 *
 * Off (pd->trt 0, the default, and always on a Banshee/Voodoo3): no function
 * here is called and every target is drawn linear, as before.
 */
#include "vcrdd.h"
#include "../include/vcr_tiledrt.h"

typedef struct { DWORD dwStartAlignment, dwPitchAlignment, dwFlags, dwReserved2; } trt_surfalign;
FLATPTR APIENTRY HeapVidMemAllocAligned(VIDEOMEMORY *vm, DWORD w, DWORD h, trt_surfalign *a,
                                        LONG *pitch);
void APIENTRY VidMemFree(PVOID heap, FLATPTR ptr);

#define TRT_MAX     8           /* 3 chain buffers + a Z per PDEV, two PDEVs' worth */

typedef struct trt_ent {
    VCR_PDEV   *pd;             /* NULL: the slot is free */
    ULONG       off;            /* the surface's LINEAR block (fpVidMem) */
    LONG        pitch;          /* its linear pitch, bytes */
    ULONG       w, h, bytespp, is_z;
    ULONG       shadow;         /* the tiled shadow, 4 KB aligned */
    ULONG       tiles, bytes;
    PVOID       heap;           /* VidMemFree's heap */
    ULONG       state;          /* VCR_TRT_SYNC / _SHADOW / _LINEAR */
} trt_ent;

static trt_ent g_trt[TRT_MAX];
/* counters since the last context end, per DLL (one game at a time here) */
static ULONG g_trt_resolves, g_trt_unresolves, g_trt_fails, g_trt_made, g_trt_refused;

static trt_ent *find(VCR_PDEV *pd, ULONG off)
{
    ULONG i;
    for (i = 0; i < TRT_MAX; i++)
        if (g_trt[i].pd == pd && g_trt[i].off == off)
            return &g_trt[i];
    return NULL;
}

/* the surface the 3D engine is about to draw: a flip-chain colour buffer that
 * is not a texture, or the Z attached to the target; in video memory; 16 or
 * 32 bpp; a pitch that is a whole number of tiles (vcr_trt_shadow_bytes). Any
 * other surface is drawn linear, as before */
static BOOL eligible(PDD_SURFACE_LOCAL s, ULONG bytespp, ULONG is_z)
{
    DWORD caps;
    if (!s || !s->lpGbl || (s->ddsCaps.dwCaps & DDSCAPS_SYSTEMMEMORY))
        return FALSE;
    if (bytespp != 2 && bytespp != 4)
        return FALSE;
    caps = s->ddsCaps.dwCaps;
    if (is_z)
        return (caps & DDSCAPS_ZBUFFER) != 0;
    return (caps & DDSCAPS_FLIP) && !(caps & DDSCAPS_TEXTURE);
}

BOOL VcrDdTrtShadow(VCR_PDEV *pd, PDD_SURFACE_LOCAL s, ULONG bytespp, ULONG is_z,
                    ULONG *shadow, ULONG *tiles)
{
    VIDEOMEMORY *vm = (VIDEOMEMORY *)pd->pvmList;
    trt_surfalign al;
    trt_ent *e;
    ULONG off, bytes, i;
    unsigned t = 0;             /* vcr_tiledrt.h is Win32-free: plain unsigned */
    LONG pitch = 0;
    FLATPTR base;
    if (!pd->trt || g_vcr_lab || !eligible(s, bytespp, is_z))
        return FALSE;
    off = (ULONG)s->lpGbl->fpVidMem;
    e = find(pd, off);
    if (e) {
        *shadow = e->shadow;
        *tiles = e->tiles;
        return TRUE;
    }
    bytes = vcr_trt_shadow_bytes((ULONG)s->lpGbl->lPitch, s->lpGbl->wHeight, &t);
    if (!bytes || !vm || (ULONG)s->lpGbl->wWidth * bytespp > t * VCR_TILE_BYTES) {
        g_trt_refused++;
        return FALSE;
    }
    for (i = 0; i < TRT_MAX && g_trt[i].pd; i++)
        ;
    if (i == TRT_MAX) {
        g_trt_refused++;
        return FALSE;
    }
    memset(&al, 0, sizeof al);
    al.dwStartAlignment = VCR_TILE_PAGE;
    al.dwPitchAlignment = 16;
    base = HeapVidMemAllocAligned(vm, bytes, 1, &al, &pitch);
    if (!base || ((ULONG)base & (VCR_TILE_PAGE - 1))) {
        if (base)
            VidMemFree(vm->lpHeap, base);
        g_trt_refused++;
        VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 24, off, bytes, (ULONG)base,
              "tiled shadow for %x: %u bytes not allocated (got %x) - drawn linear", off, bytes,
              (ULONG)base);
        return FALSE;
    }
    e = &g_trt[i];
    memset(e, 0, sizeof *e);
    e->pd = pd;
    e->off = off;
    e->pitch = s->lpGbl->lPitch;
    e->w = s->lpGbl->wWidth;
    e->h = s->lpGbl->wHeight;
    e->bytespp = bytespp;
    e->is_z = is_z;
    e->shadow = (ULONG)base;
    e->tiles = t;
    e->bytes = bytes;
    e->heap = vm->lpHeap;
    e->state = VCR_TRT_LINEAR;     /* the block holds what is there; the first draw copies it */
    g_trt_made++;
    VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 25, off, e->shadow, (e->w << 16) | e->h,
          "tiled shadow %x for %s %x: %ux%u x%u, %u tiles, %u bytes", e->shadow,
          is_z ? "Z" : "colour", off, e->w, e->h, bytespp * 8, t, bytes);
    *shadow = e->shadow;
    *tiles = t;
    return TRUE;
}

/* the copy, between two syncs: the engine may still be drawing the source, and
 * nothing may look at the destination before the copy is done */
static BOOL copy(VCR_PDEV *pd, trt_ent *e, ULONG what)
{
    BOOL ok;
    vcr_cyc t0 = pd->prof_on ? vcr_rdtsc() : 0;     /* D3DFeat bit 1: the clock only */
    VcrDd2dSync(pd);
    ok = VcrDd2dCopyTiled(pd, what == VCR_TRT_COPY_RESOLVE, e->off, e->pitch, e->shadow,
                          e->tiles, e->bytespp, (LONG)e->w, (LONG)e->h);
    VcrDd2dSync(pd);
    if (pd->prof_on)
        vcr_prof_add(&pd->prof, VCR_PROF_COPY, vcr_rdtsc() - t0);
    return ok && pd->g2d_ok;
}

void VcrDdTrtUse(VCR_PDEV *pd, ULONG off, ULONG use)
{
    trt_ent *e = find(pd, off);
    unsigned next, what;        /* vcr_tiledrt.h is Win32-free: plain unsigned */
    if (!e)
        return;
    what = vcr_trt_need(e->state, use, &next);
    if (what != VCR_TRT_COPY_NONE) {
        if (copy(pd, e, what)) {
            if (what == VCR_TRT_COPY_RESOLVE)
                g_trt_resolves++;
            else
                g_trt_unresolves++;
        } else if (!g_trt_fails++) {
            VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 26, off, what, use,
                  "tiled shadow %x: the %s for use %u failed (2D engine off?)", e->shadow,
                  what == VCR_TRT_COPY_RESOLVE ? "resolve" : "unresolve", use);
        }
    }
    e->state = next;
}

void VcrDdTrtForget(VCR_PDEV *pd, ULONG off)
{
    trt_ent *e = find(pd, off);
    if (!e)
        return;
    VidMemFree(e->heap, (FLATPTR)e->shadow);
    memset(e, 0, sizeof *e);
}

/* DirectDraw is going away and its heap with it: the shadows go too, freed
 * by the heap's own end, not one by one */
void VcrDdTrtPdevGone(VCR_PDEV *pd)
{
    ULONG i;
    for (i = 0; i < TRT_MAX; i++)
        if (g_trt[i].pd == pd)
            memset(&g_trt[i], 0, sizeof g_trt[i]);
}

/* a context ends: what only a shadow holds goes to DirectDraw's memory, and
 * the counters are logged. The shadows stay (a new context on the same chain
 * uses them) until their surfaces go (VcrDdTrtForget) */
void VcrDdTrtCtxGone(VCR_PDEV *pd, ULONG ctx)
{
    ULONG i;
    for (i = 0; i < TRT_MAX; i++)
        if (g_trt[i].pd == pd && g_trt[i].state == VCR_TRT_SHADOW)
            VcrDdTrtUse(pd, g_trt[i].off, VCR_TRT_USE_LOCK_RO);
    if (g_trt_made || g_trt_resolves || g_trt_unresolves || g_trt_fails || g_trt_refused)
        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 27, g_trt_resolves, g_trt_unresolves, g_trt_fails,
              "context %u tiled targets: %u shadows, %u resolves, %u unresolves, %u failed, "
              "%u refused", ctx, g_trt_made, g_trt_resolves, g_trt_unresolves, g_trt_fails,
              g_trt_refused);
    g_trt_resolves = g_trt_unresolves = g_trt_fails = g_trt_made = g_trt_refused = 0;
}
