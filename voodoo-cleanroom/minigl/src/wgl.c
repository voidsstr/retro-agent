/* SPDX-License-Identifier: MIT */
/*
 * wgl.c - the wgl entry points and the context (WP3). Plan section 4.5 and the review's
 * item 10. Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * Quake II's order (plan section 4.5): wglChoosePixelFormat (non-zero), wglSetPixelFormat
 * (TRUE), wglDescribePixelFormat (16-bit 565 colour, 16-bit depth, double buffered),
 * wglCreateContext (opens Glide), wglMakeCurrent (TRUE), the frames - each ends in
 * wglSwapBuffers, exactly one grBufferSwap - and at shutdown or vid_restart
 * wglMakeCurrent(NULL, NULL) and wglDeleteContext, both TRUE, then FreeLibrary (dll.c
 * destroys a context the game did not delete).
 *
 * One context at a time, on one thread: mgl_live is the context wglCreateContext made,
 * mgl_cur the current one (dll.c holds both).
 *
 * Choices that wait on an observation of 3dfx's MiniGL (plan section 8.2): grSstWinOpen's
 * refresh, colour format and origin (Q4; the origin also Q2), the swap interval before the
 * game sets one and whether swaps are throttled (Q15), and which names wglGetProcAddress
 * answers (Q22). Each is marked where it is made.
 *
 * The origin. mglx opens Glide with GR_ORIGIN_UPPER_LEFT and flips y itself, as mgl.h's
 * contract has it (MglXf: "y already flipped to Glide's origin"; mgl_rect_to_glide for the
 * scissor). The clip registers count rows from the top for drawing under either origin,
 * but FASTFILL - every clear - reads them in the Y-origin bit's orientation (spec r1.16,
 * section 5.22), so the one-rule rectangle of mgl_rect_to_glide holds for clears only
 * under the upper-left origin. lfb.c handles both; whoever changes the origin here must
 * also look at xform.c and state.c, which read c->wg.origin.
 *
 * The pure parts (resolution, pixel format, the cores of every entry point) compile on the
 * host, where tests/native/test_minigl_wgl.c includes this file; the Win32 wrappers are
 * Windows-only.
 */
#ifdef _WIN32
#  define MGL_WIN32_GLUE
#endif
#include "mgl.h"

/* ======================================================================================
 * The pixel format: one, and it is what the Voodoo 2 draws (plan section 4.5, step 5)
 * ====================================================================================== */

/* PIXELFORMATDESCRIPTOR's flags, as <wingdi.h> has them (checked below on Windows) */
#define WGL_PFD_DOUBLEBUFFER        0x00000001u
#define WGL_PFD_STEREO              0x00000002u
#define WGL_PFD_DRAW_TO_WINDOW      0x00000004u
#define WGL_PFD_SUPPORT_OPENGL      0x00000020u
#define WGL_PFD_GENERIC_FORMAT      0x00000040u
#define WGL_PFD_GENERIC_ACCELERATED 0x00001000u

typedef struct WglFormat {
    FxU32 flags;
    int   color_bits;
    int   red_bits, red_shift, green_bits, green_shift, blue_bits, blue_shift;
    int   alpha_bits, accum_bits, depth_bits, stencil_bits, aux_buffers;
} WglFormat;

/* 565 colour in 16 bits, a 16-bit depth buffer, double buffered; no alpha planes (the aux
 * buffer holds depth), no accumulation, stencil or aux colour buffers, no stereo. Not
 * generic: Quake II and every MiniGL game take the GENERIC flags for "software". */
static const WglFormat wgl_format = {
    WGL_PFD_DRAW_TO_WINDOW | WGL_PFD_SUPPORT_OPENGL | WGL_PFD_DOUBLEBUFFER,
    16,
    5, 11, 6, 5, 5, 0,
    0, 0, 16, 0, 0
};

/* ======================================================================================
 * The client size to a Glide 2 resolution
 * ====================================================================================== */

/* The resolutions Glide 2 names that our Glide opens on a Voodoo 2: it refuses the ones
 * below 512x384, 512x256 and 400x300 (sli video cannot show them), and the board's memory
 * decides the rest at grSstWinOpen (800x600 is one Voodoo 2's largest). -1: not a size
 * mglx opens. Plan section 4.5: never a silent fallback to another size. */
