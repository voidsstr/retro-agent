/*
 * glprobe.c - a self-checking OpenGL test program for an OpenGL ICD (our
 * MesaFX ICD on the Voodoo 5 6000 first, any other GL as the reference) - the
 * OpenGL counterpart of d3dprobe.c.
 *
 *   glprobe render [--tests a,b,...]   the correctness tests (default: every GP_DEFAULT row
 *                                      of glprobe.h's table)
 *   glprobe perf [--tests ...] [--frames N] [--fill L] [--tris N]
 *                                      the GP_PERF rows: frames per second, for A/B of a
 *                                      driver change - never part of correctness
 *   glprobe info                       the context's strings and bits, and every pixel format
 *   glprobe list                       the test table; no DLL, no window, nothing switched
 * Options for render / perf / info:
 *   --dll NAME     load NAME (an opengl32 replacement - retrogl.dll, 3dfxgl.dll) by name and
 *                  use ITS wglChoosePixelFormat / wglSetPixelFormat / wglDescribePixelFormat /
 *                  wglCreateContext / wglSwapBuffers: how Quake II's gl_driver and Quake III's
 *                  r_glDriver reach a game-local ICD. Without it: Microsoft's opengl32.dll and
 *                  GDI's ChoosePixelFormat / SetPixelFormat / SwapBuffers - the SYSTEM ICD,
 *                  how DOOM 3, Counter-Strike and Serious Sam TSE reach ours.
 *   --full         exclusive fullscreen: ChangeDisplaySettings(CDS_FULLSCREEN) to --res x
 *                  --bpp, a WS_POPUP window over it. Default: windowed, client area --res
 *                  (default 640x480).
 *   --res WxH --bpp 16|32 --pfd C,D,A,S (the pixel format asked for: colour, depth, alpha,
 *                  stencil bits; default 32,24,8,8 - 16,16,0,0 with --bpp 16)
 *   --hide-ext all|a,b   pretend these extensions are absent (all: a bare GL 1.1 ICD) -
 *                  every test that needs one must then SKIP, never fail: the check that the
 *                  gating works (glprobe_wine.sh runs it)
 *   --dump DIR     write every read-back frame (colour, stencil, depth) to DIR as a .gpd
 *                  file (glprobe_run.py --dump fetches them; --compare diffs two runs)
 *   --result PATH  also write the final RESULT json alone to PATH (written last, renamed
 *                  into place: a reader never sees half of it)
 *   --deadline S   start no test after S seconds (the runner's budget; 0 = none)
 *   --pace MS      raise the floor between display-mode switches (never below vcr_pace.h's
 *                  3 s; decimal, at most 30000 - anything else is refused before anything
 *                  switches)
 *   --log PATH     the log (default C:\glprobe.log), every line flushed
 *
 * EVERY TEST draws an ANALYTIC scene into the back buffer, reads it back with
 * glReadPixels (and the stencil and depth buffers where they matter) and
 * compares each sample with a value computed here (glprobe_math.h), within a
 * stated tolerance: no golden screenshot and no timing, so an emulated or slow
 * ICD gets the same verdict as a fast one. A test whose extension (or GL
 * version, or pixel-format bits) is absent is SKIPPED with the reason, never
 * failed; a draw the ICD drops (the background left everywhere it drew) is
 * NOT_DRAWN, never a pass. The tests live in glprobe_tests_<area>.c and are
 * registered in glprobe.h's table: this file runs whatever the table holds.
 * Every read-back is also a FRAME in the RESULT - its CRC-32, and with --dump
 * its bytes - so two runs (RETROGL_TNL_COMPACT=0 against 1, say) can be held
 * against each other pixel for pixel on the host.
 *
 * THE MONITOR (a 1998 CRT on .124: few modes, >= 3 s apart, never rapid-fire).
 * Every display-mode switch goes through vcr_pace.h: the CDS in and out with
 * --full, AND every wglCreateContext / wglDeleteContext - an ICD built on Glide
 * (ours, MesaFX; 3dfx's own) opens the board FULLSCREEN inside
 * wglCreateContext, at the window's client size snapped up to a Glide
 * resolution and the highest refresh the driver lists there (fxBestResolution
 * / fxBestRefresh), and gives the mode back in wglDeleteContext. That switch
 * happens inside the ICD where nothing here can see it, so both calls are
 * paced as switches whatever the ICD; a context that switches nothing costs
 * only the wait. The windowed client area is 640x480 by default for the same
 * reason: if a Glide ICD takes the screen, it takes the safest mode there is.
 * The RESULT says what the display was during the run ("mode_during",
 * "took_screen"), for glprobe_run.py to hold against the mode it gated.
 * A switch the gate refuses is not made, by any route: no context release, no
 * restore - the run ends with a RESULT error and the exit hold paces XP's
 * revert. A window that loses the foreground while a mode is held records
 * that unpaced switch and ends the run ("focus_lost") - from the moment
 * wglCreateContext is called whether or not it ever HAD the foreground, which
 * the RESULT says too ("had_foreground": glprobe_run.py halts a run that took
 * the screen without it). GL errors that never clear (16 drained) are a lost
 * context: that test fails and the run ends ("gl_lost"). WM_CLOSE (the runner's
 * graceful stop - never a hard kill, which would skip the ICD's and Glide's
 * DLL_PROCESS_DETACH) ends the run between tests and leaves through the same
 * paced switches ("closed").
 *
 * Every step is flushed to the log before the next, so a driver that hangs the
 * machine leaves the step it hung in. A RESULT is said before the context is
 * released (the step that can hang) and again, last, after it: the host reads
 * the LAST `RESULT {json}` line (or --result's file, written at the very end).
 */
#include <windows.h>
#include <tlhelp32.h>
#include <ctype.h>
#include <io.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "glprobe.h"
#include "vcr_pace.h"

#define GLPROBE_VERSION "1.0"

gp_info gp;
gp_gl gpgl;

/* ---- the log ---------------------------------------------------------------------- */
static FILE *g_log;
static char g_logpath[MAX_PATH] = "C:\\glprobe.log";

static void vsay(const char *fmt, va_list ap)
{
    va_list aq;
    va_copy(aq, ap);
    if (g_log) {
        vfprintf(g_log, fmt, ap);
        fputc('\n', g_log);
        fflush(g_log);
        FlushFileBuffers((HANDLE)_get_osfhandle(_fileno(g_log)));
    }
    vprintf(fmt, aq);
    printf("\n");
    fflush(stdout);
    va_end(aq);
}

static void say(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vsay(fmt, ap);
    va_end(ap);
}

void gp_say(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vsay(fmt, ap);
    va_end(ap);
}

double gp_now(void)
{
    LARGE_INTEGER f, t;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&t);
    return (double)t.QuadPart / (double)f.QuadPart;
}

/* ---- JSON accumulation -------------------------------------------------------------- */
static char g_json[262144];
static int g_jn;

static void jsv(const char *fmt, va_list ap)
{
    int room = (int)sizeof g_json - g_jn - 1, n;
    if (room <= 0)
        return;
    n = _vsnprintf(g_json + g_jn, room, fmt, ap);
    g_jn += (n < 0 || n >= room) ? room : n;
    g_json[g_jn] = 0;
}

static void js(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    jsv(fmt, ap);
    va_end(ap);
}

/* a JSON string, quoted and escaped (GL strings are the ICD's: anything) */
static void js_str(const char *s)
{
    char b[8];
    js("\"");
    for (; s && *s; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == '\\') {
            js("\\%c", c);
        } else if (c < 0x20 || c >= 0x7f) {
            _snprintf(b, sizeof b, "\\u%04x", c);
            b[sizeof b - 1] = 0;
            js("%s", b);
        } else {
            js("%c", c);
        }
    }
    js("\"");
}

/* md5 of a file and its size; 0 = not read */
static int md5_file(const char *path, char hex[33], unsigned long *size)
{
    static unsigned char b[65536];
    gpm_md5 m;
    FILE *f = fopen(path, "rb");
    size_t n;
    *size = 0;
    if (!f)
        return 0;
    gpm_md5_init(&m);
    while ((n = fread(b, 1, sizeof b, f)) > 0) {
        gpm_md5_update(&m, b, (unsigned)n);
        *size += (unsigned long)n;
    }
    fclose(f);
    gpm_md5_final(&m, hex);
    return 1;
}

/* ---- the ICD's entry points ---------------------------------------------------------- */
typedef HGLRC (WINAPI *PFN_CREATECONTEXT)(HDC);
typedef BOOL (WINAPI *PFN_DELETECONTEXT)(HGLRC);
typedef BOOL (WINAPI *PFN_MAKECURRENT)(HDC, HGLRC);
typedef PROC (WINAPI *PFN_GETPROCADDRESS)(LPCSTR);
typedef int (WINAPI *PFN_CHOOSEPF)(HDC, const PIXELFORMATDESCRIPTOR *);
typedef BOOL (WINAPI *PFN_SETPF)(HDC, int, const PIXELFORMATDESCRIPTOR *);
typedef int (WINAPI *PFN_DESCRIBEPF)(HDC, int, UINT, PIXELFORMATDESCRIPTOR *);
typedef BOOL (WINAPI *PFN_SWAPBUFFERS)(HDC);

static HMODULE g_gldll;
static const char *g_dll;               /* --dll: the DLL's own wgl* path; NULL = the system's */
static PFN_CREATECONTEXT p_wglCreateContext;
static PFN_DELETECONTEXT p_wglDeleteContext;
static PFN_MAKECURRENT p_wglMakeCurrent;
static PFN_GETPROCADDRESS p_wglGetProcAddress;
static PFN_CHOOSEPF p_wglChoosePixelFormat;
static PFN_SETPF p_wglSetPixelFormat;
static PFN_DESCRIBEPF p_wglDescribePixelFormat;
static PFN_SWAPBUFFERS p_wglSwapBuffers;

static char g_missing[1024];            /* the GL 1.1 / wgl names the DLL does not export */

static void *dll_fn(const char *name)
{
    void *f = (void *)GetProcAddress(g_gldll, name);
    if (!f && strlen(g_missing) + strlen(name) + 2 < sizeof g_missing) {
        if (g_missing[0])
            strcat(g_missing, " ");
        strcat(g_missing, name);
    }
    return f;
}

/* the DLL and every entry point it must export: 0 = not usable (g_missing) */
static int load_icd(void)
{
    g_gldll = LoadLibraryA(g_dll ? g_dll : "opengl32.dll");
    if (!g_gldll)
        return 0;
    g_missing[0] = 0;
    p_wglCreateContext = (PFN_CREATECONTEXT)dll_fn("wglCreateContext");
    p_wglDeleteContext = (PFN_DELETECONTEXT)dll_fn("wglDeleteContext");
    p_wglMakeCurrent = (PFN_MAKECURRENT)dll_fn("wglMakeCurrent");
    p_wglGetProcAddress = (PFN_GETPROCADDRESS)dll_fn("wglGetProcAddress");
    if (g_dll) {
        p_wglChoosePixelFormat = (PFN_CHOOSEPF)dll_fn("wglChoosePixelFormat");
        p_wglSetPixelFormat = (PFN_SETPF)dll_fn("wglSetPixelFormat");
        p_wglDescribePixelFormat = (PFN_DESCRIBEPF)dll_fn("wglDescribePixelFormat");
        p_wglSwapBuffers = (PFN_SWAPBUFFERS)dll_fn("wglSwapBuffers");
    }
#define GP_LOAD11(name, ret, args) gpgl.p_##name = (ret (APIENTRY *) args)dll_fn(#name);
    GP_GL11_FUNCS(GP_LOAD11)
#undef GP_LOAD11
    return g_missing[0] == 0;
}

