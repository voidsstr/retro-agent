/*
 * ddg_dd.c - the DirectDraw object: IDirectDraw, IDirectDraw2, IDirectDraw4
 * and IDirect3D3, one object, one reference count.
 *
 * The display mode: SetDisplayMode in exclusive fullscreen opens (or reopens)
 * the Glide session at that resolution - Glide switches the screen itself,
 * through the real DirectDraw (ddg_main.c routing). RestoreDisplayMode and the
 * last Release close it. Only 16 bpp is rendered (the Dark Engine's depth).
 */
#include "ddg.h"
#include <string.h>

#define DD_OF1(p) DDG_OBJ(p, ddg_dd, dd1)
#define DD_OF2(p) DDG_OBJ(p, ddg_dd, dd2)
#define DD_OF4(p) DDG_OBJ(p, ddg_dd, dd4)
#define DD_OF3D(p) DDG_OBJ(p, ddg_dd, d3d3)

static const IDirectDrawVtbl dd1_vtbl;
static const IDirectDraw2Vtbl dd2_vtbl;
static const IDirectDraw4Vtbl dd4_vtbl;
static const IDirect3D3Vtbl d3d3_vtbl;

static const char *guid_name(REFIID r)
{
    if (IsEqualGUID(r, &IID_IUnknown)) return "IUnknown";
    if (IsEqualGUID(r, &IID_IDirectDraw)) return "IDirectDraw";
    if (IsEqualGUID(r, &IID_IDirectDraw2)) return "IDirectDraw2";
    if (IsEqualGUID(r, &IID_IDirectDraw4)) return "IDirectDraw4";
    if (IsEqualGUID(r, &IID_IDirectDraw7)) return "IDirectDraw7";
    if (IsEqualGUID(r, &IID_IDirect3D)) return "IDirect3D";
    if (IsEqualGUID(r, &IID_IDirect3D2)) return "IDirect3D2";
    if (IsEqualGUID(r, &IID_IDirect3D3)) return "IDirect3D3";
    if (IsEqualGUID(r, &IID_IDirect3D7)) return "IDirect3D7";
    return "?";
}

/* live translator objects: a non-exclusive one going away must not end the
 * Glide session another (the game's exclusive one) is still drawing in */
static LONG g_dd_live;

HRESULT ddg_dd_create(void **out, REFIID want)
{
    ddg_dd *dd = (ddg_dd *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof *dd);
    if (!dd)
        return DDERR_OUTOFMEMORY;
    dd->dd1.lpVtbl = (IDirectDrawVtbl *)&dd1_vtbl;
    dd->dd2.lpVtbl = (IDirectDraw2Vtbl *)&dd2_vtbl;
    dd->dd4.lpVtbl = (IDirectDraw4Vtbl *)&dd4_vtbl;
    dd->d3d3.lpVtbl = (IDirect3D3Vtbl *)&d3d3_vtbl;
    dd->ref = 1;
    InterlockedIncrement(&g_dd_live);
    *out = &dd->dd1;
    (void)want;
    return DD_OK;
}

/* ---- IUnknown, shared ------------------------------------------------------------------------- */

static HRESULT dd_qi(ddg_dd *dd, REFIID r, void **o)
{
    void *p = NULL;
    if (!o)
        return E_POINTER;
    if (IsEqualGUID(r, &IID_IUnknown) || IsEqualGUID(r, &IID_IDirectDraw))
        p = &dd->dd1;
    else if (IsEqualGUID(r, &IID_IDirectDraw2))
        p = &dd->dd2;
    else if (IsEqualGUID(r, &IID_IDirectDraw4))
        p = &dd->dd4;
    else if (IsEqualGUID(r, &IID_IDirect3D3))
        p = &dd->d3d3;
    DDG_LOGN(64, "DD QueryInterface(%s) -> %s", guid_name(r), p ? "ok" : "E_NOINTERFACE");
    *o = p;
    if (!p)
        return E_NOINTERFACE;
    InterlockedIncrement(&dd->ref);
    return S_OK;
}

static ULONG dd_addref(ddg_dd *dd)
{
    return (ULONG)InterlockedIncrement(&dd->ref);
}

static ULONG dd_release(ddg_dd *dd)
{
    LONG r = InterlockedDecrement(&dd->ref);
    if (r == 0) {
        LONG left = InterlockedDecrement(&g_dd_live);
        if ((dd->coop & DDSCL_EXCLUSIVE) || left <= 0) {
            ddg_log("DirectDraw object released: the Glide session ends");
            ddg_glide_close("DirectDraw released");
        } else {
            ddg_log("DirectDraw object released (cooperative level %lx): the Glide session stays, %ld left",
                    (unsigned long)dd->coop, (long)left);
        }
        HeapFree(GetProcessHeap(), 0, dd);
    }
    return (ULONG)(r < 0 ? 0 : r);
}

/* ---- the mode ------------------------------------------------------------------------------------ */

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