static FxI32 wgl_resolution(int w, int h)
{
    static const struct { short w, h; FxI32 res; } t[] = {
        { 512, 384, GR_RESOLUTION_512x384 },   { 640, 200, GR_RESOLUTION_640x200 },
        { 640, 350, GR_RESOLUTION_640x350 },   { 640, 400, GR_RESOLUTION_640x400 },
        { 640, 480, GR_RESOLUTION_640x480 },   { 800, 600, GR_RESOLUTION_800x600 },
        { 960, 720, GR_RESOLUTION_960x720 },   { 856, 480, GR_RESOLUTION_856x480 },
        { 1024, 768, GR_RESOLUTION_1024x768 }, { 1280, 1024, GR_RESOLUTION_1280x1024 },
        { 1600, 1200, GR_RESOLUTION_1600x1200 },
    };
    unsigned i;
    for (i = 0; i < sizeof t / sizeof t[0]; i++)
        if (t[i].w == w && t[i].h == h)
            return t[i].res;
    return -1;
}

/* ======================================================================================
 * The context
 * ====================================================================================== */

/* what wglCreateContext has done for mgl_live, so that mgl_ctx_destroy - also reached from
 * MGLX_STRICT in the middle of the module inits - undoes exactly that */
#define WGL_DID_GLIDE 0x1u      /* grGlideInit */
#define WGL_DID_TEX   0x2u      /* mgl_tex_init */
#define WGL_DID_PKT   0x4u      /* mgl_pkt_attach */
#define WGL_DID_HOOK  0x8u      /* mgl_window_hook */
static FxU32 wgl_did;
static FxU32 wgl_said;          /* one-time log lines */
static int   wgl_interval_lines;

#define WGL_SAID_CHOOSE  0x01u
#define WGL_SAID_SET     0x02u
#define WGL_SAID_CURRENT 0x04u
#define WGL_SAID_DC      0x08u
#define WGL_SAID_SWAP    0x10u
#define WGL_SAID_SWAPDC  0x20u
#define WGL_SAID_CLAMP   0x40u

/* the personality when ident.c has none (a PARTIAL build): Quake II's, 332ee07b's buffers */
static const MglPersonality wgl_fallback_pers = {
    MGL_PERS_332, "mglx", "mglx (no personality: ident.c not built)", "1.1", "", 2, 1,
    MGL_READBACK_LOCK
};

static void wgl_glide_down(MglCtx *c)
{
    if (wgl_did & WGL_DID_GLIDE)
        grGlideShutdown();
    wgl_did = 0;
    c->magic = 0;
    mgl_free(c);
}

/* wglCreateContext's work, in mgl.h's order. hwnd is WindowFromDC(hdc), w x h its client
 * size. NULL, with a log line, when the context cannot be made. */
