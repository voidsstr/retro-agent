/*
 * 3dfxctl - the 3dfx Control Panel (Win32, Windows XP; also 2000).
 *
 * A settings panel for a 3dfx card that knows WHICH driver stack drives it:
 *
 *   OUR stack ("clean-room lane", the V5 6000 in .124): the vcr-kmd kernel pair
 *     (vcrmp.sys + vcrdd.dll), our h5 Glide fork and our MesaFX OpenGL ICD.
 *     Detected by the display driver answering VCR_ESC_INFO.
 *   the VINTAGE 3dfxvs driver (retro-3dfx H5 source, AmigaMerlin): the keys the
 *     first 3dfxctl wrote, unchanged.
 *
 * Every control is a row of ctl_logic.h's table, which names the value, where
 * the stack reads it and when. Nothing here writes a value the stack does not
 * read, and every write is read back and reported (the summary after Apply and
 * 3dfxctl.log beside the exe), because a tool that says "applied" without
 * looking is how this project keeps losing time.
 *
 * NO REBOOT. Glide and OpenGL settings are read when a game starts, so they
 * apply at the next game launch (the environment ones: games started from the
 * desktop or Start menu after Apply - Explorer re-reads the environment on the
 * WM_SETTINGCHANGE the panel broadcasts). The kernel switches the panel offers
 * are the ones vcr-kmd reads without a reboot; the 2D ones are read at every
 * new display surface, so the panel re-sets the current display mode once, and
 * every display-mode change it makes goes through tools/vcr_pace.h (the
 * monitor is a 1998-era CRT: at least 3 s between switches, box-wide).
 *
 * THE GRAPHICS CLOCK (the Clock tab, vcr-kmd only) is set LIVE through the
 * driver's VCR_ESC_CLOCK: the master chip moves at once, in <= 5 MHz steps,
 * and every game start carries it to the other chips. An overclock asks to be
 * kept within 15 s or goes back by itself. "Use this clock again after
 * Windows restarts" re-applies it at logon (3dfxctl.exe /startup, a Run
 * value) ONLY after a clean shutdown - Windows' own ShutdownTime stamp must
 * have moved since the clock was set (ctl_clock_startup); after a crash the
 * card stays at stock and the Clock tab says why.
 *
 * ANTI-ALIASING is experimental in this panel. On the V5 6000 it froze the PC until
 * the kernel driver's AA fix of 2026-09-30; since then 2x/4x/8x run, unattended only
 * one setting per clean boot (voodoo-cleanroom/docs/remaining-work.md, "AA"), and
 * the kernel's AA safety net is proven only on the 86Box bed. It is off unless a
 * person ticks "allow experimental AA", reads the warning and says yes; only then
 * are AA modes listed, and choosing one arms the kernel's AA switch (Diag\SliAA).
 * Presets never select AA.
 *
 *   3dfxctl.exe                 the panel
 *   3dfxctl.exe /report FILE    write what the panel sees (stack, every value,
 *                               overrides) to FILE and exit - for the agent
 *   3dfxctl.exe /vintage | /vcr force a lane (testing only)
 *   3dfxctl.exe /startup        the logon half of "use this clock again" (no window)
 *
 * Build: make (i686-w64-mingw32-gcc, static, GUI subsystem; see Makefile).
 */
#define WIN32_LEAN_AND_MEAN
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0501
#endif
#ifndef _WIN32_IE
#define _WIN32_IE 0x0600
#endif
#include <windows.h>
#include <commctrl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <math.h>

#include "vcr_types.h"
#include "vcr_ioctl.h"
#include "vcr_clock.h"          /* the words the driver will write: the clock actually given */

static void ctl_log(const char *fmt, ...);
/* the gate reports into the panel's log - a GUI program has no stderr */
#define VCR_PACE_REPORT(what, err) ctl_log("vcr_pace: %s (error %lu)", (what), (unsigned long)(err))
#include "vcr_pace.h"
#include "ctl_logic.h"

#define CTL_VERSION     "2.4.6"
#define APP_TITLE       "3dfx Control Panel"

/* ---- control ids ------------------------------------------------------------------ */
#define IDC_HEADER      100
#define IDC_TAB         101
#define IDC_OK          102
#define IDC_CANCEL      103
#define IDC_APPLY       104
#define IDC_DEFAULTS    105
#define IDC_STATUS      106
#define IDC_P_QUALITY   110
#define IDC_P_SPEED     111
#define IDC_P_DEFAULTS  112
#define IDC_AA_ALLOW    120
#define IDC_AA_LIST     121
#define IDC_AA_DISARM   122
#define IDC_AA_SCAN     123
#define IDC_AA_LIVE     124
#define IDC_DISP_PROPS  130
#define IDC_2D_STATE    131
#define IDC_RM_OVERRIDE 140
#define IDC_CLK_BAR     150
#define IDC_CLK_SET     151
#define IDC_CLK_PERSIST 152
#define IDC_CLK_P_STOCK 153
#define IDC_CLK_P_150   154
#define IDC_CLK_P_175   155
#define IDC_CLK_P_183   156
#define IDC_ROW_BASE    1000            /* + row index * 4 (+0 control, +1 value label) */

#define WM_APP_DISPDONE (WM_APP + 1)
#define WM_APP_REBUILD  (WM_APP + 2)        /* wp 1 = re-read the machine, 0 = redraw pages */
#define WM_APP_CLOCKDONE (WM_APP + 3)       /* lp = the CLOCKJOB */
#define TIMER_LIVE      1
#define TIMER_COUNTDOWN 2

#define MAXROWS         48
#define MAXITEMS        40
#define MAXMODES        600

/* ---- colours: readable on XP's Luna AND on the fleet's dark classic scheme -------- */
static int g_dark;                          /* COLOR_BTNFACE is dark (the fleet theme) */
static COLORREF c_red(void)    { return g_dark ? RGB(255, 110, 100) : RGB(192, 0, 0); }
static COLORREF c_orange(void) { return g_dark ? RGB(255, 180, 70) : RGB(176, 88, 0); }
static COLORREF c_green(void)  { return g_dark ? RGB(110, 230, 110) : RGB(16, 124, 16); }
static COLORREF c_gray(void)   { return g_dark ? RGB(170, 170, 170) : RGB(96, 96, 96); }
static COLORREF c_blue(void)   { return g_dark ? RGB(120, 190, 255) : RGB(0, 84, 166); }

/* ---- the log: the Advanced tab, and 3dfxctl.log beside the exe -------------------- */
static char g_logbuf[32768];
static char g_logpath[MAX_PATH];
static HWND g_log_edit;

static void ctl_log(const char *fmt, ...)
{
    char line[1024];
    SYSTEMTIME t;
    va_list ap;
    size_t have, n;
    HANDLE h;
    DWORD put;
    GetLocalTime(&t);
    n = (size_t)_snprintf(line, sizeof line, "%04u-%02u-%02u %02u:%02u:%02u  ", t.wYear, t.wMonth,
                          t.wDay, t.wHour, t.wMinute, t.wSecond);
    va_start(ap, fmt);
    _vsnprintf(line + n, sizeof line - n - 3, fmt, ap);
    va_end(ap);
    line[sizeof line - 3] = 0;
    strcat(line, "\r\n");
    n = strlen(line);
    have = strlen(g_logbuf);
    if (have + n + 1 > sizeof g_logbuf) {           /* drop the oldest half */
        memmove(g_logbuf, g_logbuf + have / 2, have - have / 2 + 1);
        have = strlen(g_logbuf);
    }
    memcpy(g_logbuf + have, line, n + 1);
    if (g_log_edit) {
        SetWindowTextA(g_log_edit, g_logbuf);
        SendMessageA(g_log_edit, EM_SETSEL, (WPARAM)-1, (LPARAM)-1);
        SendMessageA(g_log_edit, EM_SCROLLCARET, 0, 0);
    }
    if (g_logpath[0]) {
        h = CreateFileA(g_logpath, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL,
                        OPEN_ALWAYS, 0, NULL);
        if (h != INVALID_HANDLE_VALUE) {
            WriteFile(h, line, (DWORD)n, &put, NULL);
            CloseHandle(h);
        }
    }
}

/* ---- small string helpers ----------------------------------------------------------- */
static void scpy(char *d, const char *s, size_t n)
{
    if (!n)
        return;
    _snprintf(d, n, "%s", s ? s : "");
    d[n - 1] = 0;
}

static void scat(char *d, size_t n, const char *fmt, ...)
{
    size_t have = strlen(d);
    va_list ap;
    if (have + 1 >= n)
        return;
    va_start(ap, fmt);
    _vsnprintf(d + have, n - have - 1, fmt, ap);
    va_end(ap);
    d[n - 1] = 0;
}

static int streq(const char *a, const char *b)
{
    if (!a || !b)
        return a == b;
    return strcmp(a, b) == 0;
}

static const char *ci_strstr(const char *hay, const char *needle)
{
    size_t n = strlen(needle);
    for (; *hay; hay++)
        if (_strnicmp(hay, needle, n) == 0)
            return hay;
    return NULL;
}

/* ---- registry ------------------------------------------------------------------------ */
#define REG_WRONG_TYPE ((LONG)0x7fff0001)

/* ERROR_SUCCESS (text in buf), ERROR_FILE_NOT_FOUND (no key or no value),
 * REG_WRONG_TYPE (a value, but not text - Glide ignores it), or another error */
static LONG reg_get_sz(HKEY root, const char *path, const char *name, char *buf, DWORD n)
{
    HKEY h;
    DWORD type = 0, cb = n - 1;
    LONG r;
    buf[0] = 0;
    r = RegOpenKeyExA(root, path, 0, KEY_READ, &h);
    if (r != ERROR_SUCCESS)
        return r == ERROR_PATH_NOT_FOUND ? ERROR_FILE_NOT_FOUND : r;
    r = RegQueryValueExA(h, name, NULL, &type, (BYTE *)buf, &cb);
    RegCloseKey(h);
    if (r != ERROR_SUCCESS)
        return r;
    if (type != REG_SZ && type != REG_EXPAND_SZ) {
        buf[0] = 0;
        return REG_WRONG_TYPE;
    }
    buf[cb < n ? cb : n - 1] = 0;
    return ERROR_SUCCESS;
}

static LONG reg_get_dword(HKEY root, const char *path, const char *name, DWORD *v)
{
    HKEY h;
    DWORD type = 0, cb = sizeof *v;
    LONG r = RegOpenKeyExA(root, path, 0, KEY_READ, &h);
    if (r != ERROR_SUCCESS)
        return r == ERROR_PATH_NOT_FOUND ? ERROR_FILE_NOT_FOUND : r;
    r = RegQueryValueExA(h, name, NULL, &type, (BYTE *)v, &cb);
    RegCloseKey(h);
    if (r == ERROR_SUCCESS && cb < 4)
        return REG_WRONG_TYPE;
    return r;
}

static LONG reg_set_sz(HKEY root, const char *path, const char *name, const char *val)
{
    HKEY h;
    LONG r = RegCreateKeyExA(root, path, 0, NULL, 0, KEY_SET_VALUE, NULL, &h, NULL);
    if (r != ERROR_SUCCESS)
        return r;
    r = RegSetValueExA(h, name, 0, REG_SZ, (const BYTE *)val, (DWORD)strlen(val) + 1);
    RegCloseKey(h);
    return r;
}

static LONG reg_set_dword(HKEY root, const char *path, const char *name, DWORD v)
{
    HKEY h;
    LONG r = RegCreateKeyExA(root, path, 0, NULL, 0, KEY_SET_VALUE, NULL, &h, NULL);
    if (r != ERROR_SUCCESS)
        return r;
    r = RegSetValueExA(h, name, 0, REG_DWORD, (const BYTE *)&v, sizeof v);
    RegCloseKey(h);
    return r;
}

static LONG reg_set_bin(HKEY root, const char *path, const char *name, const BYTE *v, DWORD n)
{
    HKEY h;
    LONG r = RegCreateKeyExA(root, path, 0, NULL, 0, KEY_SET_VALUE, NULL, &h, NULL);
    if (r != ERROR_SUCCESS)
        return r;
    r = RegSetValueExA(h, name, 0, REG_BINARY, v, n);
    RegCloseKey(h);
    return r;
}

/* the bytes of a REG_BINARY value (at most n); 0 = absent or not binary */
static int reg_get_bin(HKEY root, const char *path, const char *name, BYTE *buf, DWORD n)
{
    HKEY h;
    DWORD type = 0, cb = n;
    LONG r = RegOpenKeyExA(root, path, 0, KEY_READ, &h);
    if (r != ERROR_SUCCESS)
        return 0;
    r = RegQueryValueExA(h, name, NULL, &type, buf, &cb);
    RegCloseKey(h);
    return r == ERROR_SUCCESS && type == REG_BINARY ? (int)cb : 0;
}

/* Deletes a VALUE - never a key. Absent already = success. */
static LONG reg_del_value(HKEY root, const char *path, const char *name)
{
    HKEY h;
    LONG r = RegOpenKeyExA(root, path, 0, KEY_SET_VALUE, &h);
    if (r == ERROR_FILE_NOT_FOUND || r == ERROR_PATH_NOT_FOUND)
        return ERROR_SUCCESS;
    if (r != ERROR_SUCCESS)
        return r;
    r = RegDeleteValueA(h, name);
    RegCloseKey(h);
    return r == ERROR_FILE_NOT_FOUND ? ERROR_SUCCESS : r;
}

static int reg_key_exists(HKEY root, const char *path)
{
    HKEY h;
    if (RegOpenKeyExA(root, path, 0, KEY_READ, &h) != ERROR_SUCCESS)
        return 0;
    RegCloseKey(h);
    return 1;
}

static const char *reg_err(LONG r)
{
    static char b[64];
    if (r == ERROR_ACCESS_DENIED)
        return "access denied - run the panel from an administrator account";
    if (r == REG_WRONG_TYPE)
        return "the value has the wrong type";
    _snprintf(b, sizeof b, "registry error %ld", (long)r);
    b[sizeof b - 1] = 0;
    return b;
}

/* ---- the stack -------------------------------------------------------------------- */
/* A copy of OUR ICD that a game loads by name from its own folder instead of the
 * system ICD: retrogl.dll (Quake II's gl_driver / Quake III's r_glDriver
 * "retrogl" - the bench and deploy171.py stage it there). Such a game reads the
 * settings ITS copy reads, so a row only the ICD reads is judged per copy too. */
#define MAXGAMEICD      16
typedef struct {
    char          path[MAX_PATH];
    char          ver[40];          /* "voodoo-cleanroom 0.1.N" */
    unsigned char reads[64];        /* as STACK.icd_reads */
    char          caps[CTL_CAPS_MAX]; /* 2.3.0: its capability markers (ctl_caps_collect;
                                     * an ICD older than 0.1.93: none) */
    int           ncaps;            /* 2.4.0: how many; -1 = more than the list holds
                                     * (what fit is kept - ctl_caps_collect) */
} GAMEICD;

/* 2.4.0: a copy of OUR h5 Glide a game loads from its own folder before system32's
 * (the all-ours lane stages one there; our ICD a game loads resolves glide3x.dll
 * the same way). Its RETRO3DFX_ capability markers gate the Glide rows' values. */
#define MAXGAMEGLIDE    16
typedef struct {
    char          path[MAX_PATH];
    char          caps[CTL_CAPS_MAX];
    int           ncaps;            /* -1 = overflow, as GAMEICD */
} GAMEGLIDE;

typedef struct {
    int         lane;               /* CTL_LANE_VCR / CTL_LANE_VINTAGE / 0 */
    int         forced;
    int         have_info;
    vcr_info    info;
    int         have_dd;
    ULONG       dd[4];              /* dd_mode, exclusive_pid, hwc_requests, screen */
    int         have_2d;
    int         size_2d;
    vcr_2d_stats st2d;
    unsigned    nchips;             /* what Glide is told (vcr_info.glide_chips) */
    char        adapter[128];
    int         has_3dfxvs_dev0;
    const char *glide_key;
    char        glide_dll[MAX_PATH];
    int         glide_present, glide_guard, glide_trace, glide_noplugin;
    char        icd_name[64], icd_dll[MAX_PATH], icd_ver[64];
    int         icd_present;
    char        icd_caps[CTL_CAPS_MAX]; /* 2.3.0: the system ICD's capability markers */
    int         icd_ncaps;          /* 2.4.0: how many; -1 = overflow (what fit is kept) */
    char        glide_caps[CTL_CAPS_MAX]; /* 2.4.0: the system Glide's (RETRO3DFX_) markers */
    int         glide_ncaps;        /* -1 = overflow */
    int         glide_ours;         /* it carries a RETRO3DFX_ literal: our fork (e767d89+) */
    GAMEGLIDE   gglide[MAXGAMEGLIDE]; /* game-local copies of OUR Glide (scan_game_glides) */
    int         ngglide;
    unsigned char icd_reads[64];    /* per ctl_rows[] index, for the rows ctl_icd_only()
                                     * judges: the system ICD carries the name(s) (any
                                     * other row is not searched and reads 0) */
    GAMEICD     gicd[MAXGAMEICD];   /* game-local copies of OUR ICD (scan_game_icds) */
    int         ngicd;
    int         plugin_present;
    char        plugin_path[MAX_PATH];
    DEVMODEA    cur, reg;
    int         have_cur, have_reg;
    ctl_mode    modes[MAXMODES];
    int         nmodes;
    int         sliaa_present;
    DWORD       sliaa;
    int         themed;
    int         have_clock;         /* the driver answers VCR_ESC_CLOCK for a Voodoo */
    vcr_clock_res clk;              /* its last answer: every chip's word, read back */
} STACK;
static STACK G;
/* every row of the table has its slot in G.icd_reads */
typedef char ctl_icd_reads_fits[(sizeof ctl_rows / sizeof ctl_rows[0]) <= 64 ? 1 : -1];

static int esc_call(ULONG code, void *out, int cout)
{
    HDC dc = GetDC(NULL);
    int n;
    if (!dc)
        return 0;
    n = ExtEscape(dc, (int)code, 0, NULL, cout, (LPSTR)out);
    ReleaseDC(NULL, dc);
    return n;
}

/* the graphics clock (VCR_ESC_CLOCK): 1 = the driver answered with a whole
 * vcr_clock_res (its result says what happened); 0 = no answer at all (a
 * vcr-kmd older than the live clock, or not vcr-kmd) */
static int clock_call(ULONG op, ULONG khz, vcr_clock_res *res)
{
    HDC dc = GetDC(NULL);
    vcr_clock_req rq;
    int n;
    memset(res, 0, sizeof *res);
    if (!dc)
        return 0;
    memset(&rq, 0, sizeof rq);
    rq.size = sizeof rq;
    rq.op = op;
    rq.target_khz = khz;
    n = ExtEscape(dc, (int)VCR_ESC_CLOCK, (int)sizeof rq, (LPCSTR)&rq, (int)sizeof *res,
                  (LPSTR)res);
    ReleaseDC(NULL, dc);
    return n >= (int)sizeof *res && res->size >= sizeof *res;
}

/* 1 = our driver's mode list is NOT limited to what the monitor accepts
 * (Diag\EdidFilter = 0): then no fixed refresh rate is offered or set */
static int mon_unfiltered(void)
{
    return G.lane == CTL_LANE_VCR && G.have_info && G.info.backend == VCR_HW_VOODOO &&
           !G.info.mon_filter;
}

static void stack_live(void)
{
    int n;
    memset(&G.info, 0, sizeof G.info);
    n = esc_call(VCR_ESC_INFO, &G.info, sizeof G.info);
    G.have_info = n > 0 && G.info.size >= FIELD_OFFSET(vcr_info, glide_chips);
    memset(G.dd, 0, sizeof G.dd);
    G.have_dd = G.have_info && esc_call(VCR_ESC_DD_STATS, G.dd, sizeof G.dd) >= (int)sizeof G.dd;
    memset(&G.st2d, 0, sizeof G.st2d);
    G.size_2d = G.have_info ? esc_call(VCR_ESC_2D_STATS, &G.st2d, sizeof G.st2d) : 0;
    G.have_2d = G.size_2d >= (int)VCR_2DS_SIZE_V1;
    if (G.have_info)
        G.nchips = G.info.glide_chips ? G.info.glide_chips : G.info.nchips;
    memset(&G.cur, 0, sizeof G.cur);
    G.cur.dmSize = sizeof G.cur;
    G.have_cur = EnumDisplaySettingsA(NULL, ENUM_CURRENT_SETTINGS, &G.cur);
    memset(&G.reg, 0, sizeof G.reg);
    G.reg.dmSize = sizeof G.reg;
    G.have_reg = EnumDisplaySettingsA(NULL, ENUM_REGISTRY_SETTINGS, &G.reg);
    G.sliaa = 0;
    G.sliaa_present = reg_get_dword(HKEY_LOCAL_MACHINE, CTL_KEY_DIAG, "SliAA", &G.sliaa) ==
                      ERROR_SUCCESS;
    /* the clock: a GET only reads registers (the driver writes nothing) */
    G.have_clock = G.have_info && G.info.backend == VCR_HW_VOODOO &&
                   clock_call(VCR_CLOCK_OP_GET, 0, &G.clk) && G.clk.result == VCR_CLOCK_R_OK &&
                   G.clk.boot_khz;
}

/* the whole file, for a marker search (a Glide or ICD DLL: a few MB) */
static char *read_file(const char *path, DWORD *len)
{
    HANDLE h = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL,
                           OPEN_EXISTING, 0, NULL);
    DWORD sz, got = 0;
    char *b;
    if (h == INVALID_HANDLE_VALUE)
        return NULL;
    sz = GetFileSize(h, NULL);
    if (sz == INVALID_FILE_SIZE || sz > 16u << 20) {
        CloseHandle(h);
        return NULL;
    }
    b = (char *)malloc(sz + 1);
    if (b && (!ReadFile(h, b, sz, &got, NULL) || got != sz)) {
        free(b);
        b = NULL;
    }
    CloseHandle(h);
    if (b) {
        b[sz] = 0;
        *len = sz;
    }
    return b;
}

static const char *mem_find(const char *b, DWORD len, const char *s)
{
    size_t n = strlen(s);
    DWORD i;
    if (len < n)
        return NULL;
    for (i = 0; i + n <= len; i++)
        if (b[i] == s[0] && memcmp(b + i, s, n) == 0)
            return b + i;
    return NULL;
}

/* 2.4.0: an image's capability markers into caps (ctl_caps_collect), and the count
 * (-1 = more than the panel's list holds: what fit is kept, the values beyond it are
 * not offered - fail-closed - and the log, /report and the rows say so; 2.3.0
 * dropped the whole list without a word) */
static int caps_examine(const char *b, DWORD len, char *caps, const char *path)
{
    int n = ctl_caps_collect(b, len, caps, CTL_CAPS_MAX);
    if (n < 0)
        ctl_log("%s: more capability markers than the panel's %u-byte list - the values "
                "beyond it are not offered (fail-closed); the ones that fit are kept", path,
                (unsigned)CTL_CAPS_MAX);
    return n;
}

/* 1 = the glide3x.dll could be read; *guard = it carries our fork's SLI/AA guard
 * (GR_EXTENSION token). 2.4.0: caps (CTL_CAPS_MAX bytes, may be NULL) = its RETRO3DFX_
 * capability markers, *ncaps their count (-1 = overflow), *ours = it carries any
 * RETRO3DFX_ literal (our fork since e767d89; a Glide that is not ours reads none of
 * the Glide rows' 2.4.0 names) */
static int glide_dll_check(const char *path, int *guard, int *trace, int *noplugin, char *caps,
                           int *ncaps, int *ours)
{
    DWORD len = 0;
    char *b = read_file(path, &len);
    if (!b)
        return 0;
    *guard = mem_find(b, len, "RETRO3DFX_SLIAA_GUARD") != NULL;
    if (trace)
        *trace = mem_find(b, len, "RETRO3DFX_AA_TRACE") != NULL;
    if (noplugin)
        *noplugin = mem_find(b, len, "FX_GLIDE_NO_PLUGIN") != NULL;
    if (ours)
        *ours = mem_find(b, len, "RETRO3DFX_") != NULL;
    if (caps) {
        int n = caps_examine(b, len, caps, path);
        if (ncaps)
            *ncaps = n;
    }
    free(b);
    return 1;
}

/* What an ICD image says about itself: its "voodoo-cleanroom 0.1.N" tag in ver
 * (empty when it carries none - not ours), and per row ctl_icd_only() judges
 * whether it carries that row's name(s) - the names it reads are getenv()
 * literals in it, so a row only the ICD reads, with a name this build lacks,
 * would be ignored. Only those rows are searched (a few MB each); every other
 * slot of reads is left as it is. */
static void icd_examine(const char *b, DWORD len, char *ver, size_t vn, unsigned char *reads,
                        char *caps, int *ncaps, const char *path)
{
    const char *v = mem_find(b, len, "voodoo-cleanroom ");
    const ctl_row *r;
    for (r = ctl_rows; r->name; r++)
        if (ctl_icd_only(r))
            reads[r - ctl_rows] = (unsigned char)ctl_icd_names(r, b, len);
    /* 2.3.0: the values this build declares (fxcaps.h). 2.4.0: an overflow keeps
     * what fit and is said (caps_examine) - 2.3.0 emptied the list silently */
    *ncaps = caps_examine(b, len, caps, path);
    ver[0] = 0;
    if (v) {
        size_t k;
        for (k = 0; k + 1 < vn && v + k < b + len && v[k] != ']' && v[k] != 0; k++)
            ver[k] = v[k];
        ver[k] = 0;
    }
}

/* Every game-local copy of OUR ICD (GAMEICD): <games>\<title>\retrogl.dll, in the
 * same game folders the AA warning's Glide scan walks. A retrogl.dll that is not
 * ours (no voodoo-cleanroom tag) is not judged - nothing is claimed about it. */
static void scan_game_icds(void)
{
    static const char *const roots[] = { "C:\\Games", "D:\\Games" };
    unsigned k;
    char path[MAX_PATH];
    WIN32_FIND_DATAA fd;
    HANDLE f;
    G.ngicd = 0;
    for (k = 0; k < 2 && G.ngicd < MAXGAMEICD; k++) {
        _snprintf(path, sizeof path, "%s\\*", roots[k]);
        path[sizeof path - 1] = 0;
        f = FindFirstFileA(path, &fd);
        if (f == INVALID_HANDLE_VALUE)
            continue;
        do {
            GAMEICD *g = &G.gicd[G.ngicd];
            DWORD len = 0;
            char *b;
            if (!(fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) || fd.cFileName[0] == '.')
                continue;
            memset(g, 0, sizeof *g);
            _snprintf(g->path, sizeof g->path, "%s\\%s\\retrogl.dll", roots[k], fd.cFileName);
            g->path[sizeof g->path - 1] = 0;
            if (GetFileAttributesA(g->path) == INVALID_FILE_ATTRIBUTES)
                continue;
            b = read_file(g->path, &len);
            if (!b)
                continue;
            icd_examine(b, len, g->ver, sizeof g->ver, g->reads, g->caps, &g->ncaps, g->path);
            free(b);
            if (g->ver[0])
                G.ngicd++;
        } while (G.ngicd < MAXGAMEICD && FindNextFileA(f, &fd));
        FindClose(f);
    }
}

/* 2.4.0: every game-local copy of OUR Glide (GAMEGLIDE): <games>\<title>\glide3x.dll in
 * the same game folders. A game - and our ICD a game loads - resolves glide3x.dll in
 * the game's own folder before system32, so a Glide row's value reaches that game
 * only if ITS copy implements it. A glide3x.dll that is not ours (no RETRO3DFX_
 * literal: AmigaMerlin's, a wrapper) is not judged - nothing is claimed about it. */
