/*
 * d3dprobe.c - a self-checking Direct3D 8 test program for the display
 * driver's Direct3D HAL (and for any other driver, as the reference).
 *
 *   d3dprobe caps                   adapter, driver, D3DCAPS8 and the formats
 *                                   the HAL accepts - no device is created,
 *                                   no mode is switched. "zmatch": for the
 *                                   X8R8G8B8 and R5G6B5 adapter/target formats,
 *                                   CheckDeviceFormat and CheckDepthStencilMatch
 *                                   of D24X8, D24S8 and D16 - how the runtime
 *                                   maps the HAL's Z list before any device
 *                                   exists - and "hal_fullscreen":
 *                                   CheckDeviceType of a fullscreen HAL
 *                                   device in each (0 for X8R8G8B8 on a
 *                                   VSA-100: Diag\D3D32 is off)
 *   d3dprobe render [--full] [--res WxH] [--bpp 16|32] [--noz] [--zfmt d16|d24x8|d24s8]
 *             [--tests a,b,...]
 *             one HAL device, then each test draws into the back buffer, the
 *             back buffer is LOCKED and read back, and the pixels are compared
 *             with values computed here (the scene is analytic) - no golden
 *             screenshot and no timing: an emulated or slow box gets the same
 *             verdict as a fast one. Windowed by default (the desktop's depth);
 *             --full is exclusive fullscreen, which is how games run.
 *             --noz: no depth buffer (EnableAutoDepthStencil FALSE) - the
 *             colour path alone (renderMode + colour fastfill, no aux buffer
 *             write); clears are TARGET only and ztest is skipped.
 *             --zfmt: ask for THIS depth format (EnableAutoDepthStencil on),
 *             not the one d3dprobe would pick - a device a HAL must REFUSE
 *             (a 16 bpp target with D24S8 on a Banshee/Voodoo3 or a VSA-100
 *             without Diag\D3D32) is then asked for as an application would.
 *             The RESULT says which format was asked ("zfmt") either way.
 *   d3dprobe perf [--full [--novsync]] [--res WxH] [--bpp N] [--frames N]
 *             textured triangles per second and frames per second (--novsync:
 *             fullscreen presents immediately, so the number is the chip's).
 *   d3dprobe perf --fill L [--tex 0|1|2] [--zt] [--blend] [--point] [--minify K] ...
 *             FILL RATE: L full-screen quads a frame (0-64; 0 = Clear + Present
 *             only, the control), so "mpix_s" = L * w * h * fps. --tex: texture
 *             stages (default 1: a 256x256 R5G6B5 checker mapped 1:1, MODULATE);
 *             --zt: Z test + write, each layer nearer (every pixel passes);
 *             --blend: SRCALPHA/INVSRCALPHA; --point: point sampling instead of
 *             bilinear; --minify K: K texels a pixel, no mip levels. Divide
 *             mpix_s by the core clock (`vcrctl clock get`, read BEFORE the
 *             run, never during) for pixels per clock.
 *   d3dprobe perf --scene setup [--tex 0|1] [--tris N] ...
 *             THE TRIANGLE PATH (design G47 5.3): N triangles a frame (default
 *             20000, 1-100000), legs of 2 px, at fixed pseudo-random places,
 *             one Clear and one Present a frame - "tris_s" is the HAL's setup
 *             and transport, not fill. --tex 0: diffuse only; 1 (default): a
 *             64x64 checker MODULATE. --novsync for the HAL's number.
 *   d3dprobe perf --prim list|strip|fan [--tex 0|1|2] ...
 *             THE STRIP PATH (design G49 section 6): 64 primitives of 300
 *             triangles of about 1 px^2 a frame - strips, fans, or the strips'
 *             triangles as a TRIANGLELIST (the proven path, what
 *             Diag\D3DFastSetup bit 2 is measured against): "tris_s" and
 *             "us_per_tri". --tex: texture stages (default 1, a 64x64 checker
 *             MODULATE; 2 adds a second stage). --novsync for the HAL's number.
 *   --pace MS  raise the floor between display-mode switches (never below
 *             vcr_pace.h's 3 s; decimal, at most 30000 - anything else is
 *             refused before anything switches); only --full switches modes.
 *
 * With --full: a switch vcr_pace.h cannot pace (its lock held by a stuck tool,
 * a stamp that never stops moving) is not made - the run ends with a RESULT
 * "error" naming why, and a device still up is left for the exit hold. A
 * window that loses the foreground while the device is fullscreen (the
 * runtime gives the desktop back at that moment, unpaced) has that switch
 * recorded, ends the run and says "focus_lost":true, rather than let a
 * re-activation switch in again.
 *
 * Tests: clear flat gouraud tex modulate blend ztest bigtex (default), mip (explicit:
 * --tests mip. On the 86Box Voodoo3 XP's own 3dfx driver samples level 0 at
 * every size too - the emulator's LOD, not a driver fault - so it is not in
 * the default gate; it is the check to run on silicon)
 *
 * The VSA-100 texture path (vcr-kmd Diag\D3DBigTex; explicit, never in the
 * default list): tex512 tex1024 tex2048 (an 8x8-cell R5G6B5 texture of that
 * size, its LAST cell green - a chip that samples only part of it never shows
 * green), mip2048 (a full 2048 chain, one colour a level, levels 0-4 selected
 * by texel:pixel ratio - before, at and after the 256 level TBIG's base names),
 * tex8888 (A8R8G8B8), dxt1 dxt3 dxt5 (128x128, solid 4x4 blocks; the log
 * reports LockRect's pitch against a block row's), texhigh (~20 MB of textures
 * first, so the probe texture lands above 16 MB). Each is SKIPPED, not failed,
 * when the HAL does not offer its size or format; the RESULT counts
 * "skipped" and gives "max_texture".
 *
 * Glide's command FIFOs (vcr-kmd only; the stale command FIFO guard, G01):
 * VCR_ESC_FIFO is read - a QUERY, reads only - before the device is created
 * and again after it is released, and every RESULT made after the first read
 * carries them as "cmdfifo":{"before":..,"after":..} (baseSize words, on,
 * status, the guard's answer and counters; "after" is null when it was not
 * read - a device whose release the pace gate refused is never read under,
 * and both RESULT lines of that run say so; perf flushes its RESULT before
 * the release too, "after":null, and says it again with "after" once the
 * device is gone). A FIFO a Glide program left ON
 * drops every Direct3D triangle while clears still work: a banner says so
 * before the run, and d3dprobe_run.py fails a run whose FIFO was on before
 * AND still on after, or not read after ("STALE COMMAND FIFO (G01) - not a
 * HAL result"). On another driver the escape is not answered, nothing is
 * read and no "cmdfifo" is written.
 * fifo (explicit, never in the default list): a blue clear, the flat quad,
 * then a 64x64 R5G6B5 2x2 checker created after the device (low in the heap
 * on a windowed device - inside Glide's default FIFO window), read back; and,
 * after the release, both FIFOs off, the 2D engine still on (VCR_ESC_2D_STATS)
 * and, when a FIFO was on before, the guard's reset counted. The bug it names:
 * flat 0000ff (the clear), checker 000000, cmdFifo0 baseSize 1fe after.
 *
 * Perspective texturing (vcr-kmd Diag\D3DFastSetup bit 4 - TMU1 takes W from
 * W0 - and the first perspective checks d3dprobe has; explicit, never in the
 * default list): texpersp (one stage) and tex2persp (two: the stripes are
 * TMU1's) draw one quad with rhw 1 on its left edge and 1/4 on its right over
 * 8-texel vertical stripes, and check 92 columns against the perspective-
 * correct u - see test_persp; tex2persp_fogv is tex2persp under vertex fog
 * (no fog factor), where Wfbi is not the rhw. Every other textured check
 * draws rhw = 1, so a stale TMU W passes them.
 *
 * The iterated colour, exactly (vcr-kmd Diag\D3DFastSetup bit 0 - the colour
 * as one packed sARGB write; explicit, never in the default list): iterexact
 * draws one gouraud quad, blend off, with distinct integer colours and alphas
 * at its corners, and checks the corner pixels' colour at tolerance 0 on a
 * 32 bpp target (8 on 16 bpp) and their alpha through alpha test EQUAL - see
 * test_iterexact. It prints a CRC32 of each frame's quad, which boot A
 * (D3DFastSetup 0) and boot D (0x03, 0x13) must print the same.
 *
 * The Direct3D command FIFO (vcr-kmd Diag\D3DCmdFifo, design G47; explicit,
 * never in the default list, and path-agnostic - they pass on the direct path
 * too, so d3dprobe_run.py --expect-fifo on|off reads event 515 after the run):
 * fifolap draws 32768 triangles a frame - four layers of 64x64 tiles, a little
 * over three laps of the ring (two with D3DFastSetup bit 0's packed colour:
 * d3dprobe_run.py --expect-wraps defaults to 2) - and checks all 16384 tile
 * centres a frame against the top layer, 3 frames; fifosync locks, fills and
 * draws one managed 8x8 texture 64 times in one frame and checks every cell
 * shows its own colour. See test_fifolap / test_fifosync.
 *
 * The 3D state a Glide program leaves behind (G03, vcr-kmd Diag\D3DSafe bit 1):
 * residue (explicit, never in the default list) draws one frame whose every
 * check is named after the residue class that breaks it - "fbi combine",
 * "tmu0 white/red/green/grey", "tmu1 two-stage", "depth pass/reject/pass far",
 * "row <y> x<x>" (24) - and a second frame, "cover <where>" (5): see
 * test_residue. On a clean chip it passes at 16 and 32 bpp (its control);
 * `glidelab residue` leaves each class on purpose, and tools/residue_ab.py
 * runs the A/B.
 *
 * Strips and fans against their lists (vcr-kmd Diag\D3DFastSetup bit 2,
 * design G49 part A; explicit, never in the default list - `--tests prims`
 * runs every one but strip_bigst): strip_ab strip_ab_tex strip_ab_tex2 fan_ab
 * istrip_ab ifan_ab cull_prims clipfan prim_mix strip_bigst. Each draws its
 * mesh through the primitive under test and, 128 px to the right, as the
 * same triangles in a TRIANGLELIST (the proven path), and compares the two
 * halves pixel for pixel; centroids are checked where D3D fixes the colour,
 * and cull_prims checks every triangle against D3D's facing rule. Run them
 * with bit 2 clear first: both halves then take the old path, which proves
 * the comparator. See the section before run_test. ilist_ab (bit 3, G49
 * part B's autostrip of indexed lists; in `prims` too) does the same with an
 * indexed list of six continuation patterns, at CULLMODE NONE and CW, and a
 * y-tie quad grid whose two copies must be EXACTLY equal (their CRC32s).
 *
 * Every step is flushed to the log before the next, so a driver that hangs
 * the machine leaves the step it hung in. The final line is `RESULT {json}`;
 * the host reads the LAST one.
 */
#include <windows.h>
#include <d3d8.h>
#include <io.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "vcr_pace.h"
#include "vcr_ioctl.h"      /* VCR_ESC_FIFO, VCR_ESC_2D_STATS: vcr-kmd's escapes (another driver
                             * answers neither: skipped, nothing written to the RESULT) */
#include "vcr_fifoguard.h"  /* vcr_fifo_on, VCR_FG_*: the stale command FIFO guard (G01) */

static FILE *g_log;
static char g_logpath[MAX_PATH] = "C:\\d3dprobe.log";

static void say(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    if (g_log) {
        vfprintf(g_log, fmt, ap);
        fputc('\n', g_log);
        fflush(g_log);
        FlushFileBuffers((HANDLE)_get_osfhandle(_fileno(g_log)));
    }
    va_end(ap);
    va_start(ap, fmt);
    vprintf(fmt, ap);
    printf("\n");
    fflush(stdout);
    va_end(ap);
}

/* a fullscreen device is up and the run is using it (between CreateDevice and
 * the start of the paced Release) */
static int g_held;
/* ... and the window lost the foreground meanwhile */
static int g_focus_lost;

static LRESULT CALLBACK wndproc(HWND h, UINT m, WPARAM w, LPARAM l)
{
    /* Deactivated while fullscreen: the D3D runtime's hook on this window
     * minimizes it and gives the desktop back right now - a switch the gate
     * did not pace. Record it, and end the run: carrying on until something
     * re-activates the window would put the fullscreen mode back, unpaced
     * too. */
    if (m == WM_ACTIVATEAPP && !w && g_held) {
        vcr_pace_mark();
        g_focus_lost = 1;
    }
    return DefWindowProcA(h, m, w, l);
}

/* Once the foreground is lost, nothing more is dispatched: a re-activation
 * still queued would have the runtime switch the fullscreen mode back in,
 * unpaced, and the run is ending anyway. */
static void pump(void)
{
    MSG msg;
    while (!g_focus_lost && PeekMessageA(&msg, NULL, 0, 0, PM_REMOVE)) {
        TranslateMessage(&msg);
        DispatchMessageA(&msg);
    }
}

static double now_s(void)
{
    LARGE_INTEGER f, t;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&t);
    return (double)t.QuadPart / (double)f.QuadPart;
}

/* ---- json accumulation ------------------------------------------------------ */
static char g_json[16384];
static int g_jn;
static void js(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    g_jn += _vsnprintf(g_json + g_jn, sizeof g_json - g_jn - 1, fmt, ap);
    va_end(ap);
}

/* ---- Glide's command FIFOs (vcr-kmd VCR_ESC_FIFO; the stale FIFO guard, G01) ---- */
static int g_fifo_ok;           /* the "before" read was answered: vcr-kmd with the escape */
static int g_fifo_after_read, g_fifo_after_ok;
static vcr_fifo_guard_res g_fifo_before, g_fifo_after;
static int g_fifo_test;         /* the fifo test ran: its after-release checks are due */

/* one QUERY - reads only, the driver writes nothing; 0 = not answered (another
 * driver, or a vcr-kmd older than the guard: the escape is not supported) */
static int fifo_query(vcr_fifo_guard_res *rs)
{
    vcr_fifo_guard_req rq;
    HDC dc = GetDC(NULL);
    int esc = VCR_ESC_FIFO, n = 0;
    memset(rs, 0, sizeof *rs);
    if (!dc)
        return 0;
    if (ExtEscape(dc, QUERYESCSUPPORT, sizeof esc, (LPCSTR)&esc, 0, NULL) > 0) {
        memset(&rq, 0, sizeof rq);
        rq.size = sizeof rq;
        rq.op = VCR_FG_OP_QUERY;
        rq.where = VCR_FG_AT_TOOL;
        n = ExtEscape(dc, VCR_ESC_FIFO, sizeof rq, (LPCSTR)&rq, sizeof *rs, (LPSTR)rs);
    }
    ReleaseDC(NULL, dc);
    return n >= (int)sizeof *rs && rs->size >= sizeof *rs;
}

/* baseSize bit 8 of either FIFO */
static int fifo_any_on(const vcr_fifo_guard_res *rs)
{
    return vcr_fifo_on(rs->fifo[0].basesize) || vcr_fifo_on(rs->fifo[1].basesize);
}

/* the "after" read: once, after the device is released, where the RESULT is made */
static int fifo_after(void)
{
    if (!g_fifo_after_read) {
        g_fifo_after_read = 1;
        g_fifo_after_ok = g_fifo_ok && fifo_query(&g_fifo_after);
    }
    return g_fifo_after_ok;
}

static int fifo_obj(char *b, int n, const vcr_fifo_guard_res *rs)
{
    int k = _snprintf(b, n, "{\"size0\":\"%x\",\"size1\":\"%x\",\"on\":%d,"
                      "\"status\":\"%08x\",\"readptr0\":\"%08x\",\"result\":%u,"
                      "\"owners\":%u,\"owner_pid\":%u,\"resets\":%u,\"fails\":%u,"
                      "\"refusals\":%u}", rs->fifo[0].basesize, rs->fifo[1].basesize,
                      fifo_any_on(rs), rs->status_before, rs->fifo[0].readptr, rs->result,
                      rs->owners, rs->owner_pid, rs->resets, rs->fails, rs->refusals);
    return k < 0 ? 0 : k;
}

/* ,"cmdfifo":{"before":{..},"after":{..}} for a RESULT - "" on a driver that
 * did not answer the "before" read. read_after = 0: "after":null and NOTHING
 * read - fifo_after() under a live device would read the FIFO the run's own
 * device may still be feeding, and latch that read for every later RESULT */
static const char *cmdfifo_build(int read_after)
{
    static char b[1024];
    int n;
    if (!g_fifo_ok)
        return "";
    n = _snprintf(b, sizeof b, ",\"cmdfifo\":{\"before\":");
    n += fifo_obj(b + n, (int)sizeof b - n, &g_fifo_before);
    if (read_after && fifo_after()) {
        n += _snprintf(b + n, sizeof b - n, ",\"after\":");
        n += fifo_obj(b + n, (int)sizeof b - n, &g_fifo_after);
        _snprintf(b + n, sizeof b - n, "}");
    } else {
        _snprintf(b + n, sizeof b - n, ",\"after\":null}");
    }
    b[sizeof b - 1] = 0;
    return b;
}

/* the cmdfifo of a RESULT made once the device is gone - or was never made,
 * or its release was refused (fifo_after() then answers no read) */
static const char *cmdfifo_json(void)
{
    return cmdfifo_build(1);
}

/* ... and of a RESULT flushed while the device is still up, before the
 * release that can hang the machine: "after":null, nothing read */
static const char *cmdfifo_json_held(void)
{
    return cmdfifo_build(0);
}

/* the run is about to start over a FIFO that is on */
static void fifo_banner(void)
{
    say("************************************************************************");
    say("* STALE COMMAND FIFO? Glide's command FIFO is ON before this run:");
    say("*   cmdFifo0 baseSize %x, cmdFifo1 baseSize %x, status %08x, live owners %u",
        g_fifo_before.fifo[0].basesize, g_fifo_before.fifo[1].basesize,
        g_fifo_before.status_before, g_fifo_before.owners);
    say("* While it is on, every Direct3D triangle is dropped and clears still");
    say("* work. vcr-kmd's guard (Diag\\D3DSafe bit 0) turns it off when no live");
    say("* process owns it; if it is still on after the run, the run measured");
    say("* the FIFO, not the HAL (G01).");
    say("************************************************************************");
}

/* ---- the scene ------------------------------------------------------------ */
#define BB 256                  /* back buffer: BB x BB (windowed) */
#define Q0 32                   /* the quad covers [Q0, Q1) in x and y */
#define Q1 224

typedef struct { float x, y, z, rhw; DWORD c; } VC;
typedef struct { float x, y, z, rhw; DWORD c; float u, v; } VT;
#define FVF_C (D3DFVF_XYZRHW | D3DFVF_DIFFUSE)
#define FVF_T (D3DFVF_XYZRHW | D3DFVF_DIFFUSE | D3DFVF_TEX1)

static IDirect3DDevice8 *g_dev;
static HWND g_hwnd;
static D3DFORMAT g_fmt;
static int g_w = 640, g_h = 480, g_bpp = 16, g_full, g_frames = 200, g_novsync;
static int g_noz;               /* --noz: no depth buffer at all */
static D3DFORMAT g_zfmt = D3DFMT_UNKNOWN;   /* --zfmt: this depth format, not d3dprobe's pick */
/* perf --fill L (the perf report's 'fill' mode, section 6.1): L full-screen
 * quads a frame, so the RESULT is textured pixels per second - the number the
 * fill model (one chip, 1 px/clk without 2PPC: perf-03) rests on. */
static int g_fill = -1;         /* --fill L: layers a frame (0 = Clear + Present only); -1 = off */
static int g_fill_tex = 1;      /* --tex 0|1|2: texture stages */
static int g_fill_blend;        /* --blend: SRCALPHA/INVSRCALPHA - a read-modify-write a pixel */
static int g_fill_zt;           /* --zt: Z test LESSEQUAL + Z write, each layer nearer (all pass) */
static int g_fill_minify = 1;   /* --minify K: K texels a pixel along each axis (1 = 1:1) */
static int g_fill_point;        /* --point: point sampling (default bilinear) */
/* perf --scene setup (G47 5.3): the triangle-path scene - --tex 0|1 is its
 * texture, --tris N its triangles a frame */
static int g_scene_setup;
static int g_tris, g_tris_given;    /* --tris N (not given: 20000) */

/* --zfmt's names; D3DFMT_UNKNOWN for anything else (refused, nothing created) */
static D3DFORMAT zfmt_named(const char *v)
{
    if (!strcmp(v, "d16"))
        return D3DFMT_D16;
    if (!strcmp(v, "d24x8"))
        return D3DFMT_D24X8;
    if (!strcmp(v, "d24s8"))
        return D3DFMT_D24S8;
    return D3DFMT_UNKNOWN;
}
static int g_pass, g_fail;
static int g_skip;              /* checks not run: the HAL does not offer what they need */

static int g_nent;              /* entries written into the RESULT's checks */

/* the separator before a RESULT check entry - called once per entry */
static const char *sep(void)
{
    return g_nent++ ? "," : "";
}

/* Releasing a fullscreen device is the switch back to the desktop: hold the
 * mode for vcr_pace.h's floor first (2026-09-26, .124: every switch re-syncs
 * the CRT, and a short run switched out almost as soon as it had switched in).
 * A windowed device switches nothing, so it is not paced. 0 = the gate
 * refused the switch out (its lock busy, or the floor never passed): the
 * device is NOT released - that would give the mode back unpaced - and XP
 * reverts it as the process exits, after the exit hold. */
static int release_device(void)
{
    if (g_full && !vcr_pace_before_switch()) {
        /* held to the exit: the FIFO's "after" is never read under the
         * device, so every RESULT from here says "after":null */
        g_fifo_after_read = 1;
        g_fifo_after_ok = 0;
        return 0;
    }
    g_held = 0;                         /* a deactivation from here on is ours */
    IDirect3DDevice8_Release(g_dev);
    if (g_full)
        vcr_pace_after_restore();
    g_dev = NULL;
    return 1;
}

/* the RESULT of a run whose device release was refused: its own line (the
 * host reads the LAST one), after the run's - with the FIFO read before the
 * run, which d3dprobe_run.py still judges ("after":null: not read after it) */
static void say_not_released(const char *mode)
{
    say("RESULT {\"mode\":\"%s\",\"error\":\"device not released: %s - the mode is left for"
        " the exit hold\"%s}", mode, g_vcr_pace_why, cmdfifo_json());
}

/* ,"focus_lost":... for a RESULT, with an "error" when it was: the run was
 * cut short, and its numbers are not a pass */
static const char *focus_json(void)
{
    return g_focus_lost ? ",\"focus_lost\":true,\"error\":\"the window lost the foreground while"
                          " fullscreen - run ended\"" : ",\"focus_lost\":false";
}

static void quad_c(float x0, float y0, float x1, float y1, float z, DWORD c0, DWORD c1, DWORD c2,
                   DWORD c3)
{
    VC q[4] = { { x0, y0, z, 1, c0 }, { x1, y0, z, 1, c1 }, { x0, y1, z, 1, c2 },
                { x1, y1, z, 1, c3 } };
    IDirect3DDevice8_SetVertexShader(g_dev, FVF_C);
    IDirect3DDevice8_DrawPrimitiveUP(g_dev, D3DPT_TRIANGLESTRIP, 2, q, sizeof q[0]);
}

typedef struct { float x, y, z, rhw; DWORD c; float u0, v0, u1, v1; } VT2;
#define FVF_T2 (D3DFVF_XYZRHW | D3DFVF_DIFFUSE | D3DFVF_TEX2)

static void quad_t2(float x0, float y0, float x1, float y1, DWORD c)
{
    VT2 q[4] = { { x0, y0, 0.5f, 1, c, 0, 0, 0, 0 }, { x1, y0, 0.5f, 1, c, 1, 0, 1, 0 },
                 { x0, y1, 0.5f, 1, c, 0, 1, 0, 1 }, { x1, y1, 0.5f, 1, c, 1, 1, 1, 1 } };
    IDirect3DDevice8_SetVertexShader(g_dev, FVF_T2);
    IDirect3DDevice8_DrawPrimitiveUP(g_dev, D3DPT_TRIANGLESTRIP, 2, q, sizeof q[0]);
}

typedef struct { float x, y, z, rhw; DWORD c, s; } VS;
#define FVF_S (D3DFVF_XYZRHW | D3DFVF_DIFFUSE | D3DFVF_SPECULAR)

static void quad_fog(float x0, float y0, float x1, float y1, float rhw, DWORD c, DWORD spec)
{
    VS q[4] = { { x0, y0, 0.5f, rhw, c, spec }, { x1, y0, 0.5f, rhw, c, spec },
                { x0, y1, 0.5f, rhw, c, spec }, { x1, y1, 0.5f, rhw, c, spec } };
    IDirect3DDevice8_SetVertexShader(g_dev, FVF_S);
    IDirect3DDevice8_DrawPrimitiveUP(g_dev, D3DPT_TRIANGLESTRIP, 2, q, sizeof q[0]);
}

static DWORD fbits(float f)
{
    DWORD u;
    memcpy(&u, &f, 4);
    return u;
}

static void quad_t(float x0, float y0, float x1, float y1, DWORD c, float uv)
{
    VT q[4] = { { x0, y0, 0.5f, 1, c, 0, 0 }, { x1, y0, 0.5f, 1, c, uv, 0 },
                { x0, y1, 0.5f, 1, c, 0, uv }, { x1, y1, 0.5f, 1, c, uv, uv } };
    IDirect3DDevice8_SetVertexShader(g_dev, FVF_T);
    IDirect3DDevice8_DrawPrimitiveUP(g_dev, D3DPT_TRIANGLESTRIP, 2, q, sizeof q[0]);
}

/* ---- read back ---------------------------------------------------------------- */
static DWORD g_px[BB * BB];     /* the last frame, as 0x00RRGGBB */
static int g_rw, g_rh;
static const char *g_readvia = "none";

static DWORD expand(D3DFORMAT f, const unsigned char *p)
{
    DWORD v, r, g, b;
    switch (f) {
    case D3DFMT_R5G6B5:
        v = *(const WORD *)p;
        r = (v >> 11) & 31; g = (v >> 5) & 63; b = v & 31;
        return ((r << 3 | r >> 2) << 16) | ((g << 2 | g >> 4) << 8) | (b << 3 | b >> 2);
    case D3DFMT_X1R5G5B5:
    case D3DFMT_A1R5G5B5:
        v = *(const WORD *)p;
        r = (v >> 10) & 31; g = (v >> 5) & 31; b = v & 31;
        return ((r << 3 | r >> 2) << 16) | ((g << 3 | g >> 2) << 8) | (b << 3 | b >> 2);
    default:
        return *(const DWORD *)p & 0xffffff;
    }
}

/* lock the back buffer and copy the top-left BB x BB (or less) out */
static int readback(void)
{
    IDirect3DSurface8 *bb = NULL;
    D3DSURFACE_DESC d;
    D3DLOCKED_RECT lr;
    HRESULT hr;
    int x, y, bpp;

    hr = IDirect3DDevice8_GetBackBuffer(g_dev, 0, D3DBACKBUFFER_TYPE_MONO, &bb);
    if (FAILED(hr)) {
        say("  readback: GetBackBuffer %08lx", hr);
        return 0;
    }
    IDirect3DSurface8_GetDesc(bb, &d);
    hr = IDirect3DSurface8_LockRect(bb, &lr, NULL, D3DLOCK_READONLY);
    if (FAILED(hr)) {
        say("  readback: LockRect(back buffer) %08lx", hr);
        IDirect3DSurface8_Release(bb);
        return 0;
    }
    bpp = (d.Format == D3DFMT_R5G6B5 || d.Format == D3DFMT_X1R5G5B5 ||
           d.Format == D3DFMT_A1R5G5B5) ? 2 : 4;
    g_rw = d.Width < BB ? (int)d.Width : BB;
    g_rh = d.Height < BB ? (int)d.Height : BB;
    for (y = 0; y < g_rh; y++)
        for (x = 0; x < g_rw; x++)
            g_px[y * BB + x] = expand(d.Format, (unsigned char *)lr.pBits + y * lr.Pitch + x * bpp);
    IDirect3DSurface8_UnlockRect(bb);
    IDirect3DSurface8_Release(bb);
    g_readvia = "backbuffer";
    return 1;
}

