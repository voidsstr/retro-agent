/*
 * ddg_surf.c - surfaces (IDirectDrawSurface .. IDirectDrawSurface4, and
 * IDirect3DTexture2 on texture surfaces), palettes and clippers.
 *
 * Where a surface's pixels live:
 *   PRIMARY / BACK  Glide's front / back colour buffer while the session is
 *                   open: Lock is a Glide LFB lock (raw, no pixel pipeline,
 *                   565 - the pointer goes through the chip's tiled aperture,
 *                   so the CPU reads and writes linear pixels and, in SLI,
 *                   each chip answers for its own lines). Flip is grBufferSwap.
 *   ZBUF            Glide's aux buffer (an LFB lock in ZA16 when locked).
 *   TEX             a system-memory image; downloaded to TMU memory at its
 *                   first use after a change (ddg_tex_bind).
 *   PLAIN           a system-memory image; Blt/BltFast copy it to the frame
 *                   buffer through an LFB lock.
 * Before the session opens, PRIMARY/BACK fall back to system memory, so a
 * game that draws before it sets a mode does not crash.
 */
#include "ddg.h"
#include <string.h>

static const void *s1_vtbl[36];
static void desc2_to1(const DDSURFACEDESC2 *a, DDSURFACEDESC *b);
static const void *s2_vtbl[39];
static const void *s3_vtbl[40];
static const IDirectDrawSurface4Vtbl s4_vtbl;
static const IDirect3DTexture2Vtbl t2_vtbl;
static const IDirectDrawGammaControlVtbl gam_vtbl;

#define S_OF1(p) DDG_OBJ(p, ddg_surf, s1)
#define S_OF2(p) DDG_OBJ(p, ddg_surf, s2)
#define S_OF3(p) DDG_OBJ(p, ddg_surf, s3)
#define S_OF4(p) DDG_OBJ(p, ddg_surf, s4)
#define S_OFT(p) DDG_OBJ(p, ddg_surf, t2)

DWORD ddg_vidmem_used;

DWORD ddg_vidmem_total(void)
{
    return GL.open ? G.grTexMaxAddress(GR_TMU0) - G.grTexMinAddress(GR_TMU0) : 32u << 20;
}

/* every live texture, for ddg_tex_forget_all */
#define MAX_SURF 8192
static ddg_surf *g_surf[MAX_SURF];
static int g_nsurf;

IDirectDrawSurface4 *ddg_s4(ddg_surf *s) { return &s->s4; }

ddg_surf *ddg_surf_of4(IDirectDrawSurface4 *p)
{
    return p && (const void *)p->lpVtbl == (const void *)&s4_vtbl ? S_OF4(p) : NULL;
}

ddg_surf *ddg_surf_of_any(IUnknown *p)
{
    const void *v;
    if (!p)
        return NULL;
    v = *(const void *const *)p;
    if (v == (const void *)s1_vtbl) return DDG_OBJ(p, ddg_surf, s1);
    if (v == (const void *)s2_vtbl) return DDG_OBJ(p, ddg_surf, s2);
    if (v == (const void *)s3_vtbl) return DDG_OBJ(p, ddg_surf, s3);
    if (v == (const void *)&s4_vtbl) return DDG_OBJ(p, ddg_surf, s4);
    if (v == (const void *)&t2_vtbl) return DDG_OBJ(p, ddg_surf, t2);
    return NULL;
}

ddg_surf *ddg_surf_of_tex2(IDirect3DTexture2 *p)
{
    return ddg_surf_of_any((IUnknown *)p);
}

static int bytespp(const ddg_surf *s)
{
    DWORD b = s->sd.ddpfPixelFormat.dwRGBBitCount;
    if (s->sd.ddpfPixelFormat.dwFlags & DDPF_ZBUFFER)
        b = s->sd.ddpfPixelFormat.dwZBufferBitDepth;
    return b ? (int)(b + 7) / 8 : 2;
}

static void pf565(DDPIXELFORMAT *pf)
{
    memset(pf, 0, sizeof *pf);
    pf->dwSize = sizeof *pf;
    pf->dwFlags = DDPF_RGB;
    pf->dwRGBBitCount = 16;
    pf->dwRBitMask = 0xf800;
    pf->dwGBitMask = 0x07e0;
    pf->dwBBitMask = 0x001f;
}

static ddg_surf *surf_new(ddg_dd *dd, const DDSURFACEDESC2 *in, int kind)
{
    ddg_surf *s = (ddg_surf *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof *s);
    if (!s)
        return NULL;
    s->s1.lpVtbl = (IDirectDrawSurfaceVtbl *)s1_vtbl;
    s->s2.lpVtbl = (IDirectDrawSurface2Vtbl *)s2_vtbl;
    s->s3.lpVtbl = (IDirectDrawSurface3Vtbl *)s3_vtbl;
    s->s4.lpVtbl = (IDirectDrawSurface4Vtbl *)&s4_vtbl;
    s->t2.lpVtbl = (IDirect3DTexture2Vtbl *)&t2_vtbl;
    s->gam.lpVtbl = (IDirectDrawGammaControlVtbl *)&gam_vtbl;
    s->ref = 1;
    s->dd = dd;
    s->kind = kind;
    s->sd = *in;
    s->sd.dwSize = sizeof s->sd;
    s->uniq = 1;
    if (g_nsurf < MAX_SURF)
        g_surf[g_nsurf++] = s;
    /* the DirectDraw object lives as long as any of its surfaces */
    InterlockedIncrement(&dd->ref);
    return s;
}

static int alloc_mem(ddg_surf *s)
{
    LONG pitch = ((LONG)s->sd.dwWidth * bytespp(s) + 7) & ~7;
    DWORD bytes = (DWORD)pitch * (s->sd.dwHeight ? s->sd.dwHeight : 1);
    s->pitch = pitch;
    s->mem = (BYTE *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, bytes ? bytes : 1);
    s->sd.lPitch = pitch;
    s->sd.dwFlags |= DDSD_PITCH;
    return s->mem != NULL;
}

static void shadow_free(ddg_surf *s);

static void surf_free(ddg_surf *s)
{
    int i;
    ddg_dd *dd = s->dd;
    shadow_free(s);     /* and out of g_shadowed: a later Glide close must not touch freed memory */
    for (i = 0; i < g_nsurf; i++)
        if (g_surf[i] == s) {
            g_surf[i] = g_surf[--g_nsurf];
            break;
        }
    if (s->tex_resident)
        ddg_tm_free(s);
    ddg_vidmem_used -= s->vid_bytes < ddg_vidmem_used ? s->vid_bytes : ddg_vidmem_used;
    if (dd && dd->primary == s)
        dd->primary = NULL;
    if (s->dc) {
        SelectObject(s->dc, s->dib_old);
        DeleteObject(s->dib);
        DeleteDC(s->dc);
    }
    if (s->mem)
        HeapFree(GetProcessHeap(), 0, s->mem);
    if (s->tex_conv)
        HeapFree(GetProcessHeap(), 0, s->tex_conv);
    HeapFree(GetProcessHeap(), 0, s);
    if (dd)
        IDirectDraw4_Release(&dd->dd4);
}

/* the chain's children are owned by their parent: a Release of the parent
 * to zero frees them too (DirectDraw's complex surfaces) */
static ULONG surf_release(ddg_surf *s)
{
    LONG r = InterlockedDecrement(&s->ref);
    if (r == 0) {
        ddg_surf *m, *nx;
        if (s->back && s->back->front == s) {
            s->back->front = NULL;
            if (InterlockedDecrement(&s->back->ref) == 0)
                surf_free(s->back);
        }
        for (m = s->mip; m; m = nx) {
            nx = m->mip;
            m->mip = NULL;
            surf_free(m);
        }
        if (s->zbuf)
            IDirectDrawSurface4_Release(&s->zbuf->s4);
        surf_free(s);
    }
    return (ULONG)(r < 0 ? 0 : r);
}

/* ---- creation ------------------------------------------------------------------------------ */

static const char *kind_name(int k)
{
    static const char *n[] = { "plain", "primary", "back", "Z", "texture" };
    return k >= 0 && k <= 4 ? n[k] : "?";
}

HRESULT ddg_surf_create(ddg_dd *dd, const DDSURFACEDESC2 *in, ddg_surf **out)
{
    DDSURFACEDESC2 d = *in;
    DWORD caps = d.ddsCaps.dwCaps;
    ddg_surf *s;
    int kind = caps & DDSCAPS_PRIMARYSURFACE ? DDG_KIND_PRIMARY
             : caps & DDSCAPS_ZBUFFER ? DDG_KIND_ZBUF
             : caps & DDSCAPS_TEXTURE ? DDG_KIND_TEX : DDG_KIND_PLAIN;
    *out = NULL;
    if (kind == DDG_KIND_PRIMARY) {
        DWORD w = dd->w, h = dd->h;
        if (!w && GL.open) {
            /* a scaled session has put the desktop at the RENDER size; a primary
             * must still be the game's mode, or the shadow scales it twice and
             * writes past Glide's buffer (review 2026-12-08) */
            w = GL.gw;
            h = GL.gh;
        }
        if (!w) {
            DEVMODEA dm;
            memset(&dm, 0, sizeof dm);
            dm.dmSize = sizeof dm;
            EnumDisplaySettingsA(NULL, ENUM_CURRENT_SETTINGS, &dm);
            w = dm.dmPelsWidth;
            h = dm.dmPelsHeight;
        }
        d.dwWidth = w;
        d.dwHeight = h;
        d.dwFlags |= DDSD_WIDTH | DDSD_HEIGHT | DDSD_PIXELFORMAT;
        pf565(&d.ddpfPixelFormat);
        d.ddsCaps.dwCaps |= DDSCAPS_FRONTBUFFER | DDSCAPS_VIDEOMEMORY | DDSCAPS_LOCALVIDMEM |
                            DDSCAPS_VISIBLE;
    } else if (kind == DDG_KIND_ZBUF) {
        DWORD bits = d.dwFlags & DDSD_PIXELFORMAT ? d.ddpfPixelFormat.dwZBufferBitDepth
                   : d.dwFlags & DDSD_ZBUFFERBITDEPTH ? ((DDSURFACEDESC *)&d)->dwZBufferBitDepth : 16;
        memset(&d.ddpfPixelFormat, 0, sizeof d.ddpfPixelFormat);
        d.ddpfPixelFormat.dwSize = sizeof d.ddpfPixelFormat;
        d.ddpfPixelFormat.dwFlags = DDPF_ZBUFFER;
        d.ddpfPixelFormat.dwZBufferBitDepth = 16;
        d.ddpfPixelFormat.dwZBitMask = 0xffff;
        d.dwFlags |= DDSD_PIXELFORMAT;
        d.ddsCaps.dwCaps |= DDSCAPS_VIDEOMEMORY | DDSCAPS_LOCALVIDMEM;
        if (bits != 16)
            ddg_log("  Z buffer of %lu bits asked: 16 given", (unsigned long)bits);
    } else {
        if (!(d.dwFlags & DDSD_PIXELFORMAT))
            pf565(&d.ddpfPixelFormat);
        d.dwFlags |= DDSD_PIXELFORMAT;
        if (!(caps & DDSCAPS_SYSTEMMEMORY))
            d.ddsCaps.dwCaps |= DDSCAPS_VIDEOMEMORY | DDSCAPS_LOCALVIDMEM;
    }
    s = surf_new(dd, &d, kind);
    if (!s)
        return DDERR_OUTOFMEMORY;
    if (kind == DDG_KIND_TEX || kind == DDG_KIND_PLAIN || kind == DDG_KIND_PRIMARY) {
        if (!alloc_mem(s)) {
            surf_release(s);
            return DDERR_OUTOFMEMORY;
        }
    } else {
        s->pitch = (LONG)s->sd.dwWidth * 2;
        s->sd.lPitch = s->pitch;
        s->sd.dwFlags |= DDSD_PITCH;
    }
    ddg_log("CreateSurface %s %lux%lu caps %lx flags %lx fmt %lx/%lu bpp %lx/%lx/%lx/%lx%s",
            kind_name(kind), (unsigned long)s->sd.dwWidth, (unsigned long)s->sd.dwHeight,
            (unsigned long)s->sd.ddsCaps.dwCaps, (unsigned long)in->dwFlags,
            (unsigned long)s->sd.ddpfPixelFormat.dwFlags,
            (unsigned long)s->sd.ddpfPixelFormat.dwRGBBitCount,
            (unsigned long)s->sd.ddpfPixelFormat.dwRBitMask,
            (unsigned long)s->sd.ddpfPixelFormat.dwGBitMask,
            (unsigned long)s->sd.ddpfPixelFormat.dwBBitMask,
            (unsigned long)s->sd.ddpfPixelFormat.dwRGBAlphaBitMask,
            caps & DDSCAPS_MIPMAP ? " mipmap" : "");
    if (kind == DDG_KIND_PRIMARY) {
        dd->primary = s;
        if ((caps & DDSCAPS_FLIP) && (in->dwFlags & DDSD_BACKBUFFERCOUNT) && in->dwBackBufferCount) {
            DDSURFACEDESC2 b = s->sd;
            b.ddsCaps.dwCaps = (s->sd.ddsCaps.dwCaps & ~(DDSCAPS_PRIMARYSURFACE | DDSCAPS_FRONTBUFFER |
                                DDSCAPS_VISIBLE)) | DDSCAPS_BACKBUFFER;
            b.dwFlags &= ~DDSD_BACKBUFFERCOUNT;
            s->back = surf_new(dd, &b, DDG_KIND_BACK);
            if (!s->back || !alloc_mem(s->back)) {
                surf_release(s);
                return DDERR_OUTOFMEMORY;
            }
            s->back->front = s;
            if (in->dwBackBufferCount > 1)
                ddg_log("  %lu back buffers asked: Glide double-buffers", (unsigned long)in->dwBackBufferCount);
        }
        if ((dd->coop & DDSCL_EXCLUSIVE) && dd->w && !ddg_glide_open(dd->hwnd, dd->w, dd->h))
            ddg_log("  the primary has no Glide session behind it");
    }
    if (kind == DDG_KIND_TEX && (s->sd.ddsCaps.dwCaps & DDSCAPS_VIDEOMEMORY)) {
        /* every level of a video-memory texture counts (the mip children below too) */
        s->vid_bytes = (DWORD)s->pitch * s->sd.dwHeight;
        ddg_vidmem_used += s->vid_bytes;
    }
    if (kind == DDG_KIND_TEX) {
        DWORD w = s->sd.dwWidth, h = s->sd.dwHeight, big = w > h ? w : h;
        s->s_scale = 256.0f * (float)w / (float)big;
        s->t_scale = 256.0f * (float)h / (float)big;
        s->tex_dirty = 1;
        if ((caps & DDSCAPS_MIPMAP) && (in->dwFlags & DDSD_MIPMAPCOUNT) && in->dwMipMapCount > 1) {
            ddg_surf *p = s;
            DWORD lv;
            for (lv = 1; lv < in->dwMipMapCount && (w > 1 || h > 1); lv++) {
                DDSURFACEDESC2 m = s->sd;
                w = w > 1 ? w / 2 : 1;
                h = h > 1 ? h / 2 : 1;
                m.dwWidth = w;
                m.dwHeight = h;
                m.dwFlags &= ~DDSD_MIPMAPCOUNT;
                p->mip = surf_new(dd, &m, DDG_KIND_TEX);
                if (!p->mip || !alloc_mem(p->mip))
                    break;
                p->mip->mip_parent = p;
                p->mip->mip_level = (int)lv;
                if (p->mip->sd.ddsCaps.dwCaps & DDSCAPS_VIDEOMEMORY) {
                    p->mip->vid_bytes = (DWORD)p->mip->pitch * p->mip->sd.dwHeight;
                    ddg_vidmem_used += p->mip->vid_bytes;
                }
                p = p->mip;
            }
        }
    }
    *out = s;
    return DD_OK;
}

