/* v2info9x - what does this glide2x.dll see on the board?  READ-ONLY.
 *
 *   v2info9x [outfile]         outfile default C:\RETRO_AGENT\V2INFO.TXT
 *
 * Opens Glide 2 the way glreset9x does (glide2x.dll found the normal way: beside this exe,
 * then SYSTEM), and reports what the DLL tells a game: which file was loaded, its version
 * string, grSstQueryHardware's board record (type, frame buffer and per-TMU texture memory),
 * and, inside one 640x480 window, grTexMinAddress / grTexMaxAddress for every TMU - the
 * texture memory a MiniGL sizes its texture heap from. Then it closes the window and shuts
 * Glide down, as a well-behaved game does.
 *
 * Why (2026-12-21, .243): three of the library's 3dfx MiniGLs - 1.45 (Half-Life), 1.48 (Kingpin)
 * and SiN's - drew magenta stripes over Quake II's damage flash on OUR glide2x, in the same frames
 * every run, where Quake II's own MiniGL did not. All four import the same texture functions;
 * only 1.48 also imports grTexMaxAddress, so that call alone cannot be the common cause - but
 * all four size their texture heap from grSstQueryHardware's tmuRam and grTexMinAddress. Copy
 * this exe beside a glide2x.dll to ask that one; run it from a folder with none to ask SYSTEM's.
 *
 * NOT for a Voodoo whose BAR0 is 0 (see glreset9x.c). Nothing is installed or configured; no
 * driver or registry is touched. The 3dfx splash is suppressed (FX_GLIDE_NO_SPLASH=1).
 *
 * No C runtime:
 *   i686-w64-mingw32-gcc -O1 -march=i586 -mwindows -nostdlib -fno-builtin -e _start@0 -Wall \
 *       -o v2info9x.exe v2info9x.c -lkernel32 -luser32 -s
 */
#include <windows.h>

typedef void (__stdcall *v_fn)(void);
typedef int  (__stdcall *i_ptr_fn)(void *);
typedef int  (__stdcall *i_int_fn)(int);
typedef unsigned long (__stdcall *ul_int_fn)(int);
typedef int  (__stdcall *open_fn)(DWORD, int, int, int, int, int, int);
typedef void (__stdcall *ver_fn)(char *);

#define GR_RESOLUTION_640x480 0x7
#define GR_REFRESH_60Hz       0x0
#define GR_COLORFORMAT_ARGB   0x0
#define GR_ORIGIN_UPPER_LEFT  0x0

static HANDLE out = INVALID_HANDLE_VALUE;
static int hw[2048];           /* GrHwConfiguration - generously sized */
static char line[512];
static char ver[256];

static void w(const char *s)
{
    DWORD n;
    if (out == INVALID_HANDLE_VALUE) return;
    WriteFile(out, s, lstrlenA(s), &n, NULL);
    WriteFile(out, "\r\n", 2, &n, NULL);
}

