/* test_g2rec_xport.c - TRUE-SOURCE test of g2rec's fake transport (voodoo-cleanroom/voodoo2/
 * tools/g2rec/g2rec_xport.h: _fxV2XGetTransport@4 over a memory FIFO, WP8 step C of
 * voodoo-cleanroom/docs/v2-minigl-plan.md; clean-room lane, 2026-12-22).
 *
 * The header is compiled here exactly as g2rec's fake glide2x.dll compiles it (G2REC_FAKE),
 * over a stand-in for the recorder's runtime that writes the log into a buffer. Asserted, each
 * against what the fault would give:
 *   - the layout: paramIndex -> paramMask, cullStripHdr and vertexBytes for rows the fork's
 *     packet oracle printed (fork_pktref_seq, run as a black box), in both colour forms:
 *     unpacked, the default (the oracle built with GLIDE_PACKED_RGB=0, 2026-12-23) and packed
 *     with G2REC_XPORT_PACKED=1 (as the fork's build.sh builds it, 2026-12-22); all 768 rows of
 *     each are compared live by tests/python/test_g2rec_xport.py when the fork is checked out;
 *   - the state rule: what the fake derives from the combine, depth, fog, hint and cull calls;
 *   - the transport: NULL for another ABI, with no window, with G2REC_XPORT=0; its fields;
 *   - every committed packet decoded into "@pkt3" + "@pv" lines, with no alarm, for
 *     independent triangles, a strip start and continuation, a fan, padding words;
 *   - each check failing loudly ("!!! XPORT"): a word past the committed end, a hole in a
 *     packet, a header slot never written, a header that counts more words than were
 *     committed, a word where a header is due (the header before did not count the words
 *     written), fifoRoom not lowered by the bytes committed, fifoPtr outside the FIFO, a mask
 *     that is not the layout in force, packets committed while the LFB is locked, a bad
 *     makeRoom size, and with G2REC_XPORT_V2TC=1 a Glide draw after packets with no forget().
 *
 *   ./test_g2rec_xport                 the checks; exit 0 = all passed
 *   ./test_g2rec_xport layouts         the fake's 768 unpacked layouts in the oracle's form
 *   ./test_g2rec_xport layouts packed  ... and its 768 packed ones (G2REC_XPORT_PACKED=1)
 *
 * XPORT_HEADER (a quoted path) compiles another copy of the header: how a broken copy is shown
 * to fail these checks.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---- the recorder's runtime, as much of it as the header uses ----------------------------- */
typedef unsigned int rt_u32;
typedef unsigned long DWORD;
enum { C_SETUP = 1, C_MISC, C_SWAP, C_STATE, C_TEX, C_DRAW, C_LFB, C_QUERY, C_ATTR };
typedef struct {
    const char *name;
} rt_fn;

static char g_log[1 << 20];
static size_t g_loglen;
static int rt_on = 1, rt_started = 1;
static rt_u32 rt_frame = 1;
static int fk_locked;
static const char *g_env_xport, *g_env_v2tc, *g_env_words, *g_env_packed;

static void rt_c(char c)
{
    if (g_loglen + 1 < sizeof g_log)
        g_log[g_loglen++] = c;
    g_log[g_loglen] = 0;
}
static void rt_s(const char *s)
{
    while (*s)
        rt_c(*s++);
}
static void rt_u(rt_u32 v)
{
    char b[16];
    snprintf(b, sizeof b, "%u", v);
    rt_s(b);
}
static void rt_i(rt_u32 v)
{
    char b[16];
    snprintf(b, sizeof b, "%d", (int)v);
    rt_s(b);
}
static void rt_xn(rt_u32 v, int digits)
{
    char b[16];
    snprintf(b, sizeof b, "%0*x", digits, v);
    rt_s(b);
}
static void rt_xc(rt_u32 v)
{
    char b[16];
    snprintf(b, sizeof b, "%x", v);
    rt_s(b);
}
static void rt_commit(void)
{
    rt_c('\n');
}
__attribute__((unused)) static void rt_flush(void)
{
}
__attribute__((unused)) static void rt_start(void)
{
    rt_started = 1;
}
static int rt_logs(int cls)
{
    (void)cls;
    return 1;
}
static DWORD rt_getenv(const char *suffix, char *out, DWORD size)
{
    const char *v = !strcmp(suffix, "XPORT") ? g_env_xport
                    : !strcmp(suffix, "XPORT_V2TC") ? g_env_v2tc
                    : !strcmp(suffix, "XPORT_WORDS") ? g_env_words
                    : !strcmp(suffix, "XPORT_PACKED") ? g_env_packed : NULL;
    if (!v || !size)
        return 0;
    snprintf(out, size, "%s", v);
    return (DWORD)strlen(out);
}
static int rt_parse_u(const char *s, rt_u32 *v)
{
    char *end;
    unsigned long u = strtoul(s, &end, 10);
    if (end == s || *end)
        return 0;
    *v = (rt_u32)u;
    return 1;
}
static void rt_bytes_cpy(void *d, const void *s, rt_u32 n)
{
    memcpy(d, s, n);
}
static void rt_bytes_zero(void *d, rt_u32 n)
{
    memset(d, 0, n);
}

