/*
** v2dither.c - draw one fixed scene through ANY Glide 2 or Glide 3 DLL on a Voodoo 2 and read
** every frame back, so 3dfx's own Glide and ours can be compared pixel for pixel.
**
** MIT licence. retro-agent, Voodoo 2 lane (clean-room stack), written 2026-12-22 for .243
** (Compaq Deskpro 2000, P54C 166, Windows 98 SE, Voodoo 2 12 MB). No Glide header and no 3dfx
** code: the entry points are found with GetProcAddress by their stdcall-decorated names (3dfx's
** DLLs export _grFoo@N, ours export both grFoo@N and _grFoo@N) and the few constants used are
** the documented Glide API values, written out below.
**
**   V2DITH <2|3> <tag>
**
** loads glide2x.dll (2) or glide3x.dll (3) the normal way - beside the exe first, then SYSTEM -
** opens 640x480 (Glide 2 with hWnd 0; Glide 3, which refuses 0, with a hidden window of its own)
** and writes beside the exe:
**   <tag>.LOG       which DLL loaded (path and size), the environment the Glide can read, every
**                   call's result, and "done" last
**   <tag><n>.RAW    scene n: a 32-byte header + 640x480 RGB 565 as grLfbReadRegion returns the
**                   back buffer
**
** Scenes (each: clear to black, draw, finish, read the back buffer; nothing is ever swapped):
**   0  no grDitherMode call at all - the DLL's own default after grSstWinOpen
**   1  grDitherMode(GR_DITHER_4x4)
**   2  grDitherMode(GR_DITHER_2x2)
**   3  grDitherMode(GR_DITHER_DISABLE)
**   4  GR_DITHER_4x4 again           (a control: must equal scene 1)
**   5  GR_DITHER_2x2, called again after every blend-function change (must equal scene 2
**      unless the DLL's grAlphaBlendFunction touches the dither bits)
**
** The scene: 128x128 tiles (128x64 in the last row) - a flat ladder of the 256 grey levels, Gouraud
** gradients fast and slow, and over gradients the blends games use: SRC_ALPHA/ONE_MINUS_SRC_ALPHA
** at several alphas, ONE/ONE "glows" stacked 2 to 16 deep, SRC_ALPHA/ONE, DST_COLOR/ZERO, ONE/
** ONE_MINUS_SRC_ALPHA, ONE_MINUS_DST_COLOR/ZERO, and blends that leave the destination unchanged
** in exact arithmetic (ZERO/ONE, alpha 0, adding black) repeated 8 times - those read the 16-bit
** destination back 8 times and show what the DLL's dither settings do to it.
** EXACT INPUTS: every vertex sits on an integer pixel and every colour slope is an integer over a
** power of two - so no Glide's triangle setup has a rounding to disagree on, and the frames can
** differ only where the DLLs program the chip differently. (On .243 ours equals 3dfx's bit for bit
** wherever the two write the same dither bits: results/dither1222.)
**
** Deterministic: no timer, no random. No C runtime: kernel32 + user32 (wsprintfA) only.
** Built for a P54C by build.sh (no CMOV, MMX, SSE, FCOMI).
*/
#include <windows.h>
#include <stdarg.h>

#define W 640
#define H 480

/* ---- the Glide API values used (glide.h of the Glide 2.x and 3.x SDKs) ------------------- */
#define GR_RESOLUTION_640x480 0x7
#define GR_REFRESH_60Hz       0x0
#define GR_COLORFORMAT_ARGB   0x0
#define GR_ORIGIN_UPPER_LEFT  0x0
#define GR_BUFFER_BACKBUFFER  0x1
#define GR_DITHER_DISABLE     0x0
#define GR_DITHER_2x2         0x1
#define GR_DITHER_4x4         0x2
#define GR_COMBINE_FUNCTION_LOCAL 0x1
#define GR_COMBINE_FACTOR_NONE    0x0
#define GR_COMBINE_LOCAL_ITERATED 0x0
#define GR_COMBINE_OTHER_NONE     0x2
#define GR_CMP_ALWAYS         0x7
#define B_ZERO   0x0
#define B_SA     0x1      /* GR_BLEND_SRC_ALPHA */
#define B_DC     0x2      /* GR_BLEND_DST_COLOR (as a source factor) */
#define B_ONE    0x4
#define B_OMSA   0x5      /* GR_BLEND_ONE_MINUS_SRC_ALPHA */
#define B_OMDC   0x6      /* GR_BLEND_ONE_MINUS_DST_COLOR (as a source factor) */
#define GR_PARAM_XY      0x01   /* Glide 3 grVertexLayout */
#define GR_PARAM_A       0x10
#define GR_PARAM_RGB     0x20
#define GR_PARAM_ENABLE  0x01
#define GR_VERSION       0xa4   /* Glide 3 grGetString */

