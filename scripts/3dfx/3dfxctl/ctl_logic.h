/*
 * ctl_logic.h - the 3dfx Control Panel's settings table and every decision it
 * makes, as pure C: no Win32, no CRT beyond <string.h>/<stdlib.h>. 3dfxctl.c
 * is the Win32 glue around it; tests/native/test_3dfxctl_logic.c compiles THIS
 * file, and tests/python/test_3dfxctl_settings.py parses the table below and
 * checks every name against the source that reads it.
 *
 * THE RULE THE TABLE KEEPS: a control whose value the stack never reads is not
 * in the table. A setting that "applies" and changes nothing is this project's
 * signature failure (a tool reporting success and being believed), so every
 * row names a value that OUR stack reads, in the place it reads it, and says
 * when that read happens:
 *
 *   CTL_ST_GLIDE  REG_SZ under HKLM\<getRegPath()>, the key our h5 Glide's
 *                 hwcGetenv() reads (minihwc.c getRegPath: Services\3dfxvs\
 *                 Device0\glide when Services\3dfxvs\Device0 exists, else
 *                 Services\banshee\Device0\glide). hwcGetenv looks at the
 *                 process environment first, then HKCU, then HKLM - so a copy in
 *                 either of those OVERRIDES what the panel writes, and the panel
 *                 says so. Read when a Glide or OpenGL program starts (gpci.c
 *                 _GlideInitEnvironment) or opens the board (hwcInitVideo).
 *   CTL_ST_ENV    REG_SZ in HKCU\Environment + WM_SETTINGCHANGE("Environment"):
 *                 for names our MesaFX ICD reads with plain getenv() - it never
 *                 looks at the registry - and for the two it DEFAULTS into the
 *                 process environment itself (fxapi.c: FX_GLIDE_SWAPINTERVAL=0,
 *                 FX_GLIDE_SWAPPENDINGCOUNT=2 when unset), which would shadow a
 *                 Glide-registry value in every OpenGL game. Explorer re-reads
 *                 the environment on the broadcast, so programs started from the
 *                 desktop or Start menu after Apply see it; a program started by
 *                 something that was already running (the retro agent's LAUNCH
 *                 or EXEC) keeps that parent's old environment. A name ONLY the
 *                 ICD reads arrives with the ICD build that reads it, so the
 *                 panel also asks the installed ICDs (ctl_icd_ignores): the
 *                 system ICD and every game-local copy of ours (retrogl.dll in a
 *                 game folder) that does not carry the name would ignore it, and
 *                 the row says which, instead of letting Apply look like it did
 *                 something.
 *   CTL_ST_DIAG   REG_DWORD under HKLM\SYSTEM\CurrentControlSet\Services\vcrmp\
 *                 Diag - ONLY the four switches the kernel reads without a
 *                 reboot (ctl_diag_name_ok). "Off" deletes the VALUE, never the
 *                 key: that key also holds the driver's flushed phase history
 *                 and the safety kill switches.
 *   CTL_ST_DISPLAY the desktop's refresh rate, changed by the panel through
 *                 tools/vcr_pace.h and only to a rate the driver enumerates.
 *   CTL_ST_V_*    the VINTAGE 3dfxvs driver's keys (Device0 / D3D / glide),
 *                 carried over from the first 3dfxctl for boxes on that lane.
 */
#ifndef CTL_LOGIC_H
#define CTL_LOGIC_H

#include <string.h>
#include <stdlib.h>

/* every decision is a static function; a program need not use them all */
#if defined(__GNUC__)
#define CTL_FN static __attribute__((unused))
#else
#define CTL_FN static
#endif

/* ---- enums -------------------------------------------------------------------- */

#define CTL_LANE_VCR        0x1     /* OUR stack: vcr-kmd + h5 Glide + MesaFX ICD */
#define CTL_LANE_VINTAGE    0x2     /* the vintage 3dfxvs driver (retro-3dfx / AmigaMerlin) */

enum { CTL_TAB_OVERVIEW, CTL_TAB_3D, CTL_TAB_AA, CTL_TAB_GL, CTL_TAB_DISPLAY, CTL_TAB_CLOCK,
       CTL_TAB_ADV, CTL_NTABS };

enum {
    CTL_ST_GLIDE = 1,       /* HKLM\<glide key> REG_SZ */
    CTL_ST_ENV,             /* HKCU\Environment REG_SZ */
    CTL_ST_DIAG,            /* HKLM\...\vcrmp\Diag REG_DWORD */
    CTL_ST_DISPLAY,         /* the desktop mode's refresh rate */
    CTL_ST_V_DEV0,          /* vintage: ...\3dfxvs\Device0 */
    CTL_ST_V_D3D,           /* vintage: ...\3dfxvs\Device0\D3D */
    CTL_ST_V_GLIDE          /* vintage: ...\3dfxvs\Device0\glide */
};

enum {
    CTL_K_CHOICE = 1,       /* combo over choices[] */
    CTL_K_CHECK,            /* checkbox: choices[0] = off, choices[1] = on */
    CTL_K_FLOAT,            /* slider fmin..fmax; the stack default is written as "absent" */
    CTL_K_GLIDE_REFRESH,    /* combo: Auto + the refresh rates the driver enumerates */
    CTL_K_DESK_REFRESH,     /* combo: the rates the driver enumerates for the desktop mode */
    CTL_K_AA,               /* combo: the SLI/AA configurations (ctl_aa_*) */
    CTL_K_V_INT,            /* vintage: a number in an edit box */
    CTL_K_V_GAMMA           /* vintage: a gamma number expanded to a REG_BINARY LUT */
};

enum {
    CTL_WHEN_LAUNCH = 1,    /* read when a game starts / opens the board: the next game */
    CTL_WHEN_EXPLORER,      /* environment: games started from the desktop/Start menu after Apply */
    CTL_WHEN_NOW,           /* applied by the panel now (a paced display change) */
    CTL_WHEN_REBOOT         /* vintage lane: boot, mode set or game start (its driver's rule) */
};

#define CTL_F_R_GLIDE       0x001   /* our h5 Glide reads it (hwcGetenv: env, HKCU, HKLM) */
#define CTL_F_R_ICD         0x002   /* our MesaFX ICD reads it (getenv, or Glide's hwcGetenv) */
#define CTL_F_R_KERNEL      0x004   /* vcr-kmd reads it (VcrDiagGet) */
#define CTL_F_EXPERIMENTAL  0x008   /* not proven on silicon: said on the control */
#define CTL_F_DWORD         0x010   /* vintage: REG_DWORD instead of REG_SZ */
#define CTL_F_NEEDS_PLUGIN  0x020   /* only meaningful when 3dfxspl3.dll is installed */
#define CTL_F_TRIPLE        0x040   /* name is "A|B|C": one control writes all three */
#define CTL_F_DESKTOP_GAMMA 0x080   /* vintage GammaTable: clamped so it cannot wash out */
#define CTL_F_AA_QUALITY    0x100   /* 2.4.1: a value arms an anti-aliasing path then never run
                                     * on this board (it ran on .124 on 2026-12-16/17:
                                     * perf_1216/quincunx; our h5 Glide's AA resolve filters write
                                     * slave-chip scaler registers at the next AA open):
                                     * listed only while experimental AA is allowed, written
                                     * only with the AA confirmation, deleted by "Disarm AA
                                     * now" (ctl_choice_listed, ctl_aa_quality_needs_consent) */

/* a choice's value: NULL = the value is ABSENT (deleted) = the stack's own default.
 * cap (2.3.0): NULL = honoured by every reader that carries the row's NAME (every
 * choice that predates 2.3.0); else the capability marker a reader must carry for
 * this VALUE - a value newer than its row is offered only where an examined image
 * of ITS reader declares it (ctl_choice_state): CTL_CAP_ICD for our ICD (fork
 * retro3dfx-gl fxcaps.h, ICD 0.1.93+), CTL_CAP_GLIDE for our h5 Glide (2.4.0; fork
 * retro3dfx-glide gcaps.h / hwcaaf.c). "=*" = the reader declares any value of the
 * documented type (a key code, a number). */
typedef struct ctl_choice {
    const char *label;
    const char *value;
    const char *cap;
} ctl_choice;
#define CTL_CAP_ICD(var, val)   "RETROGL_CAP:" var "=" val
#define CTL_CAP_GLIDE(var, val) "RETRO3DFX_CAP:" var "=" val

typedef struct ctl_row {
    int         id;
    unsigned    lanes;
    int         tab;
    int         store;
    const char *name;
    int         kind;
    int         when;
    unsigned    flags;
    const ctl_choice *choices;
    float       fmin, fmax, fdef;
    const char *group;
    const char *label;
    const char *help;
    const char *vdflt;      /* vintage choice rows: the value its driver assumes when absent */
} ctl_row;

enum {
    CTL_ID_VSYNC = 1, CTL_ID_QUEUE, CTL_ID_GLIDE_REFRESH, CTL_ID_LOD_DITHER,
    CTL_ID_ALPHA_DITHER, CTL_ID_OVERLAY, CTL_ID_GLIDE_GAMMA, CTL_ID_APP_GAMMA,
    CTL_ID_NO_PLUGIN, CTL_ID_GL_GAMMA, CTL_ID_GL_DITHER, CTL_ID_GL_LODBIAS, CTL_ID_AA,
    CTL_ID_DESK_REFRESH, CTL_ID_2D_TEXT, CTL_ID_2D_PAT, CTL_ID_2D_LINE,
    CTL_ID_GL_TEXCOMPRESS,  /* new ids go last: an existing row keeps its number */
    CTL_ID_GL_COLOR16, CTL_ID_GL_EMULATE, CTL_ID_GL_DOT3, CTL_ID_GL_CUBEMAP,
    CTL_ID_GL_STENCIL2S, CTL_ID_GL_ZBIAS, CTL_ID_GL_AALODBIAS, CTL_ID_GL_TNLCOMPACT, /* 2.3.0 */
    CTL_ID_GL_TNLREUSE, CTL_ID_OSD, CTL_ID_OSD_KEY, CTL_ID_OSD_POS, CTL_ID_AA_FILTER,
    CTL_ID_AA_LODBIAS, CTL_ID_AA8_ROOKS,                                           /* 2.4.0 */
    CTL_ID_GL_VBO,                                                                 /* 2.4.4 */
    /* vintage lane */
    CTL_ID_V_CLOCK = 100, CTL_ID_V_VSYNC_GLIDE, CTL_ID_V_VSYNC_D3D, CTL_ID_V_REFRESH,
    CTL_ID_V_DESK_GAMMA, CTL_ID_V_GLIDE_GAMMA, CTL_ID_V_SLIAA, CTL_ID_V_BAND,
    CTL_ID_V_OVERLAY, CTL_ID_V_DITHER, CTL_ID_V_LODBIAS, CTL_ID_V_FIFO, CTL_ID_V_TILED,
    CTL_ID_V_LOG
};

/* ---- where things live ---------------------------------------------------------- */

/* minihwc.c getRegPath(), the NT 5.x branch - pinned to that source by
 * tests/python/test_3dfxctl_settings.py */
#define CTL_KEY_3DFXVS_DEV0  "SYSTEM\\CurrentControlSet\\Services\\3dfxvs\\Device0"
#define CTL_KEY_GLIDE_3DFXVS "SYSTEM\\CurrentControlSet\\Services\\3dfxvs\\Device0\\glide"
#define CTL_KEY_GLIDE_BANSHEE "SYSTEM\\CurrentControlSet\\Services\\banshee\\Device0\\glide"
#define CTL_KEY_DIAG         "SYSTEM\\CurrentControlSet\\Services\\vcrmp\\Diag"
#define CTL_KEY_USER_ENV     "Environment"
#define CTL_KEY_SYSTEM_ENV   "SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Environment"
#define CTL_KEY_V_DEV0       CTL_KEY_3DFXVS_DEV0
#define CTL_KEY_V_D3D        "SYSTEM\\CurrentControlSet\\Services\\3dfxvs\\Device0\\D3D"
#define CTL_KEY_V_GLIDE      CTL_KEY_GLIDE_3DFXVS
/* the live clock's "use it again after a restart" (ctl_clock_startup): the
 * panel's own key, the logon Run value that re-applies it, and Windows' own
 * record of its last ORDERLY shutdown */
#define CTL_KEY_PANEL        "SOFTWARE\\3dfxctl"
#define CTL_KEY_RUN          "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Run"
#define CTL_RUN_CLOCK        "3dfxctlClock"
#define CTL_KEY_WINDOWS      "SYSTEM\\CurrentControlSet\\Control\\Windows"

/* The key our Glide reads on XP, decided the way it decides it. */
CTL_FN const char *ctl_glide_regpath(int has_3dfxvs_device0)
{
    return has_3dfxvs_device0 ? CTL_KEY_GLIDE_3DFXVS : CTL_KEY_GLIDE_BANSHEE;
}

/* The ONLY Diag values the panel may write: read by the kernel at every
 * SLI_AA_REQUEST (SliAA, vcrmp_multi.c sli_aa_allowed) or at every
 * IOCTL_VCR_INFO, i.e. every new PDEV (the Accel2D* three, vcrmp.c). Boot-time
 * switches (D3D32, Reset3D, Accel2D, D3D, TexPortFlush, AllowPoke, Disable ...)
 * would need a reboot, and the diagnostics (SliPersistAll, SliAAVendorRecipe,
 * SliAAReadback, FlipDeadline, DebugPort, EdidFilter, Ddc, Mon*) are for
 * supervised runs - none of them is ever written. */
CTL_FN int ctl_diag_name_ok(const char *name)
{
    static const char *const ok[] = { "SliAA", "Accel2DText", "Accel2DPattern", "Accel2DLine" };
    unsigned i;
    if (!name)
        return 0;
    for (i = 0; i < sizeof ok / sizeof ok[0]; i++)
        if (strcmp(name, ok[i]) == 0)
            return 1;
    return 0;
}

/* ---- the choices ---------------------------------------------------------------- */

static const ctl_choice ctl_c_vsync[] = {
    { "Default - OpenGL off, Glide: the game decides", NULL },
    { "Off - never wait (fastest, may tear)", "0" },
    { "On - every retrace (no tearing)", "1" },
    { "On - every 2nd retrace (half rate)", "2" },
    { NULL, NULL } };
static const ctl_choice ctl_c_queue[] = {
    { "Default - OpenGL 2, Glide games 3", NULL },
    { "0 - wait for each frame (lowest input lag, slowest)", "0" },
    { "1 frame", "1" },
    { "2 frames", "2" },
    { "3 frames (smoothest)", "3" },
    { NULL, NULL } };
static const ctl_choice ctl_c_onoff[] = {
    { "Off (default)", NULL },
    { "On", "1" },
    { NULL, NULL } };
static const ctl_choice ctl_c_alpha[] = {
    { "Sharper - no dither subtraction (default)", NULL },
    { "Smoother - dither subtraction on", "3" },
    { NULL, NULL } };
static const ctl_choice ctl_c_overlay[] = {
    { "Optimal - 2x2 below 1024 wide, else 4x1 (default)", NULL },
    { "4x1 filter at every resolution", "2" },
    { "2x2 filter wherever the board allows (4x1 in SLI)", "3" },
    { "Off - no filter (the 16-bit dither shows)", "-1" },
    { NULL, NULL } };
static const ctl_choice ctl_c_appgamma[] = {
    { "Games may set their own gamma (default)", NULL },
    { "Lock gamma to the value above", "0" },
    { NULL, NULL } };
static const ctl_choice ctl_c_noplugin[] = {
    { "Play the 3dfx splash plugin (default)", NULL },
    { "Skip the splash plugin", "1" },
    { NULL, NULL } };
static const ctl_choice ctl_c_gldither[] = {
    { "4x4 - smoother gradients (default)", NULL },
    { "2x2 - Glide's own pattern", "0" },
    { NULL, NULL } };