static MglCtx *wgl_create(void *hdc, void *hwnd, int w, int h)
{
    GrHwConfiguration hw;
    const MglPersonality *p;
    MglCtx *c;
    FxI32 res;
    int i;

    mgl_switches_read();
    if (mgl_live) {
        mgl_log("!!! wglCreateContext(%p): context %p is still live; mglx makes one at a "
                "time", hdc, (void *)mgl_live);
        return 0;
    }
    if (!hwnd) {
        mgl_log("!!! wglCreateContext(%p): the DC has no window", hdc);
        return 0;
    }
    res = wgl_resolution(w, h);
    if (res < 0) {
        mgl_log("!!! wglCreateContext(%p): the window's client area is %dx%d, a size Glide "
                "does not open on a Voodoo 2; no context", hdc, w, h);
        return 0;
    }
    c = (MglCtx *)mgl_zalloc((FxU32)sizeof *c);
    if (!c)
        return 0;   /* mgl_zalloc logged it */
    c->magic = MGL_CTX_MAGIC;
    p = mgl_ident(mgl_proc.personality);
    if (!p) {
        mgl_log("!!! wglCreateContext: no personality %d; using 332", mgl_proc.personality);
        p = mgl_ident(MGL_PERS_332);
        if (!p)
            p = &wgl_fallback_pers;
    }
    c->pers = p;

    /* Glide opens here, and nothing is cleared or swapped at creation (until observed: Q5) */
    grGlideInit();
    wgl_did = WGL_DID_GLIDE;
    memset(&hw, 0, sizeof hw);
    if (!grSstQueryHardware(&hw) || hw.num_sst < 1) {
        mgl_log("!!! wglCreateContext: grSstQueryHardware found no 3Dfx board (num_sst %d)",
                hw.num_sst);
        wgl_glide_down(c);
        return 0;
    }
    grSstSelect(0);
    if (hw.SSTs[0].type == GR_SSTTYPE_Voodoo2 || hw.SSTs[0].type == GR_SSTTYPE_VOODOO) {
        const GrVoodooConfig_t *v = &hw.SSTs[0].sstBoard.Voodoo2Config;
        c->wg.fb_ram = v->fbRam;
        c->wg.ntmu = v->nTexelfx < 0 ? 0 : v->nTexelfx > MGL_GR_TMUS ? MGL_GR_TMUS : v->nTexelfx;
        for (i = 0; i < c->wg.ntmu; i++)
            c->wg.tmu_ram[i] = v->tmuConfig[i].tmuRam;
    } else {
        mgl_log("!!! wglCreateContext: board 0 is type %d, not a Voodoo 2",
                hw.SSTs[0].type);
    }

    c->wg.hdc = hdc;
    c->wg.hwnd = hwnd;
    c->wg.width = w;
    c->wg.height = h;
    c->wg.resolution = res;
    c->wg.refresh = GR_REFRESH_60Hz;          /* until observed: Q4 */
    c->wg.origin = GR_ORIGIN_UPPER_LEFT;      /* until observed: Q2, Q4 */
    c->wg.color_buffers = p->color_buffers;
    c->wg.aux_buffers = p->aux_buffers;
    if (!grSstWinOpen((FxU32)(size_t)hwnd, res, c->wg.refresh,
                      GR_COLORFORMAT_ARGB /* until observed: Q4 */, c->wg.origin,
                      c->wg.color_buffers, c->wg.aux_buffers)) {
        mgl_log("!!! wglCreateContext: grSstWinOpen(%dx%d, %d colour buffer(s), %d aux) "
                "failed; no context", w, h, c->wg.color_buffers, c->wg.aux_buffers);
        wgl_glide_down(c);
        return 0;
    }
    c->wg.open = 1;
    mgl_live = c;   /* from here mgl_ctx_destroy can undo it (MGLX_STRICT, DLL detach) */

    mgl_gr_reset(c);
    mgl_state_init(c);
    mgl_matrix_init(c, w, h);
    mgl_vtx_init(c);
    wgl_did |= WGL_DID_TEX;
    mgl_tex_init(c);
    mgl_lfb_init(c);
    wgl_did |= WGL_DID_PKT;
    mgl_pkt_attach(c);
    wgl_did |= WGL_DID_HOOK;
    mgl_window_hook(c);
    c->dirty |= MGL_DIRTY_GUARD;
    c->wg.swap_interval = 1;   /* WGL_EXT_swap_control's default (until observed: Q15) */
    mgl_log("wglCreateContext(%p): context %p: window %p %dx%d (resolution 0x%x), 60 Hz, "
            "ARGB, upper-left origin, %d colour + %d aux buffer(s); board: %d MB frame "
            "buffer, %d TMU(s) of %d/%d MB; personality %d", hdc, (void *)c, hwnd, w, h,
            res, c->wg.color_buffers, c->wg.aux_buffers, c->wg.fb_ram, c->wg.ntmu,
            c->wg.tmu_ram[0], c->wg.tmu_ram[1], p->id);
    return c;
}

/* Everything wgl_create did, in reverse. Also reached from DllMain's detach (dll.c, why
 * "FreeLibrary") and from MGLX_STRICT (log.c). */
