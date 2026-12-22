/*
 * glidelab.c - a Glide 3 test program for the kernel driver: specific things,
 * measured, on any SLI/AA configuration, with no game in the way.
 *
 * Modes (one per run; the SLI/AA topology is SSTH3_SLI_AA_CONFIGURATION, set
 * in the registry and/or with --cfg, which sets it in-process):
 *
 *   fill     fill rate: `--layers` full-screen quads per frame (flat colour,
 *            no depth, no texture) for `--frames` frames, grFinish, timed with
 *            the performance counter -> Mpixel/s and fps. --blend adds alpha
 *            blending, which READS the colour buffer: the memory-bandwidth
 *            variant (what scanout at a higher refresh takes away).
 *            (2026-12-04) the cases d3dprobe perf --fill measures on our D3D
 *            HAL, for Glide: --tex 1 a 256x256 RGB565 checker on TMU0
 *            (bilinear, WRAP, no mip levels, mapped 1:1, modulating the
 *            colour); --tex 2 a second checker on TMU1 combined into TMU0 (the
 *            chained case, one pixel a clock in Glide); --zt Z test LEQUAL +
 *            Z write with every layer passing, colour and depth cleared every
 *            frame; --point point sampling (with --tex 1|2). Fill options
 *            only: refused in any other mode. Where it differs from d3dprobe:
 *            the comment above fill_checker().
 *   bands    every scanline its own exact RGB565 value (dither off), read back
 *            through grLfbReadRegion - under SLI that read gathers each band
 *            from the chip that owns it - and compared line by line. Reports
 *            the bad lines grouped by owning chip, so "chip 2 drew nothing"
 *            or "the slaves are one band off" is a number. --origin lower
 *            repeats it with the lower-left origin (Y flipped per chip).
 *   cycle    open / draw / close `--cycles` times in one process: SLI set up
 *            and torn down again and again (the kernel's enable/disable path).
 *            At most GLIDELAB_MAX_CYCLES, whatever is asked: every open and
 *            every close is a monitor re-sync.
 *   tbuffer  (2026-10-07, for a person at the box, AA configs only) the T-buffer
 *            write mask: the LEFT half drawn once with every sample at 50%
 *            grey, the RIGHT half drawn sample by sample through
 *            grTBufferWriteMaskExt - even samples white, odd black, on black.
 *            When every sample reaches its own chip and buffer, the merged
 *            right half is the same grey as the left. 3dfx's routing tested
 *            !gc->sliCount, never true after an open, so on four chips 4x
 *            (cfg 7) comes out BLACK on the right and 8x (cfg 8) a darker
 *            grey; 2x with SLI (cfg 3) is routed right either way - the
 *            control. Fixed on the h5 fork branch tbuffer-slicount. No LFB
 *            read: the observer compares the halves.
 *   tris     (2026-12-20) what one triangle costs to SEND: the same tiny
 *            triangles as grDrawTriangle calls, GR_TRIANGLES lists (the ICD's
 *            way) and strips of N, timed to grFinish, kinds interleaved round
 *            by round. --tris-tex 0..2 / --tris-z 0|1 shape the vertex (RtCW's
 *            9 words by default), --tris-cull tests culling with none dropped,
 *            --tris-kinds picks the kinds. The comment above do_tris().
 *   overlap  (2026-12-22) how far the CPU gets ahead of the bus: tris's
 *            grDrawTriangle in groups of K, each group followed by S us of
 *            spin that touches registers only, timed against the triangles
 *            alone and the spin alone - the time hidden is the transfer the
 *            CPU's work overlapped. --ov-k / --ov-spin pick the cells;
 *            --tris-tex, --tris-z, --tris-rounds, --tris-batches apply. The
 *            comment above do_overlap().
 *   abandon  open, draw, and exit WITHOUT grSstWinClose/grGlideShutdown -
 *            what a crashed or force-killed game leaves; the kernel driver
 *            must put the desktop back and turn SLI off by itself. Run it,
 *            then anything else, and check the second run and the desktop.
 *   residue  (G03, d3d-plan M1.2; run by tools/residue_ab.py) the 3D state a
 *            Glide program leaves in the chip and the Direct3D HAL never
 *            writes, left ON PURPOSE for the Direct3D run after it
 *            (d3dprobe --tests residue) to find. --leave CLASS:
 *              fbi       an extended FBI combine of all-ZERO inputs
 *                        (grColorCombineExt / grAlphaCombineExt)
 *              tmu       extended combines of ZERO on both TMUs
 *                        (grTexColorCombineExt / grTexAlphaCombineExt)
 *              tmuconst  the TMU constant colour 0xffffffff
 *                        (grConstantColorValueExt) taken through the TMU
 *                        combine: chromaKey/chromaRange and combineMode bit 30
 *              stencil   stencil on, func NEVER, ref 0, masks ff, REPLACE x3
 *                        (stencilMode 01ffff00, stencilOp 222)
 *              all       fbi + tmuconst + stencil (tmu and tmuconst share the
 *                        TMU combineMode; tmuconst leaves more)
 *            One draw writes each (Glide validates its state lazily, at the
 *            next triangle), grFinish, then the CLEAN close - the only close:
 *            --close clean. `--close abandon` is REFUSED until G01 (the
 *            stale command FIFO guard) is proven on silicon - an abandoned
 *            session leaves its command FIFO on, which drops every Direct3D
 *            triangle, so the residue found would be the FIFO's. --bpp 16|32
 *            (default 32: the 24/8 aux buffer the stencil class needs) goes
 *            to Glide as FX_GLIDE_BPP before the DLL loads, and the depth the
 *            mode really opened at is read back: a session at another fails
 *            (rc 14) before anything is left. cfg 0 unless --cfg says
 *            otherwise; an AA configuration is refused (rc 2). No swap, no
 *            LFB read. The RESULT names the classes left.
 *
 * Every mode: every grSstWinOpen and grSstWinClose waits out vcr_pace.h's
 * floor (3 s, or `--pace MS` if longer - decimal, at most 30000, anything else
 * refused before anything switches) and the mode is held that long. A switch
 * the gate cannot pace (its lock held by a stuck tool, a stamp that never
 * stops moving) is not made: the run ends with a RESULT "error" naming why,
 * and a mode already up is left for the exit hold.
 *
 * The refresh: --refresh must be one of the HZ[] rates (refused otherwise,
 * before anything switches), it is handed to Glide as FX_GLIDE_REFRESH as well
 * as the grSstWinOpen code, and the rate the mode really opened at is read
 * back ("opened_hz"): a mode at any other rate is closed again, paced, and the
 * run fails - it is a rate no host gate checked.
 *
 * A window that loses the foreground while the board holds the mode
 * (DirectDraw gives the desktop back at that moment, unpaced) has that switch
 * recorded, ends the run through the paced close and says "focus_lost":true,
 * rather than let a re-activation switch in again.
 *
 * Every step is flushed to the log before the next (glideprobe's rule: when
 * the board wedges the box, the last line names the call). The final line is
 * `RESULT {json}`; the host reads the LAST one.
 *
 * --trace N (0-2) turns on our h5 Glide's own step trace (fork AA-TRACE:
 * FX_GLIDE_TRACE=N) into <log>.trace - each line flushed to the disk before
 * the hardware access it names, level 2 also waiting after every FIFO step
 * of the open until the chips have run it. That is what names the step
 * INSIDE grSstWinOpen / grLfbReadRegion a deep wedge froze on, where this
 * log can only name the call. For an AA open - by --cfg, or by what Glide
 * reads without it (effective_config) - it also sets FX_GLIDE_NO_SPLASH=1 and
 * FX_GLIDE_NO_PLUGIN=1: NO_SPLASH alone gates only grSplash(), and the
 * third-party plugin's init still drew through Glide inside the open.
 * --trace-cfg adds the fork's config-space dumps (FX_GLIDE_TRACE_CFG=1: 36
 * PCI_OP escapes per dump on the V5 6000); without it a level-1 trace adds
 * file writes only. A traced run is a diagnosis, not a benchmark: its RESULT
 * says "trace":N. A Glide that is not a traced build ignores it (the host
 * sees no trace header).
 *
 * An AA open is REFUSED (RESULT error, rc 13, before any window or mode) on a
 * Glide whose GR_EXTENSION lacks RETRO3DFX_SLIAA_GUARD: the fork commits that
 * add the guards were local-only, and a Glide built from origin before them
 * sent the request that froze .124 on cfg 1.
 *
 * --aa-jitter zero: FX_GLIDE_AA2_OFFSET_X0/X1/Y0/Y1 = -0.5 in this process
 *            only, so every chip's aaCtrl encodes to 0 (offset*16 + 8, masked,
 *            gpci.c) - the cfg 3 ghost A/B's render-side arm: the pair's
 *            samples then sit on the same point. Glide itself writes aaCtrl 0
 *            at every close. Never the registry: Glide reads its HKCU/HKLM
 *            keys too, and the value would reach every game.
 *
 * Two more of our Glide's opt-in settings, made where Glide reads them - the
 * process environment (glide_env), never the registry, before the DLL loads:
 *   --aa-lfb-read --i-am-at-the-box   RETRO_GLIDE_AA_LFB_READ=1: our Glide
 *            then lets a READ lock through in a multi-chip AA mode - the read
 *            that froze .124 on cfg 3 (fork SLIAA-GUARD, glfb.c). Refused
 *            (rc 2, before anything loads) without the confirmation; without
 *            the flag an INHERITED value is set to 0, so only this command
 *            line can opt in. RESULT "aa_lfb_read":1 when it did.
 *   --maplog PATH   RETRO_GLIDE_MAPLOG=PATH: our Glide appends every mapping
 *            it dereferences (base0, base1, the slaves' registers, with what
 *            VirtualQuery says) - the file is deleted first, one run one log.
 *
 * And one of every Glide's, the same way (2026-12-04), in every mode:
 *   --no2ppc FX_GLIDE_2PPC=-1: one pixel a clock. Without it "1" is PINNED
 *            (two a clock wherever Glide can), so a value a control panel left
 *            in the registry cannot turn a default row into a 1PPC one. "0" is
 *            NOT off: it is "Glide decides", on at every resolution here but
 *            1600x1200 (gsst.c). RESULT "no2ppc":0|1 is what was ASKED - a
 *            Glide not built from 3dfx's h5 source may read the value its own
 *            way - and "inherited_2ppc" names a value the box already held.
 *
 * And one that is not an option (2026-12-04, every run): FX_GLIDE_SWAPINTERVAL
 * is PINNED to -1, Glide's own default - "honour the interval each
 * grBufferSwap asks for" (gpci.c GLIDE_GETENV(.., -1L); gglide.c: a value
 * >= 0 OVERRIDES every swap). .124 carries FX_GLIDE_SWAPINTERVAL=1 in its
 * machine and user environment for the games, so fill's grBufferSwap(0)
 * waited for the retrace and every fill row came out as refresh/k (85 Hz:
 * 28.35, 21.26, 14.17, 12.15, 9.45 fps = 85/3, /4, /6, /7, /9) - a vsync
 * count, not a fill rate. With the pin fill runs unsynced and the modes that
 * swap with 1 keep their retrace; "inherited_swapinterval" names a value the
 * box held. (An AA open still swaps with 1: gglide.c forces it.)
 *
 * Glide is late-bound (any glide3x.dll: --dll), as in glideprobe.c.
 *
 * Build: make glidelab (Makefile; needs the Glide SDK headers, GLIDE_SDK=).
 */
#include <windows.h>
#include <io.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "glide.h"
#include "g3ext.h"          /* the Napalm extensions residue leaves state through */
#include "vcr_pace.h"
#define OV_SNPRINTF _snprintf       /* msvcrt's, as every other RESULT here is written */
#include "glidelab_ov.h"            /* overlap's arithmetic - the host tests compile it too */

/* 2 open/close pairs already exercise enable -> disable -> enable; the 10 this
 * used to default to were 20 re-syncs of .124's CRT ~0.3 s apart (2026-09-26) */
#define GLIDELAB_MAX_CYCLES 3
/* FX_GLIDE_TRACE levels the fork knows: 1 steps, 2 steps + a sync per step */
#define GLIDELAB_MAX_TRACE 2
/* fill --tex: 0 flat colour, 1 one texture (TMU0), 2 two (TMU1 into TMU0) */
#define GLIDELAB_MAX_TEX 2

/* residue (G03): the classes --leave names. `all` is every register group at
 * once: tmuconst rather than tmu - both set the TMU combineMode, and
 * tmuconst also loads the TMU constant colour (chromaKey / chromaRange) */
#define LEAVE_FBI       0x1u
#define LEAVE_TMU       0x2u
#define LEAVE_TMUCONST  0x4u
#define LEAVE_STENCIL   0x8u
#define LEAVE_ALL       (LEAVE_FBI | LEAVE_TMUCONST | LEAVE_STENCIL)
/* what the stencil class leaves (GPL h3defs.h: ref 7:0, mask 15:8, wmask
 * 23:16, enable 24, func 27:25 - NEVER is 0; the three ops at 3:0, 7:4,
 * 11:8 - REPLACE is 2): residue_ab.py reads these back after the close */
#define LEAVE_STENCIL_MODE 0x01ffff00u
#define LEAVE_STENCIL_OP   0x00000222u

static FILE *g_log;
static char  g_logpath[MAX_PATH] = "C:\\glidelab.log";
static char  g_tracepath[MAX_PATH + 8];         /* <log>.trace, --trace only */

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

/* ---- Glide, late-bound ------------------------------------------------------- */
static HMODULE g_dll;

static FARPROC sym(const char *name)
{
    char buf[128];
    FARPROC p = GetProcAddress(g_dll, name);
    int n;
    if (p)
        return p;
    _snprintf(buf, sizeof buf, "_%s", name);
    if ((p = GetProcAddress(g_dll, buf)))
        return p;
    for (n = 0; n <= 32; n += 4) {
        _snprintf(buf, sizeof buf, "%s@%d", name, n);
        if ((p = GetProcAddress(g_dll, buf)))
            return p;
        _snprintf(buf, sizeof buf, "_%s@%d", name, n);
        if ((p = GetProcAddress(g_dll, buf)))
            return p;
    }
    return NULL;
}

#define GFN(ret, name, args) static ret (__stdcall *p_##name) args;
GFN(void, grGlideInit, (void))
GFN(void, grGlideShutdown, (void))
GFN(void, grSstSelect, (int))
GFN(FxU32, grGet, (FxU32, FxU32, FxI32 *))
GFN(const char *, grGetString, (FxU32))
GFN(FxU32, grSstWinOpen, (FxU32, GrScreenResolution_t, GrScreenRefresh_t, GrColorFormat_t,
                          GrOriginLocation_t, int, int))
GFN(FxBool, grSstWinClose, (FxU32))
GFN(void, grBufferClear, (GrColor_t, GrAlpha_t, FxU32))
GFN(void, grBufferSwap, (FxU32))
GFN(void, grFinish, (void))
GFN(void, grVertexLayout, (FxU32, FxI32, FxU32))
GFN(void, grDrawTriangle, (const void *, const void *, const void *))
GFN(void, grDrawVertexArray, (FxU32, FxU32, void *))   /* tris only */
GFN(void, grColorCombine, (GrCombineFunction_t, GrCombineFactor_t, GrCombineLocal_t,
                           GrCombineOther_t, FxBool))
GFN(void, grAlphaCombine, (GrCombineFunction_t, GrCombineFactor_t, GrCombineLocal_t,
                           GrCombineOther_t, FxBool))
GFN(void, grConstantColorValue, (GrColor_t))
GFN(void, grDitherMode, (GrDitherMode_t))
GFN(void, grAlphaBlendFunction, (GrAlphaBlendFnc_t, GrAlphaBlendFnc_t, GrAlphaBlendFnc_t,
                                 GrAlphaBlendFnc_t))
GFN(void, grDepthBufferMode, (GrDepthBufferMode_t))
GFN(void, grDepthBufferFunction, (GrCmpFnc_t))     /* fill --zt only */
GFN(void, grDepthMask, (FxBool))
GFN(void, grCullMode, (GrCullMode_t))
GFN(void, grSstOrigin, (GrOriginLocation_t))
GFN(FxBool, grLfbReadRegion, (GrBuffer_t, FxU32, FxU32, FxU32, FxU32, FxU32, void *))
/* texmem only (optional at bind time) */
GFN(FxU32, grTexMinAddress, (GrChipID_t))
GFN(FxU32, grTexMaxAddress, (GrChipID_t))
GFN(FxU32, grTexTextureMemRequired, (FxU32, GrTexInfo *))
GFN(void, grTexDownloadMipMap, (GrChipID_t, FxU32, FxU32, GrTexInfo *))
GFN(void, grTexSource, (GrChipID_t, FxU32, FxU32, GrTexInfo *))
GFN(void, grTexCombine, (GrChipID_t, GrCombineFunction_t, GrCombineFactor_t, GrCombineFunction_t,
                         GrCombineFactor_t, FxBool, FxBool))
GFN(void, grTexFilterMode, (GrChipID_t, GrTextureFilterMode_t, GrTextureFilterMode_t))
GFN(void, grTexMipMapMode, (GrChipID_t, GrMipMapMode_t, FxBool))
GFN(void, grTexClampMode, (GrChipID_t, GrTextureClampMode_t, GrTextureClampMode_t))
/* tbuffer and residue: Glide extensions are looked up through grGetProcAddress */
GFN(GrProc, grGetProcAddress, (char *))
/* residue only (optional at bind time): GR_STENCIL_MODE_EXT is turned on with
 * the core grEnable */
GFN(void, grEnable, (GrEnableMode_t))