static void scan_game_glides(void)
{
    static const char *const roots[] = { "C:\\Games", "D:\\Games" };
    unsigned k;
    char path[MAX_PATH];
    WIN32_FIND_DATAA fd;
    HANDLE f;
    G.ngglide = 0;
    for (k = 0; k < 2 && G.ngglide < MAXGAMEGLIDE; k++) {
        _snprintf(path, sizeof path, "%s\\*", roots[k]);
        path[sizeof path - 1] = 0;
        f = FindFirstFileA(path, &fd);
        if (f == INVALID_HANDLE_VALUE)
            continue;
        do {
            const char *const *sub;
            if (!(fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) || fd.cFileName[0] == '.')
                continue;
            /* 2.4.1: the game folder AND the folders a title keeps its exe in
             * (ctl_game_dll_subdirs: Bin\, System\) - the exe's folder is where
             * LoadLibrary finds a game's own glide3x.dll */
            for (sub = ctl_game_dll_subdirs; *sub && G.ngglide < MAXGAMEGLIDE; sub++) {
                GAMEGLIDE *g = &G.gglide[G.ngglide];
                int guard = 0, ours = 0;
                memset(g, 0, sizeof *g);
                _snprintf(g->path, sizeof g->path, "%s\\%s%s\\glide3x.dll", roots[k],
                          fd.cFileName, *sub);
                g->path[sizeof g->path - 1] = 0;
                if (GetFileAttributesA(g->path) == INVALID_FILE_ATTRIBUTES)
                    continue;
                if (glide_dll_check(g->path, &guard, NULL, NULL, g->caps, &g->ncaps, &ours) &&
                    ours)
                    G.ngglide++;
            }
        } while (G.ngglide < MAXGAMEGLIDE && FindNextFileA(f, &fd));
        FindClose(f);
    }
}

/* 2.4.0: the capability lists of every image a game may load for `reader` (the ICD
 * for a RETROGL_ marker, Glide for a RETRO3DFX_ one): the system one first (when it
 * could be read), then each game-local copy of ours, with a name and version for
 * the notes. Each list is the one the image counts with for row r's gated values
 * (ctl_image_caps): a SYSTEM image that is not ours, and since 2.4.2 an ICD that
 * does not carry r's NAME at all (the name check - a game-local 0.1.86 for
 * RETROGL_TEXCOMPRESS), is given a listed, EMPTY list - "does not implement"
 * (NONE), which is true - rather than its own, which before 0.1.93 lists nothing
 * and would read as "cannot be told". named[k] (may be NULL) = 1 when the name
 * check already says what image k lacks (ctl_image_named). Returns the count. */
static int reader_images(const ctl_row *r, int reader, const char **caps, const char **name,
                         const char **ver, unsigned char *named, int max)
{
    int n = 0, k, ri = r ? (int)(r - ctl_rows) : -1;
    if (reader == CTL_RD_ICD) {
        if (G.icd_present && n < max) {
            int nm = ri >= 0 ? G.icd_reads[ri] : 1;
            caps[n] = ctl_image_caps(r, reader, G.icd_ver[0] != 0, nm, G.icd_caps);
            if (named)
                named[n] = (unsigned char)ctl_image_named(r, reader, nm);
            name[n] = G.icd_dll;
            ver[n++] = G.icd_ver[0] ? G.icd_ver : "not ours";
        }
        for (k = 0; k < G.ngicd && n < max; k++, n++) {
            int nm = ri >= 0 ? G.gicd[k].reads[ri] : 1;
            caps[n] = ctl_image_caps(r, reader, 1, nm, G.gicd[k].caps);
            if (named)
                named[n] = (unsigned char)ctl_image_named(r, reader, nm);
            name[n] = G.gicd[k].path;
            ver[n] = G.gicd[k].ver;
        }
    } else if (reader == CTL_RD_GLIDE) {
        if (G.glide_present && n < max) {
            caps[n] = ctl_image_caps(r, reader, G.glide_ours, 1, G.glide_caps);
            if (named)
                named[n] = 0;
            name[n] = G.glide_dll;
            ver[n++] = G.glide_ours ? "our h5 Glide" : "not ours";
        }
        for (k = 0; k < G.ngglide && n < max; k++, n++) {
            caps[n] = ctl_image_caps(r, reader, 1, 1, G.gglide[k].caps);
            if (named)
                named[n] = 0;
            name[n] = G.gglide[k].path;
            ver[n] = "our h5 Glide";
        }
    }
    return n;
}

/* 1 = an image of `reader` overflowed the panel's list (some values cannot be offered) */
static int reader_overflowed(int reader)
{
    int k;
    if (reader == CTL_RD_ICD) {
        if (G.icd_present && G.icd_ncaps < 0)
            return 1;
        for (k = 0; k < G.ngicd; k++)
            if (G.gicd[k].ncaps < 0)
                return 1;
    } else if (reader == CTL_RD_GLIDE) {
        if (G.glide_present && G.glide_ncaps < 0)
            return 1;
        for (k = 0; k < G.ngglide; k++)
            if (G.gglide[k].ncaps < 0)
                return 1;
    }
    return 0;
}

static const char *reader_what(int reader)
{
    return reader == CTL_RD_GLIDE ? "Glide" : "OpenGL driver";
}

/* the most images of one reader: the system one + every game-local copy */
#define MAXIMG          (1 + (MAXGAMEICD > MAXGAMEGLIDE ? MAXGAMEICD : MAXGAMEGLIDE))

/* 2.3.0: how a gated choice of row r stands against every image a game may load for
 * it - 2.4.0: of ITS reader (ctl_choice_state; an ungated choice: CTL_CS_UNGATED);
 * 2.4.2: each image with the list it counts with for r (reader_images) */
static int choice_state(const ctl_row *r, const ctl_choice *c)
{
    const char *caps[MAXIMG], *name[MAXIMG], *ver[MAXIMG];
    int n;
    if (!c || !c->cap)
        return CTL_CS_UNGATED;
    n = reader_images(r, ctl_cap_reader(c->cap), caps, name, ver, NULL, MAXIMG);
    return ctl_choice_state(c, n, caps);
}

/* 2.4.0: a preset's value for row r through ctl_preset_offered - a gated value no
 * examined image of its reader offers becomes the row's default */
static const char *preset_gate(const ctl_row *r, const char *v)
{
    const ctl_choice *c = v ? ctl_choice_for(r, v) : NULL;
    const char *caps[MAXIMG], *name[MAXIMG], *ver[MAXIMG];
    int n = c && c->cap ? reader_images(r, ctl_cap_reader(c->cap), caps, name, ver, NULL, MAXIMG)
                        : 0;
    return ctl_preset_offered(r, v, n, caps);
}

/* "voodoo-cleanroom 0.1.86" -> "0.1.86" (ctl_short_ver) */
static const char *icd_short_ver(const char *v)
{
    return ctl_short_ver(v);
}

/* The game-local copies of our ICD that IGNORE row r (ignoring = 1) or read it
 * (ignoring = 0), judged copy by copy with ctl_icd_ignores, appended to out as
 * "path (0.1.N), path (0.1.N) and 3 more". Returns how many there are. */
static int list_game_icds(char *out, size_t n, const ctl_row *r, int ignoring)
{
    int i, k = 0;
    for (i = 0; i < G.ngicd; i++) {
        const GAMEICD *g = &G.gicd[i];
        if (ctl_icd_ignores(r, 1, g->reads[r - ctl_rows]) != ignoring)
            continue;
        if (k < 2)
            scat(out, n, "%s%s (%s)", k ? ", " : "", g->path, icd_short_ver(g->ver));
        k++;
    }
    if (k > 2)
        scat(out, n, " and %d more", k - 2);
    return k;
}

static void stack_detect(int force_lane)
{
    DISPLAY_DEVICEA dd;
    DWORD i;
    char sys[MAX_PATH], tmp[MAX_PATH], val[MAX_PATH];
    DEVMODEA dm;

    memset(&G, 0, sizeof G);
    stack_live();
    for (i = 0; i < 16; i++) {
        memset(&dd, 0, sizeof dd);
        dd.cb = sizeof dd;
        if (!EnumDisplayDevicesA(NULL, i, &dd, 0))
            break;
        if (dd.StateFlags & DISPLAY_DEVICE_PRIMARY_DEVICE) {
            scpy(G.adapter, dd.DeviceString, sizeof G.adapter);
            break;
        }
    }
    if (force_lane) {
        G.lane = force_lane;
        G.forced = 1;
    } else if (G.have_info) {
        G.lane = CTL_LANE_VCR;
    } else if (reg_key_exists(HKEY_LOCAL_MACHINE, "SYSTEM\\CurrentControlSet\\Services\\3dfxvs") &&
               (ci_strstr(G.adapter, "3dfx") || ci_strstr(G.adapter, "voodoo"))) {
        G.lane = CTL_LANE_VINTAGE;
    }
    G.has_3dfxvs_dev0 = reg_key_exists(HKEY_LOCAL_MACHINE, CTL_KEY_3DFXVS_DEV0);
    G.glide_key = ctl_glide_regpath(G.has_3dfxvs_dev0);

    GetSystemDirectoryA(sys, sizeof sys);
    _snprintf(G.glide_dll, sizeof G.glide_dll, "%s\\glide3x.dll", sys);
    G.glide_dll[sizeof G.glide_dll - 1] = 0;
    G.glide_present = glide_dll_check(G.glide_dll, &G.glide_guard, &G.glide_trace,
                                      &G.glide_noplugin, G.glide_caps, &G.glide_ncaps,
                                      &G.glide_ours);
    _snprintf(G.plugin_path, sizeof G.plugin_path, "%s\\3dfxspl3.dll", sys);
    G.plugin_path[sizeof G.plugin_path - 1] = 0;
    G.plugin_present = GetFileAttributesA(G.plugin_path) != INVALID_FILE_ATTRIBUTES;
    if (!G.plugin_present) {
        GetWindowsDirectoryA(tmp, sizeof tmp);
        _snprintf(G.plugin_path, sizeof G.plugin_path, "%s\\3dfxspl3.dll", tmp);
        G.plugin_path[sizeof G.plugin_path - 1] = 0;
        G.plugin_present = GetFileAttributesA(G.plugin_path) != INVALID_FILE_ATTRIBUTES;
    }

    /* the system OpenGL ICD, by the name the display driver reports */
    scpy(G.icd_name, "3dfx", sizeof G.icd_name);
    if (G.have_info && G.info.ogl_name[0]) {
        for (i = 0; i < 31 && G.info.ogl_name[i]; i++)
            G.icd_name[i] = (char)(G.info.ogl_name[i] < 0x80 ? G.info.ogl_name[i] : '?');
        G.icd_name[i] = 0;
    }
    _snprintf(tmp, sizeof tmp, "SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\OpenGLDrivers\\%s",
              G.icd_name);
    tmp[sizeof tmp - 1] = 0;
    if (reg_get_sz(HKEY_LOCAL_MACHINE, tmp, "Dll", val, sizeof val) == ERROR_SUCCESS ||
        reg_get_sz(HKEY_LOCAL_MACHINE,
                   "SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\OpenGLDrivers", G.icd_name,
                   val, sizeof val) == ERROR_SUCCESS) {
        _snprintf(G.icd_dll, sizeof G.icd_dll, "%s\\%s%s", sys, val,
                  ci_strstr(val, ".dll") ? "" : ".dll");
        G.icd_dll[sizeof G.icd_dll - 1] = 0;
        {
            DWORD len = 0;
            char *b = read_file(G.icd_dll, &len);
            if (b) {
                G.icd_present = 1;
                icd_examine(b, len, G.icd_ver, sizeof G.icd_ver, G.icd_reads, G.icd_caps,
                            &G.icd_ncaps, G.icd_dll);
                free(b);
            }
        }
    }
    /* and every game-local copy of ours: only our lane has the rows judged */
    if (G.lane == CTL_LANE_VCR) {
        scan_game_icds();
        scan_game_glides();
    }

    /* every mode the driver enumerates */
    for (i = 0; G.nmodes < MAXMODES; i++) {
        memset(&dm, 0, sizeof dm);
        dm.dmSize = sizeof dm;
        if (!EnumDisplaySettingsA(NULL, i, &dm))
            break;
        G.modes[G.nmodes].w = dm.dmPelsWidth;
        G.modes[G.nmodes].h = dm.dmPelsHeight;
        G.modes[G.nmodes].bpp = dm.dmBitsPerPel;
        G.modes[G.nmodes].hz = dm.dmDisplayFrequency;
        G.nmodes++;
    }
}

/* the uxtheme calls, resolved at run time (a classic-only box has no theme) */
typedef HRESULT(WINAPI *PFN_ETDT)(HWND, DWORD);
typedef BOOL(WINAPI *PFN_ISTHEME)(void);
static PFN_ETDT p_EnableThemeDialogTexture;

static void theme_init(void)
{
    HMODULE ux = LoadLibraryA("uxtheme.dll");
    PFN_ISTHEME active, appthemed;
    COLORREF f = GetSysColor(COLOR_BTNFACE);
    g_dark = (GetRValue(f) * 30 + GetGValue(f) * 59 + GetBValue(f) * 11) < 128 * 100;
    if (!ux)
        return;
    active = (PFN_ISTHEME)GetProcAddress(ux, "IsThemeActive");
    appthemed = (PFN_ISTHEME)GetProcAddress(ux, "IsAppThemed");
    p_EnableThemeDialogTexture = (PFN_ETDT)GetProcAddress(ux, "EnableThemeDialogTexture");
    G.themed = active && appthemed && active() && appthemed() && p_EnableThemeDialogTexture;
}

/* ---- the rows: current (from the machine) and pending (from the controls) ---------- */
typedef struct {
    const ctl_row *row;
    int     present;                /* the value exists where the stack reads it */
    char    cur[64];
    int     pend_present;
    char    pend[64];
    char    note[1024];             /* overrides, oddities, why a control is disabled - and
                                     * which installed ICDs ignore it (rows_load) */
    int     note_level;             /* 0 info, 1 warning, 2 an override that WINS */
    int     disabled;
    /* combo items: value per item index */
    int     nitems;
    char    ival[MAXITEMS][24];
    int     iabsent[MAXITEMS];
    HWND    hctl, hval, hwhen;
} ROWSTATE;
static ROWSTATE R[MAXROWS];
static int NR;

/* overrides of our settings that the panel found elsewhere (a copy that WINS) */
typedef struct {
    HKEY    root;
    char    path[160];
    char    name[48];
    char    value[64];
    char    what[200];
} OVERRIDE;
static OVERRIDE OV[32];
static int NOV;
static int g_rm_overrides;          /* "remove them on Apply" */

static int g_allow_exp;             /* the experimental-AA checkbox */
static int g_aa_confirmed;          /* the person said yes to the warning, this session */

static ROWSTATE *rs_by_id(int id)
{
    int i;
    for (i = 0; i < NR; i++)
        if (R[i].row->id == id)
            return &R[i];
    return NULL;
}

/* vintage gamma LUT (the first 3dfxctl's): gamma from the midpoint of the curve */
static double v_gamma_get(const char *name, double dflt, int *present)
{
    HKEY h;
    DWORD type, cb = 256 * sizeof(ULONG);
    ULONG tab[256];
    double g = dflt;
    *present = 0;
    if (RegOpenKeyExA(HKEY_LOCAL_MACHINE, CTL_KEY_V_DEV0, 0, KEY_READ, &h) != ERROR_SUCCESS)
        return dflt;
    if (RegQueryValueExA(h, name, 0, &type, (BYTE *)tab, &cb) == ERROR_SUCCESS &&
        type == REG_BINARY && cb >= 129 * sizeof(ULONG)) {
        int mid = (int)(tab[128] & 0xFF);
        *present = 1;
        if (mid > 1 && mid < 255)
            g = log(128.0 / 255.0) / log((double)mid / 255.0);
    }
    RegCloseKey(h);
    return g;
}

/* 1 written, 0 failed, -1 refused (a desktop gamma that would wash out the 2D desktop) */
static int v_gamma_set(const char *name, double g, int clamp_safe)
{
    HKEY h;
    ULONG tab[256];
    int i;
    LONG r;
    if (g < 0.30)
        g = 0.30;
    if (g > 3.00)
        g = 3.00;
    for (i = 0; i < 256; i++) {
        double o = (i == 0) ? 0.0 : pow((double)i / 255.0, 1.0 / g) * 255.0 + 0.5;
        int v = (o < 0) ? 0 : (o > 255) ? 255 : (int)o;
        tab[i] = ((ULONG)v << 16) | ((ULONG)v << 8) | (ULONG)v;
    }
    if (clamp_safe && (int)(tab[128] & 0xFF) >= 0xE0)
        return -1;
    if (RegCreateKeyExA(HKEY_LOCAL_MACHINE, CTL_KEY_V_DEV0, 0, 0, 0, KEY_SET_VALUE, 0, &h, 0) !=
        ERROR_SUCCESS)
        return 0;
    r = RegSetValueExA(h, name, 0, REG_BINARY, (const BYTE *)tab, sizeof tab);
    RegCloseKey(h);
    return r == ERROR_SUCCESS;
}

static HKEY store_root(int store)
{
    return store == CTL_ST_ENV ? HKEY_CURRENT_USER : HKEY_LOCAL_MACHINE;
}

static const char *store_path(int store)
{
    switch (store) {
    case CTL_ST_GLIDE:  return G.glide_key;
    case CTL_ST_ENV:    return CTL_KEY_USER_ENV;
    case CTL_ST_DIAG:   return CTL_KEY_DIAG;
    case CTL_ST_V_DEV0: return CTL_KEY_V_DEV0;
    case CTL_ST_V_D3D:  return CTL_KEY_V_D3D;
    case CTL_ST_V_GLIDE: return CTL_KEY_V_GLIDE;
    }
    return "";
}

static const char *store_where(int store)
{
    static char b[200];
    switch (store) {
    case CTL_ST_ENV:     return "HKCU\\Environment";
    case CTL_ST_DISPLAY: return "the display mode";
    }
    _snprintf(b, sizeof b, "HKLM\\%s", store_path(store));
    b[sizeof b - 1] = 0;
    return b;
}

/* the first name of a "A|B|C" row */
static void first_name(const ctl_row *r, char *out, size_t n)
{
    const char *bar = strchr(r->name, '|');
    size_t k = bar ? (size_t)(bar - r->name) : strlen(r->name);
    if (k >= n)
        k = n - 1;
    memcpy(out, r->name, k);
    out[k] = 0;
}

static void add_override(HKEY root, const char *path, const char *name, const char *value,
                         const char *what)
{
    OVERRIDE *o;
    if (NOV >= (int)(sizeof OV / sizeof OV[0]))
        return;
    o = &OV[NOV++];
    o->root = root;
    scpy(o->path, path, sizeof o->path);
    scpy(o->name, name, sizeof o->name);
    scpy(o->value, value, sizeof o->value);
    scpy(o->what, what, sizeof o->what);
}

/* Where else our stack reads this name - the copies that WIN over the panel's
 * store (an override) or that apply when the panel's value is absent (info). */
static void row_scan_elsewhere(ROWSTATE *s)
{
    const ctl_row *r = s->row;
    char name[48], v[128], line[300];
    const char *bar;
    const char *p = r->name;
    if (!(r->lanes & CTL_LANE_VCR))
        return;
    while (p && *p) {
        bar = strchr(p, '|');
        _snprintf(name, sizeof name, "%.*s", (int)(bar ? bar - p : (int)strlen(p)), p);
        name[sizeof name - 1] = 0;
        p = bar ? bar + 1 : NULL;
        if (r->store == CTL_ST_GLIDE) {
            /* hwcGetenv: process environment, then HKCU\<key>, then HKLM\<key> */
            if (reg_get_sz(HKEY_CURRENT_USER, CTL_KEY_USER_ENV, name, v, sizeof v) == ERROR_SUCCESS) {
                _snprintf(line, sizeof line, "OVERRIDDEN: %s=%s in your environment "
                          "(HKCU\\Environment) wins over this setting. ", name, v);
                scat(s->note, sizeof s->note, "%s", line);
                s->note_level = 2;
                add_override(HKEY_CURRENT_USER, CTL_KEY_USER_ENV, name, v,
                             "user environment - wins over the Glide registry key");
            } else if (reg_get_sz(HKEY_LOCAL_MACHINE, CTL_KEY_SYSTEM_ENV, name, v, sizeof v) ==
                       ERROR_SUCCESS) {
                scat(s->note, sizeof s->note, "OVERRIDDEN: %s=%s in the system environment "
                     "wins over this setting. ", name, v);
                s->note_level = 2;
                add_override(HKEY_LOCAL_MACHINE, CTL_KEY_SYSTEM_ENV, name, v,
                             "system environment - wins over the Glide registry key");
            } else if (GetEnvironmentVariableA(name, v, sizeof v) > 0) {
                scat(s->note, sizeof s->note, "This session's environment has %s=%s (set by "
                     "whatever started the panel); a game started the same way would use it. ",
                     name, v);
                if (s->note_level < 1)
                    s->note_level = 1;
            }
            if (reg_get_sz(HKEY_CURRENT_USER, G.glide_key, name, v, sizeof v) == ERROR_SUCCESS) {
                scat(s->note, sizeof s->note, "OVERRIDDEN: HKCU\\%s has %s=%s, which Glide reads "
                     "before HKLM. ", G.glide_key, name, v);
                s->note_level = 2;
                add_override(HKEY_CURRENT_USER, G.glide_key, name, v,
                             "per-user Glide key - Glide reads it before HKLM");
            }
        } else if (r->store == CTL_ST_ENV) {
            int in_sys = 0;
            if (reg_get_sz(HKEY_LOCAL_MACHINE, CTL_KEY_SYSTEM_ENV, name, v, sizeof v) ==
                ERROR_SUCCESS) {
                in_sys = 1;
                scat(s->note, sizeof s->note, "The system environment also has %s=%s: it applies "
                     "whenever this is Default. ", name, v);
            }
            /* hwcGetenv reads the process environment BEFORE the Glide key, so
             * with the system environment carrying the name the key reaches only
             * a game started without it (e.g. by the retro agent). Until 2.1.2
             * this said "Glide-only games use it" either way - on .124 it read
             * as vsync OFF for every Glide game while the system environment had
             * FX_GLIDE_SWAPINTERVAL=1 (2026-10-03). */
            if ((r->flags & CTL_F_R_GLIDE) &&
                (reg_get_sz(HKEY_LOCAL_MACHINE, G.glide_key, name, v, sizeof v) == ERROR_SUCCESS ||
                 reg_get_sz(HKEY_CURRENT_USER, G.glide_key, name, v, sizeof v) == ERROR_SUCCESS))
                scat(s->note, sizeof s->note, in_sys
                     ? "The Glide key also has %s=%s, but Glide reads the environment first: it "
                       "reaches only a game started without the variable (one the retro agent "
                       "starts). "
                     : "The Glide key also has %s=%s: Glide-only games use it when this is Default "
                       "(OpenGL games never do). ", name, v);
        }
    }
}

/* 2.4.0 (audit finding: 2.3.0's capability verdicts reached neither the row nor
 * /report - a stored Force that a game-local 0.1.89 copy ignores carried no note).
 * What the installed images of the row's reader say about its gated values:
 *  1. a STORED gated value that an image lacks (ctl_gated_note, 2.4.1): the images
 *     that list their values and lack it "do not implement it" - a game that loads
 *     one gets the default (warning level); the images that list no values at all
 *     (an older build) cannot be judged - "whether a game that loads it honours it
 *     cannot be told" (info: 2.4.0 said "gets the default" of those too, of ICD
 *     0.1.92, which implements force); no image read at all (warning);
 *  2. the gated values NOT listed here (fail-closed), and why (info);
 *  3. an image whose capability list overflowed the panel's (warning).
 * The /report settings line prints the note, so the agent sees it too. */
static void gated_notes(ROWSTATE *s)
{
    const ctl_row *r = s->row;
    const ctl_choice *c;
    const char *caps[MAXIMG], *name[MAXIMG], *ver[MAXIMG];
    unsigned char named[MAXIMG];
    char lst[700];
    int rd = CTL_RD_NONE, n, unoff = 0;
    if (r->lanes != CTL_LANE_VCR || !r->choices)
        return;
    for (c = r->choices; c->label; c++)
        if (c->cap) {
            rd = ctl_cap_reader(c->cap);
            break;
        }
    if (rd == CTL_RD_NONE)
        return;                         /* no gated value: judged by its name, as before */
    n = reader_images(r, rd, caps, name, ver, named, MAXIMG);
    if (s->present && (c = ctl_choice_for(r, s->cur)) != NULL && c->cap) {
        /* 2.4.2: an image the name check already reported (it does not read the row at
         * all - "does not read <NAME>" above) is left out of the value note: 2.4.1
         * said of the same copy "whether it honours ... cannot be told" */
        const char *vc[MAXIMG], *vn[MAXIMG], *vv[MAXIMG];
        int m, lv;
        memcpy(vc, caps, sizeof vc);
        memcpy(vn, name, sizeof vn);
        memcpy(vv, ver, sizeof vv);
        m = ctl_images_drop_named(n, vc, vn, vv, named);
        lv = n && !m ? CTL_NOTE_NONE
                     : ctl_gated_note(lst, sizeof lst, c, m, vc, vn, vv, reader_what(rd));
        if (lv != CTL_NOTE_NONE)
            scat(s->note, sizeof s->note, "%s", lst);
        if (lv == CTL_NOTE_WARN && s->note_level < 1)
            s->note_level = 1;
    }
    lst[0] = 0;
    for (c = r->choices; c->label; c++) {
        if (!c->cap || ctl_choice_offered(ctl_choice_state(c, n, caps)))
            continue;
        if (unoff < 3)
            scat(lst, sizeof lst, "%s\"%s\"", unoff ? ", " : "", c->label);
        unoff++;
    }
    if (unoff > 3)
        scat(lst, sizeof lst, " and %d more", unoff - 3);
    if (unoff)
        scat(s->note, sizeof s->note, n ? "Not listed (no installed %s declares %s): %s. "
                                        : "Not listed (no %s could be read%s): %s. ",
             reader_what(rd), n ? (unoff > 1 ? "them" : "it") : "", lst);
    if (reader_overflowed(rd)) {
        scat(s->note, sizeof s->note, "The panel could not read an installed %s's whole "
             "capability list (3dfxctl.log names it) - a value beyond it is not listed. ",
             reader_what(rd));
        if (s->note_level < 1)
            s->note_level = 1;
    }
}