/* extension entry points, once a context is current (wglGetProcAddress needs one) */
static void load_ext(void)
{
#define GP_LOADEXT(name, ret, args) \
    gpgl.p_##name = (ret (APIENTRY *) args)(void *)p_wglGetProcAddress(#name);
    GP_EXT_FUNCS(GP_LOADEXT)
#undef GP_LOADEXT
    /* GL 1.2's glDrawRangeElements under EXT_draw_range_elements' name too */
    if (!gpgl.p_glDrawRangeElements)
        gpgl.p_glDrawRangeElements =
            (void (APIENTRY *)(GLenum, GLuint, GLuint, GLsizei, GLenum, const GLvoid *))(void *)
                p_wglGetProcAddress("glDrawRangeElementsEXT");
}

/* ---- the window ------------------------------------------------------------------------ */
static HWND g_hwnd;
static HDC g_dc;
static HGLRC g_rc;
static int g_full, g_w = 640, g_h = 480, g_bpp = 32;
static int g_held;              /* a mode is (or may be) held: a CDS mode, a Glide context's */
static int g_active;            /* the window has had the foreground (WM_ACTIVATEAPP TRUE) */
static int g_ctx_begun;         /* wglCreateContext has been called: a Glide ICD's DirectDraw
                                 * hook may hold the screen on this window from here on */
static int g_focus_lost;        /* ... and lost it while a mode was held */
static int g_teardown;          /* the run is over: the paced releases have begun */
static int g_close_asked;       /* WM_CLOSE: the runner's graceful stop */
static int g_gl_lost;           /* the GL error flags never cleared: the context is lost */
static double g_t0, g_deadline_s;
static int g_deadline_hit;

static LRESULT CALLBACK wndproc(HWND h, UINT m, WPARAM w, LPARAM l)
{
    /* the runner's stop (glprobe_run.py: taskkill without /f posts WM_CLOSE):
     * not DestroyWindow under a live context - the run ends between tests and
     * leaves through its paced switches */
    if (m == WM_CLOSE) {
        g_close_asked = 1;
        return 0;
    }
    /* Deactivated while a mode is held: DirectDraw's hook on this window (a
     * Glide ICD takes the screen through it) gives the desktop back right now
     * - a switch the gate did not pace. Record it, and end the run: carrying on
     * until something re-activates the window would switch the mode back in,
     * unpaced too. Once wglCreateContext has been CALLED that holds whether or
     * not the window ever had the foreground - XP's foreground lock may refuse
     * SetForegroundWindow to a LAUNCHed program, and DirectDraw's hook does
     * not care (the review of 2026-12-16; d3dprobe has no such exemption). Only
     * a deactivation BEFORE the context, in a window that never had the
     * foreground, loses nothing - Wine sends one while it maps a --full popup,
     * and a CDS_FULLSCREEN mode is not taken back on a focus change - and is
     * only logged. The RESULT says whether the window ever had the foreground
     * ("had_foreground"); glprobe_run.py halts a run that took the screen
     * without it. */
    if (m == WM_ACTIVATEAPP) {
        if (w)
            g_active = 1;
        if (!w && g_held && (g_active || g_ctx_begun)) {
            /* stamped whenever it comes: a switch may just have happened */
            vcr_pace_mark();
            /* ... but one our own paced release brings (Wine deactivates the
             * window as the context goes) ends nothing - the run is over */
            if (!g_teardown)
                g_focus_lost = 1;
        }
        say("  focus: WM_ACTIVATEAPP %s%s", w ? "TRUE" : "FALSE",
            !w && g_held && !g_active && !g_ctx_begun ?
                " (before the context, never had the foreground - nothing lost)" :
            !w && g_held && g_teardown ? " during the paced release - stamped, the run was over" :
            !w && g_held ? " - THE FOREGROUND WAS LOST, the run ends" : "");
    }
    return DefWindowProcA(h, m, w, l);
}

/* Once the foreground is lost, nothing more is dispatched: a re-activation
 * still queued would have DirectDraw switch the mode back in, unpaced, and the
 * run is ending anyway. */
static void pump(void)
{
    MSG msg;
    while (!g_focus_lost && PeekMessageA(&msg, NULL, 0, 0, PM_REMOVE)) {
        TranslateMessage(&msg);
        DispatchMessageA(&msg);
    }
}

int gp_running(void)
{
    if (g_deadline_s > 0 && !g_deadline_hit && gp_now() - g_t0 > g_deadline_s)
        g_deadline_hit = 1;
    return !g_focus_lost && !g_close_asked && !g_deadline_hit && !g_gl_lost;
}

/* Drains the GL error flags - at most GP_ERR_DRAIN of them (a GL has one a
 * kind, eight kinds). 1 = clear. An ICD whose errors never clear - a lost
 * context, a GL that answers an error to everything - kept the old unbounded
 * `while (glGetError() != GL_NO_ERROR);` spinning for ever with a mode held
 * and no message pumped, so not even WM_CLOSE could end it (the review of
 * 2026-12-16). */
#define GP_ERR_DRAIN 16

static int drain_gl_errors(void)
{
    int n;
    for (n = 0; n < GP_ERR_DRAIN; n++)
        if (glGetError() == GL_NO_ERROR)
            return 1;
    return 0;
}

static int current_mode(DEVMODEA *dm)
{
    memset(dm, 0, sizeof *dm);
    dm->dmSize = sizeof *dm;
    return EnumDisplaySettingsA(NULL, ENUM_CURRENT_SETTINGS, dm) != 0;
}

/* ---- the switches (vcr_pace.h) --------------------------------------------------------
 * --full, in: one paced CDS. 0 = the gate refused (g_vcr_pace_why) and nothing
 * was switched. The CDS answer is kept, not branched on before the switch is
 * recorded: a driver can program the CRTC and then fail it. */
static LONG g_cds_rc = 1;

static int set_mode(void)
{
    DEVMODEA dm;
    LONG r;
    memset(&dm, 0, sizeof dm);
    dm.dmSize = sizeof dm;
    dm.dmPelsWidth = (DWORD)g_w;
    dm.dmPelsHeight = (DWORD)g_h;
    dm.dmBitsPerPel = (DWORD)g_bpp;
    dm.dmFields = DM_PELSWIDTH | DM_PELSHEIGHT | DM_BITSPERPEL;
    if (!vcr_pace_before_switch())
        return 0;
    r = ChangeDisplaySettingsA(&dm, CDS_FULLSCREEN);
    vcr_pace_after_switch();
    g_held = 1;
    g_cds_rc = r;
    return 1;
}

/* --full, out. 0 = the gate refused: NOT restored - the mode is left for the
 * exit hold, which paces the revert XP makes as the process ends */
static int restore_mode(void)
{
    if (!vcr_pace_before_switch())
        return 0;
    g_held = 0;                         /* a deactivation from here on is ours */
    ChangeDisplaySettingsA(NULL, 0);
    vcr_pace_after_restore();
    return 1;
}

/* The context: a Glide ICD opens the board fullscreen inside wglCreateContext
 * - a switch, paced like one, and recorded whether or not a context came
 * back (the open can fail after the mode was set). NULL with g_vcr_pace_why
 * set: the gate refused and nothing was called. */
static HGLRC make_context(void)
{
    HGLRC rc;
    if (!vcr_pace_before_switch())
        return NULL;
    g_ctx_begun = 1;                    /* a deactivation from here on may be DirectDraw's */
    rc = p_wglCreateContext(g_dc);
    vcr_pace_after_switch();
    g_held = 1;
    return rc;
}

/* ... and wglDeleteContext gives that mode back. 0 = refused: the context -
 * and the mode a Glide ICD holds with it - is left for the exit hold. With
 * --full the CDS mode is still held afterwards (until restore_mode), so the
 * record keeps a temporary mode set. */
static int release_context(void)
{
    if (!vcr_pace_before_switch())
        return 0;
    g_held = g_full;                    /* a deactivation from here on is ours (or the CDS's) */
    p_wglMakeCurrent(NULL, NULL);
    p_wglDeleteContext(g_rc);
    g_rc = NULL;
    vcr_pace_after_switch_ex(g_full);
    return 1;
}

/* ---- the pixel format ----------------------------------------------------------------- */
static int g_req[4] = { 32, 24, 8, 8 }; /* --pfd: colour, depth, alpha, stencil */
static int g_pf;
static PIXELFORMATDESCRIPTOR g_pfd;

static int choose_pf(const PIXELFORMATDESCRIPTOR *want)
{
    return g_dll ? p_wglChoosePixelFormat(g_dc, want) : ChoosePixelFormat(g_dc, want);
}

static BOOL set_pf(int pf, const PIXELFORMATDESCRIPTOR *want)
{
    return g_dll ? p_wglSetPixelFormat(g_dc, pf, want) : SetPixelFormat(g_dc, pf, want);
}

static int describe_pf(int pf, PIXELFORMATDESCRIPTOR *out)
{
    memset(out, 0, sizeof *out);
    return g_dll ? p_wglDescribePixelFormat(g_dc, pf, sizeof *out, out)
                 : DescribePixelFormat(g_dc, pf, sizeof *out, out);
}

static const char *pf_accel(const PIXELFORMATDESCRIPTOR *p)
{
    if (!(p->dwFlags & PFD_GENERIC_FORMAT))
        return "icd";
    return (p->dwFlags & PFD_GENERIC_ACCELERATED) ? "mcd" : "generic";
}

static void js_pf(int pf, const PIXELFORMATDESCRIPTOR *p)
{
    js("{\"index\":%d,\"color\":%d,\"red\":%d,\"green\":%d,\"blue\":%d,\"alpha\":%d,\"depth\":%d,"
       "\"stencil\":%d,\"double\":%d,\"flags\":\"%08lx\",\"accel\":\"%s\"}", pf, p->cColorBits,
       p->cRedBits, p->cGreenBits, p->cBlueBits, p->cAlphaBits, p->cDepthBits, p->cStencilBits,
       (p->dwFlags & PFD_DOUBLEBUFFER) ? 1 : 0, (unsigned long)p->dwFlags, pf_accel(p));
}

/* ---- the extension string --------------------------------------------------------------- */
static char *g_ext;                     /* GL_EXTENSIONS, as the ICD gave it */
static const char *g_hide;              /* --hide-ext */
static int g_hide_all;

