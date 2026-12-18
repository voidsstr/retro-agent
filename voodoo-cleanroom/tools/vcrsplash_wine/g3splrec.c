/* g3splrec.c - a RECORDING fake glide3x.dll for the off-box splash test.
 *
 * It exports the Glide 3 entry points 3dfxspl3.dll calls (stdcall, so
 * --add-stdcall-alias gives name@N and name; the plugin asks for _name@N
 * first, as gsst.c's era DLLs export), keeps a fake GrState those setters
 * change, and drives the plugin EXACTLY as our h5 gsst.c doSplash() and
 * gsplash.c grSplash() do: LoadLibrary("3dfxspl3.dll"), GetProcAddress of the
 * four decorated names, initProc inside grGlideGetState/SetState, then
 * grSplash -> splashProc inside grGlideGetState/SetState; grSstWinClose's
 * shutdown + FreeLibrary. Every Glide call made while the plugin runs is
 * checked against the state the splash needs (XY@0, RGB@8, nothing else on;
 * iterated colour; no depth, no blending; back buffer; the full-screen clip)
 * and every vertex against the screen. Nothing here is a Voodoo.
 */
#include <windows.h>
#include <stdio.h>
#include <string.h>

typedef unsigned long FxU32; typedef long FxI32; typedef long FxBool;

typedef struct {
    FxI32 lay_off[0x60]; FxU32 lay_on[0x60];
    FxI32 cc[5], ac[5];
    FxBool depth_mask; FxI32 depth_func, depth_mode, blend_src, fog, chroma, atest;
    FxBool cmask_rgb, cmask_a;
    FxI32 cull, coords, origin, renderbuf;
    FxU32 clip[4];
} fstate;

static fstate S;
enum { PH_NONE, PH_INIT, PH_SPLASH };
static int phase;
static int sw, sh;
/* counters for the current open */
static int c_init_calls, c_draw, c_swap, c_clear, c_bad_state, c_bad_vert, c_other;
static int c_final_clear_full;     /* clears with depth 0xFFFFFFFF */
static char last_ops[64]; static int nlast;
static char first_bad[160];

static void op(char c) { if (phase == PH_INIT) c_init_calls++; if (nlast < 63) last_ops[nlast++] = c; else { memmove(last_ops, last_ops + 1, 62); last_ops[62] = c; } last_ops[63] = 0; }
static void bad(const char *why) { c_bad_state++; if (!first_bad[0]) lstrcpynA(first_bad, why, sizeof first_bad); }

static void default_state(void)
{
    int i;
    memset(&S, 0, sizeof S);
    for (i = 0; i < 0x60; i++) S.lay_off[i] = -1;
    /* a game-like state the splash must override and Glide must put back */
    S.lay_on[0x01] = 1; S.lay_off[0x01] = 0;
    S.lay_on[0x02] = 1; S.lay_off[0x02] = 8;      /* Z */
    S.lay_on[0x40] = 1; S.lay_off[0x40] = 16;     /* ST0 */
    S.lay_on[0x20] = 1; S.lay_off[0x20] = 24;     /* RGB elsewhere */
    S.cc[0] = 3; S.cc[3] = 1;                     /* texture-ish combine */
    S.depth_mask = 1; S.depth_mode = 1; S.depth_func = 1; S.blend_src = 9; S.fog = 1; S.chroma = 1; S.atest = 3;
    S.cmask_rgb = 1; S.cmask_a = 1; S.cull = 2; S.coords = 1; S.origin = 1; S.renderbuf = 0;
    S.clip[0] = 10; S.clip[1] = 10; S.clip[2] = 20; S.clip[3] = 20;
}