static void mode_desc(DDSURFACEDESC2 *d, DWORD w, DWORD h, DWORD bpp, DWORD hz)
{
    memset(d, 0, sizeof *d);
    d->dwSize = sizeof *d;
    d->dwFlags = DDSD_WIDTH | DDSD_HEIGHT | DDSD_PITCH | DDSD_PIXELFORMAT | DDSD_REFRESHRATE;
    d->dwWidth = w;
    d->dwHeight = h;
    d->lPitch = (LONG)(w * (bpp / 8));
    d->dwRefreshRate = hz;
    if (bpp == 16) {
        pf565(&d->ddpfPixelFormat);
    } else {
        d->ddpfPixelFormat.dwSize = sizeof d->ddpfPixelFormat;
        d->ddpfPixelFormat.dwFlags = DDPF_RGB;
        d->ddpfPixelFormat.dwRGBBitCount = bpp;
        if (bpp == 32) {
            d->ddpfPixelFormat.dwRBitMask = 0xff0000;
            d->ddpfPixelFormat.dwGBitMask = 0x00ff00;
            d->ddpfPixelFormat.dwBBitMask = 0x0000ff;
        }
    }
}

static int glide_res(DWORD w, DWORD h)
{
    return (w == 640 && h == 480) || (w == 800 && h == 600) || (w == 1024 && h == 768) ||
           (w == 1152 && h == 864) || (w == 1280 && h == 960) || (w == 1280 && h == 1024) ||
           (w == 1600 && h == 1200) || (w == 512 && h == 384) || (w == 400 && h == 300) ||
           (w == 320 && h == 240);
}

static HRESULT dd_enum_modes(ddg_dd *dd, DWORD flags, const DDSURFACEDESC2 *filt, void *ctx,
                             LPDDENUMMODESCALLBACK2 cb2, LPDDENUMMODESCALLBACK cb1)
{
    /* the driver's own list (EDID-filtered by vcr-kmd), 16 bpp, Glide resolutions
     * only, one entry per resolution at its highest rate (or every rate if asked) */
    DEVMODEA dm;
    DWORD i, n = 0, j;
    struct { DWORD w, h, hz; } seen[64];
    int nseen = 0;
    memset(&dm, 0, sizeof dm);
    dm.dmSize = sizeof dm;
    for (i = 0; EnumDisplaySettingsA(NULL, i, &dm); i++) {
        if (dm.dmBitsPerPel != 16 || !glide_res(dm.dmPelsWidth, dm.dmPelsHeight))
            continue;
        if (filt && (filt->dwFlags & DDSD_WIDTH) && filt->dwWidth != dm.dmPelsWidth)
            continue;
        if (filt && (filt->dwFlags & DDSD_HEIGHT) && filt->dwHeight != dm.dmPelsHeight)
            continue;
        for (j = 0; j < (DWORD)nseen; j++)
            if (seen[j].w == dm.dmPelsWidth && seen[j].h == dm.dmPelsHeight)
                break;
        if (j < (DWORD)nseen) {
            if (flags & DDEDM_REFRESHRATES)
                ;                       /* each rate is its own entry: fall through */
            else {
                if (dm.dmDisplayFrequency > seen[j].hz)
                    seen[j].hz = dm.dmDisplayFrequency;
                continue;
            }
        } else if (nseen < 64) {
            seen[nseen].w = dm.dmPelsWidth;
            seen[nseen].h = dm.dmPelsHeight;
            seen[nseen].hz = dm.dmDisplayFrequency;
            nseen++;
            if (!(flags & DDEDM_REFRESHRATES))
                continue;
        }
        {
            DDSURFACEDESC2 d;
            mode_desc(&d, dm.dmPelsWidth, dm.dmPelsHeight, 16, dm.dmDisplayFrequency);
            n++;
            if (cb2 && cb2(&d, ctx) == DDENUMRET_CANCEL)
                return DD_OK;
            if (cb1) {
                DDSURFACEDESC d1;
                memcpy(&d1, &d, sizeof d1);
                d1.dwSize = sizeof d1;
                d1.ddsCaps.dwCaps = d.ddsCaps.dwCaps;
                if (cb1(&d1, ctx) == DDENUMRET_CANCEL)
                    return DD_OK;
            }
        }
    }
    if (!(flags & DDEDM_REFRESHRATES))
        for (j = 0; j < (DWORD)nseen; j++) {
            DDSURFACEDESC2 d;
            mode_desc(&d, seen[j].w, seen[j].h, 16, 0);
            n++;
            if (cb2 && cb2(&d, ctx) == DDENUMRET_CANCEL)
                break;
            if (cb1) {
                DDSURFACEDESC d1;
                memcpy(&d1, &d, sizeof d1);
                d1.dwSize = sizeof d1;
                if (cb1(&d1, ctx) == DDENUMRET_CANCEL)
                    break;
            }
        }
    DDG_LOGN(8, "EnumDisplayModes(flags %lx): %lu modes at 16 bpp", (unsigned long)flags,
             (unsigned long)n);
    (void)dd;
    return DD_OK;
}