static int token_in(const char *list, const char *name, char sep)
{
    size_t n = strlen(name);
    const char *p = list;
    while (p && *p) {
        while (*p == sep || *p == ' ')
            p++;
        if (!strncmp(p, name, n) && (p[n] == 0 || p[n] == sep || p[n] == ' '))
            return 1;
        while (*p && *p != sep && *p != ' ')
            p++;
    }
    return 0;
}

/* what the ICD really has (state resets use this) */
static int real_has(const char *ext)
{
    return g_ext && token_in(g_ext, ext, ' ');
}

int gp_has(const char *ext)
{
    if (g_hide_all || (g_hide && token_in(g_hide, ext, ',')))
        return 0;
    return real_has(ext);
}

/* the GL version gating may count on: --hide-ext all is a bare GL 1.1 ICD */
int gp_version_at_least(int major, int minor)
{
    if (g_hide_all)
        return major < 1 || (major == 1 && minor <= 1);
    return gp.gl_major > major || (gp.gl_major == major && gp.gl_minor >= minor);
}

static int real_version_at_least(int major, int minor)
{
    return gp.gl_major > major || (gp.gl_major == major && gp.gl_minor >= minor);
}

/* ---- the current test --------------------------------------------------------------------- */
#define GP_MAX_TEX 64
#define GP_MAX_BUF 16
#define GP_MAX_FRAMES 48
typedef struct {
    char kind;                  /* 'c' colour RGBA8, 's' stencil 8, 'd' depth float32 */
    unsigned crc;
    char label[40];
    char file[64];              /* --dump: the file it went to ("" = not dumped) */
} gp_framerec;

static struct {
    const char *name, *area;
    unsigned flags;
    int perf;
    int checked, bad, bad_approx, max_err, n_err;
    double sum_err;
    int tol, approx;
    int skipped, hard_fail, logged, not_drawn;
    char skip_why[200];
    char nd_why[200];
    char first_bad[240];
    char extra[2048];
    int nextra;
    int tex_bits;               /* the narrowest stored texture channel queried (gp_tex_quant) */
    GLuint tex[GP_MAX_TEX];
    int ntex;
    GLuint buf[GP_MAX_BUF];
    int nbuf;
    gp_framerec frames[GP_MAX_FRAMES];
    int nframes, frames_dropped;
    char label[40];
    int seq;
} T;

static int g_pass, g_fail, g_approx, g_skip, g_ran, g_notdrawn, g_info;

void gp_skip(const char *fmt, ...)
{
    va_list ap;
    if (T.skipped)
        return;
    T.skipped = 1;
    va_start(ap, fmt);
    _vsnprintf(T.skip_why, sizeof T.skip_why - 1, fmt, ap);
    va_end(ap);
    T.skip_why[sizeof T.skip_why - 1] = 0;
    say("  %s: skipped - %s", T.name, T.skip_why);
}

void gp_not_drawn(const char *fmt, ...)
{
    va_list ap;
    if (T.not_drawn)
        return;
    T.not_drawn = 1;
    va_start(ap, fmt);
    _vsnprintf(T.nd_why, sizeof T.nd_why - 1, fmt, ap);
    va_end(ap);
    T.nd_why[sizeof T.nd_why - 1] = 0;
    say("  %s: NOT DRAWN - %s", T.name, T.nd_why);
}

int gp_need(const char *ext)
{
    if (gp_has(ext))
        return 1;
    gp_skip("%s not exposed", ext);
    return 0;
}

int gp_need_either(const char *a, const char *b)
{
    if (gp_has(a) || gp_has(b))
        return 1;
    gp_skip("neither %s nor %s exposed", a, b);
    return 0;
}

int gp_need_core(int major, int minor, const char *ext)
{
    if (gp_version_at_least(major, minor) || gp_has(ext))
        return 1;
    gp_skip("GL %d.%d (core) or %s needed - GL %d.%d%s, not exposed", major, minor, ext,
            gp.gl_major, gp.gl_minor, g_hide_all ? " hidden by --hide-ext all" : "");
    return 0;
}

int gp_need_bits(const char *what, int have, int min)
{
    if (have >= min)
        return 1;
    gp_skip("%s: this pixel format has %d bit(s), the test needs %d", what, have, min);
    return 0;
}

int gp_need_units(int n)
{
    if (!gp_need("GL_ARB_multitexture"))
        return 0;
    if (!gp_need_fn((const void *)gpgl.p_glActiveTextureARB, "glActiveTextureARB") ||
        !gp_need_fn((const void *)gpgl.p_glMultiTexCoord2fARB, "glMultiTexCoord2fARB"))
        return 0;
    if (gp.tex_units >= n)
        return 1;
    gp_skip("%d texture units needed, GL_MAX_TEXTURE_UNITS_ARB is %d", n, gp.tex_units);
    return 0;
}

/* an entry point the extension string promised and wglGetProcAddress did not
 * give: the ICD advertised what it lacks - a FAILURE, not a skip */
int gp_need_fn(const void *fn, const char *name)
{
    if (fn)
        return 1;
    T.hard_fail = 1;
    if (!T.first_bad[0]) {
        _snprintf(T.first_bad, sizeof T.first_bad - 1,
                  "%s: no entry point, though its extension is in GL_EXTENSIONS", name);
        T.first_bad[sizeof T.first_bad - 1] = 0;
    }
    say("  %s: FAIL - %s is listed but wglGetProcAddress gives no %s", T.name, name, name);
    return 0;
}

void gp_tol(int exact, int approx)
{
    T.tol = exact;
    T.approx = approx > exact ? approx : exact;
}

void gp_extra(const char *fmt, ...)
{
    va_list ap;
    int room = (int)sizeof T.extra - T.nextra - 1, n;
    if (room <= 0)
        return;
    va_start(ap, fmt);
    n = _vsnprintf(T.extra + T.nextra, room, fmt, ap);
    va_end(ap);
    T.nextra += (n < 0 || n >= room) ? room : n;
    T.extra[T.nextra] = 0;
}

static void record_bad(const char *line)
{
    if (!T.first_bad[0]) {
        strncpy(T.first_bad, line, sizeof T.first_bad - 1);
        T.first_bad[sizeof T.first_bad - 1] = 0;
    }
    if (T.logged++ < 12)
        say("  %s %s", T.name, line);
}

/* one sample of n channels (want[c] < 0: not compared) against got, each
 * channel within the test's band plus one step of its own framebuffer bits */
static int check_channels(const char *what, int x, int y, const unsigned char *got, const int *want,
                          const int *bits)
{
    int c, err = 0, bad = 0, bad_a = 0, d;
    char line[240];
    for (c = 0; c < 4; c++) {
        if (want[c] < 0)
            continue;
        d = abs((int)got[c] - want[c]);
        if (d > err)
            err = d;
        if (d > T.tol + gpm_quantum(bits[c]))
            bad = 1;
        if (d > T.approx + gpm_quantum(bits[c]))
            bad_a = 1;
    }
    T.checked++;
    T.n_err++;
    T.sum_err += err;
    if (err > T.max_err)
        T.max_err = err;
    if (bad) {
        char w[16];
        int k, n = 0;
        T.bad++;
        T.bad_approx += bad_a;
        for (k = 0; k < 4; k++)     /* the wanted channels, "--" where not compared */
            n += _snprintf(w + n, sizeof w - n, want[k] < 0 ? "--" : "%02x", want[k] & 255);
        w[sizeof w - 1] = 0;
        _snprintf(line, sizeof line - 1, "%s (%d,%d): got %02x%02x%02x%02x want %s err %d tol %d",
                  what, x, y, got[0], got[1], got[2], got[3], w, err, T.tol);
        line[sizeof line - 1] = 0;
        record_bad(line);
    }
    return !bad;
}

/* ---- read-back frames: CRC, label, --dump ---------------------------------------------- */
static const char *g_dumpdir;           /* --dump */
static int g_dump_ok = 1;

void gp_label(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    _vsnprintf(T.label, sizeof T.label - 1, fmt, ap);
    va_end(ap);
    T.label[sizeof T.label - 1] = 0;
}

/* the dump file: "GLPD", u32 width, u32 height, u8 kind (1 colour RGBA8, 2
 * stencil 8, 3 depth float32), u8 bytes a pixel, u16 0; then the rows as
 * glReadPixels gave them (bottom row first) */
static void dump_frame(gp_framerec *f, const void *data, int bpp)
{
    char name[64], path[MAX_PATH], lab[40];
    unsigned char hdr[16];
    int i, k = f->kind == 'c' ? 1 : f->kind == 's' ? 2 : 3;
    FILE *o;
    if (!g_dumpdir)
        return;
    for (i = 0; f->label[i] && i < (int)sizeof lab - 1; i++) {
        char c = f->label[i];
        lab[i] = (char)((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
                        c == '-' ? c : '_');
    }
    lab[i] = 0;
    _snprintf(name, sizeof name - 1, "%s_%02d%s%s_%c.gpd", T.name, T.seq, lab[0] ? "_" : "", lab,
              f->kind);
    name[sizeof name - 1] = 0;
    _snprintf(path, sizeof path - 1, "%s\\%s", g_dumpdir, name);
    path[sizeof path - 1] = 0;
    memcpy(hdr, "GLPD", 4);
    for (i = 0; i < 4; i++) {
        hdr[4 + i] = (unsigned char)(GP_BB >> (8 * i));
        hdr[8 + i] = (unsigned char)(GP_BB >> (8 * i));
    }
    hdr[12] = (unsigned char)k;
    hdr[13] = (unsigned char)bpp;
    hdr[14] = hdr[15] = 0;
    o = fopen(path, "wb");
    if (!o || fwrite(hdr, 1, 16, o) != 16 ||
        fwrite(data, (size_t)bpp, (size_t)GP_BB * GP_BB, o) != (size_t)GP_BB * GP_BB) {
        if (g_dump_ok)
            say("  dump: cannot write %s (error %lu) - frames from here are not dumped", path,
                GetLastError());
        g_dump_ok = 0;
        if (o)
            fclose(o);
        return;
    }
    fclose(o);
    strncpy(f->file, name, sizeof f->file - 1);
    f->file[sizeof f->file - 1] = 0;
}

static unsigned add_frame(char kind, const void *data, int bpp)
{
    unsigned crc = gpm_crc32(0, (const unsigned char *)data, (size_t)bpp * GP_BB * GP_BB);
    gp_framerec *f;
    T.seq++;
    if (T.nframes >= GP_MAX_FRAMES) {
        T.frames_dropped++;
        return crc;
    }
    f = &T.frames[T.nframes++];
    memset(f, 0, sizeof *f);
    f->kind = kind;
    f->crc = crc;
    memcpy(f->label, T.label, sizeof f->label);
    f->label[sizeof f->label - 1] = 0;
    if (g_dump_ok)
        dump_frame(f, data, bpp);
    return crc;
}

/* ---- the frame ------------------------------------------------------------------------------ */
static unsigned char g_rgba[GP_BB * GP_BB * 4];
static unsigned char g_sten[GP_BB * GP_BB];
static float g_depth[GP_BB * GP_BB];
static unsigned g_crc_rgba, g_crc_sten, g_crc_depth;
static int g_have_cube;

void gp_scene_matrices(void)
{
    /* object x, y in [0, GP_BB] -> the scene's pixels, z in [0,1] -> window depth z */
    static const GLfloat P[16] = { 2.0f / GP_BB, 0, 0, 0, 0, 2.0f / GP_BB, 0, 0, 0, 0, 2.0f, 0,
                                   -1.0f, -1.0f, -1.0f, 1.0f };
    glViewport(gp.vx, gp.vy, GP_BB, GP_BB);
    glDepthRange(0.0, 1.0);
    glMatrixMode(GL_PROJECTION);
    glLoadMatrixf(P);
    glMatrixMode(GL_MODELVIEW);
    glLoadIdentity();
}

int gp_has_cube(void)
{
    return g_have_cube;
}

static int g_have_combine, g_have_lodbias, g_have_vbo, g_have_2side, g_have_shpal;

void gp_unit_reset(int unit)
{
    if (gp.tex_units > 1 && gpgl.p_glActiveTextureARB)
        glActiveTextureARB(GL_TEXTURE0_ARB + unit);
    glDisable(GL_TEXTURE_2D);
    if (g_have_cube)
        glDisable(GL_TEXTURE_CUBE_MAP_ARB);
    glDisable(GL_TEXTURE_GEN_S);
    glDisable(GL_TEXTURE_GEN_T);
    glDisable(GL_TEXTURE_GEN_R);
    glDisable(GL_TEXTURE_GEN_Q);
    glBindTexture(GL_TEXTURE_2D, 0);
    if (g_have_cube)
        glBindTexture(GL_TEXTURE_CUBE_MAP_ARB, 0);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_MODULATE);
    if (g_have_combine) {
        glTexEnvf(GL_TEXTURE_ENV, GL_RGB_SCALE_ARB, 1.0f);
        glTexEnvf(GL_TEXTURE_ENV, GL_ALPHA_SCALE, 1.0f);
    }
    if (g_have_lodbias)
        glTexEnvf(GL_TEXTURE_FILTER_CONTROL_EXT, GL_TEXTURE_LOD_BIAS_EXT, 0.0f);
    if (gp.tex_units > 1 && gpgl.p_glClientActiveTextureARB)
        glClientActiveTextureARB(GL_TEXTURE0_ARB + unit);
    glDisableClientState(GL_TEXTURE_COORD_ARRAY);
    if (gp.tex_units > 1 && gpgl.p_glActiveTextureARB) {
        glActiveTextureARB(GL_TEXTURE0_ARB);
        if (gpgl.p_glClientActiveTextureARB)
            glClientActiveTextureARB(GL_TEXTURE0_ARB);
    }
}