/* the export indices the header names (g2rec's own come from gen.py; only identity matters) */
enum {
    I_grSstIdle, I_grDrawTriangle, I_grDrawPolygonVertexList, I_grDrawLine, I_grDrawPoint,
    I_grDrawPolygon, I_grDrawPlanarPolygon, I_grDrawPlanarPolygonVertexList, I_grAADrawTriangle,
    I_grAADrawPolygon, I_grAADrawPolygonVertexList, I_grAADrawLine, I_grAADrawPoint,
    I_grSstWinOpen, I_grSstWinClose, I_grGlideShutdown, I_grColorCombine, I_grAlphaCombine,
    I_grTexCombine, I_grTexCombineFunction, I_grDepthBufferMode, I_grFogMode, I_grHints,
    I_grCullMode, I_grDisableAllEffects, I_grAlphaControlsITRGBLighting, I_grGlideSetState,
    I_grLfbLock, I_grLfbUnlock, I_N
};
static const rt_fn rt_fns[I_N] = {
    {"grSstIdle"}, {"grDrawTriangle"}, {"grDrawPolygonVertexList"}, {"grDrawLine"}, {"grDrawPoint"},
    {"grDrawPolygon"}, {"grDrawPlanarPolygon"}, {"grDrawPlanarPolygonVertexList"},
    {"grAADrawTriangle"}, {"grAADrawPolygon"}, {"grAADrawPolygonVertexList"}, {"grAADrawLine"},
    {"grAADrawPoint"}, {"grSstWinOpen"}, {"grSstWinClose"}, {"grGlideShutdown"},
    {"grColorCombine"}, {"grAlphaCombine"}, {"grTexCombine"}, {"grTexCombineFunction"},
    {"grDepthBufferMode"}, {"grFogMode"}, {"grHints"}, {"grCullMode"}, {"grDisableAllEffects"},
    {"grAlphaControlsITRGBLighting"}, {"grGlideSetState"}, {"grLfbLock"}, {"grLfbUnlock"},
};

#define G2REC_FAKE 1
#define XP_STDCALL
#ifdef XPORT_HEADER
#include XPORT_HEADER
#else
#include "../../voodoo-cleanroom/voodoo2/tools/g2rec/g2rec_xport.h"
#endif

/* ---- the checks ---------------------------------------------------------------------------- */
static int g_fail, g_pass;
#define CHECK(cond, ...) \
    do { \
        if (cond) \
            g_pass++; \
        else { \
            g_fail++; \
            printf("FAIL %s:%d: ", __FILE__, __LINE__); \
            printf(__VA_ARGS__); \
            printf("\n"); \
        } \
    } while (0)

static size_t g_mark;
static void mark(void)
{
    g_mark = g_loglen;
}
static const char *since(void)
{
    return g_log + g_mark;
}
static int count(const char *hay, const char *needle)
{
    int n = 0;
    const char *p = hay;
    while ((p = strstr(p, needle)) != NULL) {
        n++;
        p += strlen(needle);
    }
    return n;
}