/* ---- textures ---------------------------------------------------------------------------------- */

static int ilog2(DWORD v)
{
    int n = 0;
    while (v > 1) {
        v >>= 1;
        n++;
    }
    return n;
}

static GrTextureFormat_t glide_fmt(const DDPIXELFORMAT *pf)
{
    if (pf->dwRGBBitCount == 16) {
        if (pf->dwRGBAlphaBitMask == 0x8000)
            return GR_TEXFMT_ARGB_1555;
        if (pf->dwRGBAlphaBitMask == 0xf000)
            return GR_TEXFMT_ARGB_4444;
        return GR_TEXFMT_RGB_565;
    }
    if (pf->dwRGBBitCount == 32)
        return GR_TEXFMT_ARGB_8888;
    return GR_TEXFMT_RGB_565;
}

/* aspect log2 per Glide: w > h positive (GR_ASPECT_LOG2_8x1 = 3) */
static int aspect_log2(DWORD w, DWORD h)
{
    return w >= h ? ilog2(w / h) : -ilog2(h / w);
}

static int convert(ddg_surf *s)
{
    DWORD w = s->sd.dwWidth, h = s->sd.dwHeight, bpp = (DWORD)bytespp(s);
    DWORD total = 0, off;
    int levels = 0, asp;
    ddg_surf *m;
    if ((w & (w - 1)) || (h & (h - 1)) || w == 0 || h == 0)
        return 0;
    asp = aspect_log2(w, h);
    if (asp > 3 || asp < -3)
        return 0;       /* Glide's limit is 8:1 (padding comes later if a title needs it) */
    for (m = s; m; m = m->mip) {
        total += m->sd.dwWidth * m->sd.dwHeight * bpp;
        levels++;
        /* Glide's smallest level keeps the aspect: stop where a side would be 0 */
        if ((asp >= 0 && m->sd.dwHeight == 1) || (asp < 0 && m->sd.dwWidth == 1))
            break;
    }
    if (s->tex_conv)
        HeapFree(GetProcessHeap(), 0, s->tex_conv);
    s->tex_conv = (BYTE *)HeapAlloc(GetProcessHeap(), 0, total);
    if (!s->tex_conv)
        return 0;
    off = 0;
    {
        int k = 0;
        for (m = s; m && k < levels; m = m->mip, k++) {
            DWORD row = m->sd.dwWidth * bpp, y;
            for (y = 0; y < m->sd.dwHeight; y++)
                memcpy(s->tex_conv + off + y * row, m->mem + y * m->pitch, row);
            off += row * m->sd.dwHeight;
        }
    }
    memset(&s->ti, 0, sizeof s->ti);
    s->ti.largeLodLog2 = ilog2(w > h ? w : h);
    s->ti.smallLodLog2 = s->ti.largeLodLog2 - (levels - 1);
    s->ti.aspectRatioLog2 = asp;
    s->ti.format = glide_fmt(&s->sd.ddpfPixelFormat);
    s->ti.data = s->tex_conv;
    return 1;
}

int ddg_tex_bind(ddg_surf *s, GrChipID_t tmu)
{
    if (!s || !GL.open)
        return 0;
    if (s->mip_parent)          /* a level was bound: the chain's top owns the download */
        while (s->mip_parent)
            s = s->mip_parent;
    if (!s->tex_resident || s->tex_dirty) {
        FxU32 bytes, addr;
        if (!convert(s)) {
            DDG_LOGN(16, "texture %lux%lu fmt %lu bpp: not downloadable (size/aspect)",
                     (unsigned long)s->sd.dwWidth, (unsigned long)s->sd.dwHeight,
                     (unsigned long)s->sd.ddpfPixelFormat.dwRGBBitCount);
            return 0;
        }
        bytes = G.grTexTextureMemRequired(GR_MIPMAPLEVELMASK_BOTH, &s->ti);
        if (!s->tex_resident || bytes != s->tex_bytes) {
            if (s->tex_resident)
                ddg_tm_free(s);
            addr = ddg_tm_alloc(s, bytes);
            if (addr == ~0u) {
                DDG_LOGN(16, "texture memory FULL: %lu bytes refused", (unsigned long)bytes);
                return 0;
            }
            s->tex_addr = addr;
            s->tex_bytes = bytes;
        }
        G.grTexDownloadMipMap(GR_TMU0, s->tex_addr, GR_MIPMAPLEVELMASK_BOTH, &s->ti);
        s->tex_resident = 1;
        s->tex_dirty = 0;
        GL.downloads++;
        GL.download_bytes += bytes;
    }
    G.grTexSource(tmu, s->tex_addr, GR_MIPMAPLEVELMASK_BOTH, &s->ti);
    s->tex_used = GL.frame;
    return 1;
}

void ddg_tex_forget_all(void)
{
    int i;
    for (i = 0; i < g_nsurf; i++) {
        g_surf[i]->tex_resident = 0;
        g_surf[i]->tex_dirty = 1;
    }
}

static void tex_changed(ddg_surf *s)
{
    while (s->mip_parent)
        s = s->mip_parent;
    s->tex_dirty = 1;
}

/* ---- the frame buffer through Glide's LFB ----------------------------------------------------- */

static int on_glide(const ddg_surf *s)
{
    return GL.open && (s->kind == DDG_KIND_PRIMARY || s->kind == DDG_KIND_BACK ||
                       s->kind == DDG_KIND_ZBUF);
}

static GrBuffer_t glide_buf(const ddg_surf *s)
{
    return s->kind == DDG_KIND_PRIMARY ? GR_BUFFER_FRONTBUFFER
         : s->kind == DDG_KIND_ZBUF ? GR_BUFFER_AUXBUFFER : GR_BUFFER_BACKBUFFER;
}

static int lfb_lock(ddg_surf *s, int for_write)
{
    GrLfbInfo_t rd;
    GrBuffer_t b = glide_buf(s);
    GrLfbWriteMode_t m = s->kind == DDG_KIND_ZBUF ? GR_LFBWRITEMODE_ZA16 : GR_LFBWRITEMODE_565;
    memset(&s->lfb, 0, sizeof s->lfb);
    s->lfb.size = sizeof s->lfb;
    memset(&rd, 0, sizeof rd);
    rd.size = sizeof rd;
    /* a Direct3D Lock reads and writes through one pointer: take Glide's read
     * lock and its write lock (raw, no pixel pipeline) and check they agree */
    if (!G.grLfbLock(GR_LFB_READ_ONLY, b, m, GR_ORIGIN_UPPER_LEFT, FXFALSE, &rd))
        return 0;
    s->lfb_rd = rd;
    if (!for_write) {
        s->lfb = rd;
        s->lock_lfb = 1;
        return 1;
    }
    if (!G.grLfbLock(GR_LFB_WRITE_ONLY, b, m, GR_ORIGIN_UPPER_LEFT, FXFALSE, &s->lfb)) {
        G.grLfbUnlock(GR_LFB_READ_ONLY, b);
        return 0;
    }
    if (rd.lfbPtr != s->lfb.lfbPtr || rd.strideInBytes != s->lfb.strideInBytes)
        DDG_LOGN(4, "LFB lock: read %p/%lu and write %p/%lu differ - reads may be stale",
                 rd.lfbPtr, (unsigned long)rd.strideInBytes, s->lfb.lfbPtr,
                 (unsigned long)s->lfb.strideInBytes);
    s->lock_lfb = 2;
    return 1;
}

static void lfb_unlock(ddg_surf *s)
{
    GrBuffer_t b = glide_buf(s);
    if (s->lock_lfb == 2)
        G.grLfbUnlock(GR_LFB_WRITE_ONLY, b);
    if (s->lock_lfb)
        G.grLfbUnlock(GR_LFB_READ_ONLY, b);
    s->lock_lfb = 0;
}

/* ---- scaled mode: the frame buffer through a game-size shadow ---------------------------------
 * When Glide renders above the game's mode (ddglide.ini render=), a Lock of the
 * front or back buffer cannot hand out Glide's memory: its rows are the wrong
 * size. The game gets a game-size 565 shadow instead, filled with a key colour;
 * at Unlock every pixel that is no longer the key is drawn into Glide's buffer
 * as the block of render pixels it covers, and put back to the key. Reading
 * one back from the card is far too slow for a Lock a frame (SS2 locks its back
 * buffer three times a frame and, in the tram ride, writes nothing - pacing,
 * measured with lockdiag on .124), so a READ of the shadow sees the key; only
 * READONLY locks and Blt/GetDC sources get the real pixels (shadow_read).
 * The key is magenta (F81F): the classic colour key, which a game skips rather
 * than draws. */
#define SHADOW_KEY  0xF81Fu
#define SHADOW_KEY2 (SHADOW_KEY | (SHADOW_KEY << 16))

static ddg_surf *g_shadowed[8];     /* the surfaces holding a shadow (front and back) */
static ddg_surf *g_mirror_surf;     /* the primary whose shadow is the menu mirror */

/* the game's 565 view must be a shadow: rendering above its mode, a 32 bpp
 * colour buffer (its rows hold 8888 pixels the game would write as 565) - and,
 * by default, at 1:1 16 bpp too: the Dark Engine writes its Lock-drawn HUD at a
 * pitch of width x 2, whatever lPitch says. Glide's LFB stride is 8192 bytes,
 * so Thief Gold's health bar landed near row 72 - four times, 128 rows apart,
 * as 4-chip SLI stores a broadcast write in every chip (.124, run22). A shadow's
 * pitch IS width x 2. ddglide.ini lockshadow=0 hands out the LFB again. */