static DWORD px(int x, int y) { return g_px[y * BB + x]; }

/* one pixel against an expected colour, per-channel tolerance */
static int expect(const char *test, const char *what, int x, int y, DWORD want, int tol)
{
    DWORD got = px(x, y);
    int i, ok = 1;
    for (i = 0; i < 3; i++) {
        int a = (int)(got >> (i * 8) & 0xff), b = (int)(want >> (i * 8) & 0xff);
        if (abs(a - b) > tol)
            ok = 0;
    }
    say("  %s %s (%d,%d): got %06lx want %06lx tol %d -> %s", test, what, x, y, got, want, tol,
        ok ? "ok" : "FAIL");
    js("%s{\"test\":\"%s\",\"at\":\"%s\",\"x\":%d,\"y\":%d,\"got\":\"%06lx\",\"want\":\"%06lx\","
       "\"ok\":%d}", sep(), test, what, x, y, got, want, ok);
    if (ok) g_pass++; else g_fail++;
    return ok;
}

static int frame_begin(DWORD clear)
{
    HRESULT hr;
    pump();
    /* no depth buffer (--noz): D3DCLEAR_ZBUFFER would fail the whole Clear */
    hr = IDirect3DDevice8_Clear(g_dev, 0, NULL,
                                D3DCLEAR_TARGET | (g_noz ? 0 : D3DCLEAR_ZBUFFER), clear, 1.0f, 0);
    if (FAILED(hr))
        say("  Clear %08lx", hr);
    hr = IDirect3DDevice8_BeginScene(g_dev);
    if (FAILED(hr)) {
        say("  BeginScene %08lx", hr);
        return 0;
    }
    return 1;
}

static void frame_end(void)
{
    IDirect3DDevice8_EndScene(g_dev);
    readback();
    IDirect3DDevice8_Present(g_dev, NULL, NULL, NULL, NULL);
}

static void untextured(void)
{
    IDirect3DDevice8_SetTexture(g_dev, 0, NULL);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLOROP, D3DTOP_SELECTARG1);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG1, D3DTA_DIFFUSE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_ALPHAOP, D3DTOP_SELECTARG1);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_ALPHAARG1, D3DTA_DIFFUSE);
}

/* a size x size R5G6B5 checker of (1 << shift)-texel cells, c0 at cell (0,0) */
static IDirect3DTexture8 *checker_n(int size, int shift, DWORD c0, DWORD c1)
{
    IDirect3DTexture8 *t = NULL;
    D3DLOCKED_RECT lr;
    HRESULT hr;
    int x, y;
    hr = IDirect3DDevice8_CreateTexture(g_dev, size, size, 1, 0, D3DFMT_R5G6B5, D3DPOOL_MANAGED, &t);
    if (FAILED(hr)) {
        say("  CreateTexture(%d, R5G6B5) %08lx", size, hr);
        return NULL;
    }
    hr = IDirect3DTexture8_LockRect(t, 0, &lr, NULL, 0);
    if (FAILED(hr)) {
        say("  texture LockRect %08lx", hr);
        IDirect3DTexture8_Release(t);
        return NULL;
    }
    for (y = 0; y < size; y++) {
        WORD *row = (WORD *)((char *)lr.pBits + y * lr.Pitch);
        for (x = 0; x < size; x++) {
            DWORD c = ((x >> shift) + (y >> shift)) & 1 ? c1 : c0;
            row[x] = (WORD)(((c >> 19 & 31) << 11) | ((c >> 10 & 63) << 5) | (c >> 3 & 31));
        }
    }
    IDirect3DTexture8_UnlockRect(t, 0);
    return t;
}

/* a size x size R5G6B5 checker of 8x8 cells, c0 at cell (0,0) */
static IDirect3DTexture8 *checker(int size, DWORD c0, DWORD c1)
{
    return checker_n(size, 3, c0, c1);
}

/* perf --fill L: L quads a frame, each covering the w x h back buffer exactly
 * once (pixel centres -0.5 .. w-0.5), so pixels a second = L * w * h * fps.
 * --tex 1 (default): a 256x256 R5G6B5 checker, MODULATE, WRAP, mapped 1:1 -
 * or K texels a pixel with --minify K, no mip levels, which is what a chip
 * does with a minified texture that has none; --tex 2 adds a second stage
 * (MODULATE, CURRENT) as a lightmapped wall does; --tex 0 is the colour path
 * alone. --zt: Z test LESSEQUAL + Z write with each layer nearer than the
 * last, so every pixel passes and writes (a painter's order, as the Dark
 * engine draws its world). --blend: SRCALPHA/INVSRCALPHA at diffuse alpha
 * 0x80. --fill 0 is the control: Clear + Present only. Returns d3dprobe's
 * exit code. */
static int perf_fill(const char *adapter, int w, int h)
{
    IDirect3DTexture8 *t0 = NULL, *t1 = NULL;
    double t_start, dt;
    int f, k, L = g_fill;
    DWORD filt = g_fill_point ? D3DTEXF_POINT : D3DTEXF_LINEAR;
    DWORD diffuse = g_fill_blend ? 0x80ffffff : 0xffffffff;
    DWORD clear = D3DCLEAR_TARGET | (g_fill_zt ? D3DCLEAR_ZBUFFER : 0);
    float x0 = -0.5f, y0 = -0.5f, x1 = (float)w - 0.5f, y1 = (float)h - 0.5f;
    float u1 = (float)w * (float)g_fill_minify / 256.0f;
    float v1 = (float)h * (float)g_fill_minify / 256.0f;

    if ((g_fill_tex >= 1 && !(t0 = checker(256, 0xffffffff, 0xff808080))) ||
        (g_fill_tex >= 2 && !(t1 = checker(256, 0xffc0c0c0, 0xff404040)))) {
        if (t0)
            IDirect3DTexture8_Release(t0);
        say("RESULT {\"mode\":\"perf\",\"sub\":\"fill\",\"adapter\":\"%s\","
            "\"error\":\"the fill texture was not created\"}", adapter);
        return 3;
    }
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZENABLE, g_fill_zt ? D3DZB_TRUE : D3DZB_FALSE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZWRITEENABLE, g_fill_zt ? TRUE : FALSE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZFUNC, D3DCMP_LESSEQUAL);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHABLENDENABLE, g_fill_blend ? TRUE : FALSE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_SRCBLEND, D3DBLEND_SRCALPHA);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_DESTBLEND, D3DBLEND_INVSRCALPHA);
    IDirect3DDevice8_SetTexture(g_dev, 0, (IDirect3DBaseTexture8 *)t0);
    IDirect3DDevice8_SetTexture(g_dev, 1, (IDirect3DBaseTexture8 *)t1);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLOROP,
                                          t0 ? D3DTOP_MODULATE : D3DTOP_SELECTARG1);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG1,
                                          t0 ? D3DTA_TEXTURE : D3DTA_DIFFUSE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG2, D3DTA_DIFFUSE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_ALPHAOP, D3DTOP_SELECTARG1);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_ALPHAARG1, D3DTA_DIFFUSE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_TEXCOORDINDEX, 0);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLOROP,
                                          t1 ? D3DTOP_MODULATE : D3DTOP_DISABLE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLORARG1, D3DTA_TEXTURE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLORARG2, D3DTA_CURRENT);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_ALPHAOP,
                                          t1 ? D3DTOP_SELECTARG1 : D3DTOP_DISABLE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_ALPHAARG1, D3DTA_CURRENT);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_TEXCOORDINDEX, 1);
    for (k = 0; k < 2; k++) {
        IDirect3DDevice8_SetTextureStageState(g_dev, k, D3DTSS_MINFILTER, filt);
        IDirect3DDevice8_SetTextureStageState(g_dev, k, D3DTSS_MAGFILTER, filt);
        IDirect3DDevice8_SetTextureStageState(g_dev, k, D3DTSS_MIPFILTER, D3DTEXF_NONE);
        IDirect3DDevice8_SetTextureStageState(g_dev, k, D3DTSS_ADDRESSU, D3DTADDRESS_WRAP);
        IDirect3DDevice8_SetTextureStageState(g_dev, k, D3DTSS_ADDRESSV, D3DTADDRESS_WRAP);
    }
    IDirect3DDevice8_SetVertexShader(g_dev, FVF_T2);
    say("fill: %d layer(s) of %dx%d a frame, %d texture stage(s), %s, minify %d, Z %s, blend %s",
        L, w, h, g_fill_tex, g_fill_point ? "point" : "bilinear", g_fill_minify,
        g_fill_zt ? "test+write" : "off", g_fill_blend ? "on" : "off");
    t_start = now_s();
    for (f = 0; f < g_frames && !g_focus_lost; f++) {
        pump();
        IDirect3DDevice8_Clear(g_dev, 0, NULL, clear, 0x00202060, 1.0f, 0);
        IDirect3DDevice8_BeginScene(g_dev);
        for (k = 0; k < L; k++) {
            /* nearer each layer: 0.9 down towards 0.1, all inside (0,1) */
            float z = 0.9f - 0.8f * (float)(k + 1) / (float)(L + 1);
            VT2 q[4] = { { x0, y0, z, 1, diffuse, 0, 0, 0, 0 },
                         { x1, y0, z, 1, diffuse, u1, 0, u1, 0 },
                         { x0, y1, z, 1, diffuse, 0, v1, 0, v1 },
                         { x1, y1, z, 1, diffuse, u1, v1, u1, v1 } };
            IDirect3DDevice8_DrawPrimitiveUP(g_dev, D3DPT_TRIANGLESTRIP, 2, q, sizeof q[0]);
        }
        IDirect3DDevice8_EndScene(g_dev);
        IDirect3DDevice8_Present(g_dev, NULL, NULL, NULL, NULL);
    }
    dt = now_s() - t_start;
    IDirect3DDevice8_SetTexture(g_dev, 0, NULL);
    IDirect3DDevice8_SetTexture(g_dev, 1, NULL);
    if (t1)
        IDirect3DTexture8_Release(t1);
    if (t0)
        IDirect3DTexture8_Release(t0);
    say("RESULT {\"mode\":\"perf\",\"sub\":\"fill\",\"adapter\":\"%s\",\"w\":%d,\"h\":%d,"
        "\"bpp\":%d,\"fmt\":%u,\"layers\":%d,\"tex\":%d,\"filter\":\"%s\",\"minify\":%d,\"zt\":%d,"
        "\"blend\":%d,\"frames\":%d,\"frames_run\":%d,\"seconds\":%.3f,\"fps\":%.2f,"
        "\"mpix_s\":%.2f%s}", adapter, w, h, g_bpp, (unsigned)g_fmt, L, g_fill_tex,
        g_fill_point ? "point" : "bilinear", g_fill_minify, g_fill_zt, g_fill_blend, g_frames, f,
        dt, dt > 0 ? f / dt : 0.0, dt > 0 ? (double)L * w * h * f / dt / 1e6 : 0.0, focus_json());
    return 0;
}

/* perf --scene setup (design G47 section 5.3; G78 owns the full set of perf
 * scenes): the existing perf scene is fill-bound and cannot see the triangle
 * path. This one draws g_tris small triangles a frame (legs of 2 px, about 3
 * pixels each) at fixed pseudo-random places, one Clear and one Present a
 * frame, so the number is the HAL's setup and transport. --tex 0: diffuse
 * only; --tex 1 (the default): a 64x64 checker, MODULATE, point sampled.
 * The vertices are made once, before the clock starts; DrawPrimitiveUP takes
 * them SETUP_BATCH triangles at a time. Run it --novsync for the HAL's
 * number (diagnostic), and with vsync for the campaign's. */
#define SETUP_BATCH 1000
#define SETUP_TRIS_DEFAULT 20000

static int perf_setup(const char *adapter, int w, int h)
{
    IDirect3DTexture8 *tx = NULL;
    VT *v;
    double t_start, dt;
    int f, i, n, ntri = g_tris_given ? g_tris : SETUP_TRIS_DEFAULT;
    DWORD seed = 0x2545f491u;

    v = (VT *)malloc((size_t)ntri * 3 * sizeof *v);
    if (!v || (g_fill_tex && !(tx = checker(64, 0xffff0000, 0xff0000ff)))) {
        const char *what = v ? "texture" : "vertex array";
        free(v);
        say("RESULT {\"mode\":\"perf\",\"sub\":\"setup\",\"adapter\":\"%s\","
            "\"error\":\"the setup scene's %s was not created\"%s}", adapter, what,
            cmdfifo_json_held());
        return 3;
    }
    for (i = 0; i < ntri; i++) {
        float x, y;
        VT *p = v + 3 * i;
        seed = seed * 1664525u + 1013904223u;
        x = (float)(8 + (int)((seed >> 8) % (DWORD)(w > 24 ? w - 16 : 8)));
        seed = seed * 1664525u + 1013904223u;
        y = (float)(8 + (int)((seed >> 8) % (DWORD)(h > 24 ? h - 16 : 8)));
        p[0].x = x;        p[0].y = y;        p[0].u = 0; p[0].v = 0;
        p[1].x = x + 2.0f; p[1].y = y;        p[1].u = 1; p[1].v = 0;
        p[2].x = x;        p[2].y = y + 2.0f; p[2].u = 0; p[2].v = 1;
        for (n = 0; n < 3; n++) {
            p[n].z = 0.5f;
            p[n].rhw = 1.0f;
            p[n].c = 0xffffffff;
        }
    }
    IDirect3DDevice8_SetTexture(g_dev, 0, (IDirect3DBaseTexture8 *)tx);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLOROP,
                                          tx ? D3DTOP_MODULATE : D3DTOP_SELECTARG1);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG1,
                                          tx ? D3DTA_TEXTURE : D3DTA_DIFFUSE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG2, D3DTA_DIFFUSE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_ALPHAOP, D3DTOP_SELECTARG1);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_ALPHAARG1, D3DTA_DIFFUSE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MINFILTER, D3DTEXF_POINT);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MAGFILTER, D3DTEXF_POINT);
    IDirect3DDevice8_SetVertexShader(g_dev, FVF_T);
    say("setup: %d triangles a frame (legs of 2 px), %d a DrawPrimitiveUP, texture %s", ntri,
        SETUP_BATCH, tx ? "on (MODULATE)" : "off");
    t_start = now_s();
    for (f = 0; f < g_frames && !g_focus_lost; f++) {
        pump();
        IDirect3DDevice8_Clear(g_dev, 0, NULL, D3DCLEAR_TARGET, 0x00202060, 1.0f, 0);
        IDirect3DDevice8_BeginScene(g_dev);
        for (i = 0; i < ntri; i += n) {
            n = ntri - i < SETUP_BATCH ? ntri - i : SETUP_BATCH;
            IDirect3DDevice8_DrawPrimitiveUP(g_dev, D3DPT_TRIANGLELIST, n, v + 3 * i, sizeof *v);
        }
        IDirect3DDevice8_EndScene(g_dev);
        IDirect3DDevice8_Present(g_dev, NULL, NULL, NULL, NULL);
    }
    dt = now_s() - t_start;
    IDirect3DDevice8_SetTexture(g_dev, 0, NULL);
    if (tx)
        IDirect3DTexture8_Release(tx);
    free(v);
    /* the RESULT without its closing brace: main says it before the release
     * (the FIFO's "after":null) and again after it, as the plain perf does */
    js("{\"mode\":\"perf\",\"sub\":\"setup\",\"adapter\":\"%s\",\"w\":%d,\"h\":%d,"
       "\"bpp\":%d,\"fmt\":%u,\"tris_per_frame\":%d,\"tex\":%d,\"frames\":%d,\"frames_run\":%d,"
       "\"seconds\":%.3f,\"fps\":%.2f,\"tris_s\":%.0f%s", adapter, w, h, g_bpp, (unsigned)g_fmt,
       ntri, g_fill_tex ? 1 : 0, g_frames, f, dt, dt > 0 ? f / dt : 0.0,
       dt > 0 ? (double)ntri * f / dt : 0.0, focus_json());
    return 0;
}

/* the screen pixel at the centre of texel (tx,ty) of a size-texel texture
 * stretched over [Q0,Q1) */
static int tpx(int t, int size) { return Q0 + (int)((t + 0.5) * (Q1 - Q0) / size); }

/* ---- perspective texturing: texpersp, tex2persp (vcr-kmd Diag\D3DFastSetup bit 4) -----
 * Every textured quad above draws rhw = 1, so none of them can tell a TMU that
 * divides by the right W from one that divides by a stale one - and with
 * D3DFastSetup bit 4 (design G58 part B) TMU1 is sent no W of its own and must
 * take W0. These draw ONE quad whose left edge has rhw 1 and right edge rhw
 * 1/4, u 0 -> 1 across it, over a 64x64 texture of 8-texel VERTICAL STRIPES
 * (red, blue): the stripe a pixel shows depends on u alone, and u = 0.25t /
 * (1 - 0.75t) at t = (x - Q0) / (Q1 - Q0) in BOTH triangles of the strip -
 * u*rhw and rhw are the same plane in each. (A checker would not do: v*rhw is
 * a different plane in each triangle, so a cell's row changes across the
 * diagonal.) Two rows, 64 and 176, each crossing the diagonal; columns Q0+2 ..
 * Q1-3 every 3 px; a sample within one texel of a stripe edge is skipped. An
 * affine sampler shows u = t, a TMU on a stale W of 1 shows u = 0.25t: the
 * RESULT counts the samples where each would show the other colour
 * ("discriminating"), and a run with fewer than 10 of either fails.
 * texpersp: one stage - TMU0, with W0. tex2persp: two stages - the HAL puts
 * stage 0 on TMU1 (vcrdd_d3d.c compute_regs), so the stripes show TMU1's W:
 * sOow1 with D3DFastSetup bit 4 clear, W0 inherited with it set; stage 1 is a
 * solid white texture MODULATEd over it. Explicit, never in the default list;
 * both must pass with D3DFastSetup bit 4 clear first - that validates the
 * probe. Since 2026-12-23 that is an explicit D3DFastSetup 0: an ABSENT
 * value is VCR_FS_DEFAULT (0x11), which sets bit 4. */
static IDirect3DTexture8 *stripes64(DWORD c0, DWORD c1)
{
    IDirect3DTexture8 *t = NULL;
    D3DLOCKED_RECT lr;
    HRESULT hr;
    int x, y;
    hr = IDirect3DDevice8_CreateTexture(g_dev, 64, 64, 1, 0, D3DFMT_R5G6B5, D3DPOOL_MANAGED, &t);
    if (FAILED(hr)) {
        say("  CreateTexture(64, R5G6B5) %08lx", hr);
        return NULL;
    }
    hr = IDirect3DTexture8_LockRect(t, 0, &lr, NULL, 0);
    if (FAILED(hr)) {
        say("  texture LockRect %08lx", hr);
        IDirect3DTexture8_Release(t);
        return NULL;
    }
    for (y = 0; y < 64; y++) {
        WORD *row = (WORD *)((char *)lr.pBits + y * lr.Pitch);
        for (x = 0; x < 64; x++) {
            DWORD c = (x >> 3) & 1 ? c1 : c0;
            row[x] = (WORD)(((c >> 19 & 31) << 11) | ((c >> 10 & 63) << 5) | (c >> 3 & 31));
        }
    }
    IDirect3DTexture8_UnlockRect(t, 0);
    return t;
}

/* the quad: rhw 1 on the left edge, 1/4 on the right; both coordinate sets
 * u 0 -> 1 left to right, v 0 -> 1 top to bottom; with a specular colour
 * (alpha 0xff: no fog) for tex2persp_fogv */
typedef struct { float x, y, z, rhw; DWORD c, s; float u0, v0, u1, v1; } VT2S;
#define FVF_T2S (D3DFVF_XYZRHW | D3DFVF_DIFFUSE | D3DFVF_SPECULAR | D3DFVF_TEX2)

static void quad_persp(int spec)
{
    VT2S q[4] = { { Q0, Q0, 0.5f, 1.0f, 0xffffffff, 0xff000000, 0, 0, 0, 0 },
                  { Q1, Q0, 0.5f, 0.25f, 0xffffffff, 0xff000000, 1, 0, 1, 0 },
                  { Q0, Q1, 0.5f, 1.0f, 0xffffffff, 0xff000000, 0, 1, 0, 1 },
                  { Q1, Q1, 0.5f, 0.25f, 0xffffffff, 0xff000000, 1, 1, 1, 1 } };
    VT2 r[4];
    int i;
    if (spec) {
        IDirect3DDevice8_SetVertexShader(g_dev, FVF_T2S);
        IDirect3DDevice8_DrawPrimitiveUP(g_dev, D3DPT_TRIANGLESTRIP, 2, q, sizeof q[0]);
        return;
    }
    for (i = 0; i < 4; i++) {
        r[i].x = q[i].x; r[i].y = q[i].y; r[i].z = q[i].z; r[i].rhw = q[i].rhw; r[i].c = q[i].c;
        r[i].u0 = q[i].u0; r[i].v0 = q[i].v0; r[i].u1 = q[i].u1; r[i].v1 = q[i].v1;
    }
    IDirect3DDevice8_SetVertexShader(g_dev, FVF_T2);
    IDirect3DDevice8_DrawPrimitiveUP(g_dev, D3DPT_TRIANGLESTRIP, 2, r, sizeof r[0]);
}

/* the stripes of the last frame against the perspective-correct u */
static void persp_check(const char *t, int tol)
{
    static const int rows[2] = { 64, 176 };
    int r, x, k, checked = 0, skip = 0, bad = 0, d_aff = 0, d_w1 = 0, shown = 0, ok;
    for (r = 0; r < 2; r++)
        for (x = Q0 + 2; x <= Q1 - 3; x += 3) {
            double tt = (double)(x - Q0) / (Q1 - Q0);
            double s = 64.0 * (0.25 * tt / (1.0 - 0.75 * tt)), frac;
            DWORD want, got;
            int i, good = 1;
            k = (int)(s / 8.0);
            frac = s - 8.0 * k;
            if (frac < 1.0 || frac > 7.0) {     /* within a texel of a stripe edge */
                skip++;
                continue;
            }
            want = (k & 1) ? 0x0000ff : 0xff0000;
            d_aff += ((int)(64.0 * tt / 8.0) & 1) != (k & 1);
            d_w1 += ((int)(16.0 * tt / 8.0) & 1) != (k & 1);
            got = px(x, rows[r]);
            for (i = 0; i < 3; i++)
                if (abs((int)(got >> (8 * i) & 255) - (int)(want >> (8 * i) & 255)) > tol)
                    good = 0;
            checked++;
            if (!good) {
                bad++;
                if (shown++ < 8)
                    say("  %s (%d,%d): got %06lx want %06lx (u %.3f, stripe %d)", t, x, rows[r],
                        got, want, s / 64.0, k);
            }
        }
    ok = !bad && checked > 0 && d_aff >= 10 && d_w1 >= 10;
    say("  %s: %d checked, %d skipped, %d wrong; %d discriminate an affine sampler, %d a W of 1"
        " -> %s", t, checked, skip, bad, d_aff, d_w1, ok ? "ok" : "FAIL");
    js("%s{\"test\":\"%s\",\"at\":\"perspective columns\",\"checked\":%d,\"skipped\":%d,"
       "\"mismatches\":%d,\"discriminating\":%d,\"discriminating_w1\":%d,\"ok\":%d}", sep(), t,
       checked, skip, bad, d_aff, d_w1, ok);
    if (ok) g_pass++; else g_fail++;
}

/* fogv (tex2persp_fogv): two stages under VERTEX fog - FOGTABLEMODE NONE, the
 * factor in the specular alpha (0xff: none), fog colour green. The HAL then
 * sends Wfbi = the fog ramp's synthetic 1/W while W0 = rhw (vcr_fog.c), so
 * with D3DFastSetup bit 4 this tells whether TMU1 takes W0 (the stripes are
 * right) or Wb (they are not) - design G58's open question U3. Any green:
 * fog was engaged by mistake. */
static void test_persp(const char *t, int two, int fogv)
{
    IDirect3DTexture8 *a = stripes64(0xffff0000, 0xff0000ff), *b = NULL;
    int k;
    if (!a || (two && !(b = checker(16, 0xffffffff, 0xffffffff)))) {
        js("%s{\"test\":\"%s\",\"error\":\"texture\",\"ok\":0}", sep(), t);
        g_fail++;
        if (a)
            IDirect3DTexture8_Release(a);
        return;
    }
    if (!frame_begin(0)) {
        IDirect3DTexture8_Release(a);
        if (b)
            IDirect3DTexture8_Release(b);
        return;
    }
    IDirect3DDevice8_SetTexture(g_dev, 0, (IDirect3DBaseTexture8 *)a);
    IDirect3DDevice8_SetTexture(g_dev, 1, (IDirect3DBaseTexture8 *)b);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLOROP, D3DTOP_SELECTARG1);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG1, D3DTA_TEXTURE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_ALPHAOP, D3DTOP_SELECTARG1);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_ALPHAARG1, D3DTA_DIFFUSE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_TEXCOORDINDEX, 0);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLOROP,
                                          two ? D3DTOP_MODULATE : D3DTOP_DISABLE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLORARG1, D3DTA_TEXTURE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLORARG2, D3DTA_CURRENT);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_ALPHAOP,
                                          two ? D3DTOP_SELECTARG2 : D3DTOP_DISABLE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_ALPHAARG2, D3DTA_CURRENT);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_TEXCOORDINDEX, 1);
    for (k = 0; k < 2; k++) {
        IDirect3DDevice8_SetTextureStageState(g_dev, k, D3DTSS_MINFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, k, D3DTSS_MAGFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, k, D3DTSS_MIPFILTER, D3DTEXF_NONE);
    }
    if (fogv) {
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_FOGENABLE, TRUE);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_FOGCOLOR, 0xff00ff00);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_FOGTABLEMODE, D3DFOG_NONE);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_FOGVERTEXMODE, D3DFOG_NONE);
    }
    quad_persp(fogv);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_FOGENABLE, FALSE);
    frame_end();
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLOROP, D3DTOP_DISABLE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_ALPHAOP, D3DTOP_DISABLE);
    IDirect3DDevice8_SetTexture(g_dev, 0, NULL);
    IDirect3DDevice8_SetTexture(g_dev, 1, NULL);
    IDirect3DTexture8_Release(a);
    if (b)
        IDirect3DTexture8_Release(b);
    persp_check(t, two ? 16 : 12);
}