static HRESULT dd_set_mode(ddg_dd *dd, DWORD w, DWORD h, DWORD bpp, DWORD hz, DWORD flags)
{
    ddg_log("SetDisplayMode(%lux%lux%lu @%lu, flags %lx), cooperative level %lx",
            (unsigned long)w, (unsigned long)h, (unsigned long)bpp, (unsigned long)hz,
            (unsigned long)flags, (unsigned long)dd->coop);
    if (bpp != 16) {
        ddg_log("  only 16 bpp is translated - refused");
        return DDERR_INVALIDMODE;
    }
    if (!glide_res(w, h))
        return DDERR_INVALIDMODE;
    dd->w = w;
    dd->h = h;
    dd->bpp = bpp;
    dd->hz = hz;
    if (!(dd->coop & DDSCL_EXCLUSIVE)) {
        ddg_log("  not exclusive: the mode is remembered, Glide opens with the primary");
        return DD_OK;
    }
    if (!ddg_glide_open(dd->hwnd, w, h))
        return DDERR_GENERIC;
    dd->lost++;
    return DD_OK;
}

static HRESULT dd_get_mode(ddg_dd *dd, DDSURFACEDESC2 *d)
{
    if (!d)
        return DDERR_INVALIDPARAMS;
    if (GL.open) {
        mode_desc(d, GL.gw, GL.gh, 16, GL.hz);
    } else {
        DEVMODEA dm;
        memset(&dm, 0, sizeof dm);
        dm.dmSize = sizeof dm;
        EnumDisplaySettingsA(NULL, ENUM_CURRENT_SETTINGS, &dm);
        mode_desc(d, dm.dmPelsWidth, dm.dmPelsHeight, dm.dmBitsPerPel, dm.dmDisplayFrequency);
    }
    (void)dd;
    return DD_OK;
}

static void fill_caps(DDCAPS *c)
{
    DWORD size = c->dwSize ? c->dwSize : sizeof(DDCAPS);
    DWORD pool = ddg_vidmem_total();
    if (size > sizeof(DDCAPS))
        size = sizeof(DDCAPS);
    memset(c, 0, size);
    c->dwSize = size;
    c->dwCaps = DDCAPS_3D | DDCAPS_BLT | DDCAPS_BLTCOLORFILL | DDCAPS_BLTDEPTHFILL |
                DDCAPS_COLORKEY | DDCAPS_GDI | DDCAPS_CANBLTSYSMEM | DDCAPS_BLTSTRETCH;
    c->dwCaps2 = DDCAPS2_WIDESURFACES;
    c->dwCKeyCaps = DDCKEYCAPS_SRCBLT;
    c->dwVidMemTotal = pool;
    c->dwVidMemFree = pool > ddg_vidmem_used ? pool - ddg_vidmem_used : 0;
    c->ddsCaps.dwCaps = DDSCAPS_3DDEVICE | DDSCAPS_BACKBUFFER | DDSCAPS_COMPLEX | DDSCAPS_FLIP |
                        DDSCAPS_FRONTBUFFER | DDSCAPS_PRIMARYSURFACE | DDSCAPS_TEXTURE |
                        DDSCAPS_VIDEOMEMORY | DDSCAPS_ZBUFFER | DDSCAPS_MIPMAP |
                        DDSCAPS_OFFSCREENPLAIN | DDSCAPS_SYSTEMMEMORY;
}

/* ---- IDirectDraw4 ------------------------------------------------------------------------------ */

static HRESULT WINAPI dd4_QueryInterface(IDirectDraw4 *T, REFIID r, void **o) { return dd_qi(DD_OF4(T), r, o); }
static ULONG WINAPI dd4_AddRef(IDirectDraw4 *T) { return dd_addref(DD_OF4(T)); }
static ULONG WINAPI dd4_Release(IDirectDraw4 *T) { return dd_release(DD_OF4(T)); }
static HRESULT WINAPI dd4_Compact(IDirectDraw4 *T) { return DD_OK; }

static HRESULT WINAPI dd4_CreateClipper(IDirectDraw4 *T, DWORD f, LPDIRECTDRAWCLIPPER *o, IUnknown *u)
{
    return o ? ddg_clip_create(o) : DDERR_INVALIDPARAMS;
}

static HRESULT WINAPI dd4_CreatePalette(IDirectDraw4 *T, DWORD f, LPPALETTEENTRY e, LPDIRECTDRAWPALETTE *o,
                                        IUnknown *u)
{
    DDG_LOGN(16, "CreatePalette(flags %lx)", (unsigned long)f);
    return o ? ddg_pal_create(f, e, o) : DDERR_INVALIDPARAMS;
}

static HRESULT WINAPI dd4_CreateSurface(IDirectDraw4 *T, LPDDSURFACEDESC2 d, LPDIRECTDRAWSURFACE4 *o,
                                        IUnknown *u)
{
    ddg_surf *s;
    HRESULT hr;
    if (!d || !o)
        return DDERR_INVALIDPARAMS;
    hr = ddg_surf_create(DD_OF4(T), d, &s);
    *o = hr == DD_OK ? ddg_s4(s) : NULL;
    return hr;
}