static int bind_glide(void)
{
#define B(name) p_##name = (void *)sym(#name)
    B(grGlideInit); B(grGlideShutdown); B(grSstSelect); B(grGet); B(grGetString);
    B(grSstWinOpen); B(grSstWinClose); B(grBufferClear); B(grBufferSwap); B(grFinish);
    B(grVertexLayout); B(grDrawTriangle); B(grColorCombine); B(grAlphaCombine);
    B(grConstantColorValue); B(grDitherMode); B(grAlphaBlendFunction);
    B(grDepthBufferMode); B(grDepthMask); B(grCullMode); B(grSstOrigin); B(grLfbReadRegion);
    B(grDepthBufferFunction);
    B(grTexMinAddress); B(grTexMaxAddress); B(grTexTextureMemRequired); B(grTexDownloadMipMap);
    B(grTexSource); B(grTexCombine); B(grTexFilterMode); B(grTexMipMapMode); B(grTexClampMode);
    B(grGetProcAddress); B(grEnable);
    B(grDrawVertexArray);
#undef B
    if (!p_grGlideInit || !p_grSstWinOpen || !p_grSstWinClose || !p_grDrawTriangle ||
        !p_grVertexLayout || !p_grColorCombine || !p_grConstantColorValue ||
        !p_grBufferSwap || !p_grBufferClear || !p_grFinish || !p_grLfbReadRegion) {
        say("FAIL: a required Glide entry point is missing");
        return 0;
    }
    return 1;
}

/* ---- window (grSstWinOpen with hWnd 0 hangs - see glideprobe.c) --------------- */
static int g_held;              /* a context holds (or may hold) a fullscreen mode */
static int g_focus_lost;        /* ... and the window lost the foreground meanwhile */

static LRESULT CALLBACK wndproc(HWND h, UINT m, WPARAM w, LPARAM l)
{
    if (m == WM_CLOSE)
        return 0;
    /* Deactivated while the board holds the mode: DirectDraw's hook on this
     * window (Glide takes the screen through it) gives the desktop back right
     * now - a switch the gate did not pace. Record it, and end the run:
     * carrying on until something re-activates the window would switch the
     * mode back in, unpaced too. */
    if (m == WM_ACTIVATEAPP && !w && g_held) {
        vcr_pace_mark();
        g_focus_lost = 1;
    }
    return DefWindowProcA(h, m, w, l);
}

/* Once the foreground is lost, nothing more is dispatched: a re-activation
 * still queued would have DirectDraw switch the mode back in, unpaced, and
 * the run is ending anyway. */
static void pump(void)
{
    MSG msg;
    while (!g_focus_lost && PeekMessageA(&msg, NULL, 0, 0, PM_REMOVE)) {
        TranslateMessage(&msg);
        DispatchMessageA(&msg);
    }
}

static HWND make_window(int w, int h)
{
    WNDCLASSA wc;
    HWND hwnd;
    memset(&wc, 0, sizeof wc);
    wc.lpfnWndProc = wndproc;
    wc.hInstance = GetModuleHandleA(NULL);
    wc.hbrBackground = (HBRUSH)GetStockObject(BLACK_BRUSH);
    wc.lpszClassName = "glidelab";
    RegisterClassA(&wc);
    hwnd = CreateWindowExA(WS_EX_TOPMOST, "glidelab", "glidelab", WS_POPUP | WS_VISIBLE,
                           0, 0, w, h, NULL, NULL, wc.hInstance, NULL);
    if (hwnd) {
        ShowWindow(hwnd, SW_SHOW);
        SetForegroundWindow(hwnd);
        pump();
    }
    return hwnd;
}

/* ---- options ----------------------------------------------------------------------- */
static struct {
    const char *mode, *dll, *res;
    int w, h, hz, cfg, frames, layers, blend, cycles, lower, trace, trace_cfg;
} O = { "fill", "glide3x.dll", "640x480", 640, 480, 60, -1, 200, 4, 0, 2, 0, 0, 0 };
/* Glide environment pass-throughs (kept out of O, whose layout the host tests
 * pin): --aa-lfb-read, its --i-am-at-the-box, --maplog PATH */
static int         g_aa_lfb_read, g_at_box;
static int         g_aa_jitter_zero;    /* --aa-jitter zero */
static const char *g_maplog;
/* fill's textured and Z cases (--tex 0..2, --zt, --point) and --no2ppc
 * (2026-12-04): out of O for the same reason */
static int         g_fill_tex, g_fill_zt, g_fill_point;
static int         g_no2ppc;
static char        g_2ppc_was[40];      /* FX_GLIDE_2PPC as inherited, JSON-escaped; "" = none */
static char        g_swap_was[40];      /* FX_GLIDE_SWAPINTERVAL as inherited, likewise */
/* residue's own options (also outside O): --leave, --close, --bpp as given,
 * and what residue_args made of them */
static const char *g_leave_arg, *g_close_arg, *g_bpp_arg;
static unsigned    g_leave;             /* LEAVE_* */
static int         g_bpp;               /* 16 or 32: residue's FX_GLIDE_BPP */
/* tris's own options (2026-12-20), outside O as well: --tris-tex 0..2,
 * --tris-z 0|1, --tris-cull, --tris-rounds N, --tris-batches N, --tris-kinds
 * LIST. g_tris = one was given (refused in any other mode); g_tris_bad = the
 * refusal, made before anything loads */
static int         g_tris, g_tris_tex = 2, g_tris_z = 1, g_tris_cull;
static int         g_tris_rounds = 5, g_tris_batches = 100;
static const char *g_tris_kinds = "tri,list,strip2,strip4,strip8,strip16,strip64";
static const char *g_tris_bad;
/* overlap's own options (2026-12-22), outside O as well: --ov-k LIST and --ov-spin LIST
 * as given - the argv loop only stores them, glidelab_ov.h parses them after it (a list
 * that is not one is refused there, before anything loads). g_ov = one was given
 * (refused in any other mode); g_tris_only = --tris-cull or --tris-kinds, the two tris
 * options overlap does not take (the other four shape its vertex and its rounds) */
static int         g_ov, g_tris_only;
static const char *g_ov_k_arg = "1,2,4,8,16,32", *g_ov_spin_arg = "0,0.5,1,2,4";
static int         g_ov_k[OV_MAX_LIST], g_ov_nk;
static unsigned    g_ov_s[OV_MAX_LIST];
static int         g_ov_ns;

/* SSTH3_SLI_AA_CONFIGURATION values that turn anti-aliasing on (Glide's
 * gpci.c: 1 = 2-sample on one chip, 3/6 = 2-sample, 4/7 = 4-sample, 8 =
 * 8-sample). 0/2/5 are single chip / SLI without AA; -1 = not given. */
static int aa_config(int cfg)
{
    return cfg == 1 || cfg == 3 || cfg == 4 || cfg == 6 || cfg == 7 || cfg == 8;
}

/* s as the inside of a JSON string: a registry key or a DLL path is full of
 * backslashes, and a RESULT the host cannot parse reads as "unparsable" */
static const char *json_esc(char *dst, size_t n, const char *s)
{
    size_t o = 0;
    for (; s && *s && o + 2 < n; s++) {
        if (*s == '\\' || *s == '"')
            dst[o++] = '\\';
        dst[o++] = ((unsigned char)*s < 0x20) ? ' ' : *s;
    }
    dst[o] = 0;
    return dst;
}

/* 1 = the Glide says it carries the fork's SLIAA-GUARD (GR_EXTENSION, space-
 * delimited as Glide lists it): it refuses an SLI/AA request no kernel can
 * program and honours the kernel's refusal. A Glide without it - the fork
 * before 631221b, which is what build-stack.sh builds from origin until the
 * fork is pushed - sent cfg 1's {4 chips, no SLI, 2-sample AA} and froze .124
 * on two kernels. An AA open is refused without it. */
static int glide_guarded(const char *ext)
{
    return ext != NULL && strstr(ext, " RETRO3DFX_SLIAA_GUARD ") != NULL;
}

/* ---- the SLI/AA configuration Glide will really open ------------------------
 * --cfg sets SSTH3_SLI_AA_CONFIGURATION in-process. Without it Glide takes its
 * own chain - our fork's hwcGetenv() on NT 5.x (minihwc.c): the process
 * environment, then HKCU, then HKLM under getRegPath()'s key (Services\3dfxvs\
 * Device0\glide when Services\3dfxvs\Device0 exists, else Services\banshee\
 * Device0\glide), REG_SZ only - and FX_GLIDE_AA_SAMPLE, through the same
 * chain, overrides the sample count (gpci.c). The same lookups here, so what
 * glidelab decides for an AA open (the splash plugin, the guard) follows what
 * Glide will open, not only what --cfg said. */
#define GLIDE_KEY_3DFXVS  "SYSTEM\\CurrentControlSet\\Services\\3dfxvs\\Device0"
#define GLIDE_KEY_BANSHEE "SYSTEM\\CurrentControlSet\\Services\\banshee\\Device0\\glide"

static int reg_sz(HKEY root, const char *key, const char *name, char *val, DWORD vlen)
{
    HKEY h;
    DWORD type = 0, n = vlen - 1;
    LONG rc;
    if (RegOpenKeyExA(root, key, 0, KEY_READ, &h) != ERROR_SUCCESS)
        return 0;
    rc = RegQueryValueExA(h, name, NULL, &type, (BYTE *)val, &n);
    RegCloseKey(h);
    if (rc != ERROR_SUCCESS || type != REG_SZ)
        return 0;
    val[n < vlen ? n : vlen - 1] = 0;
    return 1;
}

/* 1 = found; val = its text, src = where (for the step log) */
static int glide_setting(const char *name, char *val, DWORD vlen, char *src, size_t slen)
{
    const char *e = getenv(name);
    char key[128];
    HKEY h;
    if (e) {
        _snprintf(val, vlen, "%s", e);
        val[vlen - 1] = 0;
        _snprintf(src, slen, "environment");
    } else {
        if (RegOpenKeyExA(HKEY_LOCAL_MACHINE, GLIDE_KEY_3DFXVS, 0, KEY_READ, &h) == ERROR_SUCCESS) {
            RegCloseKey(h);
            _snprintf(key, sizeof key, "%s\\glide", GLIDE_KEY_3DFXVS);
        } else {
            _snprintf(key, sizeof key, "%s", GLIDE_KEY_BANSHEE);
        }
        key[sizeof key - 1] = 0;
        if (reg_sz(HKEY_CURRENT_USER, key, name, val, vlen))
            _snprintf(src, slen, "HKCU\\%s", key);
        else if (reg_sz(HKEY_LOCAL_MACHINE, key, name, val, vlen))
            _snprintf(src, slen, "HKLM\\%s", key);
        else
            return 0;
    }
    src[slen - 1] = 0;
    return 1;
}

/* the configuration Glide will open, and whether it anti-aliases; *why says
 * where each came from */
static int g_eff_cfg = 2, g_eff_aa;
static int g_eff_samples = 1;       /* AA samples per pixel (tbuffer) */
static char g_eff_why[400];

static void effective_config(void)
{
    char v[64], src[180], asrc[180];
    int aa_set = 0, aa_samples = 0;
    if (O.cfg >= 0) {
        g_eff_cfg = O.cfg;
        _snprintf(src, sizeof src, "--cfg");
    } else if (glide_setting("SSTH3_SLI_AA_CONFIGURATION", v, sizeof v, src, sizeof src)) {
        g_eff_cfg = atoi(v);
    } else {
        g_eff_cfg = 2;                              /* GLIDE_GETENV(..., 2L) */
        _snprintf(src, sizeof src, "Glide's default");
    }
    src[sizeof src - 1] = 0;
    if (glide_setting("FX_GLIDE_AA_SAMPLE", v, sizeof v, asrc, sizeof asrc)) {
        aa_set = 1;
        aa_samples = atoi(v);
    }
    g_eff_aa = aa_set ? aa_samples > 1 : aa_config(g_eff_cfg);
    /* gpci.c: 1/3/6 = 2-sample, 4/7 = 4-sample, 8 = 8-sample */
    g_eff_samples = aa_set ? aa_samples
                  : (g_eff_cfg == 1 || g_eff_cfg == 3 || g_eff_cfg == 6) ? 2
                  : (g_eff_cfg == 4 || g_eff_cfg == 7) ? 4 : g_eff_cfg == 8 ? 8 : 1;
    _snprintf(g_eff_why, sizeof g_eff_why, "cfg %d from %s%s%s%s -> %s", g_eff_cfg, src,
              aa_set ? ", FX_GLIDE_AA_SAMPLE=" : "", aa_set ? v : "",
              aa_set ? " overrides the samples" : "", g_eff_aa ? "AA" : "no AA");
    g_eff_why[sizeof g_eff_why - 1] = 0;
}

/* RETRO_GLIDE_AA_LFB_READ for our Glide (fork glfb.c: a READ lock in a
 * multi-chip AA mode is let through only for exactly "1", read from the
 * process environment). asked = --aa-lfb-read, at_box = --i-am-at-the-box,
 * inherited = the value glidelab started with. -> -1 refused (asked without
 * the confirmation); 0 and *value = what to set, or NULL = leave it: "1" only
 * when asked AND confirmed, "0" over any inherited value otherwise - so no
 * environment left on the box can opt a glidelab run in. */
static int aa_lfb_read_env(int asked, int at_box, const char *inherited, const char **value)
{
    *value = NULL;
    if (asked && !at_box)
        return -1;
    if (asked)
        *value = "1";
    else if (inherited && *inherited)
        *value = "0";
    return 0;
}

/* --trace's value: decimal 0..GLIDELAB_MAX_TRACE, nothing else */
static int parse_trace(const char *v, int *out)
{
    if (!v || v[0] < '0' || v[0] > '0' + GLIDELAB_MAX_TRACE || v[1])
        return 0;
    *out = v[0] - '0';
    return 1;
}

/* fill --tex's value: decimal 0..GLIDELAB_MAX_TEX, nothing else */
static int parse_tex(const char *v, int *out)
{
    if (!v || v[0] < '0' || v[0] > '0' + GLIDELAB_MAX_TEX || v[1])
        return 0;
    *out = v[0] - '0';
    return 1;
}

/* tris --tris-rounds / --tris-batches: decimal 1..max, nothing else; *out
 * untouched when refused */
static int tris_count(const char *v, long max, int *out)
{
    char *end = NULL;
    long n = v ? strtol(v, &end, 10) : 0;
    if (!v || !*v || *end || n < 1 || n > max)
        return 0;
    *out = (int)n;
    return 1;
}

/* residue's depth (G03): the depth the run really has - the opened mode's
 * bpp, else the depth buffer's bits when they name one (16 or 32), else 0 =
 * unknown - and whether it is the one asked. A Glide that ignores
 * FX_GLIDE_BPP leaves the stencil class at 16 bpp while the run claims 32,
 * the confound hw-41 S2 showed (16 vs 32 bpp), so a known depth that is not
 * the asked one is refused (rc 14) before anything is drawn; an unknown one
 * passes - absent data never refuses. -> 1 = draw, 0 = refuse; *known_out. */
static int residue_depth_ok(int asked, int opened_bpp, int depth_bits, int *known_out)
{
    int known = opened_bpp ? opened_bpp : (depth_bits == 16 || depth_bits == 32) ? depth_bits : 0;
    if (known_out)
        *known_out = known;
    return !(known && known != asked);
}

/* residue's options (G03): --leave CLASS is required; --close is clean (the
 * default) - abandon is refused until G01, the stale command FIFO guard, is
 * proven on silicon: an abandoned session leaves Glide's command FIFO on, and
 * over it every Direct3D triangle is dropped, so the residue found would be
 * the FIFO's, not the class's; --bpp is 32 (the default: the 24/8 aux buffer
 * the stencil class needs) or 16. Any of them with another mode is refused.
 * residue = the mode is residue. -> 0 with *leave_out / *bpp_out (0 / 0 for
 * another mode), or -1 with *why - fixed text, safe inside a JSON string */
static int residue_args(int residue, const char *leave, const char *close_, const char *bpp,
                        unsigned *leave_out, int *bpp_out, const char **why)
{
    *leave_out = 0;
    *bpp_out = 0;
    *why = NULL;
    if (!residue) {
        if (leave || close_ || bpp) {
            *why = "--leave, --close and --bpp belong to the residue mode";
            return -1;
        }
        return 0;
    }
    if (!leave) {
        *why = "residue needs --leave fbi|tmu|tmuconst|stencil|all";
        return -1;
    }
    if (!strcmp(leave, "fbi"))
        *leave_out = LEAVE_FBI;
    else if (!strcmp(leave, "tmu"))
        *leave_out = LEAVE_TMU;
    else if (!strcmp(leave, "tmuconst"))
        *leave_out = LEAVE_TMUCONST;
    else if (!strcmp(leave, "stencil"))
        *leave_out = LEAVE_STENCIL;
    else if (!strcmp(leave, "all"))
        *leave_out = LEAVE_ALL;
    else {
        *why = "--leave: one of fbi, tmu, tmuconst, stencil, all";
        return -1;
    }
    if (close_ && !strcmp(close_, "abandon")) {
        *leave_out = 0;
        *why = "--close abandon REFUSED until G01 (the stale command FIFO guard) is proven on "
               "silicon: an abandoned session leaves the command FIFO on, which drops every "
               "Direct3D triangle - the residue found would be the FIFO's";
        return -1;
    }
    if (close_ && strcmp(close_, "clean")) {
        *leave_out = 0;
        *why = "--close: clean (abandon is refused until G01 is proven on silicon)";
        return -1;
    }
    if (!bpp || !strcmp(bpp, "32")) {
        *bpp_out = 32;
    } else if (!strcmp(bpp, "16")) {
        *bpp_out = 16;
    } else {
        *leave_out = 0;
        *why = "--bpp: 16 or 32";
        return -1;
    }
    return 0;
}

/* the classes in `leave` as the inside of a JSON array, in the order the run
 * leaves them (the TMU draw first, then the FBI and stencil draw) */
static const char *leave_names(unsigned leave, char *buf, size_t n)
{
    static const struct { unsigned bit; const char *name; } C[4] = {
        { LEAVE_TMU, "tmu" }, { LEAVE_TMUCONST, "tmuconst" }, { LEAVE_FBI, "fbi" },
        { LEAVE_STENCIL, "stencil" } };
    size_t o = 0;
    int k;
    buf[0] = 0;
    for (k = 0; k < 4; k++) {
        if (!(leave & C[k].bit) || o + strlen(C[k].name) + 4 > n)
            continue;
        o += (size_t)_snprintf(buf + o, n - o, "%s\"%s\"", o ? "," : "", C[k].name);
    }
    buf[n - 1] = 0;
    return buf;
}

