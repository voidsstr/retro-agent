/*
 * ddg_trace.c - ddglide.ini apitrace=1: what the game asks Windows for, logged.
 *
 * A diagnostic, off by default. System Shock 2's cutscenes start on no box
 * (.124 on both display paths, .110 on its stock driver): pressing Intro loads
 * no DirectShow module at all, so the game gives up before it reaches the
 * movie. This DLL is already inside the game's process, so it can watch the
 * calls the movie code makes: COM initialisation and object creation, DLL
 * loads, opens of movie-ish files, registry probes.
 *
 * Hooks are hot patches (XP SP2+ system functions begin with `mov edi,edi`
 * after five bytes of padding): the padding becomes `jmp hook`, the two-byte
 * `mov edi,edi` an atomic `jmp short -7`, and the original runs from its
 * third byte. A function that does not have that shape is left alone and the
 * log says so. A per-thread guard keeps the log's own file calls out.
 */
#include "ddg.h"
#include <string.h>
#include <ctype.h>

static DWORD g_tls = TLS_OUT_OF_INDEXES;

static int enter(void)
{
    if (g_tls == TLS_OUT_OF_INDEXES || TlsGetValue(g_tls))
        return 0;
    TlsSetValue(g_tls, (LPVOID)1);
    return 1;
}

static void leave(void)
{
    TlsSetValue(g_tls, NULL);
}

static void guid_str(const GUID *g, char *out)
{
    if (!g) {
        lstrcpyA(out, "(null)");
        return;
    }
    wsprintfA(out, "{%08lX-%04X-%04X-%02X%02X-%02X%02X%02X%02X%02X%02X}", (unsigned long)g->Data1, g->Data2,
              g->Data3, g->Data4[0], g->Data4[1], g->Data4[2], g->Data4[3], g->Data4[4], g->Data4[5],
              g->Data4[6], g->Data4[7]);
}

/* a path or key worth logging: anything a movie could touch */
static int interesting(const char *s)
{
    static const char *const kw[] = { ".avi", ".ax", "movie", "cutscene", "intro", "credit", "quartz",
                                      "activemovie", "directshow", "filter", "indeo", "ir50", "lgvid",
                                      "drivers32", "clsid", "directx", "media", NULL };
    char low[260];
    int i, k;
    if (!s)
        return 0;
    for (i = 0; s[i] && i < 259; i++)
        low[i] = (char)tolower((unsigned char)s[i]);
    low[i] = 0;
    for (k = 0; kw[k]; k++)
        if (strstr(low, kw[k]))
            return 1;
    return 0;
}

static void narrow(const WCHAR *w, char *out, int n)
{
    int i;
    for (i = 0; w && w[i] && i < n - 1; i++)
        out[i] = (char)(w[i] < 128 ? w[i] : '?');
    out[i] = 0;
}

/* ---- the hooks --------------------------------------------------------------------------------- */

typedef HRESULT (WINAPI *PFN_CoInitialize)(LPVOID);
typedef HRESULT (WINAPI *PFN_CoInitializeEx)(LPVOID, DWORD);
typedef HRESULT (WINAPI *PFN_CoCreateInstance)(REFCLSID, LPUNKNOWN, DWORD, REFIID, LPVOID *);
typedef HRESULT (WINAPI *PFN_CoGetClassObject)(REFCLSID, DWORD, LPVOID, REFIID, LPVOID *);
typedef HMODULE (WINAPI *PFN_LoadLibraryA)(LPCSTR);
typedef HMODULE (WINAPI *PFN_LoadLibraryW)(LPCWSTR);
typedef HMODULE (WINAPI *PFN_LoadLibraryExA)(LPCSTR, HANDLE, DWORD);
typedef HANDLE  (WINAPI *PFN_CreateFileA)(LPCSTR, DWORD, DWORD, LPSECURITY_ATTRIBUTES, DWORD, DWORD, HANDLE);
typedef DWORD   (WINAPI *PFN_GetFileAttributesA)(LPCSTR);
typedef HANDLE  (WINAPI *PFN_FindFirstFileA)(LPCSTR, LPWIN32_FIND_DATAA);
typedef LONG    (WINAPI *PFN_RegOpenKeyExA)(HKEY, LPCSTR, DWORD, REGSAM, PHKEY);
typedef DWORD (WINAPI *PFN_mciSendStringA)(LPCSTR, LPSTR, UINT, HWND);