static HRESULT WINAPI dd4_DuplicateSurface(IDirectDraw4 *T, LPDIRECTDRAWSURFACE4 s, LPDIRECTDRAWSURFACE4 *o)
{
    DDG_UNIMPL("DD4::DuplicateSurface");
    return DDERR_UNSUPPORTED;
}

static HRESULT WINAPI dd4_EnumDisplayModes(IDirectDraw4 *T, DWORD f, LPDDSURFACEDESC2 d, LPVOID ctx,
                                           LPDDENUMMODESCALLBACK2 cb)
{
    return dd_enum_modes(DD_OF4(T), f, d, ctx, cb, NULL);
}

static HRESULT WINAPI dd4_EnumSurfaces(IDirectDraw4 *T, DWORD f, LPDDSURFACEDESC2 d, LPVOID ctx,
                                       LPDDENUMSURFACESCALLBACK2 cb)
{
    DDG_UNIMPL("DD4::EnumSurfaces");
    return DD_OK;
}

static HRESULT WINAPI dd4_FlipToGDISurface(IDirectDraw4 *T)
{
    /* the screen stays Glide's while the session is open; a movie drawn with
     * GDI is not shown until the session closes (logged to see when SS2 asks) */
    DDG_LOGN(32, "FlipToGDISurface (Glide %s)", GL.open ? "open: no change" : "closed");
    return DD_OK;
}

static HRESULT WINAPI dd4_GetCaps(IDirectDraw4 *T, LPDDCAPS hal, LPDDCAPS hel)
{
    if (hal)
        fill_caps(hal);
    if (hel) {
        fill_caps(hel);
        hel->dwVidMemTotal = hel->dwVidMemFree = 0;
    }
    DDG_LOGN(8, "GetCaps(hal %p, hel %p)", (void *)hal, (void *)hel);
    return DD_OK;
}

static HRESULT WINAPI dd4_GetDisplayMode(IDirectDraw4 *T, LPDDSURFACEDESC2 d)
{
    return dd_get_mode(DD_OF4(T), d);
}

static HRESULT WINAPI dd4_GetFourCCCodes(IDirectDraw4 *T, LPDWORD n, LPDWORD codes)
{
    if (n)
        *n = 0;
    return DD_OK;
}

static HRESULT WINAPI dd4_GetGDISurface(IDirectDraw4 *T, LPDIRECTDRAWSURFACE4 *o)
{
    ddg_dd *dd = DD_OF4(T);
    if (!o)
        return DDERR_INVALIDPARAMS;
    if (!dd->primary) {
        *o = NULL;
        return DDERR_NOTFOUND;
    }
    *o = ddg_s4(dd->primary);
    IDirectDrawSurface4_AddRef(*o);
    return DD_OK;
}

static HRESULT WINAPI dd4_GetMonitorFrequency(IDirectDraw4 *T, LPDWORD hz)
{
    if (hz)
        *hz = GL.open ? GL.hz : 60;
    return DD_OK;
}

static HRESULT WINAPI dd4_GetScanLine(IDirectDraw4 *T, LPDWORD l)
{
    if (l)
        *l = 0;
    return DDERR_VERTICALBLANKINPROGRESS;
}

static HRESULT WINAPI dd4_GetVerticalBlankStatus(IDirectDraw4 *T, WINBOOL *vb)
{
    if (vb)
        *vb = TRUE;
    return DD_OK;
}

static HRESULT WINAPI dd4_Initialize(IDirectDraw4 *T, GUID *g) { return DDERR_ALREADYINITIALIZED; }

static HRESULT WINAPI dd4_RestoreDisplayMode(IDirectDraw4 *T)
{
    ddg_log("RestoreDisplayMode");
    ddg_glide_close("RestoreDisplayMode");
    return DD_OK;
}

static HRESULT WINAPI dd4_SetCooperativeLevel(IDirectDraw4 *T, HWND hwnd, DWORD f)
{
    ddg_dd *dd = DD_OF4(T);
    ddg_log("SetCooperativeLevel(hwnd %p, flags %lx)", (void *)hwnd, (unsigned long)f);
    dd->hwnd = hwnd;
    dd->coop = f;
    return DD_OK;
}

static HRESULT WINAPI dd4_SetDisplayMode(IDirectDraw4 *T, DWORD w, DWORD h, DWORD bpp, DWORD hz, DWORD f)
{
    return dd_set_mode(DD_OF4(T), w, h, bpp, hz, f);
}

static HRESULT WINAPI dd4_WaitForVerticalBlank(IDirectDraw4 *T, DWORD f, HANDLE ev)
{
    DDG_LOGN(8, "WaitForVerticalBlank(flags %lx): returns at once", (unsigned long)f);
    return DD_OK;
}