/* ---- the iterated colour, exactly: iterexact (vcr-kmd Diag\D3DFastSetup bit 0) --------
 * Bit 0 sends a vertex's colour as ONE packed sARGB write - the raw D3DCOLOR -
 * where the proven path sends four floats to sRed..sAlpha. Both must iterate
 * the same integers, and no other check here looks exactly: gouraud judges
 * 2 px in at tolerance 24, and with blend off nothing shows the alpha at all.
 * iterexact draws ONE gouraud quad, blend off, whose corners have distinct
 * INTEGER colours AND alphas (itx_c), and checks the four corner pixels:
 *   - frame 1, the colour: the top-left pixel IS its vertex (the HAL's +0.5
 *     puts the chip's sample on it); the other three are one pixel in, at the
 *     value iter_at computes exactly from the corners - at tolerance 0 on a
 *     32 bpp target, 8 on 16 bpp (the 565 truncation, as the colour probes);
 *   - frame 2, the ALPHA: the quad drawn four times under alpha test EQUAL,
 *     once with each corner's value - a corner whose alpha iterated to
 *     anything else stays black.
 * The corners are chosen so the exact value of every checked pixel has a
 * fraction in [1/8, 3/8] of a step: a chip that truncates and one that rounds
 * agree, and a setup error under 1/8 changes nothing, while an off-by-one in
 * the transport shows - and so does a byte-order slip: any reordering of a
 * D3DCOLOR's four bytes changes at least one corner (A differs from R, G and
 * B at all four). It also prints a CRC32 of each frame's 192 x 192 quad: the
 * same build at D3DFastSetup 0 (boot A) and 0x03 / 0x13 (boot D) must print
 * the same two, which covers every pixel between the corners too. Explicit,
 * never in the default list; run it with the bit clear first - a corner that
 * fails THERE is this probe's model, not the transport. */
#define ITX_S (Q1 - Q0)

/* the corners, TL TR BL BR, as D3DCOLOR A R G B. Along each edge a channel
 * moves by -216, -72, -48, -24, +120, +144 or +168 - a multiple of 24, so every
 * step is an exact k/8 - which puts the pixel one in from the far corner at a
 * fraction of 1/8..3/8 (tests/python/test_vcr_kmd_fastsetup.py checks all 16) */
static const DWORD itx_c[4] = { 0x20e82828, 0x9810d010, 0xb01010d0, 0x80b8b8b8 };

/* one channel (shift: 24 A, 16 R, 8 G, 0 B) at the quad's pixel (Q0 + x,
 * Q0 + y), exactly: Direct3D samples a pixel at its integer coordinate, so the
 * value is the plane of the strip's triangle - (TL, TR, BL) where x + y <
 * ITX_S, (TR, BR, BL) past the diagonal - as a numerator over ITX_S. The
 * integer part is returned, the fraction (in 1/ITX_S) in *frac */
static int iter_at(int shift, int x, int y, int *frac)
{
    int c0 = (int)(itx_c[0] >> shift & 255), c1 = (int)(itx_c[1] >> shift & 255),
        c2 = (int)(itx_c[2] >> shift & 255), c3 = (int)(itx_c[3] >> shift & 255), num;
    if (x + y < ITX_S)
        num = c0 * ITX_S + (c1 - c0) * x + (c2 - c0) * y;
    else
        num = c3 * ITX_S + (c3 - c2) * (x - ITX_S) + (c3 - c1) * (y - ITX_S);
    *frac = num % ITX_S;
    return num / ITX_S;
}

/* CRC-32 (IEEE, reflected) of the last frame's quad, each pixel as its
 * 0x00RRGGBB read back, low byte first */
static DWORD quad_crc(void)
{
    DWORD crc = 0xffffffffu, v;
    int x, y, i, b;
    for (y = Q0; y < Q1; y++)
        for (x = Q0; x < Q1; x++) {
            v = px(x, y);
            for (i = 0; i < 4; i++) {
                crc ^= (v >> (8 * i)) & 0xff;
                for (b = 0; b < 8; b++)
                    crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1)));
            }
        }
    return ~crc;
}

static void test_iterexact(const char *t)
{
    static const int at[4][2] = { { 0, 0 }, { ITX_S - 1, 0 }, { 0, ITX_S - 1 },
                                  { ITX_S - 1, ITX_S - 1 } };
    static const char *const name[4] = { "TL", "TR", "BL", "BR" };
    int tol = g_fmt == D3DFMT_X8R8G8B8 || g_fmt == D3DFMT_A8R8G8B8 ? 0 : 8;
    int k, f, a[4], whole;
    DWORD want[4], crc_rgb, crc_a;
    char what[48];
    for (k = 0; k < 4; k++) {
        want[k] = (DWORD)iter_at(16, at[k][0], at[k][1], &f) << 16 |
                  (DWORD)iter_at(8, at[k][0], at[k][1], &f) << 8 |
                  (DWORD)iter_at(0, at[k][0], at[k][1], &f);
        a[k] = iter_at(24, at[k][0], at[k][1], &f);
    }
    /* frame 1: the colour, blend and alpha test off */
    if (!frame_begin(0))
        return;
    untextured();
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHABLENDENABLE, FALSE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHATESTENABLE, FALSE);
    quad_c(Q0, Q0, Q1, Q1, 0.5f, itx_c[0], itx_c[1], itx_c[2], itx_c[3]);
    frame_end();
    whole = g_rw >= Q1 && g_rh >= Q1;
    crc_rgb = quad_crc();
    for (k = 0; k < 4; k++) {
        _snprintf(what, sizeof what, "%s colour", name[k]);
        what[sizeof what - 1] = 0;
        expect(t, what, Q0 + at[k][0], Q0 + at[k][1], want[k], tol);
    }
    /* frame 2: the alpha - the quad once per corner under alpha test EQUAL */
    if (!frame_begin(0))
        return;
    untextured();
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHATESTENABLE, TRUE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHAFUNC, D3DCMP_EQUAL);
    for (k = 0; k < 4; k++) {
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHAREF, (DWORD)a[k]);
        quad_c(Q0, Q0, Q1, Q1, 0.5f, itx_c[0], itx_c[1], itx_c[2], itx_c[3]);
    }
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHATESTENABLE, FALSE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHAFUNC, D3DCMP_ALWAYS);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHAREF, 0);
    frame_end();
    whole = whole && g_rw >= Q1 && g_rh >= Q1;
    crc_a = quad_crc();
    for (k = 0; k < 4; k++) {
        _snprintf(what, sizeof what, "%s alpha %02x (alpha test EQUAL)", name[k], a[k]);
        what[sizeof what - 1] = 0;
        expect(t, what, Q0 + at[k][0], Q0 + at[k][1], want[k], tol);
    }
    /* the fingerprint: boot A against boot D, frame for frame (a quad not read
     * back whole cannot be one - a fail) */
    say("  %s: CRC32 of the %dx%d quad - colour %08lx, alpha EQUAL %08lx%s; the same build at"
        " D3DFastSetup 0 and 0x03/0x13 must print the same two", t, ITX_S, ITX_S, crc_rgb, crc_a,
        whole ? "" : " - NOT read back whole");
    js("%s{\"test\":\"%s\",\"at\":\"crc32\",\"pixels\":%d,\"rgb\":\"%08lx\",\"alpha\":\"%08lx\","
       "\"ok\":%d}", sep(), t, ITX_S * ITX_S, crc_rgb, crc_a, whole);
    if (whole) g_pass++; else g_fail++;
}

/* ---- the Direct3D command FIFO's checks: fifolap, fifosync (vcr-kmd Diag\D3DCmdFifo) ----
 * Design G47 section 5. Explicit, never in the default list, and PATH-
 * AGNOSTIC: both pass on the direct path too (boot A records that), so a pass
 * does not say which path drew - d3dprobe_run.py --expect-fifo on|off reads
 * the flight recorder after the run for that (event 515).
 *
 * fifolap: LAP_LAYERS layers of 64 x 64 tiles of 4 x 4 pixels over the
 * readback window, each tile two triangles: 32768 a frame. The HAL sends RGB,
 * A, Z and Wfbi for every triangle, so one is a packet 3 of 25 dwords (a
 * header, three vertices of x, y, four float colour channels, z and w): 3.2
 * MB a frame, a little over three laps of the 1020 KB ring (two with
 * D3DFastSetup bit 0's packed colour). DrawPrimitiveUP in batches of
 * LAP_BATCH, alpha blending switched on and off between the batches at
 * ONE/ZERO - the same picture, but a state packet before every batch, so
 * state crosses the wraps too. LAP_FRAMES frames, each read back. Every tile
 * of a layer has its own colour and every layer its own blue; the 2x2 centre
 * of every tile - 16384 pixels a frame - must show the LAST layer's colour:
 * a packet lost, repeated or reordered at a wrap or a fence shows an earlier
 * layer's colour, or the clear's black, which no tile has. Each channel is
 * the middle of its 565 step and the check compares 565 values (555 on a
 * 1555 back buffer: pix_q), so a 16 bpp target stores the colour exactly and
 * a 32 bpp one cannot leave the step through an iterator a count or two off:
 * the transport is checked here, the iterator by iterexact. The RESULT's
 * entry gives "frames", "checked", "wrong" and the first wrong pixel with
 * what it "shows" ("layer N", "clear" or "other").
 *
 * fifosync: ONE managed 8x8 R5G6B5 texture, point sampled, SELECTARG1
 * (TEXTURE). 64 times in ONE frame: LockRect, fill with T_i, UnlockRect, then
 * a 32 x 32 quad in cell i of an 8 x 8 grid. The runtime brings the change to
 * the card's copy (a TEXBLT, or a lock of that copy) while quad i-1 may still
 * be queued in the ring: the driver must drain it first, and flush the
 * texture cache after. A missing drain shows quad i-1 in a later colour, a
 * missing flush the stale one; the centre of every cell must show its own
 * T_i, compared as the back buffer holds it (pix_q - how the TMU widens a 565
 * texel is not this check's business), and a wrong cell says which T_j it
 * "shows". It also turns the ring on and off 64 times a frame (phase 1a: the
 * texture-cache flush is a direct writer). */
#define LAP_TILES 64            /* 64 x 64 tiles of 4 x 4 px: the 256 x 256 readback window */
#define LAP_LAYERS 4
#define LAP_BATCH 1024          /* triangles a DrawPrimitiveUP */
#define LAP_FRAMES 3
#define LAP_TRIS (LAP_LAYERS * LAP_TILES * LAP_TILES * 2)       /* 32768 a frame */
#define SYNC_N 64               /* uploads and quads in the one frame: 8 x 8 cells of 32 x 32 */

/* fifolap: tile (tx, ty) of layer k as 565 fields - unique within a layer
 * (r5, g6 and blue's bit 0 carry tx and ty), each layer its own blue bits 1-2,
 * blue's bit 3 always set, so never black */
static void lap_565(int tx, int ty, int k, int *r5, int *g6, int *b5)
{
    *r5 = tx & 31;
    *g6 = ty & 63;
    *b5 = 8 | (tx >> 5 & 1) | (k & 3) << 1;
}

/* ... and the D3DCOLOR drawn: each channel the middle of its 565 step */
static DWORD lap_color(int tx, int ty, int k)
{
    int r5, g6, b5;
    lap_565(tx, ty, k, &r5, &g6, &b5);
    return 0xff000000u | (DWORD)(r5 << 3 | 4) << 16 | (DWORD)(g6 << 2 | 2) << 8 |
           (DWORD)(b5 << 3 | 4);
}

/* a 0x00RRGGBB (read back, or drawn) as its 565 value */
static DWORD pix565(DWORD c)
{
    return (c >> 19 & 31) << 11 | (c >> 10 & 63) << 5 | (c >> 3 & 31);
}

/* ... as the back buffer can hold it, for every compare of these two checks:
 * 565 at 16 bpp and at 32 bpp, 555 on a 1555 / x555 back buffer (another
 * driver's 16 bpp; a 565 green would split one 555 value in two) */
static DWORD pix_q(DWORD c)
{
    if (g_fmt == D3DFMT_X1R5G5B5 || g_fmt == D3DFMT_A1R5G5B5)
        return (c >> 19 & 31) << 10 | (c >> 11 & 31) << 5 | (c >> 3 & 31);
    return pix565(c);
}

/* a 565 value as the 0x00RRGGBB a 16 bpp read back gives (bit replication) */
static DWORD pix888(DWORD v)
{
    DWORD r = v >> 11 & 31, g = v >> 5 & 63, b = v & 31;
    return (r << 3 | r >> 2) << 16 | (g << 2 | g >> 4) << 8 | (b << 3 | b >> 2);
}

/* fifosync: T_i as a 565 word - every i its own (r5 and blue's bit 0 carry
 * i), blue's bit 4 always set, so never black */
static DWORD sync_565(int i)
{
    return (DWORD)((i & 31) << 11 | (5 * i & 63) << 5 | (16 | (i >> 5 & 1)));
}

/* what a wrong fifolap pixel shows: the clear, an earlier layer of its own
 * tile, or anything else */
static const char *lap_seen(int tx, int ty, DWORD got)
{
    static char b[16];
    int k;
    if (pix_q(got) == 0)
        return "clear";
    for (k = 0; k < LAP_LAYERS; k++)
        if (pix_q(got) == pix_q(lap_color(tx, ty, k) & 0xffffff)) {
            _snprintf(b, sizeof b, "layer %d", k);
            b[sizeof b - 1] = 0;
            return b;
        }
    return "other";
}

/* which T_j a wrong fifosync cell shows, -1 for none */
static int sync_seen(DWORD got)
{
    int j;
    for (j = 0; j < SYNC_N; j++)
        if (pix_q(got) == pix_q(pix888(sync_565(j))))
            return j;
    return -1;
}

static void lap_vtx(VC *v, float x, float y, DWORD c)
{
    v->x = x;
    v->y = y;
    v->z = 0.5f;
    v->rhw = 1.0f;
    v->c = c;
}

static void test_fifolap(const char *t)
{
    static VC v[LAP_BATCH * 3];
    int f, k, tx, ty, x, y, n, blend, ok, batches = 0, frames = 0, checked = 0, wrong = 0;
    int wf = -1, wx = -1, wy = -1;
    DWORD got, want, wgot = 0, wwant = 0;
    const char *seen = "";

    untextured();
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZENABLE, D3DZB_FALSE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_SRCBLEND, D3DBLEND_ONE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_DESTBLEND, D3DBLEND_ZERO);
    for (f = 0; f < LAP_FRAMES && !g_focus_lost; f++) {
        if (!frame_begin(0))
            break;
        IDirect3DDevice8_SetVertexShader(g_dev, FVF_C);
        n = blend = 0;
        for (k = 0; k < LAP_LAYERS; k++)
            for (ty = 0; ty < LAP_TILES; ty++)
                for (tx = 0; tx < LAP_TILES; tx++) {
                    float x0 = (float)(4 * tx), y0 = (float)(4 * ty);
                    DWORD c = lap_color(tx, ty, k);
                    VC *p = v + 3 * n;
                    lap_vtx(p + 0, x0, y0, c);
                    lap_vtx(p + 1, x0 + 4, y0, c);
                    lap_vtx(p + 2, x0, y0 + 4, c);
                    lap_vtx(p + 3, x0 + 4, y0, c);
                    lap_vtx(p + 4, x0 + 4, y0 + 4, c);
                    lap_vtx(p + 5, x0, y0 + 4, c);
                    n += 2;
                    if (n == LAP_BATCH) {
                        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHABLENDENABLE,
                                                        (DWORD)blend);
                        IDirect3DDevice8_DrawPrimitiveUP(g_dev, D3DPT_TRIANGLELIST, n, v,
                                                         sizeof v[0]);
                        blend = !blend;
                        batches++;
                        n = 0;
                    }
                }
        if (n) {                        /* none with these sizes; kept for any other */
            IDirect3DDevice8_DrawPrimitiveUP(g_dev, D3DPT_TRIANGLELIST, n, v, sizeof v[0]);
            batches++;
        }
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHABLENDENABLE, FALSE);
        frame_end();
        frames++;
        for (ty = 0; ty < LAP_TILES; ty++)
            for (tx = 0; tx < LAP_TILES; tx++)
                for (y = 4 * ty + 1; y <= 4 * ty + 2; y++)
                    for (x = 4 * tx + 1; x <= 4 * tx + 2; x++) {
                        if (x >= g_rw || y >= g_rh)
                            continue;
                        got = px(x, y);
                        want = lap_color(tx, ty, LAP_LAYERS - 1) & 0xffffff;
                        checked++;
                        if (pix_q(got) != pix_q(want) && wrong++ == 0) {
                            wf = f;
                            wx = x;
                            wy = y;
                            wgot = got;
                            wwant = want;
                            seen = lap_seen(tx, ty, got);
                        }
                    }
    }
    ok = frames == LAP_FRAMES && checked == LAP_FRAMES * LAP_TILES * LAP_TILES * 4 && !wrong;
    if (frames && checked < frames * LAP_TILES * LAP_TILES * 4)
        say("  %s: only %d of %d tile pixels were read back (via %s) - not a pass", t, checked,
            frames * LAP_TILES * LAP_TILES * 4, g_readvia);
    say("  %s: %d frame(s) of %d triangles, %d batches of %d (alpha blend ONE/ZERO switched"
        " between them); %d of %d tile pixels wrong -> %s", t, frames, LAP_TRIS, batches,
        LAP_BATCH, wrong, checked, ok ? "ok" : "FAIL");
    if (wrong)
        say("  %s: first wrong pixel, frame %d (%d,%d): got %06lx want %06lx - shows %s", t, wf,
            wx, wy, wgot, wwant, seen);
    js("%s{\"test\":\"%s\",\"at\":\"tiles\",\"frames\":%d,\"tris_per_frame\":%d,\"batch\":%d,"
       "\"checked\":%d,\"wrong\":%d", sep(), t, frames, LAP_TRIS, LAP_BATCH, checked, wrong);
    if (wrong)
        js(",\"first\":{\"frame\":%d,\"x\":%d,\"y\":%d,\"got\":\"%06lx\",\"want\":\"%06lx\","
           "\"shows\":\"%s\"}", wf, wx, wy, wgot, wwant, seen);
    js(",\"ok\":%d}", ok);
    if (ok) g_pass++; else g_fail++;
}

static void test_fifosync(const char *t)
{
    IDirect3DTexture8 *tx = NULL;
    D3DLOCKED_RECT lr;
    HRESULT hr;
    int i, x, y, ok, drawn = 0, checked = 0, wrong = 0, wi = -1, wseen = -1;
    DWORD got, wgot = 0;

    hr = IDirect3DDevice8_CreateTexture(g_dev, 8, 8, 1, 0, D3DFMT_R5G6B5, D3DPOOL_MANAGED, &tx);
    if (FAILED(hr) || !tx) {
        say("  %s: CreateTexture(8x8 R5G6B5, MANAGED) %08lx -> FAIL", t, hr);
        js("%s{\"test\":\"%s\",\"at\":\"texture\",\"error\":\"CreateTexture %08lx\",\"ok\":0}",
           sep(), t, hr);
        g_fail++;
        return;
    }
    if (frame_begin(0)) {
        IDirect3DDevice8_SetTexture(g_dev, 0, (IDirect3DBaseTexture8 *)tx);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLOROP, D3DTOP_SELECTARG1);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG1, D3DTA_TEXTURE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_ALPHAOP, D3DTOP_SELECTARG1);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_ALPHAARG1, D3DTA_DIFFUSE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MINFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MAGFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MIPFILTER, D3DTEXF_NONE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_TEXCOORDINDEX, 0);
        for (i = 0; i < SYNC_N && !g_focus_lost; i++) {
            WORD c = (WORD)sync_565(i);
            float x0 = (float)(32 * (i % 8)), y0 = (float)(32 * (i / 8));
            hr = IDirect3DTexture8_LockRect(tx, 0, &lr, NULL, 0);
            if (FAILED(hr)) {
                say("  %s: LockRect #%d %08lx", t, i, hr);
                break;
            }
            for (y = 0; y < 8; y++)
                for (x = 0; x < 8; x++)
                    ((WORD *)((BYTE *)lr.pBits + y * lr.Pitch))[x] = c;
            IDirect3DTexture8_UnlockRect(tx, 0);
            quad_t(x0, y0, x0 + 32, y0 + 32, 0xffffffff, 1.0f);
            drawn++;
        }
        frame_end();
    }
    IDirect3DDevice8_SetTexture(g_dev, 0, NULL);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MIPFILTER, D3DTEXF_NONE);
    untextured();
    IDirect3DTexture8_Release(tx);
    for (i = 0; i < drawn; i++) {
        x = 32 * (i % 8) + 16;
        y = 32 * (i / 8) + 16;
        if (x >= g_rw || y >= g_rh)
            continue;
        got = px(x, y);
        checked++;
        if (pix_q(got) != pix_q(pix888(sync_565(i))) && wrong++ == 0) {
            wi = i;
            wgot = got;
            wseen = sync_seen(got);
        }
    }
    ok = drawn == SYNC_N && checked == SYNC_N && !wrong;
    if (drawn && checked < drawn)
        say("  %s: only %d of %d cells were read back (via %s) - not a pass", t, checked, drawn,
            g_readvia);
    say("  %s: %d upload(s) and quads in one frame; %d of %d cells wrong -> %s", t, drawn, wrong,
        checked, ok ? "ok" : "FAIL");
    if (wrong)
        say("  %s: first wrong cell %d: got %06lx want %06lx - shows T_%d", t, wi, wgot,
            pix888(sync_565(wi)), wseen);
    js("%s{\"test\":\"%s\",\"at\":\"cells\",\"uploads\":%d,\"checked\":%d,\"wrong\":%d", sep(), t,
       drawn, checked, wrong);
    if (wrong)
        js(",\"first\":{\"cell\":%d,\"got\":\"%06lx\",\"want\":\"%06lx\",\"shows\":%d}", wi, wgot,
           pix888(sync_565(wi)), wseen);
    js(",\"ok\":%d}", ok);
    if (ok) g_pass++; else g_fail++;
}

/* ---- the VSA-100 texture path (vcr-kmd Diag\D3DBigTex) ------------------------------
 * tex512/tex1024/tex2048, mip2048, tex8888, dxt1/dxt3/dxt5, texhigh: each is
 * SKIPPED - not failed - when the HAL does not offer what it needs (a
 * MaxTextureWidth under the size, a format CheckDeviceFormat refuses), so the
 * same list runs on any driver and says what it could not check. */
static D3DCAPS8 g_caps;
static IDirect3D8 *g_d3d;
static D3DFORMAT g_adfmt;       /* the adapter format the device runs at */

static void skipped(const char *test, const char *why)
{
    say("  %s: skipped - %s", test, why);
    js("%s{\"test\":\"%s\",\"skipped\":\"%s\"}", sep(), test, why);
    g_skip++;
}

static void failed(const char *test, const char *what, HRESULT hr)
{
    say("  %s: %s %08lx", test, what, hr);
    js("%s{\"test\":\"%s\",\"error\":\"%s %08lx\",\"ok\":0}", sep(), test, what, hr);
    g_fail++;
}

static int tex_format_ok(D3DFORMAT f)
{
    return SUCCEEDED(IDirect3D8_CheckDeviceFormat(g_d3d, 0, D3DDEVTYPE_HAL, g_adfmt, 0,
                                                  D3DRTYPE_TEXTURE, f));
}

static WORD rgb565(DWORD c)
{
    return (WORD)(((c >> 19 & 31) << 11) | ((c >> 10 & 63) << 5) | (c >> 3 & 31));
}

/* cell (cx, cy) of an 8 x 8 cell pattern: a c0/c1 checker whose LAST cell is
 * green - a chip that samples only part of a big texture never shows it */
static DWORD cell_colour(int cx, int cy, DWORD c0, DWORD c1)
{
    if (cx == 7 && cy == 7)
        return 0xff00ff00;
    return ((cx + cy) & 1) ? c1 : c0;
}

/* one solid 4x4 block: colour0 = colour1 = c, every index 0 (DXT1's
 * 3-colour mode picks colour0 - opaque); DXT3 alpha all 15, DXT5 alpha0 =
 * alpha1 = 255 */
static void dxt_block(unsigned char *p, D3DFORMAT f, DWORD c)
{
    WORD v = rgb565(c);
    unsigned char *col = p;
    if (f == D3DFMT_DXT3) {
        memset(p, 0xff, 8);
        col = p + 8;
    } else if (f == D3DFMT_DXT5) {
        p[0] = p[1] = 0xff;
        memset(p + 2, 0, 6);
        col = p + 8;
    }
    col[0] = col[2] = (unsigned char)(v & 0xff);
    col[1] = col[3] = (unsigned char)(v >> 8);
    memset(col + 4, 0, 4);
}

static int g_lock_pitch;        /* what the last cells() LockRect answered */
static D3DPOOL g_cells_pool = D3DPOOL_MANAGED;  /* the *_def tests: D3DPOOL_DEFAULT */

/* a w x h one-level MANAGED texture of format f (R5G6B5, A8R8G8B8,
 * DXT1/3/5) holding the 8 x 8 cells. A DXT level is written as D3D8
 * documents it - rows of 4x4 blocks, (w / 4) x block bytes apart - and the
 * runtime's own Pitch is only reported (g_lock_pitch): writing at a pitch
 * that is not a block row's would run past the runtime's buffer */
static IDirect3DTexture8 *cells(const char *t, int w, int h, D3DFORMAT f, DWORD c0, DWORD c1)
{
    IDirect3DTexture8 *tx = NULL;
    D3DLOCKED_RECT lr;
    HRESULT hr;
    int x, y, cw = w / 8, ch = h / 8;
    hr = IDirect3DDevice8_CreateTexture(g_dev, w, h, 1, 0, f, g_cells_pool, &tx);
    if (FAILED(hr)) {
        failed(t, "CreateTexture", hr);
        return NULL;
    }
    hr = IDirect3DTexture8_LockRect(tx, 0, &lr, NULL, 0);
    if (FAILED(hr)) {
        failed(t, "LockRect", hr);
        IDirect3DTexture8_Release(tx);
        return NULL;
    }
    g_lock_pitch = lr.Pitch;
    if (f == D3DFMT_DXT1 || f == D3DFMT_DXT3 || f == D3DFMT_DXT5) {
        int blk = f == D3DFMT_DXT1 ? 8 : 16, bw = w / 4;
        say("  %s: LockRect pitch %d (a block row is %d)", t, lr.Pitch, bw * blk);
        for (y = 0; y < h / 4; y++)
            for (x = 0; x < bw; x++)
                dxt_block((unsigned char *)lr.pBits + y * bw * blk + x * blk, f,
                          cell_colour(x * 4 / cw, y * 4 / ch, c0, c1));
    } else {
        for (y = 0; y < h; y++) {
            char *row = (char *)lr.pBits + y * lr.Pitch;
            for (x = 0; x < w; x++) {
                DWORD c = cell_colour(x / cw, y / ch, c0, c1);
                if (f == D3DFMT_A8R8G8B8)
                    ((DWORD *)row)[x] = c | 0xff000000;
                else
                    ((WORD *)row)[x] = rgb565(c);
            }
        }
    }
    IDirect3DTexture8_UnlockRect(tx, 0);
    return tx;
}

/* the cells in a SYSTEMMEM texture, copied into a DEFAULT-pool one the way an
 * engine that keeps its own copies uploads: UpdateTexture (DP2 TEXBLT) or
 * CopyRects (the DirectDraw Blt), by=0/1 (UT2003's fonts, 2026-11-08) */
static IDirect3DTexture8 *cells_copied(const char *t, int w, int h, D3DFORMAT f, int by)
{
    IDirect3DTexture8 *src, *dst = NULL;
    IDirect3DSurface8 *ss = NULL, *ds = NULL;
    HRESULT hr;
    g_cells_pool = D3DPOOL_SYSTEMMEM;
    src = cells(t, w, h, f, 0xffff0000, 0xff0000ff);
    g_cells_pool = D3DPOOL_MANAGED;
    if (!src)
        return NULL;
    hr = IDirect3DDevice8_CreateTexture(g_dev, w, h, 1, 0, f, D3DPOOL_DEFAULT, &dst);
    if (FAILED(hr)) {
        failed(t, "CreateTexture(DEFAULT)", hr);
        IDirect3DTexture8_Release(src);
        return NULL;
    }
    if (by == 0) {
        hr = IDirect3DDevice8_UpdateTexture(g_dev, (IDirect3DBaseTexture8 *)src,
                                            (IDirect3DBaseTexture8 *)dst);
        if (FAILED(hr))
            failed(t, "UpdateTexture", hr);
    } else {
        IDirect3DTexture8_GetSurfaceLevel(src, 0, &ss);
        IDirect3DTexture8_GetSurfaceLevel(dst, 0, &ds);
        hr = IDirect3DDevice8_CopyRects(g_dev, ss, NULL, 0, ds, NULL);
        if (FAILED(hr))
            failed(t, "CopyRects", hr);
        if (ss) IDirect3DSurface8_Release(ss);
        if (ds) IDirect3DSurface8_Release(ds);
    }
    IDirect3DTexture8_Release(src);
    if (FAILED(hr)) {
        IDirect3DTexture8_Release(dst);
        return NULL;
    }
    return dst;
}