/* a Glide call as g2rec's tool_track sees it, before the call itself runs */
static void call(int idx, rt_u32 a0, rt_u32 a1, rt_u32 a2, rt_u32 a3, rt_u32 a4, rt_u32 a5, rt_u32 a6)
{
    rt_u32 a[8] = { a0, a1, a2, a3, a4, a5, a6, 0 };
    xp_track((rt_u32)idx, a);
    if (idx == I_grLfbLock)         /* the fake's own answers run after tool_track */
        fk_locked = 1;
    if (idx == I_grLfbUnlock)
        fk_locked = 0;
}
#define CALL0(i) call(i, 0, 0, 0, 0, 0, 0, 0)
#define CALL1(i, a) call(i, a, 0, 0, 0, 0, 0, 0)

static xp_transport *g_tp;
static rt_u32 g_pm, g_hdr;
static int g_vb;

/* a fresh window and Quake II's textured, Z-buffered state: paramIndex 0x2f, 10 words
   (X Y R G B A Z Wb S0 T0), or 7 with G2REC_XPORT_PACKED=1 (X Y ARGB Z Wb S0 T0) */
static void open_window(int cull)
{
    CALL0(I_grSstWinOpen);
    call(I_grColorCombine, 3, 1, 0, 1, 0, 0, 0);    /* SCALE_OTHER, LOCAL, ITERATED, TEXTURE */
    call(I_grAlphaCombine, 3, 1, 0, 1, 0, 0, 0);
    CALL1(I_grDepthBufferMode, 1);                  /* GR_DEPTHBUFFER_ZBUFFER */
    call(I_grHints, 0, 0x10, 0, 0, 0, 0, 0);        /* STWHINT: ST_DIFF_TMU1 */
    CALL1(I_grCullMode, (rt_u32)cull);
    g_tp = (xp_transport *)g2_xport_get(1);
    if (g_tp) {
        g_pm = *g_tp->paramMask;
        g_hdr = *g_tp->cullStripHdr;
        g_vb = *g_tp->vertexBytes;
    }
}

/* write one packet: header hdr, k vertices of n words (word j of vertex i = 0x3f000000 + i*16 + j),
   pad dummy words; commit `commit` words of it (-1 = all) and lower the room by `room` bytes
   (-1 = the committed bytes) */
static rt_u32 *put(rt_u32 hdr, int k, int n, int pad, int commit, int room)
{
    rt_u32 *p = *g_tp->fifoPtr;
    int i, j, len = 1 + k * n + pad;
    for (i = 0; i < k; i++)
        for (j = 0; j < n; j++)
            p[1 + i * n + j] = 0x3f000000u + (rt_u32)(i * 16 + j);
    for (j = 0; j < pad; j++)
        p[1 + k * n + j] = 0;
    p[0] = hdr;
    if (commit < 0)
        commit = len;
    *g_tp->fifoPtr = p + commit;
    *g_tp->fifoRoom -= room < 0 ? commit * 4 : room;
    return p;
}
static rt_u32 tris_hdr(rt_u32 base, int k)
{
    return base | (rt_u32)k << 6;               /* command 0: BDDBDD */
}