/* 2.3.0: the default label was "Sharp - a -0.5 bias" - the ICD's default until
 * 0.1.86, which made it NO bias (fxsetup.c: FX_LOD_BIAS unset = 0; A/B/A on .124,
 * 2026-12-06: RtCW 52.5 / 63.6 / 52.2 fps at -0.5 / 0 / -0.5). "0" stays a choice
 * so a value stored by an older panel still matches. */
static const ctl_choice ctl_c_lodbias[] = {
    { "None - exactly what the game asks (default)", NULL },
    { "Sharp - -0.5 (the pre-0.1.86 default; costs fill)", "-0.5" },
    { "Sharper - -1.0 (may shimmer)", "-1.0" },
    { "Neutral - 0 (the same as the default)", "0" },
    { "Softer - +0.5", "0.5" },
    { NULL, NULL } };
/* texture compression (user decision 2026-12-15: "default to compressed, but
 * allow me to change it"), read by ICD 0.1.89+ (fxtexcomp.h fxtc_mode, once at
 * the first board open): ABSENT = a game's compressed internal format is stored
 * compressed, S3TC/DXTn as FXT1 (0.1.86's storage, the default); "0" = stored
 * as plain GL_RGB/GL_RGBA. ICD 0.1.92+ also reads "force" (fxtexcomp.h
 * FXTC_FORCE): every compressed request as under the default, AND a plain
 * RGB/RGBA 2D texture the game did not ask to compress stored as FXT1 too (not
 * alpha, luminance or intensity textures, nor one the game keeps updating) - so
 * under Force a game that does not ask, Quake III by its own default included,
 * is compressed as well. 0.1.89-0.1.91 read "force" as an unknown word (the
 * default), so Force is offered only where an ICD declares
 * RETROGL_CAP:RETROGL_TEXCOMPRESS=force (0.1.93+; 0.1.92 implements it and
 * declares nothing). */
static const ctl_choice ctl_c_texcompress[] = {
    { "Game decides (default)", NULL },
    { "Off - full-quality textures", "0" },
    /* 2.3.0: measured +3 to +35 % on ICD 0.1.92 (perf_1215/forcefxt1). 2.4.0: the
     * label no longer says "every texture" - alpha/luminance textures and ones the
     * game updates in place stay as asked (fxtexcomp.h fxtc_plain_base) */
    { "Force - plain textures compressed too (FXT1, fastest)", "force",
      CTL_CAP_ICD("RETROGL_TEXCOMPRESS", "force") },
    { NULL, NULL } };
/* ---- 2.3.0: ICD 0.1.90+ real 16-bit colour, and ICD 0.1.93's DOOM 3-class
 * features (fork retro3dfx-gl fxdoom3.h; research voodoo-cleanroom/docs/research/
 * doom3-v5). Every value but the default is a gated choice (fxcaps.h).
 * 2.4.0: real 16-bit colour follows the GAME'S display mode, not the desktop's,
 * and only through the ICD's own wglChoosePixelFormat (fxcolor16.h): the labels
 * said "on a 16-bit desktop", which is neither. */
static const ctl_choice ctl_c_color16[] = {
    { "Off - a 24/32-bit request gets 32-bit colour (default)", NULL },
    { "On - 16-bit colour when the game's display mode is 16-bit", "1" },
    { NULL, NULL } };
static const ctl_choice ctl_c_emulate[] = {
    { "DOOM 3 only (default)", NULL },
    { "Every OpenGL game", "all", CTL_CAP_ICD("RETROGL_EMULATE", "all") },
    { "No game - the plain extension list", "0", CTL_CAP_ICD("RETROGL_EMULATE", "0") },
    { NULL, NULL } };
static const ctl_choice ctl_c_dot3[] = {
    { "Bump mapping on - per-vertex light, per-surface bumps (default)", NULL },
    { "Bump mapping on - one light direction per surface", "draw",
      CTL_CAP_ICD("RETROGL_DOT3", "draw") },
    { "Skip the bump pass - fastest, flat lighting", "skip",
      CTL_CAP_ICD("RETROGL_DOT3", "skip") },
    { "Off - not offered (DOOM 3 will not start)", "0", CTL_CAP_ICD("RETROGL_DOT3", "0") },
    { NULL, NULL } };
/* 2.4.6: ICD 0.1.99 (fork retro3dfx-099-facedefault, fxdoom3.h fxcm_active) made the
 * absent value "doom3" - face by face where the emulation applies (DOOM 3), skip
 * elsewhere - so the default choice says so, and skip became a value to write (declared
 * by every ICD since 0.1.93). Under an ICD of 0.1.98 or earlier absent is still skip
 * everywhere; the help says so. */
static const ctl_choice ctl_c_cubemap[] = {
    { "On - DOOM 3 draws skies/reflections face by face (default)", NULL },
    /* 2.4.0: ICD 0.1.94 (fork retro3dfx-094-cube, fxcube.h) */
    { "On - skies and reflections drawn on the card, face by face", "face",
      CTL_CAP_ICD("RETROGL_CUBEMAP", "face") },
    { "On - for bump mapping only; skies/reflections not drawn", "skip",
      CTL_CAP_ICD("RETROGL_CUBEMAP", "skip") },
    { "Off - not offered (DOOM 3 will not start)", "0", CTL_CAP_ICD("RETROGL_CUBEMAP", "0") },
    { NULL, NULL } };
static const ctl_choice ctl_c_stencil2s[] = {
    { "On - each shadow volume transformed once (default)", NULL },
    { "Off - the game draws every volume twice", "0", CTL_CAP_ICD("RETROGL_STENCIL2S", "0") },
    { NULL, NULL } };
/* ICD 0.1.93 RETROGL_AA_LOD_BIAS (fxdoom3.h fxaalb_bias), only while a game
 * renders with anti-aliasing; research doom3-v5/r08 section 9 */
static const ctl_choice ctl_c_aalodbias[] = {
    { "None (default)", NULL },
    { "Automatic - -0.5 under any AA", "auto", CTL_CAP_ICD("RETROGL_AA_LOD_BIAS", "auto") },
    { "-1.0 - sharper (4x/8x)", "-1.0", CTL_CAP_ICD("RETROGL_AA_LOD_BIAS", "-1.0") },
    { "-1.5 - sharpest (8x only; may shimmer)", "-1.5", CTL_CAP_ICD("RETROGL_AA_LOD_BIAS", "-1.5") },
    { NULL, NULL } };
/* ICD 0.1.93 RETROGL_TNL_COMPACT (tnl/t_array_api.c) */
static const ctl_choice ctl_c_tnlcompact[] = {
    { "On - shared vertices transformed once (default)", NULL },
    { "Off - one transform per index, as before", "0", CTL_CAP_ICD("RETROGL_TNL_COMPACT", "0") },
    { NULL, NULL } };
static const ctl_choice ctl_c_zbias[] = {
    { "On - the card's own depth bias (default)", NULL },
    { "Off - computed for every triangle", "0", CTL_CAP_ICD("RETROGL_ZBIAS", "0") },
    { NULL, NULL } };
/* ---- 2.4.0 ------------------------------------------------------------------------
 * ICD 0.1.94 RETROGL_TNL_REUSE (fork retro3dfx-094-reuse, tnl/t_reuse.h tnlr_mode):
 * unset/"0" = off, "doom3" = on only where RETROGL_EMULATE applies (an image called
 * doom3*.exe by default), "1" = on in every process. Experimental: off until
 * measured on .124, and never in a preset. */
static const ctl_choice ctl_c_tnlreuse[] = {
    { "Off - every draw transformed (default)", NULL },
    { "On for DOOM 3 only (where the emulation applies)", "doom3",
      CTL_CAP_ICD("RETROGL_TNL_REUSE", "doom3") },
    { "On for every OpenGL game", "1", CTL_CAP_ICD("RETROGL_TNL_REUSE", "1") },
    { NULL, NULL } };
/* ---- 2.4.4 ------------------------------------------------------------------------
 * ICD 0.1.95 RETROGL_VBO (fork retro3dfx-095-vboguard, tnl/t_vboguard.h tnlv_vbo_mode):
 * unset/"doom3" = GL_ARB_vertex_buffer_object withheld where RETROGL_EMULATE applies
 * (an image called doom3*.exe by default), "1" = offered to every process (0.1.94's
 * behaviour, now behind the guard), "0" = offered to none. The ICD also takes "all" and
 * "none"; the panel writes the digits. */
static const ctl_choice ctl_c_vbo[] = {
    { "All but DOOM 3 - where the emulation applies (default)", NULL },
    { "Every OpenGL game, DOOM 3 too - its blends come out wrong", "1",
      CTL_CAP_ICD("RETROGL_VBO", "1") },
    { "No game", "0", CTL_CAP_ICD("RETROGL_VBO", "0") },
    { NULL, NULL } };
/* our h5 Glide's on-screen statistics (fork retro3dfx-osd, gosd.h gosd_parse_*,
 * declared in gcaps.h), read through hwcGetenv - the Glide key, like the other
 * Glide rows */
static const ctl_choice ctl_c_osd[] = {
    { "Off (default)", NULL },
    { "Frame rate", "fps", CTL_CAP_GLIDE("FX_GLIDE_OSD", "fps") },
    { "Full statistics", "full", CTL_CAP_GLIDE("FX_GLIDE_OSD", "full") },
    { NULL, NULL } };
/* a Windows virtual-key code, decimal (gosd_parse_key: 1..254); the build declares
 * any code ("=*") */
static const ctl_choice ctl_c_osdkey[] = {
    { "None (default)", NULL },
    { "Scroll Lock", "145", CTL_CAP_GLIDE("FX_GLIDE_OSD_KEY", "*") },
    { "F11", "122", CTL_CAP_GLIDE("FX_GLIDE_OSD_KEY", "*") },
    { "Pause", "19", CTL_CAP_GLIDE("FX_GLIDE_OSD_KEY", "*") },
    { NULL, NULL } };
static const ctl_choice ctl_c_osdpos[] = {
    { "Top left (default)", NULL },
    { "Top right", "tr", CTL_CAP_GLIDE("FX_GLIDE_OSD_POS", "tr") },
    { "Bottom left", "bl", CTL_CAP_GLIDE("FX_GLIDE_OSD_POS", "bl") },
    { "Bottom right", "br", CTL_CAP_GLIDE("FX_GLIDE_OSD_POS", "br") },
    { NULL, NULL } };
/* our h5 Glide's anti-aliasing resolve filters (fork retro3dfx-quincunx,
 * minihwc/h5aafilter.h; declared in hwcaaf.c's capability blob). ANY value of the
 * three - "0" included - arms the filter hooks (hwcAafOn), so the default is the
 * ABSENT value, never an explicit "stock"/"0" */
static const ctl_choice ctl_c_aafilter[] = {
    { "Stock - the card's own sample merge (default)", NULL },
    { "Quincunx sharper", "qx_sharp", CTL_CAP_GLIDE("FX_GLIDE_AA_FILTER", "qx_sharp") },
    { "Quincunx smoother", "qx_smooth", CTL_CAP_GLIDE("FX_GLIDE_AA_FILTER", "qx_smooth") },
    { NULL, NULL } };
static const ctl_choice ctl_c_aalod[] = {
    { "None (default)", NULL },
    { "Automatic - by the anti-aliasing mode", "auto",
      CTL_CAP_GLIDE("FX_GLIDE_AA_LOD_BIAS", "auto") },
    { "-0.25", "-0.25", CTL_CAP_GLIDE("FX_GLIDE_AA_LOD_BIAS", "-0.25") },
    { "-0.5", "-0.5", CTL_CAP_GLIDE("FX_GLIDE_AA_LOD_BIAS", "-0.5") },
    { "-0.75", "-0.75", CTL_CAP_GLIDE("FX_GLIDE_AA_LOD_BIAS", "-0.75") },
    { "-1.0", "-1.0", CTL_CAP_GLIDE("FX_GLIDE_AA_LOD_BIAS", "-1.0") },
    { "-1.5 (may shimmer)", "-1.5", CTL_CAP_GLIDE("FX_GLIDE_AA_LOD_BIAS", "-1.5") },
    { "-2.0 (shimmers)", "-2.0", CTL_CAP_GLIDE("FX_GLIDE_AA_LOD_BIAS", "-2.0") },
    { NULL, NULL } };
static const ctl_choice ctl_c_aa8rooks[] = {
    { "Off - the stock 8x pattern (default)", NULL },
    { "On - 8 rooks: one sample per row and column", "1",
      CTL_CAP_GLIDE("FX_GLIDE_AA8_ROOKS", "1") },
    { NULL, NULL } };
static const ctl_choice ctl_c_2d[] = {
    { "Off - GDI draws it (default)", NULL },
    { "On - the 2D engine draws it", "1" },
    { NULL, NULL } };
/* pattern fills and lines: ON by default since vcr-kmd 2026-09-28 (the
 * miniport reads Diag\Accel2DPattern / Accel2DLine with a default of 1), so
 * ABSENT means on and the off switch is an explicit 0 */
static const ctl_choice ctl_c_2d_on[] = {
    { "On - the 2D engine draws it (default)", NULL },
    { "Off - GDI draws it", "0" },
    { NULL, NULL } };

/* Which choice a CHECKBOX row's tick means. Normally choices[1] (off by
 * default, "1" when on); for a default-ON row (ctl_c_2d_on) the tick is
 * choices[0] - "On", stored as ABSENT - and choices[1] ("0") is the untick.
 * The 2.0 panel ticked a box only for choices[1], so on .124 (2026-09-28) both
 * 2D rows showed UNTICKED while the driver reported patterns and lines ON, and
 * ticking one would have written 0 - turning the engine OFF. */
static __inline int ctl_check_index(const ctl_choice *c)
{
    return c == ctl_c_2d_on ? 0 : 1;
}

/* a choice's value against a row's pending state; NULL means absent */
static __inline int ctl_value_matches(const char *want, int present, const char *have)
{
    if (!want)
        return !present;
    return present && have && !strcmp(want, have);
}

/* vintage lane (carried over from the first 3dfxctl) */
static const ctl_choice ctl_c_v_clock[] = {
    { "Auto (BIOS / stock 166 MHz)", "0" }, { "143 MHz (conservative)", "143" },
    { "150 MHz", "150" }, { "166 MHz (stock)", "166" }, { "183 MHz (overclock)", "183" },
    { "200 MHz (overclock)", "200" }, { NULL, NULL } };
static const ctl_choice ctl_c_v_vsync_glide[] = {
    { "Software controlled (app decides)", "-1" }, { "Off (no vblank wait)", "0" },
    { "On - every vblank (recommended)", "1" }, { "On - every 2nd vblank (half)", "2" },
    { NULL, NULL } };
static const ctl_choice ctl_c_v_vsync_d3d[] = {
    { "On - every vblank (recommended)", "1" }, { "Off", "0" },
    { "On - every 2nd vblank", "2" }, { NULL, NULL } };
static const ctl_choice ctl_c_v_refresh[] = {
    { "Auto (driver picks highest safe)", NULL }, { "60 Hz", "60" }, { "70 Hz", "70" },
    { "72 Hz", "72" }, { "75 Hz", "75" }, { "85 Hz", "85" }, { NULL, NULL } };
static const ctl_choice ctl_c_v_sliaa[] = {
    { "Single chip (no SLI/AA)", "0" }, { "2-way SLI", "2" }, { "4-way SLI", "5" },
    { "4-way SLI + 2x AA (experimental)", "6" }, { "2-way SLI + 4x AA (experimental)", "7" },
    { "8x AA (experimental)", "8" }, { NULL, NULL } };
static const ctl_choice ctl_c_v_overlay[] = {
    { "Off", "0" }, { "2x2 below 1024 (default)", "1" }, { "4x1 always", "2" },
    { "2x2 always", "3" }, { NULL, NULL } };
static const ctl_choice ctl_c_v_dither[] = {
    { "Off", "0" }, { "Optimal (default)", "1" }, { "Sharper", "2" }, { "Smoother", "3" },
    { NULL, NULL } };