static HRESULT WINAPI dd4_GetAvailableVidMem(IDirectDraw4 *T, LPDDSCAPS2 c, LPDWORD total, LPDWORD free_)
{
    DWORD pool = ddg_vidmem_total(), fr = pool > ddg_vidmem_used ? pool - ddg_vidmem_used : 0;
    if (total)
        *total = pool;
    if (free_)
        *free_ = fr;
    DDG_LOGN(32, "GetAvailableVidMem(caps %lx): %lu of %lu bytes free", c ? (unsigned long)c->dwCaps : 0ul,
             (unsigned long)fr, (unsigned long)pool);
    return DD_OK;
}

static HRESULT WINAPI dd4_GetSurfaceFromDC(IDirectDraw4 *T, HDC dc, LPDIRECTDRAWSURFACE4 *o)
{
    DDG_UNIMPL("DD4::GetSurfaceFromDC");
    return DDERR_NOTFOUND;
}

static HRESULT WINAPI dd4_RestoreAllSurfaces(IDirectDraw4 *T) { return DD_OK; }
static HRESULT WINAPI dd4_TestCooperativeLevel(IDirectDraw4 *T) { return DD_OK; }

static HRESULT WINAPI dd4_GetDeviceIdentifier(IDirectDraw4 *T, LPDDDEVICEIDENTIFIER d, DWORD f)
{
    if (!d)
        return DDERR_INVALIDPARAMS;
    memset(d, 0, sizeof *d);
    lstrcpyA(d->szDriver, "ddglide");
    lstrcpyA(d->szDescription, "3dfx Voodoo5 6000 (ddglide over Glide 3)");
    d->dwVendorId = 0x121a;
    d->dwDeviceId = 0x0009;
    return DD_OK;
}

static const IDirectDraw4Vtbl dd4_vtbl = {
    dd4_QueryInterface, dd4_AddRef, dd4_Release, dd4_Compact, dd4_CreateClipper, dd4_CreatePalette,
    dd4_CreateSurface, dd4_DuplicateSurface, dd4_EnumDisplayModes, dd4_EnumSurfaces,
    dd4_FlipToGDISurface, dd4_GetCaps, dd4_GetDisplayMode, dd4_GetFourCCCodes, dd4_GetGDISurface,
    dd4_GetMonitorFrequency, dd4_GetScanLine, dd4_GetVerticalBlankStatus, dd4_Initialize,
    dd4_RestoreDisplayMode, dd4_SetCooperativeLevel, dd4_SetDisplayMode, dd4_WaitForVerticalBlank,
    dd4_GetAvailableVidMem, dd4_GetSurfaceFromDC, dd4_RestoreAllSurfaces, dd4_TestCooperativeLevel,
    dd4_GetDeviceIdentifier,
};

/* ---- IDirectDraw and IDirectDraw2: through the IDirectDraw4 code ---------------------------------- */

static void desc1_to2(const DDSURFACEDESC *a, DDSURFACEDESC2 *b)
{
    memset(b, 0, sizeof *b);
    memcpy(b, a, a->dwSize < sizeof *a ? a->dwSize : sizeof *a);
    b->dwSize = sizeof *b;
    b->ddsCaps.dwCaps = a->ddsCaps.dwCaps;
}

#define D4(T) (&DD_OF1(T)->dd4)
#define D4b(T) (&DD_OF2(T)->dd4)

static HRESULT WINAPI dd1_QueryInterface(IDirectDraw *T, REFIID r, void **o) { return dd_qi(DD_OF1(T), r, o); }
static ULONG WINAPI dd1_AddRef(IDirectDraw *T) { return dd_addref(DD_OF1(T)); }
static ULONG WINAPI dd1_Release(IDirectDraw *T) { return dd_release(DD_OF1(T)); }
static HRESULT WINAPI dd1_Compact(IDirectDraw *T) { return DD_OK; }
static HRESULT WINAPI dd1_CreateClipper(IDirectDraw *T, DWORD f, LPDIRECTDRAWCLIPPER *o, IUnknown *u)
{ return dd4_CreateClipper(D4(T), f, o, u); }
static HRESULT WINAPI dd1_CreatePalette(IDirectDraw *T, DWORD f, LPPALETTEENTRY e, LPDIRECTDRAWPALETTE *o, IUnknown *u)
{ return dd4_CreatePalette(D4(T), f, e, o, u); }

static HRESULT create1(ddg_dd *dd, LPDDSURFACEDESC d, LPDIRECTDRAWSURFACE *o)
{
    DDSURFACEDESC2 d2;
    ddg_surf *s;
    HRESULT hr;
    if (!d || !o)
        return DDERR_INVALIDPARAMS;
    desc1_to2(d, &d2);
    hr = ddg_surf_create(dd, &d2, &s);
    *o = hr == DD_OK ? (LPDIRECTDRAWSURFACE)&s->s1 : NULL;
    return hr;
}