static void rows_load(void)
{
    const ctl_row *r;
    char name[48], v[64];
    LONG e;
    NR = 0;
    NOV = 0;
    for (r = ctl_rows; r->name && NR < MAXROWS; r++) {
        ROWSTATE *s;
        if (!(r->lanes & G.lane))
            continue;
        s = &R[NR++];
        memset(s, 0, sizeof *s);
        s->row = r;
        switch (r->store) {
        case CTL_ST_DISPLAY:
            s->present = G.have_cur;
            _snprintf(s->cur, sizeof s->cur, "%lu", (unsigned long)G.cur.dmDisplayFrequency);
            break;
        case CTL_ST_DIAG: {
            DWORD d = 0;
            e = reg_get_dword(HKEY_LOCAL_MACHINE, CTL_KEY_DIAG, r->name, &d);
            if (e == ERROR_SUCCESS) {
                if (r->choices == ctl_c_2d_on) {
                    /* default ON: only an explicit 0 is a setting */
                    if (!d) {
                        s->present = 1;
                        strcpy(s->cur, "0");
                    }
                } else if (d) {
                    s->present = 1;
                    strcpy(s->cur, "1");
                }
            }
            break;
        }
        default:
            if (r->kind == CTL_K_V_GAMMA) {
                double g = v_gamma_get(r->name, r->fdef, &s->present);
                _snprintf(s->cur, sizeof s->cur, "%.2f", g);
                break;
            }
            first_name(r, name, sizeof name);
            if (r->flags & CTL_F_DWORD) {
                DWORD d = 0;
                e = reg_get_dword(store_root(r->store), store_path(r->store), name, &d);
                if (e == ERROR_SUCCESS) {
                    s->present = 1;
                    _snprintf(s->cur, sizeof s->cur, "%lu", (unsigned long)d);
                }
            } else {
                e = reg_get_sz(store_root(r->store), store_path(r->store), name, v, sizeof v);
                if (e == ERROR_SUCCESS) {
                    s->present = 1;
                    scpy(s->cur, v, sizeof s->cur);
                } else if (e == REG_WRONG_TYPE) {
                    scat(s->note, sizeof s->note, "%s holds %s as a number; the stack reads text "
                         "only, so it is ignored - Apply rewrites it. ", store_where(r->store),
                         name);
                    s->note_level = 1;
                }
            }
            if (r->flags & CTL_F_TRIPLE) {          /* R, G, B written as one */
                char g2[64], b2[64];
                const char *p1 = strchr(r->name, '|'), *p2 = p1 ? strchr(p1 + 1, '|') : NULL;
                char gn[48], bn[48];
                if (p1 && p2) {
                    _snprintf(gn, sizeof gn, "%.*s", (int)(p2 - p1 - 1), p1 + 1);
                    gn[sizeof gn - 1] = 0;
                    scpy(bn, p2 + 1, sizeof bn);
                    if (reg_get_sz(HKEY_LOCAL_MACHINE, G.glide_key, gn, g2, sizeof g2) !=
                            ERROR_SUCCESS)
                        g2[0] = 0;
                    if (reg_get_sz(HKEY_LOCAL_MACHINE, G.glide_key, bn, b2, sizeof b2) !=
                            ERROR_SUCCESS)
                        b2[0] = 0;
                    if (!streq(g2, s->present ? s->cur : "") ||
                        !streq(b2, s->present ? s->cur : "")) {
                        scat(s->note, sizeof s->note, "Red, green and blue are set separately "
                             "(R=%s G=%s B=%s); Apply writes one value to all three. ",
                             s->present ? s->cur : "-", g2[0] ? g2 : "-", b2[0] ? b2 : "-");
                        if (s->note_level < 1)
                            s->note_level = 1;
                    }
                }
            }
            break;
        }
        if (!s->present && r->kind == CTL_K_V_INT) {
            /* vintage number: absent is its driver's default, shown as that number */
            s->present = 1;
            _snprintf(s->cur, sizeof s->cur, "%ld", (long)r->fdef);
        }
        if (!s->present && r->vdflt && r->kind == CTL_K_CHOICE) {
            /* vintage: an absent value means its driver's default - shown as that value,
             * and written only if the user picks another */
            s->present = 1;
            scpy(s->cur, r->vdflt, sizeof s->cur);
        }
        s->pend_present = s->present;
        memcpy(s->pend, s->cur, sizeof s->pend);
        if ((r->flags & CTL_F_NEEDS_PLUGIN) && !G.plugin_present) {
            s->disabled = 1;
            scat(s->note, sizeof s->note, "No splash plugin (3dfxspl3.dll) is installed, so "
                 "there is no splash to skip. ");
        }
        if (r->store == CTL_ST_DIAG && G.lane == CTL_LANE_VCR && r->id != CTL_ID_AA) {
            /* a driver older than the switch never reads it: say so (a driver with no
             * 2D report at all is said once, under the three rows) */
            if (G.have_2d && r->id != CTL_ID_2D_TEXT && G.size_2d < (int)sizeof(vcr_2d_stats))
                scat(s->note, sizeof s->note, "The installed display driver predates this switch "
                     "(its 2D report has no pattern/line counters) - it would be ignored. ");
        }
        /* only our ICD reads it, and an installed one does not carry the name
         * (RETROGL_TEXCOMPRESS on our ICD up to 0.1.88): say which - for a game
         * that loads that ICD an Apply would store a value nothing reads. The
         * system ICD and the game-local copies are said apart: a game reads what
         * the ICD IT loads reads (Quake III 1.32c ran a 0.1.89 copy over a 0.1.86
         * system ICD on .124, 2026-12-15). */
        if (ctl_icd_ignores(r, G.icd_present, G.icd_reads[r - ctl_rows])) {
            scat(s->note, sizeof s->note, "The system OpenGL driver (%s%s%s) does not read %s - "
                 "an older build, or not ours - so a game that loads it ignores this "
                 "setting. ", G.icd_dll, G.icd_ver[0] ? " - " : "", G.icd_ver, r->name);
            if (s->note_level < 1)
                s->note_level = 1;
        }
        if (ctl_icd_only(r)) {
            char lst[700];
            lst[0] = 0;
            if (list_game_icds(lst, sizeof lst, r, 1)) {
                scat(s->note, sizeof s->note, "Game-local copies of our OpenGL driver that do not "
                     "read %s (a game that loads one ignores this setting): %s. ", r->name, lst);
                if (s->note_level < 1)
                    s->note_level = 1;
            }
            lst[0] = 0;
            if (ctl_icd_ignores(r, G.icd_present, G.icd_reads[r - ctl_rows]) &&
                list_game_icds(lst, sizeof lst, r, 0))
                scat(s->note, sizeof s->note, "Game-local copies that do read it (a game that "
                     "loads one follows this setting): %s. ", lst);
        }
        /* 2.4.0: the capability verdicts on the row (and so in /report) */
        gated_notes(s);
        row_scan_elsewhere(s);
    }
    /* settings the table does not offer that silently change the AA mode */
    if (G.lane == CTL_LANE_VCR) {
        static const char *const hidden[] = { "FX_GLIDE_AA_SAMPLE", "FX_GLIDE_NUM_CHIPS" };
        unsigned k;
        for (k = 0; k < 2; k++) {
            if (reg_get_sz(HKEY_CURRENT_USER, CTL_KEY_USER_ENV, hidden[k], v, sizeof v) ==
                ERROR_SUCCESS)
                add_override(HKEY_CURRENT_USER, CTL_KEY_USER_ENV, hidden[k], v,
                             "overrides the SLI/AA mode (user environment)");
            if (reg_get_sz(HKEY_LOCAL_MACHINE, CTL_KEY_SYSTEM_ENV, hidden[k], v, sizeof v) ==
                ERROR_SUCCESS)
                add_override(HKEY_LOCAL_MACHINE, CTL_KEY_SYSTEM_ENV, hidden[k], v,
                             "overrides the SLI/AA mode (system environment)");
            if (reg_get_sz(HKEY_CURRENT_USER, G.glide_key, hidden[k], v, sizeof v) ==
                ERROR_SUCCESS)
                add_override(HKEY_CURRENT_USER, G.glide_key, hidden[k], v,
                             "overrides the SLI/AA mode (per-user Glide key)");
            if (reg_get_sz(HKEY_LOCAL_MACHINE, G.glide_key, hidden[k], v, sizeof v) ==
                ERROR_SUCCESS)
                add_override(HKEY_LOCAL_MACHINE, G.glide_key, hidden[k], v,
                             "overrides the SLI/AA mode (Glide key)");
        }
    }
    {
        ROWSTATE *aa = rs_by_id(CTL_ID_AA);
        g_allow_exp = (aa && aa->present && ctl_aa_is_aa(atol(aa->cur))) ||
                      (G.sliaa_present && G.sliaa);
    }
    g_aa_confirmed = 0;
    g_rm_overrides = 0;
}

static int row_changed(const ROWSTATE *s)
{
    if (s->pend_present != s->present)
        return 1;
    return s->present && strcmp(s->pend, s->cur) != 0;
}

static int any_changed(void)
{
    int i;
    for (i = 0; i < NR; i++)
        if (row_changed(&R[i]))
            return 1;
    return g_rm_overrides && NOV > 0;
}

static void set_pend(ROWSTATE *s, const char *v)
{
    s->pend_present = v != NULL;
    scpy(s->pend, v ? v : "", sizeof s->pend);
}

/* ---- UI ------------------------------------------------------------------------------ */
static HINSTANCE g_hi;
static HWND g_main, g_tab, g_status, g_header, g_tip;
static HWND g_page[CTL_NTABS];
static int g_tabmap[CTL_NTABS];             /* tab index -> CTL_TAB_* */
static int g_ntabs;
static HFONT g_font, g_bold, g_big, g_small;
static HICON g_icon, g_icon_small;
static int g_busy;                          /* a display change is in flight */
static int g_close_after;
static char g_summary[16384];
static RECT g_pagerc;
static HWND g_aa_live, g_2d_state;

static void ui_set_status(const char *fmt, ...)
{
    char b[400];
    va_list ap;
    va_start(ap, fmt);
    _vsnprintf(b, sizeof b, fmt, ap);
    va_end(ap);
    b[sizeof b - 1] = 0;
    if (g_status)
        SetWindowTextA(g_status, b);
}

static void ui_update_buttons(void)
{
    int ch = any_changed();
    EnableWindow(GetDlgItem(g_main, IDC_APPLY), ch && !g_busy);
    EnableWindow(GetDlgItem(g_main, IDC_OK), !g_busy);
    EnableWindow(GetDlgItem(g_main, IDC_CANCEL), !g_busy);
    EnableWindow(GetDlgItem(g_main, IDC_DEFAULTS), !g_busy && G.lane == CTL_LANE_VCR);
    if (!g_busy)
        ui_set_status(ch ? "Changes pending - Apply writes them."
                         : "No pending changes.");
}

/* an in-memory dialog template: no controls, "MS Shell Dlg 2" 8 pt (Tahoma on XP) */
static LPCDLGTEMPLATEA dlg_template(WORD *buf, size_t words, DWORD style, DWORD exstyle,
                                    short cx, short cy, const char *title)
{
    WORD *p = buf;
    DLGTEMPLATE *t = (DLGTEMPLATE *)p;
    memset(buf, 0, words * sizeof(WORD));
    t->style = style | DS_SETFONT;
    t->dwExtendedStyle = exstyle;
    t->cdit = 0;
    t->cx = cx;
    t->cy = cy;
    p = (WORD *)(t + 1);
    *p++ = 0;                                           /* no menu */
    *p++ = 0;                                           /* the dialog class */
    p += MultiByteToWideChar(CP_ACP, 0, title, -1, (LPWSTR)p, 64);
    *p++ = 8;
    MultiByteToWideChar(CP_ACP, 0, "MS Shell Dlg 2", -1, (LPWSTR)p, 32);
    return (LPCDLGTEMPLATEA)t;
}

static HWND mk(HWND parent, const char *cls, const char *text, DWORD style, int x, int y, int w,
               int h, int id, HFONT f)
{
    HWND c = CreateWindowExA(0, cls, text, WS_CHILD | WS_VISIBLE | style, x, y, w, h, parent,
                             (HMENU)(INT_PTR)id, g_hi, NULL);
    SendMessageA(c, WM_SETFONT, (WPARAM)(f ? f : g_font), 0);
    return c;
}

/* coloured statics: remembered with their colour */
typedef struct { HWND h; int color; } COLSTATIC;
static COLSTATIC g_cs[256];
static int g_ncs;
enum { COL_NONE, COL_RED, COL_ORANGE, COL_GREEN, COL_GRAY, COL_BLUE };

static HWND mk_col(HWND parent, const char *text, int x, int y, int w, int h, int color, HFONT f)
{
    HWND c = mk(parent, "STATIC", text, SS_LEFT | SS_NOPREFIX, x, y, w, h, 0, f);
    if (g_ncs < (int)(sizeof g_cs / sizeof g_cs[0])) {
        g_cs[g_ncs].h = c;
        g_cs[g_ncs].color = color;
        g_ncs++;
    }
    return c;
}

static void set_col(HWND h, int color)
{
    int i;
    for (i = 0; i < g_ncs; i++)
        if (g_cs[i].h == h)
            g_cs[i].color = color;
}

static COLORREF col_ref(int c)
{
    switch (c) {
    case COL_RED:    return c_red();
    case COL_ORANGE: return c_orange();
    case COL_GREEN:  return c_green();
    case COL_GRAY:   return c_gray();
    case COL_BLUE:   return c_blue();
    }
    return GetSysColor(COLOR_BTNTEXT);
}

static void tip_add(HWND owner, HWND ctl, const char *text)
{
    TOOLINFOA ti;
    if (!g_tip || !ctl || !text)
        return;
    memset(&ti, 0, sizeof ti);
    ti.cbSize = TTTOOLINFOA_V2_SIZE;
    ti.uFlags = TTF_IDISHWND | TTF_SUBCLASS;
    ti.hwnd = owner;
    ti.uId = (UINT_PTR)ctl;
    ti.lpszText = (LPSTR)text;
    SendMessageA(g_tip, TTM_ADDTOOLA, 0, (LPARAM)&ti);
}

/* text rows needed for a string at width w (a rough measure: Tahoma 8 ~ 5.6 px/char) */
static int text_lines(const char *s, int w)
{
    int per = w / 6, n = 1, col = 0;
    if (per < 10)
        per = 10;
    for (; *s; s++) {
        if (*s == '\n' || ++col >= per) {
            n++;
            col = 0;
        }
    }
    return n;
}

static const char *when_text(int when)
{
    switch (when) {
    case CTL_WHEN_LAUNCH:   return "next game launch";
    case CTL_WHEN_EXPLORER: return "next game launch *";
    case CTL_WHEN_NOW:      return "applied now";
    case CTL_WHEN_REBOOT:   return "reboot / next game";
    }
    return "";
}

static void section(HWND page, const char *title, int *y, int w)
{
    mk(page, "STATIC", title, SS_LEFT | SS_NOPREFIX, 12, *y, w - 24, 16, 0, g_bold);
    mk(page, "STATIC", "", SS_ETCHEDHORZ, 12, *y + 17, w - 24, 2, 0, NULL);
    *y += 24;
}

/* ---- one row's control -------------------------------------------------------------- */
static void float_label(ROWSTATE *s, int pos)
{
    char b[64];
    const ctl_row *r = s->row;
    float v = pos / 100.0f;
    _snprintf(b, sizeof b, "%.2f%s", v, (v - r->fdef < 0.005f && v - r->fdef > -0.005f)
              ? "  (default)" : "");
    b[sizeof b - 1] = 0;
    if (s->hval)
        SetWindowTextA(s->hval, b);
}

static int combo_add(ROWSTATE *s, const char *label, const char *value)
{
    int i;
    if (s->nitems >= MAXITEMS)
        return -1;
    i = (int)SendMessageA(s->hctl, CB_ADDSTRING, 0, (LPARAM)label);
    SendMessageA(s->hctl, CB_SETITEMDATA, i, s->nitems);
    s->iabsent[s->nitems] = value == NULL;
    scpy(s->ival[s->nitems], value ? value : "", sizeof s->ival[0]);
    return s->nitems++;
}

static void combo_select_pending(ROWSTATE *s)
{
    int n = (int)SendMessageA(s->hctl, CB_GETCOUNT, 0, 0), i, sel = -1;
    for (i = 0; i < n; i++) {
        int k = (int)SendMessageA(s->hctl, CB_GETITEMDATA, i, 0);
        if (k < 0 || k >= s->nitems)
            continue;
        if (s->pend_present ? (!s->iabsent[k] && strcmp(s->ival[k], s->pend) == 0)
                            : s->iabsent[k]) {
            sel = i;
            break;
        }
    }
    SendMessageA(s->hctl, CB_SETCURSEL, sel, 0);
}

static void aa_fill_combo(ROWSTATE *s)
{
    long cfgs[12];
    int n, i, cur_listed = 0;
    ctl_aa_info a;
    char lab[200];
    long curv = s->pend_present ? atol(s->pend) : -1;
    SendMessageA(s->hctl, CB_RESETCONTENT, 0, 0);
    s->nitems = 0;
    if (!s->present || !s->pend_present)
        combo_add(s, G.nchips >= 2 ? "Driver default - Glide's own (all chips in SLI)"
                                   : "Driver default - Glide's own (single chip)", NULL);
    n = ctl_aa_choices(G.nchips, g_allow_exp, cfgs, 12);
    for (i = 0; i < n; i++) {
        char v[8];
        ctl_aa_describe(cfgs[i], G.nchips, &a);
        _snprintf(lab, sizeof lab, "%s  [value %ld]", a.label, cfgs[i]);
        lab[sizeof lab - 1] = 0;
        _snprintf(v, sizeof v, "%ld", cfgs[i]);
        combo_add(s, lab, v);
        if (s->pend_present && cfgs[i] == curv)
            cur_listed = 1;
    }
    /* the value in force but not offered: show it, as itself */
    if (s->pend_present && !cur_listed) {
        /* SLI written as the other SLI value (2 on a 4-chip board, 5 on a 2-chip one) */
        long sli = ctl_aa_sli_value(G.nchips);
        if (G.nchips >= 2 && (curv == 2 || curv == 5) && curv != sli) {
            ctl_aa_describe(curv, G.nchips, &a);
            _snprintf(lab, sizeof lab, "%s  [value %ld, as set now]", a.label, curv);
        } else {
            ctl_aa_describe(curv, G.nchips, &a);
            _snprintf(lab, sizeof lab, "Current: value %s - %s (not offered here)", s->pend,
                      a.label);
        }
        lab[sizeof lab - 1] = 0;
        combo_add(s, lab, s->pend);
    }
    combo_select_pending(s);
}

/* A choice row's combo: the values its row lists here (ctl_choice_listed), and a
 * stored value that is not listed shown as itself with the reason. Called by
 * build_row, and (2.4.1) again for the anti-aliasing quality rows whenever the
 * experimental-AA checkbox changes (aa_quality_refresh). */
static void choice_fill_combo(ROWSTATE *s)
{
    const ctl_row *r = s->row;
    const ctl_choice *c;
    int matched = 0, unoffered_state = CTL_CS_UNGATED;
    const char *unoffered = NULL, *unoffered_rd = "OpenGL driver";
    SendMessageA(s->hctl, CB_RESETCONTENT, 0, 0);
    s->nitems = 0;
    for (c = r->choices; c && c->label; c++) {
        /* 2.3.0: a value newer than its row is listed only where an installed image
         * of its reader declares it (fail-closed); 2.4.1: an AA quality value only
         * while experimental anti-aliasing is allowed */
        int cs = choice_state(r, c);
        if (!ctl_choice_listed(r, c, cs, g_allow_exp)) {
            if (s->pend_present && c->value && streq(c->value, s->pend)) {
                unoffered = c->label;
                unoffered_state = cs;
                unoffered_rd = reader_what(ctl_cap_reader(c->cap));
            }
            continue;
        }
        combo_add(s, c->label, c->value);
        if (s->pend_present ? (c->value && streq(c->value, s->pend)) : !c->value)
            matched = 1;
    }
    if (s->pend_present && !matched) {
        char lab2[256];
        /* 2.4.0 (audit finding): "not implemented" only where every image read lists
         * its values and none lists this one (NONE); an image with no list at all -
         * ICD 0.1.92 implements force and declares nothing - or none read at all is
         * "cannot be told" (UNKNOWN). 2.4.1: an offered AA quality value while
         * experimental AA is not allowed is kept as it is - choosing the default
         * still removes it */
        if (unoffered && ctl_choice_offered(unoffered_state))
            _snprintf(lab2, sizeof lab2, "Current: %s - kept; tick \"Allow EXPERIMENTAL "
                      "anti-aliasing modes\" to change it", unoffered);
        else if (unoffered && unoffered_state == CTL_CS_NONE)
            _snprintf(lab2, sizeof lab2, "Current: \"%s\" - not implemented by the "
                      "installed %s: it behaves as the default", s->pend, unoffered_rd);
        else if (unoffered)
            _snprintf(lab2, sizeof lab2, "Current: \"%s\" - not offered: the installed %s "
                      "declares no values (an older build) or could not be read", s->pend,
                      unoffered_rd);
        else
            _snprintf(lab2, sizeof lab2, "Current: \"%s\" (set outside this panel)", s->pend);
        lab2[sizeof lab2 - 1] = 0;
        combo_add(s, lab2, s->pend);
    }
    combo_select_pending(s);
}

/* 2.4.1: the anti-aliasing quality rows follow the experimental-AA checkbox - their
 * values are listed while it is ticked; unticking takes back a pending NEW value
 * (the stored one stays, shown as kept, and choosing the default still removes it) */
static void aa_quality_refresh(int revert)
{
    int i;
    for (i = 0; i < NR; i++) {
        ROWSTATE *q = &R[i];
        if (!(q->row->flags & CTL_F_AA_QUALITY))
            continue;
        if (revert && ctl_aa_quality_needs_consent(q->row, q->present, q->cur,
                                                   q->pend_present ? q->pend : NULL))
            set_pend(q, q->present ? q->cur : NULL);
        if (q->hctl)
            choice_fill_combo(q);
    }
}

/* 2.4.1: is an anti-aliasing quality value stored (the Disarm button removes them) */
static int aa_quality_stored(void)
{
    int i;
    for (i = 0; i < NR; i++)
        if ((R[i].row->flags & CTL_F_AA_QUALITY) && R[i].present)
            return 1;
    return 0;
}

static void build_row(HWND page, ROWSTATE *s, int idx, int *y, int w)
{
    const ctl_row *r = s->row;
    int id = IDC_ROW_BASE + idx * 4;
    int cx = 212, cw = w - cx - 118, lh = 22, two = 0;
    HWND lab = NULL;
    s->hctl = s->hval = s->hwhen = NULL;
    if (r->kind == CTL_K_CHECK) {
        s->hctl = mk(page, "BUTTON", r->label, BS_AUTOCHECKBOX | WS_TABSTOP, 14, *y + 2,
                     cx + cw - 14, 18, id, NULL);
        SendMessageA(s->hctl, BM_SETCHECK,
                     ctl_value_matches(r->choices[ctl_check_index(r->choices)].value,
                                       s->pend_present, s->pend) ? BST_CHECKED : BST_UNCHECKED, 0);
    } else {
        /* 2.4.0: a label wider than its column wraps onto a second line, and the row
         * grows to show it - 2.3.0's "Constant polygon offset in hardware" and
         * "Indexed geometry without the per-index path" were cut after one line
         * (seen under Wine, evidence/20261216_wine) */
        HDC dc = GetDC(page);
        if (dc) {
            SIZE sz;
            HGDIOBJ of = SelectObject(dc, g_font);
            if (GetTextExtentPoint32A(dc, r->label, (int)strlen(r->label), &sz) &&
                sz.cx > cx - 18)
                two = 1;
            SelectObject(dc, of);
            ReleaseDC(page, dc);
        }
        lab = mk(page, "STATIC", r->label, SS_LEFT | SS_NOPREFIX, 14, *y + (two ? 0 : 4), cx - 18,
                 two ? 30 : 16, 0, NULL);
        switch (r->kind) {
        case CTL_K_FLOAT:
        case CTL_K_V_GAMMA: {
            int pos;
            float v = r->fdef;
            if (s->pend_present)
                ctl_parse_float(s->pend, &v);
            pos = (int)(v * 100.0f + 0.5f);
            s->hctl = mk(page, TRACKBAR_CLASSA, "", TBS_HORZ | TBS_NOTICKS | WS_TABSTOP, cx - 4,
                         *y, cw - 96, 24, id, NULL);
            SendMessageA(s->hctl, TBM_SETRANGE, FALSE,
                         MAKELPARAM((int)(r->fmin * 100 + 0.5f), (int)(r->fmax * 100 + 0.5f)));
            SendMessageA(s->hctl, TBM_SETPAGESIZE, 0, 10);
            SendMessageA(s->hctl, TBM_SETPOS, TRUE, pos);
            s->hval = mk(page, "STATIC", "", SS_LEFT | SS_NOPREFIX, cx + cw - 96, *y + 4, 96, 16,
                         id + 1, NULL);
            float_label(s, pos);
            lh = 26;
            break;
        }
        case CTL_K_V_INT:
            s->hctl = CreateWindowExA(WS_EX_CLIENTEDGE, "EDIT", s->pend_present ? s->pend : "0",
                                      WS_CHILD | WS_VISIBLE | WS_TABSTOP | ES_AUTOHSCROLL, cx,
                                      *y, 90, 21, page, (HMENU)(INT_PTR)id, g_hi, NULL);
            SendMessageA(s->hctl, WM_SETFONT, (WPARAM)g_font, 0);
            break;
        default: {
            int i;
            s->hctl = mk(page, "COMBOBOX", "", CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP, cx, *y,
                         cw, 300, id, NULL);
            /* the open list may be wider than the box: every label readable in full */
            SendMessageA(s->hctl, CB_SETDROPPEDWIDTH, 470, 0);
            s->nitems = 0;
            if (r->kind == CTL_K_AA) {
                aa_fill_combo(s);
            } else if (r->kind == CTL_K_GLIDE_REFRESH) {
                ctl_rate_span sp[32];
                int n = ctl_glide_rates(G.modes, G.nmodes, sp, 32), found = 0;
                char lab2[160], v[16];
                combo_add(s, "Auto - OpenGL the highest listed, Glide the game's", NULL);
                if (mon_unfiltered())
                    n = 0;      /* the driver's list is NOT filtered by the monitor: no fixed rate */
                for (i = 0; i < n; i++) {
                    _snprintf(lab2, sizeof lab2, "%u Hz  (listed from %ux%u to %ux%u)", sp[i].hz,
                              sp[i].minw, sp[i].minh, sp[i].maxw, sp[i].maxh);
                    lab2[sizeof lab2 - 1] = 0;
                    _snprintf(v, sizeof v, "%u", sp[i].hz);
                    combo_add(s, lab2, v);
                    if (s->pend_present && strcmp(s->pend, v) == 0)
                        found = 1;
                }
                if (s->pend_present && !found) {
                    _snprintf(lab2, sizeof lab2, "Current: %s Hz - NOT a rate the driver lists "
                              "for this monitor", s->pend);
                    lab2[sizeof lab2 - 1] = 0;
                    combo_add(s, lab2, s->pend);
                }
            } else if (r->kind == CTL_K_DESK_REFRESH) {
                unsigned hz[64];
                int n = 0, found = 0;
                char lab2[80], v[16];
                if (G.have_cur && !mon_unfiltered())
                    n = ctl_desk_rates(G.modes, G.nmodes, G.cur.dmPelsWidth, G.cur.dmPelsHeight,
                                       G.cur.dmBitsPerPel, hz, 64);
                for (i = 0; i < n; i++) {
                    _snprintf(v, sizeof v, "%u", hz[i]);
                    _snprintf(lab2, sizeof lab2, "%u Hz%s", hz[i],
                              streq(v, s->cur) ? "  (now)" : "");
                    lab2[sizeof lab2 - 1] = 0;
                    combo_add(s, lab2, v);
                    if (streq(v, s->pend))
                        found = 1;
                }
                if (!found && s->pend_present) {
                    _snprintf(lab2, sizeof lab2, "%s Hz (now - not in the driver's list)",
                              s->pend);
                    lab2[sizeof lab2 - 1] = 0;
                    combo_add(s, lab2, s->pend);
                }
            } else {
                choice_fill_combo(s);
            }
            combo_select_pending(s);
            break;
        }
        }
    }
    if (s->disabled && s->hctl)
        EnableWindow(s->hctl, FALSE);
    s->hwhen = mk_col(page, when_text(r->when), w - 112, *y + 4, 100, 16,
                      r->when == CTL_WHEN_NOW ? COL_BLUE : COL_GRAY, g_small);
    tip_add(page, s->hctl, r->help);
    if (lab)
        tip_add(page, lab, r->help);
    tip_add(page, s->hwhen,
            r->when == CTL_WHEN_EXPLORER
                ? "* Stored in your user environment: games started from the desktop or the "
                  "Start menu after Apply see it. A program started by something that was "
                  "already running (the retro agent, a command prompt opened earlier) keeps "
                  "that program's old environment."
            : r->when == CTL_WHEN_LAUNCH
                ? "Read when a Glide or OpenGL program starts or opens the board: the next game "
                  "you start uses it. No reboot."
            : r->when == CTL_WHEN_NOW
                ? "The panel applies it when you press Apply (one paced display re-set) and "
                  "checks that the driver took it."
                : "The vintage driver reads it at boot, at a mode set or when a game starts.");
    if (two && lh < 28)
        lh = 28;                    /* a two-line label */
    *y += lh + 4;
    if (s->note[0]) {
        int lines = text_lines(s->note, w - 40);
        mk_col(page, s->note, 30, *y - 2, w - 44, lines * 13 + 2,
               s->note_level >= 2 ? COL_RED : s->note_level == 1 ? COL_ORANGE : COL_GRAY,
               g_small);
        *y += lines * 13 + 4;
    }
    *y += 2;
}