#define EXP __declspec(dllexport)
EXP void __stdcall grVertexLayout(FxU32 p, FxI32 off, FxU32 mode) { op('L'); if (p < 0x60) { S.lay_on[p] = mode; S.lay_off[p] = off; } }
EXP void __stdcall grColorCombine(FxI32 a, FxI32 b, FxI32 c, FxI32 d, FxBool e) { op('c'); S.cc[0]=a; S.cc[1]=b; S.cc[2]=c; S.cc[3]=d; S.cc[4]=e; }
EXP void __stdcall grAlphaCombine(FxI32 a, FxI32 b, FxI32 c, FxI32 d, FxBool e) { op('a'); S.ac[0]=a; S.ac[1]=b; S.ac[2]=c; S.ac[3]=d; S.ac[4]=e; }
EXP void __stdcall grDisableAllEffects(void) { op('E'); S.blend_src = 4; S.atest = 7; S.chroma = 0; S.depth_mode = 0; S.fog = 0; }
EXP void __stdcall grDepthMask(FxBool m) { op('m'); S.depth_mask = m; }
EXP void __stdcall grDepthBufferFunction(FxI32 f) { op('f'); S.depth_func = f; }
EXP void __stdcall grColorMask(FxBool r, FxBool a) { op('k'); S.cmask_rgb = r; S.cmask_a = a; }
EXP void __stdcall grCullMode(FxI32 m) { op('u'); S.cull = m; }
EXP void __stdcall grCoordinateSpace(FxI32 m) { op('o'); S.coords = m; }
EXP void __stdcall grSstOrigin(FxI32 m) { op('O'); S.origin = m; }
EXP void __stdcall grClipWindow(FxU32 a, FxU32 b, FxU32 c, FxU32 d) { op('W'); S.clip[0]=a; S.clip[1]=b; S.clip[2]=c; S.clip[3]=d; }
EXP void __stdcall grRenderBuffer(FxI32 b) { op('R'); S.renderbuf = b; }
EXP void __stdcall grBufferClear(FxU32 col, FxU32 a, FxU32 depth)
{
    op('C'); c_clear++;
    if (col != 0) bad("clear colour not black");
    if (depth == 0xFFFFFFFFUL) c_final_clear_full++;
}
EXP void __stdcall grBufferSwap(FxU32 interval) { op('S'); c_swap++; if (interval != 1) bad("swap interval != 1"); }
EXP void __stdcall grDrawTriangle(const void *a, const void *b, const void *c)
{
    const void *v[3]; int i, p;
    v[0] = a; v[1] = b; v[2] = c;
    op('T'); c_draw++;
    if (!(S.lay_on[1] && S.lay_off[1] == 0)) bad("XY not at 0");
    if (!(S.lay_on[0x20] && S.lay_off[0x20] == 8)) bad("RGB not at 8");
    for (p = 0; p < 0x60; p++) if (p != 1 && p != 0x20 && S.lay_on[p]) { bad("another vertex parameter enabled"); break; }
    if (!(S.cc[0] == 1 && S.cc[2] == 0 && S.cc[3] == 2)) bad("colour combine not LOCAL/ITERATED/OTHER_NONE");
    if (S.depth_mode != 0 || S.depth_mask != 0) bad("depth on while drawing");
    if (S.blend_src != 4 || S.fog != 0 || S.chroma != 0 || S.atest != 7) bad("effects on while drawing");
    if (S.renderbuf != 1) bad("not drawing to the back buffer");
    if (S.coords != 0 || S.cull != 0 || S.origin != 0) bad("coords/cull/origin");
    if (!(S.clip[0] == 0 && S.clip[1] == 0 && S.clip[2] == (FxU32)sw && S.clip[3] == (FxU32)sh)) bad("clip is not the screen");
    for (i = 0; i < 3; i++) {
        const float *f = (const float *)v[i];
        if (f[0] < 0 || f[1] < 0 || f[0] > sw || f[1] > sh) c_bad_vert++;
        if (f[2] < 0 || f[2] > 255 || f[3] < 0 || f[3] > 255 || f[4] < 0 || f[4] > 255) c_bad_vert++;
    }
}
/* Glide's own wrapper pair (used by the code below, not by the plugin) */
EXP void __stdcall grGlideGetState(void *st) { memcpy(st, &S, sizeof S); }
EXP void __stdcall grGlideSetState(const void *st) { memcpy(&S, st, sizeof S); }