static const struct { const char *name; int code; } RES[] = {
    { "640x480", GR_RESOLUTION_640x480 },   { "800x600", GR_RESOLUTION_800x600 },
    { "1024x768", GR_RESOLUTION_1024x768 }, { "1280x960", GR_RESOLUTION_1280x960 },
    { "1280x1024", GR_RESOLUTION_1280x1024 }, { "1600x1200", GR_RESOLUTION_1600x1200 },
    { NULL, 0 }
};
static const struct { int hz, code; } HZ[] = {
    { 60, GR_REFRESH_60Hz }, { 70, GR_REFRESH_70Hz }, { 72, GR_REFRESH_72Hz },
    { 75, GR_REFRESH_75Hz }, { 85, GR_REFRESH_85Hz }, { 100, GR_REFRESH_100Hz },
    { 120, GR_REFRESH_120Hz }, { 0, 0 }
};

typedef struct { float x, y; } vtx;

static void quad(float x0, float y0, float x1, float y1)
{
    vtx a = { x0, y0 }, b = { x1, y0 }, c = { x1, y1 }, d = { x0, y1 };
    p_grDrawTriangle(&a, &b, &c);
    p_grDrawTriangle(&a, &c, &d);
}

static void flat_state(void)
{
    p_grVertexLayout(GR_PARAM_XY, 0, GR_PARAM_ENABLE);
    p_grColorCombine(GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE,
                     GR_COMBINE_LOCAL_CONSTANT, GR_COMBINE_OTHER_NONE, FXFALSE);
    if (p_grAlphaCombine)
        p_grAlphaCombine(GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE,
                         GR_COMBINE_LOCAL_CONSTANT, GR_COMBINE_OTHER_NONE, FXFALSE);
    if (p_grDepthBufferMode)
        p_grDepthBufferMode(GR_DEPTHBUFFER_DISABLE);
    if (p_grDepthMask)
        p_grDepthMask(FXFALSE);
    if (p_grCullMode)
        p_grCullMode(GR_CULL_DISABLE);
    if (p_grDitherMode)
        p_grDitherMode(GR_DITHER_DISABLE);
    if (p_grAlphaBlendFunction)
        p_grAlphaBlendFunction(GR_BLEND_ONE, GR_BLEND_ZERO, GR_BLEND_ONE, GR_BLEND_ZERO);
}

static double now_s(void)
{
    LARGE_INTEGER f, t;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&t);
    return (double)t.QuadPart / (double)f.QuadPart;
}

/* ---- the pace (vcr_pace.h) ------------------------------------------------------------
 * Glide takes the screen with DirectDraw SetDisplayMode and gives it back with
 * RestoreDisplayMode, so every grSstWinOpen and every grSstWinClose is a
 * monitor re-sync - on 2026-09-26 a sweep re-synced .124's CRT ~250 times at
 * two a second. Every open and close goes through the gate, in every mode. */
static double g_paced_s;        /* spent waiting out the floor: not the board's time */
static int    g_opened_hz;      /* the refresh the last open really set, 0 = none read */

/* 1 = switch; 0 = vcr_pace.h refused (g_vcr_pace_why) and nothing may switch */
static int pace_before(void)
{
    double t = now_s();
    int go = vcr_pace_before_switch();
    g_paced_s += now_s() - t;
    return go;
}

/* A setting for Glide, where Glide will SEE it. Its hwcGetenv() calls the C
 * runtime's getenv(), which reads msvcrt's own copy of the environment taken
 * when the process started - SetEnvironmentVariableA does not reach it. So
 * every glidelab --cfg / --refresh set that way was invisible, and Glide
 * fell through to the registry: on .124 the vendor's control panel had left
 * FX_GLIDE_REFRESH=75 and SSTH3_SLI_AA_CONFIGURATION=5 under
 * Services\3dfxvs\Device0\glide, so a "cfg 0 at 60 Hz" run opened cfg 5 at
 * 75 Hz (caught by the opened_hz read-back, 2026-09-26). _putenv updates
 * msvcrt's copy - glidelab and our mingw Glide share msvcrt.dll - and the
 * Win32 block is set too for anything that asks the OS. */
static int glide_env(const char *name, const char *value)
{
    /* a path goes through here too (FX_GLIDE_TRACE_FILE): a truncated one
     * would send Glide's trace somewhere nobody looks - refused instead */
    char kv[MAX_PATH + 64];
    int n = _snprintf(kv, sizeof kv, "%s=%s", name, value);
    if (n < 0 || n >= (int)sizeof kv) {
        say("glide_env: %s is too long - NOT set", name);
        return 0;
    }
    SetEnvironmentVariableA(name, value);
    _putenv(kv);
    return 1;
}

/* The refresh the mode really opened at. FX_GLIDE_REFRESH and the HZ[] code
 * ask; the driver answers. */
static int current_hz(void)
{
    DEVMODEA dm;
    memset(&dm, 0, sizeof dm);
    dm.dmSize = sizeof dm;
    if (!EnumDisplaySettingsA(NULL, ENUM_CURRENT_SETTINGS, &dm))
        return 0;
    return (int)dm.dmDisplayFrequency;
}

/* The depth the mode really opened at (residue): Glide sets a 32 bpp
 * DirectDraw mode for a 32-bit pixel format and a 16 bpp one otherwise.
 * 0 = not read. */
static int current_bpp(void)
{
    DEVMODEA dm;
    memset(&dm, 0, sizeof dm);
    dm.dmSize = sizeof dm;
    if (!EnumDisplaySettingsA(NULL, ENUM_CURRENT_SETTINGS, &dm))
        return 0;
    return (int)dm.dmBitsPerPel;
}

/* 0 with g_vcr_pace_why set: the gate refused and nothing was switched;
 * 0 without it: Glide refused (after a switch that may have been made) */
static FxU32 open_board(HWND hwnd, int rescode, int hzcode)
{
    FxU32 ctx;
    say("step: grSstWinOpen %s %dHz origin %s", O.res, O.hz, O.lower ? "lower" : "upper");
    pump();
    if (!pace_before()) {
        say("  -> not opened: %s", g_vcr_pace_why);
        return 0;
    }
    ctx = p_grSstWinOpen((FxU32)(uintptr_t)hwnd, (GrScreenResolution_t)rescode,
                         (GrScreenRefresh_t)hzcode, GR_COLORFORMAT_ARGB,
                         O.lower ? GR_ORIGIN_LOWER_LEFT : GR_ORIGIN_UPPER_LEFT, 2, 1);
    /* even when refused: the refusal can come after Glide has set the mode,
     * i.e. after a re-sync, and may leave that mode set until shutdown or
     * exit. Counting it costs a failed run only the hold. */
    vcr_pace_after_switch();
    g_held = 1;
    pump();
    g_opened_hz = ctx ? current_hz() : 0;
    say("  -> context 0x%lx, %d Hz", (unsigned long)ctx, g_opened_hz);
    return ctx;
}

/* 1 = the opened mode is at the refresh asked for. Glide can quietly open at
 * another (a registry override, a rate the driver moved): the host gate
 * checked O.hz, not that one. */
static int refresh_ok(void)
{
    /* 0 / 1 is XP's "hardware default" answer, not a rate: unknown is not a
     * mismatch (unmeasured whether a Glide session on silicon reports one);
     * the host's lab_halt reads it the same way */
    if (g_opened_hz == O.hz || g_opened_hz == 0 || g_opened_hz == 1)
        return 1;
    say("  opened at %d Hz, not the %d Hz asked: closing it", g_opened_hz, O.hz);
    return 0;
}

/* 0 = the gate refused the switch out: NOT closed - grSstWinClose would give
 * the mode back unpaced - and left for the exit hold */
static int close_board(FxU32 ctx)
{
    if (!pace_before())             /* the hold: a short run still sits the floor */
        return 0;
    g_held = 0;                     /* a deactivation from here on is ours */
    p_grSstWinClose(ctx);
    vcr_pace_after_restore();
    return 1;
}

/* grGlideShutdown closes a context still open, and a refused open may have
 * left its mode set: while one may be held, the shutdown is the switch out.
 * 0 = the gate refused it, and Glide is left for the exit (see close_board) */
static int shutdown_glide(void)
{
    int held = g_held;
    if (!p_grGlideShutdown)
        return 1;                   /* the exit is the switch out: atexit holds it */
    if (held && !pace_before())
        return 0;
    g_held = 0;
    p_grGlideShutdown();
    if (held)
        vcr_pace_after_restore();
    return 1;
}

/* The switch out was refused by the gate: nothing more is switched - no
 * close, no shutdown, which would give the mode back unpaced - and a RESULT
 * of its own says so (the host reads the LAST one). Returning from main runs
 * the exit hold; glide3x's own DLL_PROCESS_DETACH gives the mode back after
 * it, inside the stamp the hold puts ahead. */
static int left_for_exit(const char *step)
{
    say("RESULT {\"mode\":\"%s\",\"error\":\"%s not made: %s - the mode is left for the exit"
        " hold\",\"opened_hz\":%d}", O.mode, step, g_vcr_pace_why, g_opened_hz);
    return 10;
}

/* ,"opened_hz":N,"focus_lost":... for a RESULT, with an "error" when the
 * focus was lost: the run was cut short, and its numbers are not a pass */
static const char *tail_json(void)
{
    static char buf[512];
    char tr[24] = "", was[64] = "", sw[72] = "";
    /* a traced run flushes the disk at every step: its numbers are a
     * diagnosis, not a benchmark, and the RESULT says so */
    if (O.trace > 0)
        _snprintf(tr, sizeof tr, ",\"trace\":%d", O.trace);
    tr[sizeof tr - 1] = 0;
    /* an FX_GLIDE_2PPC the box held before this run overrode it: a row
     * measured without glidelab's pin may have had that value */
    if (g_2ppc_was[0])
        _snprintf(was, sizeof was, ",\"inherited_2ppc\":\"%s\"", g_2ppc_was);
    was[sizeof was - 1] = 0;
    /* ... and an FX_GLIDE_SWAPINTERVAL: a fill row measured under it counted
     * retraces (refresh/k), not pixels */
    if (g_swap_was[0])
        _snprintf(sw, sizeof sw, ",\"inherited_swapinterval\":\"%s\"", g_swap_was);
    sw[sizeof sw - 1] = 0;
    /* ... as does a run that let multi-chip AA LFB reads through; "no2ppc"
     * in every mode: it is what this run asked Glide for */
    _snprintf(buf, sizeof buf, ",\"opened_hz\":%d%s%s%s,\"no2ppc\":%d%s%s%s", g_opened_hz, tr,
              g_aa_lfb_read ? ",\"aa_lfb_read\":1" : "",
              g_aa_jitter_zero ? ",\"aa_jitter\":\"zero\"" : "", g_no2ppc, was, sw,
              g_focus_lost ? ",\"focus_lost\":true,\"error\":\"the window lost the foreground"
                             " while the board held the mode - run ended\""
                           : ",\"focus_lost\":false");
    buf[sizeof buf - 1] = 0;
    return buf;
}

/* --trace: did the Glide open the trace file? A Glide that is not a traced
 * build ignores FX_GLIDE_TRACE; say so in the step log (the host checks the
 * file's header as well) */
static void trace_check(const char *when)
{
    WIN32_FILE_ATTRIBUTE_DATA fa;
    if (O.trace <= 0)
        return;
    if (GetFileAttributesExA(g_tracepath, GetFileExInfoStandard, &fa))
        say("trace: %s: %s is %lu bytes", when, g_tracepath, (unsigned long)fa.nFileSizeLow);
    else
        say("trace: %s: %s MISSING - this glide3x is not a traced build, or it could not "
            "open the file", when, g_tracepath);
}

static int chips_in_use(void)
{
    FxI32 v = 1;
    if (p_grGet && p_grGet(GR_NUM_FB, sizeof v, &v))
        return (int)v;
    return 1;
}

/* ---- fill: the textured and Z cases (2026-12-04) -------------------------------------
 * On the V5 6000 our D3D HAL (d3dprobe perf --fill: linear target, one pixel a
 * clock) measured 0.955 px/clk untextured, 0.452 with one texture and 0.236
 * with a texture and Z; Glide's untextured fill (tiled) reads 1.98. These cases
 * put Glide on the same work, with 2PPC and without (--no2ppc). They follow
 * d3dprobe.c perf_fill as closely as Glide allows - the checker, its colours
 * and its conversion are d3dprobe's checker(); filter, no mip levels, WRAP and
 * the combines are its stage states - and differ where Glide has to:
 *  - the colour the texture modulates is the CONSTANT colour, not an iterated
 *    diffuse (the flat rows measured that path): 0xffffffff, or 0x80ffffff with
 *    --blend - d3dprobe's diffuse values - and alpha is that constant's alpha,
 *    as d3dprobe's is the diffuse's;
 *  - the quad is Glide's window rectangle 0..w x 0..h with s = x, t = y (256 is
 *    one texture width in Glide's coordinates, so 1:1), not D3D's -0.5..w-0.5
 *    pixel centres: every pixel once either way. d3dprobe's --minify has no
 *    counterpart here;
 *  - the per-frame clear (d3dprobe: the colour every frame, Z as well with
 *    --zt) is made only with --zt, colour and Z, which it needs; the flat and
 *    texture-only cases keep the old rows' loop (no clear) and stay comparable
 *    with those - the HAL's rows for them carry one full-screen COLOUR clear a
 *    frame more (one pass of layers + 1 a frame);
 *  - depth is Glide's 16-bit z-buffer value (GR_PARAM_Z, 0..0xffff, cleared to
 *    0xffff; glidelab opens 16 bpp): d3dprobe's 0.9 - 0.8 (l+1)/(L+1) scaled to
 *    it, compare LEQUAL, so every pixel reads, passes and writes Z, as there.
 *    Glide names 0xffff the NEAREST z (fxglide.h SST1_ZDEPTHVALUE_NEAREST) and
 *    D3D's 1.0 is the farthest: the numbers, the compare and the work are
 *    d3dprobe's, only the name of the direction differs;
 *  - --tex 2 is TMU1's texel combined into TMU0's. Glide draws that at one
 *    pixel a clock whatever FX_GLIDE_2PPC says (distate.c: a TMU0 combine that
 *    needs TMU1 turns 2PPC off); one texture or none is two pixels a clock
 *    unless --no2ppc. */

/* d3dprobe's checker(): size x size, 8x8 cells of c0 and c1 (0xAARRGGBB), RGB565 */
static void fill_checker(unsigned short *t, int size, unsigned c0, unsigned c1)
{
    int x, y;
    for (y = 0; y < size; y++)
        for (x = 0; x < size; x++) {
            unsigned c = ((x >> 3) + (y >> 3)) & 1 ? c1 : c0;
            t[y * size + x] =
                (unsigned short)(((c >> 19 & 31) << 11) | ((c >> 10 & 63) << 5) | (c >> 3 & 31));
        }
}

/* layer l of `layers`: d3dprobe's z = 0.9 - 0.8 (l+1)/(L+1), on Glide's 16-bit
 * scale - every layer below the last and all inside (0, 0xffff), so LEQUAL
 * against the 0xffff clear passes every pixel of every layer */
static float fill_ooz(int l, int layers)
{
    return 65535.0f * (0.9f - 0.8f * (float)(l + 1) / (float)(layers + 1));
}

/* the cases' vertex: XY 0, Z 8 (--zt), Q 12 + ST0/ST1 16 (--tex) */
typedef struct { float x, y, ooz, oow, s, t; } fvtx;

static void fill_quad(float ooz)
{
    const float w = (float)O.w, h = (float)O.h;
    fvtx v0 = { 0, 0, ooz, 1.0f, 0, 0 }, v1 = { w, 0, ooz, 1.0f, w, 0 };
    fvtx v2 = { w, h, ooz, 1.0f, w, h }, v3 = { 0, h, ooz, 1.0f, 0, h };
    p_grDrawTriangle(&v0, &v1, &v2);
    p_grDrawTriangle(&v0, &v2, &v3);
}

/* Where a texture of `need` bytes (grTexTextureMemRequired) goes on a TMU.
 * tex_align: the first address at or above lo that is a multiple of need, so
 * the texture never straddles a 2 MB page (texmem). tex_slot: that address,
 * when need bytes from it still end at or below hi (grTexMaxAddress, the
 * largest valid START: a few bytes on the safe side). 0 = none - need 0 too:
 * the alignment divides by it, and fill's room check once stood AFTER that
 * division, so a Glide sizing the texture at nothing was an integer-divide
 * crash, not the refusal the check meant (review 2026-12-04). */
static int tex_align(FxU32 lo, FxU32 need, FxU32 *at)
{
    if (!need || lo > 0xffffffffu - (need - 1))
        return 0;
    *at = (lo + need - 1) / need * need;
    return 1;
}

static int tex_slot(FxU32 lo, FxU32 hi, FxU32 need, FxU32 *at)
{
    FxU32 a;
    if (!tex_align(lo, need, &a) || a > hi || hi - a < need)
        return 0;
    *at = a;
    return 1;
}

/* The texture and depth state of --tex / --zt, on top of flat_state(). 0, or
 * the exit code after a RESULT that says why not. */