/* ---- the pages ------------------------------------------------------------------------ */
static INT_PTR CALLBACK PageProc(HWND, UINT, WPARAM, LPARAM);

static void list_aa_modes(HWND lv)
{
    LVCOLUMNA col;
    LVITEMA it;
    long cfg;
    int row = 0;
    ctl_aa_info a;
    memset(&col, 0, sizeof col);
    col.mask = LVCF_TEXT | LVCF_WIDTH;
    col.pszText = "Value";
    col.cx = 44;
    SendMessageA(lv, LVM_INSERTCOLUMNA, 0, (LPARAM)&col);
    col.pszText = "Mode";
    col.cx = 190;
    SendMessageA(lv, LVM_INSERTCOLUMNA, 1, (LPARAM)&col);
    col.pszText = "On this board";
    col.cx = 560;
    SendMessageA(lv, LVM_INSERTCOLUMNA, 2, (LPARAM)&col);
    for (cfg = 0; cfg <= 8; cfg++) {
        char v[8];
        ctl_aa_describe(cfg, G.nchips, &a);
        _snprintf(v, sizeof v, "%ld", cfg);
        memset(&it, 0, sizeof it);
        it.mask = LVIF_TEXT | LVIF_PARAM;
        it.iItem = row;
        it.pszText = v;
        it.lParam = a.status;
        SendMessageA(lv, LVM_INSERTITEMA, 0, (LPARAM)&it);
        it.mask = LVIF_TEXT;
        it.iSubItem = 1;
        it.pszText = (LPSTR)a.label;
        SendMessageA(lv, LVM_SETITEMTEXTA, row, (LPARAM)&it);
        it.iSubItem = 2;
        it.pszText = (LPSTR)(a.status == CTL_AA_VALIDATED ? a.evidence : a.evidence);
        SendMessageA(lv, LVM_SETITEMTEXTA, row, (LPARAM)&it);
        row++;
    }
}

static void aa_live_text(char *b, size_t n)
{
    b[0] = 0;
    if (!G.have_info) {
        scpy(b, "Live state: the driver does not answer (not our kernel driver).", n);
        return;
    }
    scat(b, n, "Right now: ");
    if (G.info.sli_chips)
        scat(b, n, "%u chips in SLI/AA", G.info.sli_chips);
    else
        scat(b, n, "no SLI session (the desktop runs on one chip)");
    if (G.have_dd && G.dd[1])
        scat(b, n, " - a Glide program (pid %lu) holds the display", G.dd[1]);
    scat(b, n, ".   Kernel AA switch (Diag\\SliAA): %s",
         G.sliaa_present && G.sliaa ? "ARMED - AA requests are programmed"
                                    : "off - AA requests are refused (safe)");
}

static void twod_state_text(char *b, size_t n)
{
    b[0] = 0;
    if (!G.have_2d) {
        scpy(b, "This display driver does not report its 2D state (it is older than the "
             "engine-text switch): the switches can be stored, but the panel cannot confirm "
             "they took effect.", n);
        return;
    }
    scat(b, n, "The driver reports, for this display mode: 2D engine %s; text %s",
         (G.st2d.flags & VCR_2DS_F_ENGINE) ? "on" : "OFF (software drawing)",
         (G.st2d.flags & VCR_2DS_F_TEXT) ? "ON" : "off");
    if (G.size_2d >= (int)sizeof(vcr_2d_stats))
        scat(b, n, ", patterns %s, lines %s", (G.st2d.flags & VCR_2DS_F_PAT) ? "ON" : "off",
             (G.st2d.flags & VCR_2DS_F_LINE) ? "ON" : "off");
    scat(b, n, ".");
}

static int write_value(HKEY root, const char *path, const char *name, const char *val, int dword,
                       char *why, size_t whyn);

/* 2.4.1: "Disarm AA now" also removes every anti-aliasing quality value from the
 * Glide keys Glide reads (HKLM - where the panel writes - and HKCU), each read back
 * absent: left there it would act again with the next AA mode (2.4.0 left them).
 * Environment copies are not the panel's to delete here (Glide reads them first):
 * they are named in `left`. Returns how many were removed. */
static int aa_quality_disarm(char *gone, size_t gn, char *left, size_t ln, char *bad,
                             size_t bn)
{
    static const struct { HKEY root; const char *tag; } where[] = {
        { HKEY_LOCAL_MACHINE, "HKLM" }, { HKEY_CURRENT_USER, "HKCU" } };
    const ctl_row *r;
    char why[160], v[64];
    unsigned k;
    int n = 0;
    for (r = ctl_rows; r->name; r++) {
        if (!(r->flags & CTL_F_AA_QUALITY) || !(r->lanes & G.lane))
            continue;
        for (k = 0; k < sizeof where / sizeof where[0]; k++) {
            LONG e = reg_get_sz(where[k].root, G.glide_key, r->name, v, sizeof v);
            if (e != ERROR_SUCCESS && e != REG_WRONG_TYPE)
                continue;                       /* not stored there */
            if (write_value(where[k].root, G.glide_key, r->name, NULL, 0, why, sizeof why)) {
                ctl_log("%s\\%s\\%s=%s deleted (Disarm AA now) - read back absent", where[k].tag,
                        G.glide_key, r->name, v);
                scat(gone, gn, "%s%s=%s (%s)", n ? ", " : "", r->name, v, where[k].tag);
                n++;
            } else {
                ctl_log("Disarm AA: %s\\%s NOT deleted: %s", where[k].tag, r->name, why);
                scat(bad, bn, "%s %s: %s. ", where[k].tag, r->name, why);
            }
        }
        if (reg_get_sz(HKEY_CURRENT_USER, CTL_KEY_USER_ENV, r->name, v, sizeof v) ==
                ERROR_SUCCESS ||
            reg_get_sz(HKEY_LOCAL_MACHINE, CTL_KEY_SYSTEM_ENV, r->name, v, sizeof v) ==
                ERROR_SUCCESS)
            scat(left, ln, "%s%s=%s", left[0] ? ", " : "", r->name, v);
    }
    return n;
}

/* ---- the graphics clock: what the Clock tab shows (vcr-kmd VCR_ESC_CLOCK) ------------- */
static HWND g_clk_now, g_clk_chips, g_clk_bar, g_clk_val, g_clk_tier, g_clk_set, g_clk_msg,
            g_clk_persist;
static unsigned g_clk_pend_khz;             /* what the slider / a preset chose */
static int g_clk_pend_stock;                /* ... the VBIOS's own word: a RESTORE */
static char g_clk_msgtext[400];             /* the last result, kept across page rebuilds */
static int g_clk_msgcol = COL_NONE;

static void mhz_text(unsigned khz, char *b, size_t n)
{
    unsigned tenths = (khz + 50) / 100;
    _snprintf(b, n, "%u.%u MHz", tenths / 10, tenths % 10);
    b[n - 1] = 0;
}

/* the clock the card really gets for a target: the PLL's nearest word
 * (include/vcr_clock.h, the rule the driver itself applies) */
static unsigned clk_actual(unsigned khz)
{
    vcr_u32 got = 0;
    return vcr_clock_pll(khz, &got) ? got : 0;
}

static int clk_tier_col(int t)
{
    return t == CTL_CLK_STOCK ? COL_GREEN : t == CTL_CLK_UNDER ? COL_BLUE
         : t == CTL_CLK_MILD ? COL_ORANGE : COL_RED;
}

static void clk_tier_text(unsigned khz, char *b, size_t n)
{
    long boot = G.clk.boot_khz ? (long)G.clk.boot_khz : (long)CTL_CLK_NOMINAL_KHZ;
    long pct = ((long)khz - boot) * 100;
    pct = (pct >= 0 ? pct + boot / 2 : pct - boot / 2) / boot;
    switch (ctl_clock_tier(khz, G.clk.boot_khz)) {
    case CTL_CLK_STOCK:
        _snprintf(b, n, "Stock - the clock this card's own BIOS sets at every power-on");
        break;
    case CTL_CLK_UNDER:
        _snprintf(b, n, "Below stock (%ld %%) - cooler and a little slower; always safe", pct);
        break;
    case CTL_CLK_MILD:
        _snprintf(b, n, "Mild overclock (+%ld %%) - usually fine; sparkles or a lock-up mean too "
                  "fast", pct);
        break;
    default:
        _snprintf(b, n, "Strong overclock (+%ld %%) - the memory runs well past its rating; "
                  "expect sparkles or a lock-up", pct);
        break;
    }
    b[n - 1] = 0;
}

static const char *clk_result_text(ULONG r)
{
    switch (r) {
    case VCR_CLOCK_R_OK:          return "done";
    case VCR_CLOCK_R_RANGE:       return "the driver refused a clock outside its range - nothing written";
    case VCR_CLOCK_R_BUSY:        return "the card never went idle - stopped at the last good step";
    case VCR_CLOCK_R_NOT_VOODOO:  return "the driver runs no Voodoo here";
    case VCR_CLOCK_R_READBACK:    return "the card read back another value - stopped there";
    case VCR_CLOCK_R_CHIPS:       return "the driver could not read the card's own clock at boot";
    case VCR_CLOCK_R_DISABLED:    return "the driver's clock switch is off (Diag\\CoreClock = 0)";
    case VCR_CLOCK_R_BAD_REQUEST: return "the driver did not understand the request";
    case VCR_CLOCK_R_EXCLUSIVE:   return "a 3D game holds the card - close it, then set the clock";
    }
    return "an unknown answer from the driver";
}

static int get_col(HWND h)
{
    int i;
    for (i = 0; i < g_ncs; i++)
        if (g_cs[i].h == h)
            return g_cs[i].color;
    return COL_NONE;
}

/* Text and colour only when one of them changed (the live timer calls this
 * every 2 s), and erase behind it: these statics draw transparently on a
 * themed page, so a new text would land on the old one. */
static void set_text_if(HWND c, const char *t, int color)
{
    char old[512];
    RECT rc;
    int same_text;
    if (!c)
        return;
    GetWindowTextA(c, old, sizeof old);
    same_text = strcmp(old, t) == 0;
    if (same_text && get_col(c) == color)
        return;
    set_col(c, color);
    if (!same_text)
        SetWindowTextA(c, t);
    GetWindowRect(c, &rc);
    MapWindowPoints(NULL, GetParent(c), (POINT *)&rc, 2);
    InvalidateRect(GetParent(c), &rc, TRUE);
}

static void clk_msg(int color, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    _vsnprintf(g_clk_msgtext, sizeof g_clk_msgtext, fmt, ap);
    va_end(ap);
    g_clk_msgtext[sizeof g_clk_msgtext - 1] = 0;
    g_clk_msgcol = color;
    ctl_log("clock: %s", g_clk_msgtext);
    set_text_if(g_clk_msg, g_clk_msgtext, color);
}

static void clk_update_ui(void)
{
    char b[400], m1[24], m2[24];
    unsigned c, n, act, same_boot = 1, same_master = 1;
    vcr_u32 want = 0;
    int stock_now, same, ex;
    if (!g_clk_now || !G.have_clock)
        return;
    n = G.clk.nchips < VCR_MAX_CHIPS ? G.clk.nchips : VCR_MAX_CHIPS;
    mhz_text(G.clk.cur_khz, m1, sizeof m1);
    mhz_text(G.clk.boot_khz, m2, sizeof m2);
    stock_now = G.clk.cur_pll[0] == G.clk.boot_pll[0];
    if (stock_now)
        _snprintf(b, sizeof b, "%s  -  stock", m1);
    else
        _snprintf(b, sizeof b, "%s  -  stock is %s", m1, m2);
    b[sizeof b - 1] = 0;
    set_text_if(g_clk_now, b, clk_tier_col(ctl_clock_tier(G.clk.cur_khz, G.clk.boot_khz)));

    for (c = 1; c < n; c++) {
        if (G.clk.cur_pll[c] != G.clk.boot_pll[c])
            same_boot = 0;
        if (G.clk.cur_pll[c] != G.clk.cur_pll[0])
            same_master = 0;
    }
    if (n <= 1)
        _snprintf(b, sizeof b, "One chip: it runs at this clock.");
    else if (same_master)
        _snprintf(b, sizeof b, "Chip 0 sets the clock; chips 1-%u run at it too (given to them "
                  "when the last game started on all %u chips).", n - 1, n);
    else if (same_boot)
        _snprintf(b, sizeof b, "Chip 0 changes at once. Chips 1-%u idle until a game starts on all "
                  "%u chips - every game start gives them chip 0's clock.", n - 1, n);
    else {
        char m3[24];
        mhz_text(vcr_clock_pll_khz(G.clk.cur_pll[1]), m3, sizeof m3);
        _snprintf(b, sizeof b, "Chip 0 changes at once. Chips 1-%u are still at %s from the last "
                  "game - the next game start gives them chip 0's clock.", n - 1, m3);
    }
    b[sizeof b - 1] = 0;
    set_text_if(g_clk_chips, b, COL_GRAY);

    if (!g_clk_pend_khz) {
        g_clk_pend_stock = stock_now;
        g_clk_pend_khz = stock_now ? G.clk.boot_khz : G.clk.cur_khz;
    }
    act = g_clk_pend_stock ? G.clk.boot_khz : clk_actual(g_clk_pend_khz);
    if (!g_clk_pend_stock)
        want = vcr_clock_pll(g_clk_pend_khz, NULL);
    if (g_clk_pend_stock)
        _snprintf(b, sizeof b, "Stock (%s)", m2);
    else if (g_clk_pend_khz % 1000) {                  /* the card's own clock, not a choice */
        mhz_text(g_clk_pend_khz, m1, sizeof m1);
        _snprintf(b, sizeof b, "%s", m1);
    } else if (act && (act + 50 < g_clk_pend_khz || act > g_clk_pend_khz + 50)) {
        mhz_text(act, m1, sizeof m1);
        _snprintf(b, sizeof b, "%u MHz (gives %s)", g_clk_pend_khz / 1000, m1);
    } else
        _snprintf(b, sizeof b, "%u MHz", g_clk_pend_khz / 1000);
    b[sizeof b - 1] = 0;
    set_text_if(g_clk_val, b, COL_NONE);
    clk_tier_text(act, b, sizeof b);
    set_text_if(g_clk_tier, b, clk_tier_col(ctl_clock_tier(act, G.clk.boot_khz)));

    ex = G.clk.exclusive_pid != 0;
    same = g_clk_pend_stock ? stock_now : (want && want == G.clk.cur_pll[0]);
    if (ex)
        _snprintf(b, sizeof b, "A 3D game holds the card");
    else if (same)
        _snprintf(b, sizeof b, "This is the clock now");
    else if (g_clk_pend_stock)
        _snprintf(b, sizeof b, "Set stock now");
    else
        _snprintf(b, sizeof b, "Set %u MHz now", g_clk_pend_khz / 1000);
    b[sizeof b - 1] = 0;
    {
        char cur[96];
        GetWindowTextA(g_clk_set, cur, sizeof cur);
        if (strcmp(cur, b) != 0)
            SetWindowTextA(g_clk_set, b);
    }
    EnableWindow(g_clk_set, !g_busy && !ex && !same);
    EnableWindow(g_clk_bar, !g_busy);
    if (ex && !g_busy)
        set_text_if(g_clk_msg, "A 3D game holds the card: the clock cannot change under it. "
                    "Close the game, then set the clock.", COL_ORANGE);
    else
        set_text_if(g_clk_msg, g_clk_msgtext, g_clk_msgcol);
}

/* ---- "use this clock again after Windows restarts" (ctl_clock_startup) ------------- */
static int shutdown_stamp(BYTE out[8])
{
    return reg_get_bin(HKEY_LOCAL_MACHINE, CTL_KEY_WINDOWS, "ShutdownTime", out, 8) == 8 ? 8 : 0;
}

/* on = a saved clock AND the logon Run value that re-applies it */
static int clk_persist_on(DWORD *khz)
{
    char run[MAX_PATH + 40];
    *khz = 0;
    if (reg_get_dword(HKEY_LOCAL_MACHINE, CTL_KEY_PANEL, "StartupClock", khz) != ERROR_SUCCESS ||
        !*khz)
        return 0;
    return reg_get_sz(HKEY_LOCAL_MACHINE, CTL_KEY_RUN, CTL_RUN_CLOCK, run, sizeof run) ==
           ERROR_SUCCESS;
}

/* Save `khz` to re-apply at logon, stamped with Windows' CURRENT shutdown
 * record: THIS session has to end in a clean shutdown before it is used.
 * Every value read back. */
static int clk_persist_write(unsigned khz, char *why, size_t n)
{
    BYTE st[8], back[8];
    char exe[MAX_PATH], line[MAX_PATH + 40], got[MAX_PATH + 40], v[16];
    if (!shutdown_stamp(st)) {
        scpy(why, "Windows keeps no ShutdownTime record here, so a clean shutdown cannot be "
             "told from a crash - nothing saved", n);
        return 0;
    }
    if (reg_set_bin(HKEY_LOCAL_MACHINE, CTL_KEY_PANEL, "StartupSeen", st, 8) != ERROR_SUCCESS ||
        reg_get_bin(HKEY_LOCAL_MACHINE, CTL_KEY_PANEL, "StartupSeen", back, 8) != 8 ||
        memcmp(st, back, 8) != 0) {
        scpy(why, "could not record Windows' shutdown stamp - nothing saved", n);
        return 0;
    }
    _snprintf(v, sizeof v, "%u", khz);
    v[sizeof v - 1] = 0;
    if (!write_value(HKEY_LOCAL_MACHINE, CTL_KEY_PANEL, "StartupClock", v, 1, why, n))
        return 0;
    GetModuleFileNameA(NULL, exe, sizeof exe);
    _snprintf(line, sizeof line, "\"%s\" /startup", exe);
    line[sizeof line - 1] = 0;
    if (reg_set_sz(HKEY_LOCAL_MACHINE, CTL_KEY_RUN, CTL_RUN_CLOCK, line) != ERROR_SUCCESS ||
        reg_get_sz(HKEY_LOCAL_MACHINE, CTL_KEY_RUN, CTL_RUN_CLOCK, got, sizeof got) !=
            ERROR_SUCCESS || strcmp(got, line) != 0) {
        scpy(why, "could not write the logon entry that re-applies it", n);
        return 0;
    }
    ctl_log("clock: %u kHz saved for the next Windows start (after a clean shutdown); Run %s",
            khz, line);
    return 1;
}

/* off: the Run value first - from then on nothing re-applies anything */
static int clk_persist_clear(char *why, size_t n)
{
    int ok = write_value(HKEY_LOCAL_MACHINE, CTL_KEY_RUN, CTL_RUN_CLOCK, NULL, 0, why, n);
    ok = write_value(HKEY_LOCAL_MACHINE, CTL_KEY_PANEL, "StartupClock", NULL, 1, why, n) && ok;
    reg_del_value(HKEY_LOCAL_MACHINE, CTL_KEY_PANEL, "StartupSeen");
    return ok;
}

static void clk_note_last(const char *fmt, ...)
{
    char b[300], t[360];
    SYSTEMTIME st;
    va_list ap;
    va_start(ap, fmt);
    _vsnprintf(b, sizeof b, fmt, ap);
    va_end(ap);
    b[sizeof b - 1] = 0;
    GetLocalTime(&st);
    _snprintf(t, sizeof t, "%04u-%02u-%02u %02u:%02u  %s", st.wYear, st.wMonth, st.wDay,
              st.wHour, st.wMinute, b);
    t[sizeof t - 1] = 0;
    reg_set_sz(HKEY_LOCAL_MACHINE, CTL_KEY_PANEL, "StartupClockLast", t);
    ctl_log("startup clock: %s", b);
}

/* 2.4.0: the rows of `tab` from R[from] on, under their group headings - the AA tab
 * builds the rows after the chip mode below the chip mode's own AA controls */
static int aa_rows_after(HWND page, int tab, int from, int y, int w)
{
    const char *grp = NULL;
    int i;
    for (i = from; i < NR; i++) {
        if (R[i].row->tab != tab)
            continue;
        if (!grp || strcmp(grp, R[i].row->group)) {
            section(page, R[i].row->group, &y, w);
            grp = R[i].row->group;
        }
        build_row(page, &R[i], i, &y, w);
    }
    return y;
}