static void test_layouts(void)
{
    /* rows the fork's packet oracle printed (paramIndex, cull, paramMask, cullStripHdr, bytes):
       unpacked, built with GLIDE_PACKED_RGB=0 (2026-12-23) */
    static const rt_u32 urows[][5] = {
        { 0x00, 0, 0x00000000, 0x02000003, 8 },  { 0x01, 0, 0x00000400, 0x02000403, 20 },
        { 0x01, 1, 0x00000400, 0x01800403, 20 }, { 0x02, 0, 0x00000800, 0x02000803, 12 },
        { 0x0f, 0, 0x00003c00, 0x02003c03, 32 }, { 0x0f, 2, 0x00003c00, 0x00803c03, 32 },
        { 0x2f, 0, 0x0000bc00, 0x0200bc03, 40 }, { 0x2f, 1, 0x0000bc00, 0x0180bc03, 40 },
        { 0x2b, 0, 0x0000ac00, 0x0200ac03, 36 }, { 0x0d, 0, 0x00003400, 0x02003403, 28 },
        { 0xa9, 0, 0x0002a400, 0x0202a403, 40 }, { 0xac, 0, 0x0002b000, 0x0202b003, 32 },
        { 0xae, 0, 0x0002b800, 0x0202b803, 36 }, { 0xff, 0, 0x0003fc00, 0x0203fc03, 56 },
        { 0xff, 2, 0x0003fc00, 0x0083fc03, 56 },
    };
    /* packed (G2REC_XPORT_PACKED=1), as the fork's build.sh builds the oracle (2026-12-22) */
    static const rt_u32 rows[][5] = {
        { 0x00, 0, 0x00000000, 0x02000003, 8 },  { 0x00, 1, 0x00000000, 0x01800003, 8 },
        { 0x00, 2, 0x00000000, 0x00800003, 8 },  { 0x02, 0, 0x00000800, 0x02000803, 12 },
        { 0x0f, 0, 0x10003c00, 0x12003c03, 20 }, { 0x0f, 1, 0x10003c00, 0x11803c03, 20 },
        { 0x0f, 2, 0x10003c00, 0x10803c03, 20 }, { 0x2f, 0, 0x1000bc00, 0x1200bc03, 28 },
        { 0xae, 0, 0x0002b800, 0x0202b803, 36 }, { 0xae, 1, 0x0002b800, 0x0182b803, 36 },
        { 0xff, 0, 0x1003fc00, 0x1203fc03, 44 }, { 0xff, 2, 0x1003fc00, 0x1083fc03, 44 },
        { 0x01, 0, 0x10000400, 0x12000403, 12 },
    };
    size_t i;
    xp_packed = 0;
    for (i = 0; i < sizeof urows / sizeof urows[0]; i++) {
        rt_u32 pm, hdr;
        int vb;
        xp_layout_of(urows[i][0], urows[i][1], &pm, &hdr, &vb);
        CHECK(pm == urows[i][2] && hdr == urows[i][3] && vb == (int)urows[i][4],
              "unpacked layout pi 0x%02x cull %u: 0x%08x 0x%08x %d, the oracle printed 0x%08x "
              "0x%08x %u", urows[i][0], urows[i][1], pm, hdr, vb, urows[i][2], urows[i][3],
              urows[i][4]);
    }
    xp_packed = 1;
    for (i = 0; i < sizeof rows / sizeof rows[0]; i++) {
        rt_u32 pm, hdr;
        int vb;
        xp_layout_of(rows[i][0], rows[i][1], &pm, &hdr, &vb);
        CHECK(pm == rows[i][2] && hdr == rows[i][3] && vb == (int)rows[i][4],
              "packed layout pi 0x%02x cull %u: 0x%08x 0x%08x %d, the oracle printed 0x%08x "
              "0x%08x %u", rows[i][0], rows[i][1], pm, hdr, vb, rows[i][2], rows[i][3],
              rows[i][4]);
    }
    xp_packed = 0;
    /* the form is read at grSstWinOpen, from G2REC_XPORT_PACKED */
    g_env_packed = "1";
    CALL0(I_grSstWinOpen);
    CHECK(xp_packed == 1, "G2REC_XPORT_PACKED=1: the form at grSstWinOpen is %u", xp_packed);
    g_env_packed = "0";
    CALL0(I_grSstWinOpen);
    CHECK(xp_packed == 0, "G2REC_XPORT_PACKED=0: the form at grSstWinOpen is %u", xp_packed);
    g_env_packed = NULL;
    CALL0(I_grSstWinOpen);
    CHECK(xp_packed == 0, "no G2REC_XPORT_PACKED: the form at grSstWinOpen is %u", xp_packed);
}