/* the cells texture drawn over [Q0,Q1) - 24 px a cell - and five cells read */
static void draw_cells(const char *t, IDirect3DTexture8 *tx)
{
    int cc[8], i;
    for (i = 0; i < 8; i++)
        cc[i] = Q0 + (int)((i + 0.5) * (Q1 - Q0) / 8);
    if (!frame_begin(0))
        return;
    IDirect3DDevice8_SetTexture(g_dev, 0, (IDirect3DBaseTexture8 *)tx);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLOROP, D3DTOP_MODULATE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG1, D3DTA_TEXTURE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG2, D3DTA_DIFFUSE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MINFILTER, D3DTEXF_POINT);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MAGFILTER, D3DTEXF_POINT);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MIPFILTER, D3DTEXF_NONE);
    quad_t(Q0, Q0, Q1, Q1, 0xffffffff, 1.0f);
    frame_end();
    IDirect3DDevice8_SetTexture(g_dev, 0, NULL);
    expect(t, "cell (0,0)", cc[0], cc[0], 0xff0000, 12);
    expect(t, "cell (1,0)", cc[1], cc[0], 0x0000ff, 12);
    expect(t, "cell (2,3)", cc[2], cc[3], 0x0000ff, 12);
    expect(t, "cell (6,7)", cc[6], cc[7], 0x0000ff, 12);
    expect(t, "last cell (7,7)", cc[7], cc[7], 0x00ff00, 12);
}

/* tex512 / tex1024 / tex2048 / tex8888 / dxt1 / dxt3 / dxt5 */
static void test_cells(const char *t, int w, int h, D3DFORMAT f)
{
    IDirect3DTexture8 *tx;
    char why[96];
    if ((int)g_caps.MaxTextureWidth < w || (int)g_caps.MaxTextureHeight < h) {
        _snprintf(why, sizeof why, "MaxTexture %lux%lu", g_caps.MaxTextureWidth,
                  g_caps.MaxTextureHeight);
        why[sizeof why - 1] = 0;
        skipped(t, why);
        return;
    }
    if (!tex_format_ok(f)) {
        _snprintf(why, sizeof why, "format %lu not offered", (unsigned long)f);
        why[sizeof why - 1] = 0;
        skipped(t, why);
        return;
    }
    if ((tx = cells(t, w, h, f, 0xffff0000, 0xff0000ff)) == NULL)
        return;
    draw_cells(t, tx);
    IDirect3DTexture8_Release(tx);
}


/* ---- dxt*_decode: does the TMU decode a DXT block as D3D does? ----------------
 * The cells tests use SOLID blocks (one colour, every index 0), which say
 * nothing about the inside of a block. UT2003's DXT5 font pages drew as
 * coloured noise in glyph-shaped boxes on .124 (2026-11-08) while the solid
 * tests passed at every size, so this one fills a DXD x DXD texture with
 * varied blocks - both endpoint orders, every index, DXT5's 6- and 8-alpha
 * modes, DXT3's explicit alpha - draws it g_dxm x g_dxm pixels a texel with
 * point sampling, and compares EVERY texel's centre pixel with the reference
 * decode below (RGB, then the alpha as white x alpha through the blender).
 * The *_decode1 tests draw one texel a pixel: that is what found the HAL's
 * missing half-pixel offset (every pixel showed texel x+1, y+1). */
static unsigned g_lcg = 12345u;
static unsigned lcg(void) { g_lcg = g_lcg * 1103515245u + 12345u; return g_lcg >> 8; }

static void c565(WORD v, int *r, int *g, int *b)
{
    *r = (v >> 11) & 31; *g = (v >> 5) & 63; *b = v & 31;
    *r = *r << 3 | *r >> 2; *g = *g << 2 | *g >> 4; *b = *b << 3 | *b >> 2;
}

/* the reference: texel (x,y) of a block, as 0xAARRGGBB */
static DWORD dxt_ref(const unsigned char *blk, D3DFORMAT f, int x, int y)
{
    const unsigned char *col = f == D3DFMT_DXT1 ? blk : blk + 8;
    WORD c0 = (WORD)(col[0] | col[1] << 8), c1 = (WORD)(col[2] | col[3] << 8);
    int r[4], g[4], b[4], a = 255, i, idx;
    DWORD bits = (DWORD)col[4] | (DWORD)col[5] << 8 | (DWORD)col[6] << 16 | (DWORD)col[7] << 24;
    c565(c0, &r[0], &g[0], &b[0]);
    c565(c1, &r[1], &g[1], &b[1]);
    if (f != D3DFMT_DXT1 || c0 > c1) {
        r[2] = (2 * r[0] + r[1]) / 3; g[2] = (2 * g[0] + g[1]) / 3; b[2] = (2 * b[0] + b[1]) / 3;
        r[3] = (r[0] + 2 * r[1]) / 3; g[3] = (g[0] + 2 * g[1]) / 3; b[3] = (b[0] + 2 * b[1]) / 3;
    } else {
        r[2] = (r[0] + r[1]) / 2; g[2] = (g[0] + g[1]) / 2; b[2] = (b[0] + b[1]) / 2;
        r[3] = g[3] = b[3] = 0;
    }
    idx = (bits >> (2 * (y * 4 + x))) & 3;
    if (f == D3DFMT_DXT1 && c0 <= c1 && idx == 3)
        a = 0;
    if (f == D3DFMT_DXT3) {
        int n = (blk[(y * 4 + x) / 2] >> (((y * 4 + x) & 1) * 4)) & 15;
        a = n << 4 | n;
    } else if (f == D3DFMT_DXT5) {
        int a0 = blk[0], a1 = blk[1], al[8], ai;
        unsigned long long ab = 0;
        for (i = 0; i < 6; i++)
            ab |= (unsigned long long)blk[2 + i] << (8 * i);
        al[0] = a0; al[1] = a1;
        if (a0 > a1) {
            for (i = 1; i < 7; i++)
                al[i + 1] = ((7 - i) * a0 + i * a1) / 7;
        } else {
            for (i = 1; i < 5; i++)
                al[i + 1] = ((5 - i) * a0 + i * a1) / 5;
            al[6] = 0; al[7] = 255;
        }
        ai = (int)((ab >> (3 * (y * 4 + x))) & 7);
        a = al[ai];
    }
    return (DWORD)a << 24 | (DWORD)r[idx] << 16 | (DWORD)g[idx] << 8 | (DWORD)b[idx];
}

#define DXD 32                  /* the decode texture: DXD x DXD texels... */
static int g_dxm = 4;           /* ...drawn g_dxm x g_dxm pixels each, read at the centre */
static int g_dump_decode = 1;  /* the RGB frame of a failed decode test in the log */
static int g_dtw = DXD, g_dth = DXD, g_dox, g_doy;  /* texture size, window drawn (DXD^2) */

static void quad_uv(float x0, float y0, float x1, float y1, float u0, float v0, float u1,
                    float v1)
{
    VT q[4] = { { x0, y0, 0.5f, 1, 0xffffffff, u0, v0 }, { x1, y0, 0.5f, 1, 0xffffffff, u1, v0 },
                { x0, y1, 0.5f, 1, 0xffffffff, u0, v1 }, { x1, y1, 0.5f, 1, 0xffffffff, u1, v1 } };
    IDirect3DDevice8_SetVertexShader(g_dev, FVF_T);
    IDirect3DDevice8_DrawPrimitiveUP(g_dev, D3DPT_TRIANGLESTRIP, 2, q, sizeof q[0]);
}

static void test_dxt_decode(const char *t, D3DFORMAT f)
{
    static unsigned char data[512 * 512 * 2];   /* blocks of up to 512x512, or 565 texels */
    IDirect3DTexture8 *tx = NULL;
    D3DLOCKED_RECT lr;
    HRESULT hr;
    int blk = f == D3DFMT_DXT1 ? 8 : 16, bw = g_dtw / 4, bh = g_dth / 4, i, x, y, pass;
    int bad[2] = { 0, 0 };
    int raw = f == D3DFMT_R5G6B5;      /* not a DXT: 2-byte texels, rows of DXD */
    if (raw) { blk = 32; }             /* a "block" = one 4x4 tile's bytes is not used: see below */
    if (!tex_format_ok(f)) {
        skipped(t, "format not offered");
        return;
    }
    g_lcg = 12345u;
    for (i = 0; i < (raw ? g_dtw * g_dth * 2 : bw * bh * blk); i++)
        data[i] = (unsigned char)lcg();
    for (i = 0; i < (raw ? 0 : bw * bh); i++) { /* both colour orders, both DXT5 alpha modes */
        unsigned char *b = data + i * blk, *col = f == D3DFMT_DXT1 ? b : b + 8;
        WORD c0 = (WORD)(col[0] | col[1] << 8), c1 = (WORD)(col[2] | col[3] << 8);
        if (((i & 1) != 0) != (c0 > c1)) {
            col[0] = (unsigned char)c1; col[1] = (unsigned char)(c1 >> 8);
            col[2] = (unsigned char)c0; col[3] = (unsigned char)(c0 >> 8);
        }
        if (f == D3DFMT_DXT5 && (((i >> 1) & 1) != 0) != (b[0] > b[1])) {
            unsigned char s = b[0]; b[0] = b[1]; b[1] = s;
        }
    }
    hr = IDirect3DDevice8_CreateTexture(g_dev, g_dtw, g_dth, 1, 0, f, D3DPOOL_MANAGED, &tx);
    if (FAILED(hr)) { failed(t, "CreateTexture", hr); return; }
    hr = IDirect3DTexture8_LockRect(tx, 0, &lr, NULL, 0);
    if (FAILED(hr)) { failed(t, "LockRect", hr); IDirect3DTexture8_Release(tx); return; }
    if (raw) {
        for (y = 0; y < g_dth; y++)
            memcpy((char *)lr.pBits + y * lr.Pitch, data + y * g_dtw * 2, g_dtw * 2);
    } else {
        memcpy(lr.pBits, data, bw * bh * blk);
    }
    IDirect3DTexture8_UnlockRect(tx, 0);
    for (pass = 0; pass < 2; pass++) {  /* 0: RGB, 1: alpha (white x alpha, blended) */
        int shown = 0;
        if (pass && (f == D3DFMT_DXT1 || raw))
            break;
        if (!frame_begin(0))
            break;
        /* the alpha pass: white diffuse times the texture's alpha, by the
         * blender (SRCALPHA, ZERO) onto the black clear - not ALPHAREPLICATE,
         * which the vcr-kmd HAL does not do (color_path masks the modifier) */
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHABLENDENABLE, pass ? TRUE : FALSE);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_SRCBLEND, D3DBLEND_SRCALPHA);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_DESTBLEND, D3DBLEND_ZERO);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHATESTENABLE, FALSE);
        IDirect3DDevice8_SetTexture(g_dev, 0, (IDirect3DBaseTexture8 *)tx);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLOROP, D3DTOP_SELECTARG1);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG1,
                                              pass ? D3DTA_DIFFUSE : D3DTA_TEXTURE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_ALPHAOP, D3DTOP_SELECTARG1);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_ALPHAARG1, D3DTA_TEXTURE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MINFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MAGFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MIPFILTER, D3DTEXF_NONE);
        quad_uv(Q0 - 0.5f, Q0 - 0.5f, Q0 + DXD * g_dxm - 0.5f, Q0 + DXD * g_dxm - 0.5f,
                (float)g_dox / g_dtw, (float)g_doy / g_dth, (float)(g_dox + DXD) / g_dtw,
                (float)(g_doy + DXD) / g_dth);
        frame_end();
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHABLENDENABLE, FALSE);
        IDirect3DDevice8_SetTexture(g_dev, 0, NULL);
        for (y = 0; y < DXD; y++)
            for (x = 0; x < DXD; x++) {
                DWORD r, want, got;
                int tx_ = g_dox + x, ty_ = g_doy + y;
                if (raw) {
                    int rr, gg, bb;
                    c565((WORD)(data[(ty_ * g_dtw + tx_) * 2] | data[(ty_ * g_dtw + tx_) * 2 + 1] << 8),
                         &rr, &gg, &bb);
                    r = 0xff000000u | (DWORD)rr << 16 | (DWORD)gg << 8 | (DWORD)bb;
                } else {
                    r = dxt_ref(data + ((ty_ / 4) * bw + tx_ / 4) * blk, f, tx_ & 3, ty_ & 3);
                }
                int k, ok = 1;
                if (pass)
                    want = (r >> 24) * 0x010101u;
                else
                    want = r & 0xffffff;
                got = px(Q0 + x * g_dxm + g_dxm / 2, Q0 + y * g_dxm + g_dxm / 2);
                for (k = 0; k < 3; k++)
                    if (abs((int)(got >> (8 * k) & 255) - (int)(want >> (8 * k) & 255)) > 12)
                        ok = 0;
                if (!ok) {
                    bad[pass]++;
                    if (shown++ < 12)
                        say("  %s %s texel (%d,%d) block %d sub (%d,%d): got %06lx want %06lx",
                            t, pass ? "alpha" : "rgb", x, y, (y / 4) * bw + x / 4, x & 3, y & 3,
                            got, want);
                }
            }
        if (!pass && bad[0] && g_dump_decode) {   /* the RGB frame, to work out the rule */
            for (y = 0; y < DXD; y++) {
                char line[DXD * 7 + 1];
                for (x = 0; x < DXD; x++)
                    sprintf(line + 7 * x, "%06lx ", px(Q0 + x * g_dxm + g_dxm / 2, Q0 + y * g_dxm + g_dxm / 2));
                say("  DUMP %s %d %s", t, y, line);
            }
        }
    }
    IDirect3DTexture8_Release(tx);
    say("  %s: %d of %d rgb texels wrong, %d alpha", t, bad[0], DXD * DXD, bad[1]);
    js("%s{\"test\":\"%s\",\"at\":\"every texel\",\"rgb_wrong\":%d,\"alpha_wrong\":%d,\"ok\":%d}",
       sep(), t, bad[0], bad[1], !bad[0] && !bad[1]);
    if (!bad[0] && !bad[1]) g_pass++; else g_fail++;
}

/* mip2048: a full 2048 chain, each level one colour - 0 red, 1 green, 2 blue,
 * 3 yellow (the 256 level: where TBIG's texBaseAddr points), 4 magenta, the
 * rest cyan - drawn 192 px wide at 0.8, 2.4, 4.8, 9.6 and 19.2 texels a pixel
 * (LOD n + 0.26: floor and round agree) with point mip filtering: levels
 * before, AT and after the base must all come out */
static void test_mip2048(const char *t)
{
    static const DWORD lc[6] = { 0xffff0000, 0xff00ff00, 0xff0000ff, 0xffffff00, 0xffff00ff,
                                 0xff00ffff };
    static const struct { float ratio; DWORD want; const char *what; } q[5] = {
        { 0.8f, 0xff0000, "level 0 (2048)" }, { 2.4f, 0x00ff00, "level 1 (1024)" },
        { 4.8f, 0x0000ff, "level 2 (512)" }, { 9.6f, 0xffff00, "level 3 (256, the base)" },
        { 19.2f, 0xff00ff, "level 4 (128)" } };
    IDirect3DTexture8 *tx = NULL;
    HRESULT hr;
    DWORD lv, n;
    int i;
    if (g_caps.MaxTextureWidth < 2048 || g_caps.MaxTextureHeight < 2048) {
        skipped(t, "MaxTexture under 2048");
        return;
    }
    hr = IDirect3DDevice8_CreateTexture(g_dev, 2048, 2048, 0, 0, D3DFMT_R5G6B5, D3DPOOL_MANAGED, &tx);
    if (FAILED(hr)) {
        failed(t, "CreateTexture(2048, full chain)", hr);
        return;
    }
    n = IDirect3DTexture8_GetLevelCount(tx);
    say("  %lu levels", n);
    for (lv = 0; lv < n; lv++) {
        D3DLOCKED_RECT lr;
        D3DSURFACE_DESC ld;
        WORD v = rgb565(lc[lv < 5 ? lv : 5]);
        DWORD x, y;
        IDirect3DTexture8_GetLevelDesc(tx, lv, &ld);
        if (FAILED(IDirect3DTexture8_LockRect(tx, lv, &lr, NULL, 0)))
            continue;
        for (y = 0; y < ld.Height; y++)
            for (x = 0; x < ld.Width; x++)
                ((WORD *)((char *)lr.pBits + y * lr.Pitch))[x] = v;
        IDirect3DTexture8_UnlockRect(tx, lv);
    }
    for (i = 0; i < 5; i++) {
        if (!frame_begin(0))
            break;
        IDirect3DDevice8_SetTexture(g_dev, 0, (IDirect3DBaseTexture8 *)tx);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLOROP, D3DTOP_SELECTARG1);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG1, D3DTA_TEXTURE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MINFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MAGFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MIPFILTER, D3DTEXF_POINT);
        quad_t(Q0, Q0, Q1, Q1, 0xffffffff, (float)(Q1 - Q0) * q[i].ratio / 2048.0f);
        frame_end();
        expect(t, q[i].what, 128, 128, q[i].want, 12);
    }
    IDirect3DDevice8_SetTexture(g_dev, 0, NULL);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MIPFILTER, D3DTEXF_NONE);
    IDirect3DTexture8_Release(tx);
}

/* texhigh: ~20 MB of 256x256 grey textures drawn first (so each is placed in
 * video memory), then the 64x64 cells texture - which lands above 16 MB on
 * .124's 27 MB heap. A Voodoo3-width texture address (bits 23:4) samples it
 * 16 MB lower and the cells come out wrong; the VSA-100 path's 26 bits read
 * it right. The fill stops early on any failure and says how far it got */
#define HIGH_FILL_KB    (20 * 1024)
static void test_texhigh(const char *t)
{
    static IDirect3DTexture8 *fill[HIGH_FILL_KB / 128];
    IDirect3DTexture8 *tx;
    int nf = 0, i;
    char what[64];
    for (nf = 0; nf < HIGH_FILL_KB / 128; nf++) {
        D3DLOCKED_RECT lr;
        int y, x;
        if (FAILED(IDirect3DDevice8_CreateTexture(g_dev, 256, 256, 1, 0, D3DFMT_R5G6B5,
                                                  D3DPOOL_MANAGED, &fill[nf])))
            break;
        if (SUCCEEDED(IDirect3DTexture8_LockRect(fill[nf], 0, &lr, NULL, 0))) {
            for (y = 0; y < 256; y++)
                for (x = 0; x < 256; x++)
                    ((WORD *)((char *)lr.pBits + y * lr.Pitch))[x] = rgb565(0x808080);
            IDirect3DTexture8_UnlockRect(fill[nf], 0);
        }
        if (!frame_begin(0)) {                  /* drawn once: placed in video memory now */
            IDirect3DTexture8_Release(fill[nf]);
            break;
        }
        IDirect3DDevice8_SetTexture(g_dev, 0, (IDirect3DBaseTexture8 *)fill[nf]);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLOROP, D3DTOP_SELECTARG1);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG1, D3DTA_TEXTURE);
        quad_t(0, 0, 8, 8, 0xffffffff, 1.0f);
        IDirect3DDevice8_EndScene(g_dev);
        IDirect3DDevice8_Present(g_dev, NULL, NULL, NULL, NULL);
    }
    IDirect3DDevice8_SetTexture(g_dev, 0, NULL);
    say("  texhigh: %d fill textures, %d KB drawn before the probe", nf, nf * 128);
    _snprintf(what, sizeof what, "after %d KB", nf * 128);
    what[sizeof what - 1] = 0;
    if (!strcmp(t, "texhigh_dxt5")) {
        /* the same with a single-level DXT5 512x512 (DirectDraw places it)
         * and the decode check - UT2003's font pages load late (2026-11-08) */
        test_cells("texhigh_dxt5_512", 512, 512, D3DFMT_DXT5);
        test_dxt_decode("texhigh_dxt5_decode", D3DFMT_DXT5);
    } else if ((tx = cells(t, 64, 64, D3DFMT_R5G6B5, 0xffff0000, 0xff0000ff)) != NULL) {
        draw_cells(t, tx);
        IDirect3DTexture8_Release(tx);
    }
    js("%s{\"test\":\"%s\",\"note\":\"%s\"}", sep(), t, what);    /* neither pass nor fail */
    for (i = 0; i < nf; i++)
        IDirect3DTexture8_Release(fill[i]);
}

/* one check of the fifo test made after the release (no pixel: what was read) */
static void fifo_check(const char *what, const char *got, int ok)
{
    say("  fifo %s: %s -> %s", what, got, ok ? "ok" : "FAIL");
    js("%s{\"test\":\"fifo\",\"at\":\"%s\",\"got\":\"%s\",\"ok\":%d}", sep(), what, got, ok);
    if (ok) g_pass++; else g_fail++;
}

/* the fifo test's checks that need the device gone (G01 design 5), into the
 * same checks list: both FIFOs off after the run, the 2D engine still on, and
 * - when a FIFO was on before - the guard's reset counted. On a driver that
 * does not answer the escapes they are SKIPPED, never passed. */
static void fifo_after_checks(void)
{
    vcr_2d_stats st;
    char got[64];
    HDC dc;
    int n;
    if (!fifo_after()) {
        skipped("fifo", "vcr-kmd VCR_ESC_FIFO did not answer: the command FIFO checks need it");
        return;
    }
    _snprintf(got, sizeof got, "cmdFifo0 baseSize %x, cmdFifo1 %x", g_fifo_after.fifo[0].basesize,
              g_fifo_after.fifo[1].basesize);
    got[sizeof got - 1] = 0;
    fifo_check("after: both command FIFOs off", got, !fifo_any_on(&g_fifo_after));
    memset(&st, 0, sizeof st);
    dc = GetDC(NULL);
    n = dc ? ExtEscape(dc, VCR_ESC_2D_STATS, 0, NULL, sizeof st, (LPSTR)&st) : 0;
    if (dc)
        ReleaseDC(NULL, dc);
    if (n < (int)sizeof st || st.size < sizeof st) {
        skipped("fifo", "VCR_ESC_2D_STATS did not answer: the 2D engine check needs it");
    } else {
        _snprintf(got, sizeof got, "flags %x", st.flags);
        got[sizeof got - 1] = 0;
        fifo_check("after: 2D engine still on", got, (st.flags & VCR_2DS_F_ENGINE) != 0);
    }
    if (fifo_any_on(&g_fifo_before)) {
        _snprintf(got, sizeof got, "guard resets %u -> %u", g_fifo_before.resets,
                  g_fifo_after.resets);
        got[sizeof got - 1] = 0;
        fifo_check("on before: the guard reset it", got,
                   g_fifo_after.resets >= g_fifo_before.resets + 1);
    }
}

/* ---- residue (G03; explicit: --tests residue, never in the default list) --------
 * The 3D state a Glide program leaves in the chip and the Direct3D HAL never
 * writes (vcr-kmd Diag\D3DSafe bit 1 clears it), checked through what it does
 * to a frame: every check is named after the residue class that breaks it.
 * The layout and the values are G03.md section 4.3's, computed here. */

/* what an R5G6B5 texel of colour c reads as once expanded (808080 -> 848284):
 * the texture is R5G6B5 at any target depth */
static DWORD texel565(DWORD c)
{
    WORD w = rgb565(c);
    return expand(D3DFMT_R5G6B5, (const unsigned char *)&w);
}

/* a 64x64 R5G6B5 texture of four 32x32 cells: c[0] top left, c[1] top right,
 * c[2] bottom left, c[3] bottom right */
static IDirect3DTexture8 *four_cells(const DWORD c[4])
{
    IDirect3DTexture8 *t = NULL;
    D3DLOCKED_RECT lr;
    HRESULT hr;
    int x, y;
    hr = IDirect3DDevice8_CreateTexture(g_dev, 64, 64, 1, 0, D3DFMT_R5G6B5, D3DPOOL_MANAGED, &t);
    if (FAILED(hr)) {
        say("  CreateTexture(64, R5G6B5) %08lx", hr);
        return NULL;
    }
    hr = IDirect3DTexture8_LockRect(t, 0, &lr, NULL, 0);
    if (FAILED(hr)) {
        say("  texture LockRect %08lx", hr);
        IDirect3DTexture8_Release(t);
        return NULL;
    }
    for (y = 0; y < 64; y++) {
        WORD *row = (WORD *)((char *)lr.pBits + y * lr.Pitch);
        for (x = 0; x < 64; x++)
            row[x] = rgb565(c[(y >> 5) * 2 + (x >> 5)]);
    }
    IDirect3DTexture8_UnlockRect(t, 0);
    return t;
}

/* Frame 1 over a 000040 clear, Z = 1 - a pixel centre is an integer, so a
 * quad edge at n - 0.5 covers pixel n exactly; nothing overlaps but the two
 * depth quads:
 *   fbi combine        flat 40a0e0 at 8..71 x 8..71        FBI combineMode bit 31 / outshift
 *   tmu0 <cell>        64x64 four-cell texture 1:1 at 96..159 x 8..71, MODULATE x white,
 *                      point sampled - white red green grey  TMU selects, texture chroma
 *                                                          substitution, 2PPC
 *   tmu1 two-stage     red, then stage 1 MODULATE x grey at 184..247   TMU1 combine, 2PPC
 *   depth pass/reject/pass far   yellow z .25 at 8..119, then magenta z .75
 *                      at 64..175, LESSEQUAL, rows 96..143  a stale stencil honoured
 *                                                          (nothing draws), a broken Z
 *   row <y> x<x>       a green band 8..247 x 160..167, 3 samples a row   SLI bands, aaCtrl
 * Frame 2: one cyan quad over the whole window (-0.5..255.5):
 *   cover <where>      the 4 corners and the centre         aaCtrl offset, clip rectangle 1
 * Tolerance 8 at 32 bpp, 12 at 16 (tmu1 16). With --noz the depth checks are
 * SKIPPED - a check that did not run is not a pass. The state it changes is
 * put back to what the other tests assume (no texture, stage 1 off, Z off). */
