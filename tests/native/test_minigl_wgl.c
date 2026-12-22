/* test_minigl_wgl.c - TRUE-SOURCE test of voodoo-cleanroom/minigl/src/wgl.c and window.c: mglx's
 * wgl entry points, the context's life and the game window's procedure (WP3 of
 * voodoo-cleanroom/docs/v2-minigl-plan.md, section 4.5; clean-room lane, 2026-12-22).
 *
 * Glide, the other modules' init functions and the four user32/kernel32 functions window.c
 * calls are fakes that record their calls. Asserted, each against the value the bug or a
 * plausible slip would give:
 *   - the client size picks the Glide resolution, and a size Glide does not open on a
 *     Voodoo 2 is refused before any Glide call (641x480 is -1, not a silent 640x480;
 *     512x256, 400x300 and everything under 512x384 are refused as our Glide refuses them);
 *   - the one pixel format is 16-bit 565 colour, 16-bit depth, double buffered, not generic,
 *     whatever is asked (Quake II asks 24/32): wglChoosePixelFormat answers 1 and
 *     wglSetPixelFormat TRUE;
 *   - wglCreateContext in mgl.h's order: grGlideInit, grSstQueryHardware, grSstSelect(0),
 *     grSstWinOpen(hwnd, 640x480, 60 Hz, ARGB, upper-left, 2 colour + 1 aux), then
 *     gr_reset, state_init, matrix_init(w, h), vtx_init, tex_init, lfb_init, pkt_attach and
 *     the window hook; swap interval 1; the guard-band dirty bit; the board's TMUs and RAM;
 *     the personality's buffer counts (3 for 226);
 *   - a failed query or window open shuts Glide down and leaks nothing; a second context
 *     while one lives is refused with no Glide call;
 *   - wglMakeCurrent(NULL, NULL) and wglDeleteContext answer TRUE (Quake II's shutdown
 *     order); a stale or foreign handle answers FALSE without being read; wglDeleteContext
 *     undoes create in reverse (window, packets, textures, grSstWinClose, grGlideShutdown)
 *     and frees the context; a destroy re-entered from inside (MGLX_STRICT) does nothing;
 *   - wglSwapBuffers is exactly one grBufferSwap with the interval wglSwapIntervalEXT set
 *     (0, 2; 300 clamps to 255; -1 is refused and keeps the old one), counts the frame and
 *     calls mgl_tex_frame; FALSE without a context;
 *   - glGetString's four pointers are ident.c's static strings: the same for the whole
 *     context (swaps, interval, MakeCurrent NULL and back), still readable after delete,
 *     and GL_VERSION under MGLX_IDENT=1 is one static buffer;
 *   - wglGetProcAddress passes the six extension names through mgl_ext_lookup unlogged and
 *     answers NULL with ONE log line per other name (not one per call; a 33rd distinct
 *     name shares one line), and NULL for a NULL name or an ordinal; the advertised
 *     extension's own name 3DFX_set_global_palette (3dfx's builds answer it, Hexen II asks
 *     for it) gives gl3DfxSetPaletteEXT's pointer, not NULL, and gl3DfxNullExt (in 3dfx's
 *     table, not advertised) or a respelling of the extension name stays NULL. The stand-in
 *     table below is held to exports.txt's "-" rows and "#alias" lines, read at run time;
 *   - the window: WM_ACTIVATEAPP drives grSstControl(DEACTIVATE / ACTIVATE) and every
 *     message still reaches the game's procedure; at delete the game's procedure is back
 *     when mglx's is on top; under another subclass mglx's stays, forwards, and mglx pins
 *     itself once (LoadLibraryA of its own path) - but never inside DllMain's detach; a
 *     later context on the same window reuses the hook (no second subclass, no loop);
 *     WM_NCDESTROY takes the hook off; MGLX_IGNORE_ACTIVATE=1 leaves the window alone.
 */
#define _POSIX_C_SOURCE 200809L
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

#include "munit.h"

#include "../../voodoo-cleanroom/minigl/src/mem.c"
#include "../../voodoo-cleanroom/minigl/src/log.c"
/* ident.c's own table and glGetString, its mgl_ident renamed so that the test can record the
   calls and play a build without ident.c (the fake mgl_ident below) */
#define mgl_ident real_mgl_ident
#include "../../voodoo-cleanroom/minigl/src/ident.c"
#undef mgl_ident
#include "../../voodoo-cleanroom/minigl/src/wgl.c"
#include "../../voodoo-cleanroom/minigl/src/window.c"

MglCtx *mgl_live, *mgl_cur;
void *mgl_hinst;

/* ==========================================================================================
 * The log and the switches
 * ========================================================================================== */
#define MAXLINES 512
static char g_line[MAXLINES][1100];
static int  g_lines;
static const char *g_env[8][2];

static void sink(const char *line, int len)
{
    if (g_lines < MAXLINES) {
        memcpy(g_line[g_lines], line, (size_t)len);
        g_line[g_lines][len] = 0;
    }
    g_lines++;
}

static const char *fake_getenv(const char *name)
{
    int i;
    for (i = 0; i < 8 && g_env[i][0]; i++)
        if (strcmp(g_env[i][0], name) == 0)
            return g_env[i][1];
    return 0;
}

static void no_exit(int code)
{
    (void)code;
}

static int count_lines(const char *prefix)
{
    int i, n = 0;
    for (i = 0; i < g_lines && i < MAXLINES; i++)
        n += strncmp(g_line[i], prefix, strlen(prefix)) == 0;
    return n;
}

static const char *line_with(const char *prefix)
{
    int i;
    for (i = 0; i < g_lines && i < MAXLINES; i++)
        if (strncmp(g_line[i], prefix, strlen(prefix)) == 0)
            return g_line[i];
    return "";
}

static int in_child(void (*fn)(void))
{
    pid_t pid;
    int status = 0;
    fflush(stdout);
    fflush(stderr);
    pid = fork();
    if (pid == 0) {
        munit_fails = 0;
        fn();
        fflush(stderr);
        _exit(munit_fails ? 1 : 0);
    }
    if (pid < 0 || waitpid(pid, &status, 0) != pid)
        return -1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : -2;
}

/* ==========================================================================================
 * The call record
 * ========================================================================================== */
static char g_call[128][80];
static int  g_ncall;

static void call(const char *fmt, ...) MGL_PRINTF(1, 2);
static void call(const char *fmt, ...)
{
    va_list ap;
    if (g_ncall >= 128)
        return;
    va_start(ap, fmt);
    vsnprintf(g_call[g_ncall++], 80, fmt, ap);
    va_end(ap);
}