static int scaled_screen(const ddg_surf *s)
{
    return (GL.scaled || GL.c32 || ddg_lockshadow) && on_glide(s) &&
           (s->kind == DDG_KIND_PRIMARY || s->kind == DDG_KIND_BACK);
}

/* Which pages did the game write? GetWriteWatch answers that without a scan
 * (XP has it; resolved at run time, with a full scan as the fallback). SS2's
 * three Locks a frame write nothing in the tram ride, and scanning 1.5 MB for
 * each of them cost enough to miss every other 85 Hz vsync (42.5 fps, run12). */
typedef UINT (WINAPI *PFN_GetWriteWatch)(DWORD, PVOID, SIZE_T, PVOID *, ULONG_PTR *, PULONG);
typedef UINT (WINAPI *PFN_ResetWriteWatch)(LPVOID, SIZE_T);
static PFN_GetWriteWatch   p_GetWriteWatch;
static PFN_ResetWriteWatch p_ResetWriteWatch;
static int                 g_ww_tried;
#define DDG_MEM_WRITE_WATCH 0x00200000
#define DDG_WRITE_WATCH_FLAG_RESET 1

static int ww_available(void)
{
    if (!g_ww_tried) {
        HMODULE k = GetModuleHandleA("kernel32.dll");
        g_ww_tried = 1;
        if (k) {
            p_GetWriteWatch = (PFN_GetWriteWatch)GetProcAddress(k, "GetWriteWatch");
            p_ResetWriteWatch = (PFN_ResetWriteWatch)GetProcAddress(k, "ResetWriteWatch");
        }
        ddg_log("shadow: %s", p_GetWriteWatch && p_ResetWriteWatch ? "GetWriteWatch: only written pages are scanned"
                                                                   : "no GetWriteWatch: every Unlock scans the shadow");
    }
    return p_GetWriteWatch && p_ResetWriteWatch;
}

static DWORD shadow_bytes(const ddg_surf *s)
{
    return (s->shadow_px * 2 + 4095) & ~4095u;
}

static void shadow_free(ddg_surf *s)
{
    int i;
    if (s->shadow)
        VirtualFree(s->shadow, 0, MEM_RELEASE);
    s->shadow = NULL;
    s->shadow_mirror = 0;
    if (g_mirror_surf == s)
        g_mirror_surf = NULL;
    s->shadow_px = 0;
    for (i = 0; i < 8; i++)
        if (g_shadowed[i] == s)
            g_shadowed[i] = NULL;
}

void ddg_surf_drop_shadows(void)
{
    int i;
    for (i = 0; i < 8; i++)
        if (g_shadowed[i])
            shadow_free(g_shadowed[i]);
}

static WORD *shadow_get(ddg_surf *s)
{
    DWORD n = s->sd.dwWidth * s->sd.dwHeight, i;
    if (s->shadow && s->shadow_px == n && !s->shadow_mirror)
        return s->shadow;
    shadow_free(s);
    s->shadow_px = n;
    s->shadow = (WORD *)VirtualAlloc(NULL, shadow_bytes(s),
                                     MEM_RESERVE | MEM_COMMIT | (ww_available() ? DDG_MEM_WRITE_WATCH : 0),
                                     PAGE_READWRITE);
    if (!s->shadow) {
        s->shadow_px = 0;
        return NULL;
    }
    for (i = 0; i < n; i++)
        s->shadow[i] = (WORD)SHADOW_KEY;
    if (ww_available())
        p_ResetWriteWatch(s->shadow, shadow_bytes(s));
    for (i = 0; i < 8; i++)
        if (!g_shadowed[i]) {
            g_shadowed[i] = s;
            break;
        }
    return s->shadow;
}

/* ---- the menu mirror ----------------------------------------------------------------------------
 * A 1:1, 16 bpp session that has never flipped is a 2D menu the game draws by
 * locking the primary. There the primary gets a MIRROR: a game-size copy of the
 * screen in system memory, holding the real pixels. The game writes into it,
 * and at Unlock the rows of the pages it wrote (GetWriteWatch) go to the front
 * buffer. Two things the direct LFB lock could not give:
 *   - reads: the game's own reads of its menu (a software cursor saves the
 *     background under it) see real pixels - a front-buffer read in 4-chip SLI
 *     comes back as squashed tiled bands;
 *   - frame grabs: the mirror is the screen, all of it, so a menu grab is
 *     exact (the GDI view misses everything below row ~390 and is offset).
 * The first Flip ends it: from then on the primary is a flip chain's front,
 * served by the keyed shadow (scaled_screen above; the raw LFB lock with
 * lockshadow=0). ddglide.ini menumirror=0 turns it off. */
static int mirror_screen(const ddg_surf *s)
{
    return ddg_menumirror && !GL.scaled && !GL.c32 && GL.open && GL.swaps == 0 &&
           s->kind == DDG_KIND_PRIMARY;
}

static WORD *mirror_get(ddg_surf *s)
{
    DWORD i;
    if (s->shadow && s->shadow_mirror && s->shadow_px == s->sd.dwWidth * s->sd.dwHeight)
        return s->shadow;
    shadow_free(s);
    if (!shadow_get(s))
        return NULL;
    /* Glide's buffers are cleared to black at every open: so is the mirror */
    for (i = 0; i < s->shadow_px; i++)
        s->shadow[i] = 0;
    if (ww_available())
        p_ResetWriteWatch(s->shadow, shadow_bytes(s));
    s->shadow_mirror = 1;
    g_mirror_surf = s;
    return s->shadow;
}

const WORD *ddg_menu_mirror(DWORD *w, DWORD *h)
{
    ddg_surf *s = g_mirror_surf;
    if (!s || !s->shadow || !s->shadow_mirror || !GL.open || GL.swaps != 0)
        return NULL;
    *w = s->sd.dwWidth;
    *h = s->sd.dwHeight;
    return s->shadow;
}

static void lfb_put565(BYTE *dst, const WORD *src, LONG n);

/* the rows of the pages the game wrote -> the front buffer, whole rows */
static void mirror_upload(ddg_surf *s)
{
    static BYTE dirty_row[2048];
    static PVOID pages[1024];
    DWORD gw = s->sd.dwWidth, gh = s->sd.dwHeight, y, rows = 0;
    GrLfbInfo_t li;
    int all = 1;
    if (!s->shadow || !GL.open || gh > 2048)
        return;
    if (ww_available() && shadow_bytes(s) / 4096 <= 1024) {
        ULONG_PTR count = 1024, k;
        ULONG gran = 4096;
        if (p_GetWriteWatch(DDG_WRITE_WATCH_FLAG_RESET, s->shadow, shadow_bytes(s), pages, &count, &gran) == 0) {
            if (!count)
                return;
            memset(dirty_row, 0, gh);
            for (k = 0; k < count; k++) {
                DWORD a = (DWORD)((BYTE *)pages[k] - (BYTE *)s->shadow) / 2, b = a + gran / 2, r;
                if (b > s->shadow_px)
                    b = s->shadow_px;
                for (r = a / gw; r < gh && r * gw < b; r++)
                    dirty_row[r] = 1;
            }
            all = 0;
        }
    }
    memset(&li, 0, sizeof li);
    li.size = sizeof li;
    if (!G.grLfbLock(GR_LFB_WRITE_ONLY, glide_buf(s), GR_LFBWRITEMODE_565, GR_ORIGIN_UPPER_LEFT, FXFALSE, &li)) {
        DDG_LOGN(4, "mirror: LFB write lock failed - the next Unlock sends every row");
        if (ww_available())
            p_ResetWriteWatch(s->shadow, shadow_bytes(s));
        return;
    }
    for (y = 0; y < gh; y++)
        if (all || dirty_row[y]) {
            lfb_put565((BYTE *)li.lfbPtr + y * li.strideInBytes, s->shadow + y * gw, (LONG)gw);
            rows++;
        }
    G.grLfbUnlock(GR_LFB_WRITE_ONLY, glide_buf(s));
    GL.shadow_px += rows * gw;
}

/* 16-bit pixels into the LFB with 16- and 32-bit stores only. memcpy may finish
 * an odd or unaligned run with BYTE stores, and a byte into a format-converting
 * aperture (565 written into an 8888 buffer) is not a pixel. */
static void shadow_rekey(ddg_surf *s);

static void lfb_put565(BYTE *dst, const WORD *src, LONG n)
{
    volatile WORD *d = (volatile WORD *)dst;
    LONG i = 0;
    if (n > 0 && ((ULONG_PTR)d & 2)) {
        *d++ = src[i++];
    }
    for (; i + 1 < n; i += 2) {
        *(volatile DWORD *)d = (DWORD)src[i] | ((DWORD)src[i + 1] << 16);
        d += 2;
    }
    if (i < n)
        *d = src[i];
}

/* every non-key pixel of the shadow -> its block of render pixels; the shadow
 * goes back to all-key. Runs are expanded into one render row and copied with
 * memcpy, so the LFB sees whole rows of 32-bit writes, not single pixels. */
static void shadow_upload(ddg_surf *s)
{
    DWORD gw = s->sd.dwWidth, gh = s->sd.dwHeight, y, written = 0;
    static WORD rbuf[2048];
    static BYTE dirty_row[2048];
    static PVOID pages[1024];
    GrLfbInfo_t li;
    int locked = 0, watched = 0;
    if (!s->shadow || !GL.open)
        return;
    if (ww_available() && gh <= 2048 && shadow_bytes(s) / 4096 <= 1024) {
        ULONG_PTR count = 1024, k;
        ULONG gran = 4096;
        if (p_GetWriteWatch(DDG_WRITE_WATCH_FLAG_RESET, s->shadow, shadow_bytes(s), pages, &count, &gran) == 0) {
            if (!count)
                return;                 /* the game wrote nothing: nothing to draw */
            memset(dirty_row, 0, gh);
            for (k = 0; k < count; k++) {
                DWORD a = (DWORD)((BYTE *)pages[k] - (BYTE *)s->shadow) / 2, b = a + gran / 2, r;
                if (b > s->shadow_px)
                    b = s->shadow_px;
                for (r = a / gw; r < gh && r * gw < b; r++)
                    dirty_row[r] = 1;
            }
            watched = 1;
        }
    }
    for (y = 0; y < gh; y++) {
        WORD *row = s->shadow + y * gw;
        if (watched && !dirty_row[y])
            continue;
        const DWORD *rw = (const DWORD *)row;
        DWORD k = 0, nw = gw / 2, x;
        /* the common case: a row still all key, compared two pixels at a time */
        while (k < nw && rw[k] == SHADOW_KEY2)
            k++;
        if (k == nw && (!(gw & 1) || row[gw - 1] == (WORD)SHADOW_KEY))
            continue;
        x = k * 2;
        if (!locked) {
            memset(&li, 0, sizeof li);
            li.size = sizeof li;
            if (!G.grLfbLock(GR_LFB_WRITE_ONLY, glide_buf(s), GR_LFBWRITEMODE_565, GR_ORIGIN_UPPER_LEFT,
                             FXFALSE, &li)) {
                /* the write watch is already reset: put the shadow back to all-key
                 * rather than leave pixels nobody will look for again */
                DDG_LOGN(4, "shadow: LFB write lock failed - %s Lock dropped", kind_name(s->kind));
                shadow_rekey(s);
                return;
            }
            locked = 1;
        }
        while (x < gw) {
            DWORD xa, xb, gx;
            LONG rx0, rx1, ry, ry0 = ddg_ry((LONG)y), ry1 = ddg_ry((LONG)y + 1), n = 0;
            while (x < gw && row[x] == (WORD)SHADOW_KEY)
                x++;
            if (x >= gw)
                break;
            xa = x;
            while (x < gw && row[x] != (WORD)SHADOW_KEY)
                x++;
            xb = x;
            rx0 = ddg_rx((LONG)xa);
            rx1 = ddg_rx((LONG)xb);
            if (rx1 > (LONG)GL.w)
                rx1 = (LONG)GL.w;               /* never past Glide's buffer */
            if (ry1 > (LONG)GL.h)
                ry1 = (LONG)GL.h;
            if (rx1 - rx0 > 2048)
                rx1 = rx0 + 2048;
            for (gx = xa; gx < xb; gx++) {
                LONG a = ddg_rx((LONG)gx) - rx0, b = ddg_rx((LONG)gx + 1) - rx0;
                for (; a < b && a < 2048; a++)
                    rbuf[a] = row[gx];
                row[gx] = (WORD)SHADOW_KEY;
            }
            n = rx1 - rx0;
            for (ry = ry0; ry < ry1; ry++)
                lfb_put565((BYTE *)li.lfbPtr + ry * li.strideInBytes + rx0 * 2, rbuf, n);
            written += xb - xa;
        }
    }
    if (locked)
        G.grLfbUnlock(GR_LFB_WRITE_ONLY, glide_buf(s));
    if (watched)
        p_ResetWriteWatch(s->shadow, shadow_bytes(s));   /* our own re-keying is not the game's */
    GL.shadow_px += written;
}