/* Glide 2's GrVertex (x, y, z, r, g, b, ooz, a, oow, then 3 TMUs of s/w t/w 1/w). Glide 3 is
** told the same layout with grVertexLayout: XY at 0, RGB at 12, A at 28. */
typedef struct { float x, y, z, r, g, b, ooz, a, oow, tmu[9]; } Vtx;

typedef void  (__stdcall *fv0)(void);
typedef int   (__stdcall *fi1)(int);
typedef void  (__stdcall *fv1)(int);
typedef void  (__stdcall *fv2)(int, int);
typedef void  (__stdcall *fv3)(int, int, int);
typedef void  (__stdcall *fv4)(int, int, int, int);
typedef void  (__stdcall *fv5)(int, int, int, int, int);
typedef int   (__stdcall *fptr)(void *);
typedef void  (__stdcall *fvptr)(char *);
typedef const char *(__stdcall *fstr)(int);
typedef unsigned long (__stdcall *fopen7)(unsigned long, int, int, int, int, int, int);
typedef void  (__stdcall *ftri)(const void *, const void *, const void *);
typedef int   (__stdcall *fread7)(int, unsigned long, unsigned long, unsigned long, unsigned long,
                                  unsigned long, void *);

static struct {
    fv0 init, shut, idle, fin, close2;
    fv1 close3;
    fptr query;
    fi1 sel;
    fopen7 open;
    ftri tri;
    fv5 ccomb, acomb;
    fv4 blendf, clip;
    fv1 dither, dbmode, dmask, cull, atest, fog, chroma;
    fv3 clear, vlayout;
    fread7 read;
    fvptr version2;
    fstr string3;
} G;

static int api;                 /* 2 or 3 */
static HMODULE glide;
static HANDLE logf;
static char dir[MAX_PATH], tag[16];
static unsigned short *px;
static int g_dither = -1, g_redither;  /* the scene's grDitherMode argument; re-call it per blend */
static char hwbuf[8192];               /* GrHwConfiguration, generously sized */

static void lg(const char *fmt, ...)
{
    char line[600];
    DWORD n;
    int k;
    va_list ap;
    va_start(ap, fmt);
    k = wvsprintfA(line, fmt, ap);
    va_end(ap);
    if (k < 0) k = 0;
    if (k > (int)sizeof line - 3) k = sizeof line - 3;
    line[k++] = '\r';
    line[k++] = '\n';
    WriteFile(logf, line, (DWORD)k, &n, NULL);
    FlushFileBuffers(logf);
}

static void *sym(const char *name)
{
    FARPROC p = GetProcAddress(glide, name);
    if (!p) lg("MISSING %s", name);
    return (void *)p;
}

static void env(const char *name)
{
    char v[128];
    DWORD n = GetEnvironmentVariableA(name, v, sizeof v);
    if (n && n < sizeof v) lg("env %s=%s", name, v);
    else lg("env %s (unset)", name);
}

/* ---- drawing ------------------------------------------------------------------------------- */
static void put(Vtx *v, float x, float y, const float c[4])
{
    int i;
    for (i = 0; i < 9; i++) v->tmu[i] = 0.0f;
    v->x = x; v->y = y; v->z = 0.0f;
    v->r = c[0]; v->g = c[1]; v->b = c[2]; v->a = c[3];
    v->ooz = 0.0f; v->oow = 1.0f;
}