static void test_residue(const char *t)
{
    static const DWORD cell[4] = { 0xffffffff, 0xffff0000, 0xff00ff00, 0xff808080 };
    static const struct { int x, y; const char *what; } tc[4] = {
        { 112, 24, "tmu0 white" }, { 144, 24, "tmu0 red" }, { 112, 56, "tmu0 green" },
        { 144, 56, "tmu0 grey" } };
    static const struct { int x, y; const char *what; } cv[5] = {
        { 0, 0, "cover top left" }, { 255, 0, "cover top right" }, { 0, 255, "cover bottom left" },
        { 255, 255, "cover bottom right" }, { 128, 128, "cover centre" } };
    static const int rx[3] = { 16, 128, 240 };
    int tol = g_fmt == D3DFMT_X8R8G8B8 || g_fmt == D3DFMT_A8R8G8B8 ? 8 : 12;
    IDirect3DTexture8 *cells4 = four_cells(cell);
    IDirect3DTexture8 *red = checker(16, 0xffff0000, 0xffff0000);
    IDirect3DTexture8 *grey = checker(16, 0xff808080, 0xff808080);
    char what[32];
    int k, y;

    if (!cells4 || !red || !grey) {
        js("%s{\"test\":\"%s\",\"error\":\"texture\",\"ok\":0}", sep(), t);
        g_fail++;
        goto out;
    }
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHABLENDENABLE, FALSE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHATESTENABLE, FALSE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_FOGENABLE, FALSE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_STENCILENABLE, FALSE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZENABLE, g_noz ? D3DZB_FALSE : D3DZB_TRUE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZWRITEENABLE, TRUE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZFUNC, D3DCMP_ALWAYS);

    if (!frame_begin(0x00000040))
        goto out;
    /* the FBI alone */
    untextured();
    quad_c(7.5f, 7.5f, 71.5f, 71.5f, 0.5f, 0xff40a0e0, 0xff40a0e0, 0xff40a0e0, 0xff40a0e0);
    /* one texture */
    IDirect3DDevice8_SetTexture(g_dev, 0, (IDirect3DBaseTexture8 *)cells4);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLOROP, D3DTOP_MODULATE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG1, D3DTA_TEXTURE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG2, D3DTA_DIFFUSE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MINFILTER, D3DTEXF_POINT);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MAGFILTER, D3DTEXF_POINT);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MIPFILTER, D3DTEXF_NONE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_TEXCOORDINDEX, 0);
    quad_t(95.5f, 7.5f, 159.5f, 71.5f, 0xffffffff, 1.0f);
    /* two stages: the second TMU */
    IDirect3DDevice8_SetTexture(g_dev, 0, (IDirect3DBaseTexture8 *)red);
    IDirect3DDevice8_SetTexture(g_dev, 1, (IDirect3DBaseTexture8 *)grey);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLOROP, D3DTOP_MODULATE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLORARG1, D3DTA_TEXTURE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLORARG2, D3DTA_CURRENT);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_ALPHAOP, D3DTOP_SELECTARG2);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_ALPHAARG2, D3DTA_CURRENT);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_MINFILTER, D3DTEXF_POINT);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_MAGFILTER, D3DTEXF_POINT);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_TEXCOORDINDEX, 1);
    quad_t2(183.5f, 7.5f, 247.5f, 71.5f, 0xffffffff);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLOROP, D3DTOP_DISABLE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_ALPHAOP, D3DTOP_DISABLE);
    IDirect3DDevice8_SetTexture(g_dev, 1, NULL);
    untextured();
    /* depth: the near quad, then the far one over half of it */
    if (!g_noz) {
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZFUNC, D3DCMP_LESSEQUAL);
        quad_c(7.5f, 95.5f, 119.5f, 143.5f, 0.25f, 0xffffff00, 0xffffff00, 0xffffff00, 0xffffff00);
        quad_c(63.5f, 95.5f, 175.5f, 143.5f, 0.75f, 0xffff00ff, 0xffff00ff, 0xffff00ff,
               0xffff00ff);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZFUNC, D3DCMP_ALWAYS);
    }
    /* eight rows */
    quad_c(7.5f, 159.5f, 247.5f, 167.5f, 0.5f, 0xff00ff00, 0xff00ff00, 0xff00ff00, 0xff00ff00);
    frame_end();
    expect(t, "fbi combine", 40, 40, 0x40a0e0, tol);
    for (k = 0; k < 4; k++)
        expect(t, tc[k].what, tc[k].x, tc[k].y, texel565(cell[k]), tol);
    expect(t, "tmu1 two-stage", 216, 40, texel565(0x808080) & 0xff0000, 16);
    if (g_noz) {
        skipped(t, "depth pass/reject: no depth buffer (--noz)");
    } else {
        expect(t, "depth pass", 32, 120, 0xffff00, tol);
        expect(t, "depth reject", 92, 120, 0xffff00, tol);
        expect(t, "depth pass far", 150, 120, 0xff00ff, tol);
    }
    for (y = 160; y < 168; y++)
        for (k = 0; k < 3; k++) {
            _snprintf(what, sizeof what, "row %d x%d", y, rx[k]);
            what[sizeof what - 1] = 0;
            expect(t, what, rx[k], y, 0x00ff00, tol);
        }

    if (!frame_begin(0x00000040))
        goto out;
    quad_c(-0.5f, -0.5f, 255.5f, 255.5f, 0.5f, 0xff00ffff, 0xff00ffff, 0xff00ffff, 0xff00ffff);
    frame_end();
    for (k = 0; k < 5; k++)
        expect(t, cv[k].what, cv[k].x, cv[k].y, 0x00ffff, tol);
out:
    IDirect3DDevice8_SetTexture(g_dev, 0, NULL);
    IDirect3DDevice8_SetTexture(g_dev, 1, NULL);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLOROP, D3DTOP_DISABLE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_ALPHAOP, D3DTOP_DISABLE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZENABLE, D3DZB_FALSE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZWRITEENABLE, TRUE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZFUNC, D3DCMP_LESSEQUAL);
    untextured();
    if (cells4)
        IDirect3DTexture8_Release(cells4);
    if (red)
        IDirect3DTexture8_Release(red);
    if (grey)
        IDirect3DTexture8_Release(grey);
}

/* ---- strips and fans, A/B: the G49 part A tests (vcr-kmd Diag\D3DFastSetup bit 2) ----
 * Design evidence/d3dplan_1112/designs/G49.md section 6. Explicit, never in
 * the default list; `--tests prims` runs them all but strip_bigst.
 *
 * Bit 2 sends a strip or a fan as n + 2 vertices - one a triangle after the
 * first three, the setup unit keeping the other two - where the proven path
 * sends every triangle as three. Each test draws its mesh TWICE in one
 * frame: copy A through the primitive under test, in the left half of the
 * readback window, and copy B AB_DX (128) px to the right as the same
 * triangles in a non-indexed TRIANGLELIST, in Direct3D's own order (an odd
 * strip triangle as (i+1, i, i+2), a fan's as (0, i+1, i+2)): the proven
 * path, which bit 2 never touches. Every x and y is on the setup unit's 1/16
 * grid, so the 128 px shift is exact and the copies rasterize alike, and no
 * two vertices of a mesh share a y (the setup unit sorts a triangle's
 * vertices by y; a tie is inferred to matter, so none is left to its order).
 * ab_count then compares the halves pixel for pixel: a pixel drawn in one
 * copy only, a pixel more than one native LSB apart on any channel (565:
 * 5/6/5 bits; 32 bpp: 8), and the one-LSB pixels. A pass is 0, 0 and at most
 * 1 % of the covered pixels (the rounding of a triangle given in another
 * vertex order), with something drawn and the window read back whole. With
 * bit 2 clear both copies take the old path, so every test must pass there
 * first (boot A): that proves the comparator before any armed run. Where
 * Direct3D fixes the answer the colour is checked as well: at an untextured
 * triangle's centroid pixel the plane of its three vertex colours (tol 24,
 * the gouraud tests'), and in cull_prims each centroid shows its colour or
 * the clear one as D3D's facing rule says.
 *
 *   strip_ab       a 24-triangle band strip, steep per-vertex colours, Z 0.1
 *                  to 0.9 under an occluder at Z 0.5 over the upper half of
 *                  its right third: A/B, and the centroids of triangles 0, 1,
 *                  11 and 23 (none occluded)
 *   strip_ab_tex   the strip with a 64x64 white/grey checker MODULATE, point
 *                  sampled, rhw 1 -> 0.4, |S/W| and |T/W| under 256 at every
 *                  vertex (the guard never trips); strip_ab_tex2 adds the
 *                  second stage, its coordinates the other way round
 *   fan_ab         a 16-triangle fan, pivot (64, 72), 17 rim vertices on r 44
 *                  from 0 to 300 degrees: A/B and 4 centroids
 *   istrip_ab, ifan_ab   the strip and the fan through DrawIndexedPrimitiveUP,
 *                  the vertex array shuffled (non-sequential WORD indices)
 *   cull_prims     two 6-triangle strips and two 8-triangle fans, one of each
 *                  facing, and a 12-triangle indexed list with one triangle
 *                  listed the other way round, in three frames - CULLMODE
 *                  NONE, CW, CCW: every centroid of both copies against D3D's
 *                  facing rule, and A/B each frame. Also the first silicon
 *                  check of the HAL's CW/CCW mapping on the old path (G74)
 *   clipfan        one triangle across the viewport's left edge (the runtime
 *                  may clip it into a fan - the census says what came): 6
 *                  inside samples at its barycentric colour, 2 outside it at
 *                  the clear
 *   prim_mix       a fan, a 1-triangle list, a strip, a fan and an indexed list
 *                  in one frame against all of them as lists: a fan that left
 *                  the setup unit in fan mode breaks the strip drawn after it
 *   strip_bigst    the two-stage strip with u 0 -> 15 and rhw 0.25 -> 1, so
 *                  |S/W| reaches 3840 (inside the 16.32 iterator, G89). With
 *                  the S/W guard on (the default) the first vertex past 256
 *                  makes the rest three-vertex triangles and A/B passes
 *                  trivially; with Diag\D3DFastSetup bit 8 (VCR_FS_NOGUARD,
 *                  test only) it is experiment E4: does a continued triangle
 *                  mis-wrap a large S/W on this silicon?
 *   ilist_ab       G49 part B (Diag\D3DFastSetup bit 3, the autostrip of
 *                  indexed lists): a 6x4 quad grid as one 49-triangle indexed
 *                  list, a row a pattern (strip order, rotated triangles with a
 *                  jump, fans with their switches, a shuffle) and a
 *                  degenerate triangle, through DrawIndexedPrimitiveUP. Three
 *                  frames: CULLMODE NONE (A/B and a centroid a row), CW (it
 *                  keeps every triangle, so with culling on a continuation
 *                  the chip winds the other way shows as a hole), and the
 *                  same list on a grid whose rows each lie on one y, as a
 *                  terrain's - A/B, and the two copies' CRC32s, which must be
 *                  EQUAL: with bit 3 a continued triangle's two tied vertices
 *                  may reach the setup unit's y sort in another order than
 *                  the START that drew it before
 *
 * The pure part - the meshes, D3D's order and facing, the plane, ab_count -
 * calls no Direct3D and is compiled on the host from this source by
 * tests/python/test_vcr_kmd_strip_probe.py. */
#define AB_DX 128               /* copy B: this far right of copy A */
#define AB_CLEAR 0x00ff00ffu    /* magenta: no mesh colour here reaches R 248 (R5 31) */
#define AB_MAXV 40              /* vertices a mesh at most (ilist_ab: 35) */
#define AB_MAXT 56              /* triangles a mesh at most (ilist_ab: 49) */
#define AB_OCC_X0 72            /* the occluder (copy A; +AB_DX for B): the upper half */
#define AB_OCC_X1 116           /* of the strip's right third, Z 0.5 - every strip pixel */
#define AB_OCC_Y0 10            /* under it is deeper than 0.57, so it loses the Z test */
#define AB_OCC_Y1 64            /* by thousands of D16 LSBs */

typedef struct {
    D3DPRIMITIVETYPE prim;      /* D3DPT_TRIANGLESTRIP, _TRIANGLEFAN or _TRIANGLELIST */
    int nv, nt;                 /* vertices, triangles */
    VT2 v[AB_MAXV];
    WORD li[AB_MAXT * 3];       /* a TRIANGLELIST's triangles, as indices into v */
} ab_mesh;

/* a coordinate on the setup unit's 1/16 grid */
static float ab_snap(float f)
{
    return (float)(floor((double)f * 16.0 + 0.5) / 16.0);
}

/* no two vertices of the mesh at one y: a tie moves down 1/16 until it is alone */
static void ab_uniq_y(ab_mesh *m)
{
    int i, j, again;
    for (i = 1; i < m->nv; i++)
        do {
            again = 0;
            for (j = 0; j < i; j++)
                if (m->v[j].y == m->v[i].y) {
                    m->v[i].y += 1.0f / 16.0f;
                    again = 1;
                }
        } while (again);
}

/* the steep per-vertex colours: R 37j, G 255 - 23j, B 61j, each mod 256 */
static DWORD ab_colour(int j)
{
    return 0xff000000u | (DWORD)(37 * j & 255) << 16 | (DWORD)((255 - 23 * j) & 255) << 8 |
           (DWORD)(61 * j & 255);
}

static void ab_vtx(VT2 *v, float x, float y, float z, DWORD c)
{
    v->x = ab_snap(x);
    v->y = ab_snap(y);
    v->z = z;
    v->rhw = 1.0f;
    v->c = c;
    v->u0 = v->v0 = v->u1 = v->v1 = 0.0f;
}

/* a band strip: `cols` columns dx apart from x0, vertex 2k on the top row
 * (about `top`), 2k+1 on the bottom (about `bot`) - the rows lean 3/16 a
 * column, so no two vertices share a y - and Z 0.1 -> 0.9 along it */
static void ab_strip(ab_mesh *m, float x0, float top, float bot, int cols, float dx)
{
    int j, k;
    m->prim = D3DPT_TRIANGLESTRIP;
    m->nv = 2 * cols;
    m->nt = m->nv - 2;
    for (j = 0; j < m->nv; j++) {
        k = j / 2;
        ab_vtx(&m->v[j], x0 + dx * (float)k,
               (j & 1) ? bot - 0.1875f * (float)k : top + 0.1875f * (float)k,
               0.1f + 0.8f * (float)j / (float)(m->nv - 1), ab_colour(j));
    }
    ab_uniq_y(m);
}

/* a fan: the pivot (cx, cy), then nrim rim vertices on radius r from a0 to a1 degrees */
static void ab_fan(ab_mesh *m, float cx, float cy, float r, int nrim, float a0, float a1)
{
    int j;
    m->prim = D3DPT_TRIANGLEFAN;
    m->nv = nrim + 1;
    m->nt = nrim - 1;
    ab_vtx(&m->v[0], cx, cy, 0.5f, ab_colour(0));
    for (j = 0; j < nrim; j++) {
        double a = ((double)a0 + (double)(a1 - a0) * j / (nrim - 1)) * 3.14159265358979 / 180.0;
        ab_vtx(&m->v[j + 1], cx + r * (float)cos(a), cy + r * (float)sin(a), 0.5f,
               ab_colour(j + 1));
    }
    ab_uniq_y(m);
}

/* a w x h grid of quads (cell cw x ch from x0, y0) as a 2*w*h-triangle
 * TRIANGLELIST: the first row in strip order - (TL, BL, TR), (TR, BL, BR) -
 * the others around each quad's corners - (BL, BR, TL), (TL, BR, TR) - all
 * one facing, but for triangle `odd` (if >= 0), listed with its first two
 * vertices swapped */
static void ab_grid(ab_mesh *m, float x0, float y0, int w, int h, float cw, float ch, int odd)
{
    int i, j, n = 0;
    m->prim = D3DPT_TRIANGLELIST;
    m->nv = (w + 1) * (h + 1);
    m->nt = 2 * w * h;
    for (j = 0; j <= h; j++)
        for (i = 0; i <= w; i++)
            ab_vtx(&m->v[j * (w + 1) + i], x0 + cw * (float)i, y0 + ch * (float)j,
                   0.5f, ab_colour(j * (w + 1) + i));
    for (j = 0; j < h; j++)
        for (i = 0; i < w; i++) {
            WORD tl = (WORD)(j * (w + 1) + i), tr = (WORD)(tl + 1), bl = (WORD)(tl + w + 1),
                 br = (WORD)(bl + 1);
            WORD t[6];
            if (j == 0) {
                t[0] = tl; t[1] = bl; t[2] = tr; t[3] = tr; t[4] = bl; t[5] = br;
            } else {
                t[0] = bl; t[1] = br; t[2] = tl; t[3] = tl; t[4] = br; t[5] = tr;
            }
            memcpy(&m->li[n], t, sizeof t);
            n += 6;
        }
    if (odd >= 0 && odd < m->nt) {
        WORD s = m->li[3 * odd];
        m->li[3 * odd] = m->li[3 * odd + 1];
        m->li[3 * odd + 1] = s;
    }
    ab_uniq_y(m);
}

/* triangle t in Direct3D's order, as indices into m->v: a strip's odd
 * triangle as (t+1, t, t+2) - the walker's own swap, D3D's winding - a
 * fan's as (0, t+1, t+2), a list's as listed */
static void ab_tri(const ab_mesh *m, int t, int k[3])
{
    if (m->prim == D3DPT_TRIANGLESTRIP) {
        k[0] = t + (t & 1);
        k[1] = t + !(t & 1);
        k[2] = t + 2;
    } else if (m->prim == D3DPT_TRIANGLEFAN) {
        k[0] = 0;
        k[1] = t + 1;
        k[2] = t + 2;
    } else {
        k[0] = m->li[3 * t];
        k[1] = m->li[3 * t + 1];
        k[2] = m->li[3 * t + 2];
    }
}

/* twice the signed area of (a, b, c) in that order: above 0 is clockwise on
 * the screen (y down) - G49 section 3.5 */
static double ab_area(const VT2 *a, const VT2 *b, const VT2 *c)
{
    return ((double)b->x - a->x) * ((double)c->y - a->y) -
           ((double)c->x - a->x) * ((double)b->y - a->y);
}

/* Direct3D's cull: D3DCULL_CW drops the clockwise, D3DCULL_CCW the counterclockwise */
static int ab_culled(DWORD cull, double area)
{
    return (cull == D3DCULL_CW && area > 0) || (cull == D3DCULL_CCW && area < 0);
}

/* the barycentric weights of pixel (x, y) in triangle (a, b, c) - D3D
 * samples a pixel at its integer coordinate (the HAL's +0.5 puts the chip's
 * sample there) */
static void ab_bary(const VT2 *a, const VT2 *b, const VT2 *c, int x, int y, double l[3])
{
    double den = ab_area(a, b, c);
    l[1] = (((double)x - a->x) * ((double)c->y - a->y) -
            ((double)c->x - a->x) * ((double)y - a->y)) / den;
    l[2] = (((double)b->x - a->x) * ((double)y - a->y) -
            ((double)x - a->x) * ((double)b->y - a->y)) / den;
    l[0] = 1.0 - l[1] - l[2];
}

/* the plane of the three vertex colours at pixel (x, y), as 0x00RRGGBB */
static DWORD ab_plane(const VT2 *a, const VT2 *b, const VT2 *c, int x, int y)
{
    double l[3], ch;
    DWORD out = 0;
    int s;
    ab_bary(a, b, c, x, y, l);
    for (s = 0; s < 24; s += 8) {
        ch = l[0] * (double)(a->c >> s & 255) + l[1] * (double)(b->c >> s & 255) +
             l[2] * (double)(c->c >> s & 255);
        out |= (DWORD)(ch < 0 ? 0 : ch > 255 ? 255 : (int)(ch + 0.5)) << s;
    }
    return out;
}

/* the pixel nearest triangle t's centroid */
static void ab_centroid_px(const ab_mesh *m, int t, int *x, int *y)
{
    int k[3];
    ab_tri(m, t, k);
    *x = (int)floor(((double)m->v[k[0]].x + m->v[k[1]].x + m->v[k[2]].x) / 3.0 + 0.5);
    *y = (int)floor(((double)m->v[k[0]].y + m->v[k[1]].y + m->v[k[2]].y) / 3.0 + 0.5);
}

/* a fixed shuffle of 0..n-1 (Fisher-Yates over an LCG): the indexed copies' vertex order */
static void ab_perm(WORD *p, int n)
{
    unsigned s = 0x2545f491u;
    int i, j;
    WORD t;
    for (i = 0; i < n; i++)
        p[i] = (WORD)i;
    for (i = n - 1; i > 0; i--) {
        s = s * 1664525u + 1013904223u;
        j = (int)((s >> 8) % (unsigned)(i + 1));
        t = p[i];
        p[i] = p[j];
        p[j] = t;
    }
}

/* a read-back pixel's channels in the back buffer's own bits (expand() widened them) */
static void ab_native(DWORD c, int ch[3])
{
    if (g_fmt == D3DFMT_R5G6B5) {
        ch[0] = (int)(c >> 19 & 31);
        ch[1] = (int)(c >> 10 & 63);
        ch[2] = (int)(c >> 3 & 31);
    } else if (g_fmt == D3DFMT_X1R5G5B5 || g_fmt == D3DFMT_A1R5G5B5) {
        ch[0] = (int)(c >> 19 & 31);
        ch[1] = (int)(c >> 11 & 31);
        ch[2] = (int)(c >> 3 & 31);
    } else {
        ch[0] = (int)(c >> 16 & 255);
        ch[1] = (int)(c >> 8 & 255);
        ch[2] = (int)(c & 255);
    }
}

/* the largest channel difference of two read-back pixels, in native LSBs */
static int ab_lsb(DWORD a, DWORD b)
{
    int p[3], q[3], i, d, m = 0;
    ab_native(a, p);
    ab_native(b, q);
    for (i = 0; i < 3; i++) {
        d = abs(p[i] - q[i]);
        if (d > m)
            m = d;
    }
    return m;
}

typedef struct {
    int covered;                /* copy A's pixels that are not the clear colour */
    int cov_mis;                /* drawn in one copy only */
    int over;                   /* both drawn, more than 1 LSB apart on a channel */
    int one_lsb;                /* both drawn, 1 LSB apart */
    int fx, fy;                 /* the first failing pixel (copy A's), -1 if none */
} ab_res;

/* copy A (x below AB_DX) against copy B (x + AB_DX), every row read back */
static void ab_count(ab_res *r)
{
    int x, y, ca, cb, d;
    DWORD a, b;
    memset(r, 0, sizeof *r);
    r->fx = r->fy = -1;
    for (y = 0; y < g_rh; y++)
        for (x = 0; x < AB_DX && x + AB_DX < g_rw; x++) {
            a = px(x, y);
            b = px(x + AB_DX, y);
            ca = ab_lsb(a, AB_CLEAR) != 0;
            cb = ab_lsb(b, AB_CLEAR) != 0;
            r->covered += ca;
            d = ca != cb ? -1 : ca ? ab_lsb(a, b) : 0;
            if (d < 0)
                r->cov_mis++;
            else if (d > 1)
                r->over++;
            else if (d == 1)
                r->one_lsb++;
            if ((d < 0 || d > 1) && r->fx < 0) {
                r->fx = x;
                r->fy = y;
            }
        }
}

/* the A/B pass: something drawn, nothing in one copy only, nothing over 1
 * LSB, and 1-LSB pixels at most 1 % of the covered */
static int ab_pass(const ab_res *r)
{
    return r->covered > 0 && !r->cov_mis && !r->over && r->one_lsb * 100 <= r->covered;
}

/* the strip's texture coordinates and rhw: stage 0 u 0 -> umax along it, v 0
 * on the top row and 0.9 on the bottom; stage 1 (u1, v1) = (0.9 v, u / 2) -
 * the other way round, so a stage given the other's coordinates shows; rhw
 * r0 -> r1 along it */
static void ab_strip_uv(ab_mesh *m, float umax, float r0, float r1)
{
    int j, cols = m->nv / 2;
    for (j = 0; j < m->nv; j++) {
        float f = (float)(j / 2) / (float)(cols - 1);
        m->v[j].u0 = umax * f;
        m->v[j].v0 = (j & 1) ? 0.9f : 0.0f;
        m->v[j].u1 = 0.9f * m->v[j].v0;
        m->v[j].v1 = 0.5f * m->v[j].u0;
        m->v[j].rhw = r0 + (r1 - r0) * f;
    }
}

/* the meshes, by test name: 1 and the mesh, or 0 for a name that has none.
 * *stages: texture stages; *indexed: copy A through DrawIndexedPrimitiveUP */
static int ab_mesh_of(const char *t, ab_mesh *m, int *stages, int *indexed)
{
    int strip = !strcmp(t, "strip_ab") || !strcmp(t, "strip_ab_tex") ||
                !strcmp(t, "strip_ab_tex2") || !strcmp(t, "istrip_ab") ||
                !strcmp(t, "strip_bigst");
    int fan = !strcmp(t, "fan_ab") || !strcmp(t, "ifan_ab");
    memset(m, 0, sizeof *m);
    *stages = !strcmp(t, "strip_ab_tex") ? 1 : (!strcmp(t, "strip_ab_tex2") ||
                                               !strcmp(t, "strip_bigst")) ? 2 : 0;
    *indexed = t[0] == 'i';
    if (strip) {
        ab_strip(m, 8.0f, 16.0f, 112.0f, 13, 8.5f);
        if (!strcmp(t, "strip_bigst"))
            ab_strip_uv(m, 15.0f, 0.25f, 1.0f);
        else if (*stages)
            ab_strip_uv(m, 2.0f, 1.0f, 0.4f);
        return 1;
    }
    if (fan) {
        ab_fan(m, 64.0f, 72.0f, 44.0f, 17, 0.0f, 300.0f);
        return 1;
    }
    return 0;
}

/* the cull_prims meshes: [0] a CCW strip, [1] the mirrored (CW) strip, [2] a
 * CW fan, [3] a CCW fan, [4] the 12-triangle list, triangle 9 the other way
 * round - each one colour, so a centroid shows it or the clear */
#define CULL_MESHES 5
static void cull_meshes(ab_mesh m[CULL_MESHES])
{
    static const DWORD col[CULL_MESHES] = { 0xffe02020, 0xff20e020, 0xff2020e0, 0xffe0e020,
                                            0xff20e0e0 };
    int i, j;
    memset(m, 0, CULL_MESHES * sizeof m[0]);
    ab_strip(&m[0], 8.0f, 14.0f, 70.0f, 4, 14.0f);
    ab_strip(&m[1], 106.0f, 14.0f, 70.0f, 4, -14.0f);
    ab_fan(&m[2], 34.0f, 122.0f, 28.0f, 9, 0.0f, 240.0f);
    ab_fan(&m[3], 96.0f, 122.0f, 28.0f, 9, 240.0f, 0.0f);
    ab_grid(&m[4], 10.0f, 176.0f, 3, 2, 30.0f, 32.0f, 9);
    for (i = 0; i < CULL_MESHES; i++)
        for (j = 0; j < m[i].nv; j++)
            m[i].v[j].c = col[i];
}

/* the prim_mix meshes, drawn in this order: a fan, a 1-triangle list, a
 * strip, a fan, an indexed list */
#define MIX_MESHES 5
static void mix_meshes(ab_mesh m[MIX_MESHES])
{
    memset(m, 0, MIX_MESHES * sizeof m[0]);
    ab_fan(&m[0], 30.0f, 34.0f, 22.0f, 7, 0.0f, 270.0f);
    m[1].prim = D3DPT_TRIANGLELIST;
    m[1].nv = 3;
    m[1].nt = 1;
    ab_vtx(&m[1].v[0], 66.0f, 12.0f, 0.5f, ab_colour(3));
    ab_vtx(&m[1].v[1], 118.0f, 24.0f, 0.5f, ab_colour(8));
    ab_vtx(&m[1].v[2], 78.0f, 56.0f, 0.5f, ab_colour(13));
    m[1].li[0] = 0;
    m[1].li[1] = 1;
    m[1].li[2] = 2;
    ab_uniq_y(&m[1]);
    ab_strip(&m[2], 8.0f, 72.0f, 118.0f, 7, 17.0f);
    ab_fan(&m[3], 36.0f, 170.0f, 26.0f, 9, 0.0f, 300.0f);
    ab_grid(&m[4], 72.0f, 140.0f, 2, 2, 24.0f, 30.0f, -1);
}