static HRESULT WINAPI dd1_CreateSurface(IDirectDraw *T, LPDDSURFACEDESC d, LPDIRECTDRAWSURFACE *o, IUnknown *u)
{ return create1(DD_OF1(T), d, o); }
static HRESULT WINAPI dd1_DuplicateSurface(IDirectDraw *T, LPDIRECTDRAWSURFACE s, LPDIRECTDRAWSURFACE *o)
{ DDG_UNIMPL("DD1::DuplicateSurface"); return DDERR_UNSUPPORTED; }
static HRESULT WINAPI dd1_EnumDisplayModes(IDirectDraw *T, DWORD f, LPDDSURFACEDESC d, LPVOID ctx, LPDDENUMMODESCALLBACK cb)
{
    DDSURFACEDESC2 d2, *pd = NULL;
    if (d) { desc1_to2(d, &d2); pd = &d2; }
    return dd_enum_modes(DD_OF1(T), f, pd, ctx, NULL, cb);
}
static HRESULT WINAPI dd1_EnumSurfaces(IDirectDraw *T, DWORD f, LPDDSURFACEDESC d, LPVOID ctx, LPDDENUMSURFACESCALLBACK cb)
{ DDG_UNIMPL("DD1::EnumSurfaces"); return DD_OK; }
static HRESULT WINAPI dd1_FlipToGDISurface(IDirectDraw *T) { return dd4_FlipToGDISurface(D4(T)); }
static HRESULT WINAPI dd1_GetCaps(IDirectDraw *T, LPDDCAPS a, LPDDCAPS b) { return dd4_GetCaps(D4(T), a, b); }
static HRESULT WINAPI dd1_GetDisplayMode(IDirectDraw *T, LPDDSURFACEDESC d)
{
    DDSURFACEDESC2 d2;
    HRESULT hr;
    if (!d)
        return DDERR_INVALIDPARAMS;
    hr = dd_get_mode(DD_OF1(T), &d2);
    memcpy(d, &d2, sizeof *d);
    d->dwSize = sizeof *d;
    return hr;
}
static HRESULT WINAPI dd1_GetFourCCCodes(IDirectDraw *T, LPDWORD n, LPDWORD c) { return dd4_GetFourCCCodes(D4(T), n, c); }
static HRESULT WINAPI dd1_GetGDISurface(IDirectDraw *T, LPDIRECTDRAWSURFACE *o)
{
    ddg_dd *dd = DD_OF1(T);
    if (!o)
        return DDERR_INVALIDPARAMS;
    if (!dd->primary) { *o = NULL; return DDERR_NOTFOUND; }
    *o = (LPDIRECTDRAWSURFACE)&dd->primary->s1;
    IDirectDrawSurface_AddRef(*o);
    return DD_OK;
}
static HRESULT WINAPI dd1_GetMonitorFrequency(IDirectDraw *T, LPDWORD hz) { return dd4_GetMonitorFrequency(D4(T), hz); }
static HRESULT WINAPI dd1_GetScanLine(IDirectDraw *T, LPDWORD l) { return dd4_GetScanLine(D4(T), l); }
static HRESULT WINAPI dd1_GetVerticalBlankStatus(IDirectDraw *T, WINBOOL *v) { return dd4_GetVerticalBlankStatus(D4(T), v); }
static HRESULT WINAPI dd1_Initialize(IDirectDraw *T, GUID *g) { return DDERR_ALREADYINITIALIZED; }
static HRESULT WINAPI dd1_RestoreDisplayMode(IDirectDraw *T) { return dd4_RestoreDisplayMode(D4(T)); }
static HRESULT WINAPI dd1_SetCooperativeLevel(IDirectDraw *T, HWND h, DWORD f) { return dd4_SetCooperativeLevel(D4(T), h, f); }
static HRESULT WINAPI dd1_SetDisplayMode(IDirectDraw *T, DWORD w, DWORD h, DWORD bpp)
{ return dd_set_mode(DD_OF1(T), w, h, bpp, 0, 0); }
static HRESULT WINAPI dd1_WaitForVerticalBlank(IDirectDraw *T, DWORD f, HANDLE e) { return dd4_WaitForVerticalBlank(D4(T), f, e); }

static const IDirectDrawVtbl dd1_vtbl = {
    dd1_QueryInterface, dd1_AddRef, dd1_Release, dd1_Compact, dd1_CreateClipper, dd1_CreatePalette,
    dd1_CreateSurface, dd1_DuplicateSurface, dd1_EnumDisplayModes, dd1_EnumSurfaces,
    dd1_FlipToGDISurface, dd1_GetCaps, dd1_GetDisplayMode, dd1_GetFourCCCodes, dd1_GetGDISurface,
    dd1_GetMonitorFrequency, dd1_GetScanLine, dd1_GetVerticalBlankStatus, dd1_Initialize,
    dd1_RestoreDisplayMode, dd1_SetCooperativeLevel, dd1_SetDisplayMode, dd1_WaitForVerticalBlank,
};