/* every state a test may change, back to what the tests assume */
static void default_state(void)
{
    int u;
    gp_scene_matrices();
    glDisable(GL_BLEND);
    glDisable(GL_ALPHA_TEST);
    glDisable(GL_DEPTH_TEST);
    glDisable(GL_STENCIL_TEST);
    glDisable(GL_SCISSOR_TEST);
    glDisable(GL_CULL_FACE);
    glDisable(GL_POLYGON_OFFSET_FILL);
    glDisable(GL_COLOR_LOGIC_OP);
    glLogicOp(GL_COPY);
    glDisable(GL_DITHER);
    glDisable(GL_LIGHTING);
    glDisable(GL_FOG);
    glDisable(GL_NORMALIZE);
    if (g_have_shpal)
        glDisable(GL_SHARED_TEXTURE_PALETTE_EXT);
    if (g_have_2side && gpgl.p_glActiveStencilFaceEXT) {
        glDisable(GL_STENCIL_TEST_TWO_SIDE_EXT);
        glActiveStencilFaceEXT(GL_BACK);
        glStencilFunc(GL_ALWAYS, 0, ~0u);
        glStencilOp(GL_KEEP, GL_KEEP, GL_KEEP);
        glStencilMask(~0u);
        glActiveStencilFaceEXT(GL_FRONT);
    }
    if (g_have_vbo && gpgl.p_glBindBufferARB) {
        glBindBufferARB(GL_ARRAY_BUFFER_ARB, 0);
        glBindBufferARB(GL_ELEMENT_ARRAY_BUFFER_ARB, 0);
    }
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    glDepthMask(GL_TRUE);
    glStencilMask(~0u);
    glDepthFunc(GL_LESS);
    glBlendFunc(GL_ONE, GL_ZERO);
    glAlphaFunc(GL_ALWAYS, 0.0f);
    glStencilFunc(GL_ALWAYS, 0, ~0u);       /* both faces where they are separate (ATI) */
    glStencilOp(GL_KEEP, GL_KEEP, GL_KEEP);
    glShadeModel(GL_SMOOTH);
    glFrontFace(GL_CCW);
    glCullFace(GL_BACK);
    glPolygonOffset(0.0f, 0.0f);
    glColor4f(1.0f, 1.0f, 1.0f, 1.0f);
    glNormal3f(0.0f, 0.0f, 1.0f);
    glDisableClientState(GL_VERTEX_ARRAY);
    glDisableClientState(GL_COLOR_ARRAY);
    glDisableClientState(GL_NORMAL_ARRAY);
    for (u = gp.tex_units - 1; u >= 0; u--)
        gp_unit_reset(u);
    glScissor(gp.vx, gp.vy, GP_BB, GP_BB);
}

void gp_frame_ex(float r, float g, float b, float a, double depth, int stencil)
{
    pump();
    default_state();
    glClearColor(r, g, b, a);
    glClearDepth(depth);
    glClearStencil(stencil);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT | GL_STENCIL_BUFFER_BIT);
}

void gp_frame(float r, float g, float b, float a)
{
    gp_frame_ex(r, g, b, a, 1.0, 0);
}

static void swap(void)
{
    if (g_dll)
        p_wglSwapBuffers(g_dc);
    else
        SwapBuffers(g_dc);
}

void gp_show(void)
{
    swap();
    pump();
}

void gp_grab(void)
{
    memset(g_rgba, 0, sizeof g_rgba);
    glReadPixels(gp.vx, gp.vy, GP_BB, GP_BB, GL_RGBA, GL_UNSIGNED_BYTE, g_rgba);
    g_crc_rgba = add_frame('c', g_rgba, 4);
    T.label[0] = 0;
}

unsigned gp_last_crc(void)
{
    return g_crc_rgba;
}

const unsigned char *gp_px(int x, int y)
{
    if (x < 0) x = 0;
    if (y < 0) y = 0;
    if (x >= GP_BB) x = GP_BB - 1;
    if (y >= GP_BB) y = GP_BB - 1;
    return g_rgba + (y * GP_BB + x) * 4;
}

int gp_grab_stencil(void)
{
    if (gp.sbits <= 0)
        return 0;
    memset(g_sten, 0, sizeof g_sten);
    glReadPixels(gp.vx, gp.vy, GP_BB, GP_BB, GL_STENCIL_INDEX, GL_UNSIGNED_BYTE, g_sten);
    g_crc_sten = add_frame('s', g_sten, 1);
    T.label[0] = 0;
    return 1;
}

int gp_stencil_at(int x, int y)
{
    return g_sten[y * GP_BB + x];
}

unsigned gp_last_stencil_crc(void)
{
    return g_crc_sten;
}

int gp_grab_depth(void)
{
    if (gp.dbits <= 0)
        return 0;
    memset(g_depth, 0, sizeof g_depth);
    glReadPixels(gp.vx, gp.vy, GP_BB, GP_BB, GL_DEPTH_COMPONENT, GL_FLOAT, g_depth);
    g_crc_depth = add_frame('d', g_depth, 4);
    T.label[0] = 0;
    return 1;
}

double gp_depth_at(int x, int y)
{
    return g_depth[y * GP_BB + x];
}

unsigned gp_last_depth_crc(void)
{
    return g_crc_depth;
}

int gp_region_is(int x0, int y0, int x1, int y1, int r, int g, int b, int a, int tol)
{
    int x, y, want[4], bits[4], c;
    want[0] = r; want[1] = g; want[2] = b; want[3] = a;
    bits[0] = gp.rbits; bits[1] = gp.gbits; bits[2] = gp.bbits; bits[3] = gp.abits;
    for (y = y0; y < y1; y++)
        for (x = x0; x < x1; x++) {
            const unsigned char *p = gp_px(x, y);
            for (c = 0; c < 4; c++) {
                if (c == 3 && (a < 0 || gp.abits <= 0))
                    continue;
                if (abs((int)p[c] - want[c]) > tol + gpm_quantum(bits[c]))
                    return 0;
            }
        }
    return 1;
}

int gp_check_rgb(const char *what, int x, int y, int r, int g, int b)
{
    int want[4] = { r, g, b, -1 }, bits[4] = { gp.rbits, gp.gbits, gp.bbits, gp.abits };
    return check_channels(what, x, y, gp_px(x, y), want, bits);
}

int gp_check_rgba(const char *what, int x, int y, int r, int g, int b, int a)
{
    int want[4] = { r, g, b, gp.abits > 0 ? a : -1 };
    int bits[4] = { gp.rbits, gp.gbits, gp.bbits, gp.abits };
    return check_channels(what, x, y, gp_px(x, y), want, bits);
}

int gp_check_alpha(const char *what, int x, int y, int a)
{
    int want[4] = { -1, -1, -1, a }, bits[4] = { gp.rbits, gp.gbits, gp.bbits, gp.abits };
    if (gp.abits <= 0)
        return 1;
    return check_channels(what, x, y, gp_px(x, y), want, bits);
}

int gp_check_stencil(const char *what, int x, int y, int want)
{
    int mask = gp.sbits >= 8 ? 255 : (1 << gp.sbits) - 1, got = gp_stencil_at(x, y) & mask;
    char line[200];
    T.checked++;
    if (got == (want & mask))
        return 1;
    T.bad++;
    T.bad_approx++;
    _snprintf(line, sizeof line - 1, "%s (%d,%d): stencil got %d want %d", what, x, y, got,
              want & mask);
    line[sizeof line - 1] = 0;
    record_bad(line);
    return 0;
}

int gp_check_depth(const char *what, int x, int y, double want)
{
    int b = gp.dbits > 24 ? 24 : gp.dbits;
    double tol = 2.0 / (double)((1u << (b > 16 ? 16 : b)) - 1u) + 1e-6, got = gp_depth_at(x, y);
    char line[200];
    T.checked++;
    if (fabs(got - want) <= tol)
        return 1;
    T.bad++;
    T.bad_approx++;
    _snprintf(line, sizeof line - 1, "%s (%d,%d): depth got %.6f want %.6f tol %.6f", what, x, y,
              got, want, tol);
    line[sizeof line - 1] = 0;
    record_bad(line);
    return 0;
}

int gp_check_true(const char *what, int ok, const char *detail)
{
    char line[240];
    T.checked++;
    if (ok)
        return 1;
    T.bad++;
    T.bad_approx++;
    _snprintf(line, sizeof line - 1, "%s: %s", what, detail ? detail : "false");
    line[sizeof line - 1] = 0;
    record_bad(line);
    return 0;
}

