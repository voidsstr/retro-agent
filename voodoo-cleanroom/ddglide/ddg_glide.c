/*
 * ddg_glide.c - the translator's one Glide session: loading glide3x.dll,
 * opening and closing it at the game's display mode, and texture memory.
 *
 * Which Glide: LoadLibrary("glide3x.dll") - the game folder first, then the
 * system's (on .124: our h5 Glide, 4-chip SLI at cfg 5 as for every other
 * unattended Glide title). Its entry points are the stdcall-decorated names
 * (_grSstWinOpen@28, ...), which our build exports beside the plain ones.
 *
 * Refresh: Glide is asked for the highest rate the DRIVER lists for that
 * resolution at 16 bpp (EnumDisplaySettings; vcr-kmd's mode list is already
 * the monitor's EDID-filtered one), never a constant - a 60 Hz constant is the
 * defect GAMERES exists to remove, and a rate the driver does not list is a
 * black screen on a CRT.
 *
 * Texture memory: one pool when Glide offers TEXUMA (both TMUs read any
 * address; MesaFX does the same on the VSA-100), else TMU0's. First fit over
 * a small block table, aligned to GR_TEXTURE_ALIGN; when it is full the least
 * recently used textures not used this frame are evicted and downloaded again
 * at their next use.
 */
#include "ddg.h"
#include <string.h>

ddg_glide_api G;
ddg_gl GL;

/* ---- loading ------------------------------------------------------------------------------- */

static void __cdecl glide_error(const char *msg, FxBool fatal)
{
    ddg_log("GLIDE %s: %s", fatal ? "FATAL" : "error", msg ? msg : "(null)");
}