static rt_u32 pi_after(void (*f)(void))
{
    CALL0(I_grSstWinOpen);
    f();
    return xp_pi;
}
static void st_none(void)
{
}
static void st_q2_textured(void)
{
    call(I_grColorCombine, 3, 1, 0, 1, 0, 0, 0);
    call(I_grAlphaCombine, 3, 1, 0, 1, 0, 0, 0);
    CALL1(I_grDepthBufferMode, 1);
    call(I_grHints, 0, 0x10, 0, 0, 0, 0, 0);
}
static void st_lightmapped(void)
{
    /* the colour unit takes the texture (TMU 0 multiplies by TMU 1's), the alpha unit a
       constant: no iterated colour; TMU 0's combine reads "other" */
    call(I_grColorCombine, 3, 8, 1, 1, 0, 0, 0);    /* SCALE_OTHER, ONE, CONSTANT, TEXTURE */
    call(I_grAlphaCombine, 1, 0, 1, 2, 0, 0, 0);    /* LOCAL, -, CONSTANT, CONSTANT */
    call(I_grTexCombine, 0, 3, 5, 0, 0, 0, 0);      /* TMU 0: SCALE_OTHER by TEXTURE_RGB */
    CALL1(I_grDepthBufferMode, 1);
    call(I_grHints, 0, 0x10, 0, 0, 0, 0, 0);
}
static void st_flat_wbuf_fog(void)
{
    call(I_grColorCombine, 1, 0, 1, 0, 0, 0, 0);    /* LOCAL CONSTANT: nothing iterated */
    call(I_grAlphaCombine, 1, 0, 1, 0, 0, 0, 0);
    CALL1(I_grDepthBufferMode, 2);                  /* W buffer */
    CALL1(I_grFogMode, 3);                          /* fog with iterated Z */
}
static void st_alpha_depth(void)
{
    call(I_grColorCombine, 1, 0, 0, 0, 0, 0, 0);    /* LOCAL ITERATED */
    call(I_grAlphaCombine, 1, 0, 2, 0, 0, 0, 0);    /* LOCAL DEPTH: Z as alpha */
}
static void st_disable_all(void)
{
    st_q2_textured();
    CALL1(I_grFogMode, 2);
    CALL0(I_grDisableAllEffects);                   /* depth and fog off again */
}

static void test_state_rule(void)
{
    rt_u32 s0, s1;
    CHECK(pi_after(st_none) == 0x00, "after grSstWinOpen: paramIndex 0x%02x, want 0x00", xp_pi);
    CHECK(pi_after(st_q2_textured) == 0x2f, "Quake II's textured modulate: 0x%02x, want 0x2f "
          "(RGB, A, Z, Wb, S0/T0)", xp_pi);
    CHECK(pi_after(st_lightmapped) == 0xac, "lightmapped: 0x%02x, want 0xac (Z, Wb, S0/T0, S1/T1)",
          xp_pi);
    CHECK(pi_after(st_flat_wbuf_fog) == 0x0c, "W buffer and fog with Z: 0x%02x, want 0x0c", xp_pi);
    CHECK(pi_after(st_alpha_depth) == 0x05, "depth as alpha: 0x%02x, want 0x05 (RGB, Z)", xp_pi);
    CHECK(pi_after(st_disable_all) == 0x2b, "grDisableAllEffects: 0x%02x, want 0x2b", xp_pi);
    /* the serial moves on every layout call, the layout line only when it changed */
    CALL0(I_grSstWinOpen);
    s0 = xp_serial;
    CALL1(I_grCullMode, 0);
    s1 = xp_serial;
    CHECK(s1 != s0, "grCullMode did not move the state serial");
    mark();
    CALL0(I_grSstIdle);
    CHECK(count(since(), "@xport layout") == 0, "an unchanged layout was logged again:\n%s", since());
    CALL1(I_grCullMode, 1);
    mark();
    CALL0(I_grSstIdle);
    CHECK(count(since(), "@xport layout serial=") == 1 && strstr(since(), "cullStripHdr=0x01800003"),
          "grCullMode(GR_CULL_NEGATIVE): no new layout line:\n%s", since());
}

static void test_transport(void)
{
    CALL0(I_grGlideShutdown);
    CHECK(g2_xport_get(1) == NULL, "a transport with no window open");
    CALL0(I_grSstWinOpen);
    CHECK(g2_xport_get(2) == NULL, "a transport for ABI 2");
    g_env_xport = "0";
    CHECK(g2_xport_get(1) == NULL, "a transport with G2REC_XPORT=0");
    g_env_xport = NULL;
    open_window(0);
    CHECK(g_tp != NULL, "no transport for ABI 1 with a window open");
    if (!g_tp)
        return;
    CHECK(g_tp->abi == 1 && g_tp->size == sizeof(xp_transport) && g_tp->flags == 0 &&
          g_tp->makeRoom && g_tp->forget && *g_tp->fifoPtr && *g_tp->fifoRoom == 4096 * 4,
          "the transport's fields: abi %u size %u flags 0x%x room %d", g_tp->abi, g_tp->size,
          g_tp->flags, *g_tp->fifoRoom);
    CHECK(g_pm == 0x0000bc00 && g_hdr == 0x0200bc03 && g_vb == 40,
          "the unpacked layout shown: 0x%08x 0x%08x %d", g_pm, g_hdr, g_vb);
    CHECK(strstr(g_log, "@xport get abi=1 -> p:") != NULL, "no \"@xport get\" line");
    CHECK(strstr(g_log, ", colour unpacked (R G B A floats: the GLIDE_PACKED_RGB=0 build)") != NULL,
          "the \"@xport get\" line does not name the unpacked form");
    g_env_packed = "1";
    mark();
    open_window(0);
    g_env_packed = NULL;
    CHECK(g_tp && g_pm == 0x1000bc00 && g_hdr == 0x1200bc03 && g_vb == 28,
          "G2REC_XPORT_PACKED=1: the layout shown: 0x%08x 0x%08x %d", g_pm, g_hdr, g_vb);
    CHECK(strstr(since(), ", colour packed (G2REC_XPORT_PACKED=1: the GLIDE_PACKED_RGB=1 build)") &&
          strstr(since(), "paramMask=0x1000bc00 cullStripHdr=0x1200bc03 vertexBytes=28"),
          "the packed form is not named and logged:\n%s", since());
}