static int fill_cases_state(void)
{
    static unsigned short tex[256 * 256];
    const GrTextureFilterMode_t filt = g_fill_point ? GR_TEXTUREFILTER_POINT_SAMPLED
                                                    : GR_TEXTUREFILTER_BILINEAR;
    GrTexInfo info;
    FxI32 ntmu = 1;
    int tmu;
    p_grVertexLayout(GR_PARAM_XY, 0, GR_PARAM_ENABLE);
    p_grVertexLayout(GR_PARAM_Z, 8, g_fill_zt ? GR_PARAM_ENABLE : GR_PARAM_DISABLE);
    p_grVertexLayout(GR_PARAM_Q, 12, g_fill_tex ? GR_PARAM_ENABLE : GR_PARAM_DISABLE);
    p_grVertexLayout(GR_PARAM_ST0, 16, g_fill_tex ? GR_PARAM_ENABLE : GR_PARAM_DISABLE);
    p_grVertexLayout(GR_PARAM_ST1, 16, g_fill_tex >= 2 ? GR_PARAM_ENABLE : GR_PARAM_DISABLE);
    if (g_fill_zt) {
        if (!p_grDepthBufferMode || !p_grDepthBufferFunction || !p_grDepthMask) {
            say("RESULT {\"mode\":\"fill\",\"error\":\"a depth entry point is missing\","
                "\"zt\":1%s}", tail_json());
            return 9;
        }
        /* before any clear: grBufferClear clears the depth buffer only while
         * it is on and written (gglide.c) */
        p_grDepthBufferMode(GR_DEPTHBUFFER_ZBUFFER);
        p_grDepthBufferFunction(GR_CMP_LEQUAL);
        p_grDepthMask(FXTRUE);
    }
    if (!g_fill_tex)
        return 0;
    if (!p_grTexMinAddress || !p_grTexMaxAddress || !p_grTexTextureMemRequired ||
        !p_grTexDownloadMipMap || !p_grTexSource || !p_grTexCombine || !p_grTexFilterMode ||
        !p_grTexMipMapMode || !p_grTexClampMode) {
        say("RESULT {\"mode\":\"fill\",\"error\":\"a texture entry point is missing\","
            "\"tex\":%d%s}", g_fill_tex, tail_json());
        return 9;
    }
    if (p_grGet)
        p_grGet(GR_NUM_TMU, sizeof ntmu, &ntmu);
    if (ntmu < g_fill_tex) {
        say("RESULT {\"mode\":\"fill\",\"error\":\"--tex %d needs %d TMUs and this Glide "
            "reports %d\",\"tex\":%d%s}", g_fill_tex, g_fill_tex, (int)ntmu, g_fill_tex,
            tail_json());
        return 9;
    }
    memset(&info, 0, sizeof info);
    info.smallLodLog2 = info.largeLodLog2 = GR_LOD_LOG2_256;      /* one level: no mips */
    info.aspectRatioLog2 = GR_ASPECT_LOG2_1x1;
    info.format = GR_TEXFMT_RGB_565;
    info.data = tex;
    for (tmu = 0; tmu < g_fill_tex; tmu++) {
        FxU32 need = p_grTexTextureMemRequired(GR_MIPMAPLEVELMASK_BOTH, &info);
        FxU32 lo = p_grTexMinAddress(tmu), hi = p_grTexMaxAddress(tmu), a = 0;
        if (!tex_slot(lo, hi, need, &a)) {
            say("RESULT {\"mode\":\"fill\",\"error\":\"no room for the checker on TMU %d "
                "(%08lx .. %08lx, %lu bytes)\",\"tex\":%d%s}", tmu, (unsigned long)lo,
                (unsigned long)hi, (unsigned long)need, g_fill_tex, tail_json());
            return 9;
        }
        /* d3dprobe perf_fill: t0 = checker(256, 0xffffffff, 0xff808080),
         *                     t1 = checker(256, 0xffc0c0c0, 0xff404040) */
        if (tmu == 0)
            fill_checker(tex, 256, 0xffffffffu, 0xff808080u);
        else
            fill_checker(tex, 256, 0xffc0c0c0u, 0xff404040u);
        p_grTexDownloadMipMap(tmu, a, GR_MIPMAPLEVELMASK_BOTH, &info);
        p_grTexSource(tmu, a, GR_MIPMAPLEVELMASK_BOTH, &info);
        p_grTexFilterMode(tmu, filt, filt);
        p_grTexMipMapMode(tmu, GR_MIPMAP_DISABLE, FXFALSE);
        p_grTexClampMode(tmu, GR_TEXTURECLAMP_WRAP, GR_TEXTURECLAMP_WRAP);
        say("  TMU %d: 256x256 RGB565 checker at %08lx, %s, WRAP, no mip levels", tmu,
            (unsigned long)a, g_fill_point ? "point-sampled" : "bilinear");
    }
    if (g_fill_tex >= 2) {
        /* d3dprobe stage 1, MODULATE(TEXTURE, CURRENT): TMU1 hands its texel
         * on, TMU0 scales it by its own (alpha: TMU0's own - the colour
         * combine below takes the constant's) */
        p_grTexCombine(GR_TMU1, GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE,
                       GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE, FXFALSE, FXFALSE);
        p_grTexCombine(GR_TMU0, GR_COMBINE_FUNCTION_SCALE_OTHER, GR_COMBINE_FACTOR_LOCAL,
                       GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE, FXFALSE, FXFALSE);
    } else {
        p_grTexCombine(GR_TMU0, GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE,
                       GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE, FXFALSE, FXFALSE);
    }
    /* d3dprobe stage 0, MODULATE(TEXTURE, DIFFUSE): the texel scaled by the
     * constant colour; alpha stays the constant's (flat_state) */
    p_grColorCombine(GR_COMBINE_FUNCTION_SCALE_OTHER, GR_COMBINE_FACTOR_LOCAL,
                     GR_COMBINE_LOCAL_CONSTANT, GR_COMBINE_OTHER_TEXTURE, FXFALSE);
    return 0;
}

/* ---- the modes ---------------------------------------------------------------------- */
static int do_fill(void)
{
    int f, l, rc;
    double t0, t;
    /* --tex / --zt draw the fvtx quad; the flat case keeps the old rows' vtx
     * quad and per-layer colour, command for command */
    const int cases = g_fill_tex || g_fill_zt;
    const GrColor_t texcol = O.blend ? 0x80ffffffu : 0xffffffffu;
    flat_state();
    if (O.blend && p_grAlphaBlendFunction)
        p_grAlphaBlendFunction(GR_BLEND_SRC_ALPHA, GR_BLEND_ONE_MINUS_SRC_ALPHA,
                               GR_BLEND_ONE, GR_BLEND_ZERO);
    if (cases && (rc = fill_cases_state()) != 0)
        return g_focus_lost ? 12 : rc;
    /* warm up */
    for (f = 0; f < 10 && !g_focus_lost; f++) {
        p_grBufferClear(0, 0, 0xffff);
        p_grConstantColorValue(g_fill_tex ? texcol : 0x80406080u);
        if (cases)
            fill_quad(fill_ooz(0, O.layers));
        else
            quad(0, 0, (float)O.w, (float)O.h);
        p_grBufferSwap(0);
        pump();
    }
    p_grFinish();
    say("fill: %d texture(s)%s, Z %s, blend %s, FX_GLIDE_2PPC=%s", g_fill_tex,
        !g_fill_tex ? "" : g_fill_point ? " point-sampled" : " bilinear",
        g_fill_zt ? "LEQUAL test + write, colour and depth cleared every frame" : "off",
        O.blend ? "on" : "off", g_no2ppc ? "-1 (one pixel a clock)" : "1");
    say("step: %d frames x %d layers%s", O.frames, O.layers, O.blend ? " (blended)" : "");
    t0 = now_s();
    for (f = 0; f < O.frames && !g_focus_lost; f++) {
        if (g_fill_zt)
            p_grBufferClear(0x00202060u, 0, 0xffff);     /* d3dprobe's clear: colour + Z */
        for (l = 0; l < O.layers; l++) {
            p_grConstantColorValue(g_fill_tex ? texcol :
                                   0x80000000u | ((f * 7 + l * 53) & 0xff) << 16 |
                                   ((l * 91) & 0xff) << 8 | (f & 0xff));
            if (cases)
                fill_quad(fill_ooz(l, O.layers));
            else
                quad(0, 0, (float)O.w, (float)O.h);
        }
        p_grBufferSwap(0);
        if ((f & 15) == 0)
            pump();
    }
    p_grFinish();
    t = now_s() - t0;
    pump();                         /* a deactivation still queued is seen now */
    say("RESULT {\"mode\":\"fill\",\"res\":\"%s\",\"cfg\":%d,\"chips\":%d,\"frames\":%d,"
        "\"frames_run\":%d,\"layers\":%d,\"blend\":%d,\"tex\":%d,\"zt\":%d,\"point\":%d,"
        "\"seconds\":%.4f,\"fps\":%.2f,\"mpix_s\":%.1f%s}",
        O.res, O.cfg, chips_in_use(), O.frames, f, O.layers, O.blend, g_fill_tex, g_fill_zt,
        g_fill_point, t, t > 0 ? f / t : 0.0,
        t > 0 ? (double)O.w * O.h * O.layers * f / t / 1e6 : 0.0, tail_json());
    return g_focus_lost ? 12 : 0;
}

/* texmem: every TMU's texture memory, min address to max, in 256x256 RGB565
 * textures of one solid colour each - ALL downloaded first, then each drawn
 * into its own 16x16 tile and read back. A texture base with an address bit
 * missing (the V5 6000's 256 MB mode puts texture memory above 32 MB a chip)
 * shows as a tile with ANOTHER slot's colour (it was overwritten) or garbage;
 * a clean run proves every 128 KB slot of the range is addressed as itself. */
typedef struct { float x, y, oow, s, t; } tvtx;

static unsigned slot_code(int tmu, int slot)
{
    unsigned v = (unsigned)(tmu * 4099 + slot) * 2654435761u;
    v = (v ^ (v >> 13)) & 0xffff;
    return v ? v : 0x1234;          /* never black - the cleared background */
}

static int do_texmem(void)
{
    enum { TW = 256, TS = 16 };
    static unsigned short tex[TW * TW];
    unsigned short *fb;
    GrTexInfo info;
    FxI32 ntmu = 1;
    int tmu, tiles_x = O.w / TS, tiles_y = O.h / TS, tiles = tiles_x * tiles_y;
    int total = 0, bad = 0, first_bad_tmu = -1, first_bad_slot = -1;
    unsigned first_bad_addr = 0, first_bad_got = 0, first_bad_want = 0, top = 0;
    char per[256];
    size_t pl = 0;
    if (!p_grTexMinAddress || !p_grTexMaxAddress || !p_grTexTextureMemRequired ||
        !p_grTexDownloadMipMap || !p_grTexSource || !p_grTexCombine) {
        say("RESULT {\"mode\":\"texmem\",\"error\":\"a texture entry point is missing\"}");
        return 9;
    }
    fb = (unsigned short *)malloc((size_t)O.w * O.h * 2);
    if (!fb)
        return 9;
    if (p_grGet)
        p_grGet(GR_NUM_TMU, sizeof ntmu, &ntmu);
    if (ntmu < 1 || ntmu > 2)
        ntmu = 1;
    memset(&info, 0, sizeof info);
    info.smallLodLog2 = info.largeLodLog2 = GR_LOD_LOG2_256;
    info.aspectRatioLog2 = GR_ASPECT_LOG2_1x1;
    info.format = GR_TEXFMT_RGB_565;
    info.data = tex;
    flat_state();
    p_grVertexLayout(GR_PARAM_XY, 0, GR_PARAM_ENABLE);
    p_grVertexLayout(GR_PARAM_Q, 8, GR_PARAM_ENABLE);
    p_grVertexLayout(GR_PARAM_ST0, 12, GR_PARAM_ENABLE);
    p_grVertexLayout(GR_PARAM_ST1, 12, GR_PARAM_ENABLE);
    p_grColorCombine(GR_COMBINE_FUNCTION_SCALE_OTHER, GR_COMBINE_FACTOR_ONE,
                     GR_COMBINE_LOCAL_NONE, GR_COMBINE_OTHER_TEXTURE, FXFALSE);
    per[0] = 0;
    for (tmu = 0; tmu < ntmu && !g_focus_lost; tmu++) {
        FxU32 lo = p_grTexMinAddress(tmu), hi = p_grTexMaxAddress(tmu);
        FxU32 need = p_grTexTextureMemRequired(GR_MIPMAPLEVELMASK_BOTH, &info), a;
        int n, i, x, y, tb = 0;
        FxU32 *addr;
        if (!tex_align(lo, need, &lo)) {             /* never across a 2 MB page */
            say("RESULT {\"mode\":\"texmem\",\"error\":\"TMU %d: a 256x256 texture is %lu bytes "
                "here - no slot can be laid out from %08lx\"%s}", tmu, (unsigned long)need,
                (unsigned long)lo, tail_json());
            free(fb);
            return 9;
        }
        n = hi > lo ? (int)((hi - lo) / need) : 0;
        if (n > tiles)
            n = tiles;
        addr = (FxU32 *)malloc(sizeof(FxU32) * (n ? n : 1));
        if (!addr)
            break;
        say("step: TMU %d texture memory %08lx .. %08lx: %d slots of %lu bytes", tmu,
            (unsigned long)p_grTexMinAddress(tmu), (unsigned long)hi, n, (unsigned long)need);
        /* 1. download every slot */
        for (i = 0; i < n; i++) {
            unsigned c = slot_code(tmu, i);
            for (x = 0; x < TW * TW; x++)
                tex[x] = (unsigned short)c;
            a = lo + (FxU32)i * need;
            addr[i] = a;
            p_grTexDownloadMipMap(tmu, a, GR_MIPMAPLEVELMASK_BOTH, &info);
            if (a + need > top)
                top = a + need;
            if ((i & 31) == 0)
                pump();
        }
        p_grFinish();
        say("step: TMU %d drawing %d tiles", tmu, n);
        /* 2. draw each slot into its tile: this TMU samples, the other passes */
        p_grBufferClear(0, 0, 0xffff);
        if (p_grTexFilterMode)
            p_grTexFilterMode(tmu, GR_TEXTUREFILTER_POINT_SAMPLED, GR_TEXTUREFILTER_POINT_SAMPLED);
        if (p_grTexMipMapMode)
            p_grTexMipMapMode(tmu, GR_MIPMAP_DISABLE, FXFALSE);
        if (p_grTexClampMode)
            p_grTexClampMode(tmu, GR_TEXTURECLAMP_CLAMP, GR_TEXTURECLAMP_CLAMP);
        p_grTexCombine(tmu, GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE,
                       GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE, FXFALSE, FXFALSE);
        if (tmu == 1)
            p_grTexCombine(GR_TMU0, GR_COMBINE_FUNCTION_SCALE_OTHER, GR_COMBINE_FACTOR_ONE,
                           GR_COMBINE_FUNCTION_SCALE_OTHER, GR_COMBINE_FACTOR_ONE, FXFALSE, FXFALSE);
        for (i = 0; i < n; i++) {
            float x0 = (float)((i % tiles_x) * TS), y0 = (float)((i / tiles_x) * TS);
            tvtx v0 = { x0, y0, 1.0f, 8.0f, 8.0f }, v1 = { x0 + TS, y0, 1.0f, 248.0f, 8.0f };
            tvtx v2 = { x0 + TS, y0 + TS, 1.0f, 248.0f, 248.0f };
            tvtx v3 = { x0, y0 + TS, 1.0f, 8.0f, 248.0f };
            p_grTexSource(tmu, addr[i], GR_MIPMAPLEVELMASK_BOTH, &info);
            if (tmu == 1)
                p_grTexSource(GR_TMU0, addr[0], GR_MIPMAPLEVELMASK_BOTH, &info);
            p_grDrawTriangle(&v0, &v1, &v2);
            p_grDrawTriangle(&v0, &v2, &v3);
        }
        p_grFinish();
        if (!p_grLfbReadRegion(GR_BUFFER_BACKBUFFER, 0, 0, O.w, O.h, O.w * 2, fb)) {
            say("RESULT {\"mode\":\"texmem\",\"error\":\"grLfbReadRegion refused\"}");
            free(addr);
            free(fb);
            return 6;
        }
        /* 3. every tile: 3 x 3 samples inside it */
        for (i = 0; i < n; i++) {
            int tx = (i % tiles_x) * TS, ty = (i / tiles_x) * TS, ok = 1;
            unsigned want = slot_code(tmu, i), got = 0;
            for (y = 4; y < TS && ok; y += 4)
                for (x = 4; x < TS && ok; x += 4) {
                    got = fb[(size_t)(ty + y) * O.w + tx + x];
                    if (got != want)
                        ok = 0;
                }
            if (!ok) {
                tb++;
                if (first_bad_slot < 0) {
                    first_bad_tmu = tmu;
                    first_bad_slot = i;
                    first_bad_addr = addr[i];
                    first_bad_got = got;
                    first_bad_want = want;
                    say("  first bad: TMU %d slot %d at %08lx read %04x, wanted %04x", tmu, i,
                        (unsigned long)addr[i], got, want);
                }
            }
        }
        total += n;
        bad += tb;
        pl += (size_t)_snprintf(per + pl, sizeof per - pl, "%s{\"tmu\":%d,\"lo\":\"%08lx\",\"hi\":\"%08lx\","
                                "\"slots\":%d,\"bad\":%d}", tmu ? "," : "", tmu, (unsigned long)lo,
                                (unsigned long)hi, n, tb);
        free(addr);
    }
    free(fb);
    pump();
    say("RESULT {\"mode\":\"texmem\",\"res\":\"%s\",\"cfg\":%d,\"chips\":%d,\"tmus\":[%s],"
        "\"slots\":%d,\"bad_slots\":%d,\"top\":\"%08x\",\"first_bad\":{\"tmu\":%d,\"slot\":%d,"
        "\"addr\":\"%08x\",\"got\":\"%04x\",\"want\":\"%04x\"}%s}",
        O.res, O.cfg, chips_in_use(), per, total, bad, top, first_bad_tmu, first_bad_slot,
        first_bad_addr, first_bad_got, first_bad_want, tail_json());
    return (g_focus_lost ? 12 : (bad || !total) ? 1 : 0);
}

/* edges: thin slanted white triangles on black, held on screen for about
 * --frames / 60 s, for a person to LOOK at - stair-stepped edges without AA,
 * smoothed with it. No LFB read (the AA read-back is what froze cfg 3 on
 * 2026-09-26); the proof is the observer's, recorded with the run. */
static int do_edges(void)
{
    int f, i;
    flat_state();
    say("step: edges held for %d frames", O.frames);
    for (f = 0; f < O.frames && !g_focus_lost; f++) {
        p_grBufferClear(0, 0, 0xffff);
        p_grConstantColorValue(0xffffffffu);
        for (i = 0; i < 24; i++) {
            float x = 20.0f + i * (float)(O.w - 40) / 24.0f, w = 3.0f + (i % 4);
            vtx a = { x, 20.0f }, b = { x + w, 20.0f }, c = { x + w + O.h * 0.35f, (float)O.h - 20 };
            p_grDrawTriangle(&a, &b, &c);
        }
        for (i = 0; i < 12; i++) {
            float y = 40.0f + i * (float)(O.h - 80) / 12.0f;
            vtx a = { 20.0f, y }, b = { (float)O.w - 20, y + 9.0f + i }, c = { 20.0f, y + 2.0f };
            p_grDrawTriangle(&a, &b, &c);
        }
        p_grBufferSwap(1);
        pump();
    }
    p_grFinish();
    say("RESULT {\"mode\":\"edges\",\"res\":\"%s\",\"cfg\":%d,\"chips\":%d,\"frames\":%d,"
        "\"frames_run\":%d%s}", O.res, O.cfg, chips_in_use(), O.frames, f, tail_json());
    return g_focus_lost ? 12 : 0;
}