/* the real pixels, game size: each game pixel reads the render pixel at its
 * block's top left. Slow (uncached reads): READONLY locks and copies only */
static WORD *shadow_read(ddg_surf *s)
{
    DWORD gw = s->sd.dwWidth, gh = s->sd.dwHeight, x, y;
    GrLfbInfo_t li;
    WORD *dst = shadow_get(s);
    if (!dst)
        return NULL;
    memset(&li, 0, sizeof li);
    li.size = sizeof li;
    if (!G.grLfbLock(GR_LFB_READ_ONLY, glide_buf(s), GR_LFBWRITEMODE_565, GR_ORIGIN_UPPER_LEFT, FXFALSE,
                     &li)) {
        DDG_LOGN(4, "shadow: %s read lock refused - the Lock fails", kind_name(s->kind));
        return NULL;            /* never an all-key frame passed off as the real one */
    }
    for (y = 0; y < gh; y++) {
        const BYTE *line = (const BYTE *)li.lfbPtr + ddg_ry((LONG)y) * li.strideInBytes;
        if (GL.c32) {
            const DWORD *src = (const DWORD *)line;
            for (x = 0; x < gw; x++) {
                DWORD p = src[ddg_rx((LONG)x)];
                dst[y * gw + x] = (WORD)(((p >> 8) & 0xf800) | ((p >> 5) & 0x07e0) | ((p >> 3) & 0x001f));
            }
        } else {
            const WORD *src = (const WORD *)line;
            for (x = 0; x < gw; x++)
                dst[y * gw + x] = src[ddg_rx((LONG)x)];
        }
    }
    G.grLfbUnlock(GR_LFB_READ_ONLY, glide_buf(s));
    DDG_LOGN(8, "shadow: %s read back (%lux%lu) - a READONLY Lock or a copy from the screen",
             kind_name(s->kind), (unsigned long)gw, (unsigned long)gh);
    return dst;
}

/* after a read-back, the shadow must be all key again before it is written */
static void shadow_rekey(ddg_surf *s)
{
    DWORD i;
    if (!s->shadow)
        return;
    for (i = 0; i < s->shadow_px; i++)
        s->shadow[i] = (WORD)SHADOW_KEY;
    if (ww_available())
        p_ResetWriteWatch(s->shadow, shadow_bytes(s));
}

/* ---- lockdiag: what the game draws into the frame buffer by Lock ------------------------------
 * ddglide.ini lockdiag=N: in every Nth frame, each Lock of the front or back
 * buffer reads the whole buffer before and after (through the read lock, as
 * the game's own reads go) and logs how many pixels changed and where. Slow
 * (two full LFB reads a Lock): a diagnostic, never a setting to leave on. */
static BYTE *g_diag_before;
static DWORD g_diag_cap;
static DWORD g_lock_frame, g_lock_idx;

static void diag_read(const ddg_surf *s, BYTE *dst)
{
    DWORD w = s->sd.dwWidth, h = s->sd.dwHeight, y;
    for (y = 0; y < h; y++)
        memcpy(dst + y * w * 2, (const BYTE *)s->lfb_rd.lfbPtr + y * s->lfb_rd.strideInBytes, w * 2);
}

static void diag_begin(ddg_surf *s)
{
    DWORD need = s->sd.dwWidth * s->sd.dwHeight * 2;
    s->lock_diag = 0;
    /* in-game frames only: the menus never flip (swaps stay 0), and diffing
     * every menu Lock slows the menu to a frame a second - too slow for a click */
    if (!ddg_lockdiag || s->kind == DDG_KIND_ZBUF || s->lock_shadow || GL.swaps == 0 ||
        (GL.swaps % (DWORD)ddg_lockdiag) != 0)
        return;
    if (need > g_diag_cap) {
        if (g_diag_before)
            HeapFree(GetProcessHeap(), 0, g_diag_before);
        g_diag_before = (BYTE *)HeapAlloc(GetProcessHeap(), 0, need);
        g_diag_cap = g_diag_before ? need : 0;
        if (!g_diag_before)
            return;
    }
    diag_read(s, g_diag_before);
    s->lock_diag = 1;
}

static void diag_end(ddg_surf *s)
{
    DWORD w = s->sd.dwWidth, h = s->sd.dwHeight, x, y, n = 0;
    LONG x0 = (LONG)w, y0 = (LONG)h, x1 = -1, y1 = -1;
    DWORD rows = 0;
    if (!s->lock_diag)
        return;
    s->lock_diag = 0;
    for (y = 0; y < h; y++) {
        const WORD *a = (const WORD *)(g_diag_before + y * w * 2);
        const WORD *b = (const WORD *)((const BYTE *)s->lfb_rd.lfbPtr + y * s->lfb_rd.strideInBytes);
        DWORD c = 0;
        for (x = 0; x < w; x++)
            if (a[x] != b[x]) {
                c++;
                if ((LONG)x < x0) x0 = (LONG)x;
                if ((LONG)x > x1) x1 = (LONG)x;
            }
        if (c) {
            rows++;
            n += c;
            if ((LONG)y < y0) y0 = (LONG)y;
            y1 = (LONG)y;
        }
    }
    ddg_log("lockdiag frame %lu lock #%lu (%s %lux%lu): %lu px changed in %lu rows, box %ld,%ld-%ld,%ld",
            (unsigned long)GL.swaps, (unsigned long)g_lock_idx, kind_name(s->kind), (unsigned long)w,
            (unsigned long)h, (unsigned long)n, (unsigned long)rows, n ? x0 : 0L, n ? y0 : 0L,
            n ? x1 : 0L, n ? y1 : 0L);
}

/* ---- Lock / Unlock --------------------------------------------------------------------------- */

static HRESULT surf_lock(ddg_surf *s, RECT *r, DDSURFACEDESC2 *d, DWORD flags)
{
    BYTE *base;
    LONG pitch;
    int bpp = bytespp(s);
    if (!d)
        return DDERR_INVALIDPARAMS;
    if (s->locked) {
        DDG_LOGN(8, "Lock of a locked %s surface", kind_name(s->kind));
        return DDERR_SURFACEBUSY;
    }
    s->lock_shadow = 0;
    if (s->kind == DDG_KIND_ZBUF && on_glide(s) && (GL.scaled || GL.c32)) {
        /* Glide's Z is render size (and 24-bit at 32 bpp): it is not the game's
         * 16-bit game-size Z surface, so it is not handed out */
        DDG_LOGN(8, "Lock of the Z surface in a scaled/32 bpp session: refused");
        return DDERR_UNSUPPORTED;
    }
    if (mirror_screen(s)) {
        WORD *sh;
        G.grFinish();           /* as Glide's own LFB lock waits */
        sh = mirror_get(s);
        if (!sh)
            return DDERR_OUTOFMEMORY;
        base = (BYTE *)sh;
        pitch = (LONG)s->sd.dwWidth * 2;
        s->lock_shadow = 3;
        GL.locks_front++;
    } else if (scaled_screen(s)) {
        WORD *sh;
        /* a Lock waits for the frame, as Glide's LFB lock does (games lock to pace) */
        G.grFinish();
        sh = (flags & DDLOCK_READONLY) ? shadow_read(s) : shadow_get(s);
        if (!sh)
            return DDERR_OUTOFMEMORY;
        base = (BYTE *)sh;
        pitch = (LONG)s->sd.dwWidth * 2;
        s->lock_shadow = (flags & DDLOCK_READONLY) ? 2 : 1;
        if (s->kind == DDG_KIND_BACK)
            GL.locks_back++;
        else
            GL.locks_front++;
    } else if (on_glide(s)) {
        if (!lfb_lock(s, !(flags & DDLOCK_READONLY)))
            return DDERR_SURFACEBUSY;
        base = (BYTE *)s->lfb.lfbPtr;
        pitch = (LONG)s->lfb.strideInBytes;
        if (s->kind == DDG_KIND_BACK)
            GL.locks_back++;
        else if (s->kind == DDG_KIND_PRIMARY)
            GL.locks_front++;
        if (g_lock_frame != GL.swaps) {
            g_lock_frame = GL.swaps;
            g_lock_idx = 0;
        }
        g_lock_idx++;
        diag_begin(s);
    } else {
        if (!s->mem && !alloc_mem(s))
            return DDERR_OUTOFMEMORY;
        base = s->mem;
        pitch = s->pitch;
    }
    {
        DWORD sz = d->dwSize;
        *d = s->sd;
        d->dwSize = sz;
    }
    d->dwFlags |= DDSD_PITCH | DDSD_LPSURFACE;
    d->lPitch = pitch;
    s->lock_has_rect = r != NULL;
    if (r) {
        s->lock_rect = *r;
        base += r->top * pitch + r->left * bpp;
    }
    d->lpSurface = base;
    s->locked = 1;
    DDG_LOGN(48, "Lock %s %lux%lu rect %s%ld,%ld-%ld,%ld flags %lx -> %p pitch %ld",
             kind_name(s->kind), (unsigned long)s->sd.dwWidth, (unsigned long)s->sd.dwHeight,
             r ? "" : "(all) ", r ? r->left : 0L, r ? r->top : 0L, r ? r->right : 0L,
             r ? r->bottom : 0L, (unsigned long)flags, (void *)base, (long)pitch);
    return DD_OK;
}

static HRESULT surf_unlock(ddg_surf *s)
{
    if (!s->locked)
        return DDERR_NOTLOCKED;
    if (s->lock_shadow == 3) {
        mirror_upload(s);
        s->lock_shadow = 0;
        if (s->kind == DDG_KIND_PRIMARY)
            ddg_glide_snapshot(GR_BUFFER_FRONTBUFFER);
    } else if (s->lock_shadow) {
        if (s->lock_shadow == 1 && ddg_shadowtest && s->kind == DDG_KIND_BACK && s->shadow &&
            s->sd.dwWidth >= 32 && s->sd.dwHeight >= 32) {
            /* a known patch through the same path a game's Lock-drawn pixels take:
             * red, green, blue and white bars, 6 game pixels each, rows 8..31 */
            static const WORD bar[4] = { 0xf800, 0x07e0, 0x001f, 0xffff };
            DWORD y, x;
            for (y = 8; y < 32; y++)
                for (x = 8; x < 32; x++)
                    s->shadow[y * s->sd.dwWidth + x] = bar[(x - 8) / 6];
        }
        if (s->lock_shadow == 2)
            shadow_rekey(s);        /* a read: nothing to draw, the shadow goes back to key */
        else
            shadow_upload(s);
        s->lock_shadow = 0;
        if (s->kind == DDG_KIND_PRIMARY)
            ddg_glide_snapshot(GR_BUFFER_FRONTBUFFER);
    } else if (s->lock_lfb) {
        diag_end(s);
        lfb_unlock(s);
        if (s->kind == DDG_KIND_PRIMARY)    /* a screen drawn without flips (the menus) */
            ddg_glide_snapshot(GR_BUFFER_FRONTBUFFER);
    }
    s->locked = 0;
    if (s->kind == DDG_KIND_TEX)
        tex_changed(s);
    s->uniq++;
    return DD_OK;
}

/* ---- Blt ------------------------------------------------------------------------------------------- */

static GrColor_t argb_of(const ddg_surf *s, DWORD c)
{
    if (bytespp(s) == 2) {
        DWORD r = (c >> 11) & 31, g = (c >> 5) & 63, b = c & 31;
        return 0xff000000u | ((r * 255 / 31) << 16) | ((g * 255 / 63) << 8) | (b * 255 / 31);
    }
    return c | 0xff000000u;
}

static void rect_of(const ddg_surf *s, const RECT *in, RECT *out)
{
    if (in) {
        *out = *in;
    } else {
        out->left = out->top = 0;
        out->right = (LONG)s->sd.dwWidth;
        out->bottom = (LONG)s->sd.dwHeight;
    }
}

/* the pixels of a surface for a copy: system memory, or a locked LFB */
static BYTE *pixels(ddg_surf *s, LONG *pitch, int write)
{
    if (mirror_screen(s)) {
        WORD *sh = mirror_get(s);
        if (!sh)
            return NULL;
        s->lock_shadow = write ? 3 : 4;     /* 4: read from the mirror, nothing to send */
        *pitch = (LONG)s->sd.dwWidth * 2;
        return (BYTE *)sh;
    }
    if (scaled_screen(s)) {
        WORD *sh = write ? shadow_get(s) : shadow_read(s);
        if (!sh)
            return NULL;
        s->lock_shadow = write ? 1 : 2;
        *pitch = (LONG)s->sd.dwWidth * 2;
        return (BYTE *)sh;
    }
    if (on_glide(s)) {
        if (!lfb_lock(s, write))
            return NULL;
        *pitch = (LONG)s->lfb.strideInBytes;
        return (BYTE *)s->lfb.lfbPtr;
    }
    if (!s->mem && !alloc_mem(s))
        return NULL;
    *pitch = s->pitch;
    return s->mem;
}