void mgl_ctx_destroy(MglCtx *c, const char *why)
{
    FxU32 did;
    FxU32 frames;
    if (!why)
        why = "";
    if (!c || c != mgl_live || c->magic != MGL_CTX_MAGIC) {
        mgl_log("!!! mgl_ctx_destroy(%p, %s): not mglx's live context", (void *)c, why);
        return;
    }
    did = wgl_did;
    frames = c->wg.frames;
    /* first, so that a call below that re-enters (MGLX_STRICT) finds no live context */
    c->magic = 0;
    mgl_live = 0;
    wgl_did = 0;
    if (mgl_cur == c)
        mgl_cur = 0;
    c->wg.current = 0;

    if (did & WGL_DID_HOOK) {
        /* inside DllMain's detach LoadLibraryA cannot keep mglx loaded: tell window.c not
           to try (-1; window.c resets it) */
        if (mgl_strcmp(why, "FreeLibrary") == 0)
            c->wg.pinned = -1;
        mgl_window_unhook(c);
    }
    if (did & WGL_DID_PKT)
        mgl_pkt_detach(c);
    if (did & WGL_DID_TEX)
        mgl_tex_shutdown(c);
    if (c->wg.open) {
        grSstWinClose();
        c->wg.open = 0;
    }
    if (did & WGL_DID_GLIDE)
        grGlideShutdown();
    mgl_log("context %p destroyed (%s) after %u frame(s)%s", (void *)c, why, frames,
            c->wg.pinned > 0 ? "; mglx stays pinned" : "");
    mgl_free(c);
}

/* wglMakeCurrent: NULL makes nothing current (TRUE, plan section 4.5) */
static int wgl_make_current(void *hdc, MglCtx *c)
{
    if (!c) {
        if (mgl_cur)
            mgl_cur->wg.current = 0;
        mgl_cur = 0;
        return 1;
    }
    if (c != mgl_live || c->magic != MGL_CTX_MAGIC) {
        mgl_log("!!! wglMakeCurrent(%p, %p): not mglx's live context (%p)", hdc, (void *)c,
                (void *)mgl_live);
        return 0;
    }
    if (hdc != c->wg.hdc && !(wgl_said & WGL_SAID_DC)) {
        wgl_said |= WGL_SAID_DC;
        mgl_log("wglMakeCurrent: DC %p is not the context's (%p); mglx draws to the window "
                "it opened", hdc, c->wg.hdc);
    }
    mgl_cur = c;
    c->wg.current = 1;
    if (!(wgl_said & WGL_SAID_CURRENT)) {
        wgl_said |= WGL_SAID_CURRENT;
        mgl_log("wglMakeCurrent(%p, %p): current", hdc, (void *)c);
    }
    return 1;
}

static int wgl_delete(MglCtx *c)
{
    if (!c || c != mgl_live || c->magic != MGL_CTX_MAGIC) {
        mgl_log("!!! wglDeleteContext(%p): not mglx's live context (%p)", (void *)c,
                (void *)mgl_live);
        return 0;
    }
    mgl_ctx_destroy(c, "wglDeleteContext");
    mgl_summary("wglDeleteContext");
    return 1;
}

/* wglSwapBuffers: one grBufferSwap with the interval; nothing else waits or throttles
 * (until observed: Q15). FALSE only without a current context: Quake II calls Sys_Error on
 * FALSE. */
static int wgl_swap(void *hdc)
{
    MglCtx *c = mgl_cur;
    if (!c) {
        mgl_nocontext("wglSwapBuffers");
        return 0;
    }
    if (c->vx.prim != MGL_PRIM_NONE)
        mgl_unsupported("wglSwapBuffers inside glBegin/glEnd", (FxU32)c->vx.prim);
    if (hdc != c->wg.hdc && !(wgl_said & WGL_SAID_SWAPDC)) {
        wgl_said |= WGL_SAID_SWAPDC;
        mgl_log("wglSwapBuffers: DC %p is not the context's (%p); swapping its window",
                hdc, c->wg.hdc);
    }
    grBufferSwap(c->wg.swap_interval);
    mgl_stats.frames++;
    c->wg.frames++;
    mgl_tex_frame(c);
    if (!(wgl_said & WGL_SAID_SWAP)) {
        wgl_said |= WGL_SAID_SWAP;
        mgl_log("wglSwapBuffers: first frame, swap interval %d", c->wg.swap_interval);
    }
    return 1;
}

/* WGL_EXT_swap_control: FALSE for a negative interval (the extension's rule) or with no
 * current context; Glide's grBufferSwap takes 0..255 */