static int calls_are(const char *const *want, int n)
{
    int i, ok = g_ncall == n;
    for (i = 0; ok && i < n; i++)
        ok = strcmp(g_call[i], want[i]) == 0;
    if (!ok) {
        fprintf(stderr, "    calls:");
        for (i = 0; i < g_ncall; i++)
            fprintf(stderr, " [%s]", g_call[i]);
        fprintf(stderr, "\n    want: ");
        for (i = 0; i < n; i++)
            fprintf(stderr, " [%s]", want[i]);
        fprintf(stderr, "\n");
    }
    return ok;
}

static int called(const char *prefix)
{
    int i, n = 0;
    for (i = 0; i < g_ncall; i++)
        n += strncmp(g_call[i], prefix, strlen(prefix)) == 0;
    return n;
}

/* ==========================================================================================
 * Fake Glide
 * ========================================================================================== */
static int g_query_fail, g_open_fail, g_board_type = GR_SSTTYPE_Voodoo2;

void grGlideInit(void)
{
    call("grGlideInit");
}

void grGlideShutdown(void)
{
    call("grGlideShutdown");
}

FxBool grSstQueryHardware(GrHwConfiguration *hw)
{
    call("grSstQueryHardware");
    if (g_query_fail)
        return FXFALSE;
    hw->num_sst = 1;
    hw->SSTs[0].type = g_board_type;
    hw->SSTs[0].sstBoard.Voodoo2Config.fbRam = 4;
    hw->SSTs[0].sstBoard.Voodoo2Config.nTexelfx = 2;
    hw->SSTs[0].sstBoard.Voodoo2Config.tmuConfig[0].tmuRam = 4;
    hw->SSTs[0].sstBoard.Voodoo2Config.tmuConfig[1].tmuRam = 4;
    return FXTRUE;
}

void grSstSelect(int board)
{
    call("grSstSelect(%d)", board);
}

static FxU32 g_open_hwnd;
FxBool grSstWinOpen(FxU32 hwnd, FxI32 res, FxI32 refresh, FxI32 cformat, FxI32 origin,
                    int ncol, int naux)
{
    g_open_hwnd = hwnd;
    call("grSstWinOpen(%d,%d,%d,%d,%d,%d)", res, refresh, cformat, origin, ncol, naux);
    return g_open_fail ? FXFALSE : FXTRUE;
}

void grSstWinClose(void)
{
    call("grSstWinClose");
}

void grBufferSwap(int interval)
{
    call("grBufferSwap(%d)", interval);
}

FxBool grSstControl(FxU32 code)
{
    call("grSstControl(%u)", code);
    return FXTRUE;
}

/* ==========================================================================================
 * The other modules, faked
 * ========================================================================================== */
static int g_ident_none;   /* 1: no personality at all (a PARTIAL build without ident.c) */
static int g_reenter;      /* tex_shutdown destroys the context again (MGLX_STRICT inside) */

const MglPersonality *mgl_ident(int id)
{
    call("ident(%d)", id);
    return g_ident_none ? 0 : real_mgl_ident(id);
}

void mgl_gr_reset(MglCtx *c)
{
    (void)c;
    call("gr_reset");
}

void mgl_state_init(MglCtx *c)
{
    call("state_init");
    c->dirty = MGL_DIRTY_ALL & ~MGL_DIRTY_GUARD;   /* so that wgl.c's bit shows */
}

void mgl_matrix_init(MglCtx *c, int w, int h)
{
    (void)c;
    call("matrix_init(%d,%d)", w, h);
}

void mgl_vtx_init(MglCtx *c)
{
    call("vtx_init");
    c->vx.prim = MGL_PRIM_NONE;
}

void mgl_tex_init(MglCtx *c)
{
    (void)c;
    call("tex_init");
}

void mgl_lfb_init(MglCtx *c)
{
    (void)c;
    call("lfb_init");
}

void mgl_pkt_attach(MglCtx *c)
{
    (void)c;
    call("pkt_attach");
}

void mgl_pkt_detach(MglCtx *c)
{
    (void)c;
    call("pkt_detach");
}

void mgl_tex_shutdown(MglCtx *c)
{
    call("tex_shutdown");
    if (g_reenter)
        mgl_ctx_destroy(c, "MGLX_STRICT");
}

void mgl_tex_frame(MglCtx *c)
{
    (void)c;
    call("tex_frame");
}

/* stands in for the table gen_exports.py generates from exports.txt (plan section 4.2): the
   six "-" rows, each its own function, then the "#alias" lines with the function of the row
   each names. scn_procs holds it to exports.txt; the build tests check the generated one. */
static volatile int ext_hit;
static void ext_f0(void) { ext_hit = 0; }
static void ext_f1(void) { ext_hit = 1; }
static void ext_f2(void) { ext_hit = 2; }
static void ext_f3(void) { ext_hit = 3; }
static void ext_f4(void) { ext_hit = 4; }
static void ext_f5(void) { ext_hit = 5; }
#define EXT_ROWS 6
static const struct { const char *name; MglFn fn; } ext_t[] = {
    { "wglSwapIntervalEXT", (MglFn)ext_f0 },
    { "glColorTableEXT", (MglFn)ext_f1 },
    { "glSelectTextureSGIS", (MglFn)ext_f2 },
    { "glMTexCoord2fSGIS", (MglFn)ext_f3 },
    { "glMTexCoord2fvSGIS", (MglFn)ext_f4 },
    { "gl3DfxSetPaletteEXT", (MglFn)ext_f5 },
    { "3DFX_set_global_palette", (MglFn)ext_f5 },       /* #alias */
};
#define EXT_N ((int)(sizeof ext_t / sizeof ext_t[0]))

MglFn mgl_ext_lookup(const char *name)
{
    int i;
    if (!name)
        return 0;
    for (i = 0; i < EXT_N; i++)
        if (strcmp(name, ext_t[i].name) == 0)
            return ext_t[i].fn;
    return 0;
}

/* exports.txt, found from this file's own path as the #includes above are: 1 if its "-" rows
   are ext_t's first EXT_ROWS names and its "#alias" lines the rest, each with the function
   of the row it names; what differs is printed */