static int page_build(int tab, HWND page, int w, int h)
{
    int y = 10, i;
    char b[1200];
    switch (tab) {
    case CTL_TAB_OVERVIEW: {
        section(page, "Driver stack", &y, w);
        if (G.lane == CTL_LANE_VCR) {
            _snprintf(b, sizeof b, "Kernel driver:  vcr-kmd - vcrmp.sys + vcrdd.dll (our own), "
                      "version %u.%u build %u, %s", G.info.version >> 16,
                      G.info.version & 0xffff, G.info.build,
                      G.info.boot_good ? "boot confirmed stable" : "boot not yet confirmed");
        } else if (G.lane == CTL_LANE_VINTAGE) {
            _snprintf(b, sizeof b, "Display driver:  the vintage 3dfxvs driver (%s)%s",
                      G.adapter[0] ? G.adapter : "3dfx", G.forced ? " - lane forced" : "");
        } else {
            _snprintf(b, sizeof b, "No 3dfx display driver is active on this PC (display: %s). "
                      "Nothing here can change it.", G.adapter[0] ? G.adapter : "unknown");
        }
        b[sizeof b - 1] = 0;
        mk(page, "STATIC", b, SS_LEFT | SS_NOPREFIX, 20, y, w - 40, 16, 0, NULL);
        y += 20;
        if (!G.glide_present)
            _snprintf(b, sizeof b, "Glide:  no glide3x.dll in the system folder - each game "
                      "brings its own (the Anti-aliasing tab checks the game folders)");
        else
            _snprintf(b, sizeof b, "Glide:  %s - %s", G.glide_dll,
                      G.glide_guard ? "our h5 fork, with the SLI/AA guard"
                                    : "WITHOUT the SLI/AA guard (not our fork, or an old build)");
        b[sizeof b - 1] = 0;
        mk_col(page, b, 20, y, w - 40, 16,
               G.glide_present && !G.glide_guard && G.lane == CTL_LANE_VCR ? COL_ORANGE : COL_NONE,
               NULL);
        y += 20;
        _snprintf(b, sizeof b, "OpenGL:  %s%s%s", G.icd_present ? G.icd_dll : "no system ICD "
                  "registered for this driver", G.icd_ver[0] ? " - " : "",
                  G.icd_ver[0] ? G.icd_ver : "");
        b[sizeof b - 1] = 0;
        mk(page, "STATIC", b, SS_LEFT | SS_NOPREFIX, 20, y, w - 40, 16, 0, NULL);
        y += 20;
        if (G.lane == CTL_LANE_VCR) {
            G.info.mon_name[15] = 0;
            G.info.mon_pnp[3] = 0;
            _snprintf(b, sizeof b, "Monitor:  %s  (%s%04x) - H %u-%u kHz, V %u-%u Hz, %u MHz - %s",
                      G.info.mon_name[0] ? G.info.mon_name : "unknown", G.info.mon_pnp,
                      G.info.mon_product, G.info.mon_hmin_khz, G.info.mon_hmax_khz,
                      G.info.mon_vmin_hz, G.info.mon_vmax_hz, G.info.mon_max_pixclk_khz / 1000,
                      G.info.mon_src == 1 ? "limits read from the monitor (EDID)"
                      : G.info.mon_src == 2 ? "this monitor's saved limits"
                      : G.info.mon_src == 3 ? "no EDID: the safe envelope"
                      : G.info.mon_src == 4 ? "no EDID: the conservative default"
                                            : "the mode list is NOT filtered by the monitor");
            b[sizeof b - 1] = 0;
            mk_col(page, b, 20, y, w - 40, 16, G.info.mon_src == 0 ? COL_RED : COL_NONE, NULL);
            y += 20;
            _snprintf(b, sizeof b, "Glide settings key:  HKLM\\%s%s", G.glide_key,
                      G.has_3dfxvs_dev0 ? "   (3dfxvs\\Device0 exists, so Glide reads here)" : "");
            b[sizeof b - 1] = 0;
            mk_col(page, b, 20, y, w - 40, 16, COL_GRAY, g_small);
            y += 24;
        }
        section(page, "Presets", &y, w);
        mk(page, "BUTTON", "Maximum quality\nvsync, dithering, full textures", BS_PUSHBUTTON |
           BS_MULTILINE | WS_TABSTOP, 20, y, 190, 42, IDC_P_QUALITY, NULL);
        mk(page, "BUTTON", "Maximum speed\nno vsync, deeper frame queue", BS_PUSHBUTTON |
           BS_MULTILINE | WS_TABSTOP, 222, y, 190, 42, IDC_P_SPEED, NULL);
        mk(page, "BUTTON", "Driver defaults\nremove every override", BS_PUSHBUTTON | BS_MULTILINE |
           WS_TABSTOP, 424, y, 190, 42, IDC_P_DEFAULTS, NULL);
        if (G.lane != CTL_LANE_VCR) {
            EnableWindow(GetDlgItem(page, IDC_P_QUALITY), FALSE);
            EnableWindow(GetDlgItem(page, IDC_P_SPEED), FALSE);
            EnableWindow(GetDlgItem(page, IDC_P_DEFAULTS), FALSE);
        }
        y += 48;
        mk_col(page, "A preset only fills in the tabs - nothing changes until you press Apply or "
               "OK. No preset turns anti-aliasing on: it is experimental on this board.", 20, y,
               w - 40, 28, COL_GRAY, g_small);
        y += 34;
        section(page, "Attention", &y, w);
        b[0] = 0;
        if (G.lane == CTL_LANE_VCR && G.sliaa_present && G.sliaa)
            scat(b, sizeof b, "- EXPERIMENTAL ANTI-ALIASING IS ARMED (Diag\\SliAA = 1): the next "
                 "game that asks for AA gets it. Disarm it on the Anti-aliasing tab when you are "
                 "done.\r\n");
        if (G.lane == CTL_LANE_VCR && G.have_dd && G.dd[1])
            scat(b, sizeof b, "- A Glide program (pid %lu) holds the display: display changes wait "
                 "until it exits.\r\n", G.dd[1]);
        {
            ROWSTATE *aa = rs_by_id(CTL_ID_AA);
            if (G.lane == CTL_LANE_VCR && aa && aa->present && ctl_aa_is_aa(atol(aa->cur)) &&
                !(G.sliaa_present && G.sliaa))
                scat(b, sizeof b, "- The chip mode is an anti-aliasing mode (value %s) but the "
                     "kernel's AA switch is off: Glide and OpenGL games will fail to open until "
                     "you choose SLI or single chip on the Anti-aliasing tab.\r\n", aa->cur);
        }
        if (NOV)
            scat(b, sizeof b, "- %d setting(s) are overridden from somewhere else - see "
                 "Advanced.\r\n", NOV);
        for (i = 0; i < NR; i++)
            if (R[i].note_level >= 2) {
                scat(b, sizeof b, "- %s: overridden (see its tab).\r\n", R[i].row->label);
            }
        if (G.lane == CTL_LANE_VCR && G.glide_present && !G.glide_guard)
            scat(b, sizeof b, "- The system Glide lacks the SLI/AA guard: keep anti-aliasing "
                 "off.\r\n");
        if (!b[0])
            scpy(b, "Nothing needs attention.", sizeof b);
        {
            int lines = text_lines(b, w - 40) + 1;
            mk_col(page, b, 20, y, w - 40, lines * 14, b[0] == 'N' ? COL_GREEN : COL_ORANGE, NULL);
            y += lines * 14 + 4;
        }
        break;
    }
    case CTL_TAB_AA: {
        ROWSTATE *aa = NULL;
        int aa_rest = 0;
        if (G.lane == CTL_LANE_VCR) {
            aa_live_text(b, sizeof b);
            g_aa_live = mk_col(page, b, 14, y, w - 28, 30,
                               G.sliaa_present && G.sliaa ? COL_RED : COL_GRAY, g_small);
            y += 34;
        }
        /* 2.4.0: the rows up to the chip mode, then its AA controls (the experimental
         * switch, the mode list, Disarm), then the rows after it - the AA quality
         * rows - so the mode list stays under the row it belongs to */
        {
            const char *grp = NULL;
            for (i = 0; i < NR && !aa; i++) {
                if (R[i].row->tab != tab)
                    continue;
                if (!grp || strcmp(grp, R[i].row->group)) {
                    section(page, R[i].row->group, &y, w);
                    grp = R[i].row->group;
                }
                if (R[i].row->id == CTL_ID_AA)
                    aa = &R[i];
                build_row(page, &R[i], i, &y, w);
            }
            aa_rest = i;
        }
        if (G.lane != CTL_LANE_VCR) {
            y = aa_rows_after(page, tab, aa_rest, y, w);
            break;
        }
        mk(page, "BUTTON", "Allow EXPERIMENTAL anti-aliasing modes (can freeze this PC)",
           BS_AUTOCHECKBOX | WS_TABSTOP, 14, y, w - 28, 18, IDC_AA_ALLOW, NULL);
        CheckDlgButton(page, IDC_AA_ALLOW, g_allow_exp ? BST_CHECKED : BST_UNCHECKED);
        tip_add(page, GetDlgItem(page, IDC_AA_ALLOW),
                "Lists the anti-aliasing modes. Choosing one needs your confirmation and arms "
                "the kernel's AA switch (Diag\\SliAA); choosing a non-AA mode disarms it.");
        if (!aa || G.nchips == 0)
            EnableWindow(GetDlgItem(page, IDC_AA_ALLOW), FALSE);
        y += 24;
        {
            HWND lv = CreateWindowExA(WS_EX_CLIENTEDGE, WC_LISTVIEWA, "", WS_CHILD | WS_VISIBLE |
                                      LVS_REPORT | LVS_NOSORTHEADER | LVS_SINGLESEL | WS_TABSTOP,
                                      14, y, w - 28, 176, page, (HMENU)IDC_AA_LIST, g_hi, NULL);
            SendMessageA(lv, WM_SETFONT, (WPARAM)g_font, 0);
            SendMessageA(lv, LVM_SETEXTENDEDLISTVIEWSTYLE, 0, LVS_EX_FULLROWSELECT |
                         LVS_EX_LABELTIP);
            list_aa_modes(lv);
            y += 182;
        }
        mk(page, "BUTTON", "Disarm AA now", BS_PUSHBUTTON | WS_TABSTOP, 14, y, 120, 24,
           IDC_AA_DISARM, NULL);
        EnableWindow(GetDlgItem(page, IDC_AA_DISARM), G.sliaa_present || aa_quality_stored());
        tip_add(page, GetDlgItem(page, IDC_AA_DISARM),
                "Deletes Diag\\SliAA at once (no Apply needed): the kernel then refuses every "
                "AA request before it writes anything. A game set to AA fails to open instead. "
                "The anti-aliasing quality settings below are removed too, so they cannot act "
                "again with the next AA mode.");
        mk(page, "BUTTON", "Check game folders for unguarded Glide DLLs", BS_PUSHBUTTON |
           WS_TABSTOP, 142, y, 280, 24, IDC_AA_SCAN, NULL);
        y += 30;
        {
            int k, n = 0;
            b[0] = 0;
            for (k = 0; k < NOV; k++)
                if (strstr(OV[k].name, "AA_SAMPLE") || strstr(OV[k].name, "NUM_CHIPS")) {
                    scat(b, sizeof b, "%s=%s (%s). ", OV[k].name, OV[k].value, OV[k].what);
                    n++;
                }
            if (n) {
                char m[1400];
                _snprintf(m, sizeof m, "Hidden overrides of the chip mode: %sRemove them on the "
                          "Advanced tab.", b);
                m[sizeof m - 1] = 0;
                mk_col(page, m, 14, y, w - 28, 30, COL_RED, g_small);
                y += 34;
            }
        }
        y = aa_rows_after(page, tab, aa_rest, y, w);
        break;
    }
    case CTL_TAB_DISPLAY: {
        const char *grp = NULL;
        if (G.lane == CTL_LANE_VCR && G.have_cur) {
            _snprintf(b, sizeof b, "Desktop: %lu x %lu, %lu-bit, %lu Hz", G.cur.dmPelsWidth,
                      G.cur.dmPelsHeight, G.cur.dmBitsPerPel, G.cur.dmDisplayFrequency);
            if (G.have_reg && (G.reg.dmPelsWidth != G.cur.dmPelsWidth ||
                               G.reg.dmPelsHeight != G.cur.dmPelsHeight ||
                               G.reg.dmBitsPerPel != G.cur.dmBitsPerPel ||
                               G.reg.dmDisplayFrequency != G.cur.dmDisplayFrequency))
                scat(b, sizeof b, "   (the saved mode is %lu x %lu, %lu-bit, %lu Hz)",
                     G.reg.dmPelsWidth, G.reg.dmPelsHeight, G.reg.dmBitsPerPel,
                     G.reg.dmDisplayFrequency);
            mk(page, "STATIC", b, SS_LEFT | SS_NOPREFIX, 14, y, w - 200, 16, 0, g_bold);
            mk(page, "BUTTON", "Windows display settings...", BS_PUSHBUTTON | WS_TABSTOP, w - 186,
               y - 4, 172, 24, IDC_DISP_PROPS, NULL);
            y += 26;
        }
        for (i = 0; i < NR; i++) {
            if (R[i].row->tab != tab)
                continue;
            if (!grp || strcmp(grp, R[i].row->group)) {
                section(page, R[i].row->group, &y, w);
                grp = R[i].row->group;
            }
            build_row(page, &R[i], i, &y, w);
        }
        if (G.lane == CTL_LANE_VCR) {
            twod_state_text(b, sizeof b);
            g_2d_state = mk_col(page, b, 14, y, w - 28, 30, COL_GRAY, g_small);
            y += 32;
            mk_col(page, "The driver reads the 2D switches when it builds a new display surface, "
                   "so on Apply the panel passes through another mode the driver lists (same "
                   "resolution) and back - two paced switches. The refresh rate is put back "
                   "after 15 seconds unless you keep it.", 14, y, w - 28, 30, COL_GRAY, g_small);
            y += 34;
        }
        break;
    }
    case CTL_TAB_CLOCK: {
        static const struct { int id; const char *text; const char *tip; } pre[] = {
            { IDC_CLK_P_STOCK, "Stock\nthe card's own",
              "The clock this card's BIOS sets at every power-on - the exact value, put back." },
            { IDC_CLK_P_150, "Cool\n150 MHz",
              "About 10 % below stock: cooler and a little slower. Always safe." },
            { IDC_CLK_P_175, "Quick\n175 MHz",
              "About 5 % above stock. Usually fine; asks to be kept." },
            { IDC_CLK_P_183, "Fast\n183 MHz",
              "About 10 % above stock - where a mild overclock ends. Watch for sparkles." },
        };
        DWORD pk = 0;
        int bw = (w - 28 - 3 * 10) / 4, k, pos;
        char t[400];
        section(page, "Graphics clock - the chips and their memory, set live", &y, w);
        g_clk_now = mk_col(page, "", 14, y, w - 28, 26, COL_NONE, g_big);
        y += 30;
        g_clk_chips = mk_col(page, "", 14, y, w - 28, 30, COL_GRAY, g_small);
        y += 36;
        mk_col(page, "133", 14, y + 9, 26, 14, COL_GRAY, g_small);
        g_clk_bar = CreateWindowExA(0, TRACKBAR_CLASSA, "", WS_CHILD | WS_VISIBLE | WS_TABSTOP |
                                    TBS_HORZ | TBS_AUTOTICKS | TBS_BOTTOM, 40, y, w - 28 - 26 - 190,
                                    30, page, (HMENU)(INT_PTR)IDC_CLK_BAR, g_hi, NULL);
        SendMessageA(g_clk_bar, TBM_SETRANGE, FALSE, MAKELPARAM(CTL_CLK_MIN_MHZ, CTL_CLK_MAX_MHZ));
        SendMessageA(g_clk_bar, TBM_SETTICFREQ, 5, 0);
        SendMessageA(g_clk_bar, TBM_SETLINESIZE, 0, 1);
        SendMessageA(g_clk_bar, TBM_SETPAGESIZE, 0, 5);
        mk_col(page, "200", w - 14 - 190 + 2, y + 9, 26, 14, COL_GRAY, g_small);
        g_clk_val = mk_col(page, "", w - 14 - 160, y + 6, 160, 18, COL_NONE, g_bold);
        tip_add(page, g_clk_bar, "Drag, or use the arrow keys (1 MHz) and Page Up/Down (5 MHz). "
                "Nothing changes until you press Set.");
        y += 36;
        g_clk_tier = mk_col(page, "", 14, y, w - 28, 16, COL_NONE, NULL);
        y += 24;
        for (k = 0; k < 4; k++) {
            HWND bt = mk(page, "BUTTON", pre[k].text, BS_PUSHBUTTON | BS_MULTILINE | WS_TABSTOP,
                         14 + k * (bw + 10), y, bw, 38, pre[k].id, NULL);
            if (pre[k].id == IDC_CLK_P_STOCK) {
                char m[24];
                mhz_text(G.clk.boot_khz, m, sizeof m);
                _snprintf(t, sizeof t, "Stock\n%s", m);
                t[sizeof t - 1] = 0;
                SetWindowTextA(bt, t);
            }
            tip_add(page, bt, pre[k].tip);
        }
        y += 48;
        g_clk_set = mk(page, "BUTTON", "Set clock now", BS_PUSHBUTTON | WS_TABSTOP, 14, y, 170, 30,
                       IDC_CLK_SET, g_bold);
        tip_add(page, g_clk_set, "Applies at once - no reboot, nothing to restart. The driver "
                "moves the clock in small steps while the card is idle and reads it back. A clock "
                "above stock asks to be kept, and goes back by itself after 15 seconds.");
        g_clk_msg = mk_col(page, g_clk_msgtext, 194, y, w - 14 - 194, 32, g_clk_msgcol, g_small);
        y += 40;
        g_clk_persist = mk(page, "BUTTON", "Use this clock again after Windows restarts",
                           BS_AUTOCHECKBOX | WS_TABSTOP, 14, y, w - 28, 18, IDC_CLK_PERSIST, NULL);
        CheckDlgButton(page, IDC_CLK_PERSIST, clk_persist_on(&pk) ? BST_CHECKED : BST_UNCHECKED);
        tip_add(page, g_clk_persist, "Re-applies the clock the card has at logon - but only after "
                "a clean shutdown. If Windows stops unexpectedly while it runs (a crash, a lock-up, "
                "the power), the next start stays at stock and this page says so.");
        y += 20;
        mk_col(page, "Only after a clean shutdown: if Windows stops unexpectedly while this clock "
               "runs, the next start stays at stock and this page says why. Off: every "
               "power-on starts at stock.", 32, y, w - 46, 28, COL_GRAY, g_small);
        y += 32;
        if (reg_get_sz(HKEY_LOCAL_MACHINE, CTL_KEY_PANEL, "StartupClockLast", t, sizeof t) ==
                ERROR_SUCCESS && t[0]) {
            char u[460];
            _snprintf(u, sizeof u, "Last logon: %s", t);
            u[sizeof u - 1] = 0;
            mk_col(page, u, 32, y, w - 46, 28, ci_strstr(t, "NOT re-applied") ? COL_ORANGE
                                                                             : COL_GRAY, g_small);
            y += 32;
        }
        section(page, "How it works", &y, w);
        mk_col(page, "One clock drives each chip's core and its memory. Chip 0 changes the moment "
               "you press Set; the other chips are given chip 0's clock every time a game starts "
               "on all of them, so a game always runs every chip at the same clock.", 14, y,
               w - 28, 30, COL_GRAY, g_small);
        y += 34;
        mk_col(page, "The clock cannot change under a running 3D game - the driver refuses. Set "
               "it on the desktop, then start the game. The other tabs' Apply and OK do not "
               "touch the clock.", 14, y, w - 28, 30, COL_GRAY, g_small);
        y += 34;
        mk_col(page, "Too fast shows as sparkles, missing textures or a lock-up: press Stock and "
               "Set. A lock-up needs the reset button, and the card starts at stock again.", 14, y,
               w - 28, 30, COL_GRAY, g_small);
        y += 34;
        if (!g_clk_pend_khz) {
            g_clk_pend_stock = G.clk.cur_pll[0] == G.clk.boot_pll[0];
            g_clk_pend_khz = g_clk_pend_stock ? G.clk.boot_khz : G.clk.cur_khz;
        }
        pos = (int)((g_clk_pend_khz + 500) / 1000);
        SendMessageA(g_clk_bar, TBM_SETPOS, TRUE, pos < CTL_CLK_MIN_MHZ ? CTL_CLK_MIN_MHZ
                                                  : pos > CTL_CLK_MAX_MHZ ? CTL_CLK_MAX_MHZ : pos);
        clk_update_ui();
        break;
    }
    case CTL_TAB_ADV: {
        const char *grp = NULL;
        int k;
        for (i = 0; i < NR; i++) {
            if (R[i].row->tab != tab)
                continue;
            if (!grp || strcmp(grp, R[i].row->group)) {
                section(page, R[i].row->group, &y, w);
                grp = R[i].row->group;
            }
            build_row(page, &R[i], i, &y, w);
        }
        section(page, "Where the settings are stored", &y, w);
        b[0] = 0;
        if (G.lane == CTL_LANE_VCR) {
            scat(b, sizeof b, "Glide and SLI/AA:  HKLM\\%s  (text values)\r\n", G.glide_key);
            scat(b, sizeof b, "OpenGL, vsync, frame queue:  HKCU\\Environment  (your user "
                 "environment; Explorer is told on Apply)\r\n");
            scat(b, sizeof b, "Kernel switches:  HKLM\\%s  (numbers; only SliAA and the three "
                 "Accel2D switches are ever written)\r\n", CTL_KEY_DIAG);
            scat(b, sizeof b, "Log of every change:  %s", g_logpath);
        } else {
            scat(b, sizeof b, "HKLM\\%s  (and its D3D and glide subkeys)\r\nLog:  %s",
                 CTL_KEY_V_DEV0, g_logpath);
        }
        mk_col(page, b, 14, y, w - 28, 70, COL_NONE, g_small);
        y += 74;
        section(page, "Set somewhere else (these win over the panel)", &y, w);
        b[0] = 0;
        for (k = 0; k < NOV; k++)
            scat(b, sizeof b, "%s\\%s  %s = %s   - %s\r\n",
                 OV[k].root == HKEY_CURRENT_USER ? "HKCU" : "HKLM", OV[k].path, OV[k].name,
                 OV[k].value, OV[k].what);
        if (!NOV)
            scpy(b, "None found.", sizeof b);
        mk_col(page, b, 14, y, w - 28, 42, NOV ? COL_RED : COL_GREEN, g_small);
        y += 44;
        mk(page, "BUTTON", "Remove these when I press Apply", BS_AUTOCHECKBOX | WS_TABSTOP, 14, y,
           300, 18, IDC_RM_OVERRIDE, NULL);
        CheckDlgButton(page, IDC_RM_OVERRIDE, g_rm_overrides ? BST_CHECKED : BST_UNCHECKED);
        EnableWindow(GetDlgItem(page, IDC_RM_OVERRIDE), NOV > 0);
        y += 24;
        section(page, "Driver details and the panel's log", &y, w);
        if (G.have_info) {
            b[0] = 0;
            scat(b, sizeof b, "Driver: device %04x, %u chip(s) found, Glide told %u, %u MB a "
                 "chip, desktop %ux%ux%u@%u, flags 0x%x, boot attempts %u (stable %u), SLI %u "
                 "chips (result %d, 6000 clock %u Hz), monitor source %u, %u modes, 2D report %d "
                 "bytes", G.info.device, G.info.nchips, G.info.glide_chips,
                 G.info.fb_per_chip >> 20, G.info.cur_w, G.info.cur_h, G.info.cur_bpp,
                 G.info.cur_hz, G.info.flags, G.info.boot_attempts, G.info.boot_good,
                 G.info.sli_chips, (int)G.info.sli_result, G.info.clock_6k_hz, G.info.mon_src,
                 G.info.nmodes, G.size_2d);
            mk_col(page, b, 14, y, w - 28, 28, COL_GRAY, g_small);
            y += 32;
        }
        g_log_edit = CreateWindowExA(WS_EX_CLIENTEDGE, "EDIT", g_logbuf, WS_CHILD | WS_VISIBLE |
                                     ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL |
                                     WS_TABSTOP, 14, y, w - 28, 150, page, NULL, g_hi, NULL);
        SendMessageA(g_log_edit, WM_SETFONT, (WPARAM)g_small, 0);
        y += 158;
        break;
    }
    default: {
        const char *grp = NULL;
        for (i = 0; i < NR; i++) {
            if (R[i].row->tab != tab)
                continue;
            if (!grp || strcmp(grp, R[i].row->group)) {
                section(page, R[i].row->group, &y, w);
                grp = R[i].row->group;
            }
            build_row(page, &R[i], i, &y, w);
        }
        if (tab == CTL_TAB_GL)
            mk_col(page, "Vertical sync, the frame queue and the fullscreen refresh rate on the "
                   "3D & Glide tab apply to OpenGL games too. * = stored in your user "
                   "environment: games started from the desktop or Start menu after Apply use "
                   "it.", 14, y + 6, w - 28, 44, COL_GRAY, g_small);
        if (tab == CTL_TAB_GL)
            y += 54;
        if (tab == CTL_TAB_3D && G.lane == CTL_LANE_VCR)
            mk_col(page, "* = stored in your user environment (our OpenGL driver reads it "
                   "nowhere else): games started from the desktop or Start menu after Apply use "
                   "it.", 14, y + 6, w - 28, 30, COL_GRAY, g_small);
        if (tab == CTL_TAB_3D && G.lane == CTL_LANE_VCR)
            y += 40;
        break;
    }
    }
    (void)h;
    return y + 8;
}

/* per page: its content height and scroll position (a page taller than the tab
 * scrolls - notes vary, and an 800x600 desktop must still show every control) */
static int g_page_h[CTL_NTABS], g_page_y[CTL_NTABS];

static int page_index(HWND page)
{
    int i;
    for (i = 0; i < g_ntabs; i++)
        if (g_page[i] == page)
            return i;
    return -1;
}

static void page_scroll_to(HWND page, int pos)
{
    int i = page_index(page), view, max;
    SCROLLINFO si;
    if (i < 0)
        return;
    view = g_pagerc.bottom - g_pagerc.top;
    max = g_page_h[i] - view;
    if (max < 0)
        max = 0;
    if (pos > max)
        pos = max;
    if (pos < 0)
        pos = 0;
    if (pos == g_page_y[i])
        return;
    ScrollWindowEx(page, 0, g_page_y[i] - pos, NULL, NULL, NULL, NULL,
                   SW_SCROLLCHILDREN | SW_INVALIDATE | SW_ERASE);
    g_page_y[i] = pos;
    memset(&si, 0, sizeof si);
    si.cbSize = sizeof si;
    si.fMask = SIF_POS;
    si.nPos = pos;
    SetScrollInfo(page, SB_VERT, &si, TRUE);
}

static void pages_destroy(void)
{
    int i;
    for (i = 0; i < CTL_NTABS; i++)
        if (g_page[i]) {
            DestroyWindow(g_page[i]);
            g_page[i] = NULL;
        }
    g_ncs = 0;
    g_log_edit = NULL;
    g_aa_live = g_2d_state = NULL;
    g_clk_now = g_clk_chips = g_clk_bar = g_clk_val = g_clk_tier = g_clk_set = g_clk_msg =
        g_clk_persist = NULL;
}

static void pages_build(void)
{
    static WORD tmpl[256] __attribute__((aligned(4)));
    int i, sel = TabCtrl_GetCurSel(g_tab);
    pages_destroy();
    for (i = 0; i < g_ntabs; i++) {
        HWND p = CreateDialogIndirectParamA(
            g_hi, dlg_template(tmpl, 256, WS_CHILD | DS_CONTROL, WS_EX_CONTROLPARENT, 10, 10, ""),
            g_main, PageProc, (LPARAM)g_tabmap[i]);
        g_page[i] = p;
        SetWindowPos(p, HWND_TOP, g_pagerc.left, g_pagerc.top, g_pagerc.right - g_pagerc.left,
                     g_pagerc.bottom - g_pagerc.top, SWP_NOACTIVATE);
        if (G.themed && p_EnableThemeDialogTexture)
            p_EnableThemeDialogTexture(p, 6 /* ETDT_ENABLETAB */);
        /* built one scroll bar narrower, so a page that needs one never covers a control */
        g_page_h[i] = page_build(g_tabmap[i], p, g_pagerc.right - g_pagerc.left -
                                 GetSystemMetrics(SM_CXVSCROLL), g_pagerc.bottom - g_pagerc.top);
        g_page_y[i] = 0;
        {
            SCROLLINFO si;
            memset(&si, 0, sizeof si);
            si.cbSize = sizeof si;
            si.fMask = SIF_RANGE | SIF_PAGE | SIF_POS | SIF_DISABLENOSCROLL;
            si.nMin = 0;
            si.nMax = g_page_h[i];
            si.nPage = (UINT)(g_pagerc.bottom - g_pagerc.top);
            si.nPos = 0;
            if (g_page_h[i] > (int)si.nPage) {
                ShowScrollBar(p, SB_VERT, TRUE);
                SetScrollInfo(p, SB_VERT, &si, TRUE);
            } else {
                ShowScrollBar(p, SB_VERT, FALSE);
            }
        }
    }
    if (sel < 0)
        sel = 0;
    for (i = 0; i < g_ntabs; i++)
        ShowWindow(g_page[i], i == sel ? SW_SHOW : SW_HIDE);
    ui_update_buttons();
}

static void reload(void)
{
    int force = G.forced ? G.lane : 0;
    stack_detect(force);
    rows_load();
    pages_build();
    InvalidateRect(g_header, NULL, TRUE);
}

/* ---- experimental AA: the warning, and the unguarded-Glide scan ---------------------- */
static void scan_glide_dirs(char *out, size_t n, int *unguarded)
{
    static const char *const roots[] = { "C:\\Games", "D:\\Games" };
    unsigned k;
    int g = 0, found = 0;
    char path[MAX_PATH];
    WIN32_FIND_DATAA fd;
    HANDLE f;
    *unguarded = 0;
    out[0] = 0;
    if (G.glide_present && !G.glide_guard) {
        scat(out, n, "  %s\r\n", G.glide_dll);
        (*unguarded)++;
    }
    for (k = 0; k < 2; k++) {
        _snprintf(path, sizeof path, "%s\\*", roots[k]);
        path[sizeof path - 1] = 0;
        f = FindFirstFileA(path, &fd);
        if (f == INVALID_HANDLE_VALUE)
            continue;
        do {
            const char *const *sub;
            char game[MAX_PATH];
            if (!(fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) || fd.cFileName[0] == '.')
                continue;
            scpy(game, fd.cFileName, sizeof game);
            /* 2.4.1: Bin\ and System\ too (ctl_game_dll_subdirs), as scan_game_glides */
            for (sub = ctl_game_dll_subdirs; *sub && found < 200; sub++) {
                _snprintf(path, sizeof path, "%s\\%s%s\\glide3x.dll", roots[k], game, *sub);
                path[sizeof path - 1] = 0;
                if (glide_dll_check(path, &g, NULL, NULL, NULL, NULL, NULL)) {
                    found++;
                    if (!g) {
                        scat(out, n, "  %s\r\n", path);
                        (*unguarded)++;
                    }
                }
            }
        } while (FindNextFileA(f, &fd) && found < 200);
        FindClose(f);
    }
    if (!*unguarded)
        scat(out, n, "  none (%d game-local glide3x.dll checked)\r\n", found);
}

static int aa_confirm(HWND owner)
{
    char list[4096], msg[6144];
    int ung = 0, r;
    HCURSOR old = SetCursor(LoadCursor(NULL, IDC_WAIT));
    scan_glide_dirs(list, sizeof list, &ung);
    SetCursor(old);
    _snprintf(msg, sizeof msg,
              "Anti-aliasing on this %s is EXPERIMENTAL on our driver stack.\r\n\r\n"
              "What has happened so far on the Voodoo5 6000 (four chips):\r\n"
              "  - before the kernel driver's AA fix of 2026-09-30, AA FROZE THE WHOLE PC: "
              "4x on 2026-09-26 (only the power switch helped), 2x and 8x on 2026-09-30\r\n"
              "  - since that fix, 2x, 4x and 8x have run in Quake II, Quake III, UT 436, "
              "RtCW and Serious Sam TSE, 4x and 8x in Counter-Strike 1.6, and 4x in DOOM 3; "
              "since 2026-12-15 they run unattended, one AA setting per clean boot\r\n"
              "  - the 2x ghost / double image of 2026-09-27 was very likely the setup "
              "window, not the AA output (2026-09-29)\r\n"
              "  - on two chips (Voodoo5 5500) AA has never run on our stack\r\n\r\n"
              "Saying yes lists the AA modes. Choosing one and pressing Apply arms the "
              "driver's AA switch (Diag\\SliAA) and makes the next Glide or OpenGL game open "
              "in AA. The kernel driver's refusals of unsafe AA requests have been proven "
              "only in an emulator, so do this only with someone at the PC who can "
              "power-cycle it, and set the mode back to SLI afterwards (that disarms the "
              "switch).\r\n\r\n"
              "Saying yes also lists the anti-aliasing quality settings below the chip mode "
              "(Quincunx edge filter, AA texture sharpening, 8x rook pattern), where the "
              "installed Glide offers them: at the next AA open they program the card's "
              "scan-out filter registers, texture LOD bias and sample positions. They ran on "
              "the Voodoo5 6000 (four chips) in Quake III (2026-12-16/17, perf_1216/quincunx), "
              "never on two chips; no verdict on their picture is recorded yet. \"Disarm AA "
              "now\" removes them too.\r\n\r\n"
              "Glide DLLs WITHOUT the SLI/AA guard (a game using one can freeze the board even "
              "with the kernel switch):\r\n%s\r\n"
              "Allow experimental anti-aliasing?",
              ctl_card_name(G.info.device, G.nchips), list);
    msg[sizeof msg - 1] = 0;
    r = MessageBoxA(owner, msg, APP_TITLE " - experimental anti-aliasing",
                    MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2);
    ctl_log("experimental AA warning shown (%d unguarded Glide DLL(s)): %s", ung,
            r == IDYES ? "the user said YES" : "the user said no");
    return r == IDYES;
}

/* ---- presets --------------------------------------------------------------------------- */
static void preset_apply(int p)
{
    int i, n = 0, gated = 0;
    char buf[8], says[300];
    const char *v, *want, *say;
    says[0] = 0;
    for (i = 0; i < NR; i++) {
        if (ctl_preset_value(p, R[i].row->id, G.nchips, &v, buf, sizeof buf) != CTL_PRESET_SET)
            continue;
        if (R[i].disabled)
            continue;
        /* 2.4.0 (r10 4.4): a preset never writes a value nothing shows is implemented -
         * Maximum speed's Force becomes "Game decides" where no ICD declares it */
        want = v;
        v = preset_gate(R[i].row, v);
        if (want && !v)
            gated++;
        /* a chip mode that already means "all chips, no AA" is left as it is */
        if (R[i].row->kind == CTL_K_AA && v &&
            ctl_aa_same_mode(R[i].present, atol(R[i].cur), 1, atol(v), G.nchips)) {
            set_pend(&R[i], R[i].present ? R[i].cur : NULL);
            continue;
        }
        set_pend(&R[i], v);
        n++;
        /* 2.4.2 (review of 2.4.1): what the button does not say - Maximum speed's Force
         * compresses every OpenGL game's textures - is said when it is filled in */
        if ((say = ctl_preset_says(p, R[i].row, v)) != NULL) {
            scat(says, sizeof says, "; %s", say);
            ctl_log("preset: %s = %s - %s", R[i].row->name, v, say);
        }
    }
    if (p == CTL_PRESET_DEFAULTS || p == CTL_PRESET_QUALITY || p == CTL_PRESET_SPEED) {
        ROWSTATE *aa = rs_by_id(CTL_ID_AA);
        if (aa && aa->pend_present && ctl_aa_is_aa(atol(aa->pend)))
            set_pend(aa, NULL);             /* never leave AA selected behind a preset */
    }
    /* the button that asked is on a page about to be rebuilt: not from inside its click */
    PostMessageA(g_main, WM_APP_REBUILD, 0, 0);
    ui_set_status("Preset \"%s\" filled in %d setting(s)%s%s - press Apply or OK to write them.",
                  p == CTL_PRESET_QUALITY ? "Maximum quality" : p == CTL_PRESET_SPEED
                  ? "Maximum speed" : "Driver defaults", n,
                  gated ? " (a value no installed driver declares was left at its default)" : "",
                  says);
    if (gated)
        ctl_log("preset: %d value(s) no installed driver declares left at the default", gated);
}

