/*
 * ddg_main.c - the exports, the log, and the routing between the translator
 * and the system's real ddraw.
 *
 * ROUTING. The game finds this DLL first (ddraw.dll is not a KnownDLL on XP,
 * so a copy in the game folder wins). Two callers must still reach the REAL
 * DirectDraw:
 *   - glide3x.dll, which imports ddraw.dll statically and in this process is
 *     bound to us: it uses DirectDraw for its own exclusive-mode switch in
 *     grSstWinOpen (h5 minihwc/win_mode.c). Its calls are told apart by their
 *     return address inside glide3x.dll's image;
 *   - everything, when the translator is off (ddglide.ini enable=0, the
 *     environment DDGLIDE=0) or Glide cannot be loaded - then the game runs on
 *     the Direct3D HAL exactly as it did without this file.
 * The real ddraw is loaded by FULL PATH from the system directory, so it is a
 * second module and never us again.
 */
#include "ddg.h"
#include <stdio.h>
#include <stdlib.h>
#include <stdarg.h>

static HMODULE g_self;
static HMODULE g_real;
static HANDLE  g_log = INVALID_HANDLE_VALUE;
static DWORD   g_t0;
static CRITICAL_SECTION g_log_cs;
static int     g_enabled = -1;      /* -1: not decided yet */
int            ddg_swapinterval = -1;
int            ddg_lockdiag;
int            ddg_color32;
int            ddg_shadowtest;
int            ddg_menumirror = 1;
int            ddg_lockshadow = 1;
DWORD          ddg_render_w, ddg_render_h, ddg_render_from_w = 1024, ddg_render_from_h = 768;
int            ddg_render_auto;

typedef HRESULT (WINAPI *PFN_DDCreate)(GUID *, LPDIRECTDRAW *, IUnknown *);
typedef HRESULT (WINAPI *PFN_DDCreateEx)(GUID *, LPVOID *, REFIID, IUnknown *);
typedef HRESULT (WINAPI *PFN_DDEnumA)(LPDDENUMCALLBACKA, LPVOID);
typedef HRESULT (WINAPI *PFN_DDEnumExA)(LPDDENUMCALLBACKEXA, LPVOID, DWORD);
typedef HRESULT (WINAPI *PFN_DDEnumW)(LPDDENUMCALLBACKW, LPVOID);
typedef HRESULT (WINAPI *PFN_DDEnumExW)(LPDDENUMCALLBACKEXW, LPVOID, DWORD);
typedef HRESULT (WINAPI *PFN_DDClipper)(DWORD, LPDIRECTDRAWCLIPPER *, IUnknown *);
typedef HRESULT (WINAPI *PFN_GetClassObject)(REFCLSID, REFIID, LPVOID *);

/* ---- the log --------------------------------------------------------------------------- */