static void test_good_packets(void)
{
    int n;
    open_window(0);
    if (!g_tp)
        return;
    n = g_vb / 4;
    mark();
    put(tris_hdr(g_hdr, 6), 6, n, 0, -1, -1);                          /* two triangles */
    put(g_hdr | 15u << 6 | 1u << 3, 15, n, 0, -1, -1);                 /* a strip start */
    put(g_hdr | 4u << 6 | 2u << 3, 4, n, 0, -1, -1);                   /* its continuation */
    put(g_hdr | 1u << 22 | 5u << 6 | 1u << 3, 5, n, 0, -1, -1);        /* a fan start */
    put(tris_hdr(g_hdr, 3) | 2u << 29, 3, n, 2, -1, -1);               /* two dummy words */
    CALL0(I_grSstIdle);
    CHECK(count(since(), "!!!") == 0 && xp_nalarm == 0, "an alarm on good packets:\n%s", since());
    CHECK(count(since(), "@pkt3 ") == 5, "%d @pkt3 lines, want 5", count(since(), "@pkt3 "));
    CHECK(count(since(), "@pv ") == 6 + 15 + 4 + 5 + 3, "%d @pv lines, want 33", count(since(), "@pv "));
    CHECK(strstr(since(), "@pkt3 hdr=0x0200bd83 cmd=tris k=6 words=10 pmask=0x0000bc00 pc=0 fan=0 cull=0 neg=0 nopp=1\n") != NULL,
          "the independent triangles' line:\n%s", since());
    CHECK(strstr(since(), "cmd=start k=15 ") && strstr(since(), "cmd=cont k=4 ") &&
          strstr(since(), "hdr=0x0240bd4b cmd=start k=5 words=10 pmask=0x0000bc00 pc=0 fan=1 "),
          "the strip and fan lines:\n%s", since());
    CHECK(strstr(since(), " pad=2\n") != NULL, "the dummy words are not named");
    CHECK(strstr(since(), "@pv 3f000000 3f000001 3f000002 3f000003 3f000004 3f000005 3f000006 3f000007 3f000008 3f000009\n@pv 3f000010 ") != NULL,
          "the vertex words are not logged in order:\n%.400s", since());
    /* the packed form: one colour word, 7 words a vertex */
    g_env_packed = "1";
    open_window(0);
    g_env_packed = NULL;
    if (!g_tp)
        return;
    mark();
    put(tris_hdr(g_hdr, 6), 6, g_vb / 4, 0, -1, -1);
    CALL0(I_grSstIdle);
    CHECK(count(since(), "!!!") == 0, "an alarm on a good packed packet:\n%s", since());
    CHECK(strstr(since(), "@pkt3 hdr=0x1200bd83 cmd=tris k=6 words=7 pmask=0x1000bc00 pc=1 fan=0 cull=0 neg=0 nopp=1\n") &&
          strstr(since(), "@pv 3f000000 3f000001 3f000002 3f000003 3f000004 3f000005 3f000006\n@pv 3f000010 "),
          "the packed packet's lines:\n%s", since());
}