void WINAPI _start(void)
{
    HMODULE g;
    v_fn init, shut, wclose;
    i_ptr_fn query;
    i_int_fn sel;
    ul_int_fn tmin, tmax;
    open_fn wopen;
    ver_fn getver;
    char *cmd = GetCommandLineA(), *p, path[260];
    const char *outname = "C:\\RETRO_AGENT\\V2INFO.TXT";
    char arg[260];
    int k = 0, i, ok, ntmu;

    /* one optional argument: the output file */
    p = cmd;
    if (*p == '"') { p++; while (*p && *p != '"') p++; if (*p) p++; }
    else while (*p && *p != ' ' && *p != '\t') p++;
    while (*p == ' ' || *p == '\t') p++;
    while (*p && *p != ' ' && *p != '\t' && k < 259) arg[k++] = *p++;
    arg[k] = 0;
    if (k) outname = arg;

    out = CreateFileA(outname, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS,
                      FILE_ATTRIBUTE_NORMAL, NULL);
    if (out == INVALID_HANDLE_VALUE) ExitProcess(2);
    w("v2info9x 1.0 (READ-ONLY)");
    SetEnvironmentVariableA("FX_GLIDE_NO_SPLASH", "1");
    g = LoadLibraryA("glide2x.dll");
    if (!g) { w("FAIL: glide2x.dll not found - no Glide on this box"); ExitProcess(3); }
    path[0] = 0;
    GetModuleFileNameA(g, path, sizeof path);
    wsprintfA(line, "loaded: %s", path);
    w(line);
    init   = (v_fn)GetProcAddress(g, "_grGlideInit@0");
    shut   = (v_fn)GetProcAddress(g, "_grGlideShutdown@0");
    wclose = (v_fn)GetProcAddress(g, "_grSstWinClose@0");
    query  = (i_ptr_fn)GetProcAddress(g, "_grSstQueryHardware@4");
    sel    = (i_int_fn)GetProcAddress(g, "_grSstSelect@4");
    wopen  = (open_fn)GetProcAddress(g, "_grSstWinOpen@28");
    tmin   = (ul_int_fn)GetProcAddress(g, "_grTexMinAddress@4");
    tmax   = (ul_int_fn)GetProcAddress(g, "_grTexMaxAddress@4");
    getver = (ver_fn)GetProcAddress(g, "_grGlideGetVersion@4");
    if (!init || !shut || !wclose || !query || !sel || !wopen || !tmin || !tmax) {
        w("FAIL: glide2x.dll lacks a Glide 2 entry point"); ExitProcess(4);
    }
    if (getver) {
        ver[0] = 0;
        getver(ver);
        ver[sizeof ver - 1] = 0;
        wsprintfA(line, "grGlideGetVersion: %s", ver);
        w(line);
    }
    init();
    if (!query(hw)) { w("FAIL: grSstQueryHardware found no board"); shut(); ExitProcess(5); }
    /* GrHwConfiguration: num_sst, then SSTs[0] = { type, Voodoo2Config = { fbRam, fbiRev,
     * nTexelfx, sliDetect, tmuConfig[] = { tmuRev, tmuRam } ... } } */
    wsprintfA(line, "query: num_sst %d type %d fbRam %d MB fbiRev %d nTexelfx %d sliDetect %d",
              hw[0], hw[1], hw[2], hw[3], hw[4], hw[5]);
    w(line);
    ntmu = hw[4];
    if (ntmu < 0 || ntmu > 3) ntmu = 0;
    for (i = 0; i < ntmu; i++) {
        wsprintfA(line, "query: tmu %d rev %d ram %d MB", i, hw[6 + 2 * i], hw[7 + 2 * i]);
        w(line);
    }
    wsprintfA(line, "raw ints 0-11: %d %d %d %d %d %d %d %d %d %d %d %d",
              hw[0], hw[1], hw[2], hw[3], hw[4], hw[5], hw[6], hw[7], hw[8], hw[9], hw[10], hw[11]);
    w(line);
    sel(0);
    ok = wopen(0, GR_RESOLUTION_640x480, GR_REFRESH_60Hz, GR_COLORFORMAT_ARGB, GR_ORIGIN_UPPER_LEFT, 2, 1);
    if (!ok) {
        w("FAIL: grSstWinOpen refused - is a Glide program still running?");
        shut();
        ExitProcess(6);
    }
    for (i = 0; i < ntmu; i++) {
        unsigned long lo = tmin(i), hi = tmax(i);
        wsprintfA(line, "tmu %d: grTexMinAddress 0x%08lx grTexMaxAddress 0x%08lx (%lu KB)",
                  i, lo, hi, (hi - lo + 8) >> 10);
        w(line);
    }
    wclose();
    shut();
    w("OK: Glide opened and closed on board 0");
    CloseHandle(out);
    ExitProcess(0);
}