static HRESULT WINAPI dd2_QueryInterface(IDirectDraw2 *T, REFIID r, void **o) { return dd_qi(DD_OF2(T), r, o); }
static ULONG WINAPI dd2_AddRef(IDirectDraw2 *T) { return dd_addref(DD_OF2(T)); }
static ULONG WINAPI dd2_Release(IDirectDraw2 *T) { return dd_release(DD_OF2(T)); }
static HRESULT WINAPI dd2_Compact(IDirectDraw2 *T) { return DD_OK; }
static HRESULT WINAPI dd2_CreateClipper(IDirectDraw2 *T, DWORD f, LPDIRECTDRAWCLIPPER *o, IUnknown *u)
{ return dd4_CreateClipper(D4b(T), f, o, u); }
static HRESULT WINAPI dd2_CreatePalette(IDirectDraw2 *T, DWORD f, LPPALETTEENTRY e, LPDIRECTDRAWPALETTE *o, IUnknown *u)
{ return dd4_CreatePalette(D4b(T), f, e, o, u); }
static HRESULT WINAPI dd2_CreateSurface(IDirectDraw2 *T, LPDDSURFACEDESC d, LPDIRECTDRAWSURFACE *o, IUnknown *u)
{ return create1(DD_OF2(T), d, o); }
static HRESULT WINAPI dd2_DuplicateSurface(IDirectDraw2 *T, LPDIRECTDRAWSURFACE s, LPDIRECTDRAWSURFACE *o)
{ DDG_UNIMPL("DD2::DuplicateSurface"); return DDERR_UNSUPPORTED; }
static HRESULT WINAPI dd2_EnumDisplayModes(IDirectDraw2 *T, DWORD f, LPDDSURFACEDESC d, LPVOID ctx, LPDDENUMMODESCALLBACK cb)
{
    DDSURFACEDESC2 d2, *pd = NULL;
    if (d) { desc1_to2(d, &d2); pd = &d2; }
    return dd_enum_modes(DD_OF2(T), f, pd, ctx, NULL, cb);
}
static HRESULT WINAPI dd2_EnumSurfaces(IDirectDraw2 *T, DWORD f, LPDDSURFACEDESC d, LPVOID ctx, LPDDENUMSURFACESCALLBACK cb)
{ DDG_UNIMPL("DD2::EnumSurfaces"); return DD_OK; }
static HRESULT WINAPI dd2_FlipToGDISurface(IDirectDraw2 *T) { return dd4_FlipToGDISurface(D4b(T)); }
static HRESULT WINAPI dd2_GetCaps(IDirectDraw2 *T, LPDDCAPS a, LPDDCAPS b) { return dd4_GetCaps(D4b(T), a, b); }
static HRESULT WINAPI dd2_GetDisplayMode(IDirectDraw2 *T, LPDDSURFACEDESC d)
{ return dd1_GetDisplayMode(&DD_OF2(T)->dd1, d); }
static HRESULT WINAPI dd2_GetFourCCCodes(IDirectDraw2 *T, LPDWORD n, LPDWORD c) { return dd4_GetFourCCCodes(D4b(T), n, c); }
static HRESULT WINAPI dd2_GetGDISurface(IDirectDraw2 *T, LPDIRECTDRAWSURFACE *o) { return dd1_GetGDISurface(&DD_OF2(T)->dd1, o); }
static HRESULT WINAPI dd2_GetMonitorFrequency(IDirectDraw2 *T, LPDWORD hz) { return dd4_GetMonitorFrequency(D4b(T), hz); }
static HRESULT WINAPI dd2_GetScanLine(IDirectDraw2 *T, LPDWORD l) { return dd4_GetScanLine(D4b(T), l); }
static HRESULT WINAPI dd2_GetVerticalBlankStatus(IDirectDraw2 *T, WINBOOL *v) { return dd4_GetVerticalBlankStatus(D4b(T), v); }
static HRESULT WINAPI dd2_Initialize(IDirectDraw2 *T, GUID *g) { return DDERR_ALREADYINITIALIZED; }
static HRESULT WINAPI dd2_RestoreDisplayMode(IDirectDraw2 *T) { return dd4_RestoreDisplayMode(D4b(T)); }
static HRESULT WINAPI dd2_SetCooperativeLevel(IDirectDraw2 *T, HWND h, DWORD f) { return dd4_SetCooperativeLevel(D4b(T), h, f); }
static HRESULT WINAPI dd2_SetDisplayMode(IDirectDraw2 *T, DWORD w, DWORD h, DWORD bpp, DWORD hz, DWORD f)
{ return dd_set_mode(DD_OF2(T), w, h, bpp, hz, f); }
static HRESULT WINAPI dd2_WaitForVerticalBlank(IDirectDraw2 *T, DWORD f, HANDLE e) { return dd4_WaitForVerticalBlank(D4b(T), f, e); }
static HRESULT WINAPI dd2_GetAvailableVidMem(IDirectDraw2 *T, LPDDSCAPS c, LPDWORD t, LPDWORD fr)
{
    DDSCAPS2 c2;
    memset(&c2, 0, sizeof c2);
    if (c)
        c2.dwCaps = c->dwCaps;
    return dd4_GetAvailableVidMem(D4b(T), &c2, t, fr);
}