/* tbuffer: see the header. Every sample of the right half is drawn on its own
 * through the T-buffer write mask, so any sample the routing sends to the
 * wrong chip or buffer - or to none - leaves black, or another sample's
 * colour, in the merge. The mask is put back to every sample before the swap. */
static int do_tbuffer(void)
{
    typedef void (__stdcall *tbuf_fn)(FxU32);
    tbuf_fn tbm = p_grGetProcAddress ? (tbuf_fn)p_grGetProcAddress("grTBufferWriteMaskExt") : NULL;
    const int n = g_eff_samples;
    const FxU32 all = n >= 32 ? 0xffffffffu : (1u << n) - 1u;
    int f, s;
    if (n < 2 || n > 8) {
        say("RESULT {\"mode\":\"tbuffer\",\"error\":\"not an AA configuration (%d sample%s): "
            "the T-buffer mask routes AA samples\",\"cfg\":%d}", n, n == 1 ? "" : "s", g_eff_cfg);
        return 2;
    }
    if (!tbm) {
        say("RESULT {\"mode\":\"tbuffer\",\"error\":\"grGetProcAddress has no grTBufferWriteMaskExt\","
            "\"cfg\":%d}", g_eff_cfg);
        return 2;
    }
    flat_state();
    say("step: tbuffer, %d samples, held for %d frames: left = all samples 50%% grey, right = "
        "each sample alone, even white / odd black", n, O.frames);
    for (f = 0; f < O.frames && !g_focus_lost; f++) {
        tbm(all);
        p_grBufferClear(0, 0, 0xffff);
        p_grConstantColorValue(0xff808080u);
        quad(0, 0, (float)O.w / 2, (float)O.h);
        for (s = 0; s < n; s++) {
            tbm(1u << s);
            p_grConstantColorValue((s & 1) ? 0xff000000u : 0xffffffffu);
            quad((float)O.w / 2, 0, (float)O.w, (float)O.h);
        }
        tbm(all);
        p_grBufferSwap(1);
        pump();
    }
    p_grFinish();
    say("RESULT {\"mode\":\"tbuffer\",\"res\":\"%s\",\"cfg\":%d,\"chips\":%d,\"samples\":%d,"
        "\"frames\":%d,\"frames_run\":%d,\"observe\":\"right half = left half grey when every "
        "sample is routed to its own buffer\"%s}", O.res, g_eff_cfg, chips_in_use(), n, O.frames, f,
        tail_json());
    return g_focus_lost ? 12 : 0;
}

static unsigned line_code(int y)
{
    unsigned v = (unsigned)y * 40503u + 0x2d1u;
    return (v ^ (v >> 7)) & 0xffff;
}

static GrColor_t code_to_argb(unsigned v)
{
    unsigned r = (v >> 11) & 31, g = (v >> 5) & 63, b = v & 31;
    return 0xff000000u | (r << 3) << 16 | (g << 2) << 8 | (b << 3);
}

static int do_bands(void)
{
    int y, chips = chips_in_use(), nl = 8, bad = 0, badc[8] = { 0 }, first_bad = -1;
    unsigned short *buf = (unsigned short *)malloc((size_t)O.w * O.h * 2);
    const char *e = getenv("SSTH3_SLI_BAND_HEIGHT");
    if (e)
        nl = atoi(e);
    if (!buf)
        return 9;
    flat_state();
    p_grBufferClear(0, 0, 0xffff);
    for (y = 0; y < O.h; y++) {
        p_grConstantColorValue(code_to_argb(line_code(y)));
        quad(0, (float)y, (float)O.w, (float)y + 1);
    }
    p_grFinish();
    say("step: grLfbReadRegion back buffer %dx%d", O.w, O.h);
    if (!p_grLfbReadRegion(GR_BUFFER_BACKBUFFER, 0, 0, O.w, O.h, O.w * 2, buf)) {
        say("RESULT {\"mode\":\"bands\",\"error\":\"grLfbReadRegion refused\"}");
        free(buf);
        return 6;
    }
    for (y = 0; y < O.h; y++) {
        int x, ok = 1, row = y;
        unsigned want = line_code(y);
        for (x = 0; x < O.w; x += 7)
            if (buf[(size_t)row * O.w + x] != want) {
                ok = 0;
                break;
            }
        if (!ok) {
            bad++;
            badc[(y / (nl ? nl : 1)) % (chips > 0 && chips <= 8 ? chips : 1)]++;
            if (first_bad < 0) {
                first_bad = y;
                say("  first bad line %d: read %04x at x=%d, wanted %04x", y,
                    buf[(size_t)row * O.w + x], x, want);
            }
        }
    }
    p_grBufferSwap(0);
    pump();                         /* a deactivation still queued is seen now */
    say("RESULT {\"mode\":\"bands\",\"res\":\"%s\",\"cfg\":%d,\"chips\":%d,\"origin\":\"%s\","
        "\"band_lines\":%d,\"bad_lines\":%d,\"bad_per_chip\":[%d,%d,%d,%d],\"first_bad\":%d%s}",
        O.res, O.cfg, chips, O.lower ? "lower" : "upper", nl, bad, badc[0], badc[1], badc[2],
        badc[3], first_bad, tail_json());
    free(buf);
    return g_focus_lost ? 12 : bad ? 7 : 0;
}

/* ---- residue (G03): the 3D state a Glide program leaves, left on purpose ------------
 * See the header. Glide writes a register group when the next triangle needs
 * it (lazy validation): TMU0 when the FBI combine reads the texture, TMU1 when
 * TMU0's combine reads the other TMU's texture - even at mode ZERO, where it
 * then contributes nothing. So the TMU classes are left by one draw and the
 * FBI and stencil classes by a second, which reads no texture and leaves the
 * TMUs as the first left them. No swap, no LFB read: the observer is the
 * Direct3D run after the clean close. */
typedef void (__stdcall *ccx_fn)(GrCCUColor_t, GrCombineMode_t, GrCCUColor_t, GrCombineMode_t,
                                 GrCCUColor_t, FxBool, GrCCUColor_t, FxBool, FxU32, FxBool);
typedef void (__stdcall *tcx_fn)(GrChipID_t, GrTCCUColor_t, GrCombineMode_t, GrTCCUColor_t,
                                 GrCombineMode_t, GrTCCUColor_t, FxBool, GrTCCUColor_t, FxBool,
                                 FxU32, FxBool);
typedef void (__stdcall *ccv_fn)(GrChipID_t, GrColor_t);
typedef void (__stdcall *sfunc_fn)(GrCmpFnc_t, GrStencil_t, GrStencil_t);
typedef void (__stdcall *smask_fn)(GrStencil_t);
typedef void (__stdcall *sop_fn)(GrStencilOp_t, GrStencilOp_t, GrStencilOp_t);

/* a quad of whole tvtx vertices: after the TMU draw the vertex layout carries
 * Q and two STs (20 bytes a vertex) */
static void tquad(float x0, float y0, float x1, float y1)
{
    tvtx v0 = { x0, y0, 1.0f, 8.0f, 8.0f }, v1 = { x1, y0, 1.0f, 248.0f, 8.0f };
    tvtx v2 = { x1, y1, 1.0f, 248.0f, 248.0f }, v3 = { x0, y1, 1.0f, 8.0f, 248.0f };
    p_grDrawTriangle(&v0, &v1, &v2);
    p_grDrawTriangle(&v0, &v2, &v3);
}

static int do_residue(void)
{
    static unsigned short tex[8 * 8];
    GrTexInfo info;
    ccx_fn ccx = NULL, acx = NULL;
    tcx_fn tcx = NULL, tax = NULL;
    ccv_fn ccv = NULL;
    sfunc_fn sfunc = NULL;
    smask_fn smask = NULL;
    sop_fn sop = NULL;
    const int tmu_draw = (g_leave & (LEAVE_TMU | LEAVE_TMUCONST)) != 0;
    const int fbi_draw = (g_leave & (LEAVE_FBI | LEAVE_STENCIL)) != 0;
    FxI32 ntmu = 1, depth = 0;
    int opened_bpp = current_bpp(), known, k, t, draws = 0;
    const char *missing = NULL;
    char names[64], expect[96] = "";

    /* the depth first: a Glide that ignored FX_GLIDE_BPP opened another, and
     * a class left at the wrong depth answers a question nobody asked */
    if (p_grGet)
        p_grGet(GR_BITS_DEPTH, sizeof depth, &depth);
    leave_names(g_leave, names, sizeof names);
    say("step: residue [%s] at %d bpp: the mode opened at %d bpp, depth buffer %d bits", names,
        g_bpp, opened_bpp, (int)depth);
    if (!residue_depth_ok(g_bpp, opened_bpp, (int)depth, &known)) {
        say("RESULT {\"mode\":\"residue\",\"error\":\"opened at %d bpp, not the %d asked - this "
            "glide3x does not honour FX_GLIDE_BPP; nothing was left\",\"bpp\":%d,"
            "\"opened_bpp\":%d,\"depth_bits\":%d,\"leave\":[%s]%s}", known, g_bpp, g_bpp,
            opened_bpp, (int)depth, names, tail_json());
        return 14;
    }
    /* every entry point the classes need, before anything is drawn */
    if (!p_grGetProcAddress) {
        missing = "grGetProcAddress";
    } else {
        if (g_leave & LEAVE_FBI) {
            ccx = (ccx_fn)p_grGetProcAddress("grColorCombineExt");
            acx = (ccx_fn)p_grGetProcAddress("grAlphaCombineExt");
            if (!ccx || !acx)
                missing = "grColorCombineExt / grAlphaCombineExt";
        }
        if (tmu_draw) {
            tcx = (tcx_fn)p_grGetProcAddress("grTexColorCombineExt");
            tax = (tcx_fn)p_grGetProcAddress("grTexAlphaCombineExt");
            if (!tcx || !tax)
                missing = "grTexColorCombineExt / grTexAlphaCombineExt";
            if (!p_grTexMinAddress || !p_grTexDownloadMipMap || !p_grTexSource)
                missing = "a texture entry point";
        }
        if (g_leave & LEAVE_TMUCONST) {
            ccv = (ccv_fn)p_grGetProcAddress("grConstantColorValueExt");
            if (!ccv)
                missing = "grConstantColorValueExt";
        }
        if (g_leave & LEAVE_STENCIL) {
            sfunc = (sfunc_fn)p_grGetProcAddress("grStencilFuncExt");
            smask = (smask_fn)p_grGetProcAddress("grStencilMaskExt");
            sop = (sop_fn)p_grGetProcAddress("grStencilOpExt");
            if (!sfunc || !smask || !sop || !p_grEnable)
                missing = "grStencilFuncExt / grStencilMaskExt / grStencilOpExt / grEnable";
        }
    }
    if (missing) {
        say("RESULT {\"mode\":\"residue\",\"error\":\"%s is missing - nothing was left\","
            "\"leave\":[%s]%s}", missing, names, tail_json());
        return 9;
    }
    if (p_grGet)
        p_grGet(GR_NUM_TMU, sizeof ntmu, &ntmu);
    if (ntmu < 1 || ntmu > 2)
        ntmu = 1;
    p_grBufferClear(0, 0, 0xffff);
    if (tmu_draw) {
        /* draw 1, the TMUs: the FBI multiplies by the texture (its legacy
         * combine - the fbi class is left by draw 2), so TMU0 is validated;
         * TMU0's combine reads TMU1's texture at mode ZERO, so TMU1 is too.
         * tmu: every input ZERO - the texture comes out black. tmuconst: the
         * TMU constant colour 0xffffffff times (1 - 0) - white, with
         * combineMode bit 30 and chromaKey / chromaRange left (gtex.c) */
        for (k = 0; k < 8 * 8; k++)
            tex[k] = 0xffff;
        memset(&info, 0, sizeof info);
        info.smallLodLog2 = info.largeLodLog2 = GR_LOD_LOG2_8;
        info.aspectRatioLog2 = GR_ASPECT_LOG2_1x1;
        info.format = GR_TEXFMT_RGB_565;
        info.data = tex;
        flat_state();
        p_grVertexLayout(GR_PARAM_Q, 8, GR_PARAM_ENABLE);
        p_grVertexLayout(GR_PARAM_ST0, 12, GR_PARAM_ENABLE);
        p_grVertexLayout(GR_PARAM_ST1, 12, GR_PARAM_ENABLE);
        p_grColorCombine(GR_COMBINE_FUNCTION_SCALE_OTHER, GR_COMBINE_FACTOR_ONE,
                         GR_COMBINE_LOCAL_NONE, GR_COMBINE_OTHER_TEXTURE, FXFALSE);
        for (t = 0; t < ntmu; t++) {
            const FxU32 at = p_grTexMinAddress(t);
            const GrTCCUColor_t other_rgb = t == 0 && ntmu > 1 ? GR_CMBX_OTHER_TEXTURE_RGB
                                                              : GR_CMBX_ZERO;
            const GrTACUColor_t other_a = t == 0 && ntmu > 1 ? GR_CMBX_OTHER_TEXTURE_ALPHA
                                                            : GR_CMBX_ZERO;
            p_grTexDownloadMipMap(t, at, GR_MIPMAPLEVELMASK_BOTH, &info);
            p_grTexSource(t, at, GR_MIPMAPLEVELMASK_BOTH, &info);
            if (p_grTexFilterMode)
                p_grTexFilterMode(t, GR_TEXTUREFILTER_POINT_SAMPLED, GR_TEXTUREFILTER_POINT_SAMPLED);
            if (p_grTexMipMapMode)
                p_grTexMipMapMode(t, GR_MIPMAP_DISABLE, FXFALSE);
            if (p_grTexClampMode)
                p_grTexClampMode(t, GR_TEXTURECLAMP_CLAMP, GR_TEXTURECLAMP_CLAMP);
            if (g_leave & LEAVE_TMUCONST) {
                ccv(t, 0xffffffffu);
                tcx(t, GR_CMBX_TMU_CCOLOR, GR_FUNC_MODE_X, other_rgb, GR_FUNC_MODE_ZERO,
                    GR_CMBX_ZERO, FXTRUE, GR_CMBX_ZERO, FXFALSE, 0, FXFALSE);
                tax(t, GR_CMBX_TMU_CALPHA, GR_FUNC_MODE_X, other_a, GR_FUNC_MODE_ZERO,
                    GR_CMBX_ZERO, FXTRUE, GR_CMBX_ZERO, FXFALSE, 0, FXFALSE);
            } else {
                tcx(t, GR_CMBX_ZERO, GR_FUNC_MODE_ZERO, other_rgb, GR_FUNC_MODE_ZERO,
                    GR_CMBX_ZERO, FXFALSE, GR_CMBX_ZERO, FXFALSE, 0, FXFALSE);
                tax(t, GR_CMBX_ZERO, GR_FUNC_MODE_ZERO, other_a, GR_FUNC_MODE_ZERO,
                    GR_CMBX_ZERO, FXFALSE, GR_CMBX_ZERO, FXFALSE, 0, FXFALSE);
            }
        }
        say("step: residue draw 1 (the TMUs: %d)", (int)ntmu);
        tquad(0.0f, 0.0f, 64.0f, 64.0f);
        draws++;
    }
    if (fbi_draw) {
        /* draw 2, the FBI combine and the stencil: no texture is read, so
         * the TMUs keep what draw 1 left. fbi: every input ZERO - black.
         * stencil: func NEVER, so this draw writes no pixel */
        flat_state();
        p_grConstantColorValue(0xff808080u);
        if (g_leave & LEAVE_FBI) {
            ccx(GR_CMBX_ZERO, GR_FUNC_MODE_ZERO, GR_CMBX_ZERO, GR_FUNC_MODE_ZERO, GR_CMBX_ZERO,
                FXFALSE, GR_CMBX_ZERO, FXFALSE, 0, FXFALSE);
            acx(GR_CMBX_ZERO, GR_FUNC_MODE_ZERO, GR_CMBX_ZERO, GR_FUNC_MODE_ZERO, GR_CMBX_ZERO,
                FXFALSE, GR_CMBX_ZERO, FXFALSE, 0, FXFALSE);
        }
        if (g_leave & LEAVE_STENCIL) {
            p_grEnable(GR_STENCIL_MODE_EXT);
            sfunc(GR_CMP_NEVER, 0, 0xff);
            smask(0xff);
            sop(GR_STENCILOP_REPLACE, GR_STENCILOP_REPLACE, GR_STENCILOP_REPLACE);
            _snprintf(expect, sizeof expect, ",\"stencil_expect\":\"%08x\","
                      "\"stencilop_expect\":\"%08x\"", LEAVE_STENCIL_MODE, LEAVE_STENCIL_OP);
            expect[sizeof expect - 1] = 0;
        }
        say("step: residue draw 2 (%s%s)", (g_leave & LEAVE_FBI) ? "the FBI combine" : "",
            (g_leave & LEAVE_STENCIL) ? ((g_leave & LEAVE_FBI) ? ", the stencil" : "the stencil")
                                      : "");
        tquad(64.0f, 0.0f, 128.0f, 64.0f);
        draws++;
    }
    p_grFinish();
    pump();                         /* a deactivation still queued is seen now */
    say("RESULT {\"mode\":\"residue\",\"res\":\"%s\",\"cfg\":%d,\"chips\":%d,\"bpp\":%d,"
        "\"opened_bpp\":%d,\"depth_bits\":%d,\"leave\":[%s],\"close\":\"clean\",\"tmus\":%d,"
        "\"draws\":%d%s%s}", O.res, g_eff_cfg, chips_in_use(), g_bpp, opened_bpp, (int)depth,
        names, (int)ntmu, draws, expect, tail_json());
    return g_focus_lost ? 12 : 0;
}