static int ext_table_is_exports_txt(void)
{
    char path[1200], line[512], a[128], b[128], dash[16][128], al[8][2][128];
    const char *slash = strrchr(__FILE__, '/');
    int nd = 0, na = 0, i, j, ok = 1;
    FILE *f;
    if (slash)
        snprintf(path, sizeof path, "%.*s/../../voodoo-cleanroom/minigl/exports.txt",
                 (int)(slash - __FILE__), __FILE__);
    else
        snprintf(path, sizeof path, "../../voodoo-cleanroom/minigl/exports.txt");
    f = fopen(path, "r");
    if (!f) {
        printf("    cannot open %s\n", path);
        return 0;
    }
    while (fgets(line, sizeof line, f)) {
        char *at;
        if (line[0] == '-' && sscanf(line, "- %127s", a) == 1 && nd < 16) {
            at = strchr(a, '@');
            if (at)
                *at = 0;
            strcpy(dash[nd++], a);
        } else if (strncmp(line, "#alias", 6) == 0 && (line[6] == ' ' || line[6] == '\t') &&
                   sscanf(line + 6, "%127s %127s", a, b) == 2 && na < 8) {
            strcpy(al[na][0], a);
            strcpy(al[na][1], b);
            na++;
        }
    }
    fclose(f);
    if (nd != EXT_ROWS || na != EXT_N - EXT_ROWS) {
        printf("    exports.txt: %d \"-\" rows and %d alias line(s); the stand-in: %d and %d\n",
               nd, na, EXT_ROWS, EXT_N - EXT_ROWS);
        ok = 0;
    }
    for (i = 0; i < nd && i < EXT_ROWS; i++)
        if (strcmp(dash[i], ext_t[i].name) != 0) {
            printf("    exports.txt row %d is %s; the stand-in has %s\n", i, dash[i], ext_t[i].name);
            ok = 0;
        }
    for (i = 0; i < na && EXT_ROWS + i < EXT_N; i++) {
        MglFn want = 0;
        for (j = 0; j < EXT_ROWS; j++)
            if (strcmp(al[i][1], ext_t[j].name) == 0)
                want = ext_t[j].fn;
        if (strcmp(al[i][0], ext_t[EXT_ROWS + i].name) != 0 || !want ||
            ext_t[EXT_ROWS + i].fn != want) {
            printf("    exports.txt: #alias %s %s; the stand-in: %s\n", al[i][0], al[i][1],
                   ext_t[EXT_ROWS + i].name);
            ok = 0;
        }
    }
    fflush(stdout);
    return ok;
}

/* ==========================================================================================
 * Fake user32 / kernel32 for window.c: windows with a procedure each
 * ========================================================================================== */
typedef struct {
    HWND  h;
    LONG  proc;
    int   alive;
} FakeWin;
static FakeWin g_win[4];
static int  g_set_fail, g_sets, g_loadlib;
static char g_loadpath[300];
static UINT g_game_msgs[64];
static int  g_ngame;
static LONG g_other_old;   /* what the other subclasser replaced */
static int  g_nother;

static FakeWin *fw(HWND h)
{
    int i;
    for (i = 0; i < 4; i++)
        if (g_win[i].h == h)
            return &g_win[i];
    return 0;
}

LONG GetWindowLongA(HWND h, int index)
{
    FakeWin *w = fw(h);
    if (!w || !w->alive || index != GWL_WNDPROC)
        return 0;
    return w->proc;
}

LONG SetWindowLongA(HWND h, int index, LONG value)
{
    FakeWin *w = fw(h);
    LONG old;
    g_sets++;
    if (g_set_fail || !w || !w->alive || index != GWL_WNDPROC)
        return 0;
    old = w->proc;
    w->proc = value;
    return old;
}

LRESULT CallWindowProcA(WNDPROC proc, HWND h, UINT msg, WPARAM wp, LPARAM lp)
{
    return proc(h, msg, wp, lp);
}

HMODULE LoadLibraryA(const char *path)
{
    g_loadlib++;
    snprintf(g_loadpath, sizeof g_loadpath, "%s", path);
    return (HMODULE)0x10000000;
}

static LRESULT game_proc(HWND h, UINT msg, WPARAM wp, LPARAM lp)
{
    (void)h, (void)wp, (void)lp;
    if (g_ngame < 64)
        g_game_msgs[g_ngame] = msg;
    g_ngame++;
    return 0x55;
}

/* a later subclasser (an overlay, a hook DLL): forwards to what it replaced */
static LRESULT other_proc(HWND h, UINT msg, WPARAM wp, LPARAM lp)
{
    g_nother++;
    return CallWindowProcA((WNDPROC)(size_t)g_other_old, h, msg, wp, lp);
}

static LRESULT dispatch(HWND h, UINT msg, WPARAM wp)
{
    FakeWin *w = fw(h);
    return ((WNDPROC)(size_t)w->proc)(h, msg, wp, 0);
}

#define HWND1 ((HWND)(size_t)0x1001)
#define HWND2 ((HWND)(size_t)0x1002)
#define HDC1  ((void *)(size_t)0x2001)
#define HDC2  ((void *)(size_t)0x2002)

static void setup(const char *n1, const char *v1)
{
    int i;
    memset(g_env, 0, sizeof g_env);
    g_env[0][0] = n1, g_env[0][1] = v1;
    mgl_host_sink = sink;
    mgl_host_getenv = fake_getenv;
    mgl_host_exit = no_exit;
    mgl_proc_init();
    mgl_strcpyn(mgl_proc.dll, (int)sizeof mgl_proc.dll, "C:\\GAMES\\QUAKE2\\opengl32.dll");
    memset(g_win, 0, sizeof g_win);
    for (i = 0; i < 2; i++) {
        g_win[i].h = i ? HWND2 : HWND1;
        g_win[i].proc = (LONG)(size_t)game_proc;
        g_win[i].alive = 1;
    }
    g_ncall = g_ngame = g_nother = g_sets = g_set_fail = g_loadlib = 0;
    g_query_fail = g_open_fail = g_ident_none = g_reenter = 0;
    g_board_type = GR_SSTTYPE_Voodoo2;
    g_lines = 0;
}

/* ==========================================================================================
 * The pure parts
 * ========================================================================================== */
TEST(resolution_map)
{
    CHECK_EQ_I(wgl_resolution(640, 480), GR_RESOLUTION_640x480);
    CHECK_EQ_I(wgl_resolution(800, 600), GR_RESOLUTION_800x600);
    CHECK_EQ_I(wgl_resolution(512, 384), GR_RESOLUTION_512x384);
    CHECK_EQ_I(wgl_resolution(1024, 768), GR_RESOLUTION_1024x768);
    CHECK_EQ_I(wgl_resolution(960, 720), GR_RESOLUTION_960x720);
    CHECK_EQ_I(wgl_resolution(856, 480), GR_RESOLUTION_856x480);
    CHECK_EQ_I(wgl_resolution(640, 400), GR_RESOLUTION_640x400);
    CHECK_EQ_I(wgl_resolution(1600, 1200), GR_RESOLUTION_1600x1200);
    /* never a silent fallback to the nearest size */
    CHECK_EQ_I(wgl_resolution(641, 480), -1);
    CHECK_EQ_I(wgl_resolution(480, 640), -1);
    CHECK_EQ_I(wgl_resolution(0, 0), -1);
    /* what our Glide refuses on a Voodoo 2 */
    CHECK_EQ_I(wgl_resolution(320, 240), -1);
    CHECK_EQ_I(wgl_resolution(320, 200), -1);
    CHECK_EQ_I(wgl_resolution(400, 256), -1);
    CHECK_EQ_I(wgl_resolution(512, 256), -1);
    CHECK_EQ_I(wgl_resolution(400, 300), -1);
}