typedef FxBool (__stdcall *init_t)(FxU32, FxU32, FxU32, FxU32, FxU32, FxU32);
typedef void (__stdcall *shut_t)(void);
typedef void (__stdcall *spl_t)(float, float, float, float, FxU32);
typedef const void *(__stdcall *plug_t)(FxU32 *, FxU32 *, FxI32 *, FxI32 *);
static struct { HMODULE mod; init_t init; shut_t shut; spl_t spl; plug_t plug; } P;

/* gsst.c doSplash() + gsplash.c grSplash(), as in fork retro3dfx-094g.
 * Returns bit0 = plugin kept, bit1 = state after == state before. */
EXP int g3rec_open(int w, int h, int ncol, int naux, int noSplash, int noPlugin, unsigned frame)
{
    fstate before, glideState;
    int didLoad, rc = 0;
    sw = w; sh = h;
    c_init_calls = c_draw = c_swap = c_clear = c_bad_state = c_bad_vert = c_other = c_final_clear_full = 0;
    nlast = 0; last_ops[0] = 0; first_bad[0] = 0;
    default_state();
    before = S;
    if (P.mod == NULL && noPlugin) ;
    else if (P.mod == NULL) P.mod = LoadLibraryA("3dfxspl3.dll");
    didLoad = P.mod != NULL;
    if (didLoad) {
        P.init = (init_t)GetProcAddress(P.mod, "_fxSplashInit@24");
        P.shut = (shut_t)GetProcAddress(P.mod, "_fxSplashShutdown@0");
        P.spl  = (spl_t)GetProcAddress(P.mod, "_fxSplash@20");
        P.plug = (plug_t)GetProcAddress(P.mod, "_fxSplashPlug@16");
        didLoad = P.init && P.shut && P.spl && P.plug;
        if (didLoad) {
            grGlideGetState(&glideState);
            phase = PH_INIT;
            didLoad = P.init(0x1234, w, h, ncol, naux, 2 /* GR_COLORFORMAT_RGBA */);
            phase = PH_NONE;
            if (!didLoad) P.shut();
            grGlideSetState(&glideState);
        }
        if (!didLoad) FreeLibrary(P.mod);
    }
    if (!didLoad) memset(&P, 0, sizeof P);
    if (!noSplash) {                       /* grSplash(0, 0, w, h, 0) */
        grGlideGetState(&glideState);
        phase = PH_SPLASH;
        if (P.spl) P.spl(0.f, 0.f, (float)w, (float)h, frame);
        phase = PH_NONE;
        grGlideSetState(&glideState);
    }
    if (P.mod) rc |= 1;
    if (memcmp(&before, &S, sizeof S) == 0) rc |= 2;
    return rc;
}
/* grSstWinClose */
EXP void g3rec_close(void) { if (P.mod) { if (P.shut) P.shut(); FreeLibrary(P.mod); memset(&P, 0, sizeof P); } }
EXP int g3rec_plug_is_null(void) { FxU32 w = 7, h = 7; FxI32 s = 7, f = 7; return P.plug ? (P.plug(&w, &h, &s, &f) == NULL && w == 0 && h == 0) : -1; }
EXP void g3rec_counts(int *o)
{
    o[0] = c_init_calls; o[1] = c_draw; o[2] = c_swap; o[3] = c_clear;
    o[4] = c_bad_state; o[5] = c_bad_vert; o[6] = c_final_clear_full;
}
EXP const char *g3rec_last_ops(void) { return last_ops; }
EXP const char *g3rec_first_bad(void) { return first_bad; }