static PFN_CoInitialize       o_CoInitialize;
static PFN_CoInitializeEx     o_CoInitializeEx;
static PFN_CoCreateInstance   o_CoCreateInstance;
static PFN_CoGetClassObject   o_CoGetClassObject;
static PFN_LoadLibraryA       o_LoadLibraryA;
static PFN_LoadLibraryW       o_LoadLibraryW;
static PFN_LoadLibraryExA     o_LoadLibraryExA;
static PFN_CreateFileA        o_CreateFileA;
static PFN_GetFileAttributesA o_GetFileAttributesA;
static PFN_FindFirstFileA     o_FindFirstFileA;
static PFN_RegOpenKeyExA      o_RegOpenKeyExA;
static PFN_mciSendStringA     o_mciSendStringA;

#define TRACE_CALLER __builtin_return_address(0)

static HRESULT WINAPI h_CoInitialize(LPVOID r)
{
    HRESULT hr = o_CoInitialize(r);
    if (enter()) {
        ddg_log("trace CoInitialize(thread %04lx) -> %08lx (from %p)", (unsigned long)GetCurrentThreadId(),
                (unsigned long)hr, TRACE_CALLER);
        leave();
    }
    return hr;
}

static HRESULT WINAPI h_CoInitializeEx(LPVOID r, DWORD f)
{
    HRESULT hr = o_CoInitializeEx(r, f);
    if (enter()) {
        ddg_log("trace CoInitializeEx(flags %lx, thread %04lx) -> %08lx (from %p)", (unsigned long)f,
                (unsigned long)GetCurrentThreadId(), (unsigned long)hr, TRACE_CALLER);
        leave();
    }
    return hr;
}

static HRESULT WINAPI h_CoCreateInstance(REFCLSID c, LPUNKNOWN o, DWORD ctx, REFIID i, LPVOID *pv)
{
    HRESULT hr = o_CoCreateInstance(c, o, ctx, i, pv);
    if (enter()) {
        char cs[48], is[48];
        guid_str(c, cs);
        guid_str(i, is);
        ddg_log("trace CoCreateInstance(%s, ctx %lx, %s) -> %08lx (from %p)", cs, (unsigned long)ctx, is,
                (unsigned long)hr, TRACE_CALLER);
        leave();
    }
    return hr;
}

static HRESULT WINAPI h_CoGetClassObject(REFCLSID c, DWORD ctx, LPVOID si, REFIID i, LPVOID *pv)
{
    HRESULT hr = o_CoGetClassObject(c, ctx, si, i, pv);
    if (enter()) {
        char cs[48], is[48];
        guid_str(c, cs);
        guid_str(i, is);
        ddg_log("trace CoGetClassObject(%s, ctx %lx, %s) -> %08lx (from %p)", cs, (unsigned long)ctx, is,
                (unsigned long)hr, TRACE_CALLER);
        leave();
    }
    return hr;
}

static HMODULE WINAPI h_LoadLibraryA(LPCSTR n)
{
    HMODULE m = o_LoadLibraryA(n);
    if (enter()) {
        ddg_log("trace LoadLibraryA(%s) -> %p err %lu (from %p)", n ? n : "(null)", (void *)m,
                m ? 0ul : (unsigned long)GetLastError(), TRACE_CALLER);
        leave();
    }
    return m;
}

static HMODULE WINAPI h_LoadLibraryW(LPCWSTR n)
{
    HMODULE m = o_LoadLibraryW(n);
    if (enter()) {
        char s[260];
        narrow(n, s, sizeof s);
        ddg_log("trace LoadLibraryW(%s) -> %p err %lu (from %p)", s, (void *)m,
                m ? 0ul : (unsigned long)GetLastError(), TRACE_CALLER);
        leave();
    }
    return m;
}

static HMODULE WINAPI h_LoadLibraryExA(LPCSTR n, HANDLE f, DWORD fl)
{
    HMODULE m = o_LoadLibraryExA(n, f, fl);
    if (enter()) {
        ddg_log("trace LoadLibraryExA(%s, %lx) -> %p (from %p)", n ? n : "(null)", (unsigned long)fl,
                (void *)m, TRACE_CALLER);
        leave();
    }
    return m;
}

static HANDLE WINAPI h_CreateFileA(LPCSTR n, DWORD a, DWORD sh, LPSECURITY_ATTRIBUTES sa, DWORD cd, DWORD fl,
                                   HANDLE t)
{
    HANDLE h = o_CreateFileA(n, a, sh, sa, cd, fl, t);
    if (interesting(n) && enter()) {
        ddg_log("trace CreateFileA(%s, access %lx) -> %s err %lu (from %p)", n, (unsigned long)a,
                h == INVALID_HANDLE_VALUE ? "FAILED" : "ok",
                h == INVALID_HANDLE_VALUE ? (unsigned long)GetLastError() : 0ul, TRACE_CALLER);
        leave();
    }
    return h;
}