static void pixels_done(ddg_surf *s)
{
    if (s->lock_shadow == 3 || s->lock_shadow == 4) {
        if (s->lock_shadow == 3)
            mirror_upload(s);
        s->lock_shadow = 0;
    }
    if (s->lock_shadow) {
        if (s->lock_shadow == 2)
            shadow_rekey(s);
        else
            shadow_upload(s);
        s->lock_shadow = 0;
    }
    if (s->lock_lfb)
        lfb_unlock(s);
    if (s->kind == DDG_KIND_TEX)
        tex_changed(s);
}

static HRESULT do_fill(ddg_surf *d, const RECT *dr, DWORD color, int depth)
{
    RECT r;
    rect_of(d, dr, &r);
    if (on_glide(d)) {
        G.grClipWindow((FxU32)ddg_rx(r.left), (FxU32)ddg_ry(r.top), (FxU32)ddg_rx(r.right),
                       (FxU32)ddg_ry(r.bottom));
        if (depth) {
            G.grColorMask(FXFALSE, FXFALSE);
            G.grDepthMask(FXTRUE);
            /* the game's depth is 16-bit; a 24-bit Z (32 bpp) takes it widened */
            G.grBufferClear(0, 0, GL.c32 ? (((color & 0xffff) << 8) | ((color & 0xffff) >> 8)) : (color & 0xffff));
        } else {
            G.grColorMask(FXTRUE, FXFALSE);
            G.grDepthMask(FXFALSE);
            G.grBufferClear(argb_of(d, color), 0, 0);
        }
        G.grColorMask(FXTRUE, FXFALSE);
        G.grClipWindow(0, 0, GL.w, GL.h);
        ddg_dev_state_lost();           /* clip, masks: the device sends its state again */
        if (!depth && d->shadow && d->shadow_mirror && mirror_screen(d)) {
            /* the menu mirror must stay the screen: the same fill, in memory */
            LONG x, y, gw = (LONG)d->sd.dwWidth, gh = (LONG)d->sd.dwHeight;
            WORD c = (WORD)color;
            for (y = r.top < 0 ? 0 : r.top; y < r.bottom && y < gh; y++)
                for (x = r.left < 0 ? 0 : r.left; x < r.right && x < gw; x++)
                    d->shadow[y * gw + x] = c;
            if (ww_available())
                p_ResetWriteWatch(d->shadow, shadow_bytes(d));   /* already on the screen: nothing to send */
        }
        return DD_OK;
    } else {
        LONG pitch;
        BYTE *p = pixels(d, &pitch, 1);
        int bpp = bytespp(d), x, y;
        if (!p)
            return DDERR_GENERIC;
        for (y = r.top; y < r.bottom; y++)
            for (x = r.left; x < r.right; x++) {
                BYTE *q = p + y * pitch + x * bpp;
                if (bpp == 2)
                    *(WORD *)q = (WORD)color;
                else if (bpp == 4)
                    *(DWORD *)q = color;
                else
                    *q = (BYTE)color;
            }
        pixels_done(d);
    }
    return DD_OK;
}

static HRESULT do_copy(ddg_surf *d, const RECT *dr_in, ddg_surf *s, const RECT *sr_in, int keysrc)
{
    RECT dr, sr;
    LONG dp, sp;
    BYTE *dpix, *spix;
    int bpp = bytespp(d), x, y, dw, dh, sw, sh;
    WORD key = (WORD)s->ck_src.dwColorSpaceLowValue;
    rect_of(d, dr_in, &dr);
    rect_of(s, sr_in, &sr);
    if (bpp != bytespp(s)) {
        DDG_LOGN(8, "Blt between %d and %d bytes a pixel: not done", bytespp(s), bpp);
        return DDERR_UNSUPPORTED;
    }
    if (d == s) {
        DDG_LOGN(8, "Blt within one surface: not done");
        return DDERR_UNSUPPORTED;
    }
    spix = pixels(s, &sp, 0);
    if (!spix)
        return DDERR_GENERIC;
    dpix = pixels(d, &dp, 1);
    if (!dpix) {
        pixels_done(s);
        return DDERR_GENERIC;
    }
    dw = dr.right - dr.left;
    dh = dr.bottom - dr.top;
    sw = sr.right - sr.left;
    sh = sr.bottom - sr.top;
    for (y = 0; y < dh; y++) {
        int syy = sr.top + (sh == dh ? y : y * sh / dh);
        BYTE *drow = dpix + (dr.top + y) * dp + dr.left * bpp;
        const BYTE *srow = spix + syy * sp + sr.left * bpp;
        if (!keysrc && sw == dw) {
            memcpy(drow, srow, (size_t)dw * bpp);
            continue;
        }
        for (x = 0; x < dw; x++) {
            int sx = sw == dw ? x : x * sw / dw;
            if (bpp == 2) {
                WORD v = ((const WORD *)srow)[sx];
                if (!keysrc || v != key)
                    ((WORD *)drow)[x] = v;
            } else {
                memcpy(drow + x * bpp, srow + sx * bpp, bpp);
            }
        }
    }
    pixels_done(d);
    pixels_done(s);
    return DD_OK;
}

static HRESULT surf_blt(ddg_surf *d, RECT *dr, ddg_surf *s, RECT *sr, DWORD flags, DDBLTFX *fx)
{
    DDG_LOGN(48, "Blt %s <- %s flags %lx", kind_name(d->kind), s ? kind_name(s->kind) : "-",
             (unsigned long)flags);
    if (flags & DDBLT_COLORFILL)
        return fx ? do_fill(d, dr, fx->dwFillColor, 0) : DDERR_INVALIDPARAMS;
    if (flags & DDBLT_DEPTHFILL)
        return fx ? do_fill(d, dr, fx->dwFillDepth, 1) : DDERR_INVALIDPARAMS;
    if (!s)
        return DDERR_INVALIDPARAMS;
    if (d->kind == DDG_KIND_PRIMARY && s->kind == DDG_KIND_BACK && on_glide(d)) {
        /* presenting by Blt: that is a swap here */
        G.grBufferSwap(1);
        GL.frame++;
        GL.swaps++;
        return DD_OK;
    }
    return do_copy(d, dr, s, sr, (flags & (DDBLT_KEYSRC | DDBLT_KEYSRCOVERRIDE)) != 0);
}

/* ---- the IDirectDrawSurface4 methods ------------------------------------------------------------- */

static HRESULT surf_qi(ddg_surf *s, REFIID r, void **o)
{
    void *p = NULL;
    if (!o)
        return E_POINTER;
    if (IsEqualGUID(r, &IID_IUnknown) || IsEqualGUID(r, &IID_IDirectDrawSurface))
        p = &s->s1;
    else if (IsEqualGUID(r, &IID_IDirectDrawSurface2))
        p = &s->s2;
    else if (IsEqualGUID(r, &IID_IDirectDrawSurface3))
        p = &s->s3;
    else if (IsEqualGUID(r, &IID_IDirectDrawSurface4))
        p = &s->s4;
    else if (IsEqualGUID(r, &IID_IDirect3DTexture2) && s->kind == DDG_KIND_TEX)
        p = &s->t2;
    else if (IsEqualGUID(r, &IID_IDirectDrawGammaControl) && s->kind == DDG_KIND_PRIMARY)
        p = &s->gam;
    if (!p) {
        DDG_LOGN(32, "surface QueryInterface({%08lx-...}) on a %s surface: E_NOINTERFACE",
                 (unsigned long)r->Data1, kind_name(s->kind));
        *o = NULL;
        return E_NOINTERFACE;
    }
    *o = p;
    InterlockedIncrement(&s->ref);
    return S_OK;
}

static HRESULT WINAPI s4_QueryInterface(IDirectDrawSurface4 *T, REFIID r, void **o) { return surf_qi(S_OF4(T), r, o); }
static ULONG WINAPI s4_AddRef(IDirectDrawSurface4 *T) { return (ULONG)InterlockedIncrement(&S_OF4(T)->ref); }
static ULONG WINAPI s4_Release(IDirectDrawSurface4 *T) { return surf_release(S_OF4(T)); }

static HRESULT WINAPI s4_AddAttachedSurface(IDirectDrawSurface4 *T, LPDIRECTDRAWSURFACE4 a)
{
    ddg_surf *s = S_OF4(T), *z = ddg_surf_of_any((IUnknown *)a);
    if (!z)
        return DDERR_INVALIDPARAMS;
    if (z->kind != DDG_KIND_ZBUF) {
        DDG_LOGN(8, "AddAttachedSurface of a %s surface: not done", kind_name(z->kind));
        return DDERR_CANNOTATTACHSURFACE;
    }
    if (s->zbuf)
        IDirectDrawSurface4_Release(&s->zbuf->s4);
    s->zbuf = z;
    InterlockedIncrement(&z->ref);
    ddg_log("AddAttachedSurface: Z on the %s surface", kind_name(s->kind));
    return DD_OK;
}

static HRESULT WINAPI s4_AddOverlayDirtyRect(IDirectDrawSurface4 *T, LPRECT r) { return DDERR_UNSUPPORTED; }

static HRESULT WINAPI s4_Blt(IDirectDrawSurface4 *T, LPRECT dr, LPDIRECTDRAWSURFACE4 src, LPRECT sr, DWORD f,
                             LPDDBLTFX fx)
{
    return surf_blt(S_OF4(T), dr, ddg_surf_of_any((IUnknown *)src), sr, f, fx);
}

static HRESULT WINAPI s4_BltBatch(IDirectDrawSurface4 *T, LPDDBLTBATCH b, DWORD n, DWORD f)
{
    DDG_UNIMPL("Surface::BltBatch");
    return DDERR_UNSUPPORTED;
}

static HRESULT WINAPI s4_BltFast(IDirectDrawSurface4 *T, DWORD x, DWORD y, LPDIRECTDRAWSURFACE4 src, LPRECT sr,
                                 DWORD trans)
{
    ddg_surf *d = S_OF4(T), *s = ddg_surf_of_any((IUnknown *)src);
    RECT r, dr;
    if (!s)
        return DDERR_INVALIDPARAMS;
    rect_of(s, sr, &r);
    dr.left = (LONG)x;
    dr.top = (LONG)y;
    dr.right = dr.left + (r.right - r.left);
    dr.bottom = dr.top + (r.bottom - r.top);
    DDG_LOGN(48, "BltFast %s <- %s at %lu,%lu trans %lx", kind_name(d->kind), kind_name(s->kind),
             (unsigned long)x, (unsigned long)y, (unsigned long)trans);
    return do_copy(d, &dr, s, &r, (trans & DDBLTFAST_SRCCOLORKEY) != 0);
}

static HRESULT WINAPI s4_DeleteAttachedSurface(IDirectDrawSurface4 *T, DWORD f, LPDIRECTDRAWSURFACE4 a)
{
    ddg_surf *s = S_OF4(T), *z = ddg_surf_of_any((IUnknown *)a);
    if (z && s->zbuf == z) {
        s->zbuf = NULL;
        IDirectDrawSurface4_Release(&z->s4);
        return DD_OK;
    }
    return DDERR_SURFACENOTATTACHED;
}

static HRESULT enum_attached(ddg_surf *s, void *ctx, LPDDENUMSURFACESCALLBACK2 cb2, LPDDENUMSURFACESCALLBACK cb1)
{
    ddg_surf *list[3];
    int n = 0, i;
    if (s->back) list[n++] = s->back;
    if (s->zbuf) list[n++] = s->zbuf;
    if (s->mip) list[n++] = s->mip;
    for (i = 0; i < n; i++) {
        HRESULT r;
        InterlockedIncrement(&list[i]->ref);
        if (cb2) {
            DDSURFACEDESC2 d = list[i]->sd;
            r = cb2(&list[i]->s4, &d, ctx);
        } else {
            DDSURFACEDESC d;
            desc2_to1(&list[i]->sd, &d);
            r = cb1(&list[i]->s1, &d, ctx);
        }
        if (r == DDENUMRET_CANCEL)
            break;
    }
    return DD_OK;
}

static HRESULT WINAPI s4_EnumAttachedSurfaces(IDirectDrawSurface4 *T, LPVOID ctx, LPDDENUMSURFACESCALLBACK2 cb)
{
    return cb ? enum_attached(S_OF4(T), ctx, cb, NULL) : DDERR_INVALIDPARAMS;
}

static HRESULT WINAPI s4_EnumOverlayZOrders(IDirectDrawSurface4 *T, DWORD f, LPVOID c, LPDDENUMSURFACESCALLBACK2 cb)
{ return DD_OK; }