TEST(the_one_pixel_format)
{
    const WglFormat *f = &wgl_format;
    CHECK_EQ_U(f->flags, 0x25);   /* DRAW_TO_WINDOW | SUPPORT_OPENGL | DOUBLEBUFFER */
    CHECK(!(f->flags & (WGL_PFD_GENERIC_FORMAT | WGL_PFD_GENERIC_ACCELERATED)),
          "not generic: games read generic as software");
    CHECK(!(f->flags & WGL_PFD_STEREO), "no stereo");
    CHECK_EQ_I(f->color_bits, 16);
    CHECK(f->color_bits != 24, "Quake II asks 24; the Voodoo 2 draws 16");
    CHECK_EQ_I(f->red_bits, 5); CHECK_EQ_I(f->red_shift, 11);
    CHECK_EQ_I(f->green_bits, 6); CHECK_EQ_I(f->green_shift, 5);
    CHECK_EQ_I(f->blue_bits, 5); CHECK_EQ_I(f->blue_shift, 0);
    CHECK_EQ_I(f->alpha_bits, 0);
    CHECK_EQ_I(f->depth_bits, 16);
    CHECK(f->depth_bits != 32, "Quake II asks 32; the aux buffer is 16");
    CHECK_EQ_I(f->stencil_bits, 0);
    CHECK_EQ_I(f->accum_bits, 0);
    CHECK_EQ_I(f->aux_buffers, 0);
}

static void scn_choose_and_set(void)
{
    setup(0, 0);
    CHECK_EQ_I(wgl_choose(HDC1, 1, 0x25, 0, 24, 32, 0), 1);
    CHECK_EQ_I(wgl_choose(HDC1, 1, 0x25, 0, 32, 24, 8), 1);
    CHECK_EQ_I(wgl_choose(HDC1, 0, 0, 0, 0, 0, 0), 1);
    CHECK_EQ_I(count_lines("wglChoosePixelFormat("), 1);   /* the first request only */
    CHECK_EQ_I(count_lines("wglChoosePixelFormat(00002001): asked flags 0x25, type 0, "
                           "colour 24, depth 32"), 1);
    CHECK_EQ_I(wgl_set_format(HDC1, 1), 1);
    CHECK_EQ_I(wgl_set_format(HDC1, 2), 1);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED wglSetPixelFormat format 0x0002"), 1);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED wglSetPixelFormat format 0x0001"), 0);
}

TEST(choose_and_set_pixel_format)
{
    CHECK_EQ_I(in_child(scn_choose_and_set), 0);
}

/* ==========================================================================================
 * Create, make current, delete
 * ========================================================================================== */
static const char *const create_calls[] = {
    "ident(332)", "grGlideInit", "grSstQueryHardware", "grSstSelect(0)",
    "grSstWinOpen(7,0,0,0,2,1)", "gr_reset", "state_init", "matrix_init(640,480)",
    "vtx_init", "tex_init", "lfb_init", "pkt_attach"
};

static void scn_create(void)
{
    MglCtx *c;
    setup(0, 0);
    c = wgl_create(HDC1, HWND1, 640, 480);
    CHECK(c != 0, "a context");
    CHECK(calls_are(create_calls, 12), "mgl.h's order, then the window hook");
    CHECK_EQ_U(g_open_hwnd, 0x1001);
    CHECK(mgl_live == c && mgl_cur == 0, "live, not yet current");
    CHECK_EQ_U(c->magic, MGL_CTX_MAGIC);
    CHECK(c->pers == real_mgl_ident(MGL_PERS_332), "ident.c's own entry, not a copy");
    CHECK_EQ_I(c->wg.width, 640); CHECK_EQ_I(c->wg.height, 480);
    CHECK_EQ_I(c->wg.resolution, GR_RESOLUTION_640x480);
    CHECK_EQ_I(c->wg.origin, GR_ORIGIN_UPPER_LEFT);
    CHECK_EQ_I(c->wg.refresh, GR_REFRESH_60Hz);
    CHECK_EQ_I(c->wg.color_buffers, 2); CHECK_EQ_I(c->wg.aux_buffers, 1);
    CHECK_EQ_I(c->wg.open, 1);
    CHECK_EQ_I(c->wg.ntmu, 2); CHECK_EQ_I(c->wg.tmu_ram[0], 4); CHECK_EQ_I(c->wg.tmu_ram[1], 4);
    CHECK_EQ_I(c->wg.fb_ram, 4);
    CHECK_EQ_I(c->wg.swap_interval, 1);
    CHECK(c->dirty & MGL_DIRTY_GUARD, "the guard band is dirty");
    CHECK(c->wg.hdc == HDC1 && c->wg.hwnd == HWND1, "hdc, hwnd");
    CHECK(g_win[0].proc == win_self(), "the window is subclassed");
    CHECK(c->wg.old_proc == (void *)(size_t)game_proc, "old_proc is the game's");
    CHECK_EQ_I(count_lines("wglCreateContext(00002001): context"), 1);
    CHECK_EQ_I(count_lines("switches: "), 1);
    /* a second context while one lives: refused, nothing sent */
    g_ncall = 0;
    CHECK(wgl_create(HDC2, HWND2, 640, 480) == 0, "one at a time");
    CHECK_EQ_I(g_ncall, 0);
    CHECK(mgl_live == c, "the first one still lives");
    /* MakeCurrent: TRUE for the live context, for another DC with one line */
    CHECK_EQ_I(wgl_make_current(HDC1, c), 1);
    CHECK(mgl_cur == c && c->wg.current == 1, "current");
    CHECK_EQ_I(wgl_make_current(HDC2, c), 1);
    CHECK_EQ_I(wgl_make_current(HDC2, c), 1);
    CHECK_EQ_I(count_lines("wglMakeCurrent: DC 00002002 is not the context's"), 1);
    /* a handle that is not the live context is not read */
    CHECK_EQ_I(wgl_make_current(HDC1, (MglCtx *)(size_t)0x40), 0);
    CHECK(mgl_cur == c, "unchanged");
    /* Quake II's shutdown: MakeCurrent(NULL, NULL), DeleteContext - both TRUE */
    CHECK_EQ_I(wgl_make_current(0, 0), 1);
    CHECK(mgl_cur == 0 && c->wg.current == 0, "nothing current");
    g_ncall = 0;
    CHECK_EQ_I(wgl_delete(c), 1);
    {
        static const char *const want[] = { "pkt_detach", "tex_shutdown", "grSstWinClose",
                                            "grGlideShutdown" };
        CHECK(calls_are(want, 4), "the reverse of create");
    }
    CHECK(g_win[0].proc == (LONG)(size_t)game_proc, "the game's procedure is back");
    CHECK(mgl_live == 0 && mgl_cur == 0, "gone");
    CHECK_EQ_U(mgl_stats.heap_now, 0);
    CHECK_EQ_I(count_lines("context "), 1);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED"), 0);
    /* the same handle again, NULL: FALSE, nothing read */
    g_ncall = 0;
    CHECK_EQ_I(wgl_delete(c), 0);
    CHECK_EQ_I(wgl_delete(0), 0);
    CHECK_EQ_I(g_ncall, 0);
    CHECK_EQ_I(wgl_make_current(HDC1, c), 0);
    /* the next context opens again (vid_restart) */
    c = wgl_create(HDC2, HWND2, 800, 600);
    CHECK(c != 0, "a new context");
    CHECK_EQ_I(called("grSstWinOpen(8,0,0,0,2,1)"), 1);
    CHECK_EQ_I(wgl_make_current(HDC2, c), 1);
    /* deleting the current context: nothing is current afterwards */
    CHECK_EQ_I(wgl_delete(c), 1);
    CHECK(mgl_cur == 0 && mgl_live == 0, "gone");
    CHECK_EQ_U(mgl_stats.heap_now, 0);
}