/* ---- tris (2026-12-20): what one triangle costs to SEND, by how it is sent ----------
 *
 * The ICD sends Quake III and RtCW as independent triangles: grDrawVertexArray(
 * GR_TRIANGLES) of up to 256 a call (fxtris.c fx_render_triangles_elts_batched),
 * which 3dfx's C path sends as one 3-vertex packet a triangle. A strip sends one
 * vertex a triangle after its first two. Every kind here draws the same tiny
 * triangles (half a pixel each, so the fill is nothing) from one vertex array that
 * stays in the CPU's L2 (TRIS_BATCH triangles), the batch repeated
 * --tris-batches times, timed from the first call to grFinish:
 *   tri      grDrawTriangle a triangle (3dfx's per-triangle path; Wicked3D's)
 *   list     grDrawVertexArray(GR_TRIANGLES), TRIS_LIST_CHUNK triangles a call
 *   stripN   grDrawVertexArray(GR_TRIANGLE_STRIP), N triangles (N+2 vertices) a call
 * tri and list draw the strip16 triangles, each as its own three vertices in the
 * order OpenGL gives a strip's odd triangles (b, a, c), so every kind sends the same
 * triangles in the same order. The kinds take turns, round by round
 * (--tris-rounds), so a drift on the box shows in every kind alike.
 *
 * The vertex is RtCW's: XY, packed ARGB (iterated colour), Z, Q, ST0, ST1 -
 * 9 words with --tris-tex 2 (two textures, the default), 7 with 1, 4 with 0
 * (no Q: nothing needs W); --tris-z 0 drops Z. --tris-cull turns culling on
 * with GR_CULL_POSITIVE: every triangle here has a negative area by
 * _grTriCull's arithmetic, so the CPU test tri and list get drops none. Strips
 * are tested in the chip (3dfx's split, with ping-pong), whose sign is NOT
 * checked here - a strip the chip culled still crossed the bus, which is what
 * this measures. "bytes_per_tri" is computed, not counted: 3dfx's packets
 * (one header word per triangle; strips 15 vertices a packet), the words the
 * state set here needs. A Glide that sends otherwise (our TRILIST: one header
 * per five triangles) sends fewer. */
#define TRIS_BATCH       1536       /* triangles a batch (1536 = 2^9 x 3) */
#define TRIS_LIST_CHUNK  256        /* fxtris.c FX_ELT_CHUNK 768 vertices */
#define TRIS_MAX_KINDS   12
#define TRIS_MAX_LEN     64
#define TRIS_MAX_VERTS   (TRIS_BATCH * 3)
/* overlap draws this batch in groups (glidelab_ov.h): the same 1536 triangles, and
 * --tris-rounds' 32 rounds fit its per-round arrays */
typedef char ov_batch_is_the_tris_batch[TRIS_BATCH == OV_TRIS_BATCH ? 1 : -1];
typedef char ov_rounds_fit[OV_MAX_ROUNDS >= 32 ? 1 : -1];

typedef struct { float x, y, ooz, oow; FxU32 argb; float s0, t0, s1, t1; } trvtx;   /* 36 B */
typedef struct { char name[16]; int kind, len; } tris_kind_t;    /* kind 0 tri, 1 list, 2 strip */

static trvtx g_trv[TRIS_MAX_VERTS];
static void *g_trs[TRIS_MAX_VERTS];     /* strips: the vertices in order */
static void *g_trl[TRIS_BATCH * 3];     /* tri / list: three pointers a triangle */

/* "tri,list,strip8,..." -> the kinds, or -1 (and *bad = the token) */
static int tris_parse_kinds(const char *s, tris_kind_t *k, int max, const char **bad)
{
    static char tok[64];
    int n = 0;
    while (s && *s) {
        const char *e = strchr(s, ',');
        size_t len = e ? (size_t)(e - s) : strlen(s);
        if (len == 0 || len >= sizeof tok || n >= max) {
            *bad = s;
            return -1;
        }
        memcpy(tok, s, len);
        tok[len] = 0;
        memset(&k[n], 0, sizeof k[n]);
        strcpy(k[n].name, tok);
        if (!strcmp(tok, "tri")) { k[n].kind = 0; k[n].len = 1; }
        else if (!strcmp(tok, "list")) { k[n].kind = 1; k[n].len = 1; }
        else if (!strncmp(tok, "strip", 5) && tok[5] >= '1' && tok[5] <= '9') {
            char *end;
            long v = strtol(tok + 5, &end, 10);
            if (*end || v < 1 || v > TRIS_MAX_LEN || TRIS_BATCH % v) {
                *bad = s;
                return -1;
            }
            k[n].kind = 2;
            k[n].len = (int)v;
        } else {
            *bad = s;
            return -1;
        }
        n++;
        s = e ? e + 1 : NULL;
        if (s && !*s) {             /* "tri," : a trailing comma names nothing */
            *bad = e;
            return -1;
        }
    }
    if (!n)
        *bad = "";
    return n ? n : -1;
}

/* 3dfx's words a vertex for the state tris_state sets: XY, packed colour, Z,
 * Q when a texture needs W, two per texture */
static int tris_words(void)
{
    return 2 + 1 + (g_tris_z ? 1 : 0) + (g_tris_tex ? 1 : 0) + 2 * g_tris_tex;
}

/* bytes a triangle in 3dfx's packets: an independent triangle is one header
 * and three vertices; a strip of L is L+2 vertices, 15 to a packet */
static double tris_bytes(const tris_kind_t *k, int words)
{
    if (k->kind != 2)
        return 4.0 * (1 + 3 * words);
    return 4.0 * ((k->len + 2) * words + (k->len + 2 + 14) / 15) / k->len;
}

/* the batch for strips of len: strip after strip along rows, two pixels high,
 * a column a vertex pair; *nv vertices, ntri = TRIS_BATCH triangles */
static void tris_geometry(int len, int *nv)
{
    const int strips = TRIS_BATCH / len, cols = len / 2 + 2;
    int s, j, v = 0, cx = 2, cy = 2;
    for (s = 0; s < strips; s++) {
        if (cx + cols + 1 >= O.w) {
            cx = 2;
            cy += 3;
        }
        if (cy + 2 >= O.h)
            cy = 2;
        for (j = 0; j < len + 2; j++, v++) {
            trvtx *t = &g_trv[v];
            t->x = (float)(cx + j / 2);
            t->y = (float)(cy + (j & 1));
            t->ooz = 32767.0f;
            t->oow = 1.0f;
            t->argb = 0xff808080u;
            t->s0 = t->s1 = (float)(j & 7);
            t->t0 = t->t1 = (float)(j & 1);
            g_trs[v] = t;
        }
        cx += cols;
    }
    *nv = v;
}

/* the strip16 triangles as independent triples: strip triangle i is (i, i+1,
 * i+2), the odd ones (i+1, i, i+2) - OpenGL's order, and the order that keeps
 * every triangle's area negative (see --tris-cull) */
static void tris_triples(void)
{
    const int len = 16, strips = TRIS_BATCH / len;
    int s, i, n = 0, nv;
    tris_geometry(len, &nv);
    for (s = 0; s < strips; s++) {
        void **v = &g_trs[s * (len + 2)];
        for (i = 0; i < len; i++) {
            g_trl[n++] = (i & 1) ? v[i + 1] : v[i];
            g_trl[n++] = (i & 1) ? v[i] : v[i + 1];
            g_trl[n++] = v[i + 2];
        }
    }
}

static void tris_batch(const tris_kind_t *k)
{
    int i;
    if (k->kind == 0) {
        for (i = 0; i < TRIS_BATCH * 3; i += 3)
            p_grDrawTriangle(g_trl[i], g_trl[i + 1], g_trl[i + 2]);
    } else if (k->kind == 1) {
        for (i = 0; i < TRIS_BATCH * 3; i += TRIS_LIST_CHUNK * 3)
            p_grDrawVertexArray(GR_TRIANGLES, TRIS_LIST_CHUNK * 3, &g_trl[i]);
    } else {
        const int n = k->len + 2;
        for (i = 0; i < TRIS_BATCH / k->len; i++)
            p_grDrawVertexArray(GR_TRIANGLE_STRIP, n, &g_trs[i * n]);
    }
}

/* tris's state on top of flat_state() (overlap's too): the vertex layout, Z, the
 * cull, the colour and the textures. 0, or the exit code after a RESULT that says why */
static int tris_state(void)
{
    static unsigned short tex[8 * 8];
    GrTexInfo info;
    FxI32 ntmu = 1;
    int tmu, i;
    flat_state();
    p_grVertexLayout(GR_PARAM_XY, 0, GR_PARAM_ENABLE);
    p_grVertexLayout(GR_PARAM_Z, 8, g_tris_z ? GR_PARAM_ENABLE : GR_PARAM_DISABLE);
    p_grVertexLayout(GR_PARAM_Q, 12, g_tris_tex ? GR_PARAM_ENABLE : GR_PARAM_DISABLE);
    p_grVertexLayout(GR_PARAM_PARGB, 16, GR_PARAM_ENABLE);
    p_grVertexLayout(GR_PARAM_ST0, 20, g_tris_tex >= 1 ? GR_PARAM_ENABLE : GR_PARAM_DISABLE);
    p_grVertexLayout(GR_PARAM_ST1, 28, g_tris_tex >= 2 ? GR_PARAM_ENABLE : GR_PARAM_DISABLE);
    if (g_tris_z) {
        if (!p_grDepthBufferMode || !p_grDepthBufferFunction || !p_grDepthMask) {
            say("RESULT {\"mode\":\"%s\",\"error\":\"a depth entry point is missing\"%s}",
                O.mode, tail_json());
            return 9;
        }
        p_grDepthBufferMode(GR_DEPTHBUFFER_ZBUFFER);
        p_grDepthBufferFunction(GR_CMP_LEQUAL);
        p_grDepthMask(FXTRUE);
    }
    if (g_tris_cull && p_grCullMode)
        p_grCullMode(GR_CULL_POSITIVE);     /* every triangle here is negative */
    if (!g_tris_tex) {
        p_grColorCombine(GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE,
                         GR_COMBINE_LOCAL_ITERATED, GR_COMBINE_OTHER_NONE, FXFALSE);
        return 0;
    }
    if (!p_grTexMinAddress || !p_grTexMaxAddress || !p_grTexTextureMemRequired ||
        !p_grTexDownloadMipMap || !p_grTexSource || !p_grTexCombine || !p_grTexFilterMode ||
        !p_grTexMipMapMode || !p_grTexClampMode) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"a texture entry point is missing\"%s}",
            O.mode, tail_json());
        return 9;
    }
    if (p_grGet)
        p_grGet(GR_NUM_TMU, sizeof ntmu, &ntmu);
    if (ntmu < g_tris_tex) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--tris-tex %d needs %d TMUs and this Glide "
            "reports %d\"%s}", O.mode, g_tris_tex, g_tris_tex, (int)ntmu, tail_json());
        return 9;
    }
    for (i = 0; i < 64; i++)
        tex[i] = (unsigned short)((i ^ (i >> 3)) & 1 ? 0xffff : 0x8410);
    memset(&info, 0, sizeof info);
    info.smallLodLog2 = info.largeLodLog2 = GR_LOD_LOG2_8;
    info.aspectRatioLog2 = GR_ASPECT_LOG2_1x1;
    info.format = GR_TEXFMT_RGB_565;
    info.data = tex;
    for (tmu = 0; tmu < g_tris_tex; tmu++) {
        FxU32 need = p_grTexTextureMemRequired(GR_MIPMAPLEVELMASK_BOTH, &info);
        FxU32 lo = p_grTexMinAddress(tmu), hi = p_grTexMaxAddress(tmu), a = 0;
        if (!tex_slot(lo, hi, need, &a)) {
            say("RESULT {\"mode\":\"%s\",\"error\":\"no room for an 8x8 texture on TMU %d\"%s}",
                O.mode, tmu, tail_json());
            return 9;
        }
        p_grTexDownloadMipMap(tmu, a, GR_MIPMAPLEVELMASK_BOTH, &info);
        p_grTexSource(tmu, a, GR_MIPMAPLEVELMASK_BOTH, &info);
        p_grTexFilterMode(tmu, GR_TEXTUREFILTER_POINT_SAMPLED, GR_TEXTUREFILTER_POINT_SAMPLED);
        p_grTexMipMapMode(tmu, GR_MIPMAP_DISABLE, FXFALSE);
        p_grTexClampMode(tmu, GR_TEXTURECLAMP_WRAP, GR_TEXTURECLAMP_WRAP);
    }
    if (g_tris_tex >= 2) {
        p_grTexCombine(GR_TMU1, GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE,
                       GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE, FXFALSE, FXFALSE);
        p_grTexCombine(GR_TMU0, GR_COMBINE_FUNCTION_SCALE_OTHER, GR_COMBINE_FACTOR_LOCAL,
                       GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE, FXFALSE, FXFALSE);
    } else {
        p_grTexCombine(GR_TMU0, GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE,
                       GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE, FXFALSE, FXFALSE);
    }
    /* the texel scaled by the iterated colour: XY + colour + Q + ST per TMU */
    p_grColorCombine(GR_COMBINE_FUNCTION_SCALE_OTHER, GR_COMBINE_FACTOR_LOCAL,
                     GR_COMBINE_LOCAL_ITERATED, GR_COMBINE_OTHER_TEXTURE, FXFALSE);
    return 0;
}

static int tris_cmp_double(const void *a, const void *b)
{
    const double x = *(const double *)a, y = *(const double *)b;
    return x < y ? -1 : x > y;
}

static int do_tris(void)
{
    static tris_kind_t k[TRIS_MAX_KINDS];
    static double us[TRIS_MAX_KINDS][32];
    static char out[8192];
    const char *bad = NULL;
    const int nk = tris_parse_kinds(g_tris_kinds, k, TRIS_MAX_KINDS, &bad);
    const int words = tris_words();
    int r, i, b, rc, nv, at, full = 0;
    if (nk < 0 || !p_grDrawVertexArray) {
        say("RESULT {\"mode\":\"tris\",\"error\":\"%s\"%s}",
            nk < 0 ? "--tris-kinds: tri, list or strip1..64 dividing 1536, comma-separated"
                   : "grDrawVertexArray is missing", tail_json());
        return nk < 0 ? 2 : 9;
    }
    if ((rc = tris_state()) != 0)
        return g_focus_lost ? 12 : rc;
    say("tris: %d kind(s) x %d round(s), %d batch(es) of %d triangles each, %d words a vertex"
        " (tex %d, Z %d), cull %s", nk, g_tris_rounds, g_tris_batches, TRIS_BATCH, words,
        g_tris_tex, g_tris_z, g_tris_cull ? "POSITIVE (none dropped)" : "off");
    p_grBufferClear(0, 0, 0xffff);
    for (r = 0; r < g_tris_rounds && !g_focus_lost; r++) {
        for (i = 0; i < nk && !g_focus_lost; i++) {
            double t0, t;
            if (k[i].kind == 2)
                tris_geometry(k[i].len, &nv);
            else
                tris_triples();
            tris_batch(&k[i]);              /* warm: caches, FIFO, state */
            p_grFinish();
            t0 = now_s();
            for (b = 0; b < g_tris_batches; b++)
                tris_batch(&k[i]);
            p_grFinish();
            t = now_s() - t0;
            us[i][r] = t * 1e6 / ((double)TRIS_BATCH * g_tris_batches);
            say("  round %d %-8s %.4f us a triangle", r, k[i].name, us[i][r]);
            pump();
        }
        if (i == nk)
            full = r + 1;           /* a round cut short (focus lost) is not counted */
    }
    r = full;
    at = _snprintf(out, sizeof out, "RESULT {\"mode\":\"tris\",\"res\":\"%s\",\"cfg\":%d,"
                   "\"chips\":%d,\"tex\":%d,\"z\":%d,\"cull\":%d,\"words_per_vertex\":%d,"
                   "\"batch\":%d,\"batches\":%d,\"rounds\":%d,\"rounds_run\":%d,\"kinds\":[",
                   O.res, O.cfg, chips_in_use(), g_tris_tex, g_tris_z, g_tris_cull, words,
                   TRIS_BATCH, g_tris_batches, g_tris_rounds, r);
    for (i = 0; i < nk && at > 0 && at < (int)sizeof out; i++) {
        double sorted[32], med = 0;
        const double bytes = tris_bytes(&k[i], words);
        int j;
        memcpy(sorted, us[i], sizeof(double) * r);
        qsort(sorted, r, sizeof(double), tris_cmp_double);
        if (r)
            med = r & 1 ? sorted[r / 2] : (sorted[r / 2 - 1] + sorted[r / 2]) / 2;
        at += _snprintf(out + at, sizeof out - at, "%s{\"kind\":\"%s\",\"tris_per_call\":%d,"
                        "\"median_us\":%.4f,\"bytes_per_tri\":%.1f,\"mb_s\":%.1f,\"us\":[",
                        i ? "," : "", k[i].name,
                        k[i].kind == 0 ? 1 : k[i].kind == 1 ? TRIS_LIST_CHUNK : k[i].len, med,
                        bytes, med > 0 ? bytes / med : 0.0);
        for (j = 0; j < r && at > 0 && at < (int)sizeof out; j++)
            at += _snprintf(out + at, sizeof out - at, "%s%.4f", j ? "," : "", us[i][j]);
        if (at > 0 && at < (int)sizeof out)
            at += _snprintf(out + at, sizeof out - at, "]}");
    }
    if (at <= 0 || at >= (int)sizeof out) {
        say("RESULT {\"mode\":\"tris\",\"error\":\"the result did not fit\"%s}", tail_json());
        return 9;
    }
    say("%s]%s}", out, tail_json());
    return g_focus_lost ? 12 : 0;
}