/* colour at (x, y) of the plane c0 + dx*(x-x0) + dy*(y-y0) */
static void at(float out[4], const float c0[4], const float dx[4], const float dy[4], int ox, int oy)
{
    int i;
    for (i = 0; i < 4; i++) out[i] = c0[i] + dx[i] * (float)ox + dy[i] * (float)oy;
}

/* a w x h rectangle at (x0, y0) as two triangles, colour linear in x and y */
static void rect(int x0, int y0, int w, int h, const float c0[4], const float dx[4], const float dy[4])
{
    Vtx tl, tr, br, bl;
    float c[4];
    at(c, c0, dx, dy, 0, 0); put(&tl, (float)x0, (float)y0, c);
    at(c, c0, dx, dy, w, 0); put(&tr, (float)(x0 + w), (float)y0, c);
    at(c, c0, dx, dy, w, h); put(&br, (float)(x0 + w), (float)(y0 + h), c);
    at(c, c0, dx, dy, 0, h); put(&bl, (float)x0, (float)(y0 + h), c);
    G.tri(&tl, &tr, &br);
    G.tri(&tl, &br, &bl);
}

static const float Z4[4] = { 0, 0, 0, 0 };

static void flat(int x0, int y0, int w, int h, float r, float g, float b, float a)
{
    float c[4];
    c[0] = r; c[1] = g; c[2] = b; c[3] = a;
    rect(x0, y0, w, h, c, Z4, Z4);
}

/* a pyramid: colour k at the centre, black at the four corners - four planar triangles */
static void pyramid(int x0, int y0, int w, int h, float kr, float kg, float kb)
{
    Vtx c, tl, tr, br, bl;
    float k[4], z[4] = { 0, 0, 0, 255 };
    k[0] = kr; k[1] = kg; k[2] = kb; k[3] = 255;
    put(&c, (float)(x0 + w / 2), (float)(y0 + h / 2), k);
    put(&tl, (float)x0, (float)y0, z);
    put(&tr, (float)(x0 + w), (float)y0, z);
    put(&br, (float)(x0 + w), (float)(y0 + h), z);
    put(&bl, (float)x0, (float)(y0 + h), z);
    G.tri(&c, &tl, &tr);
    G.tri(&c, &tr, &br);
    G.tri(&c, &br, &bl);
    G.tri(&c, &bl, &tl);
}

static void blend(int sf, int df)
{
    G.blendf(sf, df, B_ONE, B_ZERO);
    if (g_redither && g_dither >= 0) G.dither(g_dither);
}

/* the gradients, each with a power-of-two run: 255/128, 255/64, 191/128, 127/128, 1/4, 1/16 */
static void grad_fast(int x0, int y0, int h)          /* r up in x, g up in y, b down in x */
{
    float c0[4] = { 0, 0, 255, 255 }, dx[4], dy[4];
    dx[0] = 255.0f / 128.0f; dx[1] = 0; dx[2] = -255.0f / 128.0f; dx[3] = 0;
    dy[0] = 0; dy[1] = 255.0f / (float)h; dy[2] = 0; dy[3] = 0;
    rect(x0, y0, 128, h, c0, dx, dy);
}

static void grey_x(int x0, int y0, int h, float v0, float slope)
{
    float c0[4], dx[4];
    c0[0] = c0[1] = c0[2] = v0; c0[3] = 255;
    dx[0] = dx[1] = dx[2] = slope; dx[3] = 0;
    rect(x0, y0, 128, h, c0, dx, Z4);
}