static const ctl_choice ctl_c_v_tiled[] = {
    { "On (tiled - default)", "1" }, { "Off (linear)", "0" }, { NULL, NULL } };
static const ctl_choice ctl_c_v_onoff[] = { { "On", "1" }, { "Off", "0" }, { NULL, NULL } };

/* ---- THE TABLE -------------------------------------------------------------------
 * One row per control. Row format (parsed by the tests - keep the first line of
 * each row on one line):
 *   { id, lanes, tab, store, "NAME", kind, when, flags, choices, fmin, fmax, fdef,
 *     "group", "label", "help" }
 */
static const ctl_row ctl_rows[] = {
    /* ===== OUR stack (vcr-kmd + h5 Glide + MesaFX ICD) =====
     * 3D & Glide */
    { CTL_ID_VSYNC, CTL_LANE_VCR, CTL_TAB_3D, CTL_ST_ENV, "FX_GLIDE_SWAPINTERVAL", CTL_K_CHOICE, CTL_WHEN_EXPLORER, CTL_F_R_GLIDE | CTL_F_R_ICD, ctl_c_vsync, 0, 0, 0,
      "Frame timing", "Vertical sync",
      "Wait for the monitor's vertical retrace before showing a frame. On removes tearing; "
      "Off is fastest. Default leaves OpenGL games unsynced (our OpenGL driver's own default) "
      "and lets a Glide game choose. Written to your environment because the OpenGL driver "
      "reads it nowhere else." },
    { CTL_ID_QUEUE, CTL_LANE_VCR, CTL_TAB_3D, CTL_ST_ENV, "FX_GLIDE_SWAPPENDINGCOUNT", CTL_K_CHOICE, CTL_WHEN_EXPLORER, CTL_F_R_GLIDE | CTL_F_R_ICD, ctl_c_queue, 0, 0, 0,
      "Frame timing", "Frames queued ahead",
      "How many finished frames may wait for the screen. Fewer = less input lag, more = "
      "smoother under load. Glide never queues more than 6." },
    { CTL_ID_GLIDE_REFRESH, CTL_LANE_VCR, CTL_TAB_3D, CTL_ST_GLIDE, "FX_GLIDE_REFRESH", CTL_K_GLIDE_REFRESH, CTL_WHEN_LAUNCH, CTL_F_R_GLIDE | CTL_F_R_ICD, NULL, 0, 0, 0,
      "Frame timing", "Fullscreen refresh rate",
      "Auto: OpenGL games get the highest rate your monitor offers at each resolution, a "
      "Glide game the rate it asks for. A fixed rate overrides both; only rates the driver "
      "lists for this monitor are offered, and at a resolution where the monitor lacks the "
      "rate Glide falls back to the driver's default rate." },
    { CTL_ID_LOD_DITHER, CTL_LANE_VCR, CTL_TAB_3D, CTL_ST_GLIDE, "FX_GLIDE_LOD_DITHER", CTL_K_CHECK, CTL_WHEN_LAUNCH, CTL_F_R_GLIDE, ctl_c_onoff, 0, 0, 0,
      "Image quality", "Mipmap dithering",
      "Dithers between texture detail levels, hiding the seam where a surface switches to "
      "a smaller mipmap. Applies to Glide and OpenGL games." },
    { CTL_ID_ALPHA_DITHER, CTL_LANE_VCR, CTL_TAB_3D, CTL_ST_GLIDE, "SSTH3_ALPHADITHERMODE", CTL_K_CHOICE, CTL_WHEN_LAUNCH, CTL_F_R_GLIDE, ctl_c_alpha, 0, 0, 0,
      "Image quality", "16-bit alpha blending",
      "Smoother turns on dither subtraction, which removes the dither pattern that blended "
      "surfaces (smoke, glass) pick up in 16-bit colour. No effect in 32-bit." },
    { CTL_ID_OVERLAY, CTL_LANE_VCR, CTL_TAB_3D, CTL_ST_GLIDE, "SSTH3_OVERLAYMODE", CTL_K_CHOICE, CTL_WHEN_LAUNCH, CTL_F_R_GLIDE, ctl_c_overlay, 0, 0, 0,
      "Image quality", "16-bit video filter",
      "The scan-out filter that smooths 16-bit dithering on screen. 32-bit output is never "
      "filtered. With all chips in SLI the board uses 4x1 unless the filter is Off." },
    { CTL_ID_GLIDE_GAMMA, CTL_LANE_VCR, CTL_TAB_3D, CTL_ST_GLIDE, "SSTH3_RGAMMA|SSTH3_GGAMMA|SSTH3_BGAMMA", CTL_K_FLOAT, CTL_WHEN_LAUNCH, CTL_F_R_GLIDE | CTL_F_TRIPLE, NULL, 0.50f, 3.00f, 1.00f,
      "Brightness", "Glide gamma",
      "The gamma Glide loads when a game opens the board (1.00 = unchanged, higher = "
      "brighter). A game that sets its own gamma replaces it, unless gamma is locked below." },
    { CTL_ID_APP_GAMMA, CTL_LANE_VCR, CTL_TAB_3D, CTL_ST_GLIDE, "FX_GLIDE_USE_APP_GAMMA", CTL_K_CHECK, CTL_WHEN_LAUNCH, CTL_F_R_GLIDE, ctl_c_appgamma, 0, 0, 0,
      "Brightness", "Lock gamma to the Glide gamma",
      "Ignore every gamma change a game makes - including our OpenGL driver's own ramp - so "
      "the Glide gamma above applies to every Glide and OpenGL game." },
    { CTL_ID_NO_PLUGIN, CTL_LANE_VCR, CTL_TAB_3D, CTL_ST_ENV, "FX_GLIDE_NO_PLUGIN", CTL_K_CHECK, CTL_WHEN_EXPLORER, CTL_F_R_GLIDE | CTL_F_NEEDS_PLUGIN, ctl_c_noplugin, 0, 0, 0,
      "Other", "Skip the 3dfx splash plugin",
      "Do not load 3dfxspl3.dll, the plugin that plays the 3dfx logo animation when a game "
      "opens the board. Only offered when the plugin is installed: without it there is no "
      "splash to skip." },
    /* 2.4.0: our h5 Glide's on-screen statistics (fork retro3dfx-osd). Every value
     * but the default is offered only where the installed Glide declares it */
    { CTL_ID_OSD, CTL_LANE_VCR, CTL_TAB_3D, CTL_ST_GLIDE, "FX_GLIDE_OSD", CTL_K_CHOICE, CTL_WHEN_LAUNCH, CTL_F_R_GLIDE | CTL_F_EXPERIMENTAL, ctl_c_osd, 0, 0, 0,
      "On-screen statistics (experimental)", "On-screen statistics",
      "A small panel in a corner of every Glide and OpenGL game: the frame rate, or with Full "
      "also the average and longest frame time, triangles and texture downloads per frame and "
      "the chips/SLI/AA mode. CPU: about 2 us a frame plus a text rebuild twice a second. "
      "Card: 35 (frame rate) to about 316 (full) tiny rectangles and about 40 register writes "
      "after the game's last draw, 1.3 to 11.4 KB of FIFO a frame. Not drawn under "
      "anti-aliasing. Run on this board (Glide 094, perf_1216/glide094): the frame rate cost "
      "nothing measurable in Quake III and 0.4 % in Quake II, Full 1.4 % and 2.1 % (about "
      "0.12 ms a frame). It is in the games' own screenshots." },
    { CTL_ID_OSD_KEY, CTL_LANE_VCR, CTL_TAB_3D, CTL_ST_GLIDE, "FX_GLIDE_OSD_KEY", CTL_K_CHOICE, CTL_WHEN_LAUNCH, CTL_F_R_GLIDE | CTL_F_EXPERIMENTAL, ctl_c_osdkey, 0, 0, 0,
      "On-screen statistics (experimental)", "Statistics hotkey",
      "Shows and hides the statistics panel in a game. Polled once a frame, so it costs "
      "nothing. Pick a key the game does not use." },
    { CTL_ID_OSD_POS, CTL_LANE_VCR, CTL_TAB_3D, CTL_ST_GLIDE, "FX_GLIDE_OSD_POS", CTL_K_CHOICE, CTL_WHEN_LAUNCH, CTL_F_R_GLIDE | CTL_F_EXPERIMENTAL, ctl_c_osdpos, 0, 0, 0,
      "On-screen statistics (experimental)", "Statistics corner",
      "Where the panel sits. Every corner costs the same." },
    /* Anti-aliasing & SLI */
    { CTL_ID_AA, CTL_LANE_VCR, CTL_TAB_AA, CTL_ST_GLIDE, "SSTH3_SLI_AA_CONFIGURATION", CTL_K_AA, CTL_WHEN_LAUNCH, CTL_F_R_GLIDE | CTL_F_R_ICD, NULL, 0, 0, 0,
      "Chips and anti-aliasing", "SLI / anti-aliasing",
      "How the VSA-100 chips share the work. SLI splits the screen between the chips; the "
      "anti-aliasing modes make the chips draw the same picture at offset sample positions. "
      "Anti-aliasing is EXPERIMENTAL on this driver stack: on four chips it runs since the "
      "kernel driver's AA fix of 2026-09-30, on two it has never run." },
    /* 2.4.0: our h5 Glide's AA resolve filters (fork retro3dfx-quincunx). They act
     * only while a game renders with anti-aliasing, which the row above gates.
     * 2.4.5: the three AA quality rows ran on .124 (perf_1216/quincunx, 2026-12-16/17, cfg 7
     * / 8 / 6, Quake III demo four): filter B2/C2 against control A 25.3 / 32.8 at
     * 1024x768x32, 57.5 / 60.4 at x16, 46.7 / 46.7 at 800x600x32; LOD auto (round D)
     * against B2 -14 / -17 / -12 %; 8-rooks (E) 12.9 = the published stock 8x row. The
     * design's "-2 to -4 %" estimate is gone. The picture (the user's CRT verdict) is not
     * recorded, and the 2x-on-two-chips arm never ran (no V5 5500 round). */
    { CTL_ID_AA_FILTER, CTL_LANE_VCR, CTL_TAB_AA, CTL_ST_GLIDE, "FX_GLIDE_AA_FILTER", CTL_K_CHOICE, CTL_WHEN_LAUNCH, CTL_F_R_GLIDE | CTL_F_EXPERIMENTAL | CTL_F_AA_QUALITY, ctl_c_aafilter, 0, 0, 0,
      "Anti-aliasing quality (experimental)", "AA edge filter (Quincunx)",
      "Blends each pixel with its neighbours' anti-aliasing samples as the picture is sent "
      "to the monitor, so edges look smoother than stock anti-aliasing. It needs 4x AA on "
      "four chips (Voodoo5 6000) or 2x AA on two (Voodoo5 5500); with any other setting it "
      "is refused and the refusal is logged (C:\\glideaa.log). Sharper: smoother edges, "
      "textures stay crisp. Smoother: the smoothest edges, textures a little softer. CPU: "
      "nothing per frame. Card: no extra fill; each filtered chip reads one more scanline "
      "at scan-out. Run on this board, four chips, Quake III at 4x (perf_1216/quincunx): "
      "-23 % at 1024x768x32, -5 % at 1024x768x16, nothing at 800x600x32, the same for both "
      "filters. Its picture has not been judged yet. "
      "Listed while 'Allow EXPERIMENTAL anti-aliasing modes' is ticked (it asks for "
      "the anti-aliasing confirmation); 'Disarm AA now' removes it." },
    { CTL_ID_AA_LODBIAS, CTL_LANE_VCR, CTL_TAB_AA, CTL_ST_GLIDE, "FX_GLIDE_AA_LOD_BIAS", CTL_K_CHOICE, CTL_WHEN_LAUNCH, CTL_F_R_GLIDE | CTL_F_EXPERIMENTAL | CTL_F_AA_QUALITY, ctl_c_aalod, 0, 0, 0,
      "Anti-aliasing quality (experimental)", "AA texture sharpening",
      "Sharpens textures only while a game renders with anti-aliasing, to make up for the "
      "blur it adds. Automatic picks the amount for the mode: -0.5 for 2x, 8x and stock "
      "modes, -0.75 for Quincunx sharper, -1.0 for Quincunx smoother. CPU: none. Card: "
      "sharper mipmaps read more texture data (a Voodoo5 5500 lost 9 % at -1 and 20 % at "
      "-2; this board at -0.5 without AA lost 3.6 % in Quake III and 17.5 % in RtCW). With "
      "the OpenGL tab's 'Texture sharpness under anti-aliasing' also set, the two add up. "
      "Run on this board with Quincunx sharper, Quake III at 4x (perf_1216/quincunx): "
      "Automatic (-0.75) cost another 12 to 17 %. "
      "Listed while 'Allow EXPERIMENTAL anti-aliasing modes' is ticked (it asks for "
      "the anti-aliasing confirmation); 'Disarm AA now' removes it." },
    { CTL_ID_AA8_ROOKS, CTL_LANE_VCR, CTL_TAB_AA, CTL_ST_GLIDE, "FX_GLIDE_AA8_ROOKS", CTL_K_CHOICE, CTL_WHEN_LAUNCH, CTL_F_R_GLIDE | CTL_F_EXPERIMENTAL | CTL_F_AA_QUALITY, ctl_c_aa8rooks, 0, 0, 0,
      "Anti-aliasing quality (experimental)", "8x rook sample pattern",
      "Only with 8x anti-aliasing on four chips (Voodoo5 6000). Moves the 8 samples to a "
      "rook pattern - one per row and column - which smooths near-horizontal and "
      "near-vertical edges better. It changes only where the samples are taken. CPU and "
      "card: no cost - run on this board (perf_1216/quincunx), Quake III at 8x read 12.9 fps, "
      "the stock 8x figure. Its picture has not been judged yet. "
      "Listed while 'Allow EXPERIMENTAL anti-aliasing modes' is ticked (it asks for "
      "the anti-aliasing confirmation); 'Disarm AA now' removes it." },
    /* OpenGL */
    { CTL_ID_GL_GAMMA, CTL_LANE_VCR, CTL_TAB_GL, CTL_ST_ENV, "FX_GAMMA", CTL_K_FLOAT, CTL_WHEN_EXPLORER, CTL_F_R_ICD, NULL, 0.50f, 2.50f, 1.30f,
      "OpenGL image", "OpenGL gamma",
      "The gamma ramp our OpenGL driver loads for every OpenGL game (1.30 by default, "
      "because 16-bit output looks dark without it; 1.00 = no correction). Replaced by the "
      "Glide gamma when gamma is locked on the 3D tab." },
    { CTL_ID_GL_DITHER, CTL_LANE_VCR, CTL_TAB_GL, CTL_ST_ENV, "FX_DITHER", CTL_K_CHOICE, CTL_WHEN_EXPLORER, CTL_F_R_ICD, ctl_c_gldither, 0, 0, 0,
      "OpenGL image", "OpenGL dithering",
      "The dither pattern for 16-bit colour. 4x4 bands less; 2x2 is what Glide uses when "
      "nobody asks." },
    { CTL_ID_GL_LODBIAS, CTL_LANE_VCR, CTL_TAB_GL, CTL_ST_ENV, "FX_LOD_BIAS", CTL_K_CHOICE, CTL_WHEN_EXPLORER, CTL_F_R_ICD, ctl_c_lodbias, 0, 0, 0,
      "OpenGL image", "Texture sharpness",
      "A mipmap LOD bias for OpenGL games that set none. Negative is sharper (the classic "
      "3dfx trick against 16-bit softness); too negative shimmers." },
    /* The help says what each game's OWN default is (read out of its binary and
     * its first-run config, DEPLOY.md note 2), never what one box's configs say
     * today: those are tuned and re-tuned (v56k_tune.py), and the panel ships to
     * every box with our stack. The numbers are ICD 0.1.89's, the first ICD that
     * reads this row (perf_1215/icd089); the visual cost was not measured, so the
     * help says what FXT1 is (lossy), not how it looks. */
    { CTL_ID_GL_TEXCOMPRESS, CTL_LANE_VCR, CTL_TAB_GL, CTL_ST_ENV, "RETROGL_TEXCOMPRESS", CTL_K_CHOICE, CTL_WHEN_EXPLORER, CTL_F_R_ICD, ctl_c_texcompress, 0, 0, 0,
      "OpenGL image", "Texture compression",
      "Whether OpenGL games get the compressed textures they ask for. A compressed texture is "
      "stored in the card's own FXT1 format: lossy, and faster - Quake III 1.32c at "
      "1024x768x32 ran 116.7 fps compressed, 109.7 uncompressed (ICD 0.1.89). Off stores them "
      "uncompressed, at full quality. Game decides and Off change only a game that asks: by "
      "their own defaults Jedi Academy, Return to Castle Wolfenstein and SoF II multiplayer "
      "ask; Quake III - its desktop icon too - and SoF II single player do not. A game's "
      "saved settings can change that. Force (offered with ICD 0.1.93+) also stores the "
      "plain RGB/RGBA textures of every game as FXT1, a game that does not ask included "
      "(not alpha or luminance textures, nor one the game keeps updating): +3 to +35 % on "
      "ICD 0.1.92 (perf_1215/forcefxt1); level loads may take longer (not measured)." },
    /* 2.3.0 */
    { CTL_ID_GL_COLOR16, CTL_LANE_VCR, CTL_TAB_GL, CTL_ST_ENV, "RETROGL_COLOR16", CTL_K_CHOICE, CTL_WHEN_EXPLORER, CTL_F_R_ICD, ctl_c_color16, 0, 0, 0,
      "OpenGL image", "Real 16-bit colour",
      "Quake II and the games built on it ask our OpenGL driver for 24-bit colour whatever "
      "their colour-depth setting (gl_bitdepth 16 only switches the display). On: when the "
      "display mode the game runs in is 16-bit (its own setting, or the desktop's when it "
      "keeps that), it gets a real 16-bit (RGB565) buffer with a 16-bit Z and no stencil, as "
      "a period card gave it. Off renders it in 32-bit colour. Only a game that loads our "
      "driver by name "
      "and lets it choose the pixel format (gl_driver retrogl) is affected. A game that "
      "reaches it through Windows' opengl32 (DOOM 3, Counter-Strike, UT99, ioquake3), or "
      "picks its format itself (Quake III and its family), gets what it asks for either "
      "way; the color16: line in C:\\retrogl.log says which. A 16-bit buffer is half the "
      "memory traffic, which counts most with anti-aliasing; it shows the 16-bit dither of "
      "the original card. ICD 0.1.90+." },
    { CTL_ID_GL_EMULATE, CTL_LANE_VCR, CTL_TAB_GL, CTL_ST_ENV, "RETROGL_EMULATE", CTL_K_CHOICE, CTL_WHEN_EXPLORER, CTL_F_R_ICD, ctl_c_emulate, 0, 0, 0,
      "DOOM 3-class features (emulated)", "Who gets them",
      "Which games see the emulated cube maps, DOT3 bump mapping and two-sided stencil. "
      "DOOM 3 will not start without the first two. The default gives them only to a "
      "program called DOOM3*.exe; every other game keeps the plain extension list, because "
      "a game that finds them may take a path this emulation does not draw. ICD 0.1.93+." },
    { CTL_ID_GL_DOT3, CTL_LANE_VCR, CTL_TAB_GL, CTL_ST_ENV, "RETROGL_DOT3", CTL_K_CHOICE, CTL_WHEN_EXPLORER, CTL_F_R_ICD, ctl_c_dot3, 0, 0, 0,
      "DOOM 3-class features (emulated)", "DOT3 bump mapping",
      "The card has no dot product, so each light's bump pass is drawn in one pass with a "
      "palette computed per surface: the CPU works out the light at every vertex and the "
      "bump detail for the surface (256 dot products), the card does the rest. 'One light "
      "direction per surface' skips the per-vertex part (curved models such as the "
      "player's hands can go dark). DOOM 3 needs image_useNormalCompression 1 for it. "
      "Skip drops the bump pass before it is transformed or drawn: fastest, the flat look "
      "of the patched exe." },
    /* 2.4.3: what face mode did on .124 (ICD 0.1.94, 2026-12-16). perf_1216/icd094: 4,512
     * cube draws drawn on the card, every drop counter 0 - not "all": the defaults count
     * 4,752 dropped before T&L, face mode counts a draw at its render start, after T&L (what
     * the 240 between them are: that folder's README) - and 11.6 fps with it and without at
     * 640x480 (two runs each; 9.4 against 9.5 at 1024x768, one each). perf_1216/facesky (every
     * 100th frame of demo1, both arms): demo1 has no sky; where face mode changes the
     * picture it is glass (frames 1400, 1500, 1700), and at 1700 a lighter band at the
     * pane's left edge may be a cube-face boundary or that face's content - a reference
     * render would settle it. So the default stays "skip". 2.4.2 said "not yet run on this
     * board" and gave the design's estimate of the split (about a thousand triangles a
     * frame at most, impl-cubeface.md; the icd094 run drew 320,114 in 2,148 frames).
     * 2.4.4: the sky, seen (perf_1217/d3sky, viewpoints found from the map data). With
     * DOOM 3's vertex buffers off (ICD 0.1.94, r_useVertexBuffers 0), face against skip:
     * every predicted sky pixel changed at commoutside_a and mc_underground_a (luminance
     * 0 -> 36.5 and 37.6), 55 % of them at hell1_a and 39 % at hell1_b (a flat red world
     * surface covers much of that sky in both arms), 99.7-100 % of the changed pixels inside
     * the predicted sky class. ICD 0.1.95's face arm took all five viewpoints, delta1_a's
     * sky through the glass the first time - that one has no skip frame, so the help says
     * four. The band is still not settled, so the default stays "skip".
     * 2.4.5: the band was the face-mode depth test (perf_1217/d3ref): split pieces failed
     * the depth of the pass under them. ICD 0.1.96 relaxed and primed it, 0.1.97 raised
     * FXCF_SPLIT_BIAS to 256 - frame 1700's -X glass 2,592 px against a full-OpenGL
     * render's 2,506 (0.1.95: 676). perf_1217/icd097: face 12.1 / 12.1 fps against the
     * default 12.2 / 12.2 at 640x480, 9.6 = 9.6 at 1024x768. Still not the default: a t
     * offset of up to ~0.2 on the -X face at x 448-458 of that frame is open (d3ref
     * README section 5).
     * 2.4.6: ICD 0.1.98 fixed that offset (FXT1, perf_1217/d3ref) and ICD 0.1.99 made face
     * DOOM 3's default (user decision 2026-12-18): the help names skip where it said "the
     * default", and says which ICDs still skip by default. */
    { CTL_ID_GL_CUBEMAP, CTL_LANE_VCR, CTL_TAB_GL, CTL_ST_ENV, "RETROGL_CUBEMAP", CTL_K_CHOICE, CTL_WHEN_EXPLORER, CTL_F_R_ICD, ctl_c_cubemap, 0, 0, 0,
      "DOOM 3-class features (emulated)", "Cube maps",
      "The card cannot sample a cube map. Its faces are kept in system memory for the "
      "bump-mapping lookups. 'Face by face' draws a surface that samples one any other way "
      "(skies, glass reflections): each face is also kept as a 2D texture, the CPU picks the "
      "face for every triangle and splits a triangle that crosses a face edge, and the card "
      "does the lookup, filtering and blending with no extra pass or fill. It costs a second "
      "system-memory copy of every cube face. 'Skip' does not draw such a surface: "
      "it is dropped before it is transformed. Face by face ran on this board: in DOOM 3's "
      "demo1 it drew 4,512 cube draws on the card, none dropped, as fast as skip "
      "(perf_1216/icd094). It "
      "adds glass reflections skip leaves out (perf_1216/facesky) and, at four sky viewpoints, "
      "the sky skip leaves black (perf_1217/d3sky). Since ICD 0.1.97 a pane's edge reflects as "
      "a full-OpenGL render does (perf_1217/d3ref), at 12.1 fps against 12.2 (perf_1217/icd097). "
      "Since ICD 0.1.99 it is DOOM 3's default; older ICDs skip." },
    { CTL_ID_GL_STENCIL2S, CTL_LANE_VCR, CTL_TAB_GL, CTL_ST_ENV, "RETROGL_STENCIL2S", CTL_K_CHOICE, CTL_WHEN_EXPLORER, CTL_F_R_ICD, ctl_c_stencil2s, 0, 0, 0,
      "DOOM 3-class features (emulated)", "Two-sided stencil",
      "Lets DOOM 3 send each shadow volume once instead of twice: the driver transforms "
      "it once and the card draws its back faces, then its front faces, with the right "
      "stencil step each time. Same picture, less CPU work. Needs 32-bit colour (the "
      "stencil buffer)." },
    { CTL_ID_GL_ZBIAS, CTL_LANE_VCR, CTL_TAB_GL, CTL_ST_ENV, "RETROGL_ZBIAS", CTL_K_CHOICE, CTL_WHEN_EXPLORER, CTL_F_R_ICD, ctl_c_zbias, 0, 0, 0,
      "OpenGL performance", "Constant polygon offset in hardware",
      "A polygon offset with no slope part - every one DOOM 3 sets for shadows and decals "
      "- becomes the card's own depth bias, so those surfaces keep the fast drawing path "
      "instead of a per-triangle calculation. Same depth. Every OpenGL game; Off only to "
      "rule it out. ICD 0.1.93+." },
    { CTL_ID_GL_AALODBIAS, CTL_LANE_VCR, CTL_TAB_GL, CTL_ST_ENV, "RETROGL_AA_LOD_BIAS", CTL_K_CHOICE, CTL_WHEN_EXPLORER, CTL_F_R_ICD, ctl_c_aalodbias, 0, 0, 0,
      "OpenGL performance", "Texture sharpness under anti-aliasing",
      "Anti-aliasing averages several samples per pixel, which also softens textures. A "
      "negative mipmap bias, applied only while a game renders with anti-aliasing, gives the "
      "sharpness back; it costs some fill (more texture reads). The aliasing-safe limit is "
      "-0.5 at 2x, -1.0 at 4x, -1.5 at 8x. Texture sharpness above (FX_LOD_BIAS), when set, "
      "wins. ICD 0.1.93+." },
    { CTL_ID_GL_TNLCOMPACT, CTL_LANE_VCR, CTL_TAB_GL, CTL_ST_ENV, "RETROGL_TNL_COMPACT", CTL_K_CHOICE, CTL_WHEN_EXPLORER, CTL_F_R_ICD, ctl_c_tnlcompact, 0, 0, 0,
      "OpenGL performance", "Indexed geometry without the per-index path",
      "A game that draws a subset of a big vertex array - DOOM 3's lit surfaces and shadow "
      "volumes - used to have every index transformed as a new vertex. Now the vertices it "
      "uses are transformed once each: less CPU work, the same picture. Off only to rule it "
      "out. ICD 0.1.93+." },
    /* 2.4.0: ICD 0.1.94 (fork retro3dfx-094-reuse) */
    { CTL_ID_GL_TNLREUSE, CTL_LANE_VCR, CTL_TAB_GL, CTL_ST_ENV, "RETROGL_TNL_REUSE", CTL_K_CHOICE, CTL_WHEN_EXPLORER, CTL_F_R_ICD | CTL_F_EXPERIMENTAL, ctl_c_tnlreuse, 0, 0, 0,
      "OpenGL performance", "Reuse transformed vertices across passes",
      "A draw that transforms the same vertex-buffer vertices with the same matrices, clip "
      "planes and viewport as the draw just before it - DOOM 3's second and third "
      "light-interaction passes of a surface - reuses that draw's transformed positions, "
      "projected coordinates and clip codes instead of computing them again. The bits are "
      "the same, so the picture cannot change. CPU: each glDrawElements gains roughly 100-200 "
      "cycles to build and compare a key; each repeated pass saves the transform, clip test "
      "and divide, roughly 50-60 cycles a vertex. Card: no change. Games that draw from "
      "client memory (Quake II, Quake III) are never affected. 'DOOM 3 only' keys draws only "
      "where the emulation applies (Who gets them, above). Measured on this board (the On "
      "value, perf_1216/tnlreuse): no gain in DOOM 3 at 640x480 or 1024x768 - the repeated "
      "transform is not where this CPU's frame time goes - so it stays off. ICD 0.1.94+. "
      "Under ICD 0.1.95's default DOOM 3 has no vertex buffers (Vertex buffers, below): "
      "nothing to key." },
    /* 2.4.4: ICD 0.1.95 (perf_1217/d3sky, 2026-12-17, cfg 5). The guard's first event was
     * DOOM 3's slip itself (a colour array needing 10,020 bytes of a 2,004-byte buffer);
     * with "1" 10,850 draws read their current colour and none were dropped, and the
     * terrain blends were still wrong (3.3 % of commoutside_a against the default). The
     * timedemo cells (round_095): 12.1 / 12.2 fps by default, 11.7 with "1". */
    { CTL_ID_GL_VBO, CTL_LANE_VCR, CTL_TAB_GL, CTL_ST_ENV, "RETROGL_VBO", CTL_K_CHOICE, CTL_WHEN_EXPLORER, CTL_F_R_ICD, ctl_c_vbo, 0, 0, 0,
      "OpenGL compatibility", "Vertex buffers",
      "Whether a game is offered GL_ARB_vertex_buffer_object, geometry kept in buffers the "
      "driver owns. This driver transforms vertices on the CPU, so to it such a buffer is "
      "ordinary memory. DOOM 3's own code reads its vertex colours from the wrong buffer when "
      "it has them (a pointer set for one cache while another is bound): the rainbow-tinted "
      "terrain of ICD 0.1.94, and a read past the buffer's end that crashed it outdoors. By "
      "default DOOM 3 (where the emulation applies: Who gets them, above) is not offered them, "
      "keeps its vertices in its own memory and draws the right colours. 'Every OpenGL game' "
      "offers them to DOOM 3 too: the driver's guard stops the crash by giving each such draw "
      "its current colour (10,850 draws on this board, none dropped), but the blends stay "
      "wrong. Measured on this board (perf_1217/d3sky, DOOM 3 at 640x480 with bump mapping): "
      "12.1 and 12.2 fps by default, 11.7 offered. 'No game' withholds them from every "
      "program. ICD 0.1.95+." },
    /* Display & 2D */
    { CTL_ID_DESK_REFRESH, CTL_LANE_VCR, CTL_TAB_DISPLAY, CTL_ST_DISPLAY, "", CTL_K_DESK_REFRESH, CTL_WHEN_NOW, 0, NULL, 0, 0, 0,
      "Desktop", "Desktop refresh rate",
      "The refresh rate of the Windows desktop at its current resolution. Only rates the "
      "driver lists for this monitor are offered. Applied at once, paced, and put back after "
      "15 seconds unless you keep it." },
    { CTL_ID_2D_TEXT, CTL_LANE_VCR, CTL_TAB_DISPLAY, CTL_ST_DIAG, "Accel2DText", CTL_K_CHECK, CTL_WHEN_NOW, CTL_F_R_KERNEL | CTL_F_EXPERIMENTAL, ctl_c_2d, 0, 0, 0,
      "2D acceleration (experimental)", "Text on the 2D engine",
      "Draws text with the 2D engine. Correct on the emulated test bed but slower there than "
      "the software path; not yet measured on this board." },
    { CTL_ID_2D_PAT, CTL_LANE_VCR, CTL_TAB_DISPLAY, CTL_ST_DIAG, "Accel2DPattern", CTL_K_CHECK, CTL_WHEN_NOW, CTL_F_R_KERNEL, ctl_c_2d_on, 0, 0, 0,
      "2D acceleration", "Pattern fills on the 2D engine",
      "Hatched brushes and the grey of a drag rectangle drawn by the 2D engine. On by "
      "default: verified on the Voodoo 5 6000 (pixel-exact against Windows' own drawing, "
      "7-23 times faster). Turn it off only to rule it out." },
    { CTL_ID_2D_LINE, CTL_LANE_VCR, CTL_TAB_DISPLAY, CTL_ST_DIAG, "Accel2DLine", CTL_K_CHECK, CTL_WHEN_NOW, CTL_F_R_KERNEL, ctl_c_2d_on, 0, 0, 0,
      "2D acceleration", "Straight lines on the 2D engine",
      "Horizontal and vertical lines drawn by the 2D engine. On by default: verified on the "
      "Voodoo 5 6000 (pixel-exact, 1.2-1.8 times faster). Turn it off only to rule it out." },

    /* ===== the VINTAGE 3dfxvs driver (first 3dfxctl, unchanged values) ===== */
    { CTL_ID_V_CLOCK, CTL_LANE_VINTAGE, CTL_TAB_DISPLAY, CTL_ST_V_DEV0, "GraphicsClocking", CTL_K_CHOICE, CTL_WHEN_REBOOT, CTL_F_DWORD, ctl_c_v_clock, 0, 0, 0,
      "Clock", "Core / graphics clock",
      "VSA-100 core PLL. Auto keeps the BIOS clock; above 166 MHz is overclocking.", "0" },
    { CTL_ID_V_VSYNC_GLIDE, CTL_LANE_VINTAGE, CTL_TAB_3D, CTL_ST_V_GLIDE, "FX_GLIDE_SWAPINTERVAL", CTL_K_CHOICE, CTL_WHEN_REBOOT, 0, ctl_c_v_vsync_glide, 0, 0, 0,
      "Frame timing", "Vertical sync (Glide / OpenGL)",
      "Wait for vblank on buffer swap.", "1" },
    { CTL_ID_V_VSYNC_D3D, CTL_LANE_VINTAGE, CTL_TAB_3D, CTL_ST_V_D3D, "SSTH3_SWAPINTERVAL", CTL_K_CHOICE, CTL_WHEN_REBOOT, 0, ctl_c_v_vsync_d3d, 0, 0, 0,
      "Frame timing", "Vertical sync (Direct3D)",
      "D3D flip waits for N vblanks.", "1" },
    { CTL_ID_V_REFRESH, CTL_LANE_VINTAGE, CTL_TAB_3D, CTL_ST_V_GLIDE, "FX_GLIDE_REFRESH", CTL_K_CHOICE, CTL_WHEN_REBOOT, 0, ctl_c_v_refresh, 0, 0, 0,
      "Frame timing", "Full-screen refresh override",
      "Auto removes the override so the driver picks the refresh per resolution." },
    { CTL_ID_V_DESK_GAMMA, CTL_LANE_VINTAGE, CTL_TAB_DISPLAY, CTL_ST_V_DEV0, "GammaTable", CTL_K_V_GAMMA, CTL_WHEN_REBOOT, CTL_F_DESKTOP_GAMMA, NULL, 0.30f, 3.00f, 1.00f,
      "Gamma", "Desktop gamma",
      "2D desktop brightness (1.00 = neutral), clamped so it cannot wash out the desktop." },
    { CTL_ID_V_GLIDE_GAMMA, CTL_LANE_VINTAGE, CTL_TAB_3D, CTL_ST_V_DEV0, "GlideGammaTable", CTL_K_V_GAMMA, CTL_WHEN_REBOOT, 0, NULL, 0.30f, 3.00f, 1.30f,
      "Brightness", "3D / Glide gamma",
      "In-game brightness for Glide/OpenGL (1.30 = 3dfx default)." },
    { CTL_ID_V_SLIAA, CTL_LANE_VINTAGE, CTL_TAB_AA, CTL_ST_V_D3D, "SSTH3_SLI_AA_CONFIGURATION", CTL_K_CHOICE, CTL_WHEN_REBOOT, 0, ctl_c_v_sliaa, 0, 0, 0,
      "Chips and anti-aliasing", "SLI / anti-aliasing",
      "How the chips cooperate. AA modes need enough video memory.", "2" },
    { CTL_ID_V_BAND, CTL_LANE_VINTAGE, CTL_TAB_AA, CTL_ST_V_D3D, "SSTH3_SLI_BAND_HEIGHT", CTL_K_V_INT, CTL_WHEN_REBOOT, 0, NULL, 0, 128, 0,
      "Chips and anti-aliasing", "SLI band height (scanlines)",
      "2..128; 0 = driver-computed." },
    { CTL_ID_V_OVERLAY, CTL_LANE_VINTAGE, CTL_TAB_3D, CTL_ST_V_D3D, "SSTH3_OVERLAYMODE", CTL_K_CHOICE, CTL_WHEN_REBOOT, 0, ctl_c_v_overlay, 0, 0, 0,
      "Image quality", "Video overlay filter",
      "Scan-out scaling/filter for the displayed image.", "1" },
    { CTL_ID_V_DITHER, CTL_LANE_VINTAGE, CTL_TAB_3D, CTL_ST_V_D3D, "SSTH3_ALPHADITHERMODE", CTL_K_CHOICE, CTL_WHEN_REBOOT, 0, ctl_c_v_dither, 0, 0, 0,
      "Image quality", "Alpha dither",
      "16 bpp alpha dithering quality.", "1" },
    { CTL_ID_V_LODBIAS, CTL_LANE_VINTAGE, CTL_TAB_3D, CTL_ST_V_D3D, "SSTH3_LOD_BIAS", CTL_K_V_INT, CTL_WHEN_REBOOT, 0, NULL, -32, 31, 0,
      "Image quality", "Texture LOD bias",
      "Sharper (negative) / blurrier (positive) mip selection. 0 = neutral." },
    { CTL_ID_V_FIFO, CTL_LANE_VINTAGE, CTL_TAB_ADV, CTL_ST_V_DEV0, "CmdfifoSize", CTL_K_V_INT, CTL_WHEN_REBOOT, CTL_F_DWORD, NULL, 0, 1048576, 0,
      "Performance", "Command FIFO size (bytes)",
      "0 = driver default. Rounded to 4 KB, clamped 64 KB..1 MB." },
    { CTL_ID_V_TILED, CTL_LANE_VINTAGE, CTL_TAB_ADV, CTL_ST_V_DEV0, "TiledMode", CTL_K_CHOICE, CTL_WHEN_REBOOT, CTL_F_DWORD, ctl_c_v_tiled, 0, 0, 0,
      "Performance", "Framebuffer tiling",
      "Tiled is faster; Off forces a linear framebuffer (compatibility).", "1" },
    { CTL_ID_V_LOG, CTL_LANE_VINTAGE, CTL_TAB_ADV, CTL_ST_V_DEV0, "Retro3dfxLog", CTL_K_CHOICE, CTL_WHEN_REBOOT, 0, ctl_c_v_onoff, 0, 0, 0,
      "Diagnostics", "Verbose registry-ring log",
      "Extra lifecycle logging to the RLog flight-recorder ring.", "0" },
    { 0, 0, 0, 0, NULL, 0, 0, 0, NULL, 0, 0, 0, NULL, NULL, NULL, NULL }
};