/* ---- textures and buffers ---------------------------------------------------------------- */
static void track_tex(GLuint t)
{
    if (T.ntex < GP_MAX_TEX)
        T.tex[T.ntex++] = t;
}

static GLuint tex2d(int w, int h, GLenum ifmt, GLenum fmt, const unsigned char *px, GLenum minf,
                    GLenum magf, GLenum wrap)
{
    GLuint t = 0;
    glGenTextures(1, &t);
    track_tex(t);
    glBindTexture(GL_TEXTURE_2D, t);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, (GLint)minf);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, (GLint)magf);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, (GLint)wrap);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, (GLint)wrap);
    glTexImage2D(GL_TEXTURE_2D, 0, (GLint)ifmt, w, h, 0, fmt, GL_UNSIGNED_BYTE, px);
    return t;
}

GLuint gp_tex2d(int w, int h, const unsigned char *rgba, GLenum minf, GLenum magf, GLenum wrap)
{
    return tex2d(w, h, GL_RGBA8, GL_RGBA, rgba, minf, magf, wrap);
}

GLuint gp_tex2d_rgb(int w, int h, const unsigned char *rgb, GLenum minf, GLenum magf, GLenum wrap)
{
    return tex2d(w, h, GL_RGB8, GL_RGB, rgb, minf, magf, wrap);
}

/* a texture a test made itself (cube maps, compressed, mip chains): deleted
 * with the test's others when it ends */
void gp_track_tex(GLuint t)
{
    track_tex(t);
}

void gp_track_buf(GLuint b)
{
    if (T.nbuf < GP_MAX_BUF)
        T.buf[T.nbuf++] = b;
}

/* the bound texture's stored precision as an allowance in 8-bit units: 0 for
 * 8 bits or more, one step of the narrowest stored channel otherwise (an ICD
 * free to keep GL_RGBA8 as 4444 or 565 rounds every texel) */
int gp_tex_quant(GLenum target)
{
    GLint r = 0, g = 0, b = 0, a = 0;
    int m;
    glGetTexLevelParameteriv(target, 0, GL_TEXTURE_RED_SIZE, &r);
    glGetTexLevelParameteriv(target, 0, GL_TEXTURE_GREEN_SIZE, &g);
    glGetTexLevelParameteriv(target, 0, GL_TEXTURE_BLUE_SIZE, &b);
    glGetTexLevelParameteriv(target, 0, GL_TEXTURE_ALPHA_SIZE, &a);
    m = r;
    if (g && g < m) m = g;
    if (b && b < m) m = b;
    if (a && a < m) m = a;
    if (m > 0 && (!T.tex_bits || m < T.tex_bits))
        T.tex_bits = m;
    return m <= 0 || m >= 8 ? 0 : gpm_quantum(m);
}

void gp_rect(float x0, float y0, float x1, float y1, float z)
{
    glBegin(GL_QUADS);
    glVertex3f(x0, y0, z);
    glVertex3f(x1, y0, z);
    glVertex3f(x1, y1, z);
    glVertex3f(x0, y1, z);
    glEnd();
}

void gp_rect_uv(float x0, float y0, float x1, float y1, float z, float u0, float v0, float u1,
                float v1)
{
    glBegin(GL_QUADS);
    glTexCoord2f(u0, v0);
    glVertex3f(x0, y0, z);
    glTexCoord2f(u1, v0);
    glVertex3f(x1, y0, z);
    glTexCoord2f(u1, v1);
    glVertex3f(x1, y1, z);
    glTexCoord2f(u0, v1);
    glVertex3f(x0, y1, z);
    glEnd();
}

/* the best edge clamp the ICD has: CLAMP_TO_EDGE (GL 1.2, EXT/SGIS_texture_edge_clamp) or CLAMP */
GLenum gp_clamp(void)
{
    if (gp_version_at_least(1, 2) || gp_has("GL_EXT_texture_edge_clamp") ||
        gp_has("GL_SGIS_texture_edge_clamp"))
        return GL_CLAMP_TO_EDGE;
    return GL_CLAMP;
}

/* perf: frames and seconds into the entry */
void gp_perf_frames_done(int frames, double seconds)
{
    gp_extra(",\"frames\":%d,\"seconds\":%.3f,\"fps\":%.2f", frames, seconds,
             seconds > 0 ? frames / seconds : 0.0);
}

/* the window as the projection (perf): object x/y = window pixels, z = depth */
void gp_window_matrices(void)
{
    GLfloat P[16] = { 0 };
    P[0] = 2.0f / (GLfloat)gp.w;
    P[5] = 2.0f / (GLfloat)gp.h;
    P[10] = 2.0f;
    P[12] = -1.0f;
    P[13] = -1.0f;
    P[14] = -1.0f;
    P[15] = 1.0f;
    glViewport(0, 0, gp.w, gp.h);
    glMatrixMode(GL_PROJECTION);
    glLoadMatrixf(P);
    glMatrixMode(GL_MODELVIEW);
    glLoadIdentity();
}

/* ---- the test table ------------------------------------------------------------------------ */
typedef struct gp_test {
    const char *name, *area;
    unsigned flags;
    const char *what;
    void (*fn)(void);
} gp_test;

static const gp_test g_tests[] = {
#define GP_ROW(name, area, flags, what) { #name, #area, flags, what, gpt_##name },
    GLPROBE_TESTS(GP_ROW)
#undef GP_ROW
};
#define GP_NTESTS ((int)(sizeof g_tests / sizeof g_tests[0]))

static int g_nent;

static void entry_sep(void)
{
    js(g_nent++ ? "," : "");
}

static void begin_test(const gp_test *t)
{
    memset(&T, 0, sizeof T);
    T.name = t->name;
    T.area = t->area;
    T.flags = t->flags;
    T.perf = (t->flags & GP_PERF) != 0;
    T.tol = T.approx = 2;
    /* an earlier call's errors are not this test's - but errors that never
     * clear are a lost context: this test fails and the run ends (gp_running) */
    if (!drain_gl_errors()) {
        char line[128];
        _snprintf(line, sizeof line - 1, "GL errors did not clear before the test (%d drained) - "
                  "the context is lost, the run ends", GP_ERR_DRAIN);
        line[sizeof line - 1] = 0;
        T.hard_fail = 1;
        g_gl_lost = 1;
        record_bad(line);
    }
}

static const char *kind_name(char k)
{
    return k == 'c' ? "rgba" : k == 's' ? "stencil" : "depth";
}

static void end_test(double secs)
{
    GLenum e;
    char errs[64] = "";
    const char *status;
    int n = 0, i, info = (T.flags & GP_INFO) != 0;
    while ((e = glGetError()) != GL_NO_ERROR && n++ < 8) {
        size_t k = strlen(errs);
        _snprintf(errs + k, sizeof errs - k - 1, "%s%04x", k ? " " : "", (unsigned)e);
        errs[sizeof errs - 1] = 0;
    }
    if (errs[0] && !T.skipped) {
        char line[128];
        _snprintf(line, sizeof line - 1, "GL error(s) %s raised by the test's calls", errs);
        line[sizeof line - 1] = 0;
        T.hard_fail = 1;
        record_bad(line);
    }
    if (T.ntex)
        glDeleteTextures(T.ntex, T.tex);
    if (T.nbuf && gpgl.p_glDeleteBuffersARB) {
        if (gpgl.p_glBindBufferARB) {
            glBindBufferARB(GL_ARRAY_BUFFER_ARB, 0);
            glBindBufferARB(GL_ELEMENT_ARRAY_BUFFER_ARB, 0);
        }
        glDeleteBuffersARB(T.nbuf, T.buf);
    }
    if (T.skipped && !T.hard_fail) {
        status = "skip";
        g_skip++;
    } else if (T.hard_fail) {
        status = "fail";
        g_fail++;
    } else if (T.not_drawn && !T.bad) {
        status = "not_drawn";
        g_notdrawn++;
    } else if (T.perf && !T.bad) {
        status = "ran";
        g_ran++;
    } else if (!T.checked) {
        status = "fail";                /* a test that compared nothing is not a pass */
        g_fail++;
        record_bad("no sample was checked");
    } else if (info) {
        status = "info";                /* compared and reported, never a failure */
        g_info++;
    } else if (T.bad_approx || (T.bad && T.approx <= T.tol)) {
        status = "fail";
        g_fail++;
    } else if (T.bad) {
        status = "approx";
        g_approx++;
    } else {
        status = "pass";
        g_pass++;
    }
    say("  %s: %s - %d checked, %d bad, max error %d, mean %.2f (tol %d%s%s)%s", T.name, status,
        T.checked, T.bad, T.max_err, T.n_err ? T.sum_err / T.n_err : 0.0, T.tol,
        T.approx > T.tol ? ", approx " : "", T.approx > T.tol ? "band" : "",
        info ? " [informational]" : "");
    entry_sep();
    js("{\"name\":\"%s\",\"area\":\"%s\",\"status\":\"%s\",\"checked\":%d,\"bad\":%d,"
       "\"max_err\":%d,\"mean_err\":%.3f,\"tol\":%d", T.name, T.area, status, T.checked, T.bad,
       T.max_err, T.n_err ? T.sum_err / T.n_err : 0.0, T.tol);
    if (T.approx > T.tol || info)
        js(",\"approx_tol\":%d,\"bad_approx\":%d,\"approx_ok\":%s,\"exact_ok\":%s", T.approx,
           T.bad_approx, T.bad_approx || T.hard_fail ? "false" : "true",
           T.bad || T.hard_fail ? "false" : "true");
    if (info)
        js(",\"informational\":true");
    js(",\"ms\":%d", (int)(secs * 1000.0));
    if (T.tex_bits)
        js(",\"tex_bits\":%d", T.tex_bits);
    js(",\"skipped\":");
    if (T.skipped)
        js_str(T.skip_why);
    else
        js("null");
    if (T.not_drawn) {
        js(",\"not_drawn\":");
        js_str(T.nd_why);
    }
    if (T.first_bad[0]) {
        js(",\"first_bad\":");
        js_str(T.first_bad);
    }
    js(",\"frames\":[");
    for (i = 0; i < T.nframes; i++) {
        js("%s{\"kind\":\"%s\",\"crc\":\"%08x\"", i ? "," : "", kind_name(T.frames[i].kind),
           T.frames[i].crc);
        if (T.frames[i].label[0]) {
            js(",\"label\":");
            js_str(T.frames[i].label);
        }
        if (T.frames[i].file[0])
            js(",\"file\":\"%s\"", T.frames[i].file);
        js("}");
    }
    js("]");
    if (T.frames_dropped)
        js(",\"frames_not_recorded\":%d", T.frames_dropped);
    js("%s}", T.extra);
}

static void run_one(const gp_test *t)
{
    double t0 = gp_now();
    say("test %s (%s)", t->name, t->area);
    begin_test(t);
    if (!g_gl_lost)                     /* a lost context draws nothing worth comparing */
        t->fn();
    end_test(gp_now() - t0);
}