/* ilist_ab (G49 part B, Diag\D3DFastSetup bit 3): a 6x4 quad grid, cells
 * 19 x 36 from (8, 20), as one 49-triangle TRIANGLELIST, every triangle
 * counterclockwise, one row of quads a pattern (T: a row's top vertices, B:
 * its bottom ones):
 *   row 0  strip order - (T i, B i, T i+1), (T i+1, B i, B i+1): Direct3D's
 *          own expansion of a strip, the autostrip's best case - and after
 *          its sixth triangle a degenerate one, that triangle's first index
 *          twice (it draws nothing; the strip starts again after it);
 *   row 1  each quad from its other diagonal - (B i, B i+1, T i),
 *          (T i, B i+1, T i+1) - triangle q rotated by q mod 3, and the
 *          row's second half first: one jump to a triangle sharing no edge;
 *   row 2  three fans of 4, pivot first, around B 5, B 3 and B 1, each
 *          ending on the edge the next one starts from: the fan steps, and
 *          the switches between a fan and a strip step;
 *   row 3  row 0's 12 triangles in ab_perm's order, the one in slot s
 *          rotated by s mod 3: mostly jumps.
 * ties 0 moves every tied vertex apart (ab_uniq_y); ties 1 keeps each grid
 * row on one y, as a terrain's, so every triangle has two vertices on one y */
#define ILIST_W 6               /* quads a row */
#define ILIST_H 4               /* rows of quads */
#define ILIST_DEGEN 6           /* the degenerate triangle's place in the list */
#define ILIST_TRIS (2 * ILIST_W * ILIST_H + 1)
static const int ilist_cen[4] = { 2, 15, 30, 44 };  /* frame 1's centroids: one a row */

/* triangle (k0, k1, k2), rotated by r: the same winding */
static void ilist_put(ab_mesh *m, int *n, int k0, int k1, int k2, int r)
{
    int k[3];
    k[0] = k0;
    k[1] = k1;
    k[2] = k2;
    m->li[3 * *n] = (WORD)k[r % 3];
    m->li[3 * *n + 1] = (WORD)k[(r + 1) % 3];
    m->li[3 * *n + 2] = (WORD)k[(r + 2) % 3];
    (*n)++;
}

static void ilist_mesh(ab_mesh *m, int ties)
{
    WORD perm[2 * ILIST_W];
    int i, j, q, s, n = 0, w = ILIST_W + 1, t0, b0;
    memset(m, 0, sizeof *m);
    m->prim = D3DPT_TRIANGLELIST;
    m->nv = w * (ILIST_H + 1);
    m->nt = ILIST_TRIS;
    for (j = 0; j <= ILIST_H; j++)
        for (i = 0; i < w; i++)
            ab_vtx(&m->v[j * w + i], 8.0f + 19.0f * (float)i, 20.0f + 36.0f * (float)j, 0.5f,
                   ab_colour(j * w + i));
    for (q = 0; q < 2 * ILIST_W; q++) {            /* row 0: strip order */
        i = q / 2;
        if (q & 1)
            ilist_put(m, &n, i + 1, w + i, w + i + 1, 0);
        else
            ilist_put(m, &n, i, w + i, i + 1, 0);
        if (n == ILIST_DEGEN)
            ilist_put(m, &n, m->li[3 * n - 3], m->li[3 * n - 3], m->li[3 * n - 2], 0);
    }
    t0 = w;                                         /* row 1: rotated, second half first */
    b0 = 2 * w;
    for (s = 0; s < 2 * ILIST_W; s++) {
        q = (s + ILIST_W) % (2 * ILIST_W);
        i = q / 2;
        if (q & 1)
            ilist_put(m, &n, t0 + i, b0 + i + 1, t0 + i + 1, q % 3);
        else
            ilist_put(m, &n, b0 + i, b0 + i + 1, t0 + i, q % 3);
    }
    t0 = 2 * w;                                     /* row 2: fans around B 5, B 3, B 1 */
    b0 = 3 * w;
    for (i = ILIST_W - 1; i > 0; i -= 2) {
        ilist_put(m, &n, b0 + i, b0 + i + 1, t0 + i + 1, 0);
        ilist_put(m, &n, b0 + i, t0 + i + 1, t0 + i, 0);
        ilist_put(m, &n, b0 + i, t0 + i, t0 + i - 1, 0);
        ilist_put(m, &n, b0 + i, t0 + i - 1, b0 + i - 1, 0);
    }
    t0 = 3 * w;                                     /* row 3: row 0's order, shuffled */
    b0 = 4 * w;
    ab_perm(perm, 2 * ILIST_W);
    for (s = 0; s < 2 * ILIST_W; s++) {
        q = perm[s];
        i = q / 2;
        if (q & 1)
            ilist_put(m, &n, t0 + i + 1, b0 + i, b0 + i + 1, s % 3);
        else
            ilist_put(m, &n, t0 + i, b0 + i, t0 + i + 1, s % 3);
    }
    if (!ties)
        ab_uniq_y(m);
}

/* CRC-32 (IEEE, reflected; zlib's) of one copy's half of the window read
 * back - columns x0 .. x0 + AB_DX - 1, every row - each pixel as its
 * 0x00RRGGBB, low byte first */
static DWORD ab_crc(int x0)
{
    DWORD crc = 0xffffffffu, v;
    int x, y, i, b;
    for (y = 0; y < g_rh; y++)
        for (x = x0; x < x0 + AB_DX; x++) {
            v = px(x, y);
            for (i = 0; i < 4; i++) {
                crc ^= (v >> (8 * i)) & 0xff;
                for (b = 0; b < 8; b++)
                    crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1)));
            }
        }
    return ~crc;
}

/* clipfan: the triangle, its samples inside (6) and outside (2) */
static const float clip_tri[3][2] = { { -60.0f, 40.0f }, { 100.0f, 60.0f }, { -20.0f, 200.0f } };
static const DWORD clip_col[3] = { 0xffff0000, 0xff00ff00, 0xff0000ff };
static const int clip_in[6][2] = { { 44, 84 }, { 72, 72 }, { 16, 96 }, { 20, 112 }, { 12, 142 },
                                   { 28, 82 } };
static const int clip_out[2][2] = { { 100, 30 }, { 90, 150 } };

static void clip_verts(VT2 v[3])
{
    int i;
    for (i = 0; i < 3; i++)
        ab_vtx(&v[i], clip_tri[i][0], clip_tri[i][1], 0.5f, clip_col[i]);
}

/* ---- the Direct3D side of the A/B tests ---- */
static int ab_stride(int stages)
{
    return stages == 0 ? (int)sizeof(VC) : stages == 1 ? (int)sizeof(VT) : (int)sizeof(VT2);
}

static DWORD ab_fvf(int stages)
{
    return stages == 0 ? FVF_C : stages == 1 ? FVF_T : FVF_T2;
}

/* one vertex, dx to the right, in the layout of `stages` texture stages: VC, VT or VT2 */
static void ab_put(unsigned char *o, const VT2 *v, int stages, float dx)
{
    VT2 w = *v;
    w.x += dx;
    if (stages == 0) {
        VC c;
        c.x = w.x; c.y = w.y; c.z = w.z; c.rhw = w.rhw; c.c = w.c;
        memcpy(o, &c, sizeof c);
    } else if (stages == 1) {
        VT t;
        t.x = w.x; t.y = w.y; t.z = w.z; t.rhw = w.rhw; t.c = w.c; t.u = w.u0; t.v = w.v0;
        memcpy(o, &t, sizeof t);
    } else {
        memcpy(o, &w, sizeof w);
    }
}

/* copy B (dx AB_DX) - or a list's copy A (dx 0): the triangles as a
 * non-indexed TRIANGLELIST in Direct3D's order */
static void ab_draw_list(const ab_mesh *m, int stages, float dx)
{
    static unsigned char buf[AB_MAXT * 3 * sizeof(VT2)];
    int t, q, k[3], n = 0, stride = ab_stride(stages);
    for (t = 0; t < m->nt; t++) {
        ab_tri(m, t, k);
        for (q = 0; q < 3; q++)
            ab_put(buf + stride * n++, &m->v[k[q]], stages, dx);
    }
    IDirect3DDevice8_SetVertexShader(g_dev, ab_fvf(stages));
    IDirect3DDevice8_DrawPrimitiveUP(g_dev, D3DPT_TRIANGLELIST, m->nt, buf, stride);
}

/* copy A: the mesh through its own primitive; indexed, the vertex array in
 * ab_perm's order and the WORD indices following it */
static void ab_draw_a(const ab_mesh *m, int stages, int indexed)
{
    static unsigned char buf[AB_MAXV * sizeof(VT2)];
    WORD perm[AB_MAXV], idx[AB_MAXT * 3];
    int i, ni, stride = ab_stride(stages);
    if (m->prim == D3DPT_TRIANGLELIST && !indexed) {
        ab_draw_list(m, stages, 0.0f);
        return;
    }
    IDirect3DDevice8_SetVertexShader(g_dev, ab_fvf(stages));
    if (!indexed) {
        for (i = 0; i < m->nv; i++)
            ab_put(buf + stride * i, &m->v[i], stages, 0.0f);
        IDirect3DDevice8_DrawPrimitiveUP(g_dev, m->prim, m->nt, buf, stride);
        return;
    }
    ab_perm(perm, m->nv);
    for (i = 0; i < m->nv; i++)
        ab_put(buf + stride * perm[i], &m->v[i], stages, 0.0f);
    ni = m->prim == D3DPT_TRIANGLELIST ? 3 * m->nt : m->nv;
    for (i = 0; i < ni; i++)
        idx[i] = perm[m->prim == D3DPT_TRIANGLELIST ? m->li[i] : i];
    IDirect3DDevice8_DrawIndexedPrimitiveUP(g_dev, m->prim, 0, m->nv, m->nt, idx, D3DFMT_INDEX16,
                                            buf, stride);
}

/* frame_end, and whether this frame was read back: readback() sets g_rw
 * and g_rh only when it succeeds, so they are zeroed first - a failed read
 * must not leave the last test's frame (a passing one) to be judged */
static int ab_frame_end(void)
{
    g_rw = g_rh = 0;
    frame_end();
    return g_rw > 0 && g_rh > 0;
}

/* the A/B verdict of the frame just read back: one RESULT entry */
static int ab_check(const char *t, const char *what)
{
    ab_res r;
    int whole = g_rw >= 2 * AB_DX && g_rh >= BB, ok;
    ab_count(&r);
    ok = whole && ab_pass(&r);
    say("  %s %s: A/B %d covered, %d drawn in one copy only, %d over 1 LSB, %d at 1 LSB%s -> %s",
        t, what, r.covered, r.cov_mis, r.over, r.one_lsb, whole ? "" : " - NOT read back whole",
        ok ? "ok" : "FAIL");
    if (r.fx >= 0)
        say("    first: (%d,%d) A %06lx B %06lx", r.fx, r.fy, px(r.fx, r.fy),
            px(r.fx + AB_DX, r.fy));
    js("%s{\"test\":\"%s\",\"at\":\"%s\",\"covered\":%d,\"coverage_mismatch\":%d,"
       "\"over_1lsb\":%d,\"one_lsb\":%d,\"first\":\"%d,%d\",\"whole\":%d,\"ok\":%d}", sep(), t,
       what, r.covered, r.cov_mis, r.over, r.one_lsb, r.fx, r.fy, whole, ok);
    if (ok) g_pass++; else g_fail++;
    return ok;
}

/* the plane colour at triangle `tri`'s centroid pixel (copy A), tol 24 */
static void ab_centroid(const char *t, const ab_mesh *m, int tri)
{
    int k[3], x, y;
    char what[32];
    ab_tri(m, tri, k);
    ab_centroid_px(m, tri, &x, &y);
    _snprintf(what, sizeof what, "tri %d centroid", tri);
    what[sizeof what - 1] = 0;
    expect(t, what, x, y, ab_plane(&m->v[k[0]], &m->v[k[1]], &m->v[k[2]], x, y), 24);
}

/* the occluder of a strip test, dx to the right: two triangles at Z 0.5 */
static void ab_occluder(float dx)
{
    VC q[6];
    static const float c[6][2] = { { AB_OCC_X0, AB_OCC_Y0 }, { AB_OCC_X1, AB_OCC_Y0 },
                                   { AB_OCC_X0, AB_OCC_Y1 }, { AB_OCC_X1, AB_OCC_Y0 },
                                   { AB_OCC_X1, AB_OCC_Y1 }, { AB_OCC_X0, AB_OCC_Y1 } };
    int i;
    for (i = 0; i < 6; i++) {
        q[i].x = c[i][0] + dx; q[i].y = c[i][1]; q[i].z = 0.5f; q[i].rhw = 1.0f;
        q[i].c = 0xff404040;
    }
    IDirect3DDevice8_SetVertexShader(g_dev, FVF_C);
    IDirect3DDevice8_DrawPrimitiveUP(g_dev, D3DPT_TRIANGLELIST, 2, q, sizeof q[0]);
}

/* stage 0 (and stage 1 with two): white/grey checkers MODULATE, point
 * sampled, WRAP; 0 when a texture was not made */
static int ab_textures(int stages, IDirect3DTexture8 **a, IDirect3DTexture8 **b)
{
    int k;
    *a = *b = NULL;
    if (!stages)
        return 1;
    if (!(*a = checker(64, 0xffffffff, 0xff808080)) ||
        (stages == 2 && !(*b = checker_n(32, 2, 0xffffffff, 0xffc0c0c0)))) {
        if (*a)
            IDirect3DTexture8_Release(*a);
        *a = NULL;
        return 0;
    }
    IDirect3DDevice8_SetTexture(g_dev, 0, (IDirect3DBaseTexture8 *)*a);
    IDirect3DDevice8_SetTexture(g_dev, 1, (IDirect3DBaseTexture8 *)*b);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLOROP, D3DTOP_MODULATE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG1, D3DTA_TEXTURE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG2, D3DTA_DIFFUSE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_ALPHAOP, D3DTOP_SELECTARG1);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_ALPHAARG1, D3DTA_DIFFUSE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_TEXCOORDINDEX, 0);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLOROP,
                                          stages == 2 ? D3DTOP_MODULATE : D3DTOP_DISABLE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLORARG1, D3DTA_TEXTURE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLORARG2, D3DTA_CURRENT);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_ALPHAOP,
                                          stages == 2 ? D3DTOP_SELECTARG2 : D3DTOP_DISABLE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_ALPHAARG2, D3DTA_CURRENT);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_TEXCOORDINDEX, 1);
    for (k = 0; k < 2; k++) {
        IDirect3DDevice8_SetTextureStageState(g_dev, k, D3DTSS_MINFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, k, D3DTSS_MAGFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, k, D3DTSS_MIPFILTER, D3DTEXF_NONE);
        IDirect3DDevice8_SetTextureStageState(g_dev, k, D3DTSS_ADDRESSU, D3DTADDRESS_WRAP);
        IDirect3DDevice8_SetTextureStageState(g_dev, k, D3DTSS_ADDRESSV, D3DTADDRESS_WRAP);
    }
    return 1;
}

static void ab_textures_off(IDirect3DTexture8 *a, IDirect3DTexture8 *b)
{
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLOROP, D3DTOP_DISABLE);
    IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_ALPHAOP, D3DTOP_DISABLE);
    IDirect3DDevice8_SetTexture(g_dev, 0, NULL);
    IDirect3DDevice8_SetTexture(g_dev, 1, NULL);
    if (a)
        IDirect3DTexture8_Release(a);
    if (b)
        IDirect3DTexture8_Release(b);
    untextured();
}

/* strip_ab, strip_ab_tex, strip_ab_tex2, fan_ab, istrip_ab, ifan_ab, strip_bigst */
static void test_ab(const char *t)
{
    static const int strip_tris[4] = { 0, 1, 11, 23 }, fan_tris[4] = { 0, 5, 10, 15 };
    ab_mesh m;
    IDirect3DTexture8 *a, *b;
    int stages, indexed, i, strip, z, read;
    if (!ab_mesh_of(t, &m, &stages, &indexed)) {
        say("  unknown test %s", t);
        return;
    }
    strip = m.prim == D3DPT_TRIANGLESTRIP;
    z = strip && !g_noz;            /* the occluder needs the depth buffer */
    if (strip && g_noz)
        say("  %s: no depth buffer (--noz) - drawn without its occluder", t);
    if (!frame_begin(AB_CLEAR))
        return;
    untextured();
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_CULLMODE, D3DCULL_NONE);
    if (z) {
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZENABLE, D3DZB_TRUE);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZWRITEENABLE, TRUE);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZFUNC, D3DCMP_LESSEQUAL);
        ab_occluder(0.0f);
        ab_occluder((float)AB_DX);
    }
    if (!ab_textures(stages, &a, &b)) {
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZENABLE, D3DZB_FALSE);
        IDirect3DDevice8_EndScene(g_dev);
        js("%s{\"test\":\"%s\",\"error\":\"texture\",\"ok\":0}", sep(), t);
        g_fail++;
        return;
    }
    ab_draw_a(&m, stages, indexed);
    ab_draw_list(&m, stages, (float)AB_DX);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZENABLE, D3DZB_FALSE);
    read = ab_frame_end();
    ab_textures_off(a, b);
    ab_check(t, strip ? "strip against its list" : "fan against its list");
    if (read && !stages && !indexed)
        for (i = 0; i < 4; i++)
            ab_centroid(t, &m, strip ? strip_tris[i] : fan_tris[i]);
}

/* cull_prims: three frames - CULLMODE NONE, CW, CCW */
static void test_cull_prims(const char *t)
{
    static const DWORD mode[3] = { D3DCULL_NONE, D3DCULL_CW, D3DCULL_CCW };
    static const char *const name[3] = { "cull none", "cull cw", "cull ccw" };
    ab_mesh m[CULL_MESHES];
    int f, i, tri, side, sh, k[3], x, y, checked, wrong, kept, gone, bad, whole, ok;
    DWORD want, got;
    cull_meshes(m);
    for (f = 0; f < 3 && !g_focus_lost; f++) {
        if (!frame_begin(AB_CLEAR))
            return;
        untextured();
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_CULLMODE, mode[f]);
        for (i = 0; i < CULL_MESHES; i++) {
            ab_draw_a(&m[i], 0, m[i].prim == D3DPT_TRIANGLELIST);
            ab_draw_list(&m[i], 0, (float)AB_DX);
        }
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_CULLMODE, D3DCULL_NONE);
        ab_frame_end();
        ab_check(t, name[f]);
        /* every centroid of both copies: its colour where D3D keeps the
         * triangle (tol 24), the clear where it culls it (tol 8) */
        whole = g_rw >= 2 * AB_DX && g_rh >= BB;
        checked = wrong = kept = 0;
        for (i = 0; i < CULL_MESHES && whole; i++)
            for (tri = 0; tri < m[i].nt; tri++) {
                ab_tri(&m[i], tri, k);
                ab_centroid_px(&m[i], tri, &x, &y);
                gone = ab_culled(mode[f], ab_area(&m[i].v[k[0]], &m[i].v[k[1]], &m[i].v[k[2]]));
                kept += !gone;
                want = gone ? AB_CLEAR : m[i].v[0].c & 0xffffff;
                for (side = 0; side < 2; side++) {
                    got = px(x + side * AB_DX, y);
                    bad = 0;
                    for (sh = 0; sh < 24; sh += 8)
                        if (abs((int)(got >> sh & 255) - (int)(want >> sh & 255)) > (gone ? 8 : 24))
                            bad = 1;
                    checked++;
                    if (bad && wrong++ < 8)
                        say("  %s %s: mesh %d tri %d copy %c (%d,%d) got %06lx want %06lx", t,
                            name[f], i, tri, side ? 'B' : 'A', x + side * AB_DX, y, got, want);
                }
            }
        ok = whole && checked > 0 && !wrong;
        say("  %s %s: %d centroids, %d of the triangles kept, %d wrong%s -> %s", t, name[f],
            checked, kept, wrong, whole ? "" : " - NOT read back whole", ok ? "ok" : "FAIL");
        js("%s{\"test\":\"%s\",\"at\":\"%s: every centroid\",\"checked\":%d,\"kept\":%d,"
           "\"wrong\":%d,\"ok\":%d}", sep(), t, name[f], checked, kept, wrong, ok);
        if (ok) g_pass++; else g_fail++;
    }
}

/* clipfan: one draw, no A/B - valid whichever path the runtime takes */
static void test_clipfan(const char *t)
{
    VT2 v[3];
    unsigned char buf[3 * sizeof(VC)];
    char what[32];
    int i;
    clip_verts(v);
    for (i = 0; i < 3; i++)
        ab_put(buf + i * sizeof(VC), &v[i], 0, 0.0f);
    if (!frame_begin(AB_CLEAR))
        return;
    untextured();
    IDirect3DDevice8_SetVertexShader(g_dev, FVF_C);
    IDirect3DDevice8_DrawPrimitiveUP(g_dev, D3DPT_TRIANGLELIST, 1, buf, sizeof(VC));
    if (!ab_frame_end()) {
        say("  %s: the frame was not read back -> FAIL", t);
        js("%s{\"test\":\"%s\",\"error\":\"readback\",\"ok\":0}", sep(), t);
        g_fail++;
        return;
    }
    for (i = 0; i < 6; i++) {
        _snprintf(what, sizeof what, "inside %d", i);
        what[sizeof what - 1] = 0;
        expect(t, what, clip_in[i][0], clip_in[i][1],
               ab_plane(&v[0], &v[1], &v[2], clip_in[i][0], clip_in[i][1]), 24);
    }
    for (i = 0; i < 2; i++) {
        _snprintf(what, sizeof what, "outside %d", i);
        what[sizeof what - 1] = 0;
        expect(t, what, clip_out[i][0], clip_out[i][1], AB_CLEAR, 8);
    }
}

/* prim_mix: panel A in the primitives' order, panel B all lists */
static void test_prim_mix(const char *t)
{
    ab_mesh m[MIX_MESHES];
    int i;
    mix_meshes(m);
    if (!frame_begin(AB_CLEAR))
        return;
    untextured();
    for (i = 0; i < MIX_MESHES; i++)
        ab_draw_a(&m[i], 0, i == 4);
    for (i = 0; i < MIX_MESHES; i++)
        ab_draw_list(&m[i], 0, (float)AB_DX);
    ab_frame_end();
    ab_check(t, "fan, list, strip, fan, indexed list against lists");
}

/* the y-tie verdict of the frame just read back: the two copies' CRC32s
 * EQUAL, not merely within ab_pass's rounding. Boot A's are equal (both
 * copies take one path, 128 px apart on the 1/16 grid); with D3DFastSetup
 * bit 3 a continued triangle's two tied vertices may reach the setup unit's
 * y sort in another order than the START that drew it there */
static int ab_exact(const char *t, const char *what)
{
    ab_res r;
    DWORD ca, cb;
    int whole = g_rw >= 2 * AB_DX && g_rh >= BB, ok;
    ab_count(&r);
    ca = ab_crc(0);
    cb = ab_crc(AB_DX);
    ok = whole && r.covered > 0 && ca == cb;
    say("  %s %s: CRC32 copy A %08lx, copy B %08lx, %d covered%s -> %s", t, what, ca, cb,
        r.covered, whole ? "" : " - NOT read back whole", ok ? "exact" : "FAIL");
    js("%s{\"test\":\"%s\",\"at\":\"%s: exact\",\"crc_a\":\"%08lx\",\"crc_b\":\"%08lx\","
       "\"covered\":%d,\"whole\":%d,\"ok\":%d}", sep(), t, what, ca, cb, r.covered, whole, ok);
    if (ok) g_pass++; else g_fail++;
    return ok;
}

/* ilist_ab (G49 part B): three frames - the pattern list at CULLMODE NONE
 * (A/B, and a centroid a row), at CW (every triangle counterclockwise, so
 * D3D keeps them all: culling on, a continuation the chip winds the other
 * way culls a kept triangle), and on the y-tie grid (A/B, and exact) */
static void test_ilist_ab(const char *t)
{
    static const DWORD mode[3] = { D3DCULL_NONE, D3DCULL_CW, D3DCULL_NONE };
    static const char *const name[3] = { "list cull none", "list cull cw", "y-tie grid" };
    ab_mesh m;
    int f, i, read;
    for (f = 0; f < 3 && !g_focus_lost; f++) {
        ilist_mesh(&m, f == 2);
        if (!frame_begin(AB_CLEAR))
            return;
        untextured();
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_CULLMODE, mode[f]);
        ab_draw_a(&m, 0, 1);
        ab_draw_list(&m, 0, (float)AB_DX);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_CULLMODE, D3DCULL_NONE);
        read = ab_frame_end();
        ab_check(t, name[f]);
        if (f == 0 && read)
            for (i = 0; i < 4; i++)
                ab_centroid(t, &m, ilist_cen[i]);
        if (f == 2)
            ab_exact(t, name[f]);
    }
}

/* perf --prim list|strip|fan (design G49 section 6, the setup-bound mode):
 * PRIM_N primitives of PRIM_TRIS triangles a frame, about 1 px^2 each, one
 * Clear and one Present a frame. strip: bands of 151 columns 1 px apart and
 * 2 px tall (302 vertices); list: the same triangles as a non-indexed
 * TRIANGLELIST in D3D's order (900 vertices) - the proven path, what bit 2
 * is measured against; fan: a pivot and 301 rim vertices 1.2 degrees apart
 * on a 10 px circle. --tex 0: diffuse; 1 (the default): a 64x64 checker
 * MODULATE, point sampled; 2: a second stage MODULATE. |S/W| and |T/W| stay
 * under 256 (the guard never trips). The vertices are made before the clock
 * starts. */
#define PRIM_N 64
#define PRIM_TRIS 300
static int g_prim;              /* perf --prim: 1 list, 2 strip, 3 fan (0: off) */
static const char *const g_prim_name[4] = { "", "list", "strip", "fan" };

/* primitive k of the --prim scene in a w x h back buffer, into out (VT2):
 * the vertex count */
static int prim_scene(int prim, int k, int w, int h, VT2 *out)
{
    int i, n = 0, cols, rows, dy;
    if (prim == 3) {
        double a;
        float cx, cy;
        cols = (w - 16) / 24 > 0 ? (w - 16) / 24 : 1;
        cx = (float)(20 + (k % cols) * 24);
        cy = (float)(20 + (k / cols) * 24);
        memset(out, 0, (PRIM_TRIS + 2) * sizeof *out);
        out[0].x = cx; out[0].y = cy; out[0].u0 = out[0].u1 = 0.5f; out[0].v0 = out[0].v1 = 0.5f;
        for (i = 0; i <= PRIM_TRIS; i++) {
            a = 1.2 * i * 3.14159265358979 / 180.0;
            out[i + 1].x = cx + 10.0f * (float)cos(a);
            out[i + 1].y = cy + 10.0f * (float)sin(a);
            out[i + 1].u0 = out[i + 1].u1 = 0.5f + 0.4f * (float)cos(a);
            out[i + 1].v0 = out[i + 1].v1 = 0.5f + 0.4f * (float)sin(a);
        }
        n = PRIM_TRIS + 2;
    } else {
        VT2 s[PRIM_TRIS + 2];
        float x0, y0;
        cols = (w - 16) / 160 > 0 ? (w - 16) / 160 : 1;
        rows = (PRIM_N + cols - 1) / cols;
        dy = (h - 18) / rows > 3 ? (h - 18) / rows : 3;
        x0 = (float)(8 + (k % cols) * 160);
        y0 = (float)(8 + (k / cols) * dy);
        memset(s, 0, sizeof s);
        for (i = 0; i < PRIM_TRIS + 2; i++) {
            s[i].x = x0 + (float)(i / 2);
            s[i].y = y0 + ((i & 1) ? 2.0f : 0.0f);
            s[i].u0 = s[i].u1 = 0.5f * (float)(i / 2) / (float)(PRIM_TRIS / 2);
            s[i].v0 = s[i].v1 = (i & 1) ? 0.5f : 0.0f;
        }
        if (prim == 2) {
            memcpy(out, s, sizeof s);
            n = PRIM_TRIS + 2;
        } else {
            ab_mesh m;              /* only for ab_tri's strip order */
            int t, q, kk[3];
            memset(&m, 0, sizeof m);
            m.prim = D3DPT_TRIANGLESTRIP;
            for (t = 0; t < PRIM_TRIS; t++) {
                ab_tri(&m, t, kk);
                for (q = 0; q < 3; q++)
                    out[n++] = s[kk[q]];
            }
        }
    }
    for (i = 0; i < n; i++) {
        out[i].z = 0.5f;
        out[i].rhw = 1.0f;
        out[i].c = 0xffffffff;
    }
    return n;
}