static const IDirectDraw2Vtbl dd2_vtbl = {
    dd2_QueryInterface, dd2_AddRef, dd2_Release, dd2_Compact, dd2_CreateClipper, dd2_CreatePalette,
    dd2_CreateSurface, dd2_DuplicateSurface, dd2_EnumDisplayModes, dd2_EnumSurfaces,
    dd2_FlipToGDISurface, dd2_GetCaps, dd2_GetDisplayMode, dd2_GetFourCCCodes, dd2_GetGDISurface,
    dd2_GetMonitorFrequency, dd2_GetScanLine, dd2_GetVerticalBlankStatus, dd2_Initialize,
    dd2_RestoreDisplayMode, dd2_SetCooperativeLevel, dd2_SetDisplayMode, dd2_WaitForVerticalBlank,
    dd2_GetAvailableVidMem,
};

/* ---- IDirect3D3 ------------------------------------------------------------------------------------ */

static HRESULT WINAPI d3_QueryInterface(IDirect3D3 *T, REFIID r, void **o) { return dd_qi(DD_OF3D(T), r, o); }
static ULONG WINAPI d3_AddRef(IDirect3D3 *T) { return dd_addref(DD_OF3D(T)); }
static ULONG WINAPI d3_Release(IDirect3D3 *T) { return dd_release(DD_OF3D(T)); }

static HRESULT WINAPI d3_EnumDevices(IDirect3D3 *T, LPD3DENUMDEVICESCALLBACK cb, void *ctx)
{
    ddg_log("D3D3::EnumDevices: the Glide HAL device");
    return ddg_enum_devices(cb, ctx);
}

static HRESULT WINAPI d3_CreateLight(IDirect3D3 *T, struct IDirect3DLight **l, IUnknown *u)
{ DDG_UNIMPL("D3D3::CreateLight"); return DDERR_UNSUPPORTED; }
static HRESULT WINAPI d3_CreateMaterial(IDirect3D3 *T, struct IDirect3DMaterial3 **m, IUnknown *u)
{
    DDG_LOGN(8, "D3D3::CreateMaterial");
    return m ? ddg_mat_create(m) : DDERR_INVALIDPARAMS;
}

static HRESULT WINAPI d3_CreateViewport(IDirect3D3 *T, struct IDirect3DViewport3 **v, IUnknown *u)
{
    return v ? ddg_vp_create(DD_OF3D(T), v) : DDERR_INVALIDPARAMS;
}

static HRESULT WINAPI d3_FindDevice(IDirect3D3 *T, D3DFINDDEVICESEARCH *s, D3DFINDDEVICERESULT *r)
{
    if (!r)
        return DDERR_INVALIDPARAMS;
    r->guid = IID_IDirect3DHALDevice;
    ddg_fill_devdesc(&r->ddHwDesc, 1);
    ddg_fill_devdesc(&r->ddSwDesc, 0);
    DDG_LOGN(8, "D3D3::FindDevice -> the HAL");
    return D3D_OK;
}

static HRESULT WINAPI d3_CreateDevice(IDirect3D3 *T, REFCLSID c, IDirectDrawSurface4 *surf,
                                      struct IDirect3DDevice3 **o, IUnknown *u)
{
    ddg_surf *s = surf ? ddg_surf_of4(surf) : NULL;
    ddg_log("D3D3::CreateDevice(%s, target %p)",
            IsEqualGUID(c, &IID_IDirect3DHALDevice) ? "HAL" :
            IsEqualGUID(c, &IID_IDirect3DRGBDevice) ? "RGB" :
            IsEqualGUID(c, &IID_IDirect3DMMXDevice) ? "MMX" : "?", (void *)surf);
    if (!o || !s)
        return DDERR_INVALIDPARAMS;
    return ddg_dev_create(DD_OF3D(T), s, o);
}

static HRESULT WINAPI d3_CreateVertexBuffer(IDirect3D3 *T, D3DVERTEXBUFFERDESC *d,
                                            struct IDirect3DVertexBuffer **b, DWORD f, IUnknown *u)
{ DDG_UNIMPL("D3D3::CreateVertexBuffer"); return DDERR_UNSUPPORTED; }

static HRESULT WINAPI d3_EnumZBufferFormats(IDirect3D3 *T, REFCLSID c, LPD3DENUMPIXELFORMATSCALLBACK cb, void *ctx)
{
    return ddg_enum_zformats(cb, ctx);
}

static HRESULT WINAPI d3_EvictManagedTextures(IDirect3D3 *T)
{
    ddg_tex_forget_all();
    return D3D_OK;
}

static const IDirect3D3Vtbl d3d3_vtbl = {
    d3_QueryInterface, d3_AddRef, d3_Release, d3_EnumDevices, d3_CreateLight, d3_CreateMaterial,
    d3_CreateViewport, d3_FindDevice, d3_CreateDevice, d3_CreateVertexBuffer, d3_EnumZBufferFormats,
    d3_EvictManagedTextures,
};