static HRESULT surf_flip(ddg_surf *s, DWORD flags)
{
    if (s->kind != DDG_KIND_PRIMARY) {
        DDG_LOGN(8, "Flip on a %s surface", kind_name(s->kind));
        return DDERR_NOTFLIPPABLE;
    }
    if (!GL.open)
        return DD_OK;
    ddg_glide_snapshot(GR_BUFFER_BACKBUFFER);
    G.grBufferSwap(ddg_swapinterval >= 0 ? (FxU32)ddg_swapinterval : (flags & DDFLIP_NOVSYNC) ? 0 : 1);
    GL.frame++;
    GL.swaps++;
    {
        /* the frame rate, every 256 swaps: what the measurement reads */
        static DWORD t0, n0, d0, tr0, lb0, lf0, sp0;
        if ((GL.swaps & 255) == 0) {
            DWORD now = GetTickCount();
            if (t0 && now > t0)
                ddg_log("fps %.2f over %lu frames (%lu ms): %.0f draws, %.0f triangles, "
                        "%.1f back / %.1f front Locks a frame%s",
                        (GL.swaps - n0) * 1000.0 / (now - t0), (unsigned long)(GL.swaps - n0),
                        (unsigned long)(now - t0), (double)(GL.draws - d0) / (GL.swaps - n0),
                        (double)(GL.tris - tr0) / (GL.swaps - n0),
                        (double)(GL.locks_back - lb0) / (GL.swaps - n0),
                        (double)(GL.locks_front - lf0) / (GL.swaps - n0),
                        GL.scaled ? " (scaled)" : "");
            if (GL.scaled)
                ddg_log("  shadow: %.0f game pixels drawn by Lock a frame",
                        (double)(GL.shadow_px - sp0) / (GL.swaps - n0));
            t0 = now;
            n0 = GL.swaps;
            d0 = GL.draws;
            tr0 = GL.tris;
            lb0 = GL.locks_back;
            lf0 = GL.locks_front;
            sp0 = GL.shadow_px;
        }
    }
    if ((GL.swaps & 1023) == 0)
        ddg_log("frame %lu: %lu draws, %lu triangles, %lu downloads (%lu KB), %lu evictions so far",
                (unsigned long)GL.swaps, (unsigned long)GL.draws, (unsigned long)GL.tris,
                (unsigned long)GL.downloads, (unsigned long)(GL.download_bytes >> 10),
                (unsigned long)GL.evictions);
    return DD_OK;
}

static HRESULT WINAPI s4_Flip(IDirectDrawSurface4 *T, LPDIRECTDRAWSURFACE4 tgt, DWORD f)
{
    return surf_flip(S_OF4(T), f);
}

static ddg_surf *attached(ddg_surf *s, DWORD caps)
{
    if ((caps & DDSCAPS_BACKBUFFER) && s->back)
        return s->back;
    if ((caps & DDSCAPS_FLIP) && s->back)
        return s->back;
    if ((caps & DDSCAPS_ZBUFFER) && s->zbuf)
        return s->zbuf;
    if ((caps & DDSCAPS_MIPMAP) && s->mip)
        return s->mip;
    if ((caps & DDSCAPS_TEXTURE) && s->mip)
        return s->mip;
    return NULL;
}

static HRESULT WINAPI s4_GetAttachedSurface(IDirectDrawSurface4 *T, LPDDSCAPS2 c, LPDIRECTDRAWSURFACE4 *o)
{
    ddg_surf *s = S_OF4(T), *a;
    if (!c || !o)
        return DDERR_INVALIDPARAMS;
    a = attached(s, c->dwCaps);
    DDG_LOGN(32, "GetAttachedSurface(caps %lx) on %s -> %s", (unsigned long)c->dwCaps,
             kind_name(s->kind), a ? kind_name(a->kind) : "NOT FOUND");
    if (!a) {
        *o = NULL;
        return DDERR_NOTFOUND;
    }
    InterlockedIncrement(&a->ref);
    *o = &a->s4;
    return DD_OK;
}

static HRESULT WINAPI s4_GetBltStatus(IDirectDrawSurface4 *T, DWORD f) { return DD_OK; }

static HRESULT WINAPI s4_GetCaps(IDirectDrawSurface4 *T, LPDDSCAPS2 c)
{
    if (!c)
        return DDERR_INVALIDPARAMS;
    *c = S_OF4(T)->sd.ddsCaps;
    return DD_OK;
}

static HRESULT WINAPI s4_GetClipper(IDirectDrawSurface4 *T, LPDIRECTDRAWCLIPPER *o)
{
    ddg_surf *s = S_OF4(T);
    if (!o)
        return DDERR_INVALIDPARAMS;
    if (!s->clip)
        return DDERR_NOCLIPPERATTACHED;
    *o = &s->clip->clip;
    IDirectDrawClipper_AddRef(*o);
    return DD_OK;
}

static HRESULT WINAPI s4_GetColorKey(IDirectDrawSurface4 *T, DWORD f, LPDDCOLORKEY k)
{
    ddg_surf *s = S_OF4(T);
    if (!k)
        return DDERR_INVALIDPARAMS;
    if ((f & DDCKEY_SRCBLT) && (s->ck_flags & DDCKEY_SRCBLT)) {
        *k = s->ck_src;
        return DD_OK;
    }
    if ((f & DDCKEY_DESTBLT) && (s->ck_flags & DDCKEY_DESTBLT)) {
        *k = s->ck_dst;
        return DD_OK;
    }
    return DDERR_NOCOLORKEY;
}

/* GetDC: a DIB section holding the surface's pixels; ReleaseDC puts it back */
static HRESULT surf_getdc(ddg_surf *s, HDC *o)
{
    struct { BITMAPINFOHEADER h; DWORD masks[3]; } bi;
    LONG pitch;
    BYTE *p;
    DWORD y;
    int bpp = bytespp(s);
    if (!o)
        return DDERR_INVALIDPARAMS;
    if (s->dc)
        return DDERR_DCALREADYCREATED;
    memset(&bi, 0, sizeof bi);
    bi.h.biSize = sizeof bi.h;
    bi.h.biWidth = (LONG)s->sd.dwWidth;
    bi.h.biHeight = -(LONG)s->sd.dwHeight;
    bi.h.biPlanes = 1;
    bi.h.biBitCount = (WORD)(bpp * 8);
    bi.h.biCompression = bpp == 2 ? BI_BITFIELDS : BI_RGB;
    bi.masks[0] = 0xf800;
    bi.masks[1] = 0x07e0;
    bi.masks[2] = 0x001f;
    s->dc = CreateCompatibleDC(NULL);
    s->dib = CreateDIBSection(s->dc, (BITMAPINFO *)&bi, DIB_RGB_COLORS, &s->dib_bits, NULL, 0);
    if (!s->dc || !s->dib) {
        if (s->dib) DeleteObject(s->dib);
        if (s->dc) DeleteDC(s->dc);
        s->dc = NULL;
        return DDERR_GENERIC;
    }
    s->dib_old = (HBITMAP)SelectObject(s->dc, s->dib);
    p = pixels(s, &pitch, 0);
    if (p) {
        DWORD row = s->sd.dwWidth * bpp, dpitch = (row + 3) & ~3u;
        for (y = 0; y < s->sd.dwHeight; y++)
            memcpy((BYTE *)s->dib_bits + y * dpitch, p + y * pitch, row);
        pixels_done(s);
    }
    GdiFlush();
    *o = s->dc;
    DDG_LOGN(16, "GetDC on a %s surface", kind_name(s->kind));
    return DD_OK;
}

static HRESULT surf_releasedc(ddg_surf *s, HDC dc)
{
    LONG pitch;
    BYTE *p;
    DWORD y;
    int bpp = bytespp(s);
    if (!s->dc || dc != s->dc)
        return DDERR_INVALIDPARAMS;
    GdiFlush();
    p = pixels(s, &pitch, 1);
    if (p) {
        DWORD row = s->sd.dwWidth * bpp, dpitch = (row + 3) & ~3u;
        for (y = 0; y < s->sd.dwHeight; y++)
            memcpy(p + y * pitch, (BYTE *)s->dib_bits + y * dpitch, row);
        pixels_done(s);
    }
    SelectObject(s->dc, s->dib_old);
    DeleteObject(s->dib);
    DeleteDC(s->dc);
    s->dc = NULL;
    s->dib = NULL;
    return DD_OK;
}

static HRESULT WINAPI s4_GetDC(IDirectDrawSurface4 *T, HDC *o) { return surf_getdc(S_OF4(T), o); }
static HRESULT WINAPI s4_GetFlipStatus(IDirectDrawSurface4 *T, DWORD f) { return DD_OK; }
static HRESULT WINAPI s4_GetOverlayPosition(IDirectDrawSurface4 *T, LPLONG x, LPLONG y) { return DDERR_NOTAOVERLAYSURFACE; }

static HRESULT WINAPI s4_GetPalette(IDirectDrawSurface4 *T, LPDIRECTDRAWPALETTE *o)
{
    ddg_surf *s = S_OF4(T);
    if (!o)
        return DDERR_INVALIDPARAMS;
    if (!s->pal)
        return DDERR_NOPALETTEATTACHED;
    *o = &s->pal->pal;
    IDirectDrawPalette_AddRef(*o);
    return DD_OK;
}

static HRESULT WINAPI s4_GetPixelFormat(IDirectDrawSurface4 *T, LPDDPIXELFORMAT pf)
{
    if (!pf)
        return DDERR_INVALIDPARAMS;
    *pf = S_OF4(T)->sd.ddpfPixelFormat;
    return DD_OK;
}

static HRESULT WINAPI s4_GetSurfaceDesc(IDirectDrawSurface4 *T, LPDDSURFACEDESC2 d)
{
    if (!d)
        return DDERR_INVALIDPARAMS;
    *d = S_OF4(T)->sd;
    d->dwSize = sizeof *d;
    return DD_OK;
}

static HRESULT WINAPI s4_Initialize(IDirectDrawSurface4 *T, LPDIRECTDRAW dd, LPDDSURFACEDESC2 d)
{ return DDERR_ALREADYINITIALIZED; }
static HRESULT WINAPI s4_IsLost(IDirectDrawSurface4 *T) { return DD_OK; }
static HRESULT WINAPI s4_Lock(IDirectDrawSurface4 *T, LPRECT r, LPDDSURFACEDESC2 d, DWORD f, HANDLE e)
{ return surf_lock(S_OF4(T), r, d, f); }
static HRESULT WINAPI s4_ReleaseDC(IDirectDrawSurface4 *T, HDC dc) { return surf_releasedc(S_OF4(T), dc); }

static HRESULT WINAPI s4_Restore(IDirectDrawSurface4 *T)
{
    ddg_surf *s = S_OF4(T);
    if (s->kind == DDG_KIND_TEX)
        tex_changed(s);
    return DD_OK;
}

static HRESULT WINAPI s4_SetClipper(IDirectDrawSurface4 *T, LPDIRECTDRAWCLIPPER c)
{
    S_OF4(T)->clip = c ? DDG_OBJ(c, ddg_clip, clip) : NULL;
    return DD_OK;
}

static HRESULT WINAPI s4_SetColorKey(IDirectDrawSurface4 *T, DWORD f, LPDDCOLORKEY k)
{
    ddg_surf *s = S_OF4(T);
    DDG_LOGN(16, "SetColorKey(flags %lx, %lx..%lx) on a %s surface", (unsigned long)f,
             k ? (unsigned long)k->dwColorSpaceLowValue : 0ul,
             k ? (unsigned long)k->dwColorSpaceHighValue : 0ul, kind_name(s->kind));
    if (f & DDCKEY_SRCBLT) {
        if (k) { s->ck_src = *k; s->ck_flags |= DDCKEY_SRCBLT; }
        else s->ck_flags &= ~DDCKEY_SRCBLT;
    }
    if (f & DDCKEY_DESTBLT) {
        if (k) { s->ck_dst = *k; s->ck_flags |= DDCKEY_DESTBLT; }
        else s->ck_flags &= ~DDCKEY_DESTBLT;
    }
    return DD_OK;
}

static HRESULT WINAPI s4_SetOverlayPosition(IDirectDrawSurface4 *T, LONG x, LONG y) { return DDERR_NOTAOVERLAYSURFACE; }

static HRESULT WINAPI s4_SetPalette(IDirectDrawSurface4 *T, LPDIRECTDRAWPALETTE p)
{
    ddg_surf *s = S_OF4(T);
    DDG_LOGN(8, "SetPalette on a %s surface", kind_name(s->kind));
    s->pal = p ? DDG_OBJ(p, ddg_pal, pal) : NULL;
    return DD_OK;
}