static int perf_prim(const char *adapter, int w, int h)
{
    IDirect3DTexture8 *ta = NULL, *tb = NULL;
    VT2 one[PRIM_TRIS * 3];
    unsigned char *buf;
    double t_start, dt;
    int f, k, i, nv = 0, per = g_prim == 1 ? PRIM_TRIS * 3 : PRIM_TRIS + 2,
        stride = ab_stride(g_fill_tex);
    D3DPRIMITIVETYPE pt = g_prim == 1 ? D3DPT_TRIANGLELIST : g_prim == 2 ? D3DPT_TRIANGLESTRIP
                                                                           : D3DPT_TRIANGLEFAN;
    buf = (unsigned char *)malloc((size_t)PRIM_N * per * stride);
    if (!buf || !ab_textures(g_fill_tex, &ta, &tb)) {
        const char *what = buf ? "texture" : "vertex array";
        free(buf);
        say("RESULT {\"mode\":\"perf\",\"sub\":\"prim\",\"adapter\":\"%s\","
            "\"error\":\"the --prim scene's %s was not created\"%s}", adapter, what,
            cmdfifo_json_held());
        return 3;
    }
    if (!g_fill_tex)
        untextured();
    for (k = 0; k < PRIM_N; k++) {
        int n = prim_scene(g_prim, k, w, h, one);
        for (i = 0; i < n; i++)
            ab_put(buf + (size_t)stride * (k * per + i), &one[i], g_fill_tex, 0.0f);
        nv += n;
    }
    IDirect3DDevice8_SetVertexShader(g_dev, ab_fvf(g_fill_tex));
    say("prim: %d %s primitives of %d triangles a frame (%d vertices), %d texture stage(s)",
        PRIM_N, g_prim_name[g_prim], PRIM_TRIS, nv, g_fill_tex);
    t_start = now_s();
    for (f = 0; f < g_frames && !g_focus_lost; f++) {
        pump();
        IDirect3DDevice8_Clear(g_dev, 0, NULL, D3DCLEAR_TARGET, 0x00202060, 1.0f, 0);
        IDirect3DDevice8_BeginScene(g_dev);
        for (k = 0; k < PRIM_N; k++)
            IDirect3DDevice8_DrawPrimitiveUP(g_dev, pt, PRIM_TRIS, buf + (size_t)stride * k * per,
                                             stride);
        IDirect3DDevice8_EndScene(g_dev);
        IDirect3DDevice8_Present(g_dev, NULL, NULL, NULL, NULL);
    }
    dt = now_s() - t_start;
    ab_textures_off(ta, tb);
    free(buf);
    /* the RESULT without its closing brace: main says it before the release
     * ("after":null) and again after it, as perf --scene setup does */
    js("{\"mode\":\"perf\",\"sub\":\"prim\",\"prim\":\"%s\",\"adapter\":\"%s\",\"w\":%d,\"h\":%d,"
       "\"bpp\":%d,\"fmt\":%u,\"tex\":%d,\"prims_per_frame\":%d,\"tris_per_frame\":%d,"
       "\"verts_per_frame\":%d,\"frames\":%d,\"frames_run\":%d,\"seconds\":%.3f,\"fps\":%.2f,"
       "\"tris_s\":%.0f,\"us_per_tri\":%.4f%s", g_prim_name[g_prim], adapter, w, h, g_bpp,
       (unsigned)g_fmt, g_fill_tex, PRIM_N, PRIM_N * PRIM_TRIS, nv, g_frames, f, dt,
       dt > 0 ? f / dt : 0.0, dt > 0 ? (double)PRIM_N * PRIM_TRIS * f / dt : 0.0,
       f > 0 ? dt * 1e6 / ((double)PRIM_N * PRIM_TRIS * f) : 0.0, focus_json());
    return 0;
}

static void run_test(const char *t)
{
    int i;
    say("test %s", t);
    if (!strcmp(t, "clear")) {
        if (!frame_begin(0x00ff0000)) return;
        frame_end();
        expect(t, "corner", 0, 0, 0xff0000, 8);
        expect(t, "centre", 128, 128, 0xff0000, 8);
        if (!frame_begin(0x000000ff)) return;
        frame_end();
        expect(t, "second clear", 200, 60, 0x0000ff, 8);
    } else if (!strcmp(t, "flat")) {
        if (!frame_begin(0)) return;
        untextured();
        quad_c(Q0, Q0, Q1, Q1, 0.5f, 0xff00ff00, 0xff00ff00, 0xff00ff00, 0xff00ff00);
        frame_end();
        expect(t, "inside", 128, 128, 0x00ff00, 8);
        expect(t, "outside", 8, 8, 0x000000, 8);
        expect(t, "left edge in", Q0 + 1, 128, 0x00ff00, 8);
        expect(t, "right edge out", Q1 + 1, 128, 0x000000, 8);
    } else if (!strcmp(t, "fifo")) {
        /* the stale command FIFO guard (G01; explicit, never in the default
         * list): over a FIFO Glide left on, every triangle is dropped and the
         * clears still draw - flat reads 0000ff, the checker 000000. A blue
         * clear, the flat quad; then a 64x64 2x2 checker created NOW, after
         * the device, drawn over a BLACK clear and read (a blue clear there
         * would let a dropped quad pass the blue cell). The rest is checked
         * after the release (fifo_after_checks). */
        IDirect3DTexture8 *tx;
        g_fifo_test = 1;
        if (!frame_begin(0x000000ff)) return;
        untextured();
        quad_c(Q0, Q0, Q1, Q1, 0.5f, 0xff00ff00, 0xff00ff00, 0xff00ff00, 0xff00ff00);
        frame_end();
        expect(t, "flat centre", 128, 128, 0x00ff00, 8);
        expect(t, "clear outside", 8, 8, 0x0000ff, 8);
        tx = checker_n(64, 5, 0xffff0000, 0xff0000ff);
        if (!tx) {
            js("%s{\"test\":\"%s\",\"error\":\"texture\",\"ok\":0}", sep(), t);
            g_fail++;
            return;
        }
        if (!frame_begin(0)) {
            IDirect3DTexture8_Release(tx);
            return;
        }
        IDirect3DDevice8_SetTexture(g_dev, 0, (IDirect3DBaseTexture8 *)tx);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLOROP, D3DTOP_MODULATE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG1, D3DTA_TEXTURE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG2, D3DTA_DIFFUSE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MINFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MAGFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MIPFILTER, D3DTEXF_NONE);
        quad_t(Q0, Q0, Q1, Q1, 0xffffffff, 1.0f);
        frame_end();
        IDirect3DDevice8_SetTexture(g_dev, 0, NULL);
        IDirect3DTexture8_Release(tx);
        expect(t, "checker cell (0,0)", tpx(16, 64), tpx(16, 64), 0xff0000, 12);
        expect(t, "checker cell (1,0)", tpx(48, 64), tpx(16, 64), 0x0000ff, 12);
    } else if (!strcmp(t, "residue")) {
        test_residue(t);            /* G03: explicit, never in the default list */
    } else if (!strcmp(t, "gouraud")) {
        if (!frame_begin(0)) return;
        untextured();
        quad_c(Q0, Q0, Q1, Q1, 0.5f, 0xffff0000, 0xff00ff00, 0xff0000ff, 0xffffffff);
        frame_end();
        expect(t, "near red corner", Q0 + 2, Q0 + 2, 0xff0000, 24);
        expect(t, "near green corner", Q1 - 3, Q0 + 2, 0x00ff00, 24);
        expect(t, "near blue corner", Q0 + 2, Q1 - 3, 0x0000ff, 24);
    } else if (!strcmp(t, "gouraudb")) {
        /* the gouraud quad with its corners rotated - first vertex BLUE: tells
         * "red never interpolates" (the corners read with red 0) from "the
         * first vertex's colour sticks" (every corner reads with blue ff) */
        if (!frame_begin(0)) return;
        untextured();
        quad_c(Q0, Q0, Q1, Q1, 0.5f, 0xff0000ff, 0xffff0000, 0xff00ff00, 0xffffffff);
        frame_end();
        expect(t, "near blue corner", Q0 + 2, Q0 + 2, 0x0000ff, 24);
        expect(t, "near red corner", Q1 - 3, Q0 + 2, 0xff0000, 24);
        expect(t, "near green corner", Q0 + 2, Q1 - 3, 0x00ff00, 24);
        expect(t, "near white corner", Q1 - 3, Q1 - 3, 0xffffff, 24);
    } else if (!strcmp(t, "tex") || !strcmp(t, "modulate") || !strcmp(t, "bigtex")) {
        int size = !strcmp(t, "bigtex") ? 256 : 64;
        IDirect3DTexture8 *tx = checker(size, 0xffff0000, 0xff0000ff);
        DWORD dif = !strcmp(t, "modulate") ? 0xff808080 : 0xffffffff;
        DWORD red = !strcmp(t, "modulate") ? 0x800000 : 0xff0000;
        DWORD blue = !strcmp(t, "modulate") ? 0x000080 : 0x0000ff;
        if (!tx) {
            js("%s{\"test\":\"%s\",\"error\":\"texture\",\"ok\":0}", sep(), t);
            g_fail++;
            return;
        }
        if (!frame_begin(0)) return;
        IDirect3DDevice8_SetTexture(g_dev, 0, (IDirect3DBaseTexture8 *)tx);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLOROP, D3DTOP_MODULATE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG1, D3DTA_TEXTURE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG2, D3DTA_DIFFUSE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MINFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MAGFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MIPFILTER, D3DTEXF_NONE);
        quad_t(Q0, Q0, Q1, Q1, dif, 1.0f);
        frame_end();
        IDirect3DDevice8_SetTexture(g_dev, 0, NULL);
        IDirect3DTexture8_Release(tx);
        expect(t, "cell (0,0)", tpx(4, size), tpx(4, size), red, 12);
        expect(t, "cell (1,0)", tpx(12, size), tpx(4, size), blue, 12);
        expect(t, "cell (1,1)", tpx(12, size), tpx(12, size), red, 12);
        expect(t, "last cell", tpx(size - 4, size), tpx(size - 4, size), red, 12);
    } else if (!strcmp(t, "mip")) {
        /* a 64x64 chain, every level one solid colour: L0 red, L1 green, L2
         * blue, L3 yellow, smaller magenta. Drawn 192, 32 and 16 pixels wide
         * with point mip filtering, the texel:pixel ratio (1/3, 2, 4) picks
         * L0, L1, L2. */
        static const DWORD lc[5] = { 0xffff0000, 0xff00ff00, 0xff0000ff, 0xffffff00, 0xffff00ff };
        static const struct { float x0, x1; DWORD want; const char *what; } q[3] = {
            { 32, 224, 0xff0000, "192 px: level 0" },
            { 112, 144, 0x00ff00, "32 px: level 1" },
            { 120, 136, 0x0000ff, "16 px: level 2" } };
        IDirect3DTexture8 *tx = NULL;
        HRESULT hr = IDirect3DDevice8_CreateTexture(g_dev, 64, 64, 0, 0, D3DFMT_R5G6B5,
                                                    D3DPOOL_MANAGED, &tx);
        DWORD lv, n;
        if (FAILED(hr)) {
            say("  CreateTexture(64, full chain) %08lx", hr);
            js("%s{\"test\":\"mip\",\"error\":\"CreateTexture %08lx\",\"ok\":0}",
               sep(), hr);
            g_fail++;
            return;
        }
        n = IDirect3DTexture8_GetLevelCount(tx);
        say("  %lu levels", n);
        for (lv = 0; lv < n; lv++) {
            D3DLOCKED_RECT lr;
            D3DSURFACE_DESC ld;
            DWORD c = lc[lv < 4 ? lv : 4], x, y;
            WORD px565 = (WORD)(((c >> 19 & 31) << 11) | ((c >> 10 & 63) << 5) | (c >> 3 & 31));
            IDirect3DTexture8_GetLevelDesc(tx, lv, &ld);
            if (FAILED(IDirect3DTexture8_LockRect(tx, lv, &lr, NULL, 0)))
                continue;
            for (y = 0; y < ld.Height; y++)
                for (x = 0; x < ld.Width; x++)
                    ((WORD *)((char *)lr.pBits + y * lr.Pitch))[x] = px565;
            IDirect3DTexture8_UnlockRect(tx, lv);
        }
        for (i = 0; i < 3; i++) {
            if (!frame_begin(0)) break;
            IDirect3DDevice8_SetTexture(g_dev, 0, (IDirect3DBaseTexture8 *)tx);
            IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLOROP, D3DTOP_SELECTARG1);
            IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG1, D3DTA_TEXTURE);
            IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MINFILTER, D3DTEXF_POINT);
            IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MAGFILTER, D3DTEXF_POINT);
            IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MIPFILTER, D3DTEXF_POINT);
            quad_t(q[i].x0, q[i].x0, q[i].x1, q[i].x1, 0xffffffff, 1.0f);
            frame_end();
            expect(t, q[i].what, 128, 128, q[i].want, 12);
        }
        IDirect3DDevice8_SetTexture(g_dev, 0, NULL);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MIPFILTER, D3DTEXF_NONE);
        IDirect3DTexture8_Release(tx);
    } else if (!strcmp(t, "present")) {
        /* what Present puts ON THE SCREEN: windowed, a clipped blit from the
         * back buffer to the primary; read back through GDI from the window */
        HDC dc;
        COLORREF got;
        DWORD gotrgb;
        if (g_full) {
            say("  present: windowed only");
            return;
        }
        if (!frame_begin(0x00ff00ff)) return;
        untextured();
        quad_c(Q0, Q0, Q1, Q1, 0.5f, 0xff00ff00, 0xff00ff00, 0xff00ff00, 0xff00ff00);
        frame_end();                                /* includes Present */
        Sleep(200);
        dc = GetDC(g_hwnd);
        got = GetPixel(dc, 8, 8);
        gotrgb = ((got & 0xff) << 16) | (got & 0xff00) | ((got >> 16) & 0xff);
        g_px[8 * BB + 8] = gotrgb;
        expect(t, "screen: clear colour", 8, 8, 0xff00ff, 12);
        got = GetPixel(dc, 128, 128);
        gotrgb = ((got & 0xff) << 16) | (got & 0xff00) | ((got >> 16) & 0xff);
        g_px[128 * BB + 128] = gotrgb;
        expect(t, "screen: the quad", 128, 128, 0x00ff00, 12);
        ReleaseDC(g_hwnd, dc);
    } else if (!strcmp(t, "texpersp") || !strcmp(t, "tex2persp") || !strcmp(t, "tex2persp_fogv")) {
        /* explicit: D3DFastSetup bit 4's proof (and G58's U3, with vertex fog) */
        test_persp(t, strcmp(t, "texpersp") != 0, !strcmp(t, "tex2persp_fogv"));
    } else if (!strcmp(t, "iterexact")) {
        /* explicit: D3DFastSetup bit 0's proof - the colour and alpha, exactly */
        test_iterexact(t);
    } else if (!strcmp(t, "prims")) {
        /* explicit: D3DFastSetup bit 2's proof (G49 part A) and bit 3's
         * (part B: ilist_ab) - every A/B test but strip_bigst, which is
         * experiment E4 */
        static const char *const grp[] = { "strip_ab", "strip_ab_tex", "strip_ab_tex2",
                                           "fan_ab", "istrip_ab", "ifan_ab", "cull_prims",
                                           "ilist_ab",
                                           "clipfan", "prim_mix" };
        for (i = 0; i < (int)(sizeof grp / sizeof grp[0]) && !g_focus_lost; i++)
            run_test(grp[i]);
    } else if (!strcmp(t, "strip_ab") || !strcmp(t, "strip_ab_tex") ||
               !strcmp(t, "strip_ab_tex2") || !strcmp(t, "fan_ab") || !strcmp(t, "istrip_ab") ||
               !strcmp(t, "ifan_ab") || !strcmp(t, "strip_bigst")) {
        /* explicit: strips and fans against their lists (G49 part A) */
        test_ab(t);
    } else if (!strcmp(t, "cull_prims")) {
        test_cull_prims(t);
    } else if (!strcmp(t, "clipfan")) {
        test_clipfan(t);
    } else if (!strcmp(t, "prim_mix")) {
        test_prim_mix(t);
    } else if (!strcmp(t, "ilist_ab")) {
        /* explicit: indexed lists against their lists (G49 part B, bit 3) */
        test_ilist_ab(t);
    } else if (!strcmp(t, "fifolap")) {
        /* explicit: D3DCmdFifo's wraps and fences, pixel by pixel (G47 5.1) */
        test_fifolap(t);
    } else if (!strcmp(t, "fifosync")) {
        /* explicit: D3DCmdFifo's drain before a texture upload, and the flush (G47 5.2) */
        test_fifosync(t);
    } else if (!strcmp(t, "tex2mod") || !strcmp(t, "tex2add")) {
        /* two stages, the second TMU: stage 0 the red/blue checker (x diffuse
         * white), stage 1 a solid texture that MODULATEs (grey 0x80) or ADDs
         * (green 0x40) the current colour */
        int add = !strcmp(t, "tex2add");
        IDirect3DTexture8 *a = checker(64, 0xffff0000, 0xff0000ff);
        IDirect3DTexture8 *b = checker(16, add ? 0xff004000 : 0xff808080, add ? 0xff004000 : 0xff808080);
        DWORD red = add ? 0xff4000 : 0x840000, blue = add ? 0x0041ff : 0x000084;
        if (!a || !b) {
            g_fail++;
            return;
        }
        if (!frame_begin(0)) return;
        IDirect3DDevice8_SetTexture(g_dev, 0, (IDirect3DBaseTexture8 *)a);
        IDirect3DDevice8_SetTexture(g_dev, 1, (IDirect3DBaseTexture8 *)b);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLOROP, D3DTOP_MODULATE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG1, D3DTA_TEXTURE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLORARG2, D3DTA_DIFFUSE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MINFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MAGFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_TEXCOORDINDEX, 0);
        IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLOROP, add ? D3DTOP_ADD : D3DTOP_MODULATE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLORARG1, D3DTA_TEXTURE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLORARG2, D3DTA_CURRENT);
        IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_ALPHAOP, D3DTOP_SELECTARG2);
        IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_ALPHAARG2, D3DTA_CURRENT);
        IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_MINFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_MAGFILTER, D3DTEXF_POINT);
        IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_TEXCOORDINDEX, 1);
        quad_t2(Q0, Q0, Q1, Q1, 0xffffffff);
        frame_end();
        IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_COLOROP, D3DTOP_DISABLE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 1, D3DTSS_ALPHAOP, D3DTOP_DISABLE);
        IDirect3DDevice8_SetTexture(g_dev, 0, NULL);
        IDirect3DDevice8_SetTexture(g_dev, 1, NULL);
        IDirect3DTexture8_Release(a);
        IDirect3DTexture8_Release(b);
        expect(t, "red cell", tpx(4, 64), tpx(4, 64), red, 14);
        expect(t, "blue cell", tpx(12, 64), tpx(4, 64), blue, 14);
    } else if (!strcmp(t, "fogtable") || !strcmp(t, "fogvertex")) {
        /* red quads fogged toward blue. Table fog: linear from w=1 to w=5, the
         * quads at w = 1, 3, 8 (rhw 1, 1/3, 1/8). Vertex fog: the factor in the
         * specular alpha (255 none, 128 half, 0 all). */
        int table = !strcmp(t, "fogtable");
        static const struct { float rhw; DWORD sa; DWORD want; const char *what; } q[3] = {
            { 1.0f, 0xff, 0xff0000, "no fog" },
            { 1.0f / 3.0f, 0x80, 0x80007f, "half fog" },
            { 1.0f / 8.0f, 0x00, 0x0000ff, "all fog" } };
        if (!frame_begin(0)) return;
        untextured();
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_FOGENABLE, TRUE);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_FOGCOLOR, 0xff0000ff);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_FOGTABLEMODE, table ? D3DFOG_LINEAR : D3DFOG_NONE);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_FOGVERTEXMODE, D3DFOG_NONE);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_FOGSTART, fbits(1.0f));
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_FOGEND, fbits(5.0f));
        for (i = 0; i < 3; i++)
            quad_fog(16.0f + i * 80.0f, 64, 16.0f + i * 80.0f + 64, 192, table ? q[i].rhw : 1.0f,
                     0xffff0000, (q[i].sa << 24) | 0x000000);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_FOGENABLE, FALSE);
        frame_end();
        for (i = 0; i < 3; i++)
            expect(t, q[i].what, 16 + i * 80 + 32, 128, q[i].want, i == 1 ? 40 : 12);
    } else if (!strcmp(t, "blend")) {
        if (!frame_begin(0x000000ff)) return;
        untextured();
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHABLENDENABLE, TRUE);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_SRCBLEND, D3DBLEND_SRCALPHA);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_DESTBLEND, D3DBLEND_INVSRCALPHA);
        quad_c(Q0, Q0, Q1, Q1, 0.5f, 0x80ff0000, 0x80ff0000, 0x80ff0000, 0x80ff0000);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ALPHABLENDENABLE, FALSE);
        frame_end();
        expect(t, "50% red over blue", 128, 128, 0x80007f, 20);
        expect(t, "outside", 8, 8, 0x0000ff, 8);
    } else if (!strcmp(t, "ztest")) {
        if (g_noz) {
            say("  ztest: skipped, no depth buffer (--noz)");
            return;
        }
        if (!frame_begin(0)) return;
        untextured();
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZENABLE, D3DZB_TRUE);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZWRITEENABLE, TRUE);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZFUNC, D3DCMP_LESSEQUAL);
        /* near green, then far red over the whole quad, then nearer blue on the left half */
        quad_c(Q0, Q0, Q1, Q1, 0.25f, 0xff00ff00, 0xff00ff00, 0xff00ff00, 0xff00ff00);
        quad_c(Q0, Q0, Q1, Q1, 0.75f, 0xffff0000, 0xffff0000, 0xffff0000, 0xffff0000);
        quad_c(Q0, Q0, 128, Q1, 0.10f, 0xff0000ff, 0xff0000ff, 0xff0000ff, 0xff0000ff);
        IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZENABLE, D3DZB_FALSE);
        frame_end();
        expect(t, "far quad hidden", 180, 128, 0x00ff00, 8);
        expect(t, "near quad drawn", 64, 128, 0x0000ff, 8);
    } else if (!strcmp(t, "tex512")) {
        test_cells(t, 512, 512, D3DFMT_R5G6B5);
    } else if (!strcmp(t, "tex1024")) {
        test_cells(t, 1024, 1024, D3DFMT_R5G6B5);
    } else if (!strcmp(t, "tex2048")) {
        test_cells(t, 2048, 2048, D3DFMT_R5G6B5);
    } else if (!strcmp(t, "tex8888")) {
        test_cells(t, 64, 64, D3DFMT_A8R8G8B8);
    } else if (!strcmp(t, "dxt1")) {
        test_cells(t, 128, 128, D3DFMT_DXT1);
    } else if (!strcmp(t, "dxt3")) {
        test_cells(t, 128, 128, D3DFMT_DXT3);
    } else if (!strcmp(t, "dxt5")) {
        test_cells(t, 128, 128, D3DFMT_DXT5);
    } else if (!strcmp(t, "dxt5_512")) {          /* UT2003's font pages (2026-11-08) */
        test_cells(t, 512, 512, D3DFMT_DXT5);
    } else if (!strcmp(t, "dxt5_512x256")) {
        test_cells(t, 512, 256, D3DFMT_DXT5);
    } else if (!strcmp(t, "dxt5_512x128")) {
        test_cells(t, 512, 128, D3DFMT_DXT5);
    } else if (!strcmp(t, "dxt5_256x128")) {      /* UT2004's, which draw right */
        test_cells(t, 256, 128, D3DFMT_DXT5);
    } else if (!strcmp(t, "dxt5_512x128_def") || !strcmp(t, "dxt5_128_def") ||
               !strcmp(t, "tex8888_512x128_def")) {
        /* the same cells in a DEFAULT-pool texture, locked in video memory */
        g_cells_pool = D3DPOOL_DEFAULT;
        if (t[0] == 't')
            test_cells(t, 512, 128, D3DFMT_A8R8G8B8);
        else if (t[5] == '5')
            test_cells(t, 512, 128, D3DFMT_DXT5);
        else
            test_cells(t, 128, 128, D3DFMT_DXT5);
        g_cells_pool = D3DPOOL_MANAGED;
    } else if (!strncmp(t, "dxt5_512x128_", 13) || !strncmp(t, "dxt5_128_", 9) ||
               !strncmp(t, "tex8888_512x128_", 16)) {
        int big = t[0] == 't' || t[5] == '5', upd = strstr(t, "_upd") != NULL;
        D3DFORMAT f = t[0] == 't' ? D3DFMT_A8R8G8B8 : D3DFMT_DXT5;
        IDirect3DTexture8 *tx;
        if (!upd && !strstr(t, "_copy")) {
            say("  unknown test %s", t);
        } else if (!tex_format_ok(f)) {
            skipped(t, "format not offered");
        } else if ((tx = cells_copied(t, big ? 512 : 128, big ? 128 : 128, f, !upd)) != NULL) {
            draw_cells(t, tx);
            IDirect3DTexture8_Release(tx);
        }
    } else if (!strcmp(t, "tex8888_512")) {
        test_cells(t, 512, 512, D3DFMT_A8R8G8B8);
    } else if (!strcmp(t, "tex8888_512x128")) {
        test_cells(t, 512, 128, D3DFMT_A8R8G8B8);
    } else if (!strcmp(t, "tex8888_256")) {
        test_cells(t, 256, 256, D3DFMT_A8R8G8B8);
    } else if (!strcmp(t, "dxt1_512")) {
        test_cells(t, 512, 512, D3DFMT_DXT1);
    } else if (!strcmp(t, "dxt1_decode1") || !strcmp(t, "dxt5_decode1") ||
               !strcmp(t, "rgb565_decode1") || !strcmp(t, "rgb565_decode")) {
        /* the same at one texel a pixel (a font drawn 1:1), and a plain 565 control */
        if (strstr(t, "decode1"))
            g_dxm = 1;
        test_dxt_decode(t, t[0] == 'r' ? D3DFMT_R5G6B5 : t[3] == '1' ? D3DFMT_DXT1 : D3DFMT_DXT5);
        g_dxm = 4;
    } else if (!strncmp(t, "dxt5_big_", 9)) {
        /* windows of a big single-level DXT5 (UT2003's font pages): 512x256,
         * 512x512, 1024x512; 1:1 at the start, middle and far corner */
        static const int sz[3][2] = { { 512, 256 }, { 512, 512 }, { 1024, 512 } };
        int k = t[9] == 'a' ? 0 : t[9] == 'b' ? 1 : 2, wnd;
        char name[48];
        for (wnd = 0; wnd < 3; wnd++) {
            g_dtw = sz[k][0];
            g_dth = sz[k][1];
            g_dox = wnd == 0 ? 0 : wnd == 1 ? g_dtw / 2 - 16 : g_dtw - DXD;
            g_doy = wnd == 0 ? 0 : wnd == 1 ? g_dth / 2 - 16 : g_dth - DXD;
            g_dxm = 1;
            _snprintf(name, sizeof name, "%s@%d,%d", t, g_dox, g_doy);
            name[sizeof name - 1] = 0;
            test_dxt_decode(name, D3DFMT_DXT5);
        }
        g_dtw = g_dth = DXD;
        g_dox = g_doy = 0;
        g_dxm = 4;
    } else if (!strcmp(t, "dxt1_decode")) {
        test_dxt_decode(t, D3DFMT_DXT1);
    } else if (!strcmp(t, "dxt3_decode")) {
        test_dxt_decode(t, D3DFMT_DXT3);
    } else if (!strcmp(t, "dxt5_decode")) {
        test_dxt_decode(t, D3DFMT_DXT5);
    } else if (!strcmp(t, "mip2048")) {
        test_mip2048(t);
    } else if (!strcmp(t, "texhigh") || !strcmp(t, "texhigh_dxt5")) {
        test_texhigh(t);
    } else {
        say("  unknown test %s", t);
    }
}