CTL_FN const ctl_row *ctl_row_by_id(int id)
{
    const ctl_row *r;
    for (r = ctl_rows; r->name; r++)
        if (r->id == id)
            return r;
    return NULL;
}

/* ---- the installed OpenGL driver: does it read the row? ------------------------------
 * Our ICD reads its settings with getenv("NAME"), so every name it reads is a
 * literal in the DLL. A row ONLY the ICD reads - an environment row Glide never
 * looks at - does nothing with an ICD that does not carry its name: the ICD
 * build is older than the setting (RETROGL_TEXCOMPRESS arrived with ICD
 * 0.1.89; the 0.1.86 on .124 names FX_GAMMA, FX_DITHER and FX_LOD_BIAS and not
 * it). A row Glide reads as well still works in every Glide game: not judged.
 * The panel asks the system ICD (OpenGLDrivers\<name>\Dll) AND every copy of our
 * ICD a game loads by name from its own folder (retrogl.dll: Quake II's
 * gl_driver, Quake III's r_glDriver) - a game reads what ITS copy reads. */
CTL_FN int ctl_icd_only(const ctl_row *r)
{
    return r && r->name && r->lanes == CTL_LANE_VCR && r->store == CTL_ST_ENV &&
           (r->flags & CTL_F_R_ICD) && !(r->flags & CTL_F_R_GLIDE);
}