TEST(create_make_current_delete)
{
    CHECK_EQ_I(in_child(scn_create), 0);
}

static void scn_create_failures(void)
{
    setup(0, 0);
    /* a size Glide does not open: no Glide call at all */
    CHECK(wgl_create(HDC1, HWND1, 641, 480) == 0, "refused");
    CHECK(wgl_create(HDC1, HWND1, 320, 240) == 0, "refused");
    CHECK_EQ_I(g_ncall, 0);
    CHECK_EQ_I(count_lines("!!! wglCreateContext(00002001): the window's client area is "
                           "641x480"), 1);
    /* no window */
    CHECK(wgl_create(HDC1, 0, 640, 480) == 0, "no window");
    CHECK_EQ_I(g_ncall, 0);
    /* no board */
    g_query_fail = 1;
    CHECK(wgl_create(HDC1, HWND1, 640, 480) == 0, "no board");
    {
        static const char *const want[] = { "ident(332)", "grGlideInit", "grSstQueryHardware",
                                            "grGlideShutdown" };
        CHECK(calls_are(want, 4), "Glide shut down again");
    }
    g_query_fail = 0;
    /* the window does not open */
    g_ncall = 0;
    g_open_fail = 1;
    CHECK(wgl_create(HDC1, HWND1, 640, 480) == 0, "no window");
    CHECK_EQ_I(called("grGlideShutdown"), 1);
    CHECK_EQ_I(called("gr_reset"), 0);
    CHECK_EQ_I(called("grSstWinClose"), 0);
    CHECK(g_win[0].proc == (LONG)(size_t)game_proc, "not subclassed");
    g_open_fail = 0;
    CHECK(mgl_live == 0, "no live context");
    CHECK_EQ_U(mgl_stats.heap_now, 0);
    /* no personality table: 332's buffers */
    g_ident_none = 1;
    g_ncall = 0;
    {
        MglCtx *c = wgl_create(HDC1, HWND1, 640, 480);
        CHECK(c != 0 && c->pers == &wgl_fallback_pers, "the fallback personality");
        CHECK_EQ_I(called("grSstWinOpen(7,0,0,0,2,1)"), 1);
        CHECK_EQ_I(called("ident("), 2);
        CHECK_EQ_I(count_lines("!!! wglCreateContext: no personality 332"), 1);
        CHECK_EQ_I(wgl_delete(c), 1);
    }
    g_ident_none = 0;
    /* personality 226: three colour buffers */
    mgl_proc.personality = MGL_PERS_226;
    g_ncall = 0;
    {
        MglCtx *c = wgl_create(HDC1, HWND1, 800, 600);
        CHECK(c != 0, "a context");
        CHECK_EQ_I(called("grSstWinOpen(8,0,0,0,3,1)"), 1);
        CHECK_EQ_I(wgl_delete(c), 1);
    }
    mgl_proc.personality = MGL_PERS_332;
    /* a board that is not a Voodoo 2: opens, no TMU figures, one line */
    g_board_type = 1;
    {
        MglCtx *c = wgl_create(HDC1, HWND1, 640, 480);
        CHECK(c != 0 && c->wg.ntmu == 0 && c->wg.fb_ram == 0, "no figures");
        CHECK_EQ_I(count_lines("!!! wglCreateContext: board 0 is type 1"), 1);
        CHECK_EQ_I(wgl_delete(c), 1);
    }
    CHECK_EQ_U(mgl_stats.heap_now, 0);
}

TEST(create_failures_leave_nothing_behind)
{
    CHECK_EQ_I(in_child(scn_create_failures), 0);
}

static void scn_reentry(void)
{
    MglCtx *c;
    setup(0, 0);
    c = wgl_create(HDC1, HWND1, 640, 480);
    g_reenter = 1;
    g_ncall = 0;
    mgl_ctx_destroy(c, "MGLX_STRICT");
    CHECK_EQ_I(called("grGlideShutdown"), 1);
    CHECK_EQ_I(called("grSstWinClose"), 1);
    CHECK_EQ_I(called("tex_shutdown"), 1);
    CHECK_EQ_I(count_lines("!!! mgl_ctx_destroy("), 1);   /* the inner call did nothing */
    CHECK_EQ_U(mgl_stats.heap_now, 0);
    CHECK(mgl_live == 0, "gone");
}

TEST(a_destroy_reentered_from_inside_does_nothing)
{
    CHECK_EQ_I(in_child(scn_reentry), 0);
}

/* ==========================================================================================
 * Swap and the interval
 * ========================================================================================== */