/* ---- overlap (2026-12-22): how far the CPU gets ahead of the bus ----------------------
 *
 * On .124 our Glide sends its commands as CPU stores, write-combined, into a command FIFO
 * in the card's memory, over the V5 6000's PCI-66 at about 230 MB/s (tris above: 0.486 us
 * a 112-byte triangle), and the chip cannot fetch them itself (docs/research/v5-1221/
 * host-fifo.md: no bus mastering, AGP strapped off). In RtCW 27.6 % of a frame is the
 * CPU stalled on those stores (perf_1221/rtstk). The transfer can only be hidden under
 * CPU work done while the stores drain - and only as far as the CPU can run ahead of the
 * bus: its write-combining buffers (four of 64 bytes on the K7), then whatever the
 * northbridge and the HiNT bridge post. That lead decides the design of any overlap
 * (host-fifo.md 5): this measures it.
 *
 * A cell (K, S) is tris's `tri` kind - the strip16 triangles, one grDrawTriangle each,
 * one 3dfx packet each (tris_bytes(); 112 bytes with RtCW's vertex, --tris-tex 2 and
 * --tris-z 1) - in groups of K, each group followed by S us of spin that touches
 * registers only (glidelab_ov.h ov_spin: RDTSC, SUB, CMP, JB - nothing that serializes,
 * nothing uncached, so the stores before it keep draining while it runs). A batch is the
 * TRIS_BATCH triangles in groups, --tris-batches batches timed from a grFinish to a
 * grFinish, after one warm batch. Per cell and round, us a group:
 *   comb    the groups with their spins
 *   spin    the same spins with no triangle (grFinish around them as well)
 * and from the medians over the rounds run (glidelab_ov.h ov_row):
 *   tri     the comb of the same K's S = 0 cell: the triangles alone
 *   hidden  tri + spin - comb; "hidden_frac" = hidden / min(tri, spin); "hidden_bytes" =
 *           hidden x bytes a group / tri, the bus bytes that moved while the CPU spun
 * The cells take turns round by round (--tris-rounds), as do_tris's kinds do, so a drift
 * on the box shows in every cell alike. The spins are timed by the TSC, its rate measured
 * against QueryPerformanceCounter before the rounds ("tsc_mhz") and again after them
 * ("tsc_mhz_end": a rate that moved says the spins were not the length asked). --ov-k and
 * --ov-spin pick the cells; their limits are glidelab_ov.h's, refused before anything
 * loads. Reading it: at a spin longer than the lead takes to drain, "hidden_bytes" rises
 * with K to a level and stays there - that level is the lead. A group smaller than the
 * lead hides at most its own transfer, less what the CPU takes to issue it; a spin
 * shorter than the drain is hidden whole ("hidden_frac" 1). */

/* one batch: the TRIS_BATCH triangles of tris_triples() in groups of k, each group
 * followed by `ticks` TSC ticks of spin (0: none) */
static void ov_batch(int k, int groups, uint32_t ticks)
{
    void **v = g_trl;
    int g, j;
    for (g = 0; g < groups; g++) {
        for (j = 0; j < k; j++, v += 3)
            p_grDrawTriangle(v[0], v[1], v[2]);
        ov_spin(ticks);
    }
}

/* the spins of one batch, with no triangle */
static void ov_spins(int groups, uint32_t ticks)
{
    int g;
    for (g = 0; g < groups; g++)
        ov_spin(ticks);
}

/* the TSC's rate in MHz, timed against the performance counter across ~100 ms (each
 * end read in the same order, counter then TSC); 0 when there is no counter */
static double ov_calibrate(void)
{
    LARGE_INTEGER f, q0, q1;
    uint64_t t0, t1;
    if (!QueryPerformanceFrequency(&f) || f.QuadPart <= 0)
        return 0.0;
    QueryPerformanceCounter(&q0);
    t0 = ov_rdtsc();
    Sleep(100);
    QueryPerformanceCounter(&q1);
    t1 = ov_rdtsc();
    return ov_mhz(t1 - t0, q1.QuadPart - q0.QuadPart, f.QuadPart);
}

static int do_overlap(void)
{
    static ov_cell_t cell[OV_MAX_CELLS];
    static char out[OV_OUT_BYTES];
    static const tris_kind_t tri = { "tri", 0, 1 };      /* what overlap sends: tris's kind 0 */
    uint32_t ticks[OV_MAX_CELLS];
    const int words = tris_words();
    const double bytes = tris_bytes(&tri, words);
    const int n = ov_cells(g_ov_k, g_ov_nk, g_ov_s, g_ov_ns, cell);
    double mhz, mhz_end, t0;
    int r, i, b, rc, at, len, full = 0;
    if ((rc = tris_state()) != 0)
        return g_focus_lost ? 12 : rc;
    mhz = ov_calibrate();
    if (!(mhz >= OV_MIN_MHZ && mhz <= OV_MAX_MHZ)) {
        say("RESULT {\"mode\":\"overlap\",\"error\":\"the TSC measured %.3f MHz against "
            "QueryPerformanceCounter - no rate to time a spin by\"%s}", mhz, tail_json());
        return 9;
    }
    for (i = 0; i < n; i++)
        ticks[i] = ov_ticks(cell[i].s_ns, mhz);
    say("overlap: %d cell(s) (%d K x %d spin) x %d round(s), %d batch(es) of %d triangles, "
        "%d words a vertex (tex %d, Z %d), %.0f bytes a triangle, TSC %.3f MHz", n, g_ov_nk,
        g_ov_ns, g_tris_rounds, g_tris_batches, TRIS_BATCH, words, g_tris_tex, g_tris_z,
        bytes, mhz);
    tris_triples();
    p_grBufferClear(0, 0, 0xffff);
    for (r = 0; r < g_tris_rounds && !g_focus_lost; r++) {
        for (i = 0; i < n && !g_focus_lost; i++) {
            ov_cell_t *const q = &cell[i];
            ov_batch(q->k, q->groups, ticks[i]);        /* warm: caches, FIFO, state */
            p_grFinish();
            t0 = now_s();
            for (b = 0; b < g_tris_batches; b++)
                ov_batch(q->k, q->groups, ticks[i]);
            p_grFinish();
            q->comb[r] = (now_s() - t0) * 1e6 / ((double)q->groups * g_tris_batches);
            pump();
            t0 = now_s();                               /* the FIFO is idle: finished above */
            for (b = 0; b < g_tris_batches; b++)
                ov_spins(q->groups, ticks[i]);
            p_grFinish();
            q->spin[r] = (now_s() - t0) * 1e6 / ((double)q->groups * g_tris_batches);
            say("  round %d K %4d S %7.3f us: %.4f us a group, the spin alone %.4f", r, q->k,
                q->s_ns / 1000.0, q->comb[r], q->spin[r]);
            pump();
        }
        if (i == n)
            full = r + 1;           /* a round cut short (focus lost) is not counted */
    }
    r = full;
    mhz_end = ov_calibrate();
    at = _snprintf(out, sizeof out, "RESULT {\"mode\":\"overlap\",\"res\":\"%s\",\"cfg\":%d,"
                   "\"chips\":%d,\"tex\":%d,\"z\":%d,\"words_per_vertex\":%d,"
                   "\"bytes_per_tri\":%.1f,\"batch\":%d,\"batches\":%d,\"rounds\":%d,"
                   "\"rounds_run\":%d,\"tsc_mhz\":%.3f,\"tsc_mhz_end\":%.3f,", O.res, O.cfg,
                   chips_in_use(), g_tris_tex, g_tris_z, words, bytes, TRIS_BATCH,
                   g_tris_batches, g_tris_rounds, r, mhz, mhz_end);
    len = at > 0 && at < (int)sizeof out
        ? ov_format_lists(out + at, sizeof out - at, g_ov_k, g_ov_nk, g_ov_s, g_ov_ns) : -1;
    at = len < 0 ? -1 : at + len;
    len = at > 0 ? ov_format_cells(out + at, sizeof out - at, cell, n, r, bytes) : -1;
    if (len < 0) {
        say("RESULT {\"mode\":\"overlap\",\"error\":\"the result did not fit\"%s}", tail_json());
        return 9;
    }
    say("%s%s}", out, tail_json());
    return g_focus_lost ? 12 : 0;
}

