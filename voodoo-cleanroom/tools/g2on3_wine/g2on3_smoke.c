/* g2on3_smoke.c - drive OUR glide2x.dll (glide2x/g2on3) the way a Glide 2 game
 * does, over g3rec (a recording fake glide3x.dll built from g2on3.c's own
 * G3_FUNCS table), and check every Glide 3 call it produced. Off-box only:
 * runs under Wine (g2on3_wine.sh). Proves the ABI (MSVC "_grX@N" names
 * resolve, stdcall stack cleanup), the zero-copy vertex path, and the
 * translations; nothing about hardware.
 *
 * Prints "ok"/"FAIL" per check and "RESULT pass=N fail=M"; exit 1 on a fail.
 */
#include <windows.h>
#include <stdio.h>
#include <string.h>

typedef struct { float x, y, z, r, g, b, ooz, a, oow; struct { float sow, tow, oow; } tmu[2]; } V;
typedef struct { long smallLod, largeLod, aspect, format; void *data; } TI;

static HMODULE g2, g3;
static const char *(*rec_get)(void);
static void (*rec_clear)(void);
static int (*rec_last_set)(void);
static int npass, nfail;
static char cbmsg[256];

static FARPROC need(const char *name)
{
    FARPROC p = GetProcAddress(g2, name);
    if (!p) { printf("FAIL export %s missing\n", name); nfail++; }
    return p;
}
#define G2(ret, name, n, args) ret (__stdcall *name) args = (ret (__stdcall *) args)need("_" #name "@" #n)

static void expect(const char *what, const char *line)
{
    const char *r = rec_get();
    if (strstr(r, line)) { npass++; printf("ok   %s\n", what); }
    else { nfail++; printf("FAIL %s: wanted \"%s\" in:\n%s\n", what, line, r); }
}
static void check(const char *what, int cond) { if (cond) { npass++; printf("ok   %s\n", what); } else { nfail++; printf("FAIL %s\n", what); } }
static void __cdecl errcb(const char *m, long fatal) { (void)fatal; lstrcpynA(cbmsg, m, sizeof cbmsg); }