/* the end line's hash= is FNV-1a over every committed word, in order, and moves with one word */
static rt_u32 fnv_words(rt_u32 h, const rt_u32 *p, int n)
{
    int i;
    for (i = 0; i < n; i++)
        h = (h ^ p[i]) * 16777619u;
    return h;
}
static void test_hash(void)
{
    rt_u32 h0, want, *p;
    int n, len;
    open_window(0);
    if (!g_tp)
        return;
    n = g_vb / 4;
    len = 1 + 6 * n;
    CALL0(I_grSstIdle);
    h0 = xp_hash;
    p = put(tris_hdr(g_hdr, 6), 6, n, 0, -1, -1);
    want = fnv_words(h0, p, len);
    CALL0(I_grSstIdle);
    CHECK(xp_hash == want, "hash 0x%08x after one packet, FNV-1a of its %d words gives 0x%08x",
          xp_hash, len, want);
    p = put(tris_hdr(g_hdr, 6), 6, n, 0, 0, 0);     /* the same packet, one word changed */
    p[1 + 5 * n] ^= 1u;
    *g_tp->fifoPtr = p + len;
    *g_tp->fifoRoom -= len * 4;
    CALL0(I_grSstIdle);
    CHECK(xp_hash == fnv_words(want, p, len) && xp_hash != fnv_words(want, p - len, len),
          "the hash does not follow a changed word: 0x%08x", xp_hash);
}

/* one bad case: what it writes, the alarm it must raise */
static void bad(const char *what, const char *alarm, void (*f)(void))
{
    rt_u32 a0;
    open_window(0);
    if (!g_tp)
        return;
    a0 = xp_nalarm;
    mark();
    f();
    CALL0(I_grSstIdle);
    CHECK(strstr(since(), alarm) != NULL && xp_nalarm > a0, "%s: no \"%s\" alarm:\n%s", what,
          alarm, since());
}
static void b_past_end(void)
{
    rt_u32 *p = put(tris_hdr(g_hdr, 3), 3, g_vb / 4, 0, -1, -1);
    p[1 + 3 * (g_vb / 4) + 5] = 0x40000000u;        /* a store after the committed end */
}
static void b_hole(void)
{
    rt_u32 *p = put(tris_hdr(g_hdr, 3), 3, g_vb / 4, 0, -1, -1);
    p[4] = XP_CANARY;                               /* word 4 never written */
}
static void b_no_header(void)
{
    rt_u32 *p = *g_tp->fifoPtr;
    *g_tp->fifoPtr = p + 8;                         /* nothing written at all */
    *g_tp->fifoRoom -= 32;
}
static void b_short(void)
{
    put(tris_hdr(g_hdr, 3), 3, g_vb / 4, 0, 1 + 2 * (g_vb / 4), -1);   /* the header counts 3 */
}
static void b_uncounted(void)
{
    rt_u32 *p = put(tris_hdr(g_hdr, 3), 3, g_vb / 4, 0, -1, -1);
    p[1 + 3 * (g_vb / 4)] = 0x3f800000u;            /* one more word, committed: no header */
    *g_tp->fifoPtr += 1;
    *g_tp->fifoRoom -= 4;
}
static void b_room(void)
{
    put(tris_hdr(g_hdr, 3), 3, g_vb / 4, 0, -1, 0);   /* the room not lowered */
}
static void b_outside(void)
{
    *g_tp->fifoPtr = xp_mem + xp_words + 1;
}
static void b_mask(void)
{
    put(tris_hdr(g_hdr, 3) & ~(1u << 15), 3, g_vb / 4 - 2, 0, -1, -1);    /* no S0/T0 */
}
static void b_locked(void)
{
    CALL0(I_grLfbLock);
    put(tris_hdr(g_hdr, 3), 3, g_vb / 4, 0, -1, -1);
    CALL0(I_grLfbUnlock);
}
static void b_makeroom(void)
{
    g_tp->makeRoom(0);
}
static void b_reserved_cmd(void)
{
    put(g_hdr | 3u << 6 | 3u << 3, 3, g_vb / 4, 0, -1, -1);   /* command 3 is reserved */
}