int main(int argc, char **argv)
{
    int i, rescode = -1, hzcode = -1, rc = 0, c, cycles_asked;
    HWND hwnd;
    FxU32 ctx;
    DWORD pace;
    const char *bad_pace = NULL, *bad_trace = NULL, *bad_tex = NULL, *lfb_env = NULL, *why = NULL;
    char hz[16];

    /* A crash must die at once, not sit behind a Watson / "has encountered a
     * problem" box: that box keeps the process - and the fullscreen mode Glide
     * set - alive until someone at the box clicks it, and the fullscreen mode
     * hides it. The box is driven remotely; nobody is at .124's CRT. */
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
    for (i = 1; i < argc; i++) {
        const char *a = argv[i], *v = i + 1 < argc ? argv[i + 1] : NULL;
        if (!strcmp(a, "--res") && v) { O.res = v; i++; }
        else if (!strcmp(a, "--refresh") && v) { O.hz = atoi(v); i++; }
        else if (!strcmp(a, "--cfg") && v) { O.cfg = atoi(v); i++; }
        else if (!strcmp(a, "--frames") && v) { O.frames = atoi(v); i++; }
        else if (!strcmp(a, "--layers") && v) { O.layers = atoi(v); i++; }
        else if (!strcmp(a, "--cycles") && v) { O.cycles = atoi(v); i++; }
        else if (!strcmp(a, "--pace") && v) {
            /* atoi("-1") was a floor of 0xFFFFFFFF ms: refused, not wrapped */
            if (vcr_pace_parse_ms(v, &pace))
                vcr_pace_set_min(pace);
            else
                bad_pace = v;
            i++;
        }
        else if (!strcmp(a, "--dll") && v) { O.dll = v; i++; }
        else if (!strcmp(a, "--log") && v) { strncpy(g_logpath, v, sizeof g_logpath - 1); i++; }
        else if (!strcmp(a, "--origin") && v) { O.lower = !strcmp(v, "lower"); i++; }
        else if (!strcmp(a, "--trace") && v) {
            if (!parse_trace(v, &O.trace))
                bad_trace = v;
            i++;
        }
        else if (!strcmp(a, "--trace-cfg")) O.trace_cfg = 1;
        else if (!strcmp(a, "--aa-lfb-read")) g_aa_lfb_read = 1;
        else if (!strcmp(a, "--aa-jitter") && v && !strcmp(v, "zero")) { g_aa_jitter_zero = 1; i++; }
        else if (!strcmp(a, "--i-am-at-the-box")) g_at_box = 1;
        else if (!strcmp(a, "--maplog")) {
            /* no value, or another option where the path should be: refused
             * below ("needs a file path") instead of silently dropped */
            g_maplog = (v && v[0] != '-') ? v : "";
            if (v && v[0] != '-')
                i++;
        }
        else if (!strcmp(a, "--blend")) O.blend = 1;
        else if (!strcmp(a, "--tex")) {
            /* no value, or one that is not 0..2: refused below, not dropped */
            if (!parse_tex(v, &g_fill_tex))
                bad_tex = v ? v : "";
            if (v)
                i++;
        }
        else if (!strcmp(a, "--zt")) g_fill_zt = 1;
        else if (!strcmp(a, "--point")) g_fill_point = 1;
        else if (!strcmp(a, "--no2ppc")) g_no2ppc = 1;
        else if (!strcmp(a, "--leave") && v) { g_leave_arg = v; i++; }
        else if (!strcmp(a, "--close") && v) { g_close_arg = v; i++; }
        else if (!strcmp(a, "--bpp") && v) { g_bpp_arg = v; i++; }
        /* tris's options: each one marks the run (refused in any other mode),
         * a value out of range is refused below - never dropped or clamped */
        else if (!strcmp(a, "--tris-tex")) {
            g_tris = 1;
            if (!parse_tex(v, &g_tris_tex))
                g_tris_bad = "--tris-tex: 0, 1 or 2";
            if (v)
                i++;
        }
        else if (!strcmp(a, "--tris-z")) {
            g_tris = 1;
            if (v && (!strcmp(v, "0") || !strcmp(v, "1")))
                g_tris_z = v[0] - '0';
            else
                g_tris_bad = "--tris-z: 0 or 1";
            if (v)
                i++;
        }
        else if (!strcmp(a, "--tris-cull")) { g_tris = 1; g_tris_only = 1; g_tris_cull = 1; }
        else if (!strcmp(a, "--tris-rounds")) {
            g_tris = 1;
            if (!tris_count(v, 32, &g_tris_rounds))     /* `us` holds 32 rounds */
                g_tris_bad = "--tris-rounds: 1 to 32";
            if (v)
                i++;
        }
        else if (!strcmp(a, "--tris-batches")) {
            g_tris = 1;
            if (!tris_count(v, 10000, &g_tris_batches))
                g_tris_bad = "--tris-batches: 1 to 10000";
            if (v)
                i++;
        }
        else if (!strcmp(a, "--tris-kinds")) {
            g_tris = 1;
            g_tris_only = 1;
            if (v)
                g_tris_kinds = v;
            else
                g_tris_bad = "--tris-kinds needs a list";
            if (v)
                i++;
        }
        /* overlap's lists: only stored here - parsed after the loop, where a list
         * that is not one (or none at all: "") is refused, never dropped */
        else if (!strcmp(a, "--ov-k")) {
            g_ov = 1;
            g_ov_k_arg = v ? v : "";
            if (v)
                i++;
        }
        else if (!strcmp(a, "--ov-spin")) {
            g_ov = 1;
            g_ov_spin_arg = v ? v : "";
            if (v)
                i++;
        }
        else if (a[0] != '-') O.mode = a;
    }
    g_log = fopen(g_logpath, "w");
    sscanf(O.res, "%dx%d", &O.w, &O.h);
    for (i = 0; RES[i].name; i++)
        if (!strcmp(RES[i].name, O.res))
            rescode = RES[i].code;
    for (i = 0; HZ[i].hz; i++)
        if (HZ[i].hz == O.hz)
            hzcode = HZ[i].code;
    say("glidelab %s: res=%s refresh=%d cfg=%d dll=%s", O.mode, O.res, O.hz, O.cfg, O.dll);
    cycles_asked = O.cycles;
    if (O.cycles > GLIDELAB_MAX_CYCLES) {
        say("cycles capped at %d (asked %d): every open and every close re-syncs the monitor",
            GLIDELAB_MAX_CYCLES, cycles_asked);
        O.cycles = GLIDELAB_MAX_CYCLES;
    }
    if (bad_pace) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--pace %s: decimal milliseconds, 0 to %u\"}",
            O.mode, bad_pace, VCR_PACE_MAX_MS);
        return 2;
    }
    if (bad_trace) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--trace %s: 0 to %d\"}", O.mode, bad_trace,
            GLIDELAB_MAX_TRACE);
        return 2;
    }
    /* the config-space dumps are an addition to a trace, never on their own */
    if (O.trace_cfg && O.trace <= 0) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--trace-cfg needs --trace 1 or 2\"}", O.mode);
        return 2;
    }
    /* fill's cases: refused, not ignored - a row that silently measured the
     * flat fill would read as a texture rate */
    if (bad_tex) {
        char jv[64];
        say("RESULT {\"mode\":\"%s\",\"error\":\"--tex %s: 0 to %d\"}", O.mode,
            json_esc(jv, sizeof jv, bad_tex), GLIDELAB_MAX_TEX);
        return 2;
    }
    if ((g_fill_tex || g_fill_zt || g_fill_point) && strcmp(O.mode, "fill")) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--tex/--zt/--point are fill options, not "
            "%s's\"}", O.mode, O.mode);
        return 2;
    }
    if (g_fill_point && !g_fill_tex) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--point needs --tex 1 or 2: there is no "
            "texture to sample\"}", O.mode);
        return 2;
    }
    /* tris's options: refused in any other mode, and a bad value refused
     * here, before the DLL loads or anything switches */
    if (g_tris && strcmp(O.mode, "tris") && strcmp(O.mode, "overlap")) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--tris-* are tris options, not %s's\"}",
            O.mode, O.mode);
        return 2;
    }
    /* overlap takes tris's vertex and rounds (--tris-tex/-z/-rounds/-batches); it
     * draws one kind and cannot cull - those two are tris's alone */
    if (g_tris_only && strcmp(O.mode, "tris")) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--tris-cull and --tris-kinds are tris "
            "options, not %s's\"}", O.mode, O.mode);
        return 2;
    }
    if (g_tris_bad) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"%s\"}", O.mode, g_tris_bad);
        return 2;
    }
    /* overlap's lists: refused in any other mode, and a list out of glidelab_ov.h's
     * limits refused here as well - never clamped, never cut short */
    if (g_ov && strcmp(O.mode, "overlap")) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--ov-* are overlap options, not %s's\"}",
            O.mode, O.mode);
        return 2;
    }
    if (!strcmp(O.mode, "overlap") &&
        ((g_ov_nk = ov_parse_k(g_ov_k_arg, g_ov_k, &why)) < 0 ||
         (g_ov_ns = ov_parse_spin(g_ov_spin_arg, g_ov_s, &why)) < 0)) {
        say("RESULT {\"mode\":\"overlap\",\"error\":\"%s\"}", why);
        return 2;
    }
    /* a multi-chip AA LFB read froze .124 (cfg 3): opting our Glide back in
     * takes the confirmation, and nothing but this command line can opt in */
    if (aa_lfb_read_env(g_aa_lfb_read, g_at_box, getenv("RETRO_GLIDE_AA_LFB_READ"), &lfb_env) < 0) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--aa-lfb-read REFUSED without "
            "--i-am-at-the-box: a multi-chip AA LFB read froze .124 (cfg 3)\"}", O.mode);
        return 2;
    }
    if (g_maplog && !*g_maplog) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"--maplog needs a file path\"}", O.mode);
        return 2;
    }
    /* residue's own options (G03): --leave required, --close clean only,
     * --bpp 16|32 - and none of them with another mode */
    if (residue_args(!strcmp(O.mode, "residue"), g_leave_arg, g_close_arg, g_bpp_arg, &g_leave,
                     &g_bpp, &why) < 0) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"%s\"}", O.mode, why);
        return 2;
    }
    /* residue runs one chip (G03.md 4.4: cfg 0 - no SLI, no AA) unless --cfg
     * names another */
    if (g_leave && O.cfg < 0) {
        O.cfg = 0;
        say("residue: --cfg 0 (one chip: no SLI, no AA)");
    }
    if (rescode < 0) {
        say("RESULT {\"error\":\"no GR_RESOLUTION for %s\"}", O.res);
        return 2;
    }
    /* it fell through to 60 Hz without a word: a mode the host never gated */
    if (hzcode < 0) {
        say("RESULT {\"mode\":\"%s\",\"error\":\"no GR_REFRESH for %d Hz\"}", O.mode, O.hz);
        return 2;
    }
    /* Glide reads FX_GLIDE_REFRESH before its HKCU/HKLM overrides, so the
     * refresh asked for is the one it opens even on a box whose registry
     * pins another; set before the DLL loads, which may read it at attach */
    _snprintf(hz, sizeof hz, "%d", O.hz);
    hz[sizeof hz - 1] = 0;
    glide_env("FX_GLIDE_REFRESH", hz);
    if (O.cfg >= 0) {
        char env[16];
        _snprintf(env, sizeof env, "%d", O.cfg);
        glide_env("SSTH3_SLI_AA_CONFIGURATION", env);
    }
    if (g_aa_jitter_zero) {
        /* four explicit calls, not a loop: every loop in this program is a
         * frame loop the focus-loss rule checks (test_vcr_kmd_monitor_safety) */
        if (!glide_env("FX_GLIDE_AA2_OFFSET_X0", "-0.5") ||
            !glide_env("FX_GLIDE_AA2_OFFSET_X1", "-0.5") ||
            !glide_env("FX_GLIDE_AA2_OFFSET_Y0", "-0.5") ||
            !glide_env("FX_GLIDE_AA2_OFFSET_Y1", "-0.5")) {
            say("RESULT {\"mode\":\"%s\",\"error\":\"--aa-jitter zero: the offsets were not set\"}",
                O.mode);
            return 2;
        }
    }
    /* what Glide will open: --cfg, or its own environment/registry chain */
    effective_config();
    say("sli/aa: %s", g_eff_why);
    /* residue leaves its classes on one chip without AA (cfg 0 by default);
     * an AA open - FX_GLIDE_AA_SAMPLE can make one of any cfg - is refused */
    if (g_leave && g_eff_aa) {
        char jw[2 * sizeof g_eff_why];
        say("RESULT {\"mode\":\"residue\",\"error\":\"residue REFUSED in an AA configuration (%s)"
            " - it leaves its classes on one chip without AA\"}",
            json_esc(jw, sizeof jw, g_eff_why));
        return 2;
    }
    /* the trace, before the DLL loads: Glide reads FX_GLIDE_TRACE once, at
     * its first trace point, from the process environment only */
    if (O.trace > 0) {
        char lv[8];
        int n = _snprintf(g_tracepath, sizeof g_tracepath, "%s.trace", g_logpath);
        if (n < 0 || n >= (int)sizeof g_tracepath) {
            say("RESULT {\"mode\":\"%s\",\"error\":\"--trace: the log path is too long for "
                "<log>.trace\"}", O.mode);
            return 2;
        }
        _snprintf(lv, sizeof lv, "%d", O.trace);
        lv[sizeof lv - 1] = 0;
        DeleteFileA(g_tracepath);               /* Glide appends: one run, one trace */
        if (!glide_env("FX_GLIDE_TRACE_FILE", g_tracepath) ||
            !glide_env("FX_GLIDE_TRACE", lv)) {
            say("RESULT {\"mode\":\"%s\",\"error\":\"--trace: the Glide settings could not "
                "be made\"}", O.mode);
            return 2;
        }
        /* an AA open - by --cfg or by what Glide reads without it - is traced
         * with no third-party splash plugin as a variable. FX_GLIDE_NO_SPLASH
         * gates grSplash() only; the plugin's init (3dfxspl3.dll, drawing
         * through Glide) still ran inside grSstWinOpen: FX_GLIDE_NO_PLUGIN=1
         * (fork gsst.c doSplash) is what keeps it from loading. The trace's
         * "splash: plugin present reg=0" line confirms it. */
        if (g_eff_aa) {
            glide_env("FX_GLIDE_NO_SPLASH", "1");
            glide_env("FX_GLIDE_NO_PLUGIN", "1");
        }
        /* the PCI config dumps (36 PCI_OP escapes a dump on the V5 6000),
         * only when asked: without them a level-1 trace adds file writes only */
        if (O.trace_cfg)
            glide_env("FX_GLIDE_TRACE_CFG", "1");
        say("trace: level %d -> %s%s%s", O.trace, g_tracepath,
            g_eff_aa ? " (AA open: FX_GLIDE_NO_SPLASH=1 FX_GLIDE_NO_PLUGIN=1)" : "",
            O.trace_cfg ? " (FX_GLIDE_TRACE_CFG=1: config-space dumps)" : "");
    }
    /* our Glide's opt-ins, where it reads them - the process environment,
     * never the registry - before the DLL loads */
    if (lfb_env) {
        if (!glide_env("RETRO_GLIDE_AA_LFB_READ", lfb_env)) {
            say("RESULT {\"mode\":\"%s\",\"error\":\"RETRO_GLIDE_AA_LFB_READ could not be "
                "set\"}", O.mode);
            return 2;
        }
        say("aa lfb read: RETRO_GLIDE_AA_LFB_READ=%s%s", lfb_env, g_aa_lfb_read
            ? " (--aa-lfb-read --i-am-at-the-box: a READ lock in multi-chip AA is let through)"
            : " (an inherited value overridden: only --aa-lfb-read --i-am-at-the-box opts in)");
    }
    if (g_maplog) {
        DeleteFileA(g_maplog);                  /* Glide appends: one run, one log */
        if (!glide_env("RETRO_GLIDE_MAPLOG", g_maplog)) {
            say("RESULT {\"mode\":\"%s\",\"error\":\"--maplog: the path is too long for "
                "the environment\"}", O.mode);
            return 2;
        }
        say("maplog: RETRO_GLIDE_MAPLOG=%s", g_maplog);
    }
    /* 2PPC - the VSA-100's two pixel pipelines on one texture. Glide decides
     * it at every grSstWinOpen from FX_GLIDE_2PPC, which it reads ONCE, in
     * grGlideInit (gpci.c _GlideInitEnvironment: GLIDE_GETENV(.., 1L), atol of
     * hwcGetenv - this environment, then HKCU, then HKLM). The values are
     * 3dfx's own, from the 2000 SourceForge check-in on (gsst.c): below 0 =
     * off, 0 = Glide decides (on at every 16-bpp resolution here but
     * 1600x1200), above 0 = on; absent = 1. So --no2ppc is -1 - the "0" it is
     * easy to reach for leaves it ON where these rows are measured - and
     * without it "1" is pinned, as the default reads, so a value left under a
     * Glide key cannot change a default row. Set with the others, before the
     * DLL loads; whatever the box held is logged and reported first. */
    {
        char was[18], src[180];
        if (glide_setting("FX_GLIDE_2PPC", was, sizeof was, src, sizeof src)) {
            json_esc(g_2ppc_was, sizeof g_2ppc_was, was);
            say("2ppc: FX_GLIDE_2PPC=%s inherited from %s - overridden for this run", was, src);
        }
        if (!glide_env("FX_GLIDE_2PPC", g_no2ppc ? "-1" : "1")) {
            say("RESULT {\"mode\":\"%s\",\"error\":\"FX_GLIDE_2PPC could not be set\"}", O.mode);
            return 2;
        }
        say("2ppc: FX_GLIDE_2PPC=%s%s", g_no2ppc ? "-1" : "1",
            g_no2ppc ? " (--no2ppc: one pixel a clock)" : " (two pixels a clock where Glide can)");
    }
    /* The swap interval - read ONCE, in grGlideInit (gpci.c
     * _GlideInitEnvironment: GLIDE_GETENV("FX_GLIDE_SWAPINTERVAL", -1L)), and
     * any value >= 0 replaces the interval EVERY grBufferSwap asks for
     * (gglide.c grBufferSwap). .124 holds FX_GLIDE_SWAPINTERVAL=1 in its
     * machine and user environment (the stability campaign's vsync for the
     * games), and with it fill's grBufferSwap(0) waited for the retrace: the
     * 2026-12-04 Glide fill rows read 28.35/21.26/14.17/12.15/9.45 fps at
     * 85 Hz - 85/3, /4, /6, /7, /9 - retraces counted, not pixels. -1 is
     * Glide's own default, "honour the app": fill then runs unsynced and the
     * modes that swap with 1 keep their retrace. Pinned in EVERY run, before
     * the DLL loads; whatever the box held is logged and reported first. */
    {
        char was[18], src[180];
        if (glide_setting("FX_GLIDE_SWAPINTERVAL", was, sizeof was, src, sizeof src)) {
            json_esc(g_swap_was, sizeof g_swap_was, was);
            say("swap: FX_GLIDE_SWAPINTERVAL=%s inherited from %s - overridden for this run",
                was, src);
        }
        if (!glide_env("FX_GLIDE_SWAPINTERVAL", "-1")) {
            say("RESULT {\"mode\":\"%s\",\"error\":\"FX_GLIDE_SWAPINTERVAL could not be set\"}",
                O.mode);
            return 2;
        }
        say("swap: FX_GLIDE_SWAPINTERVAL=-1 (each grBufferSwap's own interval)");
    }
    if (g_bpp) {
        /* residue's depth, where Glide reads it: our fork takes FX_GLIDE_BPP
         * 32 as a 32-bit pixel format (24/8 aux buffer) and anything but 32
         * or 15 - "16" - as 16 bpp, so an inherited 32 is overridden too.
         * do_residue checks the depth the mode really opened at. */
        if (!glide_env("FX_GLIDE_BPP", g_bpp == 32 ? "32" : "16")) {
            say("RESULT {\"mode\":\"residue\",\"error\":\"FX_GLIDE_BPP could not be set\"}");
            return 2;
        }
        say("residue: FX_GLIDE_BPP=%d", g_bpp);
    }
    g_dll = LoadLibraryA(O.dll);
    if (!g_dll || !bind_glide()) {
        /* the path JSON-escaped: a bare C:\... made this RESULT unparsable,
         * so the host saw "unparsable RESULT line" instead of the reason */
        DWORD le = GetLastError();
        char dll[2 * MAX_PATH + 8];
        json_esc(dll, sizeof dll, O.dll);
        say("RESULT {\"error\":\"cannot load %s (%lu)\"}", dll, (unsigned long)le);
        return 3;
    }
    say("step: grGlideInit");
    p_grGlideInit();
    if (p_grSstSelect)
        p_grSstSelect(0);
    if (p_grGetString)
        say("GR_HARDWARE: %s", p_grGetString(GR_HARDWARE));
    {
        /* an AA open only on a Glide that says it carries the SLI/AA guards -
         * checked here, after grGlideInit and before anything opens: the
         * DLL on the box is whatever was staged, and nothing else checks it */
        const char *ext = p_grGetString ? p_grGetString(GR_EXTENSION) : NULL;
        const int guarded = glide_guarded(ext);
        say("GR_EXTENSION:%s", ext ? ext : " (none)");
        say("guard: RETRO3DFX_SLIAA_GUARD %s; RETRO3DFX_AA_TRACE %s", guarded ? "present" : "ABSENT",
            ext && strstr(ext, " RETRO3DFX_AA_TRACE ") ? "present" : "ABSENT");
        if (g_eff_aa && !guarded) {
            char jd[2 * MAX_PATH], jw[2 * sizeof g_eff_why];
            say("RESULT {\"mode\":\"%s\",\"error\":\"AA open refused: %s has no "
                "RETRO3DFX_SLIAA_GUARD in GR_EXTENSION - a Glide without the SLI/AA guards "
                "froze .124 on cfg 1 (%s)\",\"unguarded_glide\":true}", O.mode,
                json_esc(jd, sizeof jd, O.dll), json_esc(jw, sizeof jw, g_eff_why));
            if (!shutdown_glide())
                return left_for_exit("grGlideShutdown");
            return 13;
        }
    }
    hwnd = make_window(O.w, O.h);

    if (!strcmp(O.mode, "cycle")) {
        int ok = 0, wrong_hz = 0, glide_failed = 0;
        const char *refused = NULL;
        double t0 = now_s();
        for (c = 0; c < O.cycles && !g_focus_lost; c++) {
            int f;
            ctx = open_board(hwnd, rescode, hzcode);
            if (!ctx) {
                refused = g_vcr_pace_why;
                glide_failed = !refused;
                say("  cycle %d: open REFUSED%s%s", c, refused ? " by the pace gate: " : "",
                    refused ? refused : "");
                break;
            }
            if (!refresh_ok()) {
                wrong_hz = 1;
                if (!close_board(ctx))
                    return left_for_exit("grSstWinClose");
                break;
            }
            flat_state();
            for (f = 0; f < 20 && !g_focus_lost; f++) {
                p_grBufferClear(0x00102030u + (unsigned)f, 0, 0xffff);
                p_grConstantColorValue(0xff000000u | (unsigned)(c * 997 + f * 31));
                quad(0, 0, (float)O.w, (float)O.h);
                p_grBufferSwap(0);
                pump();
            }
            p_grFinish();
            say("  cycle %d: chips %d, closing", c, chips_in_use());
            if (!close_board(ctx))
                return left_for_exit("grSstWinClose");
            pump();
            if (!g_focus_lost)
                ok++;
        }
        trace_check("after the cycles");
        /* seconds is the wall clock, pace included; paced_s is the part spent
         * waiting out vcr_pace.h's floor, so seconds - paced_s is the board's */
        if (refused)
            say("RESULT {\"mode\":\"cycle\",\"res\":\"%s\",\"cfg\":%d,\"cycles\":%d,"
                "\"cycles_asked\":%d,\"ok\":%d,\"error\":\"grSstWinOpen not made: %s\"%s}",
                O.res, O.cfg, O.cycles, cycles_asked, ok, refused, tail_json());
        else if (glide_failed)
            /* Glide itself refused: a RESULT without "error" read as a pass
             * to every runner that counts errors (pre-existing, found 09-26) */
            say("RESULT {\"mode\":\"cycle\",\"res\":\"%s\",\"cfg\":%d,\"cycles\":%d,"
                "\"cycles_asked\":%d,\"ok\":%d,\"error\":\"grSstWinOpen failed at cycle %d\"%s}",
                O.res, O.cfg, O.cycles, cycles_asked, ok, ok, tail_json());
        else if (wrong_hz)
            say("RESULT {\"mode\":\"cycle\",\"res\":\"%s\",\"cfg\":%d,\"cycles\":%d,"
                "\"cycles_asked\":%d,\"ok\":%d,\"error\":\"opened at %d Hz, not the %d Hz"
                " asked\",\"opened_hz\":%d}", O.res, O.cfg, O.cycles, cycles_asked, ok,
                g_opened_hz, O.hz, g_opened_hz);
        else
            say("RESULT {\"mode\":\"cycle\",\"res\":\"%s\",\"cfg\":%d,\"cycles\":%d,"
                "\"cycles_asked\":%d,\"ok\":%d,\"seconds\":%.2f,\"paced_s\":%.2f%s}", O.res,
                O.cfg, O.cycles, cycles_asked, ok, now_s() - t0, g_paced_s, tail_json());
        rc = refused ? 10 : wrong_hz ? 11 : g_focus_lost ? 12 : ok == O.cycles ? 0 : 8;
    } else {
        ctx = open_board(hwnd, rescode, hzcode);
        if (!ctx) {
            if (g_vcr_pace_why) {
                say("RESULT {\"mode\":\"%s\",\"error\":\"grSstWinOpen not made: %s\"}",
                    O.mode, g_vcr_pace_why);
                return 10;
            }
            say("RESULT {\"mode\":\"%s\",\"error\":\"grSstWinOpen refused\"}", O.mode);
            if (!shutdown_glide())
                return left_for_exit("grGlideShutdown");
            return 5;
        }
        if (!refresh_ok()) {
            say("RESULT {\"mode\":\"%s\",\"error\":\"opened at %d Hz, not the %d Hz asked\","
                "\"opened_hz\":%d}", O.mode, g_opened_hz, O.hz, g_opened_hz);
            if (!close_board(ctx))
                return left_for_exit("grSstWinClose");
            if (!shutdown_glide())
                return left_for_exit("grGlideShutdown");
            return 11;
        }
        say("chips in use: %d", chips_in_use());
        trace_check("after grSstWinOpen");
        if (!strcmp(O.mode, "fill")) {
            rc = do_fill();
        } else if (!strcmp(O.mode, "bands")) {
            rc = do_bands();
        } else if (!strcmp(O.mode, "texmem")) {
            rc = do_texmem();
        } else if (!strcmp(O.mode, "edges")) {
            rc = do_edges();
        } else if (!strcmp(O.mode, "tbuffer")) {
            rc = do_tbuffer();
        } else if (!strcmp(O.mode, "tris")) {
            rc = do_tris();
        } else if (!strcmp(O.mode, "overlap")) {
            rc = do_overlap();
        } else if (!strcmp(O.mode, "residue")) {
            rc = do_residue();          /* G03: leaves its classes; the close below is clean */
        } else if (!strcmp(O.mode, "abandon")) {
            int f;
            flat_state();
            for (f = 0; f < 30 && !g_focus_lost; f++) {
                p_grBufferClear(0x00400000u, 0, 0xffff);
                p_grConstantColorValue(0xff00ff00u);
                quad(0, 0, (float)O.w / 2, (float)O.h / 2);
                p_grBufferSwap(1);
                pump();
            }
            say("RESULT {\"mode\":\"abandon\",\"res\":\"%s\",\"cfg\":%d,\"chips\":%d,"
                "\"note\":\"exiting WITHOUT grSstWinClose/grGlideShutdown\"%s}",
                O.res, O.cfg, chips_in_use(), tail_json());
            /* ExitProcess skips atexit, so vcr_pace.h's exit hold would not
             * run - and this exit IS the switch out: run that hold here. It
             * holds the mode for the floor and stamps the revert AHEAD, which
             * is what this exit needs: the dying glide3x's DLL_PROCESS_DETACH
             * shuts Glide down - seconds of idle waits - before its
             * RestoreDisplayMode, long after a stamp made now */
            vcr_pace_at_exit();
            ExitProcess(0);
        } else {
            say("RESULT {\"error\":\"unknown mode %s\"}", O.mode);
            rc = 2;
        }
        say("step: grSstWinClose");
        if (!close_board(ctx))
            return left_for_exit("grSstWinClose");
    }
    say("step: grGlideShutdown");
    if (!shutdown_glide())
        return left_for_exit("grGlideShutdown");
    if (hwnd)
        DestroyWindow(hwnd);
    say("done rc=%d", rc);
    return rc;
}