static void draw_scene(void)
{
    int i, j;
    float c0[4], dx[4], dy[4];

    blend(B_ONE, B_ZERO);
    /* row 0 ------------------------------------------------------------------ */
    for (i = 0; i < 16; i++)                     /* (0,0) the 256 grey levels, 8x8 each */
        for (j = 0; j < 16; j++) {
            float v = (float)(i * 16 + j);
            flat(j * 8, i * 8, 8, 8, v, v, v, 255);
        }
    grad_fast(128, 0, 128);                      /* (128,0) */
    grey_x(256, 0, 128, 96, 0.25f);              /* (256,0) slow: 96 -> 128 */
    c0[0] = 200; c0[1] = 100; c0[2] = 30; c0[3] = 255;
    dy[0] = dy[1] = dy[2] = 0.25f; dy[3] = 0;
    rect(384, 0, 128, 128, c0, Z4, dy);          /* (384,0) slow in y */
    grad_fast(512, 0, 128);                      /* (512,0) = (128,0) + 8 x ZERO/ONE */
    blend(B_ZERO, B_ONE);
    for (i = 0; i < 8; i++) flat(512, 0, 128, 128, 255, 255, 255, 255);

    /* row 1 ------------------------------------------------------------------ */
    blend(B_ONE, B_ZERO);
    grey_x(0, 128, 128, 32, 1.0f);               /* (0,128) alpha 32/96/160/224 quadrants */
    blend(B_SA, B_OMSA);
    flat(0, 128, 64, 64, 255, 128, 0, 32);
    flat(64, 128, 64, 64, 255, 128, 0, 96);
    flat(0, 192, 64, 64, 255, 128, 0, 160);
    flat(64, 192, 64, 64, 255, 128, 0, 224);
    blend(B_ONE, B_ZERO);
    grad_fast(128, 128, 128);                    /* (128,128) alpha 0 -> 255 down the tile */
    blend(B_SA, B_OMSA);
    c0[0] = 0; c0[1] = 64; c0[2] = 255; c0[3] = 0;
    dy[0] = dy[1] = dy[2] = 0; dy[3] = 255.0f / 128.0f;
    rect(128, 128, 128, 128, c0, Z4, dy);
    blend(B_ONE, B_ZERO);
    grey_x(256, 128, 128, 16, 0.25f);            /* (256,128) a glow, ONE/ONE x 6 */
    blend(B_ONE, B_ONE);
    for (i = 0; i < 6; i++) pyramid(256, 128, 128, 128, 40, 36, 32);
    blend(B_ONE, B_ZERO);
    grey_x(384, 128, 128, 0, 0.25f);             /* (384,128) SRC_ALPHA/ONE x 3 */
    blend(B_SA, B_ONE);
    c0[0] = 255; c0[1] = 200; c0[2] = 128; c0[3] = 0;
    dx[0] = dx[1] = dx[2] = 0; dx[3] = 0.75f;
    for (i = 0; i < 3; i++) rect(384, 128, 128, 128, c0, dx, Z4);
    blend(B_ONE, B_ZERO);
    grad_fast(512, 128, 128);                    /* (512,128) DST_COLOR/ZERO: a lightmap */
    blend(B_DC, B_ZERO);
    grey_x(512, 128, 128, 64, 191.0f / 128.0f);

    /* row 2 ------------------------------------------------------------------ */
    blend(B_ONE, B_ZERO);
    grey_x(0, 256, 128, 96, 0.25f);              /* (0,256) = (256,0) + 8 x alpha 0 */
    blend(B_SA, B_OMSA);
    for (i = 0; i < 8; i++) flat(0, 256, 128, 128, 255, 0, 255, 0);
    blend(B_ONE, B_ZERO);
    grad_fast(128, 256, 128);                    /* (128,256) = (128,0) + 8 x ONE/ONE black */
    blend(B_ONE, B_ONE);
    for (i = 0; i < 8; i++) flat(128, 256, 128, 128, 0, 0, 0, 255);
    blend(B_ONE, B_ZERO);
    grey_x(256, 256, 128, 64, 1.0f);             /* (256,256) four alpha-96 layers */
    blend(B_SA, B_OMSA);
    flat(256, 256, 64, 64, 255, 64, 64, 96);
    flat(288, 288, 64, 64, 64, 255, 64, 96);
    flat(320, 320, 64, 64, 64, 64, 255, 96);
    flat(272, 304, 64, 64, 255, 255, 255, 96);
    blend(B_ONE, B_ZERO);
    c0[0] = 200; c0[1] = 100; c0[2] = 30; c0[3] = 255;   /* (384,256) DST_COLOR/ZERO x 2 */
    dy[0] = dy[1] = dy[2] = 0.25f; dy[3] = 0;
    rect(384, 256, 128, 128, c0, Z4, dy);
    blend(B_DC, B_ZERO);
    c0[0] = c0[1] = c0[2] = 128; c0[3] = 255;
    dy[0] = dy[1] = dy[2] = 127.0f / 128.0f; dy[3] = 0;
    for (i = 0; i < 2; i++) rect(384, 256, 128, 128, c0, Z4, dy);
    blend(B_ONE, B_ZERO);
    grad_fast(512, 256, 128);                    /* (512,256) ONE/ONE_MINUS_SRC_ALPHA */
    blend(B_ONE, B_OMSA);
    flat(512, 256, 128, 128, 64, 64, 64, 128);

    /* row 3: 128x64 ---------------------------------------------------------- */
    for (i = 0; i < 4; i++) {                    /* glows 2, 4, 8, 16 deep, same total */
        static const int n[4] = { 2, 4, 8, 16 };
        float k = (float)(96 / n[i]);
        blend(B_ONE, B_ZERO);
        grey_x(128 * i, 384, 64, 8, 0.0625f);
        blend(B_ONE, B_ONE);
        for (j = 0; j < n[i]; j++) pyramid(128 * i, 384, 128, 64, k, k, k);
    }
    blend(B_ONE, B_ZERO);
    grad_fast(512, 384, 64);                     /* (512,384) ONE_MINUS_DST_COLOR/ZERO */
    blend(B_OMDC, B_ZERO);
    flat(512, 384, 128, 64, 255, 255, 255, 255);
}