int ddg_glide_load(void)
{
    IMAGE_DOS_HEADER *dos;
    IMAGE_NT_HEADERS *nt;
    if (GL.loaded)
        return 1;
    GL.dll = LoadLibraryA("glide3x.dll");
    if (!GL.dll) {
        ddg_log("glide3x.dll: not found (error %lu)", (unsigned long)GetLastError());
        return 0;
    }
#define DDG_GLIDE_RESOLVE(ret, name, args, n) \
    G.name = (PFN_##name)GetProcAddress(GL.dll, "_" #name "@" #n); \
    if (!G.name) G.name = (PFN_##name)GetProcAddress(GL.dll, #name "@" #n); \
    if (!G.name) { ddg_log("glide3x.dll: no %s", #name); return 0; }
    DDG_GLIDE_FUNCS(DDG_GLIDE_RESOLVE)
    /* the image range: DirectDraw calls from in there are Glide's own */
    dos = (IMAGE_DOS_HEADER *)GL.dll;
    nt = (IMAGE_NT_HEADERS *)((BYTE *)GL.dll + dos->e_lfanew);
    GL.dll_lo = (BYTE *)GL.dll;
    GL.dll_hi = GL.dll_lo + nt->OptionalHeader.SizeOfImage;
    GL.loaded = 1;
    {
        char path[MAX_PATH];
        GetModuleFileNameA(GL.dll, path, sizeof path);
        ddg_log("Glide: %s at %p..%p", path, (void *)GL.dll_lo, (void *)GL.dll_hi);
    }
    return 1;
}

int ddg_glide_caller(const void *ret)
{
    const BYTE *p = (const BYTE *)ret;
    return GL.loaded && p >= GL.dll_lo && p < GL.dll_hi;
}

/* ---- the mode -------------------------------------------------------------------------------- */

static GrScreenResolution_t res_of(DWORD w, DWORD h)
{
    static const struct { DWORD w, h; GrScreenResolution_t r; } t[] = {
        { 320, 200, GR_RESOLUTION_320x200 }, { 320, 240, GR_RESOLUTION_320x240 },
        { 400, 300, GR_RESOLUTION_400x300 }, { 512, 384, GR_RESOLUTION_512x384 },
        { 640, 400, GR_RESOLUTION_640x400 }, { 640, 480, GR_RESOLUTION_640x480 },
        { 800, 600, GR_RESOLUTION_800x600 }, { 960, 720, GR_RESOLUTION_960x720 },
        { 1024, 768, GR_RESOLUTION_1024x768 }, { 1152, 864, GR_RESOLUTION_1152x864 },
        { 1280, 960, GR_RESOLUTION_1280x960 }, { 1280, 1024, GR_RESOLUTION_1280x1024 },
        { 1600, 1200, GR_RESOLUTION_1600x1200 },
    };
    unsigned i;
    for (i = 0; i < sizeof t / sizeof t[0]; i++)
        if (t[i].w == w && t[i].h == h)
            return t[i].r;
    return GR_RESOLUTION_NONE;
}

/* the depth the next session's desktop is set at: 16, or 32 for a color32
 * session (minihwc sets the desktop at 32 bpp for an 8888 context) - the
 * refresh and the auto size come from the driver's list AT THAT DEPTH */
static DWORD g_mode_bpp = 16;

/* the highest refresh the driver lists for w x h at the session's depth, as Glide's code */
static GrScreenRefresh_t refresh_of(DWORD w, DWORD h, DWORD *hz_out)
{
    static const struct { DWORD hz; GrScreenRefresh_t r; } t[] = {
        { 120, GR_REFRESH_120Hz }, { 100, GR_REFRESH_100Hz }, { 90, GR_REFRESH_90Hz },
        { 85, GR_REFRESH_85Hz }, { 80, GR_REFRESH_80Hz }, { 75, GR_REFRESH_75Hz },
        { 72, GR_REFRESH_72Hz }, { 70, GR_REFRESH_70Hz }, { 60, GR_REFRESH_60Hz },
    };
    DEVMODEA dm;
    DWORD best = 0, i;
    unsigned k;
    memset(&dm, 0, sizeof dm);
    dm.dmSize = sizeof dm;
    for (i = 0; EnumDisplaySettingsA(NULL, i, &dm); i++)
        if (dm.dmPelsWidth == w && dm.dmPelsHeight == h && dm.dmBitsPerPel == g_mode_bpp &&
            dm.dmDisplayFrequency > best && dm.dmDisplayFrequency <= 120)
            best = dm.dmDisplayFrequency;
    for (k = 0; k < sizeof t / sizeof t[0]; k++)
        if (best >= t[k].hz) {
            *hz_out = t[k].hz;
            return t[k].r;
        }
    *hz_out = 60;
    return GR_REFRESH_60Hz;     /* nothing listed: the one rate every CRT and LCD takes */
}

/* the highest rate the driver lists for w x h at that depth (0: not listed) */
static DWORD best_hz(DWORD w, DWORD h)
{
    DEVMODEA dm;
    DWORD i, best = 0;
    memset(&dm, 0, sizeof dm);
    dm.dmSize = sizeof dm;
    for (i = 0; EnumDisplaySettingsA(NULL, i, &dm); i++)
        if (dm.dmPelsWidth == w && dm.dmPelsHeight == h && dm.dmBitsPerPel == g_mode_bpp &&
            dm.dmDisplayFrequency > best && dm.dmDisplayFrequency <= 120)
            best = dm.dmDisplayFrequency;
    if (!best)      /* listed at a rate above 120, or at 0/1 ("driver default") only */
        for (i = 0; EnumDisplaySettingsA(NULL, i, &dm); i++)
            if (dm.dmPelsWidth == w && dm.dmPelsHeight == h && dm.dmBitsPerPel == g_mode_bpp)
                return 1;
    return best;
}

static int mode_listed(DWORD w, DWORD h)
{
    return best_hz(w, h) != 0;
}

/* render=auto: the largest Glide resolution with the game's aspect that the
 * driver lists at >= min(85 Hz, the game mode's own best rate) - on .124's
 * CRT (Sony CPD-G200) 1280x960@85 for the game's 1024x768@100, not
 * 1600x1200@70. 0 = none bigger: draw at the game's mode */
static int pick_auto(DWORD gw, DWORD gh, DWORD *rw, DWORD *rh)
{
    static const DWORD cand[][2] = {
        { 1600, 1200 }, { 1280, 1024 }, { 1280, 960 }, { 1152, 864 }, { 1024, 768 },
        { 960, 720 }, { 800, 600 },
    };
    DWORD floor_hz = best_hz(gw, gh), hz;
    unsigned k;
    if (floor_hz > 85 || floor_hz < 60)
        floor_hz = 85;
    for (k = 0; k < sizeof cand / sizeof cand[0]; k++) {
        DWORD w = cand[k][0], h = cand[k][1];
        if (w <= gw || h <= gh || w * gh != h * gw)
            continue;
        hz = best_hz(w, h);
        if (hz >= floor_hz) {
            *rw = w;
            *rh = h;
            return 1;
        }
    }
    return 0;
}

/* ---- texture memory ---------------------------------------------------------------------- */

#define TM_MAX 4096
typedef struct tm_block { FxU32 lo, hi; ddg_surf *owner; } tm_block;
static tm_block g_tm[TM_MAX];   /* the used blocks, sorted by address */
static int      g_ntm;
static FxU32    g_tm_lo, g_tm_hi;

static void tm_reset(void)
{
    g_ntm = 0;
    g_tm_lo = g_tm_hi = 0;
}

static FxU32 tm_align(FxU32 a)
{
    FxU32 al = GL.tex_align ? GL.tex_align : 8;
    return (a + al - 1) & ~(al - 1);
}

/* first fit: 1 and *out, or 0 = no room. (0 IS a valid address: with TEXUMA
 * on .124 grTexMinAddress answers 0 - the first build took it for "full") */
static int tm_find(FxU32 bytes, FxU32 *out)
{
    FxU32 at = tm_align(g_tm_lo);
    int i;
    for (i = 0; i <= g_ntm; i++) {
        FxU32 end = i < g_ntm ? g_tm[i].lo : g_tm_hi;
        if (at + bytes <= end) {
            *out = at;
            return 1;
        }
        if (i < g_ntm)
            at = tm_align(g_tm[i].hi);
    }
    return 0;
}

static void tm_insert(FxU32 lo, FxU32 hi, ddg_surf *owner)
{
    int i = 0;
    if (g_ntm >= TM_MAX)
        return;
    while (i < g_ntm && g_tm[i].lo < lo)
        i++;
    memmove(&g_tm[i + 1], &g_tm[i], (g_ntm - i) * sizeof g_tm[0]);
    g_tm[i].lo = lo;
    g_tm[i].hi = hi;
    g_tm[i].owner = owner;
    g_ntm++;
}

void ddg_tm_free(ddg_surf *s)
{
    int i;
    for (i = 0; i < g_ntm; i++)
        if (g_tm[i].owner == s) {
            memmove(&g_tm[i], &g_tm[i + 1], (g_ntm - i - 1) * sizeof g_tm[0]);
            g_ntm--;
            break;
        }
    s->tex_resident = 0;
}

/* room for `bytes`, evicting the least recently used textures not used this
 * frame: the address, or ~0 when there is none even then */
FxU32 ddg_tm_alloc(ddg_surf *s, FxU32 bytes)
{
    FxU32 at = 0;
    if (!GL.open || g_ntm >= TM_MAX)
        return ~0u;
    while (!tm_find(bytes, &at)) {
        int i, victim = -1;
        DWORD oldest = 0xffffffffu;
        for (i = 0; i < g_ntm; i++)
            if (g_tm[i].owner->tex_used != GL.frame && g_tm[i].owner->tex_used < oldest) {
                oldest = g_tm[i].owner->tex_used;
                victim = i;
            }
        if (victim < 0)
            return ~0u;
        GL.evictions++;
        ddg_tm_free(g_tm[victim].owner);
    }
    tm_insert(at, at + bytes, s);
    return at;
}

/* ---- open / close -------------------------------------------------------------------------------- */

/* One context at w x h: ARGB 8888 first when asked (PIXEXT's grSstWinOpenExt,
 * as MesaFX opens a 32 bpp context), confirmed by the opened board's own
 * extension string - a Voodoo 3 or Banshee Glide is never left with an 8888
 * request - else 16 bpp. Sets GL.c32; 0 = Glide refused the mode. */
static GrContext_t open_ctx(HWND hwnd, DWORD w, DWORD h, int want32, DWORD *hz)
{
    typedef GrContext_t (FX_CALL *PFN_OpenExt)(FxU32, GrScreenResolution_t, GrScreenRefresh_t,
                                               GrColorFormat_t, GrOriginLocation_t, GrPixelFormat_t,
                                               int, int);
    GrScreenResolution_t res = res_of(w, h);
    GrScreenRefresh_t ref;
    GrContext_t ctx = 0;
    char envref[16];
    GL.c32 = 0;
    if (res == GR_RESOLUTION_NONE) {
        ddg_log("Glide open: %lux%lu is not a Glide resolution", (unsigned long)w, (unsigned long)h);
        return 0;
    }
    ref = refresh_of(w, h, hz);
    if (GetEnvironmentVariableA("FX_GLIDE_REFRESH", envref, sizeof envref))
        ddg_log("Glide open: FX_GLIDE_REFRESH=%s is set - Glide uses it, not the %lu Hz asked for", envref,
                (unsigned long)*hz);
    G.grSstSelect(0);
    if (want32) {
        PFN_OpenExt ext_open = (PFN_OpenExt)G.grGetProcAddress("grSstWinOpenExt");
        if (ext_open)
            ctx = ext_open((FxU32)hwnd, res, ref, GR_COLORFORMAT_ARGB, GR_ORIGIN_UPPER_LEFT, GR_PIXFMT_ARGB_8888,
                           2, 1);
        if (!ctx)
            ddg_log("color32: grSstWinOpenExt %s - opening 16 bpp", ext_open ? "FAILED" : "not exported");
        if (ctx) {
            const char *post = G.grGetString(GR_EXTENSION);
            if (post && strstr(post, " PIXEXT ")) {
                GL.c32 = 1;
            } else {
                ddg_log("color32: the board has no PIXEXT - reopening at 16 bpp");
                G.grSstWinClose(ctx);
                ctx = 0;
            }
        }
        if (!ctx) {
            g_mode_bpp = 16;            /* the 16 bpp open takes the 16 bpp list's rate */
            ref = refresh_of(w, h, hz);
        }
    }
    if (!ctx)
        ctx = G.grSstWinOpen((FxU32)hwnd, res, ref, GR_COLORFORMAT_ARGB, GR_ORIGIN_UPPER_LEFT, 2, 1);
    return ctx;
}

int ddg_glide_open(HWND hwnd, DWORD w, DWORD h)
{
    DWORD gw = w, gh = h;
    DWORD hz = 0;
    FxI32 v[2];
    const char *ext;
    if (!ddg_glide_load())
        return 0;
    /* the game's mode is already open (the primary's creation asks again):
     * keep it, at whatever render size it got */
    if (GL.open && GL.gw == gw && GL.gh == gh && GL.hwnd == hwnd)
        return 1;
    g_mode_bpp = (ddg_color32 && w == ddg_render_from_w && h == ddg_render_from_h) ? 32 : 16;
    /* render above the game's mode? Only the configured mode, only to a Glide
     * resolution the driver lists at 16 bpp (a CRT shows nothing it does not) */
    if (ddg_render_auto && w == ddg_render_from_w && h == ddg_render_from_h) {
        DWORD aw = 0, ah = 0;
        if (pick_auto(w, h, &aw, &ah)) {
            ddg_log("render auto: %lux%lu (the largest %lu:%lu mode the driver lists at >= min(85 Hz, the game mode's rate))",
                    (unsigned long)aw, (unsigned long)ah, (unsigned long)w, (unsigned long)h);
            w = aw;
            h = ah;
        } else {
            ddg_log("render auto: no larger same-aspect mode at the refresh floor - drawing at the game's %lux%lu",
                    (unsigned long)w, (unsigned long)h);
        }
    } else if (ddg_render_w && w == ddg_render_from_w && h == ddg_render_from_h &&
        (ddg_render_w != w || ddg_render_h != h)) {
        if (res_of(ddg_render_w, ddg_render_h) == GR_RESOLUTION_NONE)
            ddg_log("render %lux%lu: not a Glide resolution - drawing at the game's %lux%lu",
                    (unsigned long)ddg_render_w, (unsigned long)ddg_render_h, (unsigned long)w,
                    (unsigned long)h);
        else if (!mode_listed(ddg_render_w, ddg_render_h))
            ddg_log("render %lux%lu: the driver does not list it at 16 bpp - drawing at the game's %lux%lu",
                    (unsigned long)ddg_render_w, (unsigned long)ddg_render_h, (unsigned long)w,
                    (unsigned long)h);
        else {
            w = ddg_render_w;
            h = ddg_render_h;
        }
    }
    if (GL.open)
        ddg_glide_close("mode change");
    if (!GL.inited) {
        G.grErrorSetCallback(glide_error);
        G.grGlideInit();
        GL.inited = 1;
    }
    {
        /* color32: the in-game mode (render_from) only - the menus stay 16 bpp */
        int want32 = ddg_color32 && gw == ddg_render_from_w && gh == ddg_render_from_h;
        GL.ctx = open_ctx(hwnd, w, h, want32, &hz);
        if (!GL.ctx && (w != gw || h != gh)) {
            /* Glide refused the render size: the game still gets its own mode */
            ddg_log("Glide open %lux%lu FAILED - opening the game's own %lux%lu", (unsigned long)w,
                    (unsigned long)h, (unsigned long)gw, (unsigned long)gh);
            w = gw;
            h = gh;
            GL.ctx = open_ctx(hwnd, w, h, want32, &hz);
        }
    }
    GL.zmax = GL.c32 ? 16777215.0f : 65535.0f;
    if (!GL.ctx) {
        ddg_log("Glide open %lux%lu@%lu: grSstWinOpen FAILED", (unsigned long)w, (unsigned long)h,
                (unsigned long)hz);
        return 0;
    }
    GL.open = 1;
    GL.hwnd = hwnd;
    GL.w = w;
    GL.h = h;
    GL.gw = gw;
    GL.gh = gh;
    GL.scaled = w != gw || h != gh;
    GL.sx = (float)w / (float)gw;
    GL.sy = (float)h / (float)gh;
    GL.hz = hz;
    GL.frame = 1;
    v[0] = 0;
    G.grGet(GR_NUM_TMU, 4, v);
    GL.ntmu = v[0];
    v[0] = 8;
    G.grGet(GR_TEXTURE_ALIGN, 4, v);
    GL.tex_align = v[0] > 0 ? (FxU32)v[0] : 8;
    ext = G.grGetString(GR_EXTENSION);
    GL.uma = ext && strstr(ext, " TEXUMA ") != NULL;
    if (GL.uma)
        G.grEnable(GR_TEXTURE_UMA_EXT);
    tm_reset();
    g_tm_lo = G.grTexMinAddress(GR_TMU0);
    g_tm_hi = G.grTexMaxAddress(GR_TMU0);
    G.grCoordinateSpace(GR_WINDOW_COORDS);
    G.grClipWindow(0, 0, w, h);
    G.grDepthBufferMode(GR_DEPTHBUFFER_DISABLE);
    G.grBufferClear(0, 0, GL.c32 ? 0xffffff : 0xffff);
    G.grBufferSwap(0);
    G.grBufferClear(0, 0, GL.c32 ? 0xffffff : 0xffff);
    ddg_glide_gamma(NULL);
    if (GL.scaled)
        ddg_log("Glide renders the game's %lux%lu at %lux%lu (x%.3f, x%.3f)", (unsigned long)gw,
                (unsigned long)gh, (unsigned long)w, (unsigned long)h, GL.sx, GL.sy);
    ddg_log("Glide OPEN %lux%lu@%luHz %s ctx %lx: %d TMU, UMA %s, align %lu, texture pool %lx..%lx "
            "(%lu KB); %s", (unsigned long)w, (unsigned long)h, (unsigned long)hz,
            GL.c32 ? "32 bpp" : "16 bpp",
            (unsigned long)GL.ctx, GL.ntmu, GL.uma ? "on" : "off", (unsigned long)GL.tex_align,
            (unsigned long)g_tm_lo, (unsigned long)g_tm_hi,
            (unsigned long)((g_tm_hi - g_tm_lo) >> 10), ext ? ext : "(no extension string)");
    return 1;
}

void ddg_glide_close(const char *why)
{
    if (!GL.open)
        return;
    ddg_log("Glide CLOSE (%s): %lu swaps, %lu draws, %lu triangles, %lu downloads (%lu KB), "
            "%lu evictions", why, (unsigned long)GL.swaps, (unsigned long)GL.draws,
            (unsigned long)GL.tris, (unsigned long)GL.downloads,
            (unsigned long)(GL.download_bytes >> 10), (unsigned long)GL.evictions);
    ddg_tex_forget_all();
    tm_reset();
    ddg_surf_drop_shadows();
    G.grSstWinClose(GL.ctx);
    GL.ctx = 0;
    GL.open = 0;
    GL.w = GL.h = GL.gw = GL.gh = 0;
    GL.scaled = 0;
    GL.c32 = 0;
    GL.sx = GL.sy = 1.0f;
    GL.swaps = GL.draws = GL.tris = GL.downloads = GL.evictions = 0;
    GL.download_bytes = 0;
}

/* ---- the frame, on request --------------------------------------------------------------------
 * A GDI screenshot of a fullscreen Glide session shows the desktop's memory,
 * not the frame. So, while the trigger file C:\\RETRO_AGENT\\ddglide.shot
 * exists (checked every 32 swaps: one GetFileAttributes), the finished back
 * buffer is read just before its swap and written as ddglide_NNN.bmp beside
 * the log (16-bit 565, bottom-up), and the trigger is deleted. */
void ddg_glide_snapshot(GrBuffer_t which)
{
    static int n;
    static const char trig[] = "C:\\RETRO_AGENT\\ddglide.shot";
    char path[64];
    BYTE *buf;
    DWORD w = GL.w, h = GL.h, bpp = GL.c32 ? 4 : 2, row = w * bpp, y, wr;
    HANDLE f;
    struct { BITMAPFILEHEADER f; BITMAPINFOHEADER i; DWORD m[3]; } __attribute__((packed)) hd;
    if (!GL.open || (which == GR_BUFFER_BACKBUFFER && (GL.swaps & 31)) ||
        GetFileAttributesA(trig) == INVALID_FILE_ATTRIBUTES)
        return;
    DeleteFileA(trig);
    buf = (BYTE *)HeapAlloc(GetProcessHeap(), 0, row * h);
    if (!buf)
        return;
    if (which == GR_BUFFER_FRONTBUFFER && !GL.c32) {
        /* a menu: the mirror holds the screen exactly (a front-buffer read in
         * 4-chip SLI returns squashed tiled bands) */
        DWORD mw = 0, mh = 0;
        const WORD *m = ddg_menu_mirror(&mw, &mh);
        if (m && mw == w && mh == h) {
            for (y = 0; y < h; y++)
                memcpy(buf + y * row, m + y * w, row);
            goto have_pixels;
        }
    }
    {
        /* through the read lock, as the game's own reads go: in SLI the owning
         * chip answers each line (grLfbReadRegion returned 4 squashed bands) */
        GrLfbInfo_t li;
        memset(&li, 0, sizeof li);
        li.size = sizeof li;
        if (!G.grLfbLock(GR_LFB_READ_ONLY, which, GR_LFBWRITEMODE_565, GR_ORIGIN_UPPER_LEFT, FXFALSE, &li)) {
            ddg_log("snapshot: read lock failed");
            HeapFree(GetProcessHeap(), 0, buf);
            return;
        }
        for (y = 0; y < h; y++)
            memcpy(buf + y * row, (const BYTE *)li.lfbPtr + y * li.strideInBytes, row);
        G.grLfbUnlock(GR_LFB_READ_ONLY, which);
    }
have_pixels:
    wsprintfA(path, "C:\\RETRO_AGENT\\ddglide_%03d.bmp", n++);
    memset(&hd, 0, sizeof hd);
    hd.f.bfType = 0x4d42;
    hd.f.bfOffBits = sizeof hd;
    hd.f.bfSize = sizeof hd + row * h;
    hd.i.biSize = sizeof hd.i;
    hd.i.biWidth = (LONG)w;
    hd.i.biHeight = (LONG)h;
    hd.i.biPlanes = 1;
    hd.i.biBitCount = (WORD)(bpp * 8);
    hd.i.biCompression = BI_BITFIELDS;
    hd.m[0] = GL.c32 ? 0x00ff0000 : 0xf800;
    hd.m[1] = GL.c32 ? 0x0000ff00 : 0x07e0;
    hd.m[2] = GL.c32 ? 0x000000ff : 0x001f;
    f = CreateFileA(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f != INVALID_HANDLE_VALUE) {
        WriteFile(f, &hd, sizeof hd, &wr, NULL);
        for (y = h; y-- > 0;)
            WriteFile(f, buf + y * row, row, &wr, NULL);
        CloseHandle(f);
        ddg_log("snapshot: %s (%s buffer %lux%lu, frame %lu)", path,
                which == GR_BUFFER_FRONTBUFFER ? "front" : "back", (unsigned long)w, (unsigned long)h,
                (unsigned long)GL.swaps);
    }
    HeapFree(GetProcessHeap(), 0, buf);
}

/* ---- gamma -------------------------------------------------------------------------------------
 * IDirectDrawGammaControl (SS2's brightness): the 256-entry 16-bit ramp, cut
 * to the entries Glide's table has (GR_GAMMA_TABLE_ENTRIES) as 8-bit values.
 * Kept, and loaded again after every reopen: a mode change reloads the CLUT. */
static DDGAMMARAMP g_ramp;
static int g_have_ramp;

void ddg_glide_gamma(const DDGAMMARAMP *r)
{
    static FxU32 rr[256], gg[256], bb[256];
    FxI32 n = 256;
    int i;
    if (r) {
        g_ramp = *r;
        g_have_ramp = 1;
    }
    if (!g_have_ramp || !GL.open)
        return;
    G.grGet(GR_GAMMA_TABLE_ENTRIES, 4, &n);
    if (n <= 0 || n > 256)
        n = 256;
    for (i = 0; i < n; i++) {
        int k = i * 256 / n;
        rr[i] = g_ramp.red[k] >> 8;
        gg[i] = g_ramp.green[k] >> 8;
        bb[i] = g_ramp.blue[k] >> 8;
    }
    G.grLoadGammaTable((FxU32)n, rr, gg, bb);
    DDG_LOGN(8, "gamma: %d entries loaded (red %u..%u)", (int)n, (unsigned)rr[0], (unsigned)rr[n - 1]);
}