static void test_alarms(void)
{
    bad("a word past the committed end", "!!! XPORT a word past the committed end: 1 word(s)", b_past_end);
    bad("a hole", "!!! XPORT hole: word 4 of a 31-word packet was never written", b_hole);
    bad("no header", "!!! XPORT hole: the header slot was never written", b_no_header);
    bad("a header counting more than was committed", "!!! XPORT a header counts 31 words; 21 were committed", b_short);
    bad("an uncounted word", "!!! XPORT no packet 3 header where one is due (the header before did not count the words written) - word 0x3f800000", b_uncounted);
    bad("the room", "!!! XPORT fifoRoom is 16384 bytes; the 31 word(s) committed leave 16260", b_room);
    bad("fifoPtr outside", "!!! XPORT fifoPtr moved outside the FIFO", b_outside);
    bad("another mask", "!!! XPORT a packet's parameter mask 0x00003c00 is not the layout in force (0x0000bc00)", b_mask);
    bad("the LFB lock", "!!! XPORT packets committed while the LFB is locked - at grLfbUnlock", b_locked);
    bad("makeRoom(0)", "!!! XPORT makeRoom(0)", b_makeroom);
    bad("a reserved command", "!!! XPORT no packet 3 header where one is due", b_reserved_cmd);

    /* G2REC_XPORT_V2TC=1: a Glide draw after packets needs forget() first */
    g_env_v2tc = "1";
    open_window(0);
    if (g_tp) {
        rt_u32 a0 = xp_nalarm;
        CHECK(g_tp->flags == 1, "flags 0x%x with G2REC_XPORT_V2TC=1", g_tp->flags);
        mark();
        put(tris_hdr(g_hdr, 3), 3, g_vb / 4, 0, -1, -1);
        g_tp->forget();
        CALL0(I_grDrawTriangle);
        CHECK(xp_nalarm == a0, "forget() then a draw raised an alarm:\n%s", since());
        put(tris_hdr(g_hdr, 3), 3, g_vb / 4, 0, -1, -1);
        CALL0(I_grSstIdle);                         /* not a draw: no alarm yet */
        CHECK(xp_nalarm == a0, "a non-draw call after packets raised an alarm:\n%s", since());
        CALL0(I_grDrawTriangle);
        CHECK(xp_nalarm == a0 + 1 && strstr(since(), "!!! XPORT a Glide draw after packets with no forget() (vertex continuation is live) - grDrawTriangle"),
              "no alarm for a draw after packets with no forget():\n%s", since());
    }
    g_env_v2tc = NULL;

    /* the room wraps: makeRoom past the end starts the FIFO over, with no alarm */
    open_window(0);
    if (g_tp) {
        rt_u32 a0 = xp_nalarm, w0 = xp_nwrap;
        int i;
        for (i = 0; i < 200; i++) {
            if (*g_tp->fifoRoom < 1 + 15 * g_vb)
                g_tp->makeRoom(4 + 15 * g_vb);
            put(tris_hdr(g_hdr, 15), 15, g_vb / 4, 0, -1, -1);
        }
        CALL0(I_grSstIdle);
        CHECK(xp_nalarm == a0 && xp_nwrap > w0, "wrapping: %u alarm(s), %u wrap(s)",
              xp_nalarm - a0, xp_nwrap - w0);
    }
    /* the end line */
    mark();
    CALL0(I_grGlideShutdown);
    CHECK(strstr(since(), "@xport end at=grGlideShutdown gets=") != NULL, "no \"@xport end\" line:\n%s",
          since());
    {
        char want[32];
        snprintf(want, sizeof want, " hash=0x%08x alarms=", xp_hash);
        CHECK(strstr(since(), want) != NULL, "the end line does not carry%s:\n%s", want, since());
    }
}

int main(int argc, char **argv)
{
    if (argc > 1 && !strcmp(argv[1], "layouts")) {
        rt_u32 pi, cull;
        xp_packed = argc > 2 && !strcmp(argv[2], "packed");
        for (pi = 0; pi < 256; pi++)
            for (cull = 0; cull < 3; cull++) {
                rt_u32 pm, hdr;
                int vb;
                xp_layout_of(pi, cull, &pm, &hdr, &vb);
                printf("layout paramIndex=0x%02x cull=%u paramMask=0x%08x cullStripHdr=0x%08x "
                       "vertexBytes=%d\n", pi, cull, pm, hdr, vb);
            }
        return 0;
    }
    test_layouts();
    test_state_rule();
    test_transport();
    test_good_packets();
    test_hash();
    test_alarms();
    printf("test_g2rec_xport: %d passed, %d failed\n", g_pass, g_fail);
    return g_fail ? 1 : 0;
}