/* ---- Apply ----------------------------------------------------------------------------- */
typedef struct {
    int     want_refresh;           /* a new desktop refresh (CDS_UPDATEREGISTRY): one switch */
    int     want_bounce;            /* the 2D switches alone: through `alt` and back (two) */
    int     revert;
    DEVMODEA dm, old, alt;
    unsigned want_2d_mask, want_2d_flags;
    /* results */
    int     paced, paced2;
    char    why[160];
    LONG    cds, cds2;
    DWORD   cur_w, cur_h, cur_bpp, cur_hz, reg_hz;
    unsigned info_hz;
    int     have2d;
    unsigned flags2d;
    int     size2d;
} DISPJOB;
static DISPJOB g_job;

static DEVMODEA devmode_of(const DEVMODEA *base, unsigned w, unsigned h, unsigned bpp,
                           unsigned hz)
{
    DEVMODEA d = *base;
    d.dmSize = sizeof d;
    d.dmDriverExtra = 0;
    d.dmFields = DM_PELSWIDTH | DM_PELSHEIGHT | DM_BITSPERPEL | DM_DISPLAYFREQUENCY;
    d.dmPelsWidth = w;
    d.dmPelsHeight = h;
    d.dmBitsPerPel = bpp;
    d.dmDisplayFrequency = hz;
    return d;
}

static void summary(const char *fmt, ...)
{
    size_t have = strlen(g_summary);
    va_list ap;
    if (have + 4 >= sizeof g_summary)
        return;
    va_start(ap, fmt);
    _vsnprintf(g_summary + have, sizeof g_summary - have - 3, fmt, ap);
    va_end(ap);
    g_summary[sizeof g_summary - 3] = 0;
    ctl_log("%s", g_summary + have);            /* ctl_log ends the line itself */
    strcat(g_summary, "\r\n");
}

/* ONE display-mode switch, through the gate (tools/vcr_pace.h): at least the
 * floor since the last switch anyone on the box made, under the box's switch
 * lock. 0 = the gate refused and NOTHING was switched - the caller then makes
 * no switch by any other road. A CDS_FULLSCREEN mode is temporary (XP reverts
 * it when the panel exits or dies): recorded as held, so the exit hold / the
 * crash filter pace that revert. Any other change lasts: recorded, not held.
 * Recorded whether or not the driver accepted it. */
static int paced_switch(const DEVMODEA *mode, DWORD flags, LONG *cds)
{
    DEVMODEA d = *mode;
    if (!vcr_pace_before_switch())
        return 0;
    *cds = ChangeDisplaySettingsExA(NULL, &d, NULL, flags, NULL);
    if (flags & CDS_FULLSCREEN)
        vcr_pace_after_switch();
    else
        vcr_pace_after_restore();
    return 1;
}

static DWORD WINAPI disp_worker(LPVOID arg)
{
    DISPJOB *j = (DISPJOB *)arg;
    DEVMODEA dm;
    vcr_info v;
    vcr_2d_stats st;
    j->cds = j->cds2 = DISP_CHANGE_FAILED;
    if (j->want_refresh) {
        /* the new refresh rate, saved as the desktop's mode */
        j->paced = paced_switch(&j->dm, CDS_UPDATEREGISTRY, &j->cds);
    } else {
        /* the 2D switches: out to `alt` as a TEMPORARY mode, then back to the
         * mode we came from - a new display surface at the same mode, which is
         * what reads them (a same-mode CDS_RESET is not one) */
        j->paced = paced_switch(&j->alt, CDS_FULLSCREEN, &j->cds);
        if (j->paced && j->cds == DISP_CHANGE_SUCCESSFUL) {
            j->paced2 = paced_switch(&j->dm, 0, &j->cds2);  /* waits out the floor */
            if (!j->paced2)
                /* refused on the way out: no other road back - the exit hold
                 * paces XP's revert when the panel closes */
                scpy(j->why, g_vcr_pace_why ? g_vcr_pace_why : "the pace gate refused",
                     sizeof j->why);
        }
    }
    if (!j->paced) {
        scpy(j->why, g_vcr_pace_why ? g_vcr_pace_why : "the pace gate refused", sizeof j->why);
        PostMessageA(g_main, WM_APP_DISPDONE, 0, (LPARAM)j);
        return 0;
    }
    Sleep(400);
    /* the post-condition, read back - not the return value */
    memset(&dm, 0, sizeof dm);
    dm.dmSize = sizeof dm;
    if (EnumDisplaySettingsA(NULL, ENUM_CURRENT_SETTINGS, &dm)) {
        j->cur_w = dm.dmPelsWidth;
        j->cur_h = dm.dmPelsHeight;
        j->cur_bpp = dm.dmBitsPerPel;
        j->cur_hz = dm.dmDisplayFrequency;
    }
    memset(&dm, 0, sizeof dm);
    dm.dmSize = sizeof dm;
    if (EnumDisplaySettingsA(NULL, ENUM_REGISTRY_SETTINGS, &dm))
        j->reg_hz = dm.dmDisplayFrequency;
    memset(&v, 0, sizeof v);
    if (esc_call(VCR_ESC_INFO, &v, sizeof v) > 0)
        j->info_hz = v.cur_hz;
    memset(&st, 0, sizeof st);
    j->size2d = esc_call(VCR_ESC_2D_STATS, &st, sizeof st);
    j->have2d = j->size2d >= (int)VCR_2DS_SIZE_V1;
    j->flags2d = st.flags;
    PostMessageA(g_main, WM_APP_DISPDONE, 0, (LPARAM)j);
    return 0;
}

static void disp_start(void)
{
    HANDLE t;
    g_busy = 1;
    ui_update_buttons();
    ui_set_status("Changing the display - waiting for the monitor's pace gate (3 s between "
                  "mode switches), then one re-sync...");
    t = CreateThread(NULL, 0, disp_worker, &g_job, 0, NULL);
    if (t)
        CloseHandle(t);
    else {
        g_busy = 0;
        summary("  [FAILED] display change: could not start the worker (error %lu)",
                GetLastError());
    }
}

/* write + read back one value; returns 1 when the read-back matches */
static int write_value(HKEY root, const char *path, const char *name, const char *val, int dword,
                       char *why, size_t whyn)
{
    LONG e;
    char back[80];
    DWORD d = 0;
    why[0] = 0;
    if (root == HKEY_LOCAL_MACHINE && strcmp(path, CTL_KEY_DIAG) == 0 && !ctl_diag_name_ok(name)) {
        scpy(why, "refused: not a switch this panel may write", whyn);
        return 0;
    }
    if (!val) {
        e = reg_del_value(root, path, name);
        if (e != ERROR_SUCCESS) {
            scpy(why, reg_err(e), whyn);
            return 0;
        }
        e = dword ? reg_get_dword(root, path, name, &d) : reg_get_sz(root, path, name, back,
                                                                     sizeof back);
        if (e != ERROR_FILE_NOT_FOUND) {
            scpy(why, "still there after the delete", whyn);
            return 0;
        }
        return 1;
    }
    e = dword ? reg_set_dword(root, path, name, (DWORD)strtoul(val, NULL, 10))
              : reg_set_sz(root, path, name, val);
    if (e != ERROR_SUCCESS) {
        scpy(why, reg_err(e), whyn);
        return 0;
    }
    if (dword) {
        if (reg_get_dword(root, path, name, &d) != ERROR_SUCCESS || d != strtoul(val, NULL, 10)) {
            scpy(why, "the read-back differs", whyn);
            return 0;
        }
    } else if (reg_get_sz(root, path, name, back, sizeof back) != ERROR_SUCCESS ||
               strcmp(back, val) != 0) {
        scpy(why, "the read-back differs", whyn);
        return 0;
    }
    return 1;
}

static const char *pend_label(ROWSTATE *s, char *b, size_t n)
{
    int k;
    for (k = 0; k < s->nitems; k++)
        if (s->pend_present ? (!s->iabsent[k] && strcmp(s->ival[k], s->pend) == 0)
                            : s->iabsent[k]) {
            if (s->hctl && (s->row->kind == CTL_K_CHOICE || s->row->kind == CTL_K_AA ||
                            s->row->kind == CTL_K_GLIDE_REFRESH ||
                            s->row->kind == CTL_K_DESK_REFRESH)) {
                int i, cnt = (int)SendMessageA(s->hctl, CB_GETCOUNT, 0, 0);
                for (i = 0; i < cnt; i++)
                    if ((int)SendMessageA(s->hctl, CB_GETITEMDATA, i, 0) == k &&
                        SendMessageA(s->hctl, CB_GETLBTEXTLEN, i, 0) < (LRESULT)n) {
                        SendMessageA(s->hctl, CB_GETLBTEXT, i, (LPARAM)b);
                        return b;
                    }
            }
        }
    if (s->row->kind == CTL_K_CHECK)
        return s->pend_present && streq(s->pend, s->row->choices[1].value) ? "on" : "off";
    _snprintf(b, n, "%s", s->pend_present ? s->pend : "default");
    b[n - 1] = 0;
    return b;
}

static void apply_all(void)
{
    int i, env_changed = 0, fails = 0, oks = 0;
    char why[200], lab[240];
    const char *lb;
    unsigned want2d_mask = 0, want2d_flags = 0;
    ROWSTATE *desk = NULL;
    g_summary[0] = 0;
    summary("3dfx Control Panel %s - Apply (%s lane)", CTL_VERSION,
            G.lane == CTL_LANE_VCR ? "our stack: vcr-kmd" : "vintage 3dfxvs");
    for (i = 0; i < NR; i++) {
        ROWSTATE *s = &R[i];
        const ctl_row *r = s->row;
        if (!row_changed(s) || s->disabled)
            continue;
        lb = pend_label(s, lab, sizeof lab);
        if (r->store == CTL_ST_DISPLAY) {
            desk = s;
            continue;
        }
        if (r->kind == CTL_K_AA) {
            ctl_aa_plan plan;
            int ok = 1;
            ctl_aa_make_plan(G.nchips, s->pend_present ? atol(s->pend) : -1, g_aa_confirmed,
                             G.sliaa_present && G.sliaa, &plan);
            /* a value set elsewhere and kept as it was (not offered) is never rewritten */
            if (plan.refused) {
                summary("  [NOT APPLIED] %s = %s: %s", r->label, lb, plan.refused);
                fails++;
                continue;
            }
            if (!write_value(HKEY_LOCAL_MACHINE, G.glide_key, r->name,
                             plan.cfg_absent ? NULL : plan.cfg_value, 0, why, sizeof why)) {
                summary("  [FAILED] %s = %s: HKLM\\%s\\%s - %s", r->label, lb, G.glide_key,
                        r->name, why);
                fails++;
                continue;
            }
            if (plan.sliaa) {
                ok = write_value(HKEY_LOCAL_MACHINE, CTL_KEY_DIAG, "SliAA",
                                 plan.sliaa > 0 ? "1" : NULL, 1, why, sizeof why);
                if (!ok) {
                    summary("  [FAILED] the kernel AA switch Diag\\SliAA: %s", why);
                    fails++;
                }
            }
            summary("  [OK] %s = %s  ->  HKLM\\...\\%s %s%s%s (read back) - the next Glide or "
                    "OpenGL game", r->label, lb, r->name,
                    plan.cfg_absent ? "deleted (Glide's default)" : "= ",
                    plan.cfg_absent ? "" : plan.cfg_value,
                    plan.sliaa > 0 ? "; Diag\\SliAA = 1 (EXPERIMENTAL AA ARMED)"
                    : plan.sliaa < 0 ? "; Diag\\SliAA deleted (AA disarmed)" : "");
            ctl_log("AA: %s -> %s, SliAA %d", s->present ? s->cur : "(absent)",
                    plan.cfg_absent ? "(absent)" : plan.cfg_value, plan.sliaa);
            oks++;
            continue;
        }
        if (r->kind == CTL_K_V_GAMMA) {
            float g = r->fdef;
            int rc;
            ctl_parse_float(s->pend, &g);
            rc = v_gamma_set(r->name, g, (r->flags & CTL_F_DESKTOP_GAMMA) != 0);
            if (rc == 1) {
                summary("  [OK] %s = %.2f  ->  HKLM\\%s\\%s (a 256-entry table) - %s", r->label,
                        g, CTL_KEY_V_DEV0, r->name, when_text(r->when));
                oks++;
            } else {
                summary("  [%s] %s = %.2f: %s", rc < 0 ? "REFUSED" : "FAILED", r->label, g,
                        rc < 0 ? "it would wash out the 2D desktop" : "registry write failed");
                fails++;
            }
            continue;
        }
        if (r->kind == CTL_K_V_INT) {
            char *end = NULL;
            long v = s->pend_present ? strtol(s->pend, &end, 10) : 0;
            if (!s->pend_present || !end || *end || end == s->pend || v < (long)r->fmin ||
                v > (long)r->fmax) {
                summary("  [NOT APPLIED] %s = \"%s\": a whole number from %ld to %ld, please",
                        r->label, s->pend, (long)r->fmin, (long)r->fmax);
                fails++;
                continue;
            }
        }
        /* 2.4.1: a NEW anti-aliasing quality value arms a never-run AA path - written
         * only with this session's AA confirmation (the combo asks for it; this is the
         * last line). A removal always goes through. */
        if (ctl_aa_quality_needs_consent(r, s->present, s->cur,
                                         s->pend_present ? s->pend : NULL) && !g_aa_confirmed) {
            summary("  [NOT APPLIED] %s = %s: an anti-aliasing quality setting needs the "
                    "anti-aliasing confirmation - tick \"Allow EXPERIMENTAL anti-aliasing "
                    "modes\" on the Anti-aliasing tab first", r->label, lb);
            fails++;
            continue;
        }
        {
            /* a plain value, or three (R|G|B) written alike */
            const char *p = r->name;
            int ok = 1, dword = (r->flags & CTL_F_DWORD) || r->store == CTL_ST_DIAG;
            const char *val = s->pend_present ? s->pend : NULL;
            char name[48];
            while (p && *p) {
                const char *bar = strchr(p, '|');
                _snprintf(name, sizeof name, "%.*s", (int)(bar ? bar - p : (int)strlen(p)), p);
                name[sizeof name - 1] = 0;
                p = bar ? bar + 1 : NULL;
                if (!write_value(store_root(r->store), store_path(r->store), name, val, dword,
                                 why, sizeof why)) {
                    summary("  [FAILED] %s = %s: %s\\%s - %s", r->label, lb,
                            store_where(r->store), name, why);
                    ok = 0;
                    fails++;
                    break;
                }
            }
            if (!ok)
                continue;
            summary("  [OK] %s = %s  ->  %s\\%s %s%s (read back) - %s", r->label, lb,
                    store_where(r->store), r->name, val ? "= " : "deleted", val ? val : "",
                    r->when == CTL_WHEN_EXPLORER ? "games started from the desktop/Start menu "
                                                   "from now on"
                    : r->when == CTL_WHEN_NOW ? "taking effect now (below)"
                                              : when_text(r->when));
            oks++;
            /* written and read back - and still an ICD a game loads does not read
             * it: not an [OK] alone. Only for a value WRITTEN: a deletion asks for
             * the stack's default, which an ICD without the reader already has
             * (ctl_icd_warn). */
            if (ctl_icd_warn(r, G.icd_present, G.icd_reads[r - ctl_rows], val))
                summary("  [WARN] %s: the system OpenGL driver (%s) does not read %s - a game "
                        "that loads it will not see this change", r->label, G.icd_dll, r->name);
            /* 2.3.0: a gated value written where an image of its reader does not
             * declare it. 2.4.0 (audit finding): "does not implement" only for an
             * image that lists its values; one that lists none (ICD 0.1.92 implements
             * force and declares nothing) cannot be judged - and the Glide images for
             * a Glide value (ctl_choice_lacking) */
            if (val && r->choices) {
                const ctl_choice *wc = ctl_choice_for(r, val);
                if (wc && wc->cap) {
                    const char *caps[MAXIMG], *name[MAXIMG], *ver[MAXIMG];
                    unsigned char lack[MAXIMG], named[MAXIMG];
                    int rd = ctl_cap_reader(wc->cap), k;
                    int ni = reader_images(r, rd, caps, name, ver, named, MAXIMG);
                    ctl_choice_lacking(wc, ni, caps, lack);
                    /* 2.4.2: an image the name check reported (it does not read the row)
                     * has its [WARN] from that check - not a second one here */
                    for (k = 0; k < ni; k++)
                        if (named[k])
                            continue;
                        else if (lack[k] == CTL_LACK_NOT)
                            summary("  [WARN] %s: %s (%s) does not implement \"%s\" - a game "
                                    "that loads it gets the default", r->label, name[k], ver[k],
                                    val);
                        else if (lack[k] == CTL_LACK_UNLISTED)
                            summary("  [WARN] %s: %s (%s) declares no values (an older build) - "
                                    "whether it implements \"%s\" cannot be told", r->label,
                                    name[k], ver[k], val);
                    if (!ni)
                        summary("  [WARN] %s: no %s could be read - nothing shows \"%s\" is "
                                "implemented", r->label, reader_what(rd), val);
                }
            }
            if (val && ctl_icd_only(r)) {
                char lst[700];
                lst[0] = 0;
                if (list_game_icds(lst, sizeof lst, r, 1))
                    summary("  [WARN] %s: game-local copies of our OpenGL driver that do not read "
                            "%s - a game that loads one will not see this change: %s", r->label,
                            r->name, lst);
            }
            if (r->store == CTL_ST_ENV)
                env_changed = 1;
            if (r->store == CTL_ST_DIAG) {
                unsigned bit = r->id == CTL_ID_2D_TEXT ? VCR_2DS_F_TEXT
                             : r->id == CTL_ID_2D_PAT ? VCR_2DS_F_PAT : VCR_2DS_F_LINE;
                want2d_mask |= bit;
                /* the row's own default: absent is ON for pattern/line */
                if (r->choices == ctl_c_2d_on ? (!val || strcmp(val, "0") != 0) : (val != NULL))
                    want2d_flags |= bit;
            }
        }
    }
    if (g_rm_overrides) {
        int k;
        for (k = 0; k < NOV; k++) {
            if (write_value(OV[k].root, OV[k].path, OV[k].name, NULL, 0, why, sizeof why)) {
                summary("  [OK] removed the override %s\\%s  %s (was %s)",
                        OV[k].root == HKEY_CURRENT_USER ? "HKCU" : "HKLM", OV[k].path,
                        OV[k].name, OV[k].value);
                if (strcmp(OV[k].path, CTL_KEY_USER_ENV) == 0 ||
                    strcmp(OV[k].path, CTL_KEY_SYSTEM_ENV) == 0)
                    env_changed = 1;
                oks++;
            } else {
                summary("  [FAILED] could not remove %s (%s)", OV[k].name, why);
                fails++;
            }
        }
    }
    if (env_changed) {
        DWORD_PTR res = 0;
        LRESULT ok = SendMessageTimeoutA(HWND_BROADCAST, WM_SETTINGCHANGE, 0,
                                         (LPARAM)"Environment", SMTO_ABORTIFHUNG, 5000, &res);
        summary("  %s Explorer told about the environment change (WM_SETTINGCHANGE%s): "
                "games you start from the desktop or Start menu now see it; a program that was "
                "already running (the retro agent included) keeps its old environment.",
                ok ? "[OK]" : "[WARN]", ok ? "" : " timed out");
    }
    /* the display: one paced change covers a new refresh AND the 2D switches */
    memset(&g_job, 0, sizeof g_job);
    g_job.want_2d_mask = want2d_mask;
    g_job.want_2d_flags = want2d_flags;
    if (desk && G.have_cur) {
        unsigned hz = (unsigned)strtoul(desk->pend, NULL, 10);
        if (mon_unfiltered()) {
            summary("  [NOT APPLIED] desktop refresh: the driver's mode list is not filtered by "
                    "the monitor (no EDID limits in force) - not changing a CRT's rate blind");
            fails++;
        } else if (!ctl_mode_listed(G.modes, G.nmodes, G.cur.dmPelsWidth, G.cur.dmPelsHeight,
                                    G.cur.dmBitsPerPel, hz)) {
            summary("  [NOT APPLIED] desktop refresh %u Hz: the driver does not list it for "
                    "%lux%lu %lu-bit", hz, G.cur.dmPelsWidth, G.cur.dmPelsHeight,
                    G.cur.dmBitsPerPel);
            fails++;
        } else {
            /* a real mode change: the new display surface also reads the 2D switches */
            g_job.want_refresh = 1;
            g_job.old = devmode_of(&G.cur, G.cur.dmPelsWidth, G.cur.dmPelsHeight,
                                   G.cur.dmBitsPerPel, G.cur.dmDisplayFrequency);
            g_job.dm = devmode_of(&G.cur, G.cur.dmPelsWidth, G.cur.dmPelsHeight,
                                  G.cur.dmBitsPerPel, hz);
        }
    }
    if (!g_job.want_refresh && want2d_mask && G.have_cur) {
        ctl_mode cur, alt;
        cur.w = G.cur.dmPelsWidth;
        cur.h = G.cur.dmPelsHeight;
        cur.bpp = G.cur.dmBitsPerPel;
        cur.hz = G.cur.dmDisplayFrequency;
        if (mon_unfiltered() || !ctl_bounce_mode(G.modes, G.nmodes, &cur, &alt)) {
            summary("  [NOT APPLIED NOW] the 2D switches are stored, but there is no other mode "
                    "at %ux%u the driver lists for this monitor to pass through - they take "
                    "effect at the next display mode change (a fullscreen game starting or "
                    "ending) or the next boot", cur.w, cur.h);
        } else {
            g_job.want_bounce = 1;
            g_job.dm = devmode_of(&G.cur, cur.w, cur.h, cur.bpp, cur.hz);
            g_job.alt = devmode_of(&G.cur, alt.w, alt.h, alt.bpp, alt.hz);
            summary("  The 2D switches are read when the display driver builds a new surface: "
                    "the panel switches to %ux%u %u-bit %u Hz and back to %u-bit %u Hz (two "
                    "paced switches, at least 3 s apart; the monitor re-syncs twice).", alt.w,
                    alt.h, alt.bpp, alt.hz, cur.bpp, cur.hz);
        }
    }
    if ((g_job.want_refresh || g_job.want_bounce) && G.have_dd && G.dd[1]) {
        summary("  [NOT APPLIED NOW] a Glide program (pid %lu) holds the display: the display "
                "is not touched while it runs. The 2D switches are stored and take effect at "
                "the next mode change.", G.dd[1]);
        g_job.want_refresh = g_job.want_bounce = 0;
    }
    summary("%d setting(s) written and read back, %d not applied%s.", oks, fails,
            g_job.want_refresh || g_job.want_bounce ? " - the display change follows" : "");
    if (g_job.want_refresh || g_job.want_bounce) {
        disp_start();
        return;
    }
    SendMessageA(g_main, WM_APP_DISPDONE, 1, 0);        /* nothing to wait for: finish */
}

/* a dialog resized after creation: centre it over the panel (DS_CENTER used its
 * template size), inside the work area */
static void center_on_main(HWND h)
{
    RECT me, mw, wa;
    int x, y;
    GetWindowRect(h, &me);
    SystemParametersInfoA(SPI_GETWORKAREA, 0, &wa, 0);
    if (g_main && IsWindow(g_main))
        GetWindowRect(g_main, &mw);
    else
        mw = wa;
    x = mw.left + ((mw.right - mw.left) - (me.right - me.left)) / 2;
    y = mw.top + ((mw.bottom - mw.top) - (me.bottom - me.top)) / 2;
    if (x + (me.right - me.left) > wa.right)
        x = wa.right - (me.right - me.left);
    if (y + (me.bottom - me.top) > wa.bottom)
        y = wa.bottom - (me.bottom - me.top);
    if (x < wa.left)
        x = wa.left;
    if (y < wa.top)
        y = wa.top;
    SetWindowPos(h, NULL, x, y, 0, 0, SWP_NOSIZE | SWP_NOZORDER);
}

/* ---- the keep-or-revert dialog ------------------------------------------------------- */
static int g_countdown;
static char g_keep_text[480];               /* what is being kept - the caller writes it */
static const char *g_keep_back = "&Revert (%d)";

static INT_PTR CALLBACK KeepProc(HWND h, UINT m, WPARAM wp, LPARAM lp)
{
    char b[300];
    (void)lp;
    switch (m) {
    case WM_INITDIALOG: {
        RECT rc = { 0, 0, 440, 150 };
        AdjustWindowRectEx(&rc, GetWindowLongA(h, GWL_STYLE), FALSE, GetWindowLongA(h, GWL_EXSTYLE));
        SetWindowPos(h, HWND_TOPMOST, 0, 0, rc.right - rc.left, rc.bottom - rc.top, SWP_NOMOVE);
        center_on_main(h);
        mk(h, "STATIC", g_keep_text, SS_LEFT | SS_NOPREFIX, 16, 14, 410, 84, 200, NULL);
        mk(h, "BUTTON", "&Keep it", BS_PUSHBUTTON | WS_TABSTOP, 206, 110, 100, 26, IDOK, NULL);
        _snprintf(b, sizeof b, g_keep_back, 15);
        b[sizeof b - 1] = 0;
        mk(h, "BUTTON", b, BS_DEFPUSHBUTTON | WS_TABSTOP, 316, 110, 110, 26, IDCANCEL, NULL);
        g_countdown = 15;
        SetTimer(h, TIMER_COUNTDOWN, 1000, NULL);
        SetFocus(GetDlgItem(h, IDCANCEL));
        return FALSE;
    }
    case WM_TIMER:
        if (--g_countdown <= 0) {
            KillTimer(h, TIMER_COUNTDOWN);
            EndDialog(h, IDCANCEL);
        } else {
            _snprintf(b, sizeof b, g_keep_back, g_countdown);
            b[sizeof b - 1] = 0;
            SetDlgItemTextA(h, IDCANCEL, b);
        }
        return TRUE;
    case WM_COMMAND:
        if (LOWORD(wp) == IDOK || LOWORD(wp) == IDCANCEL) {
            KillTimer(h, TIMER_COUNTDOWN);
            EndDialog(h, LOWORD(wp));
        }
        return TRUE;
    case WM_CLOSE:
        EndDialog(h, IDCANCEL);
        return TRUE;
    }
    return FALSE;
}

/* ---- the summary dialog ---------------------------------------------------------------- */
static INT_PTR CALLBACK SummaryProc(HWND h, UINT m, WPARAM wp, LPARAM lp)
{
    (void)lp;
    switch (m) {
    case WM_INITDIALOG: {
        RECT rc = { 0, 0, 640, 360 };
        HWND e;
        AdjustWindowRectEx(&rc, GetWindowLongA(h, GWL_STYLE), FALSE, GetWindowLongA(h, GWL_EXSTYLE));
        SetWindowPos(h, NULL, 0, 0, rc.right - rc.left, rc.bottom - rc.top, SWP_NOMOVE |
                     SWP_NOZORDER);
        center_on_main(h);
        e = CreateWindowExA(WS_EX_CLIENTEDGE, "EDIT", g_summary, WS_CHILD | WS_VISIBLE |
                            ES_MULTILINE | ES_READONLY | WS_VSCROLL | ES_AUTOVSCROLL, 10, 10, 620,
                            300, h, NULL, g_hi, NULL);
        SendMessageA(e, WM_SETFONT, (WPARAM)g_font, 0);
        mk(h, "BUTTON", "OK", BS_DEFPUSHBUTTON | WS_TABSTOP, 530, 322, 100, 26, IDOK, NULL);
        SetFocus(GetDlgItem(h, IDOK));
        return FALSE;
    }
    case WM_COMMAND:
        if (LOWORD(wp) == IDOK || LOWORD(wp) == IDCANCEL)
            EndDialog(h, IDOK);
        return TRUE;
    case WM_CLOSE:
        EndDialog(h, IDOK);
        return TRUE;
    }
    return FALSE;
}