/* 1 = the ICD image img[0..len) carries every name of row r ("A|B|C": each) as
 * a whole C string: the name, then a NUL inside the image. getenv("NAME")'s
 * literal is always NUL-terminated; a log line that merely MENTIONS the name is
 * not - 0.1.89 also carries "texcompress: RETROGL_TEXCOMPRESS=%s%s" and
 * "...totals: RETROGL_TEXCOMPRESS=%s", and a build that dropped the getenv but
 * kept those must not count as reading it. The byte BEFORE the name is not
 * judged, on purpose: the compiler puts a literal wherever the data before it
 * ends, and in both 0.1.86 and 0.1.89 two of the 49 getenv names
 * (FX_TRACE_TEX, MESA_CODEGEN) sit right after a pointer table whose last byte
 * is 0x63 'c', the image base's high byte - a "NUL before" or "no letter
 * before" rule would report a name the ICD does read as missing. */
CTL_FN int ctl_icd_names(const ctl_row *r, const char *img, unsigned long len)
{
    const char *p;
    if (!r || !r->name || !r->name[0] || !img)
        return 0;
    p = r->name;
    for (;;) {
        const char *bar = strchr(p, '|');
        unsigned long n = bar ? (unsigned long)(bar - p) : (unsigned long)strlen(p), i;
        int found = 0;
        if (!n)
            return 0;
        for (i = 0; !found && n < len && i < len - n; i++)
            found = img[i] == p[0] && memcmp(img + i, p, n) == 0 && img[i + n] == 0;
        if (!found)
            return 0;
        if (!bar)
            return 1;
        p = bar + 1;
    }
}

/* 1 = this ICD would IGNORE row r: r is a row only the ICD reads and the ICD
 * image (icd_read: it was found and read) does not carry its name. No ICD read
 * proves nothing - never "ignores". */
CTL_FN int ctl_icd_ignores(const ctl_row *r, int icd_read, int icd_names)
{
    return icd_read && ctl_icd_only(r) && !icd_names;
}

/* 1 = Apply follows its [OK] with a [WARN] for this ICD: it WROTE a value
 * (`written` non-NULL) that the ICD ignores. Deleting the value asks for the
 * stack's own default, which an ICD without the reader already has - a warning
 * there would be a false alarm right after a correct [OK]. */
CTL_FN int ctl_icd_warn(const ctl_row *r, int icd_read, int icd_names, const char *written)
{
    return written != NULL && ctl_icd_ignores(r, icd_read, icd_names);
}

/* ---- per-choice capability markers (2.3.0; research doom3-v5/r10 section 4) ----------
 * The NAME check above cannot tell which VALUES a build understands: ICD
 * 0.1.89-0.1.91 carry RETROGL_TEXCOMPRESS and read "force" as an unknown word
 * (0.1.92 implements it and declares nothing - the CHANGELOG's 0.1.92 entry),
 * and a search for the value word is useless ("force" is in every mingw image).
 * From ICD 0.1.93 each value is declared as its own NUL-terminated literal
 * (fork fxcaps.h): "RETROGL_CAPS 1", "RETROGL_CAP:<VAR>=<value>",
 * "RETROGL_DEFAULT:<VAR>=<value>"; from 2.4.0 our h5 Glide's the same way with
 * the RETRO3DFX_ prefix (fork gcaps.h / hwcaaf.c). A gated choice (cap != NULL)
 * is offered only on positive evidence: an examined image OF ITS READER declares
 * it (fail-closed).
 *
 * 2.4.0: the list holds 8192 bytes, not 1536 (the shipped 0.1.93 already used
 * 1,258 for 38 markers, and a caps table compiled into two translation units
 * emits every literal twice), a marker already collected is not collected again,
 * and an overflow keeps what fit and is reported (log, /report, the row) instead
 * of silently dropping the whole list. */
#define CTL_CAPS_MAX 8192

/* 2.4.1 (review of 2.4.0): where under a game's folder - C:\Games\<title> or
 * D:\Games\<title> - the panel looks for a glide3x.dll of the game's own. LoadLibrary searches
 * the EXE's folder first, and several titles keep their exe one folder down: Serious
 * Sam's Bin\ (v56k_bench stages our Glide at <root>\Bin\glide3x.dll for it), the
 * Unreal engine's System\. 2.4.0 looked only at the game folder itself, so a copy in
 * Bin\ was never judged: a Glide row was offered "(all)" with no note while that
 * game's copy ignored the value. "" = the game folder; NULL ends the list.
 * tests/python/test_3dfxctl_panel.py holds every place the bench stages a game-local
 * Glide to this list. */
static const char *const ctl_game_dll_subdirs[] = { "", "\\Bin", "\\System", NULL };

/* the readers a capability marker names */
enum { CTL_RD_NONE, CTL_RD_ICD, CTL_RD_GLIDE };

CTL_FN int ctl_cap_reader(const char *cap)
{
    if (!cap)
        return CTL_RD_NONE;
    if (strncmp(cap, "RETROGL_", 8) == 0)
        return CTL_RD_ICD;
    if (strncmp(cap, "RETRO3DFX_", 10) == 0)
        return CTL_RD_GLIDE;
    return CTL_RD_NONE;
}

/* the header a reader's capability list starts with */
CTL_FN const char *ctl_caps_header(int reader)
{
    return reader == CTL_RD_ICD ? "RETROGL_CAPS 1" : reader == CTL_RD_GLIDE ? "RETRO3DFX_CAPS 1"
                                                                            : NULL;
}

/* 1 = the collected list holds exactly this marker */
CTL_FN int ctl_caps_has(const char *caps, const char *marker)
{
    if (!caps || !marker)
        return 0;
    while (*caps) {
        if (strcmp(caps, marker) == 0)
            return 1;
        caps += strlen(caps) + 1;
    }
    return 0;
}

/* 1 = the image's list declares a capability list for `reader` at all (its header):
 * an image without one - an ICD before 0.1.93, a Glide before its capability
 * table - says nothing either way about a value it may still implement (ICD 0.1.92
 * implements RETROGL_TEXCOMPRESS=force and declares nothing) */
CTL_FN int ctl_caps_listed(const char *caps, int reader)
{
    const char *h = ctl_caps_header(reader);
    return h && ctl_caps_has(caps, h);
}

/* the length of the marker prefix at img + i (0 = none): "RETROGL_CAP",
 * "RETROGL_DEFAULT:", "RETRO3DFX_CAP", "RETRO3DFX_DEFAULT:" */
CTL_FN unsigned long ctl_caps_prefix_at(const char *img, unsigned long len, unsigned long i)
{
    static const char *const pre[] = { "RETROGL_CAP", "RETROGL_DEFAULT:", "RETRO3DFX_CAP",
                                       "RETRO3DFX_DEFAULT:" };
    unsigned k;
    if (img[i] != 'R')
        return 0;
    for (k = 0; k < sizeof pre / sizeof pre[0]; k++) {
        unsigned long n = (unsigned long)strlen(pre[k]);
        if (len - i > n && memcmp(img + i, pre[k], n) == 0)
            return n;
    }
    return 0;
}

/* A byte a C text literal holds: printable ASCII, tab, CR, LF. */
CTL_FN int ctl_caps_text_byte(unsigned char c)
{
    return (c >= 0x20 && c <= 0x7e) || c == '\t' || c == '\r' || c == '\n';
}

#define CTL_CAPS_LOOKBACK 64