int main(int argc, char **argv)
{
    const char *mode = "caps", *tests = "clear,flat,gouraud,gouraudb,tex,modulate,blend,ztest,bigtex,present,fogtable,fogvertex,tex2mod,tex2add";
    IDirect3D8 *d3d;
    D3DADAPTER_IDENTIFIER8 id;
    D3DDISPLAYMODE dm;
    D3DCAPS8 caps;
    D3DPRESENT_PARAMETERS pp;
    WNDCLASSA wc;
    HWND hwnd;
    RECT rc;
    HRESULT hr;
    int i;
    DWORD pace;
    const char *bad_pace = NULL, *bad_zfmt = NULL, *bad_scene = NULL, *bad_prim = NULL;

    /* A crash must die at once, not sit behind a Watson / "has encountered a
     * problem" box: that box keeps the process - and a fullscreen mode it
     * set - alive until someone at the box clicks it, and the fullscreen mode
     * hides it. The box is driven remotely; nobody is at .124's CRT. */
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
    for (i = 1; i < argc; i++) {
        const char *a = argv[i], *v = i + 1 < argc ? argv[i + 1] : NULL;
        if (!strcmp(a, "--res") && v) { sscanf(v, "%dx%d", &g_w, &g_h); i++; }
        else if (!strcmp(a, "--bpp") && v) { g_bpp = atoi(v); i++; }
        else if (!strcmp(a, "--frames") && v) { g_frames = atoi(v); i++; }
        else if (!strcmp(a, "--pace") && v) {
            /* atoi("-1") was a floor of 0xFFFFFFFF ms: refused, not wrapped */
            if (vcr_pace_parse_ms(v, &pace))
                vcr_pace_set_min(pace);
            else
                bad_pace = v;
            i++;
        }
        else if (!strcmp(a, "--tests") && v) { tests = v; i++; }
        else if (!strcmp(a, "--log") && v) { strncpy(g_logpath, v, sizeof g_logpath - 1); i++; }
        else if (!strcmp(a, "--full")) g_full = 1;
        else if (!strcmp(a, "--novsync")) g_novsync = 1;
        else if (!strcmp(a, "--noz")) g_noz = 1;
        else if (!strcmp(a, "--fill") && v) { g_fill = atoi(v); i++; }
        else if (!strcmp(a, "--tex") && v) { g_fill_tex = atoi(v); i++; }
        else if (!strcmp(a, "--minify") && v) { g_fill_minify = atoi(v); i++; }
        else if (!strcmp(a, "--blend")) g_fill_blend = 1;
        else if (!strcmp(a, "--zt")) g_fill_zt = 1;
        else if (!strcmp(a, "--point")) g_fill_point = 1;
        else if (!strcmp(a, "--scene") && v) {
            if (!strcmp(v, "setup"))
                g_scene_setup = 1;
            else
                bad_scene = v;
            i++;
        }
        else if (!strcmp(a, "--tris") && v) { g_tris = atoi(v); g_tris_given = 1; i++; }
        else if (!strcmp(a, "--prim") && v) {
            /* perf --prim: the strip path's scene (G49 section 6) */
            g_prim = !strcmp(v, "list") ? 1 : !strcmp(v, "strip") ? 2 : !strcmp(v, "fan") ? 3 : 0;
            if (!g_prim)
                bad_prim = v;
            i++;
        }
        else if (!strcmp(a, "--zfmt") && v) {
            if ((g_zfmt = zfmt_named(v)) == D3DFMT_UNKNOWN)
                bad_zfmt = v;
            i++;
        }
        else if (a[0] != '-') mode = a;
    }
    g_log = fopen(g_logpath, "w");
    say("d3dprobe %s: %s %dx%dx%d%s", mode, g_full ? "fullscreen" : "windowed", g_w, g_h, g_bpp,
        g_noz ? ", no depth buffer" : "");
    if (bad_pace) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--pace %s: decimal milliseconds, 0 to %u\"}",
            mode, bad_pace, VCR_PACE_MAX_MS);
        return 2;
    }
    /* before any device or switch: a format that is not named, or one asked
     * for with no depth buffer at all */
    if (bad_zfmt || (g_zfmt != D3DFMT_UNKNOWN && g_noz)) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--zfmt %s: d16, d24x8 or d24s8, and not with "
            "--noz\"}", mode, bad_zfmt ? bad_zfmt : "given");
        return 2;
    }
    /* perf --fill: refused before any device or switch when it cannot mean
     * what it says (a Z test with no depth buffer would silently draw without
     * one, and the number would read as the Z path's) */
    if (g_fill >= 0 && (strcmp(mode, "perf") || g_fill > 64 || g_fill_tex < 0 || g_fill_tex > 2 ||
                        g_fill_minify < 1 || g_fill_minify > 16 || (g_fill_zt && g_noz))) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--fill %d: perf only, 0-64 layers, --tex 0-2, "
            "--minify 1-16, and --zt needs a depth buffer (not --noz)\"}", mode, g_fill);
        return 2;
    }
    if (g_fill < -1) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--fill %d: 0-64 layers\"}", mode, g_fill);
        return 2;
    }
    /* perf --scene setup: refused before any device or switch when it cannot
     * mean what it says - another scene name, outside perf, beside --fill, a
     * --tex other than 0 or 1, a --tris outside 1-100000 or without the scene */
    if (bad_scene || (g_scene_setup && (strcmp(mode, "perf") || g_fill >= 0 || g_fill_tex < 0 ||
                                        g_fill_tex > 1)) ||
        (g_tris_given && (!g_scene_setup || g_tris < 1 || g_tris > 100000))) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--scene %s: the one scene is setup, perf only and"
            " not with --fill; --tex 0 or 1; --tris 1-100000, with --scene only\"}", mode,
            bad_scene ? bad_scene : g_scene_setup ? "setup" : "(none)");
        return 2;
    }
    /* perf --prim: refused before any device or switch when it cannot mean
     * what it says - another name, outside perf, beside --fill or --scene, a
     * --tex other than 0-2 */
    if (bad_prim || (g_prim && (strcmp(mode, "perf") || g_fill >= 0 || g_scene_setup ||
                                g_fill_tex < 0 || g_fill_tex > 2))) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--prim %s: list, strip or fan; perf only, not with"
            " --fill or --scene; --tex 0-2\"}", mode, bad_prim ? bad_prim : g_prim_name[g_prim]);
        return 2;
    }

    /* Glide's command FIFOs before anything is created (vcr-kmd; a QUERY,
     * reads only - another driver answers nothing and nothing is written) */
    g_fifo_ok = fifo_query(&g_fifo_before);
    if (g_fifo_ok && fifo_any_on(&g_fifo_before))
        fifo_banner();

    d3d = Direct3DCreate8(D3D_SDK_VERSION);
    if (!d3d) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"Direct3DCreate8\"%s}", mode, cmdfifo_json());
        return 3;
    }
    memset(&id, 0, sizeof id);
    IDirect3D8_GetAdapterIdentifier(d3d, 0, D3DENUM_NO_WHQL_LEVEL, &id);
    IDirect3D8_GetAdapterDisplayMode(d3d, 0, &dm);
    say("adapter \"%s\" driver %s %u.%u.%u.%u; desktop %ux%u fmt %u", id.Description, id.Driver,
        HIWORD(id.DriverVersion.HighPart), LOWORD(id.DriverVersion.HighPart),
        HIWORD(id.DriverVersion.LowPart), LOWORD(id.DriverVersion.LowPart), dm.Width, dm.Height,
        dm.Format);
    memset(&caps, 0, sizeof caps);
    hr = IDirect3D8_GetDeviceCaps(d3d, 0, D3DDEVTYPE_HAL, &caps);
    say("GetDeviceCaps(HAL) %08lx", hr);

    if (!strcmp(mode, "caps")) {
        static const struct { D3DFORMAT f; const char *n; DWORD usage; D3DRESOURCETYPE rt; } fm[] = {
            { D3DFMT_R5G6B5, "tex565", 0, D3DRTYPE_TEXTURE },
            { D3DFMT_A1R5G5B5, "tex1555", 0, D3DRTYPE_TEXTURE },
            { D3DFMT_A4R4G4B4, "tex4444", 0, D3DRTYPE_TEXTURE },
            { D3DFMT_A8R8G8B8, "tex8888", 0, D3DRTYPE_TEXTURE },
            { D3DFMT_P8, "texP8", 0, D3DRTYPE_TEXTURE },
            { D3DFMT_DXT1, "texDXT1", 0, D3DRTYPE_TEXTURE },
            { D3DFMT_DXT3, "texDXT3", 0, D3DRTYPE_TEXTURE },
            { D3DFMT_DXT5, "texDXT5", 0, D3DRTYPE_TEXTURE },
            { D3DFMT_D16, "z16", D3DUSAGE_DEPTHSTENCIL, D3DRTYPE_SURFACE },
            { D3DFMT_D24X8, "z24x8", D3DUSAGE_DEPTHSTENCIL, D3DRTYPE_SURFACE },
            { D3DFMT_D24S8, "z24s8", D3DUSAGE_DEPTHSTENCIL, D3DRTYPE_SURFACE },
        };
        /* the depth/stencil questions a D3D8 application asks before it
         * creates a device, per adapter (= target) format: is the Z format
         * there (CheckDeviceFormat) and does it pair with the target
         * (CheckDepthStencilMatch). The HAL lists the Z of every render
         * depth it offers, whatever the desktop is (vcr_rtfmt.h
         * vcr_rt_zlist): D16 always, D24X8/D24S8 beside it with Diag\\D3D32.
         * A DX7-DDI HAL's Z must match the target's size, so the expected
         * MATCH is D24X8/D24S8 for X8R8G8B8 and D16 for R5G6B5 - and D16 must
         * stay a format at a 32 bpp desktop with the switch armed, or the
         * proven 16 bpp fullscreen device made from that desktop is refused.
         * Asked for BOTH adapter formats: no mode is switched. */
        static const struct { D3DFORMAT f; const char *n; } zrt[] = {
            { D3DFMT_X8R8G8B8, "X8R8G8B8" }, { D3DFMT_R5G6B5, "R5G6B5" } };
        static const struct { D3DFORMAT f; const char *n; } zds[] = {
            { D3DFMT_D24X8, "D24X8" }, { D3DFMT_D24S8, "D24S8" }, { D3DFMT_D16, "D16" } };
        int j;
        js("{\"mode\":\"caps\",\"adapter\":\"%s\",\"driver\":\"%s\",\"desktop_fmt\":%u,"
           "\"hal\":\"%08lx\"", id.Description, id.Driver, dm.Format, hr);
        if (SUCCEEDED(hr))
            js(",\"DevCaps\":\"%08lx\",\"PrimitiveMiscCaps\":\"%08lx\",\"RasterCaps\":\"%08lx\","
               "\"ZCmpCaps\":\"%08lx\",\"SrcBlendCaps\":\"%08lx\",\"DestBlendCaps\":\"%08lx\","
               "\"AlphaCmpCaps\":\"%08lx\",\"ShadeCaps\":\"%08lx\",\"TextureCaps\":\"%08lx\","
               "\"TextureFilterCaps\":\"%08lx\",\"TextureAddressCaps\":\"%08lx\","
               "\"TextureOpCaps\":\"%08lx\",\"FVFCaps\":\"%08lx\",\"MaxTexture\":\"%lux%lu\","
               "\"MaxTextureBlendStages\":%lu,\"MaxSimultaneousTextures\":%lu,"
               "\"MaxPrimitiveCount\":%lu,\"MaxVertexIndex\":%lu,\"VertexShaderVersion\":\"%08lx\"",
               caps.DevCaps, caps.PrimitiveMiscCaps, caps.RasterCaps, caps.ZCmpCaps,
               caps.SrcBlendCaps, caps.DestBlendCaps, caps.AlphaCmpCaps, caps.ShadeCaps,
               caps.TextureCaps, caps.TextureFilterCaps, caps.TextureAddressCaps,
               caps.TextureOpCaps, caps.FVFCaps, caps.MaxTextureWidth, caps.MaxTextureHeight,
               caps.MaxTextureBlendStages, caps.MaxSimultaneousTextures, caps.MaxPrimitiveCount,
               caps.MaxVertexIndex, caps.VertexShaderVersion);
        js(",\"formats\":{");
        for (i = 0; i < (int)(sizeof fm / sizeof fm[0]); i++) {
            HRESULT f = IDirect3D8_CheckDeviceFormat(d3d, 0, D3DDEVTYPE_HAL, dm.Format, fm[i].usage,
                                                     fm[i].rt, fm[i].f);
            say("format %s: %s", fm[i].n, SUCCEEDED(f) ? "yes" : "no");
            js("%s\"%s\":%d", i ? "," : "", fm[i].n, SUCCEEDED(f));
        }
        js("},\"hal_fullscreen\":{");
        for (i = 0; i < (int)(sizeof zrt / sizeof zrt[0]); i++) {
            HRESULT t = IDirect3D8_CheckDeviceType(d3d, 0, D3DDEVTYPE_HAL, zrt[i].f, zrt[i].f,
                                                   FALSE);
            say("fullscreen HAL device at %s: %s (%08lx)", zrt[i].n, SUCCEEDED(t) ? "yes" : "no", t);
            js("%s\"%s\":%d", i ? "," : "", zrt[i].n, SUCCEEDED(t));
        }
        js("},\"zmatch\":{");
        for (i = 0; i < (int)(sizeof zrt / sizeof zrt[0]); i++) {
            js("%s\"%s\":{", i ? "," : "", zrt[i].n);
            for (j = 0; j < (int)(sizeof zds / sizeof zds[0]); j++) {
                HRESULT f = IDirect3D8_CheckDeviceFormat(d3d, 0, D3DDEVTYPE_HAL, zrt[i].f,
                                                         D3DUSAGE_DEPTHSTENCIL, D3DRTYPE_SURFACE,
                                                         zds[j].f);
                HRESULT m = IDirect3D8_CheckDepthStencilMatch(d3d, 0, D3DDEVTYPE_HAL, zrt[i].f,
                                                              zrt[i].f, zds[j].f);
                say("depth %s with %s: format %s (%08lx), match %s (%08lx)", zds[j].n, zrt[i].n,
                    SUCCEEDED(f) ? "yes" : "no", f, SUCCEEDED(m) ? "yes" : "no", m);
                js("%s\"%s\":{\"format\":%d,\"match\":%d}", j ? "," : "", zds[j].n,
                   SUCCEEDED(f), SUCCEEDED(m));
            }
            js("}");
        }
        js("}%s}", cmdfifo_json());
        say("RESULT %s", g_json);
        return 0;
    }

    /* a device: windowed in a BB x BB client area, or exclusive fullscreen */
    memset(&wc, 0, sizeof wc);
    wc.lpfnWndProc = wndproc;
    wc.hInstance = GetModuleHandleA(NULL);
    wc.lpszClassName = "d3dprobe";
    wc.hCursor = LoadCursorA(NULL, (LPCSTR)IDC_ARROW);
    RegisterClassA(&wc);
    SetRect(&rc, 0, 0, BB, BB);
    AdjustWindowRect(&rc, WS_OVERLAPPEDWINDOW, FALSE);
    hwnd = CreateWindowA("d3dprobe", "d3dprobe", g_full ? WS_POPUP | WS_VISIBLE
                         : WS_OVERLAPPEDWINDOW | WS_VISIBLE, 40, 40,
                         g_full ? g_w : rc.right - rc.left, g_full ? g_h : rc.bottom - rc.top,
                         NULL, NULL, wc.hInstance, NULL);
    pump();
    g_hwnd = hwnd;
    memset(&pp, 0, sizeof pp);
    pp.Windowed = !g_full;
    pp.SwapEffect = g_full ? D3DSWAPEFFECT_FLIP : D3DSWAPEFFECT_COPY;
    pp.BackBufferCount = 1;
    pp.BackBufferFormat = g_full ? (g_bpp == 32 ? D3DFMT_X8R8G8B8 : D3DFMT_R5G6B5) : dm.Format;
    pp.BackBufferWidth = g_full ? g_w : BB;
    pp.BackBufferHeight = g_full ? g_h : BB;
    /* --noz: no depth buffer - the first 32 bpp step on silicon exercises
     * renderMode and the colour fastfill before anything writes the aux buffer */
    pp.EnableAutoDepthStencil = !g_noz;
    pp.AutoDepthStencilFormat = g_noz ? D3DFMT_UNKNOWN : D3DFMT_D16;
    /* a 32 bpp back buffer takes a Z of its own size where the HAL has one
     * (a DX7-DDI driver's Z must match the target's depth: the VSA-100 aux
     * buffer is 24+8 at 32 bpp) - D24X8, then D24S8; else D16 as before */
    if (!g_noz &&
        (pp.BackBufferFormat == D3DFMT_X8R8G8B8 || pp.BackBufferFormat == D3DFMT_A8R8G8B8)) {
        static const D3DFORMAT z32[] = { D3DFMT_D24X8, D3DFMT_D24S8 };
        D3DFORMAT afmt = g_full ? pp.BackBufferFormat : dm.Format;
        int k;
        for (k = 0; k < 2; k++)
            if (SUCCEEDED(IDirect3D8_CheckDeviceFormat(d3d, 0, D3DDEVTYPE_HAL, afmt,
                                                       D3DUSAGE_DEPTHSTENCIL, D3DRTYPE_SURFACE,
                                                       z32[k])) &&
                SUCCEEDED(IDirect3D8_CheckDepthStencilMatch(d3d, 0, D3DDEVTYPE_HAL, afmt,
                                                            pp.BackBufferFormat, z32[k]))) {
                pp.AutoDepthStencilFormat = z32[k];
                break;
            }
    }
    /* --zfmt: exactly what was asked, checked by nobody here - the runtime
     * and the HAL decide, and the RESULT says which one refused it */
    if (g_zfmt != D3DFMT_UNKNOWN)
        pp.AutoDepthStencilFormat = g_zfmt;
    pp.Flags = D3DPRESENTFLAG_LOCKABLE_BACKBUFFER;
    pp.hDeviceWindow = hwnd;
    if (g_full && g_novsync)        /* perf: measure the chip, not the refresh */
        pp.FullScreen_PresentationInterval = D3DPRESENT_INTERVAL_IMMEDIATE;
    g_fmt = pp.BackBufferFormat;
    say("CreateDevice(HAL, %s, back buffer %ux%u fmt %u, z fmt %u%s)",
        g_full ? "fullscreen" : "windowed", pp.BackBufferWidth, pp.BackBufferHeight,
        pp.BackBufferFormat, pp.AutoDepthStencilFormat, g_noz ? " - none, --noz" : "");
    /* fullscreen: CreateDevice is the switch in (through vcr_pace.h). The
     * failure return below is a return from main, so the header's atexit hold
     * covers the revert XP makes as the process ends. Refused by the gate,
     * no device is created and the run ends here. */
    if (g_full && !vcr_pace_before_switch()) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"CreateDevice not made: %s\",\"adapter\":\"%s\"%s}",
            mode, g_vcr_pace_why, id.Description, cmdfifo_json());
        return 2;
    }
    hr = IDirect3D8_CreateDevice(d3d, 0, D3DDEVTYPE_HAL, hwnd, D3DCREATE_SOFTWARE_VERTEXPROCESSING,
                                 &pp, &g_dev);
    /* even when it failed: the runtime sets the display mode before it
     * creates the swap chain's buffers and the depth buffer, so a failure
     * after that point was a re-sync - and may leave the mode set until exit.
     * Counting it only costs a failed run the hold. */
    if (g_full)
        vcr_pace_after_switch();
    if (FAILED(hr)) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"CreateDevice %08lx\",\"adapter\":\"%s\","
            "\"fmt\":%u,\"zfmt\":%u%s}", mode, hr, id.Description, (unsigned)pp.BackBufferFormat,
            g_noz ? 0u : (unsigned)pp.AutoDepthStencilFormat, cmdfifo_json());
        return 2;
    }
    g_held = g_full;
    say("device created");
    /* what the texture tests ask before they run (skipped, not failed, when
     * the HAL does not offer it): the caps, and formats at the device's mode */
    g_d3d = d3d;
    g_adfmt = g_full ? pp.BackBufferFormat : dm.Format;
    memset(&g_caps, 0, sizeof g_caps);
    IDirect3DDevice8_GetDeviceCaps(g_dev, &g_caps);
    say("MaxTexture %lux%lu", g_caps.MaxTextureWidth, g_caps.MaxTextureHeight);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_LIGHTING, FALSE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_CULLMODE, D3DCULL_NONE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_ZENABLE, D3DZB_FALSE);
    IDirect3DDevice8_SetRenderState(g_dev, D3DRS_DITHERENABLE, FALSE);

    if (!strcmp(mode, "perf") && g_prim) {
        int rc = perf_prim(id.Description, (int)pp.BackBufferWidth, (int)pp.BackBufferHeight);
        /* as perf --scene setup: flushed before the release, "after":null -
         * and again once the device is gone, with the FIFO's "after" */
        if (!rc)
            say("RESULT %s%s}", g_json, cmdfifo_json_held());
        if (!release_device()) {
            say_not_released("perf");
            return 4;
        }
        if (!rc)
            say("RESULT %s%s}", g_json, cmdfifo_json());
        return rc ? rc : (g_focus_lost ? 5 : 0);
    }
    if (!strcmp(mode, "perf") && g_scene_setup) {
        int rc = perf_setup(id.Description, (int)pp.BackBufferWidth, (int)pp.BackBufferHeight);
        /* flushed before the release, "after":null - and again once the
         * device is gone, with the FIFO's "after": the host reads the LAST */
        if (!rc)
            say("RESULT %s%s}", g_json, cmdfifo_json_held());
        if (!release_device()) {
            say_not_released("perf");
            return 4;
        }
        if (!rc)
            say("RESULT %s%s}", g_json, cmdfifo_json());
        return rc ? rc : (g_focus_lost ? 5 : 0);
    }
    if (!strcmp(mode, "perf") && g_fill >= 0) {
        int rc = perf_fill(id.Description, (int)pp.BackBufferWidth, (int)pp.BackBufferHeight);
        if (!release_device()) {
            say_not_released("perf");
            return 4;
        }
        return rc ? rc : (g_focus_lost ? 5 : 0);
    }
    if (!strcmp(mode, "perf")) {
        IDirect3DTexture8 *tx = checker(64, 0xffff0000, 0xff0000ff);
        enum { N = 200 };
        static VT tri[N * 3];
        double t0, dt;
        int f;
        for (i = 0; i < N * 3; i++) {
            float x = (float)(20 + (i * 37) % (int)(pp.BackBufferWidth - 40));
            float y = (float)(20 + (i * 53) % (int)(pp.BackBufferHeight - 40));
            VT v = { x, y, 0.5f, 1, 0xffffffff, (float)(i % 3 == 1), (float)(i % 3 == 2) };
            tri[i] = v;
        }
        IDirect3DDevice8_SetTexture(g_dev, 0, (IDirect3DBaseTexture8 *)tx);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_COLOROP, D3DTOP_MODULATE);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MINFILTER, D3DTEXF_LINEAR);
        IDirect3DDevice8_SetTextureStageState(g_dev, 0, D3DTSS_MAGFILTER, D3DTEXF_LINEAR);
        IDirect3DDevice8_SetVertexShader(g_dev, FVF_T);
        t0 = now_s();
        for (f = 0; f < g_frames && !g_focus_lost; f++) {
            pump();
            IDirect3DDevice8_Clear(g_dev, 0, NULL, D3DCLEAR_TARGET, 0x00202060, 1.0f, 0);
            IDirect3DDevice8_BeginScene(g_dev);
            IDirect3DDevice8_DrawPrimitiveUP(g_dev, D3DPT_TRIANGLELIST, N, tri, sizeof tri[0]);
            IDirect3DDevice8_EndScene(g_dev);
            IDirect3DDevice8_Present(g_dev, NULL, NULL, NULL, NULL);
        }
        dt = now_s() - t0;
        js("{\"mode\":\"perf\",\"adapter\":\"%s\",\"frames\":%d,\"frames_run\":%d,"
           "\"tris_per_frame\":%d,\"fps\":%.1f,\"tris_s\":%.0f%s", id.Description, g_frames,
           f, N, dt > 0 ? f / dt : 0.0, dt > 0 ? f * N / dt : 0.0, focus_json());
        /* the numbers, flushed BEFORE the release - the step that can hang
         * the machine - with the FIFO as read before the run, "after":null
         * (review round 2: round 1 said them only after the release) ... */
        say("RESULT %s%s}", g_json, cmdfifo_json_held());
        if (!release_device()) {
            say_not_released("perf");       /* ... and, last, why the run failed */
            return 4;
        }
        /* ... and again once the device is gone, with the FIFO's "after":
         * the host reads the LAST RESULT */
        say("RESULT %s%s}", g_json, cmdfifo_json());
        return g_focus_lost ? 5 : 0;
    }

    js("{\"mode\":\"render\",\"adapter\":\"%s\",\"window\":\"%s\",\"fmt\":%u,\"zfmt\":%u,"
       "\"noz\":%d,\"checks\":[", id.Description, g_full ? "fullscreen" : "windowed", g_fmt,
       (unsigned)pp.AutoDepthStencilFormat, g_noz);
    {
        char list[512], *p, *save;
        strncpy(list, tests, sizeof list - 1);
        list[sizeof list - 1] = 0;
        /* a lost foreground ends the run: the tests left are not run */
        for (p = strtok_r(list, ",", &save); p && !g_focus_lost; p = strtok_r(NULL, ",", &save))
            run_test(p);
    }
    pump();                             /* a deactivation still queued is seen now */
    if (!release_device()) {
        js("],\"readback\":\"%s\",\"pass\":%d,\"fail\":%d,\"skipped\":%d,\"max_texture\":%lu%s%s}",
           g_readvia, g_pass, g_fail, g_skip, g_caps.MaxTextureWidth, focus_json(), cmdfifo_json());
        say("RESULT %s", g_json);       /* the checks as they stood ... */
        say_not_released("render");     /* ... and, last, why the run failed */
        return 4;
    }
    IDirect3D8_Release(d3d);
    /* the device is gone: the fifo test's last checks (G01), then the FIFO's
     * "after" into the RESULT */
    if (g_fifo_test)
        fifo_after_checks();
    js("],\"readback\":\"%s\",\"pass\":%d,\"fail\":%d,\"skipped\":%d,\"max_texture\":%lu%s%s}",
       g_readvia, g_pass, g_fail, g_skip, g_caps.MaxTextureWidth, focus_json(), cmdfifo_json());
    say("RESULT %s", g_json);
    return g_fail || g_focus_lost ? 1 : 0;
}