static void log_open(void)
{
    char path[MAX_PATH];
    DWORD n;
    if (g_log != INVALID_HANDLE_VALUE)
        return;
    /* the fleet agent's folder first: it exists on every fleet box and the
     * agent can DOWNLOAD from it; else beside this DLL */
    g_log = CreateFileA("C:\\RETRO_AGENT\\ddglide.log", FILE_APPEND_DATA, FILE_SHARE_READ, NULL,
                        OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (g_log != INVALID_HANDLE_VALUE)
        return;
    n = GetModuleFileNameA(g_self, path, sizeof path - 16);
    while (n && path[n - 1] != '\\')
        n--;
    lstrcpyA(path + n, "ddglide.log");
    g_log = CreateFileA(path, FILE_APPEND_DATA, FILE_SHARE_READ, NULL, OPEN_ALWAYS,
                        FILE_ATTRIBUTE_NORMAL, NULL);
}

void ddg_log(const char *fmt, ...)
{
    char buf[600];
    int n;
    DWORD w;
    va_list ap;
    EnterCriticalSection(&g_log_cs);
    log_open();
    if (g_log != INVALID_HANDLE_VALUE) {
        n = _snprintf(buf, sizeof buf - 3, "%9.3f [%04lx] ", (GetTickCount() - g_t0) / 1000.0,
                      (unsigned long)(GetCurrentThreadId() & 0xffff));
        if (n < 0)
            n = 0;
        va_start(ap, fmt);
        n += _vsnprintf(buf + n, sizeof buf - 3 - n, fmt, ap);
        va_end(ap);
        if (n < 0 || n > (int)sizeof buf - 3)
            n = sizeof buf - 3;
        buf[n++] = '\r';
        buf[n++] = '\n';
        WriteFile(g_log, buf, (DWORD)n, &w, NULL);  /* in the OS cache at once: a crash keeps it */
    }
    LeaveCriticalSection(&g_log_cs);
}

int ddg_budget(int *count, int n)
{
    int c = ++*count;
    return c <= n || (c & 4095) == 0;
}

/* ---- the real ddraw ------------------------------------------------------------------------ */

HMODULE ddg_real_ddraw(void)
{
    char path[MAX_PATH];
    UINT n;
    if (g_real)
        return g_real;
    n = GetSystemDirectoryA(path, sizeof path - 16);
    if (!n || n >= sizeof path - 16)
        return NULL;
    lstrcpyA(path + n, "\\ddraw.dll");
    g_real = LoadLibraryA(path);
    ddg_log("real ddraw: %s -> %p", path, (void *)g_real);
    return g_real;
}

static FARPROC real_proc(const char *name)
{
    HMODULE m = ddg_real_ddraw();
    return m ? GetProcAddress(m, name) : NULL;
}

/* "1280x960" -> 1, *w, *h (not sscanf: mingw links its own, 50 KB, for it) */
static int parse_wxh(const char *v, unsigned *w, unsigned *h)
{
    unsigned a = 0, b = 0;
    while (*v == ' ')
        v++;
    if (*v < '0' || *v > '9')
        return 0;
    while (*v >= '0' && *v <= '9' && a < 100000)
        a = a * 10 + (unsigned)(*v++ - '0');
    if (*v != 'x' && *v != 'X')
        return 0;
    v++;
    if (*v < '0' || *v > '9')
        return 0;
    while (*v >= '0' && *v <= '9' && b < 100000)
        b = b * 10 + (unsigned)(*v++ - '0');
    *w = a;
    *h = b;
    return 1;
}

/* ---- who is calling: only the GAME's own image gets the translator ----------------------------
 * Every module that imports ddraw.dll binds to this DLL in the game's process:
 * Glide (its exclusive-mode switch), and DirectShow when the game plays a
 * cutscene - quartz.dll's video renderer (VMR-7 on XP) and the LG Video
 * Renderer call DirectDrawCreate themselves. Given the translator, the VMR
 * drew into an emulated surface, and releasing its object ended the game's
 * Glide session in the middle of the menu (.124, 2026-12-08,
 * evidence/run18_apitrace). So the translator answers only calls whose
 * return address lies inside the process's main image (SHOCK2.ICD - SafeDisc
 * v1 runs the game as its own process); everything else gets the system's
 * DirectDraw. */
static const BYTE *g_exe_lo, *g_exe_hi;

int ddg_game_caller(const void *ret)
{
    const BYTE *p = (const BYTE *)ret;
    if (!g_exe_lo) {
        HMODULE m = GetModuleHandleA(NULL);
        IMAGE_DOS_HEADER *dos = (IMAGE_DOS_HEADER *)m;
        IMAGE_NT_HEADERS *nt = (IMAGE_NT_HEADERS *)((BYTE *)m + dos->e_lfanew);
        g_exe_lo = (const BYTE *)m;
        g_exe_hi = g_exe_lo + nt->OptionalHeader.SizeOfImage;
    }
    return p >= g_exe_lo && p < g_exe_hi;
}

/* the module a return address belongs to, for the log */
static const char *caller_name(const void *ret, char *buf, DWORD n)
{
    MEMORY_BASIC_INFORMATION mbi;
    DWORD k, s = 0;
    buf[0] = 0;
    if (VirtualQuery(ret, &mbi, sizeof mbi) && mbi.AllocationBase &&
        (k = GetModuleFileNameA((HMODULE)mbi.AllocationBase, buf, n))) {
        for (s = k; s && buf[s - 1] != '\\'; s--)
            ;
        return buf + s;
    }
    lstrcpyA(buf, "?");
    return buf;
}

/* translate, or hand everything to the real ddraw? Decided once per process. */
static int enabled(void)
{
    char ini[MAX_PATH], env[16];
    DWORD n;
    if (g_enabled >= 0)
        return g_enabled;
    g_enabled = 1;
    if (GetEnvironmentVariableA("DDGLIDE", env, sizeof env) && env[0] == '0')
        g_enabled = 0;
    n = GetModuleFileNameA(g_self, ini, sizeof ini - 16);
    while (n && ini[n - 1] != '\\')
        n--;
    lstrcpyA(ini + n, "ddglide.ini");
    if (!GetPrivateProfileIntA("ddglide", "enable", 1, ini))
        g_enabled = 0;
    ddg_swapinterval = (int)GetPrivateProfileIntA("ddglide", "swapinterval", -1, ini);
    ddg_lockdiag = (int)GetPrivateProfileIntA("ddglide", "lockdiag", 0, ini);
    ddg_color32 = (int)GetPrivateProfileIntA("ddglide", "color32", 1, ini);
    ddg_shadowtest = (int)GetPrivateProfileIntA("ddglide", "shadowtest", 0, ini);
    ddg_menumirror = (int)GetPrivateProfileIntA("ddglide", "menumirror", 1, ini);
    ddg_lockshadow = (int)GetPrivateProfileIntA("ddglide", "lockshadow", 1, ini);
    if (ddg_shadowtest)
        ddg_log("shadowtest: a 4-bar patch is painted at game (8,8)-(31,31) through every shadowed back-buffer Lock");
    {
        char v[32];
        unsigned a, b;
        /* render= auto (the default) | off | WxH */
        GetPrivateProfileStringA("ddglide", "render", "auto", v, sizeof v, ini);
        if (parse_wxh(v, &a, &b) && a >= 320 && b >= 200 && a <= 2048 && b <= 1536) {
            ddg_render_w = a;
            ddg_render_h = b;
        } else if (!lstrcmpiA(v, "auto")) {
            ddg_render_auto = 1;
        }
        GetPrivateProfileStringA("ddglide", "render_from", "1024x768", v, sizeof v, ini);
        if (parse_wxh(v, &a, &b) && a && b) {
            ddg_render_from_w = a;
            ddg_render_from_h = b;
        }
        if (ddg_render_w)
            ddg_log("render: the game's %lux%lu is drawn at %lux%lu", (unsigned long)ddg_render_from_w,
                    (unsigned long)ddg_render_from_h, (unsigned long)ddg_render_w, (unsigned long)ddg_render_h);
        else if (ddg_render_auto)
            ddg_log("render: auto - the game's %lux%lu is drawn at the largest same-aspect mode the "
                    "driver lists at >= min(85 Hz, the game mode's rate)", (unsigned long)ddg_render_from_w,
                    (unsigned long)ddg_render_from_h);
        else
            ddg_log("render: off - Glide draws at the game's own mode");
        if (ddg_color32)
            ddg_log("color32: the game's %lux%lu is drawn in 32 bpp (ARGB 8888, 24-bit Z) where the board has PIXEXT",
                    (unsigned long)ddg_render_from_w, (unsigned long)ddg_render_from_h);
    }
    if (ddg_lockdiag)
        ddg_log("lockdiag: the frame-buffer Locks of every %d. frame are compared before/after (SLOW)", ddg_lockdiag);
    if (ddg_swapinterval >= 0) {
        /* Glide lets FX_GLIDE_SWAPINTERVAL override the application's interval
         * (.124 sets 1 box-wide), so an explicit choice here is put into this
         * process's environment before Glide reads it. Glide and this DLL share
         * msvcrt, so _putenv reaches its getenv */
        static char env[40];
        wsprintfA(env, "FX_GLIDE_SWAPINTERVAL=%d", ddg_swapinterval);
        _putenv(env);
    }
    if (g_enabled && !ddg_glide_load()) {
        ddg_log("Glide not usable: every call goes to the real ddraw");
        g_enabled = 0;
    }
    ddg_log("ddglide %s: %s, swap interval %s", DDG_VERSION, g_enabled ? "TRANSLATING to Glide" : "pass-through",
            ddg_swapinterval < 0 ? "the game's" : ddg_swapinterval ? "1 (vsync)" : "0 (no vsync)");
    return g_enabled;
}

/* ---- a crash must not leave the screen to Glide --------------------------------------------- */

/* An unhandled exception in the game while Glide owns the screen would leave
 * the fault dialog on a desktop nobody can see. So: no dialog (the error mode),
 * and the session is closed before the process goes - the screen returns to
 * the desktop and the log says where it died. Installed once, when the
 * translator first engages; the game may replace it with its own. */
static LONG WINAPI crash_filter(EXCEPTION_POINTERS *e)
{
    ddg_log("CRASH: exception %08lx at %p - closing Glide",
            e && e->ExceptionRecord ? (unsigned long)e->ExceptionRecord->ExceptionCode : 0ul,
            e && e->ExceptionRecord ? e->ExceptionRecord->ExceptionAddress : NULL);
    ddg_glide_close("crash");
    return EXCEPTION_EXECUTE_HANDLER;
}

static void install_crash_filter(void)
{
    static int done;
    if (done)
        return;
    done = 1;
    SetErrorMode(SetErrorMode(0) | SEM_NOGPFAULTERRORBOX | SEM_FAILCRITICALERRORS);
    SetUnhandledExceptionFilter(crash_filter);
}

/* ---- exports ------------------------------------------------------------------------------- */

HRESULT WINAPI DirectDrawCreate(GUID *guid, LPDIRECTDRAW *out, IUnknown *outer)
{
    void *ret = __builtin_return_address(0);
    if (!ddg_game_caller(ret) || !enabled()) {
        PFN_DDCreate f = (PFN_DDCreate)real_proc("DirectDrawCreate");
        if (!ddg_glide_caller(ret)) {
            char mod[MAX_PATH];
            ddg_log("DirectDrawCreate(guid %p) -> real (%s)", (void *)guid,
                    ddg_game_caller(ret) ? "translator off" : caller_name(ret, mod, sizeof mod));
        }
        return f ? f(guid, out, outer) : DDERR_GENERIC;
    }
    if (!out)
        return DDERR_INVALIDPARAMS;
    if (outer)
        return CLASS_E_NOAGGREGATION;
    ddg_log("DirectDrawCreate(guid %p) -> translator", (void *)guid);
    install_crash_filter();
    return ddg_dd_create((void **)out, &IID_IDirectDraw);
}

HRESULT WINAPI DirectDrawCreateEx(GUID *guid, LPVOID *out, REFIID iid, IUnknown *outer)
{
    void *ret = __builtin_return_address(0);
    /* DirectDraw 7 is not DirectX 6: the translator does not speak it */
    PFN_DDCreateEx f = (PFN_DDCreateEx)real_proc("DirectDrawCreateEx");
    if (!ddg_glide_caller(ret))
        ddg_log("DirectDrawCreateEx -> real (DirectDraw 7 is not translated)");
    return f ? f(guid, out, iid, outer) : DDERR_GENERIC;
}

HRESULT WINAPI DirectDrawEnumerateA(LPDDENUMCALLBACKA cb, LPVOID ctx)
{
    void *ret = __builtin_return_address(0);
    if (!ddg_game_caller(ret) || !enabled()) {
        PFN_DDEnumA f = (PFN_DDEnumA)real_proc("DirectDrawEnumerateA");
        return f ? f(cb, ctx) : DDERR_GENERIC;
    }
    ddg_log("DirectDrawEnumerateA: one device, the primary display (Glide)");
    if (cb)
        cb(NULL, "Primary Display Driver", "display", ctx);
    return DD_OK;
}

HRESULT WINAPI DirectDrawEnumerateExA(LPDDENUMCALLBACKEXA cb, LPVOID ctx, DWORD flags)
{
    void *ret = __builtin_return_address(0);
    if (!ddg_game_caller(ret) || !enabled()) {
        PFN_DDEnumExA f = (PFN_DDEnumExA)real_proc("DirectDrawEnumerateExA");
        return f ? f(cb, ctx, flags) : DDERR_GENERIC;
    }
    ddg_log("DirectDrawEnumerateExA(flags %lx): one device, the primary display (Glide)",
            (unsigned long)flags);
    if (cb)
        cb(NULL, "Primary Display Driver", "display", ctx, NULL);
    return DD_OK;
}

HRESULT WINAPI DirectDrawEnumerateW(LPDDENUMCALLBACKW cb, LPVOID ctx)
{
    PFN_DDEnumW f = (PFN_DDEnumW)real_proc("DirectDrawEnumerateW");
    return f ? f(cb, ctx) : DDERR_UNSUPPORTED;
}

HRESULT WINAPI DirectDrawEnumerateExW(LPDDENUMCALLBACKEXW cb, LPVOID ctx, DWORD flags)
{
    PFN_DDEnumExW f = (PFN_DDEnumExW)real_proc("DirectDrawEnumerateExW");
    return f ? f(cb, ctx, flags) : DDERR_UNSUPPORTED;
}

HRESULT WINAPI DirectDrawCreateClipper(DWORD flags, LPDIRECTDRAWCLIPPER *out, IUnknown *outer)
{
    void *ret = __builtin_return_address(0);
    if (!ddg_game_caller(ret) || !enabled()) {
        PFN_DDClipper f = (PFN_DDClipper)real_proc("DirectDrawCreateClipper");
        return f ? f(flags, out, outer) : DDERR_GENERIC;
    }
    if (!out)
        return DDERR_INVALIDPARAMS;
    return ddg_clip_create(out);
}

HRESULT WINAPI DllCanUnloadNow(void)
{
    return S_FALSE;
}

HRESULT WINAPI DllGetClassObject(REFCLSID clsid, REFIID iid, LPVOID *out)
{
    PFN_GetClassObject f = (PFN_GetClassObject)real_proc("DllGetClassObject");
    ddg_log("DllGetClassObject -> real");
    return f ? f(clsid, iid, out) : CLASS_E_CLASSNOTAVAILABLE;
}

BOOL WINAPI DllMain(HINSTANCE inst, DWORD why, LPVOID reserved)
{
    if (why == DLL_PROCESS_ATTACH) {
        char ini[MAX_PATH];
        DWORD n;
        g_self = inst;
        g_t0 = GetTickCount();
        InitializeCriticalSection(&g_log_cs);
        DisableThreadLibraryCalls(inst);
        ddg_log("---- ddglide %s loaded (pid %lu)", DDG_VERSION, (unsigned long)GetCurrentProcessId());
        /* apitrace=1 (a diagnostic): hooks go in now, before the game's own
         * code runs - GetModuleHandle and VirtualProtect only, nothing that
         * loads a DLL under the loader lock */
        n = GetModuleFileNameA(inst, ini, sizeof ini - 16);
        while (n && ini[n - 1] != '\\')
            n--;
        lstrcpyA(ini + n, "ddglide.ini");
        if (GetPrivateProfileIntA("ddglide", "apitrace", 0, ini))
            ddg_trace_install();
    } else if (why == DLL_PROCESS_DETACH) {
        /* a process that exits without RestoreDisplayMode/Release still leaves
         * the screen to the desktop: Glide's session ends here at the latest */
        if (!reserved)          /* FreeLibrary, not process exit: Glide is still loaded */
            ddg_glide_close("DLL detach");
        ddg_log("---- ddglide unloading (%s)", reserved ? "process exit" : "FreeLibrary");
        if (g_log != INVALID_HANDLE_VALUE)
            CloseHandle(g_log);
    }
    return TRUE;
}