/* 1 = a string starting at img + i is a WHOLE C string, not the tail of a longer
 * one: i is the image start, or the byte before is a NUL, or between the
 * previous NUL (at most CTL_CAPS_LOOKBACK bytes back) and i there is a byte no
 * text literal holds - the literal follows binary data. That last case is real:
 * in the OSD Glide build (fork retro3dfx-osd 7889f81, md5 cad72fe6) the linker
 * put "RETRO3DFX_CAP:FX_GLIDE_OSD=0" right after a pointer table whose last byte
 * is 0x62 'b' (the image base's high byte; the bytes before it 0x2d 0x71 and 0xd4)
 * - the 2.3.0 rule, a NUL before or nothing, never collected it. A marker inside
 * a longer TEXT string ("xRETROGL_CAP:...", "caps: RETROGL_CAP:...") is still
 * refused. */
CTL_FN int ctl_caps_whole_string_at(const char *img, unsigned long i)
{
    unsigned long k;
    if (i == 0 || img[i - 1] == 0)
        return 1;
    for (k = 1; k <= CTL_CAPS_LOOKBACK && k <= i; k++) {
        unsigned char c = (unsigned char)img[i - k];
        if (c == 0)
            return 0;               /* text back to a NUL: the tail of a longer string */
        if (!ctl_caps_text_byte(c))
            return 1;               /* binary data before it */
    }
    return 0;                       /* text as far back as we look: inside a longer string */
}

/* One pass over img: every whole C string (ctl_caps_whole_string_at) ended by a
 * NUL inside the image, that starts with a marker prefix (ctl_caps_prefix_at)
 * and is at most 96 characters from [A-Za-z0-9_.:=*+- ], copied into out once
 * (a duplicate is not copied again), NUL-separated and double-NUL terminated. A
 * log format ("caps: %s") or a longer string that only contains a marker is not
 * one. Returns how many were collected, or -1 when out overflowed - out then
 * holds every marker that fit, double-NUL terminated. */
CTL_FN int ctl_caps_collect(const char *img, unsigned long len, char *out, unsigned outlen)
{
    unsigned long i = 0;
    unsigned used = 0;
    int n = 0;
    if (!out || outlen < 2)
        return -1;
    out[0] = out[1] = 0;
    if (!img)
        return 0;
    while (i < len) {
        if (ctl_caps_prefix_at(img, len, i) && ctl_caps_whole_string_at(img, i)) {
            unsigned long k = i;
            int ok = 1;
            while (k < len && img[k] && k - i <= 96) {
                char c = img[k];
                if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
                      c == '_' || c == '.' || c == ':' || c == '=' || c == '*' || c == '+' ||
                      c == '-' || c == ' ')) {
                    ok = 0;
                    break;
                }
                k++;
            }
            if (ok && k < len && img[k] == 0 && k - i <= 96 && !ctl_caps_has(out, img + i)) {
                unsigned long m = k - i;
                if (used + m + 2 > outlen)
                    return -1;      /* what fit stays, double-NUL terminated */
                memcpy(out + used, img + i, m);
                used += (unsigned)m;
                out[used++] = 0;
                out[used] = 0;
                n++;
            }
            i = k + 1;
            continue;
        }
        i++;
    }
    return n;
}

/* the value a build declares as var's default ("RETROGL_DEFAULT:<var>=<value>" or
 * "RETRO3DFX_DEFAULT:<var>=<value>"), or NULL */
CTL_FN const char *ctl_caps_default(const char *caps, const char *var)
{
    static const char *const pre[] = { "RETROGL_DEFAULT:", "RETRO3DFX_DEFAULT:" };
    size_t vn;
    unsigned k;
    if (!caps || !var)
        return NULL;
    vn = strlen(var);
    while (*caps) {
        for (k = 0; k < 2; k++) {
            size_t pn = strlen(pre[k]);
            if (strncmp(caps, pre[k], pn) == 0 && strncmp(caps + pn, var, vn) == 0 &&
                caps[pn + vn] == '=')
                return caps + pn + vn + 1;
        }
        caps += strlen(caps) + 1;
    }
    return NULL;
}

enum { CTL_CS_UNGATED, CTL_CS_ALL, CTL_CS_SOME, CTL_CS_NONE, CTL_CS_UNKNOWN };

/* How a choice stands against the examined images of ITS reader (the ICD images
 * for a RETROGL_ marker, the Glide images for a RETRO3DFX_ one): img_caps[k] is
 * the list collected from image k, NULL = image k could not be read.
 *   ALL / SOME - every / at least one read image declares the value: offered;
 *   NONE       - every read image declares its reader's capability list and none
 *                declares this value: it is NOT implemented there;
 *   UNKNOWN    - no image was read, or none declares the value and at least one
 *                declares no capability list at all (an older build - ICD 0.1.92
 *                implements force and declares nothing): nothing shows it is
 *                implemented, and nothing shows it is not.
 * NONE and UNKNOWN are both not offered (fail-closed); they differ in what the
 * panel may SAY about a stored value. An ungated choice is judged by its row's
 * name, as before 2.3.0. */
CTL_FN int ctl_choice_state(const ctl_choice *c, int nimg, const char *const *img_caps)
{
    int k, read = 0, has = 0, unlisted = 0, rd;
    if (!c || !c->cap)
        return CTL_CS_UNGATED;
    rd = ctl_cap_reader(c->cap);
    for (k = 0; k < nimg; k++) {
        if (!img_caps || !img_caps[k])
            continue;
        read++;
        if (ctl_caps_has(img_caps[k], c->cap))
            has++;
        else if (!ctl_caps_listed(img_caps[k], rd))
            unlisted++;
    }
    if (!read)
        return CTL_CS_UNKNOWN;
    if (!has)
        return unlisted ? CTL_CS_UNKNOWN : CTL_CS_NONE;
    return has == read ? CTL_CS_ALL : CTL_CS_SOME;
}

/* fail-closed: a gated value is listed only on positive evidence */
CTL_FN int ctl_choice_offered(int state)
{
    return state == CTL_CS_UNGATED || state == CTL_CS_ALL || state == CTL_CS_SOME;
}

/* 2.4.1 (review of 2.4.0): is choice c of row r LISTED in its combo? A gated value
 * only where an image of its reader offers it (state, ctl_choice_offered) - and an
 * anti-aliasing quality row's non-default values (CTL_F_AA_QUALITY) only while the
 * person allowed experimental anti-aliasing (the AA tab's checkbox, which asks for
 * the AA confirmation), exactly as the AA modes themselves (ctl_aa_choices). 2.4.0
 * listed and wrote them with neither: picking "Quincunx sharper" on a box with AA
 * armed made Glide write never-run slave-chip scaler registers at the next AA open,
 * with no warning. The default (value NULL) is always listed - removing a value
 * never needs a confirmation. */
CTL_FN int ctl_choice_listed(const ctl_row *r, const ctl_choice *c, int state, int allow_exp)
{
    if (!ctl_choice_offered(state))
        return 0;
    if (r && (r->flags & CTL_F_AA_QUALITY) && c && c->value && !allow_exp)
        return 0;
    return 1;
}

/* 2.4.1: does changing row r from what is stored (cur_present, cur) to v need the
 * experimental-AA confirmation? Only an AA quality row's NEW non-default value:
 * removing one (v NULL) or keeping the stored one never does. */
CTL_FN int ctl_aa_quality_needs_consent(const ctl_row *r, int cur_present, const char *cur,
                                        const char *v)
{
    if (!r || !(r->flags & CTL_F_AA_QUALITY) || !v)
        return 0;
    return !(cur_present && cur && strcmp(cur, v) == 0);
}

/* 2.4.0: a state's word in /report's "offered:" lines (r10 section 8) */
CTL_FN const char *ctl_choice_state_name(int state)
{
    switch (state) {
    case CTL_CS_ALL:
        return "all";
    case CTL_CS_SOME:
        return "some";
    case CTL_CS_NONE:
        return "none";
    case CTL_CS_UNKNOWN:
        return "unknown";
    }
    return "ungated";
}

/* Which images do NOT declare choice c (2.4.0, for the row note, /report and
 * Apply's [WARN]): lack[k] = CTL_LACK_NOT (its reader's list lacks c: a game that
 * loads it gets the default), CTL_LACK_UNLISTED (it declares no list at all:
 * whether it implements c cannot be told), CTL_LACK_NO (it declares c, or it was
 * not read). An ungated choice lacks nowhere. Returns how many lack it. */
enum { CTL_LACK_NO, CTL_LACK_NOT, CTL_LACK_UNLISTED };

CTL_FN int ctl_choice_lacking(const ctl_choice *c, int nimg, const char *const *img_caps,
                              unsigned char *lack)
{
    int k, n = 0, rd = c && c->cap ? ctl_cap_reader(c->cap) : CTL_RD_NONE;
    for (k = 0; k < nimg; k++) {
        lack[k] = CTL_LACK_NO;
        if (!c || !c->cap || !img_caps || !img_caps[k] || ctl_caps_has(img_caps[k], c->cap))
            continue;
        lack[k] = ctl_caps_listed(img_caps[k], rd) ? CTL_LACK_NOT : CTL_LACK_UNLISTED;
        n++;
    }
    return n;
}

/* the choice of row r whose value is `value` (NULL = the absent/default one), or NULL */
CTL_FN const ctl_choice *ctl_choice_for(const ctl_row *r, const char *value)
{
    const ctl_choice *c;
    if (!r || !r->choices)
        return NULL;
    for (c = r->choices; c->label; c++)
        if (value ? (c->value && strcmp(c->value, value) == 0) : !c->value)
            return c;
    return NULL;
}

/* "voodoo-cleanroom 0.1.86" -> "0.1.86"; anything else as it is */
CTL_FN const char *ctl_short_ver(const char *v)
{
    if (!v)
        return "";
    return strncmp(v, "voodoo-cleanroom ", 17) == 0 ? v + 17 : v;
}

/* append s to out (cap bytes, always NUL-terminated; what does not fit is cut) */
CTL_FN void ctl_note_cat(char *out, unsigned cap, const char *s)
{
    unsigned n = (unsigned)strlen(out);
    while (s && *s && n + 1 < cap)
        out[n++] = *s++;
    out[n] = 0;
}

/* append a non-negative number in decimal */
CTL_FN void ctl_note_num(char *out, unsigned cap, int v)
{
    char b[12];
    int k = (int)sizeof b - 1;
    b[k] = 0;
    if (v < 0)
        v = 0;
    do {
        b[--k] = (char)('0' + v % 10);
        v /= 10;
    } while (v && k > 0);
    ctl_note_cat(out, cap, b + k);
}

/* 2.4.2: a reader's LISTED, EMPTY capability list - its header and nothing else: an
 * image given it implements none of the gated values (NONE / CTL_LACK_NOT). */
static const char ctl_caps_empty_icd[] = "RETROGL_CAPS 1\0";
static const char ctl_caps_empty_glide[] = "RETRO3DFX_CAPS 1\0";

CTL_FN const char *ctl_caps_empty(int reader)
{
    return reader == CTL_RD_ICD ? ctl_caps_empty_icd
         : reader == CTL_RD_GLIDE ? ctl_caps_empty_glide : NULL;
}

/* 2.4.2 (review of 2.4.1). The capability list an examined image counts with for row
 * r's gated values: `caps` is what it declares (NULL = not read: stays NULL), `ours`
 * that it is our build (a voodoo-cleanroom tag / a RETRO3DFX_ literal), `names` the
 * NAME check's verdict for r (ctl_icd_names; only judged for a row the ICD reads
 * alone, ctl_icd_only).
 *  - an image that is not ours reads none of the gated names: the listed EMPTY list,
 *    "does not implement" (2.4.0, unchanged);
 *  - an ICD image that does not carry r's NAME at all (ctl_icd_ignores: ICD 0.1.86
 *    for RETROGL_TEXCOMPRESS or RETROGL_CUBEMAP) reads no value of the row: the same
 *    EMPTY list. 2.4.1 counted it with its own list - empty for every build before
 *    0.1.93, so UNLISTED: the row note said "does not read RETROGL_TEXCOMPRESS" and
 *    "whether a game that loads it honours "force" cannot be told" of ONE copy, a cube
 *    "face" every listing ICD lacks read UNKNOWN ("declares no values (an older
 *    build) or could not be read" beside a system ICD that lists its values) instead
 *    of NONE, and Apply printed both [WARN]s (reproduced with the 2.4.1 exe under
 *    Wine: system r10, a Quake II 0.1.86 copy, a Quake III r8 copy);
 *  - else its own list. The Glide reader has no name check. */
CTL_FN const char *ctl_image_caps(const ctl_row *r, int reader, int ours, int names,
                                  const char *caps)
{
    if (!caps)
        return NULL;
    if (!ours || (reader == CTL_RD_ICD && ctl_icd_ignores(r, 1, names)))
        return ctl_caps_empty(reader);
    return caps;
}

/* 2.4.2: 1 = what an image lacks of row r is ALREADY said by the name check - the
 * system ICD's "does not read <NAME>" note and [WARN], and list_game_icds' copies -
 * so the stored-value note and the value [WARN] leave it out instead of saying it a
 * second time in other words */
CTL_FN int ctl_image_named(const ctl_row *r, int reader, int names)
{
    return reader == CTL_RD_ICD && ctl_icd_ignores(r, 1, names);
}

/* 2.4.2: drop the images ctl_image_named() marked (named[k] != 0) from the parallel
 * arrays, keeping the order; returns how many are left */
CTL_FN int ctl_images_drop_named(int n, const char **caps, const char **name, const char **ver,
                                 const unsigned char *named)
{
    int k, m = 0;
    for (k = 0; k < n; k++) {
        if (named && named[k])
            continue;
        caps[m] = caps[k];
        name[m] = name[k];
        ver[m] = ver[k];
        m++;
    }
    return m;
}

/* levels of ctl_gated_note: nothing to say / said in grey / said in orange */
enum { CTL_NOTE_NONE, CTL_NOTE_INFO, CTL_NOTE_WARN };

/* 2.4.1 (review of 2.4.0). The row note for a STORED gated value - choice c,
 * judged against the images of its reader (img_caps[k] as for ctl_choice_state;
 * name[k] / ver[k] say which image), with `what` the reader's word ("OpenGL
 * driver", "Glide"). The images that lack c are said in two lists, because only
 * one of them is known to ignore it:
 *   CTL_LACK_NOT      the image lists its values and c is not one: "<images> does
 *                     not implement it: a game that loads it gets the default
 *                     instead."                                       -> WARN
 *   CTL_LACK_UNLISTED the image lists no values at all (an older build - ICD
 *                     0.1.92 implements force and declares nothing): "<images>
 *                     declares no values (an older build): whether a game that
 *                     loads it honours "<value>" cannot be told."    -> INFO
 * 2.4.0's gated_notes ended EVERY list with "gets the default instead", so a
 * stored Force beside a game-local 0.1.92 read as a fault in orange - the audit's
 * finding 2, back in the row note and /report; the combo label and Apply's
 * [WARN] had it right. No image read at all: "nothing shows it is implemented"
 * (WARN, as 2.4.0). At most three images per list, then "and N more". Writes
 * the note into out (cap bytes, "" when there is nothing to say) and returns
 * its level. */
