/* splash_smoke.c - runs 3dfxspl3.dll (the voodoo-cleanroom splash) under
 * Wine through g3splrec.c's copy of gsst.c doSplash(). Prints one line per
 * check and "RESULT pass=N fail=M".  Usage: splash_smoke.exe <glide dll name> */
#include <windows.h>
#include <stdio.h>
#include <string.h>

typedef int (*open_t)(int, int, int, int, int, int, unsigned);
typedef void (*close_t)(void);
typedef int (*plug_t)(void);
typedef void (*counts_t)(int *);
typedef const char *(*str_t)(void);
static int pass, fail;
static void check(int ok, const char *what, const char *detail)
{
    if (ok) pass++; else fail++;
    if (ok) detail = NULL;   /* the INFO line carries the numbers */
    printf("%s %s%s%s\n", ok ? "PASS" : "FAIL", what, detail && *detail ? " - " : "", detail ? detail : "");
}

int main(int argc, char **argv)
{
    const char *g3name = argc > 1 ? argv[1] : "glide3x.dll";
    HMODULE g = LoadLibraryA(g3name), spl;
    open_t op; close_t cl; plug_t pl; counts_t ct; str_t lo, fb;
    int c[7], rc; DWORD t0, el; char d[256];
    if (!g) { printf("FAIL cannot load %s\nRESULT pass=0 fail=1\n", g3name); return 1; }
    op = (open_t)GetProcAddress(g, "g3rec_open"); cl = (close_t)GetProcAddress(g, "g3rec_close");
    pl = (plug_t)GetProcAddress(g, "g3rec_plug_is_null"); ct = (counts_t)GetProcAddress(g, "g3rec_counts");
    lo = (str_t)GetProcAddress(g, "g3rec_last_ops"); fb = (str_t)GetProcAddress(g, "g3rec_first_bad");

    /* 0. the exports gsst.c asks for, by their exact decorated names */
    spl = LoadLibraryA("3dfxspl3.dll");
    check(spl != NULL, "3dfxspl3.dll loads", NULL);
    if (spl) {
        check(GetProcAddress(spl, "_fxSplashInit@24") && GetProcAddress(spl, "_fxSplashShutdown@0") &&
              GetProcAddress(spl, "_fxSplash@20") && GetProcAddress(spl, "_fxSplashPlug@16"),
              "exports _fxSplashInit@24 _fxSplashShutdown@0 _fxSplash@20 _fxSplashPlug@16", NULL);
        FreeLibrary(spl);
    }

    /* 1. a normal open: 640x480, double-buffered, depth buffer */
    t0 = GetTickCount();
    rc = op(640, 480, 2, 1, 0, 0, 0);
    el = GetTickCount() - t0;
    ct(c);
    sprintf(d, "rc=%d init_calls=%d tris=%d swaps=%d clears=%d bad_state=%d bad_vert=%d final_full=%d %lums last=%s first_bad='%s'",
            rc, c[0], c[1], c[2], c[3], c[4], c[5], c[6], (unsigned long)el, lo(), fb());
    printf("INFO open 640x480: %s\n", d);
    check(rc & 1, "plugin kept loaded after init", d);
    check(c[0] == 0, "fxSplashInit makes no Glide call", d);
    check(c[1] > 2000, "the animation draws triangles", d);
    check(c[2] >= 20 && c[2] <= 400 + 4, "frames between 20 and the cap", d);
    check(c[4] == 0, "every draw in the splash state; clears black; swap interval 1", d);
    check(c[5] == 0, "every vertex on screen, colour 0-255", d);
    check(el >= 1500 && el <= 3500, "a full play lasts 1.5-3.5 s", d);
    check(c[6] == 2 && strlen(lo()) >= 6 && strcmp(lo() + strlen(lo()) - 6, "mCSCSm") == 0,
          "ends by clearing both buffers (colour black, depth far) and swapping each", d);
    check(rc & 2, "Glide state after == before (doSplash's grGlideGetState/SetState)", d);
    check(pl() == 1, "fxSplashPlug returns NULL (no corner logo)", NULL);
    cl();
    check(GetModuleHandleA("3dfxspl3.dll") == NULL, "unloaded cleanly at grSstWinClose", NULL);

    /* 2. FX_GLIDE_NO_SPLASH: Glide calls init only - nothing may be drawn */
    rc = op(640, 480, 2, 1, 1, 0, 0); ct(c);
    sprintf(d, "rc=%d calls=%d tris=%d swaps=%d clears=%d", rc, c[0], c[1], c[2], c[3]);
    check((rc & 1) && c[0] == 0 && c[1] == 0 && c[2] == 0 && c[3] == 0, "FX_GLIDE_NO_SPLASH: loaded, nothing drawn", d);
    cl();

    /* 3. FX_GLIDE_NO_PLUGIN: never loaded */
    rc = op(640, 480, 2, 1, 0, 1, 0); ct(c);
    sprintf(d, "rc=%d tris=%d", rc, c[1]);
    check(!(rc & 1) && c[1] == 0 && GetModuleHandleA("3dfxspl3.dll") == NULL, "FX_GLIDE_NO_PLUGIN: not loaded", d);
    cl();

    /* 4. single-buffered: no full play (nothing to swap into) */
    rc = op(640, 480, 1, 0, 0, 0, 0); ct(c);
    sprintf(d, "tris=%d swaps=%d clears=%d", c[1], c[2], c[3]);
    check(c[1] == 0 && c[2] == 0 && c[3] == 0, "one colour buffer: no splash", d);
    cl();

    /* 5. grSplash(frame N): one frame, no swap (the application swaps) */
    rc = op(1024, 768, 3, 1, 0, 0, 70); ct(c);   /* t = 1166 ms: every letter up */
    sprintf(d, "tris=%d swaps=%d clears=%d bad_state=%d bad_vert=%d", c[1], c[2], c[3], c[4], c[5]);
    check(c[1] == 356 && c[2] == 0 && c[3] == 0 && c[4] == 0 && c[5] == 0, "grSplash(frame 70): one full frame (356 triangles), no swap", d);
    cl();

    /* 6. triple-buffered 1024x768: three closing clears + swaps */
    rc = op(1024, 768, 3, 0, 0, 0, 0); ct(c);
    sprintf(d, "final_full=%d swaps=%d bad_state=%d bad_vert=%d last=%s", c[6], c[2], c[4], c[5], lo());
    check(c[6] == 3 && c[4] == 0 && c[5] == 0 && strcmp(lo() + strlen(lo()) - 6, "CSCSCS") == 0,
          "triple buffer, no depth buffer: three closing clears, depth mask untouched", d);
    cl();

    printf("RESULT pass=%d fail=%d\n", pass, fail);
    return fail ? 1 : 0;
}