static const gp_test *find_test(const char *name)
{
    int i;
    for (i = 0; i < GP_NTESTS; i++)
        if (!strcmp(g_tests[i].name, name))
            return &g_tests[i];
    return NULL;
}

/* an entry for a name that is not run (unknown, or a perf test in render) - a failure */
static void not_run(const char *name, const char *why)
{
    say("test %s: NOT RUN - %s", name, why);
    entry_sep();
    js("{\"name\":");
    js_str(name);
    js(",\"status\":\"fail\",\"checked\":0,\"bad\":0,\"max_err\":0,\"skipped\":null,\"error\":");
    js_str(why);
    js(",\"frames\":[]}");
    g_fail++;
}

/* ---- the run -------------------------------------------------------------------------------- */
static const char *g_mode = "render";
static const char *g_tests_arg;
static const char *g_resultpath;
static DEVMODEA g_dm_before, g_dm_during;
static int g_have_during;

static void js_mode(const char *key, const DEVMODEA *dm)
{
    js(",\"%s\":{\"w\":%lu,\"h\":%lu,\"bpp\":%lu,\"hz\":%lu}", key, (unsigned long)dm->dmPelsWidth,
       (unsigned long)dm->dmPelsHeight, (unsigned long)dm->dmBitsPerPel,
       (unsigned long)dm->dmDisplayFrequency);
}

static int took_screen(void)
{
    return g_have_during && (g_dm_during.dmPelsWidth != g_dm_before.dmPelsWidth ||
                             g_dm_during.dmPelsHeight != g_dm_before.dmPelsHeight ||
                             g_dm_during.dmBitsPerPel != g_dm_before.dmBitsPerPel ||
                             g_dm_during.dmDisplayFrequency != g_dm_before.dmDisplayFrequency);
}

/* the switches an ICD and the stack read from the environment: every
 * RETROGL_*, FX_*, MESA_*, SSTH3_* / SSTV2_* / SSTVB_* / SST_*, H3_*, GLIDE*,
 * RETRO_GLIDE_* and RETRO3DFX_* variable this process sees - the evidence of
 * which arm ran (glprobe_run.py --env sets them; our Glide's AA opt-in
 * RETRO_GLIDE_AA_LFB_READ and the H3_MEM_CLOCK override among them). The Glide
 * also reads the glide registry keys when a name is absent here (hwcGetenv):
 * glprobe_run.py keeps those in its record. */
static void js_env(void)
{
    static const char *const pre[] = { "RETROGL_", "FX_", "MESA_", "SSTH3_", "SSTV2_", "SSTVB_",
                                       "SST_", "H3_", "GLIDE", "RETRO_GLIDE_", "RETRO3DFX_" };
    char *blk = GetEnvironmentStringsA(), *p;
    int n = 0, k;
    js(",\"env\":{");
    for (p = blk; p && *p; p += strlen(p) + 1) {
        char name[128], *eq = strchr(p, '=');
        size_t ln;
        if (!eq || eq == p)
            continue;
        ln = (size_t)(eq - p) < sizeof name - 1 ? (size_t)(eq - p) : sizeof name - 1;
        memcpy(name, p, ln);
        name[ln] = 0;
        for (k = 0; k < (int)(sizeof pre / sizeof pre[0]); k++)
            if (!_strnicmp(name, pre[k], strlen(pre[k])))
                break;
        if (k == (int)(sizeof pre / sizeof pre[0]))
            continue;
        js(n++ ? "," : "");
        js_str(name);
        js(":");
        js_str(eq + 1);
    }
    js("}");
    if (blk)
        FreeEnvironmentStringsA(blk);
}

/* every loaded module that is part of the GL stack (opengl32, the ICD, Glide,
 * any *gl*, *icd*, *3dfx* DLL), with its size and md5 - which build ran */
static char g_modjson[4096];

static void collect_modules(void)
{
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, GetCurrentProcessId());
    MODULEENTRY32 me;
    int n = 0, len = 0;
    len += _snprintf(g_modjson + len, sizeof g_modjson - len - 1, "[");
    if (snap != INVALID_HANDLE_VALUE) {
        memset(&me, 0, sizeof me);
        me.dwSize = sizeof me;
        if (Module32First(snap, &me)) {
            do {
                char low[MAX_MODULE_NAME32 + 1], hex[33], path[2 * MAX_PATH];
                unsigned long size = 0;
                int i, j;
                for (i = 0; me.szModule[i] && i < MAX_MODULE_NAME32; i++)
                    low[i] = (char)tolower((unsigned char)me.szModule[i]);
                low[i] = 0;
                if (!strcmp(low, "glprobe.exe") ||
                    !(strstr(low, "gl") || strstr(low, "icd") || strstr(low, "3dfx") ||
                      strstr(low, "glide")))
                    continue;
                if (!md5_file(me.szExePath, hex, &size))
                    strcpy(hex, "unread");
                for (i = j = 0; me.szExePath[i] && j < (int)sizeof path - 2; i++) {
                    if (me.szExePath[i] == '\\' || me.szExePath[i] == '"')
                        path[j++] = '\\';
                    path[j++] = me.szExePath[i];
                }
                path[j] = 0;
                if (len < (int)sizeof g_modjson - 600)
                    len += _snprintf(g_modjson + len, sizeof g_modjson - len - 1,
                                     "%s{\"name\":\"%s\",\"path\":\"%s\",\"size\":%lu,\"md5\":\"%s\"}",
                                     n++ ? "," : "", low, path, size, hex);
                say("module %s %lu bytes md5 %s", me.szExePath, size, hex);
            } while (Module32Next(snap, &me));
        }
        CloseHandle(snap);
    }
    _snprintf(g_modjson + len, sizeof g_modjson - len - 1, "]");
    g_modjson[sizeof g_modjson - 1] = 0;
}

/* the RESULT's opening members: what was asked, what the ICD is, what it gave */
static void js_head(void)
{
    const char *v = (const char *)glGetString(GL_VENDOR), *r = (const char *)glGetString(GL_RENDERER),
               *ver = (const char *)glGetString(GL_VERSION);
    js("{\"mode\":\"%s\",\"tool\":\"glprobe\",\"version\":\"%s\",\"via\":\"%s\",\"dll\":", g_mode,
       GLPROBE_VERSION, g_dll ? "dll" : "opengl32");
    js_str(g_dll ? g_dll : "opengl32.dll");
    js(",\"window\":\"%s\",\"w\":%d,\"h\":%d,\"bpp\":%d", g_full ? "fullscreen" : "windowed", gp.w,
       gp.h, g_full ? g_bpp : (int)g_dm_before.dmBitsPerPel);
    js_mode("desktop", &g_dm_before);
    if (g_have_during)
        js_mode("mode_during", &g_dm_during);
    js(",\"took_screen\":%s", took_screen() ? "true" : "false");
    if (g_full)
        js(",\"cds\":%ld", (long)g_cds_rc);
    js(",\"gl\":{\"vendor\":");
    js_str(v);
    js(",\"renderer\":");
    js_str(r);
    js(",\"version\":");
    js_str(ver);
    js(",\"extensions\":");
    js_str(g_ext);
    js("},\"pfd_asked\":{\"color\":%d,\"depth\":%d,\"alpha\":%d,\"stencil\":%d},\"pixel_format\":",
       g_req[0], g_req[1], g_req[2], g_req[3]);
    js_pf(g_pf, &g_pfd);
    js(",\"gl_bits\":{\"r\":%d,\"g\":%d,\"b\":%d,\"a\":%d,\"depth\":%d,\"stencil\":%d},"
       "\"max_texture\":%d,\"texture_units\":%d,\"max_cube\":%d", gp.rbits, gp.gbits, gp.bbits,
       gp.abits, gp.dbits, gp.sbits, gp.max_tex, gp.tex_units, gp.max_cube);
    js_env();
    js(",\"modules\":%s", g_modjson);
    if (g_dumpdir) {
        js(",\"dump\":");
        js_str(g_dumpdir);
    }
    if (g_hide) {
        js(",\"hide_ext\":");
        js_str(g_hide_all ? "all" : g_hide);
    }
}

/* the RESULT alone, to --result's path: written to PATH.tmp and renamed, so
 * the runner never reads half of it */
static void write_result_file(const char *line)
{
    char tmp[MAX_PATH + 8];
    FILE *f;
    if (!g_resultpath)
        return;
    _snprintf(tmp, sizeof tmp - 1, "%s.tmp", g_resultpath);
    tmp[sizeof tmp - 1] = 0;
    f = fopen(tmp, "wb");
    if (!f) {
        say("  result file: cannot write %s (error %lu)", tmp, GetLastError());
        return;
    }
    fputs(line, f);
    fputc('\n', f);
    fclose(f);
    if (!MoveFileExA(tmp, g_resultpath, MOVEFILE_REPLACE_EXISTING))
        say("  result file: cannot rename %s to %s (error %lu)", tmp, g_resultpath, GetLastError());
}

static char g_line[sizeof g_json + 2048];

static void say_line_and_file(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    _vsnprintf(g_line, sizeof g_line - 1, fmt, ap);
    va_end(ap);
    g_line[sizeof g_line - 1] = 0;
    say("RESULT %s", g_line);
    write_result_file(g_line);
}

/* g_json holds the head and an OPEN "tests" list (say_result closes it); until
 * then it holds nothing, or fail_early's whole object */
static int g_tests_open;
/* a paced switch the teardown was refused (the context release, the desktop
 * restore): said in the RESULT's "error", with the tests kept */
static char g_teardown_err[300];

/* the closing members after the tests list: the counts, and what cut the run
 * short or went wrong after it (one "error": not a pass) */
static void say_result(const char *stage)
{
    char tail[1024], err[640] = "";
    _snprintf(tail, sizeof tail - 1, "],\"pass\":%d,\"approx\":%d,\"fail\":%d,\"skipped\":%d,"
              "\"not_drawn\":%d,\"info\":%d,\"ran\":%d,\"stage\":\"%s\",\"seconds\":%.1f%s%s%s%s%s",
              g_pass, g_approx, g_fail, g_skip, g_notdrawn, g_info, g_ran, stage, gp_now() - g_t0,
              g_close_asked ? ",\"closed\":true" : ",\"closed\":false",
              g_deadline_hit ? ",\"deadline\":true" : ",\"deadline\":false",
              g_focus_lost ? ",\"focus_lost\":true" : ",\"focus_lost\":false",
              /* whether the window ever had the foreground: without it a deactivation
               * (DirectDraw's unpaced revert) may never have been seen at all */
              g_active ? ",\"had_foreground\":true" : ",\"had_foreground\":false",
              g_gl_lost ? ",\"gl_lost\":true" : "");
    tail[sizeof tail - 1] = 0;
    if (g_focus_lost)
        strcat(err, "the window lost the foreground while a mode was held - run ended");
    else if (g_gl_lost)
        strcat(err, "GL errors did not clear - the context is lost, run ended");
    else if (g_close_asked)
        strcat(err, "stopped by WM_CLOSE - the run was cut short");
    else if (g_deadline_hit)
        strcat(err, "--deadline passed - the tests left were not run");
    if (g_teardown_err[0]) {
        if (err[0])
            strcat(err, "; ");
        strncat(err, g_teardown_err, sizeof err - strlen(err) - 1);
    }
    if (err[0])
        say_line_and_file("%s%s,\"error\":\"%s\"}", g_json, tail, err);
    else
        say_line_and_file("%s%s}", g_json, tail);
}