CTL_FN int ctl_gated_note(char *out, unsigned cap, const ctl_choice *c, int nimg,
                          const char *const *img_caps, const char *const *name,
                          const char *const *ver, const char *what)
{
    unsigned char lack[64];
    int k, kind, read = 0, cnt[3] = { 0, 0, 0 }, level = CTL_NOTE_NONE;
    if (!out || cap < 1)
        return CTL_NOTE_NONE;
    out[0] = 0;
    if (!c || !c->cap || !c->value)
        return CTL_NOTE_NONE;
    if (nimg > (int)sizeof lack)
        nimg = (int)sizeof lack;
    ctl_choice_lacking(c, nimg, img_caps, lack);
    for (k = 0; k < nimg; k++) {
        if (img_caps && img_caps[k])
            read++;
        cnt[lack[k] < 3 ? lack[k] : 0]++;
    }
    if (!read) {
        ctl_note_cat(out, cap, "\"");
        ctl_note_cat(out, cap, c->value);
        ctl_note_cat(out, cap, "\" is set, but no ");
        ctl_note_cat(out, cap, what ? what : "driver");
        ctl_note_cat(out, cap, " could be read, so nothing shows it is implemented. ");
        return CTL_NOTE_WARN;
    }
    if (!cnt[CTL_LACK_NOT] && !cnt[CTL_LACK_UNLISTED])
        return CTL_NOTE_NONE;
    ctl_note_cat(out, cap, "\"");
    ctl_note_cat(out, cap, c->value);
    ctl_note_cat(out, cap, "\" is set. ");
    for (kind = CTL_LACK_NOT; kind <= CTL_LACK_UNLISTED; kind++) {
        int shown = 0, many = cnt[kind] > 1;
        if (!cnt[kind])
            continue;
        for (k = 0; k < nimg; k++) {
            if (lack[k] != kind)
                continue;
            if (shown < 3) {
                if (shown)
                    ctl_note_cat(out, cap, ", ");
                ctl_note_cat(out, cap, name && name[k] ? name[k] : "an image");
                ctl_note_cat(out, cap, " (");
                ctl_note_cat(out, cap, ctl_short_ver(ver ? ver[k] : NULL));
                ctl_note_cat(out, cap, ")");
            }
            shown++;
        }
        if (shown > 3) {
            ctl_note_cat(out, cap, " and ");
            ctl_note_num(out, cap, shown - 3);
            ctl_note_cat(out, cap, " more");
        }
        if (kind == CTL_LACK_NOT) {
            ctl_note_cat(out, cap, many ? " do not implement it: a game that loads one of them "
                                          "gets the default instead. "
                                        : " does not implement it: a game that loads it gets "
                                          "the default instead. ");
            level = CTL_NOTE_WARN;
        } else {
            ctl_note_cat(out, cap, many ? " declare no values (older builds): whether a game "
                                          "that loads one of them honours \""
                                        : " declares no values (an older build): whether a "
                                          "game that loads it honours \"");
            ctl_note_cat(out, cap, c->value);
            ctl_note_cat(out, cap, "\" cannot be told. ");
            if (level < CTL_NOTE_INFO)
                level = CTL_NOTE_INFO;
        }
    }
    return level;
}

/* ---- the SLI / anti-aliasing configurations -----------------------------------------
 * SSTH3_SLI_AA_CONFIGURATION as our Glide maps it (h5sliaa.h h5SliAaConfigEnv):
 *   0 single chip  1 single chip + 2x AA  2/5 SLI  3/6 2x AA  4/7 4x AA  8 8x AA
 * and as our ICD maps it on a 4-chip board (fxapi.c): 8 -> 8x, 7 -> 4x, 6 -> 2x,
 * anything else -> 4-way SLI without AA. So on four chips 3 and 4 make the ICD
 * render without AA while Glide forces AA onto its surface: only 6/7/8 mean the
 * same thing to both, and only those are offered there. */

/* 1 = this value turns anti-aliasing on (Glide: aaSample > 0) */
CTL_FN int ctl_aa_is_aa(long cfg)
{
    return cfg == 1 || cfg == 3 || cfg == 4 || cfg == 6 || cfg == 7 || cfg == 8;
}

/* the "all chips in SLI, no AA" value for a board of n chips */
CTL_FN long ctl_aa_sli_value(unsigned nchips)
{
    return nchips >= 4 ? 5 : nchips == 2 ? 2 : 0;
}

#define CTL_AA_VALIDATED    1       /* proven on this board on our stack */
#define CTL_AA_UNTESTED     2       /* no AA, but never run on this board size on our stack */
#define CTL_AA_EXPERIMENTAL 3       /* anti-aliasing: needs the explicit confirmation */
#define CTL_AA_NOT_OFFERED  4

typedef struct ctl_aa_info {
    long        cfg;
    int         status;             /* CTL_AA_* */
    const char *label;
    const char *evidence;
} ctl_aa_info;

/* What a configuration is on a board of n chips, and why. 0 = n unknown. */
CTL_FN void ctl_aa_describe(long cfg, unsigned nchips, ctl_aa_info *o)
{
    o->cfg = cfg;
    o->status = CTL_AA_NOT_OFFERED;
    o->label = "unknown value";
    o->evidence = "not a configuration Glide knows (Glide treats it as SLI without AA)";
    if (nchips >= 4) {
        switch (cfg) {
        case 0:
            o->status = CTL_AA_VALIDATED;
            o->label = "Single chip - 1 of 4 VSA-100s";
            o->evidence = "validated on .124: Quake II 146.8 fps on our whole stack (2026-09-26)";
            return;
        case 2:
        case 5:
            o->status = CTL_AA_VALIDATED;
            o->label = "SLI - all four chips (recommended)";
            o->evidence = "validated on .124: fill 1124.6 Mpix/s = AmigaMerlin's, Quake II "
                          "201 fps at 640x480 (2026-09-26)";
            return;
        case 6:
            o->status = CTL_AA_EXPERIMENTAL;
            o->label = "2x anti-aliasing (EXPERIMENTAL)";
            o->evidence = "runs since the kernel's AA fix of 2026-09-30: Quake II, Quake III, "
                          "UT 436; the ghost / double image of 2026-09-27 was very likely "
                          "the setup window (2026-09-29)";
            return;
        case 7:
            o->status = CTL_AA_EXPERIMENTAL;
            o->label = "4x anti-aliasing (EXPERIMENTAL)";
            o->evidence = "FROZE THE WHOLE PC on 2026-09-26, before the kernel's AA fix of "
                          "2026-09-30; since it runs in Quake II, Quake III, UT 436 and "
                          "Counter-Strike 1.6";
            return;
        case 8:
            o->status = CTL_AA_EXPERIMENTAL;
            o->label = "8x anti-aliasing (EXPERIMENTAL)";
            o->evidence = "froze on 2026-09-30, before the kernel's AA fix that day; since it "
                          "runs in Quake II, Quake III and UT 436";
            return;
        case 1:
            o->label = "single chip + 2x AA";
            o->evidence = "refused by our guarded Glide on a board of more than two chips; an "
                          "unguarded Glide froze .124 with it (2026-09-26)";
            return;
        case 3:
        case 4:
            o->label = cfg == 3 ? "2x AA (two-chip value)" : "4x AA (two-chip value)";
            o->evidence = "a two-chip value: on four chips our OpenGL driver renders without "
                          "AA while Glide forces AA - use 6/7 instead";
            return;
        }
        return;
    }
    if (nchips == 2) {
        switch (cfg) {
        case 0:
            o->status = CTL_AA_UNTESTED;
            o->label = "Single chip";
            o->evidence = "not yet run on a two-chip board on our stack";
            return;
        case 2:
        case 5:
            o->status = CTL_AA_UNTESTED;
            o->label = "SLI - both chips";
            o->evidence = "not yet run on a two-chip board on our stack";
            return;
        case 3:
            o->status = CTL_AA_EXPERIMENTAL;
            o->label = "2x anti-aliasing (EXPERIMENTAL)";
            o->evidence = "never run on a two-chip board on our stack";
            return;
        case 4:
            o->status = CTL_AA_EXPERIMENTAL;
            o->label = "4x anti-aliasing (EXPERIMENTAL)";
            o->evidence = "never run on a two-chip board on our stack";
            return;
        case 1:
        case 6:
        case 7:
        case 8:
            o->label = "AA value for another board size";
            o->evidence = "our OpenGL driver and Glide disagree on this value for two chips";
            return;
        }
        return;
    }
    if (nchips == 1) {
        switch (cfg) {
        case 0:
        case 2:
        case 5:
            o->status = CTL_AA_UNTESTED;
            o->label = "Single chip";
            o->evidence = "the only non-AA mode of a one-chip board";
            return;
        case 1:
            o->status = CTL_AA_EXPERIMENTAL;
            o->label = "2x anti-aliasing (EXPERIMENTAL)";
            o->evidence = "never run on a one-chip board on our stack";
            return;
        }
        o->label = "AA value for another board size";
        o->evidence = "a multi-chip value";
        return;
    }
    o->label = "board size unknown";
    o->evidence = "the driver did not say how many chips the board has - nothing is offered";
}

/* The configurations the panel offers, in the order it lists them: the
 * validated/non-AA ones always, the experimental AA ones only when allowed. */
CTL_FN int ctl_aa_choices(unsigned nchips, int allow_experimental, long *out, int max)
{
    static const long order4[] = { 5, 0, 6, 7, 8 };
    static const long order2[] = { 2, 0, 3, 4 };
    static const long order1[] = { 0, 1 };
    const long *ord;
    int n, i, k = 0;
    ctl_aa_info a;
    if (nchips >= 4) {
        ord = order4;
        n = 5;
    } else if (nchips == 2) {
        ord = order2;
        n = 4;
    } else if (nchips == 1) {
        ord = order1;
        n = 2;
    } else {
        return 0;
    }
    for (i = 0; i < n && k < max; i++) {
        ctl_aa_describe(ord[i], nchips, &a);
        if (a.status == CTL_AA_NOT_OFFERED)
            continue;
        if (a.status == CTL_AA_EXPERIMENTAL && !allow_experimental)
            continue;
        out[k++] = ord[i];
    }
    return k;
}

/* 1 = two values of SSTH3_SLI_AA_CONFIGURATION give this board the same
 * non-AA chip mode (absent = Glide's default 2): absent/2/5 are "all chips in
 * SLI" on 2 and 4 chips, and absent/0/2/5 are all "the one chip" on one. An
 * AA value is only ever the same as itself. A preset uses it to leave a value
 * alone that already means what it would write. */
CTL_FN int ctl_aa_same_mode(int a_present, long a, int b_present, long b, unsigned nchips)
{
    long x = a_present ? a : 2, y = b_present ? b : 2;
    if (x == y)
        return 1;
    if (ctl_aa_is_aa(x) || ctl_aa_is_aa(y))
        return 0;
    if (nchips == 1)
        return (x == 0 || x == 2 || x == 5) && (y == 0 || y == 2 || y == 5);
    return (x == 2 || x == 5) && (y == 2 || y == 5);
}

/* The writes one AA choice turns into. The Diag\SliAA kill switch follows the
 * configuration: armed with an AA mode, deleted with anything else - so it is
 * never left armed behind a non-AA mode by this panel. */
typedef struct ctl_aa_plan {
    int         write_cfg;          /* 1 = write cfg_value (NULL = delete the value) */
    char        cfg_value[8];
    int         cfg_absent;
    int         sliaa;              /* 1 = set 1, -1 = delete the value, 0 = leave it */
    const char *refused;            /* non-NULL: write NOTHING, say this */
} ctl_aa_plan;

/* new_cfg < 0 = "the driver default" (delete the value: Glide's own 2 = SLI). */
CTL_FN void ctl_aa_make_plan(unsigned nchips, long new_cfg, int confirmed, int cur_sliaa,
                             ctl_aa_plan *p)
{
    ctl_aa_info a;
    memset(p, 0, sizeof *p);
    if (new_cfg < 0) {
        p->write_cfg = 1;
        p->cfg_absent = 1;
        p->sliaa = cur_sliaa ? -1 : 0;
        return;
    }
    ctl_aa_describe(new_cfg, nchips, &a);
    if (a.status == CTL_AA_NOT_OFFERED) {
        p->refused = "that configuration is not offered for this board (see the list)";
        return;
    }
    if (ctl_aa_is_aa(new_cfg) && !confirmed) {
        p->refused = "an experimental anti-aliasing mode needs the explicit confirmation";
        return;
    }
    p->write_cfg = 1;
    p->cfg_value[0] = (char)('0' + (int)new_cfg);
    p->cfg_value[1] = 0;
    p->sliaa = ctl_aa_is_aa(new_cfg) ? 1 : (cur_sliaa ? -1 : 0);
}

/* ---- presets --------------------------------------------------------------------
 * A preset fills the controls; nothing is written until Apply. NO preset
 * selects an anti-aliasing mode or touches the kernel AA switch: AA is
 * experimental on this board and needs a person's explicit confirmation. */
enum { CTL_PRESET_DEFAULTS, CTL_PRESET_QUALITY, CTL_PRESET_SPEED, CTL_NPRESETS };

static const char CTL_KEEP[] = "(keep)";        /* leave the control as it is */
static const char CTL_SLI[] = "(sli)";          /* all chips in SLI, for this board */
#define CTL_ABSENT ((const char *)0)            /* the stack's default: delete the value */

typedef struct ctl_preset_row {
    int         id;
    const char *v[CTL_NPRESETS];                /* defaults, quality, speed */
} ctl_preset_row;