int MGLAPI wglSwapIntervalEXT(int interval)
{
    MglCtx *c = mgl_cur;
    if (!c) {
        mgl_nocontext("wglSwapIntervalEXT");
        return 0;
    }
    if (interval < 0) {
        mgl_unsupported("wglSwapIntervalEXT with a negative interval", (FxU32)interval);
        return 0;
    }
    if (interval > 255) {
        if (!(wgl_said & WGL_SAID_CLAMP)) {
            wgl_said |= WGL_SAID_CLAMP;
            mgl_log("wglSwapIntervalEXT(%d): Glide swaps at most every 255 retraces: 255",
                    interval);
        }
        interval = 255;
    }
    if (interval != c->wg.swap_interval && wgl_interval_lines < 16) {
        wgl_interval_lines++;   /* a game sets it when its cvar changes: a few lines */
        mgl_log("wglSwapIntervalEXT(%d) (was %d)", interval, c->wg.swap_interval);
    }
    c->wg.swap_interval = interval;
    return 1;
}

/* ======================================================================================
 * wglGetProcAddress: the six names of plan section 4.2 (mgl_ext_lookup, generated from
 * exports.txt) and NULL with one log line for any other name (until observed: Q22)
 * ====================================================================================== */

/* mgl_unsupported keeps the pointer it is given for the summary, so a missed name is copied
 * into storage that lives as long as the DLL: one entry per distinct name */
#define WGL_MISS_N   32
#define WGL_MISS_LEN 80
static char wgl_miss[WGL_MISS_N][WGL_MISS_LEN];
static int  wgl_nmiss;

static const char *wgl_miss_name(const char *name)
{
    static const char full[] = "wglGetProcAddress(a name past the first 32)";
    char tmp[WGL_MISS_LEN];
    int i;
    mgl_fmt(tmp, (int)sizeof tmp, "wglGetProcAddress(%.60s)", name);
    for (i = 0; i < wgl_nmiss; i++)
        if (mgl_strcmp(wgl_miss[i], tmp) == 0)
            return wgl_miss[i];
    if (wgl_nmiss >= WGL_MISS_N)
        return full;
    mgl_strcpyn(wgl_miss[wgl_nmiss], WGL_MISS_LEN, tmp);
    return wgl_miss[wgl_nmiss++];
}

static MglFn wgl_proc(const char *name)
{
    MglFn f;
    if (!name) {
        mgl_unsupported("wglGetProcAddress(NULL)", 0);
        return 0;
    }
    if ((size_t)name < 0x10000u) {   /* an ordinal, or not a string at all */
        mgl_unsupported("wglGetProcAddress by ordinal", (FxU32)(size_t)name);
        return 0;
    }
    f = mgl_ext_lookup(name);
    if (!f)
        mgl_unsupported(wgl_miss_name(name), 0);
    return f;
}

/* ======================================================================================
 * The pixel-format calls' logic
 * ====================================================================================== */

/* wglChoosePixelFormat: format 1 for any request (GL picks the closest; mglx has one).
 * The request is logged, the first time. */
static int wgl_choose(void *hdc, int have, FxU32 flags, int pixel_type, int color, int depth,
                      int stencil)
{
    if (!(wgl_said & WGL_SAID_CHOOSE)) {
        wgl_said |= WGL_SAID_CHOOSE;
        if (have)
            mgl_log("wglChoosePixelFormat(%p): asked flags 0x%x, type %d, colour %d, depth "
                    "%d, stencil %d; format 1 is 16-bit 565, 16-bit depth, double "
                    "buffered", hdc, flags, pixel_type, color, depth, stencil);
        else
            mgl_log("wglChoosePixelFormat(%p, NULL): format 1", hdc);
    }
    return 1;
}

/* wglSetPixelFormat: TRUE (plan section 4.5, step 4); a format but 1 is logged */
static int wgl_set_format(void *hdc, int format)
{
    if (format != 1)
        mgl_unsupported("wglSetPixelFormat format", (FxU32)format);
    if (!(wgl_said & WGL_SAID_SET)) {
        wgl_said |= WGL_SAID_SET;
        mgl_log("wglSetPixelFormat(%p, %d)", hdc, format);
    }
    return 1;
}

/* ======================================================================================
 * Win32: the entry points
 * ====================================================================================== */
#ifdef _WIN32