/* a paced switch of the teardown refused: the RESULT says so - and keeps the
 * tests (said once already, "before_release"; a bare error line written last
 * to --result would have replaced them), or fail_early's error */
static void say_teardown_refused(const char *what)
{
    _snprintf(g_teardown_err, sizeof g_teardown_err - 1, "%s: %s - the mode is left for the exit hold",
              what, g_vcr_pace_why ? g_vcr_pace_why : "refused");
    g_teardown_err[sizeof g_teardown_err - 1] = 0;
    if (g_tests_open) {
        say_result("teardown_refused");
    } else if (g_jn > 0 && g_json[g_jn - 1] == '}') {
        g_json[--g_jn] = 0;             /* fail_early's object: one more member */
        js(",\"teardown_error\":");
        js_str(g_teardown_err);
        js("}");
        say_line_and_file("%s", g_json);
    } else {
        say_line_and_file("{\"mode\":\"%s\",\"tool\":\"glprobe\",\"error\":\"%s\"}", g_mode, g_teardown_err);
    }
}

/* a RESULT for a run that never got to its tests */
static int fail_early(int rc, const char *fmt, ...)
{
    char why[512];
    va_list ap;
    va_start(ap, fmt);
    _vsnprintf(why, sizeof why - 1, fmt, ap);
    va_end(ap);
    why[sizeof why - 1] = 0;
    g_jn = 0;
    g_json[0] = 0;
    js("{\"mode\":\"%s\",\"tool\":\"glprobe\",\"version\":\"%s\",\"via\":\"%s\",\"dll\":", g_mode,
       GLPROBE_VERSION, g_dll ? "dll" : "opengl32");
    js_str(g_dll ? g_dll : "opengl32.dll");
    js(",\"window\":\"%s\",\"error\":", g_full ? "fullscreen" : "windowed");
    js_str(why);
    if (g_dm_before.dmPelsWidth)
        js_mode("desktop", &g_dm_before);
    /* a context that was made (and failed after): the mode it had, as say_result's */
    if (g_have_during) {
        js_mode("mode_during", &g_dm_during);
        js(",\"took_screen\":%s", took_screen() ? "true" : "false");
    }
    if (g_ctx_begun)
        js(",\"had_foreground\":%s", g_active ? "true" : "false");
    js_env();
    js("}");
    say_line_and_file("%s", g_json);
    return rc;
}

static void list_tests(void)
{
    int i;
    g_jn = 0;
    js("{\"mode\":\"list\",\"tool\":\"glprobe\",\"version\":\"%s\",\"tests\":[", GLPROBE_VERSION);
    for (i = 0; i < GP_NTESTS; i++) {
        const char *kind = g_tests[i].flags & GP_PERF ? "perf" :
                           g_tests[i].flags & GP_INFO ? "info" :
                           g_tests[i].flags & GP_DEFAULT ? "default" : "explicit";
        say("%-20s %-9s %-8s %s", g_tests[i].name, g_tests[i].area, kind, g_tests[i].what);
        js("%s{\"name\":\"%s\",\"area\":\"%s\",\"kind\":\"%s\",\"what\":", i ? "," : "",
           g_tests[i].name, g_tests[i].area, kind);
        js_str(g_tests[i].what);
        js("}");
    }
    js("]}");
    say_line_and_file("%s", g_json);
}

/* the window: windowed, its CLIENT area g_w x g_h with the top-left at the
 * screen's (0,0) - the scene is the client's top-left GP_BB square, so it is
 * on screen on any desktop - and topmost, so no console covers the pixels
 * glReadPixels owns; fullscreen, a WS_POPUP over the whole mode */
static HWND make_window(void)
{
    WNDCLASSA wc;
    RECT rc;
    DWORD style = g_full ? WS_POPUP : WS_OVERLAPPEDWINDOW, ex = WS_EX_TOPMOST;
    memset(&wc, 0, sizeof wc);
    wc.style = CS_OWNDC | CS_HREDRAW | CS_VREDRAW;
    wc.lpfnWndProc = wndproc;
    wc.hInstance = GetModuleHandleA(NULL);
    wc.lpszClassName = "glprobe";
    wc.hCursor = LoadCursorA(NULL, (LPCSTR)IDC_ARROW);
    RegisterClassA(&wc);
    SetRect(&rc, 0, 0, g_w, g_h);
    if (!g_full)
        AdjustWindowRectEx(&rc, style, FALSE, ex);
    return CreateWindowExA(ex, "glprobe", "glprobe", style | WS_VISIBLE | WS_CLIPCHILDREN |
                           WS_CLIPSIBLINGS, g_full ? 0 : rc.left, g_full ? 0 : rc.top,
                           rc.right - rc.left, rc.bottom - rc.top, NULL, NULL, wc.hInstance, NULL);
}

/* 0 = the GL error flags never cleared (drain_gl_errors): no test may run */
static int query_context(void)
{
    const char *e = (const char *)glGetString(GL_EXTENSIONS), *v = (const char *)glGetString(GL_VERSION);
    GLint i = 0;
    g_ext = _strdup(e ? e : "");
    gp.gl_major = 1;
    gp.gl_minor = 0;
    if (v)
        sscanf(v, "%d.%d", &gp.gl_major, &gp.gl_minor);
    glGetIntegerv(GL_RED_BITS, &i); gp.rbits = i; i = 0;
    glGetIntegerv(GL_GREEN_BITS, &i); gp.gbits = i; i = 0;
    glGetIntegerv(GL_BLUE_BITS, &i); gp.bbits = i; i = 0;
    glGetIntegerv(GL_ALPHA_BITS, &i); gp.abits = i; i = 0;
    glGetIntegerv(GL_DEPTH_BITS, &i); gp.dbits = i; i = 0;
    glGetIntegerv(GL_STENCIL_BITS, &i); gp.sbits = i; i = 0;
    glGetIntegerv(GL_MAX_TEXTURE_SIZE, &i); gp.max_tex = i; i = 1;
    if (real_has("GL_ARB_multitexture"))
        glGetIntegerv(GL_MAX_TEXTURE_UNITS_ARB, &i);
    gp.tex_units = i < 1 ? 1 : i > 8 ? 8 : i;
    i = 0;
    g_have_cube = real_has("GL_ARB_texture_cube_map") || real_has("GL_EXT_texture_cube_map") ||
                  real_version_at_least(1, 3);
    if (g_have_cube)
        glGetIntegerv(GL_MAX_CUBE_MAP_TEXTURE_SIZE_ARB, &i);
    gp.max_cube = i;
    g_have_combine = real_has("GL_ARB_texture_env_combine") ||
                     real_has("GL_EXT_texture_env_combine") || real_version_at_least(1, 3);
    g_have_lodbias = real_has("GL_EXT_texture_lod_bias") || real_version_at_least(1, 4);
    g_have_vbo = real_has("GL_ARB_vertex_buffer_object");
    g_have_2side = real_has("GL_EXT_stencil_two_side");
    g_have_shpal = real_has("GL_EXT_shared_texture_palette");
    if (!drain_gl_errors())
        return 0;
    glPixelStorei(GL_PACK_ALIGNMENT, 1);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    glReadBuffer((g_pfd.dwFlags & PFD_DOUBLEBUFFER) ? GL_BACK : GL_FRONT);
    return 1;
}