static void scn_swap(void)
{
    MglCtx *c;
    int n;
    setup(0, 0);
    CHECK_EQ_I(wgl_swap(HDC1), 0);   /* no context: FALSE, Quake II's Sys_Error */
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED wglSwapBuffers without a current context"), 1);
    CHECK_EQ_I(wglSwapIntervalEXT(0), 0);
    c = wgl_create(HDC1, HWND1, 640, 480);
    wgl_make_current(HDC1, c);
    g_ncall = 0;
    mgl_stats.frames = 0;
    CHECK_EQ_I(wgl_swap(HDC1), 1);
    CHECK_EQ_I(wgl_swap(HDC1), 1);
    {
        static const char *const want[] = { "grBufferSwap(1)", "tex_frame", "grBufferSwap(1)",
                                            "tex_frame" };
        CHECK(calls_are(want, 4), "one grBufferSwap per call, interval 1 by default");
    }
    CHECK_EQ_U(mgl_stats.frames, 2);
    CHECK_EQ_U(c->wg.frames, 2);
    CHECK_EQ_I(count_lines("wglSwapBuffers: first frame, swap interval 1"), 1);
    /* the interval */
    CHECK_EQ_I(wglSwapIntervalEXT(0), 1);
    g_ncall = 0;
    wgl_swap(HDC1);
    CHECK_EQ_I(called("grBufferSwap(0)"), 1);
    CHECK_EQ_I(wglSwapIntervalEXT(2), 1);
    CHECK_EQ_I(wglSwapIntervalEXT(-1), 0);   /* the extension's rule: FALSE, unchanged */
    CHECK_EQ_I(c->wg.swap_interval, 2);
    g_ncall = 0;
    wgl_swap(HDC1);
    CHECK_EQ_I(called("grBufferSwap(2)"), 1);
    CHECK_EQ_I(wglSwapIntervalEXT(300), 1);
    CHECK_EQ_I(c->wg.swap_interval, 255);
    CHECK_EQ_I(count_lines("wglSwapIntervalEXT(300): Glide swaps at most every 255"), 1);
    CHECK_EQ_I(count_lines("wglSwapIntervalEXT(0) (was 1)"), 1);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED wglSwapIntervalEXT with a negative interval"), 1);
    CHECK_EQ_I(count_lines("wglSwapIntervalEXT(255) (was 2)"), 1);
    /* the same value again: no line */
    n = g_lines;
    CHECK_EQ_I(wglSwapIntervalEXT(255), 1);
    CHECK_EQ_I(g_lines, n);
    /* a swap inside glBegin/glEnd: logged, and still exactly one swap */
    c->vx.prim = 4;
    g_ncall = 0;
    CHECK_EQ_I(wgl_swap(HDC1), 1);
    CHECK_EQ_I(called("grBufferSwap(255)"), 1);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED wglSwapBuffers inside glBegin/glEnd"), 1);
    c->vx.prim = MGL_PRIM_NONE;
    /* another DC: one line, the context's window swaps */
    wgl_swap(HDC2);
    wgl_swap(HDC2);
    CHECK_EQ_I(count_lines("wglSwapBuffers: DC 00002002"), 1);
    wgl_make_current(0, 0);
    CHECK_EQ_I(wgl_swap(HDC1), 0);
    CHECK_EQ_I(wglSwapIntervalEXT(1), 0);
    wgl_delete(c);
}

TEST(swap_buffers_and_interval)
{
    CHECK_EQ_I(in_child(scn_swap), 0);
}

/* ==========================================================================================
 * wglGetProcAddress
 * ========================================================================================== */
static void scn_procs(void)
{
    static const char *const six[] = { "wglSwapIntervalEXT", "glColorTableEXT",
                                       "glSelectTextureSGIS", "glMTexCoord2fSGIS",
                                       "glMTexCoord2fvSGIS", "gl3DfxSetPaletteEXT" };
    static const char *const others[] = {
        "glActiveTextureARB", "glMultiTexCoord2fARB", "glLockArraysEXT",
        "glPointParameterfEXT", "wglGetExtensionsStringARB", "glClear", "glcolortableext",
        "glColorTableEXT ", "",
        /* in 3dfx's table but not advertised by mglx; the extension name respelt */
        "gl3DfxNullExt", "3dfx_set_global_palette", "3DFX_set_global_palette ",
        "GL_3DFX_set_global_palette"
    };
    char name[64];
    unsigned i, j;
    int k;
    setup(0, 0);
    mgl_stats.unsupported = 0;
    CHECK(ext_table_is_exports_txt(), "the stand-in table is exports.txt's");
    for (i = 0; i < 6; i++) {
        CHECK(wgl_proc(six[i]) != 0, six[i]);
        CHECK(wgl_proc(six[i]) == mgl_ext_lookup(six[i]), "passed through");
        for (j = 0; j < i; j++)
            CHECK(wgl_proc(six[i]) != wgl_proc(six[j]), "six different functions");
    }
    /* the name GL_EXTENSIONS advertises answers with the function that implements it: what
       3dfx's builds answer and what Hexen II asks for (NULL there is its Sys_Error) */
    CHECK(wgl_proc("3DFX_set_global_palette") != 0, "the advertised extension's name");
    CHECK(wgl_proc("3DFX_set_global_palette") == wgl_proc("gl3DfxSetPaletteEXT"),
          "3DFX_set_global_palette is gl3DfxSetPaletteEXT");
    CHECK(wgl_proc("3DFX_set_global_palette") != wgl_proc("glColorTableEXT"), "not another");
    CHECK_EQ_U(mgl_stats.unsupported, 0);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED"), 0);   /* hits are not logged */
    for (i = 0; i < sizeof others / sizeof others[0]; i++) {
        CHECK(wgl_proc(others[i]) == 0, others[i]);
        CHECK(wgl_proc(others[i]) == 0, others[i]);
    }
    CHECK_EQ_U(mgl_stats.unsupported, 2 * (sizeof others / sizeof others[0]));
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED wglGetProcAddress("),
               (int)(sizeof others / sizeof others[0]));   /* one per name, not per call */
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED wglGetProcAddress(glActiveTextureARB) 0x0000"), 1);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED wglGetProcAddress(glColorTableEXT ) 0x0000"), 1);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED wglGetProcAddress(gl3DfxNullExt) 0x0000"), 1);
    /* NULL and an ordinal: NULL, logged, nothing read */
    CHECK(wgl_proc(0) == 0, "NULL");
    CHECK(wgl_proc((const char *)(size_t)0x1234) == 0, "an ordinal");
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED wglGetProcAddress(NULL)"), 1);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED wglGetProcAddress by ordinal 0x1234"), 1);
    /* a long name is cut, a name past the 32 kept shares one line */
    memset(name, 'x', 63);
    name[63] = 0;
    CHECK(wgl_proc(name) == 0, "long");
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED wglGetProcAddress(xxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
                           "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxx) 0x0000"), 1);   /* 60 x */
    for (k = 0; k < 40; k++) {
        snprintf(name, sizeof name, "glFake%02d", k);
        CHECK(wgl_proc(name) == 0, name);
    }
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED wglGetProcAddress(glFake"),
               WGL_MISS_N - (int)(sizeof others / sizeof others[0]) - 1);   /* the long one took one */
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED wglGetProcAddress(a name past the first 32)"), 1);
    for (i = 0; i < 6; i++)
        CHECK(wgl_proc(six[i]) != 0, "still answered");
    CHECK(wgl_proc("3DFX_set_global_palette") == wgl_proc("gl3DfxSetPaletteEXT"), "still");
}

TEST(get_proc_address_six_names_and_one_line_per_miss)
{
    CHECK_EQ_I(in_child(scn_procs), 0);
}