_Static_assert(WGL_PFD_DOUBLEBUFFER == PFD_DOUBLEBUFFER && WGL_PFD_STEREO == PFD_STEREO &&
               WGL_PFD_DRAW_TO_WINDOW == PFD_DRAW_TO_WINDOW &&
               WGL_PFD_SUPPORT_OPENGL == PFD_SUPPORT_OPENGL &&
               WGL_PFD_GENERIC_FORMAT == PFD_GENERIC_FORMAT &&
               WGL_PFD_GENERIC_ACCELERATED == PFD_GENERIC_ACCELERATED,
               "the PFD flags are <wingdi.h>'s");

int WINAPI wglChoosePixelFormat(HDC hdc, const PIXELFORMATDESCRIPTOR *pfd)
{
    return wgl_choose((void *)hdc, pfd != 0, pfd ? (FxU32)pfd->dwFlags : 0,
                      pfd ? pfd->iPixelType : 0, pfd ? pfd->cColorBits : 0,
                      pfd ? pfd->cDepthBits : 0, pfd ? pfd->cStencilBits : 0);
}

BOOL WINAPI wglSetPixelFormat(HDC hdc, int format, const PIXELFORMATDESCRIPTOR *pfd)
{
    (void)pfd;
    return wgl_set_format((void *)hdc, format) ? TRUE : FALSE;
}

/* Win32's rule: the number of formats (1), filling *pfd when it is given; 0 for a format
 * that does not exist */
int WINAPI wglDescribePixelFormat(HDC hdc, int format, UINT bytes, PIXELFORMATDESCRIPTOR *pfd)
{
    PIXELFORMATDESCRIPTOR d;
    const WglFormat *f = &wgl_format;
    (void)hdc;
    if (!pfd)
        return 1;
    if (format != 1) {
        mgl_unsupported("wglDescribePixelFormat format", (FxU32)format);
        return 0;
    }
    memset(&d, 0, sizeof d);
    d.nSize = (WORD)sizeof d;
    d.nVersion = 1;
    d.dwFlags = f->flags;
    d.iPixelType = PFD_TYPE_RGBA;
    d.cColorBits = (BYTE)f->color_bits;
    d.cRedBits = (BYTE)f->red_bits;
    d.cRedShift = (BYTE)f->red_shift;
    d.cGreenBits = (BYTE)f->green_bits;
    d.cGreenShift = (BYTE)f->green_shift;
    d.cBlueBits = (BYTE)f->blue_bits;
    d.cBlueShift = (BYTE)f->blue_shift;
    d.cAlphaBits = (BYTE)f->alpha_bits;
    d.cAccumBits = (BYTE)f->accum_bits;
    d.cDepthBits = (BYTE)f->depth_bits;
    d.cStencilBits = (BYTE)f->stencil_bits;
    d.cAuxBuffers = (BYTE)f->aux_buffers;
    d.iLayerType = PFD_MAIN_PLANE;
    memcpy(pfd, &d, bytes < sizeof d ? bytes : sizeof d);
    return 1;
}

HGLRC WINAPI wglCreateContext(HDC hdc)
{
    HWND hwnd = WindowFromDC(hdc);
    RECT rc;
    int w = 0, h = 0;
    if (hwnd && GetClientRect(hwnd, &rc)) {
        w = (int)(rc.right - rc.left);
        h = (int)(rc.bottom - rc.top);
    }
    return (HGLRC)wgl_create((void *)hdc, (void *)hwnd, w, h);
}

BOOL WINAPI wglMakeCurrent(HDC hdc, HGLRC hglrc)
{
    return wgl_make_current((void *)hdc, (MglCtx *)hglrc) ? TRUE : FALSE;
}

BOOL WINAPI wglDeleteContext(HGLRC hglrc)
{
    return wgl_delete((MglCtx *)hglrc) ? TRUE : FALSE;
}

HGLRC WINAPI wglGetCurrentContext(void)
{
    return (HGLRC)mgl_cur;
}

HDC WINAPI wglGetCurrentDC(void)
{
    return mgl_cur ? (HDC)mgl_cur->wg.hdc : (HDC)0;
}

BOOL WINAPI wglSwapBuffers(HDC hdc)
{
    return wgl_swap((void *)hdc) ? TRUE : FALSE;
}

PROC WINAPI wglGetProcAddress(LPCSTR name)
{
    return (PROC)wgl_proc(name);
}

#endif /* _WIN32 */