int main(int argc, char **argv)
{
    int i, rc = 0, list = 0, bad_res = 0, bad_pfd = 0, pfd_given = 0;
    DWORD pace;
    const char *bad_pace = NULL;
    PIXELFORMATDESCRIPTOR want;

    /* A crash must die at once, not sit behind a Watson / "has encountered a
     * problem" box: that box keeps the process - and a fullscreen mode it
     * set - alive until someone at the box clicks it, and the fullscreen mode
     * hides it. The box is driven remotely; nobody is at .124's CRT. */
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
    g_t0 = gp_now();
    gp.frames = 100;
    gp.fill_layers = 8;
    gp.tris = 20000;
    for (i = 1; i < argc; i++) {
        const char *a = argv[i], *v = i + 1 < argc ? argv[i + 1] : NULL;
        if (!strcmp(a, "--res") && v) {
            if (sscanf(v, "%dx%d", &g_w, &g_h) != 2)
                bad_res = 1;
            i++;
        }
        else if (!strcmp(a, "--bpp") && v) { g_bpp = atoi(v); i++; }
        else if (!strcmp(a, "--pfd") && v) {
            if (sscanf(v, "%d,%d,%d,%d", &g_req[0], &g_req[1], &g_req[2], &g_req[3]) != 4)
                bad_pfd = 1;
            pfd_given = 1;
            i++;
        }
        else if (!strcmp(a, "--frames") && v) { gp.frames = atoi(v); i++; }
        else if (!strcmp(a, "--fill") && v) { gp.fill_layers = atoi(v); i++; }
        else if (!strcmp(a, "--tris") && v) { gp.tris = atoi(v); i++; }
        else if (!strcmp(a, "--pace") && v) {
            /* atoi("-1") was a floor of 0xFFFFFFFF ms: refused, not wrapped */
            if (vcr_pace_parse_ms(v, &pace))
                vcr_pace_set_min(pace);
            else
                bad_pace = v;
            i++;
        }
        else if (!strcmp(a, "--tests") && v) { g_tests_arg = v; i++; }
        else if (!strcmp(a, "--dll") && v) { g_dll = v; i++; }
        else if (!strcmp(a, "--hide-ext") && v) { g_hide = v; g_hide_all = !strcmp(v, "all"); i++; }
        else if (!strcmp(a, "--deadline") && v) { g_deadline_s = atof(v); i++; }
        else if (!strcmp(a, "--dump") && v) { g_dumpdir = v; i++; }
        else if (!strcmp(a, "--result") && v) { g_resultpath = v; i++; }
        else if (!strcmp(a, "--log") && v) {
            strncpy(g_logpath, v, sizeof g_logpath - 1);
            i++;
        }
        else if (!strcmp(a, "--full")) g_full = 1;
        else if (!strcmp(a, "--list")) list = 1;
        else if (a[0] != '-') g_mode = a;
    }
    if (!strcmp(g_mode, "list"))
        list = 1;
    g_log = fopen(g_logpath, "w");
    say("glprobe %s %s: %s %dx%d%s, %s", GLPROBE_VERSION, g_mode, g_full ? "fullscreen" : "windowed",
        g_w, g_h, g_full ? (g_bpp == 16 ? "x16" : "x32") : "", g_dll ? g_dll : "opengl32.dll");
    if (list) {
        list_tests();
        return 0;
    }
    if (bad_pace)
        return fail_early(2, "--pace %s: decimal milliseconds, 0 to %u", bad_pace, VCR_PACE_MAX_MS);
    /* refused before anything is loaded, created or switched */
    if (strcmp(g_mode, "render") && strcmp(g_mode, "perf") && strcmp(g_mode, "info"))
        return fail_early(2, "unknown mode %s: render, perf, info or list", g_mode);
    if (bad_res || g_w < GP_BB || g_h < GP_BB || g_w > 2048 || g_h > 1536)
        return fail_early(2, "--res: WxH from %dx%d to 2048x1536", GP_BB, GP_BB);
    if (g_bpp != 16 && g_bpp != 32)
        return fail_early(2, "--bpp %d: 16 or 32", g_bpp);
    if (bad_pfd || g_req[0] < 8 || g_req[0] > 32 || g_req[1] < 0 || g_req[1] > 32 || g_req[2] < 0 ||
        g_req[2] > 16 || g_req[3] < 0 || g_req[3] > 16)
        return fail_early(2, "--pfd C,D,A,S: colour 8-32, depth 0-32, alpha 0-16, stencil 0-16");
    if (gp.frames < 1 || gp.frames > 100000 || gp.fill_layers < 0 || gp.fill_layers > 64 ||
        gp.tris < 2 || gp.tris > 120000)
        return fail_early(2, "--frames 1-100000, --fill 0-64, --tris 2-120000");
    if (g_deadline_s < 0 || g_deadline_s > 86400)
        return fail_early(2, "--deadline: seconds, 0 (none) to 86400");
    if (g_dumpdir && !CreateDirectoryA(g_dumpdir, NULL) && GetLastError() != ERROR_ALREADY_EXISTS)
        return fail_early(2, "--dump %s: cannot create the directory (error %lu)", g_dumpdir,
                          GetLastError());
    if (!pfd_given && g_full && g_bpp == 16) {
        g_req[0] = 16;
        g_req[1] = 16;
        g_req[2] = 0;
        g_req[3] = 0;
    }
    current_mode(&g_dm_before);
    say("desktop %lux%lux%lu @ %lu Hz", (unsigned long)g_dm_before.dmPelsWidth,
        (unsigned long)g_dm_before.dmPelsHeight, (unsigned long)g_dm_before.dmBitsPerPel,
        (unsigned long)g_dm_before.dmDisplayFrequency);
    if (!load_icd()) {
        if (!g_gldll)
            return fail_early(3, "LoadLibrary(%s) failed, error %lu", g_dll ? g_dll : "opengl32.dll",
                              GetLastError());
        return fail_early(3, "%s does not export: %s", g_dll ? g_dll : "opengl32.dll", g_missing);
    }
    say("step: %s loaded", g_dll ? g_dll : "opengl32.dll");

    /* --full: the switch in, before the window that covers it */
    if (g_full) {
        say("step: ChangeDisplaySettings %dx%dx%d CDS_FULLSCREEN", g_w, g_h, g_bpp);
        if (!set_mode())
            return fail_early(2, "ChangeDisplaySettings not made: %s", g_vcr_pace_why);
        say("  -> %ld", (long)g_cds_rc);
    }
    g_hwnd = make_window();
    pump();
    g_dc = g_hwnd ? GetDC(g_hwnd) : NULL;
    gp.full = g_full;
    gp.w = g_w;
    gp.h = g_h;
    gp.vx = 0;
    gp.vy = g_h - GP_BB;
    if (!g_dc) {
        rc = fail_early(3, "no window (error %lu)", GetLastError());
        goto teardown;
    }
    /* the client area IS --res, or no context is made: the scene sits at gp.vy =
     * g_h - GP_BB, and a Glide ICD opens fxBestResolution / fxBestRefresh of the
     * CLIENT's size. Windows caps an overlapped window at the desktop's tracking
     * size (WM_GETMINMAXINFO): --res 1024x768 on a 1024x768 desktop gives a smaller
     * client - a misplaced scene, and a mode and refresh nobody gated */
    {
        RECT cr = { 0, 0, 0, 0 };
        if (!GetClientRect(g_hwnd, &cr) || cr.right - cr.left != g_w || cr.bottom - cr.top != g_h) {
            rc = fail_early(2, "the window's client area is %ldx%ld, not --res %dx%d (a window "
                            "may not be larger than the desktop allows) - no context made",
                            (long)(cr.right - cr.left), (long)(cr.bottom - cr.top), g_w, g_h);
            goto teardown;
        }
    }
    SetForegroundWindow(g_hwnd);
    pump();

    /* the pixel format, through the route asked for */
    memset(&want, 0, sizeof want);
    want.nSize = sizeof want;
    want.nVersion = 1;
    want.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
    want.iPixelType = PFD_TYPE_RGBA;
    want.cColorBits = (BYTE)g_req[0];
    want.cDepthBits = (BYTE)g_req[1];
    want.cAlphaBits = (BYTE)g_req[2];
    want.cStencilBits = (BYTE)g_req[3];
    want.iLayerType = PFD_MAIN_PLANE;
    say("step: %s(colour %d, depth %d, alpha %d, stencil %d)",
        g_dll ? "wglChoosePixelFormat" : "ChoosePixelFormat", g_req[0], g_req[1], g_req[2], g_req[3]);
    g_pf = choose_pf(&want);
    if (g_pf <= 0) {
        rc = fail_early(3, "%s chose no pixel format (error %lu)",
                        g_dll ? "wglChoosePixelFormat" : "ChoosePixelFormat", GetLastError());
        goto teardown;
    }
    describe_pf(g_pf, &g_pfd);
    say("  -> #%d: colour %d (%d%d%d%d), depth %d, stencil %d, %s, %s", g_pf, g_pfd.cColorBits,
        g_pfd.cRedBits, g_pfd.cGreenBits, g_pfd.cBlueBits, g_pfd.cAlphaBits, g_pfd.cDepthBits,
        g_pfd.cStencilBits, (g_pfd.dwFlags & PFD_DOUBLEBUFFER) ? "double" : "single",
        pf_accel(&g_pfd));
    if (!set_pf(g_pf, &g_pfd)) {
        rc = fail_early(3, "%s(#%d) failed (error %lu)", g_dll ? "wglSetPixelFormat" : "SetPixelFormat",
                        g_pf, GetLastError());
        goto teardown;
    }

    /* the context: a Glide ICD takes the screen here (paced) */
    say("step: wglCreateContext (a Glide ICD opens the board here)");
    g_rc = make_context();
    if (!g_rc) {
        if (g_vcr_pace_why) {
            rc = fail_early(2, "wglCreateContext not made: %s", g_vcr_pace_why);
            goto teardown;
        }
        rc = fail_early(3, "wglCreateContext failed (error %lu)", GetLastError());
        goto teardown;
    }
    if (!p_wglMakeCurrent(g_dc, g_rc)) {
        rc = fail_early(3, "wglMakeCurrent failed (error %lu)", GetLastError());
        goto teardown;
    }
    pump();
    g_have_during = current_mode(&g_dm_during);
    say("  -> context; display now %lux%lux%lu @ %lu Hz%s", (unsigned long)g_dm_during.dmPelsWidth,
        (unsigned long)g_dm_during.dmPelsHeight, (unsigned long)g_dm_during.dmBitsPerPel,
        (unsigned long)g_dm_during.dmDisplayFrequency,
        took_screen() ? " - THE CONTEXT TOOK THE SCREEN" : "");
    load_ext();
    if (!query_context()) {
        g_gl_lost = 1;
        rc = fail_early(3, "GL errors did not clear after the context was made (%d drained) - a lost "
                        "context; no test run", GP_ERR_DRAIN);
        goto teardown;
    }
    collect_modules();
    say("GL_VENDOR %s", (const char *)glGetString(GL_VENDOR));
    say("GL_RENDERER %s", (const char *)glGetString(GL_RENDERER));
    say("GL_VERSION %s", (const char *)glGetString(GL_VERSION));
    say("GL_EXTENSIONS %s", g_ext);
    say("bits r%d g%d b%d a%d depth %d stencil %d; max texture %d, %d unit(s), cube %d", gp.rbits,
        gp.gbits, gp.bbits, gp.abits, gp.dbits, gp.sbits, gp.max_tex, gp.tex_units, gp.max_cube);

    g_jn = 0;
    js_head();
    if (!strcmp(g_mode, "info")) {
        PIXELFORMATDESCRIPTOR p;
        int n = describe_pf(1, &p), k;
        js(",\"pixel_formats_count\":%d,\"pixel_formats\":[", n);
        for (k = 1; k <= n && k <= 96; k++) {
            describe_pf(k, &p);
            js(k > 1 ? "," : "");
            js_pf(k, &p);
        }
        js("],\"tests\":[");
        g_tests_open = 1;
    } else {
        js(",\"tests\":[");
        g_tests_open = 1;
        if (g_tests_arg) {
            char list_buf[1024], *p, *q;
            strncpy(list_buf, g_tests_arg, sizeof list_buf - 1);
            list_buf[sizeof list_buf - 1] = 0;
            for (p = list_buf; p && *p; p = q) {
                const gp_test *t;
                q = strchr(p, ',');
                if (q)
                    *q++ = 0;
                if (!*p)
                    continue;
                if (!gp_running())
                    break;
                t = find_test(p);
                if (!t)
                    not_run(p, "unknown test (glprobe list)");
                else if ((strcmp(g_mode, "perf") == 0) != ((t->flags & GP_PERF) != 0))
                    not_run(p, (t->flags & GP_PERF) ? "a perf test: run it with glprobe perf" :
                            "a correctness test: run it with glprobe render");
                else
                    run_one(t);
            }
        } else {
            unsigned want_flag = !strcmp(g_mode, "perf") ? GP_PERF : GP_DEFAULT;
            for (i = 0; i < GP_NTESTS && gp_running(); i++)
                if (g_tests[i].flags & want_flag)
                    run_one(&g_tests[i]);
        }
    }
    pump();                             /* a deactivation still queued is seen now */
    /* the results, flushed BEFORE the release - the step that can hang the
     * machine; said again, last, once the context is gone */
    say_result("before_release");

teardown:
    g_teardown = 1;
    if (g_rc) {
        say("step: wglDeleteContext (a Glide ICD gives the mode back here)");
        if (!release_context()) {
            say_teardown_refused("context not released");
            return 4;
        }
    }
    if (g_dc)
        ReleaseDC(g_hwnd, g_dc);
    if (g_hwnd)
        DestroyWindow(g_hwnd);
    if (g_full && g_held) {
        say("step: ChangeDisplaySettings(NULL) - the desktop back");
        if (!restore_mode()) {
            say_teardown_refused("desktop not restored");
            return 4;
        }
    }
    if (rc)
        return rc;
    say_result("done");
    if (g_focus_lost)
        return 5;
    if (g_close_asked || g_deadline_hit)
        return 6;
    return (g_fail || g_approx) ? 1 : 0;
}