static HRESULT WINAPI s4_Unlock(IDirectDrawSurface4 *T, LPRECT r) { return surf_unlock(S_OF4(T)); }
static HRESULT WINAPI s4_UpdateOverlay(IDirectDrawSurface4 *T, LPRECT a, LPDIRECTDRAWSURFACE4 b, LPRECT c, DWORD f,
                                       LPDDOVERLAYFX fx) { return DDERR_NOTAOVERLAYSURFACE; }
static HRESULT WINAPI s4_UpdateOverlayDisplay(IDirectDrawSurface4 *T, DWORD f) { return DDERR_NOTAOVERLAYSURFACE; }
static HRESULT WINAPI s4_UpdateOverlayZOrder(IDirectDrawSurface4 *T, DWORD f, LPDIRECTDRAWSURFACE4 r)
{ return DDERR_NOTAOVERLAYSURFACE; }

static HRESULT WINAPI s4_GetDDInterface(IDirectDrawSurface4 *T, LPVOID *o)
{
    ddg_dd *dd = S_OF4(T)->dd;
    if (!o)
        return DDERR_INVALIDPARAMS;
    *o = &dd->dd1;
    IDirectDraw_AddRef(&dd->dd1);
    return DD_OK;
}

static HRESULT WINAPI s4_PageLock(IDirectDrawSurface4 *T, DWORD f) { return DD_OK; }
static HRESULT WINAPI s4_PageUnlock(IDirectDrawSurface4 *T, DWORD f) { return DD_OK; }
static HRESULT WINAPI s4_SetSurfaceDesc(IDirectDrawSurface4 *T, LPDDSURFACEDESC2 d, DWORD f)
{ DDG_UNIMPL("Surface::SetSurfaceDesc"); return DDERR_UNSUPPORTED; }
static HRESULT WINAPI s4_SetPrivateData(IDirectDrawSurface4 *T, REFGUID g, LPVOID p, DWORD n, DWORD f)
{ DDG_UNIMPL("Surface::SetPrivateData"); return DDERR_UNSUPPORTED; }
static HRESULT WINAPI s4_GetPrivateData(IDirectDrawSurface4 *T, REFGUID g, LPVOID p, LPDWORD n)
{ return DDERR_NOTFOUND; }
static HRESULT WINAPI s4_FreePrivateData(IDirectDrawSurface4 *T, REFGUID g) { return DDERR_NOTFOUND; }
static HRESULT WINAPI s4_GetUniquenessValue(IDirectDrawSurface4 *T, LPDWORD v)
{
    if (v)
        *v = S_OF4(T)->uniq;
    return DD_OK;
}
static HRESULT WINAPI s4_ChangeUniquenessValue(IDirectDrawSurface4 *T)
{
    S_OF4(T)->uniq++;
    return DD_OK;
}

static const IDirectDrawSurface4Vtbl s4_vtbl = {
    s4_QueryInterface, s4_AddRef, s4_Release, s4_AddAttachedSurface, s4_AddOverlayDirtyRect, s4_Blt,
    s4_BltBatch, s4_BltFast, s4_DeleteAttachedSurface, s4_EnumAttachedSurfaces, s4_EnumOverlayZOrders,
    s4_Flip, s4_GetAttachedSurface, s4_GetBltStatus, s4_GetCaps, s4_GetClipper, s4_GetColorKey,
    s4_GetDC, s4_GetFlipStatus, s4_GetOverlayPosition, s4_GetPalette, s4_GetPixelFormat,
    s4_GetSurfaceDesc, s4_Initialize, s4_IsLost, s4_Lock, s4_ReleaseDC, s4_Restore, s4_SetClipper,
    s4_SetColorKey, s4_SetOverlayPosition, s4_SetPalette, s4_Unlock, s4_UpdateOverlay,
    s4_UpdateOverlayDisplay, s4_UpdateOverlayZOrder, s4_GetDDInterface, s4_PageLock, s4_PageUnlock,
    s4_SetSurfaceDesc, s4_SetPrivateData, s4_GetPrivateData, s4_FreePrivateData,
    s4_GetUniquenessValue, s4_ChangeUniquenessValue,
};

/* ---- IDirectDrawSurface (v1), and v2/v3 built from it ---------------------------------------------
 * The v1..v3 methods take the same number of arguments as v4's; where only a
 * pointer's interface version differs, the v4 function serves (every one of
 * our interface pointers is resolved by ddg_surf_of_any). Where the structure
 * differs (DDSURFACEDESC, DDSCAPS) or an interface of the caller's version is
 * returned, the function is its own. */

static HRESULT WINAPI s1_GetAttachedSurface(IDirectDrawSurface *T, LPDDSCAPS c, LPDIRECTDRAWSURFACE *o)
{
    ddg_surf *s = S_OF1(T), *a;
    if (!c || !o)
        return DDERR_INVALIDPARAMS;
    a = attached(s, c->dwCaps);
    DDG_LOGN(32, "GetAttachedSurface v1 (caps %lx) on %s -> %s", (unsigned long)c->dwCaps,
             kind_name(s->kind), a ? kind_name(a->kind) : "NOT FOUND");
    if (!a) {
        *o = NULL;
        return DDERR_NOTFOUND;
    }
    InterlockedIncrement(&a->ref);
    *o = &a->s1;
    return DD_OK;
}

static HRESULT WINAPI s2_GetAttachedSurface(IDirectDrawSurface2 *T, LPDDSCAPS c, LPDIRECTDRAWSURFACE2 *o)
{
    ddg_surf *s = S_OF2(T), *a;
    if (!c || !o)
        return DDERR_INVALIDPARAMS;
    a = attached(s, c->dwCaps);
    if (!a) {
        *o = NULL;
        return DDERR_NOTFOUND;
    }
    InterlockedIncrement(&a->ref);
    *o = &a->s2;
    return DD_OK;
}

static HRESULT WINAPI s3_GetAttachedSurface(IDirectDrawSurface3 *T, LPDDSCAPS c, LPDIRECTDRAWSURFACE3 *o)
{
    ddg_surf *s = S_OF3(T), *a;
    if (!c || !o)
        return DDERR_INVALIDPARAMS;
    a = attached(s, c->dwCaps);
    if (!a) {
        *o = NULL;
        return DDERR_NOTFOUND;
    }
    InterlockedIncrement(&a->ref);
    *o = &a->s3;
    return DD_OK;
}

/* DDSURFACEDESC2 -> DDSURFACEDESC: the same fields up to the caps, then the
 * caps' first word (DDSCAPS2 is DDSCAPS plus three) */
static void desc2_to1(const DDSURFACEDESC2 *a, DDSURFACEDESC *b)
{
    b->dwSize = sizeof *b;
    b->dwFlags = a->dwFlags;
    b->dwHeight = a->dwHeight;
    b->dwWidth = a->dwWidth;
    b->lPitch = a->lPitch;
    b->dwBackBufferCount = a->dwBackBufferCount;
    b->dwMipMapCount = a->dwMipMapCount;
    b->dwAlphaBitDepth = a->dwAlphaBitDepth;
    b->dwReserved = a->dwReserved;
    b->lpSurface = a->lpSurface;
    b->ddckCKDestOverlay = a->ddckCKDestOverlay;
    b->ddckCKDestBlt = a->ddckCKDestBlt;
    b->ddckCKSrcOverlay = a->ddckCKSrcOverlay;
    b->ddckCKSrcBlt = a->ddckCKSrcBlt;
    b->ddpfPixelFormat = a->ddpfPixelFormat;
    b->ddsCaps.dwCaps = a->ddsCaps.dwCaps;
}

static HRESULT WINAPI s3_SetSurfaceDesc(IDirectDrawSurface3 *T, LPDDSURFACEDESC d, DWORD f)
{ DDG_UNIMPL("Surface3::SetSurfaceDesc"); return DDERR_UNSUPPORTED; }

/* every surface interface version routes into the object behind the pointer */
static HRESULT WINAPI sx_QueryInterface(IUnknown *T, REFIID r, void **o) { return surf_qi(ddg_surf_of_any(T), r, o); }
static ULONG WINAPI sx_AddRef(IUnknown *T) { return (ULONG)InterlockedIncrement(&ddg_surf_of_any(T)->ref); }
static ULONG WINAPI sx_Release(IUnknown *T) { return surf_release(ddg_surf_of_any(T)); }

/* the v4 functions, called through any version: `This` is re-pointed at s4 */
#define FWD(name, args, call) \
    static HRESULT WINAPI sx_##name args { return s4_##name call; }
#define S4(T) (&ddg_surf_of_any((IUnknown *)(T))->s4)
FWD(AddAttachedSurface, (void *T, void *a), (S4(T), (LPDIRECTDRAWSURFACE4)a))
FWD(AddOverlayDirtyRect, (void *T, LPRECT r), (S4(T), r))
FWD(Blt, (void *T, LPRECT a, void *s, LPRECT b, DWORD f, LPDDBLTFX fx), (S4(T), a, (LPDIRECTDRAWSURFACE4)s, b, f, fx))
FWD(BltBatch, (void *T, LPDDBLTBATCH b, DWORD n, DWORD f), (S4(T), b, n, f))
FWD(BltFast, (void *T, DWORD x, DWORD y, void *s, LPRECT r, DWORD t), (S4(T), x, y, (LPDIRECTDRAWSURFACE4)s, r, t))
FWD(DeleteAttachedSurface, (void *T, DWORD f, void *a), (S4(T), f, (LPDIRECTDRAWSURFACE4)a))
FWD(EnumOverlayZOrders, (void *T, DWORD f, LPVOID c, void *cb), (S4(T), f, c, (LPDDENUMSURFACESCALLBACK2)cb))
FWD(Flip, (void *T, void *t, DWORD f), (S4(T), (LPDIRECTDRAWSURFACE4)t, f))
FWD(GetBltStatus, (void *T, DWORD f), (S4(T), f))
FWD(GetClipper, (void *T, LPDIRECTDRAWCLIPPER *o), (S4(T), o))
FWD(GetColorKey, (void *T, DWORD f, LPDDCOLORKEY k), (S4(T), f, k))
FWD(GetDC, (void *T, HDC *o), (S4(T), o))
FWD(GetFlipStatus, (void *T, DWORD f), (S4(T), f))
FWD(GetOverlayPosition, (void *T, LPLONG x, LPLONG y), (S4(T), x, y))
FWD(GetPalette, (void *T, LPDIRECTDRAWPALETTE *o), (S4(T), o))
FWD(GetPixelFormat, (void *T, LPDDPIXELFORMAT p), (S4(T), p))
FWD(IsLost, (void *T), (S4(T)))
FWD(ReleaseDC, (void *T, HDC d), (S4(T), d))
FWD(Restore, (void *T), (S4(T)))
FWD(SetClipper, (void *T, LPDIRECTDRAWCLIPPER c), (S4(T), c))
FWD(SetColorKey, (void *T, DWORD f, LPDDCOLORKEY k), (S4(T), f, k))
FWD(SetOverlayPosition, (void *T, LONG x, LONG y), (S4(T), x, y))
FWD(SetPalette, (void *T, LPDIRECTDRAWPALETTE p), (S4(T), p))
FWD(UpdateOverlay, (void *T, LPRECT a, void *b, LPRECT c, DWORD f, LPDDOVERLAYFX fx),
    (S4(T), a, (LPDIRECTDRAWSURFACE4)b, c, f, fx))
FWD(UpdateOverlayDisplay, (void *T, DWORD f), (S4(T), f))
FWD(UpdateOverlayZOrder, (void *T, DWORD f, void *r), (S4(T), f, (LPDIRECTDRAWSURFACE4)r))
FWD(GetDDInterface, (void *T, LPVOID *o), (S4(T), o))
FWD(PageLock, (void *T, DWORD f), (S4(T), f))
FWD(PageUnlock, (void *T, DWORD f), (S4(T), f))

#define V(f) ((void *)(f))
/* the v1..v3 methods that take `This` as their own version's pointer must
 * resolve it through ddg_surf_of_any: s1_* do that via S_OF1 only for v1, so
 * v2/v3 tables use the sx_ forms everywhere except where noted */