static const ctl_preset_row ctl_presets[] = {
    /* id                     defaults     quality      speed      */
    { CTL_ID_VSYNC,         { CTL_ABSENT, "1",         "0"        } },
    { CTL_ID_QUEUE,         { CTL_ABSENT, CTL_ABSENT,  "3"        } },
    { CTL_ID_GLIDE_REFRESH, { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_LOD_DITHER,    { CTL_ABSENT, "1",         CTL_ABSENT } },
    { CTL_ID_ALPHA_DITHER,  { CTL_ABSENT, "3",         CTL_ABSENT } },
    { CTL_ID_OVERLAY,       { CTL_ABSENT, CTL_ABSENT,  CTL_ABSENT } },
    { CTL_ID_GLIDE_GAMMA,   { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_APP_GAMMA,     { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_NO_PLUGIN,     { CTL_ABSENT, CTL_KEEP,    "1"        } },
    { CTL_ID_AA,            { CTL_ABSENT, CTL_SLI,     CTL_SLI    } },
    { CTL_ID_GL_GAMMA,      { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_GL_DITHER,     { CTL_ABSENT, CTL_ABSENT,  CTL_ABSENT } },
    { CTL_ID_GL_LODBIAS,    { CTL_ABSENT, CTL_ABSENT,  CTL_ABSENT } },
    /* Maximum quality turns compression off; Driver defaults leaves it to the game;
     * Maximum speed (2.4.0, r10 R1) forces FXT1 where an installed ICD declares Force
     * - elsewhere ctl_preset_offered turns it into "leave it to the game". 2.3.0 left
     * speed at ABSENT, so pressing it DELETED a chosen Force (Quake III -11 to -31 %) */
    { CTL_ID_GL_TEXCOMPRESS, { CTL_ABSENT, "0",        "force"    } },
    /* 2.3.0: real 16-bit colour is the faster, period-looking choice (r10 R2);
     * the DOOM 3-class rows are left as they are by quality and speed - their
     * defaults are already each feature's best balance on this CPU */
    { CTL_ID_GL_COLOR16,    { CTL_ABSENT, CTL_KEEP,    "1"        } },
    { CTL_ID_GL_EMULATE,    { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_GL_DOT3,       { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_GL_CUBEMAP,    { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_GL_STENCIL2S,  { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_GL_ZBIAS,      { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_GL_AALODBIAS,  { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_GL_TNLCOMPACT, { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    /* 2.4.0: experimental and unmeasured - only Driver defaults touches them (it
     * deletes every stored value); the AA quality rows act only under AA, which no
     * preset ever selects */
    { CTL_ID_GL_TNLREUSE,   { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_GL_VBO,        { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } }, /* 2.4.4 */
    { CTL_ID_OSD,           { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_OSD_KEY,       { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_OSD_POS,       { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_AA_FILTER,     { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_AA_LODBIAS,    { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_AA8_ROOKS,     { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_DESK_REFRESH,  { CTL_KEEP,   CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_2D_TEXT,       { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_2D_PAT,        { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { CTL_ID_2D_LINE,       { CTL_ABSENT, CTL_KEEP,    CTL_KEEP   } },
    { 0, { 0, 0, 0 } }
};

#define CTL_PRESET_KEEP 0
#define CTL_PRESET_SET  1

/* What preset `p` does to the control of row `id`: CTL_PRESET_KEEP, or
 * CTL_PRESET_SET with *val (CTL_ABSENT = the stack's default). A row the table
 * does not list is kept. CTL_SLI becomes this board's SLI value. */
CTL_FN int ctl_preset_value(int p, int id, unsigned nchips, const char **val, char *buf,
                            unsigned buflen)
{
    const ctl_preset_row *r;
    if (p < 0 || p >= CTL_NPRESETS)
        return CTL_PRESET_KEEP;
    for (r = ctl_presets; r->id; r++) {
        if (r->id != id)
            continue;
        if (r->v[p] == CTL_KEEP)
            return CTL_PRESET_KEEP;
        if (r->v[p] == CTL_SLI) {
            if (!nchips || buflen < 2)
                return CTL_PRESET_KEEP;         /* unknown board: leave it */
            buf[0] = (char)('0' + (int)ctl_aa_sli_value(nchips));
            buf[1] = 0;
            *val = buf;
            return CTL_PRESET_SET;
        }
        *val = r->v[p];
        return CTL_PRESET_SET;
    }
    return CTL_PRESET_KEEP;
}

/* 2.4.0 (r10 section 4.4): a preset never writes a value nothing shows is
 * implemented. A gated value (cap != NULL) the examined images of its reader do
 * not offer falls back to the row's default (CTL_ABSENT); everything else - an
 * ungated value, ABSENT itself - passes unchanged. img_caps = the images of the
 * value's reader (the ICD's for a RETROGL_ marker, Glide's for a RETRO3DFX_ one). */
CTL_FN const char *ctl_preset_offered(const ctl_row *r, const char *v, int nimg,
                                      const char *const *img_caps)
{
    const ctl_choice *c = v ? ctl_choice_for(r, v) : NULL;
    if (c && c->cap && !ctl_choice_offered(ctl_choice_state(c, nimg, img_caps)))
        return CTL_ABSENT;
    return v;
}

/* 2.4.2 (review of 2.4.1): what preset p's status line must add about the value v it
 * filled into row r - NULL for nothing. Since 2.4.0 Maximum speed asks for Force
 * (texture compression), and wherever an installed ICD declares it - .124's 0.1.93 r10
 * does - the preset turns on lossy FXT1 storage of EVERY OpenGL game's plain textures,
 * DOOM 3, CS 1.6 and UT99 included, which were never measured with Force (nor its
 * level-load cost; r10 5.2 marks the DOOM 3 effect unmeasured). The button says "no
 * vsync, deeper frame queue": said where it is filled in, not left to the row's help. */
CTL_FN const char *ctl_preset_says(int p, const ctl_row *r, const char *v)
{
    if (p == CTL_PRESET_SPEED && r && r->id == CTL_ID_GL_TEXCOMPRESS && v &&
        strcmp(v, "force") == 0)
        return "it also FORCES lossy FXT1 compression of every OpenGL game's plain textures - "
               "the picture and the level-load time are not measured in DOOM 3, CS or UT99";
    return NULL;
}

/* ---- refresh rates: only what the driver enumerates ------------------------------- */

typedef struct ctl_mode {
    unsigned w, h, bpp, hz;
} ctl_mode;

/* The rates the driver lists for exactly (w, h, bpp), highest first, no
 * duplicates. 0 and 1 Hz are the driver's "default" sentinels, never a rate. */
CTL_FN int ctl_desk_rates(const ctl_mode *m, int n, unsigned w, unsigned h, unsigned bpp,
                          unsigned *out, int max)
{
    int i, j, k = 0;
    for (i = 0; i < n; i++) {
        unsigned hz = m[i].hz;
        if (m[i].w != w || m[i].h != h || m[i].bpp != bpp || hz <= 1)
            continue;
        for (j = 0; j < k && out[j] != hz; j++)
            ;
        if (j < k || k >= max)
            continue;
        out[k++] = hz;
    }
    for (i = 1; i < k; i++)                     /* insertion sort, descending */
        for (j = i; j > 0 && out[j] > out[j - 1]; j--) {
            unsigned t = out[j];
            out[j] = out[j - 1];
            out[j - 1] = t;
        }
    return k;
}

/* 1 = (w, h, bpp, hz) is a mode the driver enumerates */
CTL_FN int ctl_mode_listed(const ctl_mode *m, int n, unsigned w, unsigned h, unsigned bpp,
                           unsigned hz)
{
    int i;
    for (i = 0; i < n; i++)
        if (m[i].w == w && m[i].h == h && m[i].bpp == bpp && m[i].hz == hz && hz > 1)
            return 1;
    return 0;
}

/* The mode to pass through so the display driver builds a NEW surface at the
 * current mode (what the Accel2D* switches need: vcrdd reads them in
 * DrvEnableSurface). Measured on XP SP3 with vcr-kmd (QEMU test bed,
 * 2026-09-28): ChangeDisplaySettingsEx(CDS_RESET) at the SAME mode is only a
 * DrvAssertMode(FALSE)/(TRUE) pair on the same PDEV - no DrvEnableSurface, so
 * the switches are not read. A real mode change is. So: another mode the
 * driver LISTS, as close as possible - the same resolution and depth at the
 * nearest lower refresh (else the nearest higher), else the same resolution at
 * the other of 16/32 bpp (the same refresh if listed, else its highest not
 * above the current one, else its lowest). The resolution never changes, so
 * the desktop's layout does not either. 0 = no such mode: nothing is switched. */
CTL_FN int ctl_bounce_mode(const ctl_mode *m, int n, const ctl_mode *cur, ctl_mode *out)
{
    int i, found = 0;
    unsigned best = 0, other;
    /* 1. same resolution + depth, another refresh: nearest below, else nearest above */
    for (i = 0; i < n; i++)
        if (m[i].w == cur->w && m[i].h == cur->h && m[i].bpp == cur->bpp && m[i].hz > 1 &&
            m[i].hz < cur->hz && m[i].hz > best)
            best = m[i].hz;
    if (!best) {
        for (i = 0; i < n; i++)
            if (m[i].w == cur->w && m[i].h == cur->h && m[i].bpp == cur->bpp && m[i].hz > 1 &&
                m[i].hz > cur->hz && (!best || m[i].hz < best))
                best = m[i].hz;
    }
    if (best) {
        *out = *cur;
        out->hz = best;
        return 1;
    }
    /* 2. same resolution, the other of 16/32 bpp */
    if (cur->bpp != 16 && cur->bpp != 32)
        return 0;
    other = cur->bpp == 32 ? 16 : 32;
    if (ctl_mode_listed(m, n, cur->w, cur->h, other, cur->hz)) {
        *out = *cur;
        out->bpp = other;
        return 1;
    }
    for (i = 0; i < n; i++)
        if (m[i].w == cur->w && m[i].h == cur->h && m[i].bpp == other && m[i].hz > 1 &&
            m[i].hz <= cur->hz && m[i].hz > best) {
            best = m[i].hz;
            found = 1;
        }
    if (!found)
        for (i = 0; i < n; i++)
            if (m[i].w == cur->w && m[i].h == cur->h && m[i].bpp == other && m[i].hz > 1 &&
                (!found || m[i].hz < best)) {
                best = m[i].hz;
                found = 1;
            }
    if (!found)
        return 0;
    *out = *cur;
    out->bpp = other;
    out->hz = best;
    return 1;
}

/* A fullscreen refresh override for Glide: each rate the driver lists at a
 * 16/32-bit mode of at least 512x384, with the smallest and largest resolution
 * it is listed at (for the label). Highest first. */
typedef struct ctl_rate_span {
    unsigned hz;
    unsigned minw, minh, maxw, maxh;
} ctl_rate_span;

CTL_FN int ctl_glide_rates(const ctl_mode *m, int n, ctl_rate_span *out, int max)
{
    int i, j, k = 0;
    for (i = 0; i < n; i++) {
        const ctl_mode *x = &m[i];
        if (x->hz <= 1 || (x->bpp != 16 && x->bpp != 32) || x->w < 512 || x->h < 384)
            continue;
        for (j = 0; j < k && out[j].hz != x->hz; j++)
            ;
        if (j == k) {
            if (k >= max)
                continue;
            out[k].hz = x->hz;
            out[k].minw = out[k].maxw = x->w;
            out[k].minh = out[k].maxh = x->h;
            k++;
            continue;
        }
        if (x->w * x->h < out[j].minw * out[j].minh) {
            out[j].minw = x->w;
            out[j].minh = x->h;
        }
        if (x->w * x->h > out[j].maxw * out[j].maxh) {
            out[j].maxw = x->w;
            out[j].maxh = x->h;
        }
    }
    for (i = 1; i < k; i++)
        for (j = i; j > 0 && out[j].hz > out[j - 1].hz; j--) {
            ctl_rate_span t = out[j];
            out[j] = out[j - 1];
            out[j - 1] = t;
        }
    return k;
}

/* ---- values ------------------------------------------------------------------------ */

/* strict decimal float: [-]digits[.digits], nothing else; 1 = ok */
CTL_FN int ctl_parse_float(const char *s, float *out)
{
    const char *p = s;
    int digits = 0;
    double v = 0, scale = 1;
    int neg = 0;
    if (!s || !*s)
        return 0;
    if (*p == '-' || *p == '+')
        neg = (*p++ == '-');
    for (; *p >= '0' && *p <= '9'; p++, digits++)
        v = v * 10 + (*p - '0');
    if (*p == '.')
        for (p++; *p >= '0' && *p <= '9'; p++, digits++) {
            scale /= 10;
            v += (*p - '0') * scale;
        }
    if (*p || !digits)
        return 0;
    *out = (float)(neg ? -v : v);
    return 1;
}

/* A float control's value as it is written: "absent" at the stack default
 * (within half a step of 0.01), else two decimals. buf >= 16. */
CTL_FN const char *ctl_float_value(float v, float dflt, char *buf)
{
    long c;
    float d = v - dflt;
    if (d < 0.005f && d > -0.005f)
        return CTL_ABSENT;
    c = (long)(v * 100.0f + (v >= 0 ? 0.5f : -0.5f));
    if (c < 0)
        c = 0;                                  /* no control here goes below zero */
    if (c > 999)
        c = 999;                                /* nor to 10.00 */
    buf[0] = (char)('0' + c / 100);
    buf[1] = '.';
    buf[2] = (char)('0' + (c / 10) % 10);
    buf[3] = (char)('0' + c % 10);
    buf[4] = 0;
    return buf;
}

/* ---- the graphics clock, LIVE (vcr-kmd VCR_ESC_CLOCK) ----------------------------------
 * voodoo-cleanroom/vcr-kmd/include/vcr_clock.h is the driver's rule: it moves
 * the MASTER chip's clock at once, in <= 5 MHz steps, and every SLI enable
 * (each game start) copies it to the slave chips; it refuses outside 120-219
 * MHz and while a Glide program holds the board. The panel offers a narrower
 * 133-200 MHz: nothing below is worth having, and above it a 4-chip board's
 * memory - which runs from the same clock - is a fifth past its rating. */
#define CTL_CLK_MIN_MHZ         133
#define CTL_CLK_MAX_MHZ         200
#define CTL_CLK_NOMINAL_KHZ     166000u     /* a VSA-100 board's stock clock, when the
                                             * driver could not read the VBIOS's */
#define CTL_CLK_SAME_KHZ        500u        /* this close to stock IS stock */
#define CTL_CLK_MILD_MAX_KHZ    184000u     /* up to ~183 MHz (+10 %): a mild overclock */

enum { CTL_CLK_STOCK, CTL_CLK_UNDER, CTL_CLK_MILD, CTL_CLK_STRONG };

CTL_FN int ctl_clock_tier(unsigned khz, unsigned boot_khz)
{
    unsigned ref = boot_khz ? boot_khz : CTL_CLK_NOMINAL_KHZ;
    if (khz + CTL_CLK_SAME_KHZ >= ref && khz <= ref + CTL_CLK_SAME_KHZ)
        return CTL_CLK_STOCK;
    if (khz < ref)
        return CTL_CLK_UNDER;
    return khz <= CTL_CLK_MILD_MAX_KHZ ? CTL_CLK_MILD : CTL_CLK_STRONG;
}

/* An overclock asks "keep it?" with a countdown that puts the old clock back:
 * a garbled screen cannot be read to find the button. Stock and below do not
 * ask - that is the direction a person goes to get away from a problem. */
CTL_FN int ctl_clock_confirm(unsigned new_khz, unsigned boot_khz)
{
    int t = ctl_clock_tier(new_khz, boot_khz);
    return t == CTL_CLK_MILD || t == CTL_CLK_STRONG;
}

CTL_FN int ctl_clock_mhz_ok(long mhz)
{
    return mhz >= CTL_CLK_MIN_MHZ && mhz <= CTL_CLK_MAX_MHZ;
}

/* "Use this clock again after Windows restarts": the CRASH GUARD.
 * A saved clock is re-applied at logon only when Windows has shut down
 * CLEANLY since it was set. The proof is Windows' own record,
 * HKLM\SYSTEM\CurrentControlSet\Control\Windows ShutdownTime - 8 bytes, a
 * FILETIME written at every orderly shutdown (measured on .124, 2026-09-29:
 * an agent REBOOT wrote it too, 04:50:56 UTC). The panel keeps the stamp it
 * saw when the clock was set, and again just BEFORE each re-apply; if
 * Windows' stamp is still that one at the next logon, the session that ran
 * the clock ended in a crash, a hang or a power loss, so the card stays at
 * stock and the saved clock is forgotten (a person turns it back on). Only
 * EQUALITY is compared, never order: .124's clock resets after a power loss,
 * and a time comparison could wave a crash through. No stamp on either side
 * is no proof - never a re-apply.
 *
 * A LOGON IS NOT A BOOT: the Run value fires at every logon, a logoff/logon
 * too, and then the stamp has not moved although nothing crashed. So first:
 * when the card STILL RUNS the saved clock (card_has_it: its pllCtrl1 is the
 * saved clock's word - the VBIOS puts its own back at every power-on and
 * reset), there was no reboot since it was set - nothing to apply and nothing
 * to judge. A saved STOCK clock is the same case at every boot. */
enum { CTL_CLK_START_NONE, CTL_CLK_START_APPLY, CTL_CLK_START_UNCLEAN,
       CTL_CLK_START_UNKNOWN, CTL_CLK_START_RANGE, CTL_CLK_START_RUNNING };

CTL_FN int ctl_clock_startup(unsigned saved_khz, int card_has_it, const unsigned char *now,
                             int now_len, const unsigned char *seen, int seen_len)
{
    if (!saved_khz)
        return CTL_CLK_START_NONE;
    if (saved_khz < CTL_CLK_MIN_MHZ * 1000u || saved_khz > CTL_CLK_MAX_MHZ * 1000u)
        return CTL_CLK_START_RANGE;
    if (card_has_it)
        return CTL_CLK_START_RUNNING;
    if (!now || now_len != 8 || !seen || seen_len != 8)
        return CTL_CLK_START_UNKNOWN;
    if (memcmp(now, seen, 8) == 0)
        return CTL_CLK_START_UNCLEAN;
    return CTL_CLK_START_APPLY;
}

/* ---- the card ------------------------------------------------------------------------ */

CTL_FN const char *ctl_card_name(unsigned device, unsigned nchips)
{
    switch (device) {
    case 0x0003: return "3dfx Voodoo Banshee";
    case 0x0004: return "3dfx Voodoo Banshee";
    case 0x0005: return "3dfx Voodoo3";
    case 0x0009:
        return nchips >= 4 ? "3dfx Voodoo5 6000" : nchips == 2 ? "3dfx Voodoo5 5500"
                                                              : "3dfx Voodoo4 4500";
    }
    return "3dfx graphics card";
}

#endif /* CTL_LOGIC_H */