static void show_summary(void)
{
    static WORD tmpl[256] __attribute__((aligned(4)));
    DialogBoxIndirectParamA(g_hi, dlg_template(tmpl, 256, WS_POPUP | WS_CAPTION | WS_SYSMENU |
                                               DS_MODALFRAME | DS_CENTER, 0, 300, 180,
                                               APP_TITLE " - what was applied"),
                            g_main, SummaryProc, 0);
}

/* the display change finished (or there was none: wp = 1) */
static void on_disp_done(WPARAM wp, DISPJOB *j)
{
    static WORD tmpl[256] __attribute__((aligned(4)));
    if (!wp && j) {
        g_busy = 0;
        if (!j->paced) {
            summary("  [NOT APPLIED] display change: the pace gate said \"%s\" - nothing was "
                    "switched. Try again in a moment.", j->why);
        } else if (j->want_refresh) {
            unsigned want = j->dm.dmDisplayFrequency;
            if (j->cds == DISP_CHANGE_SUCCESSFUL && j->cur_hz == want && j->reg_hz == want &&
                (!G.have_info || j->info_hz == want)) {
                summary("  [OK] desktop %s %u Hz (paced; read back: current %lu Hz, saved %lu Hz%s)",
                        j->revert ? "put back to" : "refresh rate set to", want, j->cur_hz,
                        j->reg_hz, G.have_info ? ", driver agrees" : "");
                if (!j->revert) {
                    int keep;
                    _snprintf(g_keep_text, sizeof g_keep_text, "The desktop now runs at %lu Hz."
                              "\n\nKeep this refresh rate? It goes back to %lu Hz in 15 "
                              "seconds if you do nothing.", j->dm.dmDisplayFrequency,
                              j->old.dmDisplayFrequency);
                    g_keep_text[sizeof g_keep_text - 1] = 0;
                    g_keep_back = "&Revert (%d)";
                    keep = (int)DialogBoxIndirectParamA(
                        g_hi, dlg_template(tmpl, 256, WS_POPUP | WS_CAPTION | DS_MODALFRAME |
                                           DS_CENTER, WS_EX_TOPMOST, 280, 100,
                                           APP_TITLE " - keep this refresh rate?"),
                        g_main, KeepProc, 0);
                    if (keep != IDOK) {
                        DEVMODEA back = j->old;
                        DISPJOB nj;
                        memset(&nj, 0, sizeof nj);
                        nj.want_refresh = 1;
                        nj.revert = 1;
                        nj.dm = back;
                        nj.old = j->dm;
                        nj.want_2d_mask = j->want_2d_mask;
                        nj.want_2d_flags = j->want_2d_flags;
                        g_job = nj;
                        summary("  The refresh rate was not kept - putting %lu Hz back.",
                                back.dmDisplayFrequency);
                        disp_start();
                        return;
                    }
                    summary("  Kept %u Hz.", want);
                }
            } else {
                summary("  [FAILED] desktop refresh %u Hz: ChangeDisplaySettingsEx said %ld; "
                        "read back current %lu Hz, saved %lu Hz, driver %u Hz", want,
                        (long)j->cds, j->cur_hz, j->reg_hz, j->info_hz);
            }
        } else if (j->want_bounce) {
            int back = j->cur_w == j->dm.dmPelsWidth && j->cur_h == j->dm.dmPelsHeight &&
                       j->cur_bpp == j->dm.dmBitsPerPel && j->cur_hz == j->dm.dmDisplayFrequency;
            if (j->cds != DISP_CHANGE_SUCCESSFUL)
                summary("  [NOT APPLIED] the switch to %lux%lu %lu-bit %lu Hz failed "
                        "(ChangeDisplaySettingsEx %ld) - the display was not changed",
                        j->alt.dmPelsWidth, j->alt.dmPelsHeight, j->alt.dmBitsPerPel,
                        j->alt.dmDisplayFrequency, (long)j->cds);
            else if (!j->paced2)
                summary("  [WARN] the display is still at %lux%lu %lu-bit %lu Hz: the pace gate "
                        "said \"%s\" on the way back. Close the panel and Windows puts the "
                        "desktop back (paced).", j->alt.dmPelsWidth, j->alt.dmPelsHeight,
                        j->alt.dmBitsPerPel, j->alt.dmDisplayFrequency, j->why);
            else if (j->cds2 != DISP_CHANGE_SUCCESSFUL || !back)
                summary("  [FAILED] the switch back to %lux%lu %lu-bit %lu Hz said %ld; the "
                        "desktop reads %lux%lu %lu-bit %lu Hz now", j->dm.dmPelsWidth,
                        j->dm.dmPelsHeight, j->dm.dmBitsPerPel, j->dm.dmDisplayFrequency,
                        (long)j->cds2, j->cur_w, j->cur_h, j->cur_bpp, j->cur_hz);
            else
                summary("  [OK] display passed through %lu-bit %lu Hz and is back at %lux%lu "
                        "%lu-bit %lu Hz (paced, read back)", j->alt.dmBitsPerPel,
                        j->alt.dmDisplayFrequency, j->cur_w, j->cur_h, j->cur_bpp, j->cur_hz);
        }
        if (j->paced && j->want_2d_mask) {
            if (!j->have2d) {
                summary("  [UNCONFIRMED] the display driver does not report its 2D state - the "
                        "switches are stored but the panel cannot see them take effect");
            } else if (!(j->flags2d & VCR_2DS_F_ENGINE)) {
                summary("  [UNCONFIRMED] the 2D engine is not running on this display mode "
                        "(software drawing): the switches are stored and apply when it runs");
            } else if ((j->flags2d & j->want_2d_mask) == (j->want_2d_flags & j->want_2d_mask)) {
                summary("  [OK] the driver now reports text %s%s%s", (j->flags2d & VCR_2DS_F_TEXT)
                        ? "ON" : "off", j->size2d >= (int)sizeof(vcr_2d_stats)
                        ? ((j->flags2d & VCR_2DS_F_PAT) ? ", patterns ON" : ", patterns off") : "",
                        j->size2d >= (int)sizeof(vcr_2d_stats)
                        ? ((j->flags2d & VCR_2DS_F_LINE) ? ", lines ON" : ", lines off") : "");
            } else {
                summary("  [NOT CONFIRMED] the driver still reports 2D flags 0x%x (wanted 0x%x "
                        "of 0x%x): the new display surface did not pick them up - they take "
                        "effect at the next mode change (a game's) or boot", j->flags2d,
                        j->want_2d_flags, j->want_2d_mask);
            }
        }
    }
    g_busy = 0;
    reload();
    show_summary();
    if (g_close_after)
        EndDialog(g_main, IDOK);
}

/* ---- the graphics clock: set it, and put an overclock back unless it is kept ----------- */
typedef struct {
    ULONG    op;                /* VCR_CLOCK_OP_SET or VCR_CLOCK_OP_RESTORE */
    unsigned target_khz;        /* SET: what was asked */
    unsigned prev_khz;          /* the clock before this change */
    int      prev_stock;        /* ... and it was the VBIOS's own word: back = RESTORE */
    int      revert;            /* this job puts back an overclock nobody kept */
    int      answered;          /* the driver answered with a whole vcr_clock_res */
    vcr_clock_res res;
} CLOCKJOB;
static CLOCKJOB g_cjob;

static DWORD WINAPI clock_worker(LPVOID arg)
{
    CLOCKJOB *j = (CLOCKJOB *)arg;
    j->answered = clock_call(j->op, j->target_khz, &j->res);
    PostMessageA(g_main, WM_APP_CLOCKDONE, 0, (LPARAM)j);
    return 0;
}

static void clock_start(ULONG op, unsigned khz, int revert)
{
    HANDLE t;
    memset(&g_cjob, 0, sizeof g_cjob);
    g_cjob.op = op;
    g_cjob.target_khz = khz;
    g_cjob.revert = revert;
    g_cjob.prev_khz = G.clk.cur_khz;
    g_cjob.prev_stock = G.clk.cur_pll[0] == G.clk.boot_pll[0];
    ctl_log("clock: %s %u kHz requested (now %u kHz%s)", op == VCR_CLOCK_OP_RESTORE ? "restore"
            : revert ? "put back" : "set", op == VCR_CLOCK_OP_RESTORE ? G.clk.boot_khz : khz,
            G.clk.cur_khz, g_cjob.prev_stock ? ", stock" : "");
    g_busy = 1;
    ui_update_buttons();
    clk_update_ui();
    ui_set_status(revert ? "Putting the clock back..." : "Setting the clock...");
    t = CreateThread(NULL, 0, clock_worker, &g_cjob, 0, NULL);
    if (t) {
        CloseHandle(t);
        return;
    }
    g_busy = 0;
    clk_msg(COL_RED, "Could not start the change (error %lu) - nothing was written",
            GetLastError());
    ui_update_buttons();
    clk_update_ui();
}

static void on_clock_done(const CLOCKJOB *jp)
{
    static WORD tmpl[256] __attribute__((aligned(4)));
    CLOCKJOB j = *jp;                   /* a put-back reuses g_cjob */
    char now[24], was[24], why[200];
    DWORD pk = 0;
    g_busy = 0;
    stack_live();                       /* the post-condition: every chip read back */
    mhz_text(j.answered ? j.res.cur_khz : G.clk.cur_khz, now, sizeof now);
    mhz_text(j.prev_khz, was, sizeof was);
    if (!j.answered) {
        clk_msg(COL_RED, "The display driver did not answer - nothing changed (a vcr-kmd older "
                "than the live clock?)");
    } else if (j.res.result != VCR_CLOCK_R_OK) {
        clk_msg(COL_RED, "Not set: %s. The card reads %s.", clk_result_text(j.res.result), now);
    } else if (j.revert) {
        clk_msg(COL_ORANGE, "Not kept - put back to %s (read back from the card).", now);
    } else {
        if (ctl_clock_confirm(j.res.cur_khz, j.res.boot_khz)) {
            int keep;
            clk_update_ui();            /* the panel behind the question shows the new clock */
            InvalidateRect(g_header, NULL, FALSE);
            UpdateWindow(g_main);
            _snprintf(g_keep_text, sizeof g_keep_text, "The graphics clock is now %s (it was %s)."
                      "\n\nLook at the screen: sparkles, garbage or flicker mean it is too fast. "
                      "Keep this clock? It goes back to %s in 15 seconds if you do nothing.",
                      now, was, was);
            g_keep_text[sizeof g_keep_text - 1] = 0;
            g_keep_back = "&Go back (%d)";
            keep = (int)DialogBoxIndirectParamA(
                g_hi, dlg_template(tmpl, 256, WS_POPUP | WS_CAPTION | DS_MODALFRAME | DS_CENTER,
                                   WS_EX_TOPMOST, 290, 110, APP_TITLE " - keep this clock?"),
                g_main, KeepProc, 0);
            g_keep_back = "&Revert (%d)";
            if (keep != IDOK) {
                clk_msg(COL_ORANGE, "Not kept - putting %s back...", was);
                clock_start(j.prev_stock ? VCR_CLOCK_OP_RESTORE : VCR_CLOCK_OP_SET, j.prev_khz, 1);
                return;
            }
        }
        clk_msg(COL_GREEN, "Set: chip 0 runs at %s now (read back %08x). The other chips get it "
                "when the next game starts.", now, j.res.cur_pll[0]);
        if (clk_persist_on(&pk)) {
            if (clk_persist_write(j.res.cur_khz, why, sizeof why))
                scat(g_clk_msgtext, sizeof g_clk_msgtext, " Saved for the next Windows start.");
            else
                scat(g_clk_msgtext, sizeof g_clk_msgtext, " NOT saved for restarts: %s.", why);
        }
    }
    g_clk_pend_khz = 0;                 /* the slider follows the card again */
    ui_update_buttons();
    if (g_clk_bar) {
        int pos = (int)((G.clk.cur_khz + 500) / 1000);
        SendMessageA(g_clk_bar, TBM_SETPOS, TRUE, pos < CTL_CLK_MIN_MHZ ? CTL_CLK_MIN_MHZ
                                                  : pos > CTL_CLK_MAX_MHZ ? CTL_CLK_MAX_MHZ : pos);
    }
    clk_update_ui();
    InvalidateRect(g_header, NULL, FALSE);
}

/* ---- the page procedure ------------------------------------------------------------ */
static ROWSTATE *row_by_ctl(int id)
{
    int idx;
    if (id < IDC_ROW_BASE)
        return NULL;
    idx = (id - IDC_ROW_BASE) / 4;
    return idx < NR ? &R[idx] : NULL;
}

static INT_PTR CALLBACK PageProc(HWND h, UINT m, WPARAM wp, LPARAM lp)
{
    switch (m) {
    case WM_INITDIALOG:
        return FALSE;
    case WM_VSCROLL: {
        int i = page_index(h), pos, view = g_pagerc.bottom - g_pagerc.top;
        if (i < 0 || lp)                        /* lp: a child control's own scroll */
            return FALSE;
        pos = g_page_y[i];
        switch (LOWORD(wp)) {
        case SB_LINEUP:        pos -= 24; break;
        case SB_LINEDOWN:      pos += 24; break;
        case SB_PAGEUP:        pos -= view - 24; break;
        case SB_PAGEDOWN:      pos += view - 24; break;
        case SB_THUMBTRACK:
        case SB_THUMBPOSITION: pos = HIWORD(wp); break;
        case SB_TOP:           pos = 0; break;
        case SB_BOTTOM:        pos = g_page_h[i]; break;
        }
        page_scroll_to(h, pos);
        return TRUE;
    }
    case WM_MOUSEWHEEL: {
        int i = page_index(h);
        if (i >= 0)
            page_scroll_to(h, g_page_y[i] - GET_WHEEL_DELTA_WPARAM(wp) * 48 / WHEEL_DELTA);
        return TRUE;
    }
    case WM_CTLCOLORSTATIC: {
        int i;
        for (i = 0; i < g_ncs; i++)
            if (g_cs[i].h == (HWND)lp && g_cs[i].color != COL_NONE) {
                SetTextColor((HDC)wp, col_ref(g_cs[i].color));
                SetBkMode((HDC)wp, TRANSPARENT);
                if (G.themed)
                    return (INT_PTR)GetStockObject(NULL_BRUSH);
                SetBkColor((HDC)wp, GetSysColor(COLOR_BTNFACE));
                return (INT_PTR)GetSysColorBrush(COLOR_BTNFACE);
            }
        return FALSE;
    }
    case WM_NOTIFY: {
        NMHDR *n = (NMHDR *)lp;
        if (n->idFrom == IDC_AA_LIST && n->code == NM_CUSTOMDRAW) {
            NMLVCUSTOMDRAW *cd = (NMLVCUSTOMDRAW *)lp;
            if (cd->nmcd.dwDrawStage == CDDS_PREPAINT) {
                SetWindowLongPtrA(h, DWLP_MSGRESULT, CDRF_NOTIFYITEMDRAW);
                return TRUE;
            }
            if (cd->nmcd.dwDrawStage == CDDS_ITEMPREPAINT) {
                switch ((int)cd->nmcd.lItemlParam) {
                case CTL_AA_VALIDATED:    cd->clrText = g_dark ? RGB(110, 230, 110) : RGB(16, 124, 16); break;
                case CTL_AA_UNTESTED:     cd->clrText = GetSysColor(COLOR_WINDOWTEXT); break;
                case CTL_AA_EXPERIMENTAL: cd->clrText = g_dark ? RGB(255, 180, 70) : RGB(176, 88, 0); break;
                default:                  cd->clrText = GetSysColor(COLOR_GRAYTEXT); break;
                }
                SetWindowLongPtrA(h, DWLP_MSGRESULT, CDRF_DODEFAULT);
                return TRUE;
            }
        }
        return FALSE;
    }
    case WM_HSCROLL: {
        ROWSTATE *s;
        if (lp && (HWND)lp == g_clk_bar) {
            g_clk_pend_khz = (unsigned)SendMessageA(g_clk_bar, TBM_GETPOS, 0, 0) * 1000u;
            g_clk_pend_stock = 0;
            clk_update_ui();
            return TRUE;
        }
        s = row_by_ctl(GetDlgCtrlID((HWND)lp));
        if (s && (s->row->kind == CTL_K_FLOAT || s->row->kind == CTL_K_V_GAMMA)) {
            int pos = (int)SendMessageA(s->hctl, TBM_GETPOS, 0, 0);
            char b[16];
            const char *v;
            float f = pos / 100.0f;
            float_label(s, pos);
            if (s->row->kind == CTL_K_V_GAMMA) {
                _snprintf(b, sizeof b, "%.2f", f);
                b[sizeof b - 1] = 0;
                set_pend(s, b);
            } else {
                v = ctl_float_value(f, s->row->fdef, b);
                set_pend(s, v);
            }
            ui_update_buttons();
        }
        return FALSE;
    }
    case WM_COMMAND: {
        int id = LOWORD(wp), code = HIWORD(wp);
        ROWSTATE *s = row_by_ctl(id);
        if (s && code == CBN_SELCHANGE) {
            int sel = (int)SendMessageA(s->hctl, CB_GETCURSEL, 0, 0);
            int k = sel >= 0 ? (int)SendMessageA(s->hctl, CB_GETITEMDATA, sel, 0) : -1;
            if (k >= 0 && k < s->nitems) {
                const char *v = s->iabsent[k] ? NULL : s->ival[k];
                int exp = 0;
                if (s->row->kind == CTL_K_AA && v && ctl_aa_is_aa(atol(v)) &&
                    !(s->present && streq(v, s->cur)))
                    exp = 1;
                if (s->row->id == CTL_ID_V_SLIAA && v && atol(v) >= 6)
                    exp = 1;
                /* 2.4.1: a new AA quality value arms a never-run AA path - the same
                 * confirmation as an AA mode (removing one never asks) */
                if (ctl_aa_quality_needs_consent(s->row, s->present, s->cur, v))
                    exp = 1;
                if (exp && !g_aa_confirmed) {
                    if (!aa_confirm(GetParent(h))) {
                        combo_select_pending(s);
                        return TRUE;
                    }
                    g_aa_confirmed = 1;
                }
                set_pend(s, v);
                ui_update_buttons();
            }
            return TRUE;
        }
        if (s && code == BN_CLICKED && s->row->kind == CTL_K_CHECK) {
            int on = IsDlgButtonChecked(h, id) == BST_CHECKED;
            int ci = ctl_check_index(s->row->choices);
            set_pend(s, s->row->choices[on ? ci : 1 - ci].value);
            ui_update_buttons();
            return TRUE;
        }
        if (s && code == EN_CHANGE && s->row->kind == CTL_K_V_INT) {
            char b[32];
            GetWindowTextA(s->hctl, b, sizeof b);
            if (!(s->pend_present && strcmp(b, s->pend) == 0)) {     /* a real edit only */
                set_pend(s, b);
                ui_update_buttons();
            }
            return TRUE;
        }
        switch (id) {
        case IDC_P_QUALITY:  preset_apply(CTL_PRESET_QUALITY); return TRUE;
        case IDC_P_SPEED:    preset_apply(CTL_PRESET_SPEED); return TRUE;
        case IDC_P_DEFAULTS: preset_apply(CTL_PRESET_DEFAULTS); return TRUE;
        case IDC_AA_ALLOW: {
            ROWSTATE *aa = rs_by_id(CTL_ID_AA);
            int on = IsDlgButtonChecked(h, IDC_AA_ALLOW) == BST_CHECKED;
            if (on && !g_allow_exp) {
                if (!g_aa_confirmed && !aa_confirm(GetParent(h))) {
                    CheckDlgButton(h, IDC_AA_ALLOW, BST_UNCHECKED);
                    return TRUE;
                }
                g_aa_confirmed = 1;
                g_allow_exp = 1;
            } else if (!on && g_allow_exp) {
                g_allow_exp = 0;
                /* AA no longer allowed: any AA choice goes back to SLI (disarms on Apply) */
                if (aa && aa->pend_present && ctl_aa_is_aa(atol(aa->pend))) {
                    char v[8];
                    _snprintf(v, sizeof v, "%ld", ctl_aa_sli_value(G.nchips));
                    set_pend(aa, v);
                }
            }
            if (aa && aa->hctl)
                aa_fill_combo(aa);
            aa_quality_refresh(!g_allow_exp);   /* 2.4.1: listed while ticked */
            ui_update_buttons();
            return TRUE;
        }
        case IDC_AA_DISARM: {
            char why[160], gone[600], left[600], bad[600], msg[2400];
            int ok = write_value(HKEY_LOCAL_MACHINE, CTL_KEY_DIAG, "SliAA", NULL, 1, why,
                                 sizeof why);
            gone[0] = left[0] = bad[0] = msg[0] = 0;
            if (ok)
                ctl_log("Diag\\SliAA deleted (Disarm AA now) - read back absent");
            else {
                ctl_log("Disarm AA FAILED: %s", why);
                scat(bad, sizeof bad, "Diag\\SliAA: %s. ", why);
            }
            /* 2.4.1: the anti-aliasing quality values go too - left in a Glide key
             * they would act again with the next AA mode */
            aa_quality_disarm(gone, sizeof gone, left, sizeof left, bad, sizeof bad);
            if (ok)
                scat(msg, sizeof msg, "The kernel's AA switch is off (Diag\\SliAA deleted and "
                     "read back absent). Every anti-aliasing request is refused before the "
                     "driver writes anything; a game set to AA fails to open instead.");
            if (gone[0])
                scat(msg, sizeof msg, "%sRemoved the anti-aliasing quality settings too (each "
                     "read back absent): %s - left in place they would act again with the "
                     "next anti-aliasing mode.", msg[0] ? "\r\n\r\n" : "", gone);
            if (left[0])
                scat(msg, sizeof msg, "%sStill set in the environment, which Glide reads first "
                     "(not changed here - remove it on the Advanced tab): %s.",
                     msg[0] ? "\r\n\r\n" : "", left);
            if (bad[0])
                scat(msg, sizeof msg, "%sNOT DONE: %s", msg[0] ? "\r\n\r\n" : "", bad);
            MessageBoxA(GetParent(h), msg[0] ? msg : "Nothing was armed.",
                        bad[0] ? APP_TITLE " - could not disarm everything" : APP_TITLE,
                        MB_OK | (bad[0] ? MB_ICONERROR : left[0] ? MB_ICONWARNING
                                                                 : MB_ICONINFORMATION));
            PostMessageA(g_main, WM_APP_REBUILD, 1, 0);
            return TRUE;
        }
        case IDC_AA_SCAN: {
            char list[4096], msg[4400];
            int ung = 0;
            HCURSOR old = SetCursor(LoadCursor(NULL, IDC_WAIT));
            scan_glide_dirs(list, sizeof list, &ung);
            SetCursor(old);
            _snprintf(msg, sizeof msg, "Glide DLLs without our SLI/AA guard (system folder, "
                      "C:\\Games\\*, D:\\Games\\*):\r\n\r\n%s", list);
            msg[sizeof msg - 1] = 0;
            MessageBoxA(GetParent(h), msg, APP_TITLE, MB_OK |
                        (ung ? MB_ICONWARNING : MB_ICONINFORMATION));
            return TRUE;
        }
        case IDC_DISP_PROPS:
            WinExec("control.exe desk.cpl,,3", SW_SHOWNORMAL);
            return TRUE;
        case IDC_CLK_P_STOCK:
        case IDC_CLK_P_150:
        case IDC_CLK_P_175:
        case IDC_CLK_P_183: {
            int mhz = id == IDC_CLK_P_150 ? 150 : id == IDC_CLK_P_175 ? 175 : 183;
            g_clk_pend_stock = id == IDC_CLK_P_STOCK;
            g_clk_pend_khz = g_clk_pend_stock ? G.clk.boot_khz : (unsigned)mhz * 1000u;
            if (g_clk_bar)
                SendMessageA(g_clk_bar, TBM_SETPOS, TRUE, g_clk_pend_stock
                             ? (LPARAM)((G.clk.boot_khz + 500) / 1000) : (LPARAM)mhz);
            clk_update_ui();
            return TRUE;
        }
        case IDC_CLK_SET:
            if (g_busy || !G.have_clock)
                return TRUE;
            if (g_clk_pend_stock)
                clock_start(VCR_CLOCK_OP_RESTORE, G.clk.boot_khz, 0);
            else if (ctl_clock_mhz_ok((long)(g_clk_pend_khz / 1000)))
                clock_start(VCR_CLOCK_OP_SET, g_clk_pend_khz, 0);
            return TRUE;
        case IDC_CLK_PERSIST: {
            char why[200];
            int on = IsDlgButtonChecked(h, IDC_CLK_PERSIST) == BST_CHECKED;
            if (on && !clk_persist_write(G.clk.cur_khz, why, sizeof why)) {
                CheckDlgButton(h, IDC_CLK_PERSIST, BST_UNCHECKED);
                clk_msg(COL_RED, "Not turned on: %s.", why);
            } else if (on) {
                char m[24];
                mhz_text(G.clk.cur_khz, m, sizeof m);
                clk_msg(COL_GREEN, "Windows will start at %s again - after a clean shutdown only. "
                        "A clock you set later is saved too.", m);
            } else if (!clk_persist_clear(why, sizeof why)) {
                CheckDlgButton(h, IDC_CLK_PERSIST, BST_CHECKED);
                clk_msg(COL_RED, "Not turned off: %s.", why);
            } else {
                /* the last logon's note answered a question nobody asks any more */
                reg_del_value(HKEY_LOCAL_MACHINE, CTL_KEY_PANEL, "StartupClockLast");
                clk_msg(COL_NONE, "Off: every power-on starts at the stock clock.");
            }
            clk_update_ui();
            return TRUE;
        }
        case IDC_RM_OVERRIDE:
            g_rm_overrides = IsDlgButtonChecked(h, IDC_RM_OVERRIDE) == BST_CHECKED;
            ui_update_buttons();
            return TRUE;
        }
        return FALSE;
    }
    }
    return FALSE;
}