static HRESULT WINAPI sx_GetCaps(void *T, LPDDSCAPS c)
{
    if (!c)
        return DDERR_INVALIDPARAMS;
    c->dwCaps = ddg_surf_of_any((IUnknown *)T)->sd.ddsCaps.dwCaps;
    return DD_OK;
}
static HRESULT WINAPI sx_GetSurfaceDesc(void *T, LPDDSURFACEDESC d)
{
    if (!d)
        return DDERR_INVALIDPARAMS;
    desc2_to1(&ddg_surf_of_any((IUnknown *)T)->sd, d);
    return DD_OK;
}
static HRESULT WINAPI sx_Lock(void *T, LPRECT r, LPDDSURFACEDESC d, DWORD f, HANDLE e)
{
    DDSURFACEDESC2 d2;
    HRESULT hr;
    if (!d)
        return DDERR_INVALIDPARAMS;
    memset(&d2, 0, sizeof d2);
    d2.dwSize = sizeof d2;
    hr = surf_lock(ddg_surf_of_any((IUnknown *)T), r, &d2, f);
    if (hr == DD_OK)
        desc2_to1(&d2, d);
    return hr;
}
static HRESULT WINAPI sx_Unlock(void *T, LPVOID p) { return surf_unlock(ddg_surf_of_any((IUnknown *)T)); }
static HRESULT WINAPI sx_EnumAttachedSurfaces(void *T, LPVOID ctx, LPDDENUMSURFACESCALLBACK cb)
{
    return cb ? enum_attached(ddg_surf_of_any((IUnknown *)T), ctx, NULL, cb) : DDERR_INVALIDPARAMS;
}
static HRESULT WINAPI sx_Initialize(void *T, LPDIRECTDRAW dd, LPDDSURFACEDESC d) { return DDERR_ALREADYINITIALIZED; }

#define COMMON_33X(getattached) \
    V(sx_QueryInterface), V(sx_AddRef), V(sx_Release), V(sx_AddAttachedSurface), \
    V(sx_AddOverlayDirtyRect), V(sx_Blt), V(sx_BltBatch), V(sx_BltFast), V(sx_DeleteAttachedSurface), \
    V(sx_EnumAttachedSurfaces), V(sx_EnumOverlayZOrders), V(sx_Flip), V(getattached), \
    V(sx_GetBltStatus), V(sx_GetCaps), V(sx_GetClipper), V(sx_GetColorKey), V(sx_GetDC), \
    V(sx_GetFlipStatus), V(sx_GetOverlayPosition), V(sx_GetPalette), V(sx_GetPixelFormat), \
    V(sx_GetSurfaceDesc), V(sx_Initialize), V(sx_IsLost), V(sx_Lock), V(sx_ReleaseDC), V(sx_Restore), \
    V(sx_SetClipper), V(sx_SetColorKey), V(sx_SetOverlayPosition), V(sx_SetPalette), V(sx_Unlock), \
    V(sx_UpdateOverlay), V(sx_UpdateOverlayDisplay), V(sx_UpdateOverlayZOrder)

static const void *s1_vtbl[36] = { COMMON_33X(s1_GetAttachedSurface) };
static const void *s2_vtbl[39] = { COMMON_33X(s2_GetAttachedSurface), V(sx_GetDDInterface),
                                   V(sx_PageLock), V(sx_PageUnlock) };
static const void *s3_vtbl[40] = { COMMON_33X(s3_GetAttachedSurface), V(sx_GetDDInterface),
                                   V(sx_PageLock), V(sx_PageUnlock), V(s3_SetSurfaceDesc) };

/* ---- IDirect3DTexture2 ------------------------------------------------------------------------------ */

static HRESULT WINAPI t2_QueryInterface(IDirect3DTexture2 *T, REFIID r, void **o) { return surf_qi(S_OFT(T), r, o); }
static ULONG WINAPI t2_AddRef(IDirect3DTexture2 *T) { return (ULONG)InterlockedIncrement(&S_OFT(T)->ref); }
static ULONG WINAPI t2_Release(IDirect3DTexture2 *T) { return surf_release(S_OFT(T)); }

static HRESULT WINAPI t2_GetHandle(IDirect3DTexture2 *T, struct IDirect3DDevice2 *dev, D3DTEXTUREHANDLE *h)
{
    if (!h)
        return DDERR_INVALIDPARAMS;
    *h = (D3DTEXTUREHANDLE)(DWORD_PTR)S_OFT(T);
    DDG_LOGN(8, "Texture2::GetHandle -> %lx", (unsigned long)*h);
    return D3D_OK;
}

static HRESULT WINAPI t2_PaletteChanged(IDirect3DTexture2 *T, DWORD a, DWORD b) { return D3D_OK; }

static HRESULT WINAPI t2_Load(IDirect3DTexture2 *T, IDirect3DTexture2 *src)
{
    ddg_surf *d = S_OFT(T), *s = ddg_surf_of_tex2(src), *dm, *sm;
    if (!s)
        return DDERR_INVALIDPARAMS;
    for (dm = d, sm = s; dm && sm; dm = dm->mip, sm = sm->mip) {
        DWORD row, y;
        if (dm->sd.dwWidth != sm->sd.dwWidth || dm->sd.dwHeight != sm->sd.dwHeight ||
            bytespp(dm) != bytespp(sm) || !dm->mem || !sm->mem)
            break;
        row = dm->sd.dwWidth * (DWORD)bytespp(dm);
        for (y = 0; y < dm->sd.dwHeight; y++)
            memcpy(dm->mem + y * dm->pitch, sm->mem + y * sm->pitch, row);
    }
    if (s->ck_flags & DDCKEY_SRCBLT) {
        d->ck_src = s->ck_src;
        d->ck_flags |= DDCKEY_SRCBLT;
    }
    tex_changed(d);
    DDG_LOGN(16, "Texture2::Load %lux%lu", (unsigned long)d->sd.dwWidth, (unsigned long)d->sd.dwHeight);
    return D3D_OK;
}

static const IDirect3DTexture2Vtbl t2_vtbl = {
    t2_QueryInterface, t2_AddRef, t2_Release, t2_GetHandle, t2_PaletteChanged, t2_Load,
};

/* ---- IDirectDrawGammaControl (the primary's) ------------------------------------------------ */

#define G_OF(p) DDG_OBJ(p, ddg_surf, gam)
static DDGAMMARAMP g_ramp_kept;
static HRESULT WINAPI gam_QueryInterface(IDirectDrawGammaControl *T, REFIID r, void **o) { return surf_qi(G_OF(T), r, o); }
static ULONG WINAPI gam_AddRef(IDirectDrawGammaControl *T) { return (ULONG)InterlockedIncrement(&G_OF(T)->ref); }
static ULONG WINAPI gam_Release(IDirectDrawGammaControl *T) { return surf_release(G_OF(T)); }
static HRESULT WINAPI gam_GetGammaRamp(IDirectDrawGammaControl *T, DWORD f, LPDDGAMMARAMP r)
{
    int i;
    if (!r)
        return DDERR_INVALIDPARAMS;
    if (!g_ramp_kept.red[255])
        for (i = 0; i < 256; i++)
            g_ramp_kept.red[i] = g_ramp_kept.green[i] = g_ramp_kept.blue[i] = (WORD)(i * 0x101);
    *r = g_ramp_kept;
    return DD_OK;
}
static HRESULT WINAPI gam_SetGammaRamp(IDirectDrawGammaControl *T, DWORD f, LPDDGAMMARAMP r)
{
    if (!r)
        return DDERR_INVALIDPARAMS;
    g_ramp_kept = *r;
    ddg_glide_gamma(r);
    DDG_LOGN(16, "SetGammaRamp(flags %lx): red %u..%u", (unsigned long)f, (unsigned)r->red[0],
             (unsigned)r->red[255]);
    return DD_OK;
}
static const IDirectDrawGammaControlVtbl gam_vtbl = {
    gam_QueryInterface, gam_AddRef, gam_Release, gam_GetGammaRamp, gam_SetGammaRamp,
};

/* ---- palette ------------------------------------------------------------------------------------- */

#define P_OF(p) DDG_OBJ(p, ddg_pal, pal)
static HRESULT WINAPI p_QueryInterface(IDirectDrawPalette *T, REFIID r, void **o)
{
    if (IsEqualGUID(r, &IID_IUnknown) || IsEqualGUID(r, &IID_IDirectDrawPalette)) {
        *o = T;
        InterlockedIncrement(&P_OF(T)->ref);
        return S_OK;
    }
    *o = NULL;
    return E_NOINTERFACE;
}
static ULONG WINAPI p_AddRef(IDirectDrawPalette *T) { return (ULONG)InterlockedIncrement(&P_OF(T)->ref); }
static ULONG WINAPI p_Release(IDirectDrawPalette *T)
{
    LONG r = InterlockedDecrement(&P_OF(T)->ref);
    if (r == 0)
        HeapFree(GetProcessHeap(), 0, P_OF(T));
    return (ULONG)(r < 0 ? 0 : r);
}
static HRESULT WINAPI p_GetCaps(IDirectDrawPalette *T, LPDWORD c) { if (c) *c = P_OF(T)->caps; return DD_OK; }
static HRESULT WINAPI p_GetEntries(IDirectDrawPalette *T, DWORD f, DWORD base, DWORD n, LPPALETTEENTRY e)
{
    if (!e || base + n > 256)
        return DDERR_INVALIDPARAMS;
    memcpy(e, P_OF(T)->e + base, n * sizeof *e);
    return DD_OK;
}
static HRESULT WINAPI p_Initialize(IDirectDrawPalette *T, LPDIRECTDRAW dd, DWORD f, LPPALETTEENTRY e)
{ return DDERR_ALREADYINITIALIZED; }
static HRESULT WINAPI p_SetEntries(IDirectDrawPalette *T, DWORD f, DWORD base, DWORD n, LPPALETTEENTRY e)
{
    if (!e || base + n > 256)
        return DDERR_INVALIDPARAMS;
    memcpy(P_OF(T)->e + base, e, n * sizeof *e);
    return DD_OK;
}
static const IDirectDrawPaletteVtbl p_vtbl = {
    p_QueryInterface, p_AddRef, p_Release, p_GetCaps, p_GetEntries, p_Initialize, p_SetEntries,
};

HRESULT ddg_pal_create(DWORD caps, const PALETTEENTRY *e, IDirectDrawPalette **out)
{
    ddg_pal *p = (ddg_pal *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof *p);
    if (!p)
        return DDERR_OUTOFMEMORY;
    p->pal.lpVtbl = (IDirectDrawPaletteVtbl *)&p_vtbl;
    p->ref = 1;
    p->caps = caps;
    if (e)
        memcpy(p->e, e, ((caps & DDPCAPS_8BIT) ? 256 : (caps & DDPCAPS_4BIT) ? 16 : 256) * sizeof *e);
    *out = &p->pal;
    return DD_OK;
}

/* ---- clipper ------------------------------------------------------------------------------------- */

#define C_OF(p) DDG_OBJ(p, ddg_clip, clip)
static HRESULT WINAPI c_QueryInterface(IDirectDrawClipper *T, REFIID r, void **o)
{
    if (IsEqualGUID(r, &IID_IUnknown) || IsEqualGUID(r, &IID_IDirectDrawClipper)) {
        *o = T;
        InterlockedIncrement(&C_OF(T)->ref);
        return S_OK;
    }
    *o = NULL;
    return E_NOINTERFACE;
}
static ULONG WINAPI c_AddRef(IDirectDrawClipper *T) { return (ULONG)InterlockedIncrement(&C_OF(T)->ref); }
static ULONG WINAPI c_Release(IDirectDrawClipper *T)
{
    LONG r = InterlockedDecrement(&C_OF(T)->ref);
    if (r == 0)
        HeapFree(GetProcessHeap(), 0, C_OF(T));
    return (ULONG)(r < 0 ? 0 : r);
}
static HRESULT WINAPI c_GetClipList(IDirectDrawClipper *T, LPRECT r, LPRGNDATA d, LPDWORD n)
{ return DDERR_NOCLIPLIST; }
static HRESULT WINAPI c_GetHWnd(IDirectDrawClipper *T, HWND *h) { if (h) *h = C_OF(T)->hwnd; return DD_OK; }
static HRESULT WINAPI c_Initialize(IDirectDrawClipper *T, LPDIRECTDRAW dd, DWORD f) { return DDERR_ALREADYINITIALIZED; }
static HRESULT WINAPI c_IsClipListChanged(IDirectDrawClipper *T, WINBOOL *b) { if (b) *b = FALSE; return DD_OK; }
static HRESULT WINAPI c_SetClipList(IDirectDrawClipper *T, LPRGNDATA d, DWORD f) { return DD_OK; }
static HRESULT WINAPI c_SetHWnd(IDirectDrawClipper *T, DWORD f, HWND h) { C_OF(T)->hwnd = h; return DD_OK; }
static const IDirectDrawClipperVtbl c_vtbl = {
    c_QueryInterface, c_AddRef, c_Release, c_GetClipList, c_GetHWnd, c_Initialize,
    c_IsClipListChanged, c_SetClipList, c_SetHWnd,
};

HRESULT ddg_clip_create(IDirectDrawClipper **out)
{
    ddg_clip *c = (ddg_clip *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof *c);
    if (!c)
        return DDERR_OUTOFMEMORY;
    c->clip.lpVtbl = (IDirectDrawClipperVtbl *)&c_vtbl;
    c->ref = 1;
    *out = &c->clip;
    return DD_OK;
}