/* ==========================================================================================
 * glGetString's pointers live as long as the context (plan section 4.5): the context keeps
 * ident.c's static entry, never a copy, so a pointer a game kept at startup stays readable
 * ========================================================================================== */
static void scn_strings(void)
{
    MglCtx *c;
    const GLubyte *ven, *ren, *ver, *ext;
    int i;
    setup(0, 0);
    CHECK(glGetString(GL_RENDERER) == 0, "no context: NULL");
    c = wgl_create(HDC1, HWND1, 640, 480);
    CHECK(glGetString(GL_RENDERER) == 0, "created, not current: still NULL");
    wgl_make_current(HDC1, c);
    ven = glGetString(GL_VENDOR);
    ren = glGetString(GL_RENDERER);
    ver = glGetString(GL_VERSION);
    ext = glGetString(GL_EXTENSIONS);
    CHECK(ven && ren && ver && ext, "four strings");
    CHECK(strcmp((const char *)ren, "3Dfx Interactive Voodoo(tm)") == 0, "332's renderer");
    CHECK(strstr((const char *)ren, "Voodoo") != 0, "Quake II's 3Dfx path looks for voodoo");
    for (i = 0; i < 50; i++)
        wgl_swap(HDC1);
    wglSwapIntervalEXT(0);
    wgl_make_current(0, 0);
    wgl_make_current(HDC1, c);
    CHECK(glGetString(GL_VENDOR) == ven && glGetString(GL_RENDERER) == ren &&
          glGetString(GL_VERSION) == ver && glGetString(GL_EXTENSIONS) == ext,
          "the same pointers for the whole context");
    CHECK(ren == (const GLubyte *)real_mgl_ident(MGL_PERS_332)->renderer, "the table's own");
    wgl_delete(c);
    CHECK(strcmp((const char *)ren, "3Dfx Interactive Voodoo(tm)") == 0 &&
          strcmp((const char *)ext + strlen((const char *)ext) - 21,
                 "GL_SGIS_multitexture ") == 0, "still readable after wglDeleteContext");
    CHECK(glGetString(GL_RENDERER) == 0, "deleted: NULL again");
    /* MGLX_IDENT=1: GL_VERSION is one static buffer, the same pointer call after call */
    setup("MGLX_IDENT", "1");
    c = wgl_create(HDC1, HWND1, 640, 480);
    wgl_make_current(HDC1, c);
    ver = glGetString(GL_VERSION);
    CHECK(ver && strncmp((const char *)ver, "1.1 [mglx ", 10) == 0, "the ident form");
    wgl_swap(HDC1);
    CHECK(glGetString(GL_VERSION) == ver, "the same buffer");
    wgl_delete(c);
    CHECK_EQ_U(mgl_stats.heap_now, 0);
}

TEST(get_string_pointers_live_as_long_as_the_context)
{
    CHECK_EQ_I(in_child(scn_strings), 0);
}

/* ==========================================================================================
 * The window
 * ========================================================================================== */
static void scn_activate(void)
{
    MglCtx *c;
    setup(0, 0);
    c = wgl_create(HDC1, HWND1, 640, 480);
    g_ncall = 0;
    CHECK_EQ_I(dispatch(HWND1, WM_ACTIVATEAPP, 0), 0x55);   /* alt-tab away */
    CHECK_EQ_I(dispatch(HWND1, WM_ACTIVATEAPP, 1), 0x55);   /* and back */
    CHECK_EQ_I(dispatch(HWND1, 0x0005, 0), 0x55);           /* WM_SIZE: forwarded only */
    {
        static const char *const want[] = { "grSstControl(2)", "grSstControl(1)" };
        CHECK(calls_are(want, 2), "DEACTIVATE, then ACTIVATE");
    }
    CHECK_EQ_I(g_ngame, 3);   /* the game saw every message */
    CHECK_EQ_U(g_game_msgs[0], WM_ACTIVATEAPP);
    CHECK_EQ_I(count_lines("WM_ACTIVATEAPP(0): grSstControl(GR_CONTROL_DEACTIVATE) TRUE"), 1);
    /* not the Glide window: forwarded, no grSstControl */
    c->wg.open = 0;
    g_ncall = 0;
    dispatch(HWND1, WM_ACTIVATEAPP, 1);
    CHECK_EQ_I(g_ncall, 0);
    c->wg.open = 1;
    /* a frame-buffer lock held: the pass-through is left alone */
    c->fb.lfb_locked = 1;
    dispatch(HWND1, WM_ACTIVATEAPP, 0);
    CHECK_EQ_I(g_ncall, 0);
    c->fb.lfb_locked = 0;
    /* after delete the game's procedure gets the messages directly */
    wgl_delete(c);
    g_ncall = 0;
    g_ngame = 0;
    dispatch(HWND1, WM_ACTIVATEAPP, 0);
    CHECK_EQ_I(g_ncall, 0);
    CHECK_EQ_I(g_ngame, 1);
    /* the log stops after 16 activation lines */
    c = wgl_create(HDC1, HWND1, 640, 480);
    {
        int i;
        for (i = 0; i < 40; i++)
            dispatch(HWND1, WM_ACTIVATEAPP, (WPARAM)(i & 1));
    }
    CHECK_EQ_I(count_lines("WM_ACTIVATEAPP("), 16);
    wgl_delete(c);
}

TEST(window_activation_drives_the_pass_through)
{
    CHECK_EQ_I(in_child(scn_activate), 0);
}

static void scn_subclassed_over(void)
{
    MglCtx *c;
    int sets;
    setup(0, 0);
    c = wgl_create(HDC1, HWND1, 640, 480);
    /* something subclasses the window after mglx */
    g_other_old = SetWindowLongA(HWND1, GWL_WNDPROC, (LONG)(size_t)other_proc);
    CHECK(g_other_old == win_self(), "over mglx's");
    CHECK_EQ_I(wgl_delete(c), 1);
    CHECK(g_win[0].proc == (LONG)(size_t)other_proc, "the other procedure is untouched");
    CHECK_EQ_I(g_loadlib, 1);
    CHECK(strcmp(g_loadpath, "C:\\GAMES\\QUAKE2\\opengl32.dll") == 0, "its own path");
    CHECK_EQ_I(count_lines("!!! window 00001001: procedure"), 1);
    CHECK_EQ_I(count_lines("mglx pinned itself"), 1);
    CHECK_EQ_I(count_lines("context "), 1);
    CHECK(strstr(line_with("context "), " destroyed (wglDeleteContext) after 0 frame(s); "
                 "mglx stays pinned") != 0, "the destroy line says pinned");
    /* the chain still works: other -> mglx's -> the game's, and no context switches */
    g_ncall = g_ngame = g_nother = 0;
    CHECK_EQ_I(dispatch(HWND1, WM_ACTIVATEAPP, 1), 0x55);
    CHECK_EQ_I(g_nother, 1);
    CHECK_EQ_I(g_ngame, 1);
    CHECK_EQ_I(g_ncall, 0);
    /* a new context on the same window reuses mglx's procedure: no second subclass */
    sets = g_sets;
    c = wgl_create(HDC1, HWND1, 640, 480);
    CHECK(c != 0, "a context");
    CHECK_EQ_I(g_sets, sets);
    CHECK_EQ_I(count_lines("window 00001001: mglx's procedure is still installed"), 1);
    g_ncall = g_ngame = 0;
    dispatch(HWND1, WM_ACTIVATEAPP, 0);
    CHECK_EQ_I(called("grSstControl(2)"), 1);   /* once: no loop through the chain */
    CHECK_EQ_I(g_ngame, 1);
    /* delete again: still under the other procedure, pinned already - no second pin */
    CHECK_EQ_I(wgl_delete(c), 1);
    CHECK_EQ_I(g_loadlib, 1);
    CHECK(g_win[0].proc == (LONG)(size_t)other_proc, "untouched");
}