/* ---- output -------------------------------------------------------------------------------- */
static void p32(unsigned char *b, unsigned long v)
{
    b[0] = (unsigned char)v; b[1] = (unsigned char)(v >> 8);
    b[2] = (unsigned char)(v >> 16); b[3] = (unsigned char)(v >> 24);
}

static unsigned long fnv(const unsigned char *p, unsigned long n)
{
    unsigned long h = 2166136261UL;
    while (n--) { h ^= *p++; h *= 16777619UL; }
    return h;
}

static void scene(int n, int dither, int redither)
{
    char path[MAX_PATH + 32];
    unsigned char hdr[32];
    HANDLE f;
    DWORD wr;
    int ok, i;
    unsigned long sum;

    G.clear(0, 0, 0);
    g_dither = dither;
    g_redither = redither;
    if (dither >= 0) G.dither(dither);
    draw_scene();
    if (api == 2) G.idle(); else G.fin();      /* the chip has finished the frame */
    for (i = 0; i < W * H; i++) px[i] = 0;
    ok = G.read(GR_BUFFER_BACKBUFFER, 0, 0, W, H, W * 2, px);
    sum = fnv((const unsigned char *)px, (unsigned long)W * H * 2);
    for (i = 0; i < 32; i++) hdr[i] = 0;
    hdr[0] = 'V'; hdr[1] = '2'; hdr[2] = 'D'; hdr[3] = '1';
    p32(hdr + 4, (unsigned long)api);
    p32(hdr + 8, (unsigned long)n);
    p32(hdr + 12, (unsigned long)dither);       /* 0xffffffff = no grDitherMode call */
    p32(hdr + 16, W);
    p32(hdr + 20, H);
    p32(hdr + 24, (unsigned long)(ok != 0) | ((unsigned long)redither << 1));
    p32(hdr + 28, sum);
    wsprintfA(path, "%s\\%s%d.RAW", dir, tag, n);
    f = CreateFileA(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f == INVALID_HANDLE_VALUE) { lg("scene %d: cannot create %s", n, path); return; }
    i = WriteFile(f, hdr, 32, &wr, NULL) && wr == 32 &&
        WriteFile(f, px, W * H * 2, &wr, NULL) && wr == W * H * 2;
    CloseHandle(f);
    lg("scene %d dither=%d redither=%d read=%d fnv=%08lx file=%s write=%s", n, dither, redither, ok,
       sum, path, i ? "ok" : "FAILED");
}

static int arg_next(const char **s, char *out, int max)
{
    int n = 0;
    while (**s == ' ' || **s == '\t') (*s)++;
    if (!**s) return 0;
    if (**s == '"') { (*s)++; while (**s && **s != '"') { if (n < max - 1) out[n++] = **s; (*s)++; } if (**s) (*s)++; }
    else while (**s && **s != ' ' && **s != '\t') { if (n < max - 1) out[n++] = **s; (*s)++; }
    out[n] = 0;
    return 1;
}