int main(int argc, char **argv)
{
    char line[256], ver[80];
    long hw[37];
    V v[4]; int ilist[4] = { 3, 2, 1, 0 };
    TI ti;
    unsigned char st[312], stcopy[312];
    const char *dll = argc > 1 ? argv[1] : "glide2x.dll";

    g2 = LoadLibraryA(dll);
    if (!g2) { printf("FAIL cannot load %s (%lu)\n", dll, GetLastError()); return 1; }
    {
        G2(void, grGlideInit, 0, (void));
        G2(void, grGlideShutdown, 0, (void));
        G2(void, grGlideGetVersion, 4, (char *));
        G2(long, grSstQueryHardware, 4, (long *));
        G2(long, grSstWinOpen, 28, (unsigned long, long, long, long, long, int, int));
        G2(void, grSstWinClose, 0, (void));
        G2(void, grHints, 8, (long, unsigned long));
        G2(void, grTexCombine, 28, (long, long, long, long, long, long, long));
        G2(void, grDrawTriangle, 12, (const V *, const V *, const V *));
        G2(void, grDrawPolygonVertexList, 8, (int, const V *));
        G2(void, grDrawPolygon, 12, (int, const int *, const V *));
        G2(void, grTexSource, 16, (long, unsigned long, unsigned long, TI *));
        G2(void, grFogMode, 4, (unsigned long));
        G2(long, grLfbWriteRegion, 32, (long, unsigned long, unsigned long, long, unsigned long, unsigned long, long, void *));
        G2(void, grTexDownloadTable, 12, (long, long, void *));
        G2(void, grTexNCCTable, 8, (long, long));
        G2(void, grGlideGetState, 4, (void *));
        G2(void, grGlideSetState, 4, (const void *));
        G2(void, grDepthBiasLevel, 4, (unsigned long));   /* FxI16 by the API; the caller's upper bits are junk */
        G2(void, grBufferClear, 12, (unsigned long, unsigned long, unsigned long));
        G2(int,  grBufferNumPending, 0, (void));
        G2(void, grSstIdle, 0, (void));
        G2(void, grTexDownloadMipMapLevel, 32, (long, unsigned long, long, long, long, long, unsigned long, void *));
        G2(void, grConstantColorValue4, 16, (float, float, float, float));
        G2(void, guColorCombineFunction, 4, (long));
        G2(void, grErrorSetCallback, 4, (void *));
        G2(void, guTexMemReset, 0, (void));
        G2(unsigned long, grSstScreenWidth, 0, (void));
        G2(void, grAADrawLine, 8, (const V *, const V *));
        if (nfail) goto done;
        /* every export also answers undecorated, as AmigaMerlin's and 3dfx's do */
        check("undecorated grDrawTriangle resolves to the same code",
              GetProcAddress(g2, "grDrawTriangle") == (FARPROC)grDrawTriangle);

        grGlideInit();
        g3 = GetModuleHandleA("glide3x.dll");
        if (!g3) { printf("FAIL glide3x.dll (g3rec) was not loaded by glide2x.dll\n"); return 1; }
        rec_get = (void *)GetProcAddress(g3, "g3rec_get");
        rec_clear = (void *)GetProcAddress(g3, "g3rec_clear");
        rec_last_set = (void *)GetProcAddress(g3, "g3rec_last_set");
        if (!rec_get || !rec_clear || !rec_last_set) { printf("FAIL the loaded glide3x.dll is not g3rec\n"); return 1; }

        memset(hw, 0x5a, sizeof hw);
        check("grSstQueryHardware TRUE", grSstQueryHardware(hw) != 0);
        check("hwconfig: 1 board, type VOODOO, 32 MB, 2 TMUs, TMU 16 MB",
              hw[0] == 1 && hw[1] == 0 && hw[2] == 32 && hw[4] == 2 && hw[7] == 16 && hw[9] == 16);
        grGlideGetVersion(ver);
        check("version starts with 2.60.00.0415 g2on3", strncmp(ver, "2.60.00.0415 g2on3", 18) == 0);

        grErrorSetCallback((void *)errcb);
        rec_clear();
        check("grSstWinOpen TRUE", grSstWinOpen(0, 7, 0, 0, 0, 2, 1) != 0);
        expect("open passes Glide 2's arguments through", "grSstWinOpen 0 7 0 0 0 2 1");
        expect("layout: XY at 0", "grVertexLayout 1 0 1");
        expect("layout: depth is ooz (24), not z", "grVertexLayout 2 18 1");
        expect("layout: Q is oow (32)", "grVertexLayout 4 20 1");
        expect("layout: ST0 at 36", "grVertexLayout 40 24 1");
        expect("layout: ST1 off without a hint", "grVertexLayout 41 30 0");

        rec_clear();
        grHints(0, 0x10);                                   /* GR_STWHINT_ST_DIFF_TMU1 */
        expect("STWHINT ST_DIFF_TMU1 enables ST1", "grVertexLayout 41 30 1");
        grHints(0, 0);
        rec_clear();
        grTexCombine(0, 3, 8, 3, 8, 0, 0);                  /* TMU0 pass-through */
        grTexCombine(1, 1, 0, 1, 0, 0, 0);                  /* TMU1 decal */
        expect("only TMU1 texturing enables ST1 (Glide 2 sends its s/t)", "grVertexLayout 41 30 1");

        memset(v, 0, sizeof v);
        rec_clear();
        grDrawTriangle(&v[0], &v[1], &v[2]);
        sprintf(line, "grDrawTriangle %lx %lx %lx", (unsigned long)&v[0], (unsigned long)&v[1], (unsigned long)&v[2]);
        expect("grDrawTriangle hands Glide 3 the game's own vertices (zero copy)", line);
        grDrawPolygonVertexList(4, v);
        sprintf(line, "grDrawVertexArrayContiguous 3 4 %lx 3c", (unsigned long)v);
        expect("polygon list = one contiguous GR_POLYGON, stride 60", line);
        rec_clear();
        grDrawPolygon(4, ilist, v);
        expect("indexed polygon = one grDrawVertexArray GR_POLYGON", "grDrawVertexArray 3 4 ");
        rec_clear();
        grAADrawLine(&v[0], &v[1]);
        expect("AA line wraps GR_AA_ORDERED on", "grEnable 1");
        expect("AA line wraps GR_AA_ORDERED off", "grDisable 1");

        rec_clear();
        ti.smallLod = 8; ti.largeLod = 0; ti.aspect = 3; ti.format = 0xd; ti.data = 0;
        grTexSource(0, 0x1000, 3, &ti);
        check("grTexSource leaves the game's GrTexInfo alone", ti.largeLod == 0 && ti.smallLod == 8);
        expect("grTexSource converts LODs (the stub sees a copy)", "grTexSource 0 1000 3 ");
        grTexDownloadMipMapLevel(0, 0, 0, 0, 3, 0xd, 3, 0);
        expect("mip level: GR_LOD_256 -> LOG2 8, aspect 1x1 -> 0", "grTexDownloadMipMapLevel 0 0 8 8 0 d 3 0");

        rec_clear();
        grFogMode(1);
        expect("fog: iterated alpha -> GR_FOG_WITH_ITERATED_ALPHA_EXT", "grFogMode 4");
        grLfbWriteRegion(1, 2, 3, 4, 5, 6, 7, (void *)0x88);
        expect("LFB write gains pixelPipeline FALSE", "grLfbWriteRegion 1 2 3 4 5 6 0 7 88");
        grTexDownloadTable(1, 2, (void *)0x99);
        expect("table download drops the TMU", "grTexDownloadTable 2 99");
        grTexNCCTable(1, 1);
        expect("NCC table select drops the TMU", "grTexNCCTable 1");
        grDepthBiasLevel(0xabcd0010);
        expect("depth bias: only Glide 2's 16 bits, sign-extended (+16)", "grDepthBiasLevel 10");
        grDepthBiasLevel(0x1234ffff);
        expect("depth bias: 0xffff is -1", "grDepthBiasLevel ffffffff");
        grBufferClear(0x112233, 0x44, 0xdead1234);
        expect("buffer clear: depth is 16 bits", "grBufferClear 112233 44 1234");
        check("grBufferNumPending via grGet", grBufferNumPending() == 1);
        grSstIdle();
        expect("grSstIdle = grFinish", "grFinish");
        grConstantColorValue4(255.0f, 1.0f, 2.0f, 3.0f);
        expect("constant colour 4 packed ARGB", "grConstantColorValue ff010203");
        guColorCombineFunction(0x6);
        expect("guColorCombineFunction TEXTURE_TIMES_ITRGB", "grColorCombine 3 1 0 1 0");
        check("grSstScreenWidth from the viewport", grSstScreenWidth() == 640);

        /* state: save into the game's buffer, copy it by value, restore the copy */
        grGlideGetState(st);
        memcpy(stcopy, st, sizeof st);
        grGlideGetState(st + 0);                            /* same buffer again: reuses the slot */
        grGlideSetState(st);
        check("GrState restore hands back the saved Glide 3 state", rec_last_set() == 0x41);
        cbmsg[0] = 0;
        grGlideSetState(stcopy);                            /* overwritten since: refused */
        check("a stale GrState copy is refused loudly", strstr(cbmsg, "cannot restore") != NULL);

        cbmsg[0] = 0;
        guTexMemReset();
        check("an unported gu* call reaches the game's error callback", strstr(cbmsg, "guTexMemReset") != NULL);

        rec_clear();
        grSstWinClose();
        expect("close passes our context to Glide 3", "grSstWinClose 600d");
        grGlideShutdown();
        expect("shutdown", "grGlideShutdown");
    }
done:
    printf("RESULT pass=%d fail=%d\n", npass, nfail);
    return nfail ? 1 : 0;
}