TEST(window_under_another_subclass_pins_once)
{
    CHECK_EQ_I(in_child(scn_subclassed_over), 0);
}

static void scn_detach(void)
{
    MglCtx *c;
    setup(0, 0);
    c = wgl_create(HDC1, HWND1, 640, 480);
    g_other_old = SetWindowLongA(HWND1, GWL_WNDPROC, (LONG)(size_t)other_proc);
    /* DllMain's detach (dll.c): FreeLibrary with the context still live */
    mgl_ctx_destroy(c, "FreeLibrary");
    CHECK_EQ_I(g_loadlib, 0);   /* never LoadLibraryA inside DllMain */
    CHECK_EQ_I(count_lines("!!! mglx is being unloaded (FreeLibrary with the context still "
                           "live) and cannot pin itself"), 1);
    CHECK(mgl_live == 0, "gone");
    CHECK_EQ_U(mgl_stats.heap_now, 0);
    /* with mglx's procedure on top, detach restores the game's */
    g_win[1].proc = (LONG)(size_t)game_proc;
    c = wgl_create(HDC2, HWND2, 640, 480);
    mgl_ctx_destroy(c, "FreeLibrary");
    CHECK(g_win[1].proc == (LONG)(size_t)game_proc, "restored");
    CHECK_EQ_I(g_loadlib, 0);
}

TEST(window_at_freelibrary_never_pins)
{
    CHECK_EQ_I(in_child(scn_detach), 0);
}

static void scn_window_gone(void)
{
    MglCtx *c;
    int sets;
    setup(0, 0);
    /* the window is destroyed before the context: WM_NCDESTROY takes the hook off */
    c = wgl_create(HDC1, HWND1, 640, 480);
    g_ngame = 0;
    CHECK_EQ_I(dispatch(HWND1, WM_NCDESTROY, 0), 0x55);
    CHECK_EQ_I(g_ngame, 1);
    CHECK(g_win[0].proc == (LONG)(size_t)game_proc, "restored at WM_NCDESTROY");
    CHECK(c->wg.old_proc == 0, "the context knows");
    CHECK_EQ_I(count_lines("window 00001001 destroyed"), 1);
    g_win[0].alive = 0;
    sets = g_sets;
    CHECK_EQ_I(wgl_delete(c), 1);
    CHECK_EQ_I(g_sets, sets);
    CHECK_EQ_I(g_loadlib, 0);
    /* a window that went without mglx seeing it: GetWindowLongA fails */
    g_win[0].alive = 1;
    g_win[0].proc = (LONG)(size_t)game_proc;
    c = wgl_create(HDC1, HWND1, 640, 480);
    CHECK(g_win[0].proc == win_self(), "a fresh subclass (the entry was cleared)");
    g_win[0].alive = 0;
    CHECK_EQ_I(wgl_delete(c), 1);
    CHECK_EQ_I(count_lines("window 00001001 is gone"), 1);
    CHECK_EQ_I(g_loadlib, 0);
    /* every entry is free again: four windows can be hooked in turn */
    {
        int i;
        for (i = 0; i < WIN_HOOKS; i++)
            CHECK(win_hooks[i].hwnd == 0, "free");
    }
}

TEST(window_destroyed_first)
{
    CHECK_EQ_I(in_child(scn_window_gone), 0);
}

static void scn_ignore_activate(void)
{
    MglCtx *c;
    setup("MGLX_IGNORE_ACTIVATE", "1");
    c = wgl_create(HDC1, HWND1, 640, 480);
    CHECK(c != 0, "a context");
    CHECK_EQ_I(g_sets, 0);
    CHECK(g_win[0].proc == (LONG)(size_t)game_proc, "not subclassed");
    CHECK_EQ_I(count_lines("MGLX_IGNORE_ACTIVATE=1: the window is not subclassed"), 1);
    g_ncall = 0;
    dispatch(HWND1, WM_ACTIVATEAPP, 0);
    CHECK_EQ_I(g_ncall, 0);
    CHECK_EQ_I(wgl_delete(c), 1);
    CHECK_EQ_I(g_sets, 0);
    /* a failed SetWindowLongA: the context still opens, the window is left alone */
    setup(0, 0);
    g_set_fail = 1;
    c = wgl_create(HDC1, HWND1, 640, 480);
    CHECK(c != 0 && c->wg.old_proc == 0, "opened, not hooked");
    CHECK_EQ_I(count_lines("!!! window 00001001: SetWindowLongA(GWL_WNDPROC) failed"), 1);
    CHECK(win_hooks[0].hwnd == 0, "no entry left behind");
    g_set_fail = 0;
    CHECK_EQ_I(wgl_delete(c), 1);
    CHECK(g_win[0].proc == (LONG)(size_t)game_proc, "untouched");
}

TEST(window_left_alone_when_asked_or_when_it_fails)
{
    CHECK_EQ_I(in_child(scn_ignore_activate), 0);
}

MUNIT_MAIN("minigl wgl.c + window.c: pixel format, context, swap, procs, window",
    RUN(resolution_map);
    RUN(the_one_pixel_format);
    RUN(choose_and_set_pixel_format);
    RUN(create_make_current_delete);
    RUN(create_failures_leave_nothing_behind);
    RUN(a_destroy_reentered_from_inside_does_nothing);
    RUN(swap_buffers_and_interval);
    RUN(get_proc_address_six_names_and_one_line_per_miss);
    RUN(get_string_pointers_live_as_long_as_the_context);
    RUN(window_activation_drives_the_pass_through);
    RUN(window_under_another_subclass_pins_once);
    RUN(window_at_freelibrary_never_pins);
    RUN(window_destroyed_first);
    RUN(window_left_alone_when_asked_or_when_it_fails);
)