static DWORD WINAPI h_GetFileAttributesA(LPCSTR n)
{
    DWORD r = o_GetFileAttributesA(n);
    if (interesting(n) && enter()) {
        ddg_log("trace GetFileAttributesA(%s) -> %lx (from %p)", n, (unsigned long)r, TRACE_CALLER);
        leave();
    }
    return r;
}

static HANDLE WINAPI h_FindFirstFileA(LPCSTR n, LPWIN32_FIND_DATAA d)
{
    HANDLE h = o_FindFirstFileA(n, d);
    if (interesting(n) && enter()) {
        ddg_log("trace FindFirstFileA(%s) -> %s (from %p)", n, h == INVALID_HANDLE_VALUE ? "none" : d->cFileName,
                TRACE_CALLER);
        leave();
    }
    return h;
}

static LONG WINAPI h_RegOpenKeyExA(HKEY k, LPCSTR s, DWORD o, REGSAM a, PHKEY r)
{
    LONG e = o_RegOpenKeyExA(k, s, o, a, r);
    if (interesting(s) && enter()) {
        ddg_log("trace RegOpenKeyExA(%p, %s) -> %ld (from %p)", (void *)k, s, (long)e, TRACE_CALLER);
        leave();
    }
    return e;
}

static DWORD WINAPI h_mciSendStringA(LPCSTR c, LPSTR r, UINT n, HWND w)
{
    DWORD e = o_mciSendStringA(c, r, n, w);
    if (enter()) {
        ddg_log("trace mciSendStringA(%s) -> %lu (from %p)", c ? c : "(null)", (unsigned long)e, TRACE_CALLER);
        leave();
    }
    return e;
}

/* ---- installing ------------------------------------------------------------------------------- */

static int hotpatch(const char *dll, const char *name, void *hook, void **orig)
{
    HMODULE m = GetModuleHandleA(dll);
    BYTE *f;
    DWORD old;
    int i;
    if (!m) {
        ddg_log("apitrace: %s not loaded - %s not hooked", dll, name);
        return 0;
    }
    f = (BYTE *)GetProcAddress(m, name);
    if (!f) {
        ddg_log("apitrace: %s!%s not found", dll, name);
        return 0;
    }
    if (f[0] != 0x8B || f[1] != 0xFF) {
        ddg_log("apitrace: %s!%s does not start with mov edi,edi (%02x %02x) - not hooked", dll, name, f[0], f[1]);
        return 0;
    }
    for (i = 1; i <= 5; i++)
        if (f[-i] != 0x90 && f[-i] != 0xCC) {
            ddg_log("apitrace: %s!%s has no hot-patch padding - not hooked", dll, name);
            return 0;
        }
    if (!VirtualProtect(f - 5, 7, PAGE_EXECUTE_READWRITE, &old))
        return 0;
    *orig = f + 2;
    f[-5] = 0xE9;
    *(DWORD *)(f - 4) = (DWORD)((BYTE *)hook - f);
    *(volatile WORD *)f = 0xF9EB;           /* jmp short -7: lands on the long jmp */
    VirtualProtect(f - 5, 7, old, &old);
    FlushInstructionCache(GetCurrentProcess(), f - 5, 7);
    return 1;
}

void ddg_trace_install(void)
{
    int n = 0;
    if (g_tls != TLS_OUT_OF_INDEXES)
        return;
    g_tls = TlsAlloc();
    if (g_tls == TLS_OUT_OF_INDEXES)
        return;
#define HOOK(dll, name) n += hotpatch(dll, #name, (void *)h_##name, (void **)&o_##name)
    HOOK("ole32.dll", CoInitialize);
    HOOK("ole32.dll", CoInitializeEx);
    HOOK("ole32.dll", CoCreateInstance);
    HOOK("ole32.dll", CoGetClassObject);
    HOOK("kernel32.dll", LoadLibraryA);
    HOOK("kernel32.dll", LoadLibraryW);
    HOOK("kernel32.dll", LoadLibraryExA);
    HOOK("kernel32.dll", CreateFileA);
    HOOK("kernel32.dll", GetFileAttributesA);
    HOOK("kernel32.dll", FindFirstFileA);
    HOOK("advapi32.dll", RegOpenKeyExA);
    HOOK("winmm.dll", mciSendStringA);
#undef HOOK
    ddg_log("apitrace: %d of 12 entry points hooked (COM, DLL loads, movie-ish files and keys, MCI)", n);
}