/* ---- the header ------------------------------------------------------------------------- */
static void header_draw(DRAWITEMSTRUCT *d)
{
    RECT rc = d->rcItem, band;
    HDC dc = d->hDC;
    int i, w = rc.right - rc.left, hgt = rc.bottom - rc.top;
    char title[160], sub[300], stat[400];
    int armed = G.lane == CTL_LANE_VCR && G.sliaa_present && G.sliaa;
    for (i = 0; i < 64; i++) {                          /* navy -> purple */
        int r = 16 + (58 - 16) * i / 63, g = 22 + (26 - 22) * i / 63, b = 48 + (92 - 48) * i / 63;
        HBRUSH br = CreateSolidBrush(RGB(r, g, b));
        band.left = rc.left + w * i / 64;
        band.right = rc.left + w * (i + 1) / 64;
        band.top = rc.top;
        band.bottom = rc.bottom - 3;
        FillRect(dc, &band, br);
        DeleteObject(br);
    }
    band = rc;
    band.top = rc.bottom - 3;
    {
        HBRUSH br = CreateSolidBrush(armed ? RGB(220, 40, 40) : RGB(242, 140, 40));
        FillRect(dc, &band, br);
        DeleteObject(br);
    }
    if (g_icon)
        DrawIconEx(dc, rc.left + 14, rc.top + (hgt - 48) / 2, g_icon, 48, 48, 0, NULL, DI_NORMAL);
    SetBkMode(dc, TRANSPARENT);
    if (G.lane == CTL_LANE_VCR) {
        unsigned mb = G.info.fb_per_chip >> 20, n = G.info.nchips;
        _snprintf(title, sizeof title, "%s", ctl_card_name(G.info.device, n));
        _snprintf(sub, sizeof sub, "%u x %s, %u MB each = %u MB%s  -  our stack: vcr-kmd, h5 "
                  "Glide, MesaFX OpenGL", n, G.info.device == 9 ? "VSA-100" : "chip", mb,
                  mb * n, (G.info.device == 9 && n == 4) ? (mb >= 64 ? " (the 256 MB VBIOS mode)"
                                                                     : " (the 128 MB VBIOS mode)")
                                                         : "");
        _snprintf(stat, sizeof stat, "Desktop %lux%lu %lu-bit @ %lu Hz    SLI: %s    AA: %s",
                  G.cur.dmPelsWidth, G.cur.dmPelsHeight, G.cur.dmBitsPerPel,
                  G.cur.dmDisplayFrequency,
                  G.info.sli_chips ? "active" : (G.have_dd && G.dd[1]) ? "Glide running" : "idle",
                  armed ? "EXPERIMENTAL AA ARMED" : "off (kernel switch safe)");
        if (G.have_clock) {
            char m[24];
            mhz_text(G.clk.cur_khz, m, sizeof m);
            scat(stat, sizeof stat, "    Clock: %s%s", m,
                 G.clk.cur_pll[0] == G.clk.boot_pll[0] ? " (stock)" : "");
        }
    } else if (G.lane == CTL_LANE_VINTAGE) {
        _snprintf(title, sizeof title, "%s", G.adapter[0] ? G.adapter : "3dfx");
        _snprintf(sub, sizeof sub, "vintage 3dfxvs driver%s", G.forced ? " (lane forced)" : "");
        _snprintf(stat, sizeof stat, "Desktop %lux%lu %lu-bit @ %lu Hz", G.cur.dmPelsWidth,
                  G.cur.dmPelsHeight, G.cur.dmBitsPerPel, G.cur.dmDisplayFrequency);
    } else {
        scpy(title, "No 3dfx driver active", sizeof title);
        _snprintf(sub, sizeof sub, "display: %s", G.adapter[0] ? G.adapter : "unknown");
        stat[0] = 0;
    }
    title[sizeof title - 1] = sub[sizeof sub - 1] = stat[sizeof stat - 1] = 0;
    band = rc;
    band.left += 76;
    band.top += 7;
    SelectObject(dc, g_big);
    SetTextColor(dc, RGB(255, 255, 255));
    DrawTextA(dc, title, -1, &band, DT_LEFT | DT_TOP | DT_SINGLELINE | DT_NOPREFIX);
    band.top += 27;
    SelectObject(dc, g_font);
    SetTextColor(dc, RGB(200, 205, 230));
    DrawTextA(dc, sub, -1, &band, DT_LEFT | DT_TOP | DT_SINGLELINE | DT_NOPREFIX | DT_END_ELLIPSIS);
    band.top += 17;
    SelectObject(dc, g_bold);
    SetTextColor(dc, armed ? RGB(255, 120, 110) : RGB(255, 200, 120));
    DrawTextA(dc, stat, -1, &band, DT_LEFT | DT_TOP | DT_SINGLELINE | DT_NOPREFIX | DT_END_ELLIPSIS);
    {
        RECT vr = rc;
        vr.right -= 10;
        vr.top += 10;
        SelectObject(dc, g_small);
        SetTextColor(dc, RGB(160, 165, 200));
        DrawTextA(dc, "v" CTL_VERSION, -1, &vr, DT_RIGHT | DT_TOP | DT_SINGLELINE);
    }
}

/* ---- the main dialog --------------------------------------------------------------------- */
#define MAIN_W 660
#define MAIN_H 540
#define HEAD_H 76

static void tab_show(int sel)
{
    int i;
    for (i = 0; i < g_ntabs; i++)
        ShowWindow(g_page[i], i == sel ? SW_SHOW : SW_HIDE);
}

static INT_PTR CALLBACK MainProc(HWND h, UINT m, WPARAM wp, LPARAM lp)
{
    switch (m) {
    case WM_INITDIALOG: {
        RECT rc = { 0, 0, MAIN_W, MAIN_H };
        static const char *const names[CTL_NTABS] = { "Overview", "3D && Glide",
                                                      "Anti-aliasing && SLI", "OpenGL",
                                                      "Display && 2D", "Clock", "Advanced" };
        TCITEMA ti;
        int t, i;
        g_main = h;
        AdjustWindowRectEx(&rc, GetWindowLongA(h, GWL_STYLE), FALSE, GetWindowLongA(h, GWL_EXSTYLE));
        SetWindowPos(h, NULL, 0, 0, rc.right - rc.left, rc.bottom - rc.top, SWP_NOMOVE |
                     SWP_NOZORDER);
        {
            RECT wr, wa;
            GetWindowRect(h, &wr);
            int x, y;
            SystemParametersInfoA(SPI_GETWORKAREA, 0, &wa, 0);
            /* centred; on a desktop smaller than the panel, its caption stays on screen */
            x = wa.left + ((wa.right - wa.left) - (wr.right - wr.left)) / 2;
            y = wa.top + ((wa.bottom - wa.top) - (wr.bottom - wr.top)) / 2;
            SetWindowPos(h, NULL, x > wa.left ? x : wa.left, y > wa.top ? y : wa.top, 0, 0,
                         SWP_NOSIZE | SWP_NOZORDER);
        }
        SendMessageA(h, WM_SETICON, ICON_BIG, (LPARAM)g_icon);
        SendMessageA(h, WM_SETICON, ICON_SMALL, (LPARAM)g_icon_small);
        g_header = mk(h, "STATIC", "", SS_OWNERDRAW, 0, 0, MAIN_W, HEAD_H, IDC_HEADER, NULL);
        g_tab = mk(h, WC_TABCONTROLA, "", WS_TABSTOP | WS_CLIPSIBLINGS, 10, HEAD_H + 8,
                   MAIN_W - 20, MAIN_H - HEAD_H - 56, IDC_TAB, NULL);
        g_tip = CreateWindowExA(WS_EX_TOPMOST, TOOLTIPS_CLASSA, NULL, WS_POPUP | TTS_ALWAYSTIP |
                                TTS_NOPREFIX, 0, 0, 0, 0, h, NULL, g_hi, NULL);
        SendMessageA(g_tip, TTM_SETMAXTIPWIDTH, 0, 380);
        SendMessageA(g_tip, TTM_SETDELAYTIME, TTDT_AUTOPOP, 30000);
        g_ntabs = 0;
        for (t = 0; t < CTL_NTABS; t++) {
            int has = t == CTL_TAB_OVERVIEW || t == CTL_TAB_ADV ||
                      (t == CTL_TAB_CLOCK && G.lane == CTL_LANE_VCR && G.have_clock);
            for (i = 0; i < NR && !has; i++)
                if (R[i].row->tab == t)
                    has = 1;
            if (!has)
                continue;
            memset(&ti, 0, sizeof ti);
            ti.mask = TCIF_TEXT;
            ti.pszText = (LPSTR)names[t];
            SendMessageA(g_tab, TCM_INSERTITEMA, g_ntabs, (LPARAM)&ti);
            g_tabmap[g_ntabs++] = t;
        }
        GetWindowRect(g_tab, &g_pagerc);
        MapWindowPoints(NULL, h, (POINT *)&g_pagerc, 2);
        TabCtrl_AdjustRect(g_tab, FALSE, &g_pagerc);
        mk(h, "BUTTON", "Restore defaults", BS_PUSHBUTTON | WS_TABSTOP, 10, MAIN_H - 38, 130, 26,
           IDC_DEFAULTS, NULL);
        g_status = mk(h, "STATIC", "", SS_LEFT | SS_NOPREFIX | SS_ENDELLIPSIS, 150, MAIN_H - 32,
                      MAIN_W - 150 - 330, 16, IDC_STATUS, g_small);
        mk(h, "BUTTON", "OK", BS_DEFPUSHBUTTON | WS_TABSTOP, MAIN_W - 320, MAIN_H - 38, 96, 26,
           IDC_OK, NULL);
        mk(h, "BUTTON", "Cancel", BS_PUSHBUTTON | WS_TABSTOP, MAIN_W - 216, MAIN_H - 38, 96, 26,
           IDC_CANCEL, NULL);
        mk(h, "BUTTON", "&Apply", BS_PUSHBUTTON | WS_TABSTOP, MAIN_W - 112, MAIN_H - 38, 96, 26,
           IDC_APPLY, NULL);
        tip_add(h, GetDlgItem(h, IDC_DEFAULTS), "Fill every tab with the driver's own defaults "
                "(every value the panel manages removed). Nothing is written until Apply.");
        TabCtrl_SetCurSel(g_tab, 0);
        pages_build();
        SetTimer(h, TIMER_LIVE, 2000, NULL);
        ctl_log("panel %s started: lane %s, %s, Glide key HKLM\\%s", CTL_VERSION,
                G.lane == CTL_LANE_VCR ? "vcr-kmd" : G.lane == CTL_LANE_VINTAGE ? "vintage" : "none",
                G.adapter, G.glide_key);
        return TRUE;
    }
    case WM_DRAWITEM:
        if (wp == IDC_HEADER) {
            header_draw((DRAWITEMSTRUCT *)lp);
            return TRUE;
        }
        return FALSE;
    case WM_NOTIFY: {
        NMHDR *n = (NMHDR *)lp;
        if (n->idFrom == IDC_TAB && n->code == TCN_SELCHANGE)
            tab_show(TabCtrl_GetCurSel(g_tab));
        return FALSE;
    }
    case WM_TIMER:
        /* live status only while the panel is in front: no driver escapes at all
         * while a fullscreen game (or anything else) has the foreground */
        if (wp == TIMER_LIVE && !g_busy && G.lane == CTL_LANE_VCR &&
            GetForegroundWindow() == h) {
            char b[600];
            unsigned sli = G.info.sli_chips;
            ULONG ex = G.dd[1];
            DWORD hz = G.cur.dmDisplayFrequency;
            vcr_u32 clk = G.clk.cur_pll[0];
            stack_live();
            if (sli != G.info.sli_chips || ex != G.dd[1] || hz != G.cur.dmDisplayFrequency ||
                clk != G.clk.cur_pll[0])
                InvalidateRect(g_header, NULL, FALSE);
            clk_update_ui();
            if (g_aa_live) {
                char old[600];
                aa_live_text(b, sizeof b);
                GetWindowTextA(g_aa_live, old, sizeof old);
                if (strcmp(old, b) != 0) {
                    RECT rc;
                    SetWindowTextA(g_aa_live, b);
                    set_col(g_aa_live, G.sliaa_present && G.sliaa ? COL_RED : COL_GRAY);
                    GetWindowRect(g_aa_live, &rc);
                    MapWindowPoints(NULL, GetParent(g_aa_live), (POINT *)&rc, 2);
                    InvalidateRect(GetParent(g_aa_live), &rc, TRUE);
                }
            }
        }
        return TRUE;
    case WM_APP_DISPDONE:
        on_disp_done(wp, (DISPJOB *)lp);
        return TRUE;
    case WM_APP_CLOCKDONE:
        on_clock_done((const CLOCKJOB *)lp);
        return TRUE;
    case WM_APP_REBUILD:
        if (wp) {
            reload();
        } else {
            pages_build();
        }
        return TRUE;
    case WM_COMMAND:
        switch (LOWORD(wp)) {
        case IDC_APPLY:
            if (!g_busy && any_changed())
                apply_all();
            return TRUE;
        case IDC_OK:
            if (g_busy)
                return TRUE;
            if (any_changed()) {
                g_close_after = 1;
                apply_all();
            } else {
                EndDialog(h, IDOK);
            }
            return TRUE;
        case IDC_CANCEL:
        case IDCANCEL:
            if (!g_busy)
                EndDialog(h, IDCANCEL);
            return TRUE;
        case IDC_DEFAULTS:
            if (MessageBoxA(h, "Fill every tab with the driver's defaults? Every value this "
                            "panel manages will be removed when you press Apply (the desktop "
                            "refresh rate and the graphics clock are left alone - the Clock "
                            "tab's Stock button puts the clock back).", APP_TITLE,
                            MB_YESNO | MB_ICONQUESTION) == IDYES)
                preset_apply(CTL_PRESET_DEFAULTS);
            return TRUE;
        }
        return FALSE;
    case WM_CLOSE:
        if (!g_busy)
            EndDialog(h, IDCANCEL);
        return TRUE;
    case WM_DESTROY:
        KillTimer(h, TIMER_LIVE);
        return FALSE;
    }
    return FALSE;
}

/* ---- /report --------------------------------------------------------------------------- */
/* 2.4.0 (audit finding: 2.3.0's capability verdicts reached neither /report nor a row;
 * r10 section 8 - the agent reads /report, push_3dfxctl.py --report): one image's
 * capability list, wrapped. "(none declared ...)" for an image without its reader's
 * list - an older build or not ours: nothing can be said of its values; OVERFLOW when
 * the list was larger than the panel's (what fit is shown and judged; a value beyond
 * it is not offered). */
static void report_caps(FILE *f, const char *caps, int ncaps, int reader)
{
    const char *p;
    int n = 0, col;
    unsigned long bytes = 0;
    if (!caps[0] && ncaps >= 0) {
        fprintf(f, "  caps: (none declared - %s)\n", reader == CTL_RD_GLIDE
                ? "a Glide older than its capability table, or not ours"
                : "an OpenGL driver older than ICD 0.1.93, or not ours");
        return;
    }
    for (p = caps; *p; p += strlen(p) + 1) {
        n++;
        bytes += (unsigned long)strlen(p) + 1;
    }
    col = fprintf(f, "  caps: %d marker(s), %lu of the panel's %u bytes%s%s:", n, bytes,
                  (unsigned)CTL_CAPS_MAX, ctl_caps_listed(caps, reader) ? ""
                  : " (no capability-list header)", ncaps < 0 ? " - OVERFLOW: the image holds "
                  "more, and a value beyond these is not offered" : "");
    for (p = caps; *p; p += strlen(p) + 1) {
        int m = (int)strlen(p) + 1;
        if (col + m > 118) {
            fprintf(f, "\n       ");
            col = 7;
        }
        col += fprintf(f, " %s", p);
    }
    fprintf(f, "\n");
}

/* 2.4.0 (r10 section 8): after a row's settings line, where each of its gated values
 * stands against the installed images of its reader (ctl_choice_state) */
static void report_offered(FILE *f, const ctl_row *r)
{
    const ctl_choice *c;
    char on[512], off[512];
    on[0] = off[0] = 0;
    if (!r->choices || !(r->lanes & CTL_LANE_VCR))
        return;
    for (c = r->choices; c->label; c++) {
        int cs;
        char *b;
        if (!c->cap || !c->value)
            continue;
        cs = choice_state(r, c);
        b = ctl_choice_offered(cs) ? on : off;
        scat(b, sizeof on, "%s%s(%s)", b[0] ? " " : "", c->value, ctl_choice_state_name(cs));
    }
    if (on[0] || off[0])
        fprintf(f, "    offered: %s; not offered: %s\n", on[0] ? on : "-", off[0] ? off : "-");
}

static int write_report(const char *path)
{
    FILE *f = fopen(path, "w");
    int i, gated = 0;
    if (!f)
        return 2;
    fprintf(f, "3dfx Control Panel %s report\n", CTL_VERSION);
    fprintf(f, "lane: %s%s\n", G.lane == CTL_LANE_VCR ? "vcr-kmd (our stack)"
            : G.lane == CTL_LANE_VINTAGE ? "vintage 3dfxvs" : "none", G.forced ? " (forced)" : "");
    fprintf(f, "adapter: %s\n", G.adapter);
    if (G.have_info)
        fprintf(f, "card: %s device %04x, %u chips (Glide told %u), %u MB per chip; desktop "
                "%ux%ux%u@%u; sli_chips %u; boot_good %u; mon_src %u; nmodes %u\n",
                ctl_card_name(G.info.device, G.info.nchips), G.info.device, G.info.nchips,
                G.info.glide_chips, G.info.fb_per_chip >> 20, G.info.cur_w, G.info.cur_h,
                G.info.cur_bpp, G.info.cur_hz, G.info.sli_chips, G.info.boot_good,
                G.info.mon_src, G.info.nmodes);
    if (G.have_dd)
        fprintf(f, "glide exclusive owner pid: %lu\n", G.dd[1]);
    if (G.have_2d)
        fprintf(f, "2d flags: 0x%x (engine %d text %d pattern %d line %d), report %d bytes\n",
                G.st2d.flags, !!(G.st2d.flags & VCR_2DS_F_ENGINE),
                !!(G.st2d.flags & VCR_2DS_F_TEXT), !!(G.st2d.flags & VCR_2DS_F_PAT),
                !!(G.st2d.flags & VCR_2DS_F_LINE), G.size_2d);
    fprintf(f, "desktop: current %lux%lux%lu@%lu, saved %lux%lux%lu@%lu\n", G.cur.dmPelsWidth,
            G.cur.dmPelsHeight, G.cur.dmBitsPerPel, G.cur.dmDisplayFrequency, G.reg.dmPelsWidth,
            G.reg.dmPelsHeight, G.reg.dmBitsPerPel, G.reg.dmDisplayFrequency);
    fprintf(f, "glide key: HKLM\\%s (3dfxvs\\Device0 %s)\n", G.glide_key,
            G.has_3dfxvs_dev0 ? "exists" : "absent");
    fprintf(f, "system glide3x.dll: %s, guard %d, trace %d, ours %d\n",
            G.glide_present ? G.glide_dll : "(absent)", G.glide_guard, G.glide_trace,
            G.glide_ours);
    if (G.glide_present)
        report_caps(f, G.glide_caps, G.glide_ncaps, CTL_RD_GLIDE);
    for (i = 0; i < G.ngglide; i++) {
        fprintf(f, "game-local glide3x.dll (ours): %s\n", G.gglide[i].path);
        report_caps(f, G.gglide[i].caps, G.gglide[i].ncaps, CTL_RD_GLIDE);
    }
    fprintf(f, "system ICD: %s %s\n", G.icd_present ? G.icd_dll : "(none)", G.icd_ver);
    if (G.icd_present)
        report_caps(f, G.icd_caps, G.icd_ncaps, CTL_RD_ICD);
    for (i = 0; i < G.ngicd; i++) {
        fprintf(f, "game-local ICD: %s %s\n", G.gicd[i].path, G.gicd[i].ver);
        report_caps(f, G.gicd[i].caps, G.gicd[i].ncaps, CTL_RD_ICD);
    }
    fprintf(f, "splash plugin: %s\n", G.plugin_present ? G.plugin_path : "(absent)");
    fprintf(f, "Diag\\SliAA: %s\n", G.sliaa_present ? (G.sliaa ? "1 (ARMED)" : "0") : "absent");
    if (G.have_clock) {
        unsigned c;
        DWORD pk = 0;
        char last[400];
        fprintf(f, "clock: chip 0 %u kHz (pllCtrl1 %08x), stock %u kHz (%08x)%s\n",
                G.clk.cur_khz, G.clk.cur_pll[0], G.clk.boot_khz, G.clk.boot_pll[0],
                G.clk.exclusive_pid ? " - a Glide program holds the board" : "");
        for (c = 1; c < G.clk.nchips && c < VCR_MAX_CHIPS; c++)
            fprintf(f, "  chip %u: %u kHz (%08x) - takes chip 0's clock at every SLI enable\n",
                    c, vcr_clock_pll_khz(G.clk.cur_pll[c]), G.clk.cur_pll[c]);
        fprintf(f, "clock at logon: %s", clk_persist_on(&pk) ? "on" : "off");
        if (pk)
            fprintf(f, " (%lu kHz saved)", (unsigned long)pk);
        fprintf(f, "\n");
        if (reg_get_sz(HKEY_LOCAL_MACHINE, CTL_KEY_PANEL, "StartupClockLast", last, sizeof last) ==
            ERROR_SUCCESS)
            fprintf(f, "last logon: %s\n", last);
    } else {
        fprintf(f, "clock: not offered (%s)\n", G.lane != CTL_LANE_VCR ? "not our stack"
                : "the driver does not answer VCR_ESC_CLOCK");
    }
    fprintf(f, "settings:\n");
    for (i = 0; i < NR; i++) {
        const ctl_choice *c;
        for (c = R[i].row->choices; c && c->label && !gated; c++)
            gated = c->cap != NULL;
    }
    if (gated && G.lane == CTL_LANE_VCR)
        fprintf(f, "  (offered: a gated value the installed images of its reader declare - all "
                "or some of them; not offered: none = they list their values and lack it, "
                "unknown = no image read lists it - an older build, or none could be read)\n");
    for (i = 0; i < NR; i++) {
        fprintf(f, "  %-28s %-34s %s = %s%s%s\n", R[i].row->label, store_where(R[i].row->store),
                R[i].row->name[0] ? R[i].row->name : "(mode)",
                R[i].present ? R[i].cur : "(absent: the stack default)",
                R[i].note[0] ? "  NOTE: " : "", R[i].note);
        if (G.lane == CTL_LANE_VCR)
            report_offered(f, R[i].row);
    }
    fprintf(f, "overrides found: %d\n", NOV);
    for (i = 0; i < NOV; i++)
        fprintf(f, "  %s\\%s %s = %s (%s)\n", OV[i].root == HKEY_CURRENT_USER ? "HKCU" : "HKLM",
                OV[i].path, OV[i].name, OV[i].value, OV[i].what);
    fclose(f);
    return 0;
}

/* ---- 3dfxctl.exe /startup: the logon half of "use this clock again" ------------------ */
/* No window. Re-applies the saved clock ONLY when Windows has shut down
 * cleanly since it was set (ctl_clock_startup - Windows' ShutdownTime stamp
 * must have moved); otherwise forgets it, so the card stays at stock, and
 * leaves a note the Clock tab shows. */
static int clock_startup(void)
{
    DWORD saved = 0;
    BYTE now[8], seen[8], back[8];
    int nnow, nseen, i, answered = 0, has_it;
    vcr_u32 want;
    vcr_clock_res r;
    char why[200], a[24], b[24];

    reg_get_dword(HKEY_LOCAL_MACHINE, CTL_KEY_PANEL, "StartupClock", &saved);
    nnow = shutdown_stamp(now);
    nseen = reg_get_bin(HKEY_LOCAL_MACHINE, CTL_KEY_PANEL, "StartupSeen", seen, 8);
    mhz_text(saved, a, sizeof a);
    /* does the card still run it? (a logoff/logon, or a saved stock clock) */
    want = saved ? vcr_clock_pll(saved, NULL) : 0;
    has_it = want && clock_call(VCR_CLOCK_OP_GET, 0, &r) && r.result == VCR_CLOCK_R_OK &&
             r.cur_pll[0] == want;
    switch (ctl_clock_startup(saved, has_it, now, nnow, seen, nseen)) {
    case CTL_CLK_START_NONE:
        clk_persist_clear(why, sizeof why);         /* a logon entry with nothing to apply */
        return 0;
    case CTL_CLK_START_RUNNING:
        ctl_log("startup clock: the card still runs %s - no reboot since it was set, nothing "
                "to do", a);
        return 0;
    case CTL_CLK_START_UNCLEAN:
        clk_persist_clear(why, sizeof why);
        clk_note_last("NOT re-applied: Windows did not shut down cleanly after %s was set - the "
                      "card is at its stock clock. Set it again on the Clock tab if the clock "
                      "was not the cause.", a);
        return 0;
    case CTL_CLK_START_UNKNOWN:
        clk_persist_clear(why, sizeof why);
        clk_note_last("NOT re-applied: no record proves a clean shutdown since %s was set - the "
                      "card is at its stock clock", a);
        return 0;
    case CTL_CLK_START_RANGE:
        clk_persist_clear(why, sizeof why);
        clk_note_last("NOT re-applied: the saved clock (%lu kHz) is outside %u-%u MHz",
                      (unsigned long)saved, CTL_CLK_MIN_MHZ, CTL_CLK_MAX_MHZ);
        return 0;
    }
    /* APPLY. The stamp is consumed BEFORE the clock moves: if this session
     * ends in a crash, Windows' stamp is still this one at the next logon. */
    if (reg_set_bin(HKEY_LOCAL_MACHINE, CTL_KEY_PANEL, "StartupSeen", now, 8) != ERROR_SUCCESS ||
        reg_get_bin(HKEY_LOCAL_MACHINE, CTL_KEY_PANEL, "StartupSeen", back, 8) != 8 ||
        memcmp(now, back, 8) != 0) {
        clk_note_last("NOT re-applied: could not record Windows' shutdown stamp first");
        return 1;
    }
    for (i = 0; i < 10 && !answered; i++) {         /* the desktop may still be settling */
        answered = clock_call(VCR_CLOCK_OP_SET, saved, &r);
        if (!answered)
            Sleep(3000);
    }
    if (!answered) {
        clk_note_last("NOT re-applied: the display driver does not answer the clock request (not "
                      "vcr-kmd, or older than the live clock)");
        return 1;
    }
    mhz_text(r.cur_khz, b, sizeof b);
    if (r.result != VCR_CLOCK_R_OK) {
        clk_note_last("NOT re-applied: %s (chip 0 reads %s)", clk_result_text(r.result), b);
        return 1;
    }
    clk_note_last("re-applied %s after a clean shutdown - chip 0 reads %s; the other chips get "
                  "it when a game starts", a, b);
    return 0;
}

/* ---- entry --------------------------------------------------------------------------------- */
int WINAPI WinMain(HINSTANCE hi, HINSTANCE hp, LPSTR cmd, int show)
{
    static WORD tmpl[256] __attribute__((aligned(4)));
    INITCOMMONCONTROLSEX ic;
    int force = 0;
    char *rep = NULL, *p;
    (void)hp;
    (void)show;
    g_hi = hi;
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
    GetModuleFileNameA(NULL, g_logpath, sizeof g_logpath);
    if ((p = strrchr(g_logpath, '\\')) != NULL)
        strcpy(p + 1, "3dfxctl.log");
    else
        g_logpath[0] = 0;
    if (ci_strstr(cmd, "/startup"))
        return clock_startup();
    if (ci_strstr(cmd, "/vintage"))
        force = CTL_LANE_VINTAGE;
    else if (ci_strstr(cmd, "/vcr"))
        force = CTL_LANE_VCR;
    if ((p = (char *)ci_strstr(cmd, "/report")) != NULL) {
        p += 7;
        while (*p == ' ')
            p++;
        rep = p;
        if (*rep == '"') {
            char *q = strchr(++rep, '"');
            if (q)
                *q = 0;
        } else if ((p = strchr(rep, ' ')) != NULL) {
            *p = 0;
        }
        if (!*rep)
            rep = "3dfxctl-report.txt";
    }
    ic.dwSize = sizeof ic;
    ic.dwICC = ICC_STANDARD_CLASSES | ICC_TAB_CLASSES | ICC_BAR_CLASSES | ICC_LISTVIEW_CLASSES;
    InitCommonControlsEx(&ic);
    theme_init();
    stack_detect(force);
    rows_load();
    if (rep)
        return write_report(rep);
    g_icon = (HICON)LoadImageA(hi, MAKEINTRESOURCEA(1), IMAGE_ICON, 48, 48, 0);
    g_icon_small = (HICON)LoadImageA(hi, MAKEINTRESOURCEA(1), IMAGE_ICON, 16, 16, 0);
    g_font = CreateFontA(-11, 0, 0, 0, FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY,
                         0, "Tahoma");
    g_small = CreateFontA(-10, 0, 0, 0, FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, 0, 0,
                          CLEARTYPE_QUALITY, 0, "Tahoma");
    g_bold = CreateFontA(-11, 0, 0, 0, FW_BOLD, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY,
                         0, "Tahoma");
    g_big = CreateFontA(-20, 0, 0, 0, FW_BOLD, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0,
                        "Tahoma");
    DialogBoxIndirectParamA(hi, dlg_template(tmpl, 256, WS_POPUP | WS_CAPTION | WS_SYSMENU |
                                             WS_MINIMIZEBOX | DS_MODALFRAME, WS_EX_APPWINDOW,
                                             300, 200, APP_TITLE),
                            NULL, MainProc, 0);
    return 0;
}