void WINAPI _start(void)
{
    const char *cl = GetCommandLineA();
    char a[MAX_PATH], path[MAX_PATH + 32], mod[MAX_PATH];
    unsigned long ctx = 0;
    HWND wnd = NULL;
    char *p;

    GetModuleFileNameA(NULL, dir, sizeof dir);
    for (p = dir + lstrlenA(dir); p > dir && p[-1] != '\\'; p--) ;
    if (p > dir) p[-1] = 0;
    arg_next(&cl, a, sizeof a);                  /* the exe */
    api = arg_next(&cl, a, sizeof a) && a[0] == '3' ? 3 : 2;
    if (!arg_next(&cl, tag, 7)) lstrcpyA(tag, "OUT");
    wsprintfA(path, "%s\\%s.LOG", dir, tag);
    logf = CreateFileA(path, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (logf == INVALID_HANDLE_VALUE) ExitProcess(9);
    lg("v2dither 1 api=%d tag=%s dir=%s", api, tag, dir);
    env("FX_GLIDE_NO_SPLASH");
    env("SSTH3_ALPHADITHERMODE");
    env("FX_GLIDE_NO_DITHER_SUB");
    env("FX_GLIDE_ALLOC_COLOR");
    env("FX_GLIDE_ALLOC_AUX");
    glide = LoadLibraryA(api == 3 ? "glide3x.dll" : "glide2x.dll");
    if (!glide) { lg("FAIL: LoadLibrary glide%dx.dll error %lu", api, GetLastError()); ExitProcess(2); }
    mod[0] = 0;
    GetModuleFileNameA(glide, mod, sizeof mod);
    {
        HANDLE h = CreateFileA(mod, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING,
                               FILE_ATTRIBUTE_NORMAL, NULL);
        DWORD sz = h != INVALID_HANDLE_VALUE ? GetFileSize(h, NULL) : 0xffffffffUL;
        if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
        lg("module %s size=%lu", mod, (unsigned long)sz);
    }
    G.init   = (fv0)sym("_grGlideInit@0");
    G.shut   = (fv0)sym("_grGlideShutdown@0");
    G.sel    = (fi1)sym("_grSstSelect@4");
    G.open   = (fopen7)sym("_grSstWinOpen@28");
    G.tri    = (ftri)sym("_grDrawTriangle@12");
    G.ccomb  = (fv5)sym("_grColorCombine@20");
    G.acomb  = (fv5)sym("_grAlphaCombine@20");
    G.blendf = (fv4)sym("_grAlphaBlendFunction@16");
    G.clip   = (fv4)sym("_grClipWindow@16");
    G.dither = (fv1)sym("_grDitherMode@4");
    G.dbmode = (fv1)sym("_grDepthBufferMode@4");
    G.dmask  = (fv1)sym("_grDepthMask@4");
    G.cull   = (fv1)sym("_grCullMode@4");
    G.atest  = (fv1)sym("_grAlphaTestFunction@4");
    G.fog    = (fv1)sym("_grFogMode@4");
    G.chroma = (fv1)sym("_grChromakeyMode@4");
    G.clear  = (fv3)sym("_grBufferClear@12");
    G.read   = (fread7)sym("_grLfbReadRegion@28");
    if (api == 2) {
        G.query    = (fptr)sym("_grSstQueryHardware@4");
        G.idle     = (fv0)sym("_grSstIdle@0");
        G.close2   = (fv0)sym("_grSstWinClose@0");
        G.version2 = (fvptr)sym("_grGlideGetVersion@4");
    } else {
        G.vlayout = (fv3)sym("_grVertexLayout@12");
        G.fin     = (fv0)sym("_grFinish@0");
        G.close3  = (fv1)sym("_grSstWinClose@4");
        G.string3 = (fstr)sym("_grGetString@4");
    }
    if (!G.init || !G.shut || !G.sel || !G.open || !G.tri || !G.ccomb || !G.acomb || !G.blendf ||
        !G.clip || !G.dither || !G.dbmode || !G.dmask || !G.cull || !G.atest || !G.fog || !G.chroma ||
        !G.clear || !G.read ||
        (api == 2 && (!G.query || !G.idle || !G.close2 || !G.version2)) ||
        (api == 3 && (!G.vlayout || !G.fin || !G.close3 || !G.string3))) {
        lg("FAIL: an entry point is missing");
        ExitProcess(3);
    }
    if (api == 2) {
        char v[96];
        v[0] = 0;
        G.version2(v);
        v[80] = 0;
        lg("grGlideGetVersion %s", v);
    }
    G.init();
    if (api == 2) {
        int *hw = (int *)hwbuf;
        if (!G.query(hwbuf)) { lg("FAIL: grSstQueryHardware found no board"); G.shut(); ExitProcess(4); }
        /* num_sst, then SSTs[0]: type, fbRam, fbiRev, nTexelfx, sliDetect, tmuRev0, tmuRam0, ... */
        lg("hw num_sst=%d type=%d fbRam=%d fbiRev=%d nTexelfx=%d sli=%d tmu0=%d/%d tmu1=%d/%d",
           hw[0], hw[1], hw[2], hw[3], hw[4], hw[5], hw[6], hw[7], hw[8], hw[9]);
    }
    G.sel(0);
    if (api == 3) {
        /* Glide 3's grSstWinOpen refuses hWnd 0 with a modal "need to use a valid window handle"
        ** (3dfx's and ours alike); on a Voodoo 2 it only checks that the handle is not 0, so a
        ** hidden window that never shows is enough. Glide 2 keeps 0, as every Glide 2 run did. */
        wnd = CreateWindowExA(0, "STATIC", "v2dither", WS_POPUP, 0, 0, 16, 16, NULL, NULL,
                              GetModuleHandleA(NULL), NULL);
        lg("window %08lx", (unsigned long)(ULONG_PTR)wnd);
        if (!wnd) { lg("FAIL: CreateWindowEx error %lu", GetLastError()); G.shut(); ExitProcess(7); }
    }
    ctx = G.open((unsigned long)(ULONG_PTR)wnd, GR_RESOLUTION_640x480, GR_REFRESH_60Hz, GR_COLORFORMAT_ARGB,
                 GR_ORIGIN_UPPER_LEFT, 2, 1);
    lg("grSstWinOpen 640x480 60Hz 2 colour + 1 aux -> %lu", ctx);
    if (!ctx) { lg("FAIL: grSstWinOpen refused"); G.shut(); ExitProcess(5); }
    if (api == 3) {
        const char *s = G.string3(GR_VERSION);
        lg("grGetString(GR_VERSION) %s", s ? s : "(null)");
        G.vlayout(GR_PARAM_XY, 0, GR_PARAM_ENABLE);
        G.vlayout(GR_PARAM_RGB, 12, GR_PARAM_ENABLE);
        G.vlayout(GR_PARAM_A, 28, GR_PARAM_ENABLE);
    }
    px = (unsigned short *)VirtualAlloc(NULL, W * H * 2, MEM_COMMIT, PAGE_READWRITE);
    if (!px) { lg("FAIL: no memory"); ExitProcess(6); }
    /* the state every scene shares - all of it the API's documented defaults, set explicitly */
    G.dbmode(0);
    G.dmask(0);
    G.cull(0);
    G.atest(GR_CMP_ALWAYS);
    G.fog(0);
    G.chroma(0);
    G.clip(0, 0, W, H);
    G.ccomb(GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE, GR_COMBINE_LOCAL_ITERATED, GR_COMBINE_OTHER_NONE, 0);
    G.acomb(GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE, GR_COMBINE_LOCAL_ITERATED, GR_COMBINE_OTHER_NONE, 0);
    scene(0, -1, 0);
    scene(1, GR_DITHER_4x4, 0);
    scene(2, GR_DITHER_2x2, 0);
    scene(3, GR_DITHER_DISABLE, 0);
    scene(4, GR_DITHER_4x4, 0);
    scene(5, GR_DITHER_2x2, 1);
    if (api == 2) G.close2(); else G.close3(ctx);
    G.shut();
    if (wnd) DestroyWindow(wnd);
    lg("closed");
    lg("done");
    CloseHandle(logf);
    ExitProcess(0);
}
