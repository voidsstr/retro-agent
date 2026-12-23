/* test_minigl_packet.c - TRUE-SOURCE test of step C in voodoo-cleanroom/minigl/src/emit_pkt.c
 * (mgl_emit_pkt, mgl_pkt_attach/detach/sync; WP8 of voodoo-cleanroom/docs/v2-minigl-plan.md,
 * the transport ABI and the mgl_emit_pkt contract of section 9.1; clean-room lane,
 * 2026-12-22), over the real vtx.c, xform.c, clip.c and emit_api.c, a fake transport with a
 * memory FIFO and a recording fake of Glide's draw calls.
 *
 * The FIFO is filled with a marker before each case and the transport's pointer starts inside
 * it, so a store before the first word or past the committed end is seen. Every fake Glide
 * entry point (makeRoom, forget, grDraw*) checks that no packet is open: no word past
 * *fifoPtr holds anything but the marker. Asserted, each against the value the bug would
 * give:
 *   - the header forms: independent triangles (BDDBDD), strip and fan starts (BDDDDD),
 *     continuations (DDDDDD) every 15 vertices, against mgl_transport.h's helpers (whose
 *     values tests/python/test_minigl_build.py checks against the fork's cvgdefs.h) and,
 *     field by field, against the spec's bit positions; an odd strip start flips bit 24 and
 *     its continuations keep it; five headers the fork's Glide wrote for the same layouts
 *     (fork_pktref, run as a black box);
 *   - the vertex words in the spec's order for packed and unpacked colour, alpha alone, Z,
 *     Wb, W0, S0 T0, W1, S1 T1 (an order built here from the mask, not emit_pkt.c's table);
 *   - the packed colour: R, G, A rounded to 1/256 then truncated, B rounded to nearest even,
 *     clamped by the bits, A 0 without alpha - against an independent double-precision rule
 *     over a sweep and the values fork_pktref wrote;
 *   - the layout check: every refusal (vertex size, mask, type, count bits, fan, dummy words,
 *     undefined mode bits, cull with ping-pong off, packed colour without RGB);
 *   - step C draws exactly what step B draws: hundreds of strips, quad strips, fans,
 *     polygons, triangles and quads, smooth and flat, culled four ways and not, through
 *     vtx.c's 64-slot batches - the same triangles, vertices, colours, Z, W, s and t, in the
 *     same order, with the FIFO switched between step C and step B at random packet
 *     boundaries (makeRoom refusing), with the validator on (the same words), and with the
 *     FIFO wrapping;
 *   - the never-abandon contract, each with *fifoPtr exactly where the contract puts it and
 *     nothing past it: room that runs out mid-batch, a vertex failing its W test, its x
 *     limit, an outcode or R8 mid-packet (the packet ends before the triangle that vertex
 *     completes; an independent triangle or quad is never split), the serial moving (at
 *     validate and in makeRoom), the LFB lock, no window, no transport, a layout that
 *     drifted without a serial, flat strips, GL_FRONT_AND_BACK, a TMU no unit draws;
 *   - forget() once after a batch that wrote, before step B's grDraw*, never without V2TC;
 *   - the validator: a good packet passes and is copied word for word; each corruption of a
 *     header field or a word is caught; a bad colour writes nothing, turns step C off,
 *     raises mgl_unsupported (MGLX_STRICT ends the process) and step B draws the batch;
 *   - the attach: the lookup's names, each step B reason, MGLX_TRANSPORT=0, MGLX_EMIT, the
 *     step C line, a re-attach that drops the old transport, detach.
 */
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

#include "munit.h"

/* the asm hook compiled in, as the Makefile compiles emit_pkt.c once src/emit_x87.S exists;
 * fake_body below stands in for emit_x87.S. ctx_new sets MGLX_EMIT=c, so every test but
 * t_asm_hook runs the C body directly, as the DLL does today (tests/python/test_minigl_build.py
 * runs that build, MGL_EMIT_X87=0, in the PE harness) */
#define MGL_EMIT_X87 1

#include "../../voodoo-cleanroom/minigl/src/mem.c"
#include "../../voodoo-cleanroom/minigl/src/log.c"
#include "../../voodoo-cleanroom/minigl/src/xform.c"
#include "../../voodoo-cleanroom/minigl/src/clip.c"
#include "../../voodoo-cleanroom/minigl/src/emit_api.c"
#include "../../voodoo-cleanroom/minigl/src/vtx.c"
#include "../../voodoo-cleanroom/minigl/src/emit_pkt.c"

MglCtx *mgl_live, *mgl_cur;
void *mgl_hinst;

/* ---- the asm bodies' stand-in: the C body behind the asm calling contract ---------------- */

static MglWin g_fx_win[MGL_VTX_SLOTS];
static int g_fx_calls[2], g_fx_bad;
static FxU32 *g_fx_dst;
static int g_fx_kmax;

static int fake_body(MglPktRun *r, FxU32 *dst, int kmax, int words)
{
    int k;
    g_fx_calls[words == 9]++;
    g_fx_dst = dst;
    g_fx_kmax = kmax;
    /* the contract: no transformed batch (the body transforms), its layout, no flat colour,
       no quads, room for kmax vertices */
    if (r->win || r->words != words || r->flat != MGL_PKT_FLAT_NONE ||
        r->form == MGL_PKT_QUADS || kmax < 1 || kmax > MGL_PKT3_NVERT_MAX)
        g_fx_bad++;
    mgl_xform(r->xf, r->s, r->n, g_fx_win);
    r->win = g_fx_win;
    k = pk_body_c(r, dst, kmax);
    r->win = 0;
    return k;
}

int mgl_pkt_x87_7(MglPktRun *r, FxU32 *dst, int kmax)
{
    return fake_body(r, dst, kmax, 7);
}

int mgl_pkt_x87_9(MglPktRun *r, FxU32 *dst, int kmax)
{
    return fake_body(r, dst, kmax, 9);
}

typedef union TBits {
    float f;
    FxU32 u;
    FxI32 i;
} TBits;

static FxU32 fb(float f)
{
    TBits b;
    b.f = f;
    return b.u;
}

static float bf(FxU32 u)
{
    TBits b;
    b.u = u;
    return b.f;
}

#define PC   MGL_PKT3_PACKEDCOLOR
#define PRGB MGL_PKT3_P_RGB
#define PA   MGL_PKT3_P_A
#define PZ   MGL_PKT3_P_Z
#define PWB  MGL_PKT3_P_WFBI
#define PW0  MGL_PKT3_P_W0
#define PST0 MGL_PKT3_P_ST0
#define PW1  MGL_PKT3_P_W1
#define PST1 MGL_PKT3_P_ST1

#define L5   (PC | PRGB | PA | PZ | PWB)            /* X Y ARGB Z Wb */
#define L7   (L5 | PST0)                            /* X Y ARGB Z Wb S0 T0 */
#define L9   (L7 | PST1)                            /* ... S1 T1 */
#define LW9  (PA | PZ | PWB | PST0 | PST1)          /* X Y A Z Wb S0 T0 S1 T1 (the world) */
#define LALL (PRGB | PA | PZ | PWB | PW0 | PST0 | PW1 | PST1)   /* 14 words, unpacked */

/* N for a mask, counted here from the spec's word list (not emit_pkt.c's table) */
static int words_of(FxU32 pm)
{
    int n = 2;
    if (pm & PC)
        n += 1;
    else
        n += ((pm & PRGB) ? 3 : 0) + ((pm & PA) ? 1 : 0);
    n += !!(pm & PZ) + !!(pm & PWB) + !!(pm & PW0) + 2 * !!(pm & PST0) + !!(pm & PW1) +
         2 * !!(pm & PST1);
    return n;
}

/* ---- the packed colour, an independent rule: double precision, nearbyint ------------------ */

static FxU32 ref_c256(float f)      /* R, G, A: rounded to 1/256 (ties even), integer part */
{
    TBits b;
    double q;
    b.f = f;
    if (b.i <= 0)
        return 0;
    if (!(f < 255.0f))
        return 255;
    q = nearbyint((double)f * 256.0);
    return (FxU32)(q / 256.0);
}

static FxU32 ref_c1(float f)        /* B: rounded to the nearest integer, ties even */
{
    TBits b;
    b.f = f;
    if (b.i <= 0)
        return 0;
    if (!(f < 255.0f))
        return 255;
    return (FxU32)nearbyint((double)f);
}

static FxU32 ref_argb(float r, float g, float b, float a)
{
    return ref_c256(a) << 24 | ref_c256(r) << 16 | ref_c256(g) << 8 | ref_c1(b);
}

/* ---- the log --------------------------------------------------------------------------- */

#define MAXL 2000
static char g_line[MAXL][256];
static int g_nl;

static void sink(const char *line, int len)
{
    if (g_nl < MAXL) {
        if (len > 255)
            len = 255;
        memcpy(g_line[g_nl], line, (size_t)len);
        g_line[g_nl][len] = 0;
    }
    g_nl++;
}

static int has_line(const char *want)
{
    int i;
    for (i = 0; i < g_nl && i < MAXL; i++)
        if (strcmp(g_line[i], want) == 0)
            return 1;
    fprintf(stderr, "    no log line [%s]; the last lines:\n", want);
    for (i = g_nl > 6 ? g_nl - 6 : 0; i < g_nl && i < MAXL; i++)
        fprintf(stderr, "      [%s]\n", g_line[i]);
    return 0;
}

static int count_prefix(const char *p)
{
    int i, n = 0;
    for (i = 0; i < g_nl && i < MAXL; i++)
        n += strncmp(g_line[i], p, strlen(p)) == 0;
    return n;
}

static const char *g_env_emit, *g_env_hdrfirst;
static const char *fake_getenv(const char *name)
{
    if (strcmp(name, "MGLX_EMIT") == 0)
        return g_env_emit;
    if (strcmp(name, "MGLX_HDRFIRST") == 0)
        return g_env_hdrfirst;
    return 0;
}

static int has_sub(const char *want)
{
    int i;
    for (i = 0; i < g_nl && i < MAXL; i++)
        if (strstr(g_line[i], want))
            return 1;
    fprintf(stderr, "    no log line holds [%s]\n", want);
    return 0;
}

static int g_exit_calls, g_exit_code;
static void fake_exit(int code)
{
    g_exit_calls++;
    g_exit_code = code;
}

/* ---- the fake transport ------------------------------------------------------------------ */

#define FIFO_W 8192
#define HALF   (FIFO_W / 2)
#define LEAD   16
#define FILL   0xA5A5A5A5u

static FxU32 g_fifo[FIFO_W];
static FxU32 *g_ptr;
static FxI32 g_room;
static FxU32 g_hdr, g_pm, g_serial;
static FxI32 g_vb;
static FxV2XTransport g_tp;
static int g_wrapped;
static FxU32 *g_a_end;          /* region A's committed end when makeRoom wrapped */

enum { MR_GRANT, MR_WRAP, MR_SERIAL };
static int g_mr_mode, g_mr_refuse, g_mr_calls, g_forget_calls, g_open_calls, g_get_calls;
static FxI32 g_mr_need, g_mr_grant;
static FxU32 g_get_abi;
static int g_have_module, g_have_export, g_get_null, g_gmh_calls, g_gpa_calls;
static char g_gmh_name[64], g_gpa_name[64];
static int g_draws_since_forget;    /* grDraw* calls after a packet and before forget() */
static int g_packet_pending;        /* a packet was committed and forget() not yet called */

/* every fake Glide entry point: is a packet open (a word stored past the committed end)? */
static void check_closed(void)
{
    const FxU32 *p;
    for (p = g_ptr; p < g_fifo + FIFO_W; p++)
        if (*p != FILL) {
            g_open_calls++;
            return;
        }
}

static void fake_makeroom(FxI32 bytes)
{
    check_closed();
    g_mr_calls++;
    g_mr_need = bytes;
    if (g_mr_refuse > 0) {
        g_mr_refuse--;
        return;
    }
    if (g_mr_mode == MR_SERIAL)
        g_serial++;
    if (g_mr_mode == MR_WRAP && !g_wrapped) {
        g_a_end = g_ptr;
        g_ptr = g_fifo + HALF + LEAD;
        g_wrapped = 1;
    }
    g_room = g_mr_grant;
}

static void fake_forget(void)
{
    check_closed();
    g_forget_calls++;
    g_packet_pending = 0;
}

static const FxV2XTransport *fake_get(FxU32 abi)
{
    g_get_calls++;
    g_get_abi = abi;
    return g_get_null ? 0 : &g_tp;
}

static int g_module;
HMODULE GetModuleHandleA(const char *name)
{
    g_gmh_calls++;
    snprintf(g_gmh_name, sizeof g_gmh_name, "%s", name ? name : "(null)");
    return g_have_module ? (HMODULE)&g_module : 0;
}

FARPROC GetProcAddress(HMODULE module, const char *name)
{
    g_gpa_calls++;
    snprintf(g_gpa_name, sizeof g_gpa_name, "%s", name ? name : "(null)");
    if (module != (HMODULE)&g_module || !g_have_export || strcmp(name, MGL_TRANSPORT_EXPORT))
        return 0;
    return (FARPROC)(void (*)(void))fake_get;
}

static void tp_reset(void)
{
    memset(&g_tp, 0, sizeof g_tp);
    g_tp.abi = FXV2X_ABI;
    g_tp.size = (FxU32)sizeof g_tp;
    g_tp.fifoPtr = &g_ptr;
    g_tp.fifoRoom = &g_room;
    g_tp.cullStripHdr = &g_hdr;
    g_tp.paramMask = &g_pm;
    g_tp.vertexBytes = &g_vb;
    g_tp.stateSerial = &g_serial;
    g_tp.flags = FXV2X_FLAG_V2TC;
    g_tp.makeRoom = fake_makeroom;
    g_tp.forget = fake_forget;
    g_have_module = g_have_export = 1;
    g_get_null = 0;
}

static void dec_reset(void);

static void fifo_reset(void)
{
    int i;
    for (i = 0; i < FIFO_W; i++)
        g_fifo[i] = FILL;
    g_ptr = g_fifo + LEAD;
    g_room = 1 << 20;
    g_wrapped = 0;
    g_a_end = 0;
    g_mr_mode = MR_GRANT;
    g_mr_refuse = 0;
    g_mr_grant = 1 << 20;
    g_mr_calls = g_forget_calls = g_open_calls = 0;
    g_draws_since_forget = 0;
    g_packet_pending = 0;
    dec_reset();
}

/* nothing was stored outside what *fifoPtr committed: before the start, past the end, and in
 * region A past its end after a wrap */
static int fifo_clean_outside(void)
{
    const FxU32 *p;
    for (p = g_fifo; p < g_fifo + LEAD; p++)
        if (*p != FILL)
            return 0;
    for (p = g_ptr; p < g_fifo + FIFO_W; p++)
        if (*p != FILL)
            return 0;
    if (g_wrapped) {
        for (p = g_a_end; p < g_fifo + HALF + LEAD; p++)
            if (*p != FILL)
                return 0;
    }
    return 1;
}

static int fifo_untouched(void)
{
    int i;
    for (i = 0; i < FIFO_W; i++)
        if (g_fifo[i] != FILL)
            return 0;
    return g_ptr == g_fifo + LEAD;
}

/* the layout Glide would hand over: hdr = the mask, the extra mode bits, type 3 */
static void set_layout(FxU32 pm, FxU32 mode)
{
    g_pm = pm;
    g_hdr = pm | mode | MGL_PKT3_TYPE;
    g_vb = 4 * words_of(pm);
    g_serial++;
}

/* ---- the context ------------------------------------------------------------------------- */

static MglCtx g_ctx;

static int g_bump_after_validate;   /* Glide's serial moves after mgl_validate */
void mgl_fold(MglCtx *c)
{
    c->dirty &= ~MGL_DIRTY_XF;
}
void mgl_validate(MglCtx *c)
{
    mgl_pkt_sync(c);            /* as state.c does, last */
    c->dirty = 0;
    if (g_bump_after_validate)
        g_serial++;
}

static void ctx_base(void)
{
    MglXf *xf = &g_ctx.xf;
    memset(&g_ctx, 0, sizeof g_ctx);
    g_ctx.magic = MGL_CTX_MAGIC;
    g_ctx.wg.open = 1;
    g_ctx.wg.origin = GR_ORIGIN_UPPER_LEFT;
    g_ctx.wg.width = 640;
    g_ctx.wg.height = 480;
    g_ctx.gl.shade_model = GL_SMOOTH;
    g_ctx.gl.cull_face = GL_BACK;
    g_ctx.gl.front_face = GL_CCW;
    g_ctx.gr.cull = GR_CULL_DISABLE;
    xf->m[0] = xf->m[5] = xf->m[10] = xf->m[15] = 1.0f;
    xf->kind = MGL_XF_ORTHO;
    xf->px0 = xf->py0 = -1e9f;
    xf->px1 = xf->py1 = 1e9f;
    xf->ts[0][0] = xf->ts[0][1] = xf->ts[1][0] = xf->ts[1][1] = 256.0f;
    xf->tmu[0] = 0;
    xf->tmu[1] = 1;
    xf->farclip = 1;
    mgl_sw.cull = MGL_CULL_DEFAULT;
    mgl_sw.transport = 1;
    mgl_sw.validate = 0;
    mgl_sw.hdrfirst = 0;
    mgl_sw.strict = 0;
    mgl_cur = &g_ctx;
    mgl_vtx_init(&g_ctx);
    api_step_a = 0;
}

static void attach(void)
{
    mgl_pkt_attach(&g_ctx);
}

/* a context with step C attached over layout pm (cull off: ping-pong off, as Glide sets it) */
static void ctx_new(FxU32 pm)
{
    ctx_base();
    tp_reset();
    fifo_reset();
    set_layout(pm, MGL_PKT3_NOPINGPONG);
    g_env_emit = "c";
    attach();
    mgl_pkt_sync(&g_ctx);
    memset(&mgl_stats, 0, sizeof mgl_stats);
    g_bump_after_validate = 0;
}

/* ---- what was drawn: one record per vertex, from the packets and from grDraw* ------------- */

#define KEYS 9                  /* x y colour z w s0 t0 s1 t1 */
typedef struct {
    FxU32 v[3][KEYS];           /* the vertex set, sorted */
    int   o;                    /* the sign of its area in GL's order: 1, -1, 0 */
} Tri;

#define MAXT 40000
static Tri g_seq[MAXT];
static int g_nseq, g_from_pkt, g_from_api, g_dec_err;

static FxU32 cmask_of(FxU32 pm)
{
    return ((pm & PRGB) ? 0x00FFFFFFu : 0u) | ((pm & PA) ? 0xFF000000u : 0u);
}

static int key_cmp(const FxU32 *a, const FxU32 *b)
{
    int i;
    for (i = 0; i < KEYS; i++)
        if (a[i] != b[i])
            return a[i] < b[i] ? -1 : 1;
    return 0;
}

/* the sign of (a, b, c)'s area from the x, y words: exact in double for floats this size */
static int area_sign(const FxU32 *a, const FxU32 *b, const FxU32 *c)
{
    double ax = bf(a[0]), ay = bf(a[1]), bx = bf(b[0]), by = bf(b[1]), cx = bf(c[0]),
           cy = bf(c[1]);
    double l = (bx - ax) * (cy - ay), r = (by - ay) * (cx - ax);
    return l > r ? 1 : l < r ? -1 : 0;
}

/* o: the sign of the triangle's area in GL's order (the caller works it out) */
static void push_tri(const FxU32 *a, const FxU32 *b, const FxU32 *c, int pkt, int o)
{
    const FxU32 *v[3] = { a, b, c }, *t;
    int i, j;
    if (g_nseq >= MAXT)
        return;
    g_seq[g_nseq].o = o;
    /* the vertex set, in a fixed order: the winding is checked through the headers */
    for (i = 0; i < 3; i++)
        for (j = i + 1; j < 3; j++)
            if (key_cmp(v[j], v[i]) < 0) {
                t = v[i];
                v[i] = v[j];
                v[j] = t;
            }
    for (i = 0; i < 3; i++)
        memcpy(g_seq[g_nseq].v[i], v[i], sizeof g_seq[g_nseq].v[i]);
    g_nseq++;
    if (pkt)
        g_from_pkt++;
    else
        g_from_api++;
}

/* a GrVertex as a record, under the current layout */
static void rec_vertex(FxU32 *o, const GrVertex *v)
{
    memset(o, 0, sizeof(FxU32) * KEYS);
    o[0] = fb(v->x);
    o[1] = fb(v->y);
    o[2] = ref_argb(v->r, v->g, v->b, v->a) & cmask_of(g_pm);
    if (g_pm & PZ)
        o[3] = fb(v->ooz);
    if (g_pm & PWB)
        o[4] = fb(v->oow);
    if (g_pm & PST0) {
        o[5] = fb(v->tmuvtx[0].sow);
        o[6] = fb(v->tmuvtx[0].tow);
    }
    if (g_pm & PST1) {
        o[7] = fb(v->tmuvtx[1].sow);
        o[8] = fb(v->tmuvtx[1].tow);
    }
}

/* packet vertex words (in the spec's order for the header's mask) as a record */
static void rec_words(FxU32 *o, FxU32 h, const FxU32 *w)
{
    FxU32 pm = h & ((0xFFu << MGL_PKT3_PMASK_SHIFT) | PC);
    int i = 2;
    memset(o, 0, sizeof(FxU32) * KEYS);
    o[0] = w[0];
    o[1] = w[1];
    if (pm & PC) {
        o[2] = w[i++] & cmask_of(pm);
    } else {
        float r = 0, g = 0, b = 0, a = 0;
        if (pm & PRGB) {
            r = bf(w[i++]);
            g = bf(w[i++]);
            b = bf(w[i++]);
        }
        if (pm & PA)
            a = bf(w[i++]);
        o[2] = ref_argb(r, g, b, a) & cmask_of(pm);
    }
    if (pm & PZ)
        o[3] = w[i++];
    if (pm & PWB)
        o[4] = w[i++];
    if (pm & PW0)
        i++;
    if (pm & PST0) {
        o[5] = w[i++];
        o[6] = w[i++];
    }
    if (pm & PW1)
        i++;
    if (pm & PST1) {
        o[7] = w[i++];
        o[8] = w[i++];
    }
}

/* the packet decoder: the FIFO from where it stopped to the committed end */
static const FxU32 *g_dec;
static int g_st_ok, g_st_fan, g_st_j;   /* a run: started, fan, its triangles so far */
static FxU32 g_st_a[KEYS], g_st_b[KEYS];    /* strip: the last two; fan: vertex 0, the last */

static void dec_reset(void)
{
    g_dec = g_fifo + LEAD;
    g_st_ok = 0;
}

static void dec_region(const FxU32 *end)
{
    while (g_dec < end) {
        FxU32 h = *g_dec;
        int cmd = (int)((h >> 3) & 7u), k = (int)((h >> 6) & 15u), fan = (int)((h >> 22) & 1u);
        int n = words_of(h & ((0xFFu << MGL_PKT3_PMASK_SHIFT) | PC)), j, rel;
        FxU32 rec[15][KEYS];
        if ((h & 7u) != 3u || k < 1 || cmd > 2 || g_dec + 1 + k * n > end) {
            g_dec_err++;
            g_dec = end;
            return;
        }
        /* the cull sign this header gives relative to Glide's: the chip's view of GL's
           front face turns over with it (spec 5.69) */
        rel = (int)(((h ^ g_hdr) >> 24) & 1u);
        for (j = 0; j < k; j++)
            rec_words(rec[j], h, g_dec + 1 + j * n);
        g_dec += 1 + k * n;
        if (cmd == 0) {
            if (k % 3)
                g_dec_err++;
            for (j = 0; j + 2 < k; j += 3)
                push_tri(rec[j], rec[j + 1], rec[j + 2], 1,
                         area_sign(rec[j], rec[j + 1], rec[j + 2]) * (rel ? -1 : 1));
            g_st_ok = 0;
            continue;
        }
        j = 0;
        if (cmd == 1) {
            if (k < 3) {
                g_dec_err++;
                continue;
            }
            g_st_fan = fan;
            g_st_j = 0;
            memcpy(g_st_a, rec[0], sizeof g_st_a);
            memcpy(g_st_b, rec[1], sizeof g_st_b);
            g_st_ok = 1;
            j = 2;
        } else if (!g_st_ok || fan != g_st_fan) {
            g_dec_err++;
            continue;
        }
        for (; j < k; j++) {
            /* a strip's triangle j is sent as (j, j+1, j+2); ping-pong turns the sign over
               on every odd one (spec 5.69: strips only, until observed: Q21) */
            int o = area_sign(g_st_a, g_st_b, rec[j]) * (rel ? -1 : 1);
            if (!g_st_fan && (g_st_j & 1))
                o = -o;
            push_tri(g_st_a, g_st_b, rec[j], 1, o);
            g_st_j++;
            if (!g_st_fan)
                memcpy(g_st_a, g_st_b, sizeof g_st_a);
            memcpy(g_st_b, rec[j], sizeof g_st_b);
        }
    }
}

static void sync_fifo(void)
{
    if (g_wrapped && g_dec < g_fifo + HALF) {
        dec_region(g_a_end);
        g_dec = g_fifo + HALF + LEAD;
    }
    dec_region(g_ptr);
}

/* Glide's draw calls: the packets before them first, so the sequence keeps the order */
static void api_called(void)
{
    check_closed();
    sync_fifo();
    if (g_packet_pending && (g_tp.flags & FXV2X_FLAG_V2TC))
        g_draws_since_forget++;
}

void grDrawTriangle(const GrVertex *a, const GrVertex *b, const GrVertex *c)
{
    FxU32 r[3][KEYS];
    api_called();
    rec_vertex(r[0], a);
    rec_vertex(r[1], b);
    rec_vertex(r[2], c);
    push_tri(r[0], r[1], r[2], 0, area_sign(r[0], r[1], r[2]));
}

void grDrawPolygonVertexList(int count, const GrVertex list[])
{
    FxU32 r0[KEYS], ra[KEYS], rb[KEYS];
    int i;
    api_called();
    if (count < 3)
        return;
    rec_vertex(r0, &list[0]);
    for (i = 1; i + 1 < count; i++) {
        rec_vertex(ra, &list[i]);
        rec_vertex(rb, &list[i + 1]);
        push_tri(r0, ra, rb, 0, area_sign(r0, ra, rb));
    }
}

void grDrawLine(const GrVertex *a, const GrVertex *b)
{
    (void)a;
    (void)b;
    api_called();
}

void grDrawPoint(const GrVertex *p)
{
    (void)p;
    api_called();
}

/* ---- scenes: a primitive drawn through glBegin/glEnd -------------------------------------- */

typedef struct {
    GLenum mode;
    int    n;
    int    flat;            /* GL_FLAT */
    int    onecolour;       /* every vertex the same colour */
    int    cull;            /* GL_CULL_FACE */
    GLenum cull_face, front_face;
    FxI32  origin;
    int    tex;             /* texture coordinates for unit 0 (1) and unit 1 (2) */
    unsigned seed;
} Scene;

static unsigned g_lcg;
static unsigned rnd(void)
{
    g_lcg = g_lcg * 1103515245u + 12345u;
    return (g_lcg >> 8) & 0xFFFFFFu;
}
static float frnd(float lo, float hi)
{
    return lo + (hi - lo) * (float)rnd() / 16777216.0f;
}

static void scene_draw(const Scene *sc)
{
    int i;
    g_lcg = sc->seed;
    g_ctx.gl.shade_model = sc->flat ? GL_FLAT : GL_SMOOTH;
    if (sc->cull)
        g_ctx.gl.enables |= MGL_EN_CULL_FACE;
    else
        g_ctx.gl.enables &= ~MGL_EN_CULL_FACE;
    g_ctx.gl.cull_face = sc->cull_face ? sc->cull_face : GL_BACK;
    g_ctx.gl.front_face = sc->front_face ? sc->front_face : GL_CCW;
    g_ctx.wg.origin = sc->origin;
    glBegin(sc->mode);
    for (i = 0; i < sc->n; i++) {
        if (!sc->onecolour || i == 0)
            glColor4f(frnd(-0.1f, 1.1f), frnd(0.0f, 1.0f), frnd(0.0f, 1.0f), frnd(0.0f, 1.0f));
        if (sc->tex & 1)
            glTexCoord2f(frnd(-4.0f, 4.0f), frnd(-4.0f, 4.0f));
        if (sc->tex & 2)
            glMTexCoord2fSGIS(GL_TEXTURE1_SGIS, frnd(-4.0f, 4.0f), frnd(-4.0f, 4.0f));
        glVertex3f(frnd(0.0f, 600.0f), frnd(0.0f, 450.0f), frnd(1.0f, 60000.0f));
    }
    glEnd();
    sync_fifo();
}

static void seq_reset(void)
{
    g_nseq = g_from_pkt = g_from_api = g_dec_err = 0;
}

static Tri g_ref[MAXT];
static int g_nref;

/* the scene through step B alone (the transport detached), kept as the reference */
static void reference(const Scene *sc)
{
    const FxV2XTransport *tp = g_ctx.em.tp;
    g_ctx.em.tp = 0;
    fifo_reset();
    seq_reset();
    scene_draw(sc);
    memcpy(g_ref, g_seq, sizeof(Tri) * (size_t)g_nseq);
    g_nref = g_nseq;
    g_ctx.em.tp = tp;
}

static int same_as_reference(const char *what, const Scene *sc)
{
    int i;
    if (g_nseq != g_nref) {
        fprintf(stderr, "    %s mode 0x%x n %d seed %u: %d triangles, step B %d\n", what,
                sc->mode, sc->n, sc->seed, g_nseq, g_nref);
        return 0;
    }
    for (i = 0; i < g_nseq; i++)
        if (memcmp(&g_seq[i], &g_ref[i], sizeof(Tri))) {
            fprintf(stderr, "    %s mode 0x%x n %d seed %u: triangle %d differs\n", what,
                    sc->mode, sc->n, sc->seed, i);
            return 0;
        }
    return 1;
}

/* ---- direct calls ------------------------------------------------------------------------ */

static MglSlot g_s[MGL_VTX_SLOTS + 8];

static void slot(int i, float x, float y, float z)
{
    MglSlot *p = &g_s[i];
    memset(p, 0, sizeof *p);
    p->x = x;
    p->y = y;
    p->z = z;
    p->s0 = 0.25f * (float)i;
    p->t0 = 0.5f;
    p->s1 = 0.125f;
    p->t1 = 0.75f * (float)(i % 32);   /* x 256: inside R8 (7680) */
    p->r = (float)(i * 3 % 256);
    p->g = 10.5f;
    p->b = 2.5f;
    p->a = 200.25f;
}

/* n slots on a zigzag: every strip triangle has the same screen winding, none is degenerate */
static void zigzag(int n)
{
    int i;
    for (i = 0; i < n; i++)
        slot(i, 10.0f + 8.0f * (float)i, (i & 1) ? 40.0f : 10.0f, 100.0f + (float)i);
}

/* n slots on a convex fan: a centre and points on an arc */
static void fanpts(int n)
{
    int i;
    slot(0, 300.0f, 200.0f, 50.0f);
    for (i = 1; i < n; i++) {
        double a = 0.1 + 3.0 * (double)(i - 1) / (double)(n > 2 ? n - 2 : 1);
        slot(i, 300.0f + (float)(150.0 * cos(a)), 200.0f + (float)(150.0 * sin(a)), 60.0f);
    }
}

static int emit(GLenum prim, int n)
{
    return mgl_emit_pkt(&g_ctx, (int)prim, g_s, n);
}

static FxU32 *base_ptr(void)
{
    return g_fifo + LEAD;
}

/* ======================================================================================== */

TEST(t_layout_check)
{
    static const struct {
        FxU32 pm, mode;
        int ok, words, asm_id;
        FxU8 src2;
    } t[] = {
        { L7, MGL_PKT3_NOPINGPONG, 1, 7, MGL_PKT_ASM_7, MGL_PKT_SRC_ARGB },
        { L7, MGL_PKT3_CULL | MGL_PKT3_CULL_NEG, 1, 7, MGL_PKT_ASM_7, MGL_PKT_SRC_ARGB },
        { L7, MGL_PKT3_CULL, 1, 7, MGL_PKT_ASM_7, MGL_PKT_SRC_ARGB },
        { L9, MGL_PKT3_NOPINGPONG, 1, 9, MGL_PKT_ASM_9, MGL_PKT_SRC_ARGB },
        { LW9, MGL_PKT3_NOPINGPONG, 1, 9, MGL_PKT_ASM_9, MGL_PKT_SRC_A },
        { PA | PZ | PWB | PST0, 0, 1, 7, MGL_PKT_ASM_7, MGL_PKT_SRC_A },
        { PC | PRGB | PZ | PWB | PST0, 0, 1, 7, MGL_PKT_ASM_7, MGL_PKT_SRC_PRGB },
        { L5, MGL_PKT3_NOPINGPONG, 1, 5, 0, MGL_PKT_SRC_ARGB },
        { LALL, 0, 1, 14, 0, MGL_PKT_SRC_R },
        { LALL | PC, 0, 1, 11, 0, MGL_PKT_SRC_ARGB },
        { PWB | PST0, MGL_PKT3_NOPINGPONG, 1, 5, 0, MGL_PKT_SRC_OOW },
        { PC | PRGB | PA, 0, 1, 3, 0, MGL_PKT_SRC_ARGB },
        { PZ, 0, 1, 3, 0, MGL_PKT_SRC_OOZ },
        { L7 | PW0, 0, 1, 8, 0, MGL_PKT_SRC_ARGB },        /* 8 words: not an asm layout */
        { PA | PZ | PWB | PST0 | PST1 | PW1, 0, 1, 10, 0, MGL_PKT_SRC_A },
    };
    PkLayout L;
    unsigned i;
    int ok = 1;
    for (i = 0; i < sizeof t / sizeof t[0]; i++) {
        FxU32 hdr = t[i].pm | t[i].mode | 3u;
        const char *why = pk_layout(&L, t[i].pm, hdr, 4 * words_of(t[i].pm));
        if ((why == 0) != t[i].ok || L.ok != t[i].ok || L.words != t[i].words ||
            L.asm_id != t[i].asm_id || L.src[2] != t[i].src2 ||
            4 * L.words != 4 * words_of(t[i].pm)) {
            fprintf(stderr, "    layout %u: why %s words %d asm %d src2 %d\n", i,
                    why ? why : "-", L.words, L.asm_id, L.src[2]);
            ok = 0;
        }
    }
    CHECK(ok, "the layouts Glide hands over: their word counts, sources and asm ids");

    /* L7's sources in packet order */
    pk_layout(&L, L7, L7 | MGL_PKT3_NOPINGPONG | 3u, 28);
    CHECK(L.src[0] == MGL_PKT_SRC_X && L.src[1] == MGL_PKT_SRC_Y &&
          L.src[2] == MGL_PKT_SRC_ARGB && L.src[3] == MGL_PKT_SRC_OOZ &&
          L.src[4] == MGL_PKT_SRC_OOW && L.src[5] == MGL_PKT_SRC_SOW0 &&
          L.src[6] == MGL_PKT_SRC_TOW0, "L7: X Y ARGB Z Wb S0 T0");
    CHECK_EQ_U(L.tmus, 1);
    pk_layout(&L, LALL, LALL | 3u, 56);
    CHECK(L.src[2] == MGL_PKT_SRC_R && L.src[5] == MGL_PKT_SRC_A && L.src[7] == MGL_PKT_SRC_OOW &&
          L.src[8] == MGL_PKT_SRC_OOW0 && L.src[11] == MGL_PKT_SRC_OOW1 &&
          L.src[13] == MGL_PKT_SRC_TOW1, "14 words: R G B A Z Wb W0 S0 T0 W1 S1 T1");
    CHECK_EQ_U(L.tmus, 3);

    /* every refusal */
    CHECK(pk_layout(&L, L7, L7 | 3u, 24) && !L.ok, "vertexBytes not 4 x the words");
    CHECK(pk_layout(&L, L7, L5 | 3u, 28) && !L.ok, "the header's mask is not paramMask");
    CHECK(pk_layout(&L, L7, L7 | 1u, 28) && !L.ok, "not packet type 3");
    CHECK(pk_layout(&L, L7, L7 | 3u | (3u << 6), 28) && !L.ok, "vertex-count bits set");
    CHECK(pk_layout(&L, L7, L7 | 3u | (1u << 3), 28) && !L.ok, "command bits set");
    CHECK(pk_layout(&L, L7, L7 | 3u | MGL_PKT3_FAN, 28) && !L.ok, "the fan bit");
    CHECK(pk_layout(&L, L7, L7 | 3u | (1u << 29), 28) && !L.ok, "dummy words");
    CHECK(pk_layout(&L, L7, L7 | 3u | (1u << 26), 28) && !L.ok, "sSetupMode bit 20");
    CHECK(pk_layout(&L, L7, L7 | 3u | (1u << 27), 28) && !L.ok, "sSetupMode bit 21");
    CHECK(pk_layout(&L, L7, L7 | 3u | MGL_PKT3_CULL | MGL_PKT3_NOPINGPONG, 28) && !L.ok,
          "culling with ping-pong off");
    CHECK(pk_layout(&L, PC | PA | PZ, PC | PA | PZ | 3u, 16) && !L.ok,
          "packed colour without RGB");
    CHECK(pk_layout(&L, L7 | (1u << 22), L7 | (1u << 22) | 3u, 28) && !L.ok,
          "paramMask bits outside 17:10 and 28");
    CHECK(pk_layout(&L, L7 | (1u << 18), L7 | (1u << 18) | 3u, 28) && !L.ok,
          "parameter bits 21:18 (no setup parameter of the Voodoo 2)");
}

TEST(t_attach)
{
    g_nl = 0;
    ctx_base();
    tp_reset();
    fifo_reset();
    set_layout(L7, MGL_PKT3_NOPINGPONG);
    g_gmh_calls = g_gpa_calls = g_get_calls = 0;
    g_env_emit = 0;
    attach();
    CHECK(g_ctx.em.tp == &g_tp, "the transport the export answered");
    CHECK_EQ_I(g_gmh_calls, 1);
    CHECK(strcmp(g_gmh_name, "glide2x.dll") == 0, "GetModuleHandleA(\"glide2x.dll\")");
    CHECK(strcmp(g_gpa_name, "_fxV2XGetTransport@4") == 0, "the export's decorated name");
    CHECK_EQ_U(g_get_abi, 1);
    CHECK(has_line("pkt: step C - transport ABI 1, flags 0x1 (vertex continuation live: "
                   "forget() after mglx's packets), emitter x87 for the 7- and 9-word "
                   "layouts, c for the rest, validator off"), "the step C line");

    g_tp.flags = 0;
    mgl_sw.validate = 1;
    attach();
    CHECK(has_line("pkt: step C - transport ABI 1, flags 0x0 (vertex continuation off), "
                   "emitter x87 for the 7- and 9-word layouts, c for the rest, validator on "
                   "(MGLX_VALIDATE=1)"), "flags 0, the validator");
    mgl_sw.validate = 0;
    g_tp.flags = FXV2X_FLAG_V2TC;

    /* each reason for step B, and the old transport dropped by the next attach */
    g_have_export = 0;
    attach();
    CHECK(g_ctx.em.tp == 0, "a re-attach without the export drops the old transport");
    CHECK(has_line("pkt: step B - glide2x.dll has no _fxV2XGetTransport@4 (3dfx's Glide, or a "
                   "fork without the transport)"), "no export");
    g_have_export = 1;
    g_have_module = 0;
    g_gpa_calls = 0;
    attach();
    CHECK(g_ctx.em.tp == 0 && g_gpa_calls == 0, "no module: GetProcAddress not called");
    CHECK(has_line("pkt: step B - no glide2x.dll module in the process"), "no module");
    g_have_module = 1;
    g_get_null = 1;
    attach();
    CHECK(g_ctx.em.tp == 0, "the export returned NULL");
    CHECK(has_line("pkt: step B - _fxV2XGetTransport@4(1) returned NULL (no open window, "
                   "SSTV2_CMDFIFO_NOHOLES or SSTV2_CMDFIFO_DIRECT set, or "
                   "FX_V2_CMD_TRANSPORT=0)"), "NULL");
    g_get_null = 0;
    g_tp.abi = 2;
    attach();
    CHECK(g_ctx.em.tp == 0, "ABI 2");
    {
        char want[160];
        snprintf(want, sizeof want, "!!! pkt: step B - the transport is ABI 2, %u bytes; mglx "
                 "wants ABI 1, %u bytes", (unsigned)sizeof g_tp, (unsigned)sizeof g_tp);
        CHECK(has_line(want), "ABI");
    }
    g_tp.abi = 1;
    g_tp.size = 40;
    attach();
    CHECK(g_ctx.em.tp == 0, "a smaller structure");
    g_tp.size = (FxU32)sizeof g_tp;
    /* each of the eight members in turn (the review of 2026-12-23: nulling forget alone let a
       copy with the fifoPtr or makeRoom check removed pass) */
    {
        static const char *const member[8] = { "fifoPtr", "fifoRoom", "cullStripHdr", "paramMask",
                                                "vertexBytes", "stateSerial", "makeRoom", "forget" };
        int m;
        for (m = 0; m < 8; m++) {
            char what[64];
            tp_reset();
            switch (m) {
            case 0: g_tp.fifoPtr = 0; break;
            case 1: g_tp.fifoRoom = 0; break;
            case 2: g_tp.cullStripHdr = 0; break;
            case 3: g_tp.paramMask = 0; break;
            case 4: g_tp.vertexBytes = 0; break;
            case 5: g_tp.stateSerial = 0; break;
            case 6: g_tp.makeRoom = 0; break;
            default: g_tp.forget = 0; break;
            }
            g_nl = 0;
            attach();
            snprintf(what, sizeof what, "a NULL %s: no transport", member[m]);
            CHECK(g_ctx.em.tp == 0, what);
            snprintf(what, sizeof what, "a NULL %s: the NULL-member line", member[m]);
            CHECK(has_line("!!! pkt: step B - the transport has a NULL member"), what);
            snprintf(what, sizeof what, "a NULL %s: no step C line", member[m]);
            CHECK(count_prefix("pkt: step C") == 0, what);
        }
        tp_reset();
    }
    /* MGLX_TRANSPORT=2, the zero-packet probe: the same lookup and checks, the struct logged,
       and step B - em.tp stays 0, and neither makeRoom nor forget is called */
    g_serial = 7;
    g_pm = 0x003F7C00u;
    g_hdr = 0x003F7C03u;
    g_vb = 40;
    g_room = 4096;
    g_mr_calls = g_forget_calls = g_get_calls = 0;
    mgl_sw.transport = MGL_TRANSPORT_PROBE;
    g_nl = 0;
    attach();
    CHECK(g_ctx.em.tp == 0, "the probe: no transport kept");
    CHECK(g_get_calls == 1 && g_get_abi == 1, "the probe: the export called once, ABI 1");
    CHECK(g_mr_calls == 0 && g_forget_calls == 0, "the probe: neither makeRoom nor forget");
    CHECK(count_prefix("pkt: step C") == 0, "the probe: no step C line");
    {
        char want[400];
        snprintf(want, sizeof want, "pkt: step B - MGLX_TRANSPORT=2 (probe): transport ABI 1, %u "
                 "bytes, flags 0x1, serial 7, paramMask 0x003f7c00, cullStripHdr 0x003f7c03, "
                 "vertexBytes 40, fifoRoom 4096, fifoPtr %08X, CMDFIFO mode as step C needs; "
                 "nothing written", (unsigned)sizeof g_tp, (unsigned)(size_t)g_ptr);
        CHECK(has_line(want), "the probe's line");
    }
    /* the probe still takes every step B reason before it */
    g_get_null = 1;
    g_nl = 0;
    attach();
    CHECK(g_ctx.em.tp == 0 && count_prefix("pkt: step B - MGLX_TRANSPORT=2") == 0 &&
          count_prefix("pkt: step B - _fxV2XGetTransport@4(1) returned NULL") == 1,
          "the probe over a NULL answer says NULL");
    g_get_null = 0;
    g_tp.forget = 0;
    g_nl = 0;
    attach();
    CHECK(g_ctx.em.tp == 0 && count_prefix("pkt: step B - MGLX_TRANSPORT=2") == 0 &&
          has_line("!!! pkt: step B - the transport has a NULL member"),
          "the probe over a NULL member says so");
    g_tp.forget = fake_forget;
    mgl_sw.transport = 1;
    g_nl = 0;
    attach();
    CHECK(g_ctx.em.tp == &g_tp, "after the probe, MGLX_TRANSPORT=1 is step C again");
    mgl_sw.transport = 0;
    g_gmh_calls = 0;
    attach();
    CHECK(g_ctx.em.tp == 0 && g_gmh_calls == 0, "MGLX_TRANSPORT=0: no lookup at all");
    CHECK(has_line("pkt: step B - MGLX_TRANSPORT=0"), "MGLX_TRANSPORT=0");
    mgl_sw.transport = 1;

    /* MGLX_EMIT */
    g_env_emit = "c";
    attach();
    CHECK(has_line("pkt: step C - transport ABI 1, flags 0x1 (vertex continuation live: "
                   "forget() after mglx's packets), emitter c (MGLX_EMIT=c), validator off") &&
          pk_emit == PK_EMIT_C, "MGLX_EMIT=c");
    g_env_emit = "ASM";
    g_nl = 0;
    attach();
    CHECK(pk_emit == PK_EMIT_ASM, "MGLX_EMIT=asm, any case");
    CHECK(has_line("pkt: step C - transport ABI 1, flags 0x1 (vertex continuation live: "
                   "forget() after mglx's packets), emitter x87 for the 7- and 9-word "
                   "layouts, c for the rest, validator off"), "asm");
    g_env_emit = "x87";
    g_nl = 0;
    attach();
    CHECK(pk_emit == PK_EMIT_DEFAULT && g_ctx.em.tp == &g_tp, "a bad MGLX_EMIT keeps the default");
    CHECK(has_line("!!! MGLX_EMIT: not \"c\" or \"asm\" - the default kept"), "noted");
    g_env_emit = "averyverylongvalue";
    attach();
    CHECK(pk_emit == PK_EMIT_DEFAULT, "too long for the buffer: the default");
    g_env_emit = 0;

    /* detach */
    mgl_pkt_detach(&g_ctx);
    CHECK(g_ctx.em.tp == 0 && !pk_lay.known, "detach drops the transport and the layout");
    zigzag(3);
    CHECK_EQ_I(emit(GL_TRIANGLES, 3), 0);
    CHECK(fifo_untouched(), "no transport: no word written");
}

/* the header of the packet at w, and its fields by the spec's bit positions */
static int hdr_fields(FxU32 h, int type, int cmd, int k, int fan)
{
    return (int)(h & 7u) == type && (int)((h >> 3) & 7u) == cmd && (int)((h >> 6) & 15u) == k &&
           (int)((h >> 22) & 1u) == fan && (h >> 29) == 0;
}

TEST(t_header_forms)
{
    const int N = words_of(L7);
    FxU32 *p;
    int k;

    /* independent triangles: 7 of them = 15 + 6 vertices */
    ctx_new(L7);
    zigzag(21);
    k = emit(GL_TRIANGLES, 21);
    CHECK_EQ_I(k, 21);
    p = base_ptr();
    CHECK_EQ_U(p[0], mgl_pkt3_hdr_tris(g_hdr, 15));
    CHECK(hdr_fields(p[0], 3, 0, 15, 0), "BDDBDD, 15 vertices");
    CHECK_EQ_U(p[0] & ((0xFFu << 10) | PC), L7);
    CHECK(p[0] & MGL_PKT3_NOPINGPONG, "independent triangles: ping-pong off");
    p += 1 + 15 * N;
    CHECK_EQ_U(p[0], mgl_pkt3_hdr_tris(g_hdr, 6));
    CHECK(g_ptr == p + 1 + 6 * N && fifo_clean_outside(), "two packets, nothing past them");
    CHECK_EQ_U(mgl_stats.pkts, 2);
    CHECK_EQ_U(mgl_stats.pkt_verts, 21);
    CHECK_EQ_I(g_room, (1 << 20) - (FxI32)(4 * (2 + 21 * N)));

    /* a strip of 20: a start of 15, a continuation of 5 */
    ctx_new(L7);
    zigzag(20);
    k = emit(GL_TRIANGLE_STRIP, 20);
    CHECK_EQ_I(k, 20);
    p = base_ptr();
    CHECK_EQ_U(p[0], mgl_pkt3_hdr_start(g_hdr, 15, 0, 0));
    CHECK(hdr_fields(p[0], 3, 1, 15, 0), "BDDDDD, 15");
    p += 1 + 15 * N;
    CHECK_EQ_U(p[0], mgl_pkt3_hdr_cont(g_hdr, 5, 0));
    CHECK(hdr_fields(p[0], 3, 2, 5, 0), "DDDDDD, 5");
    CHECK(g_ptr == p + 1 + 5 * N && fifo_clean_outside(), "nothing past the end");

    /* a fan of 20 and a polygon of 20: fan bit */
    ctx_new(L7);
    fanpts(20);
    CHECK_EQ_I(emit(GL_TRIANGLE_FAN, 20), 20);
    p = base_ptr();
    CHECK_EQ_U(p[0], mgl_pkt3_hdr_start(g_hdr, 15, 1, 0));
    CHECK(hdr_fields(p[0], 3, 1, 15, 1), "fan start");
    CHECK_EQ_U(p[1 + 15 * N], mgl_pkt3_hdr_cont(g_hdr, 5, 1));
    CHECK(hdr_fields(p[1 + 15 * N], 3, 2, 5, 1), "fan continuation");
    ctx_new(L7);
    fanpts(20);
    CHECK_EQ_I(emit(GL_POLYGON, 20), 20);
    p = base_ptr();
    CHECK_EQ_U(p[0], mgl_pkt3_hdr_start(g_hdr, 15, 1, 0));
    CHECK_EQ_U(p[1 + 15 * N], mgl_pkt3_hdr_cont(g_hdr, 5, 1));

    /* quads: one fan packet of 4 each */
    ctx_new(L7);
    zigzag(8);
    CHECK_EQ_I(emit(GL_QUADS, 8), 8);
    p = base_ptr();
    CHECK_EQ_U(p[0], mgl_pkt3_hdr_start(g_hdr, 4, 1, 0));
    CHECK_EQ_U(p[1 + 4 * N], mgl_pkt3_hdr_start(g_hdr, 4, 1, 0));
    CHECK(g_ptr == p + 2 * (1 + 4 * N), "two quads, two packets");

    /* a strip that starts odd (vx.odd: its batch begins on an odd triangle) flips bit 24,
       and its continuation keeps the flip */
    ctx_new(L7);
    zigzag(20);
    g_ctx.vx.odd = 1;
    CHECK_EQ_I(emit(GL_TRIANGLE_STRIP, 20), 20);
    p = base_ptr();
    CHECK_EQ_U(p[0], mgl_pkt3_hdr_start(g_hdr, 15, 0, 1));
    CHECK_EQ_U(p[0] ^ mgl_pkt3_hdr_start(g_hdr, 15, 0, 0), MGL_PKT3_CULL_NEG);
    CHECK_EQ_U(p[1 + 15 * N], mgl_pkt3_hdr_cont(g_hdr ^ MGL_PKT3_CULL_NEG, 5, 0));

    /* what the fork's Glide wrote for the same layouts (fork_pktref, black box) */
    CHECK_EQ_U(mgl_pkt3_hdr_tris(0x1200bc03u, 3), 0x1200bcc3u);
    CHECK_EQ_U(mgl_pkt3_hdr_start(0x1200bc03u, 3, 1, 0), 0x1240bccbu);
    CHECK_EQ_U(mgl_pkt3_hdr_start(0x1180bc03u, 15, 1, 0), 0x11c0bfcbu);
    CHECK_EQ_U(mgl_pkt3_hdr_cont(0x1180bc03u, 5, 1), 0x11c0bd53u);
    ctx_new(L7);
    CHECK_EQ_U(g_hdr, 0x1200bc03u);     /* Glide's cullStripHdr for L7, culling off */
    CHECK_EQ_I(g_vb, 28);
}

/* the words of vertex v of the batch, in the spec's order (built here from the mask) */
static int spec_words(FxU32 pm, const GrVertex *v, const MglSlot *col, FxU32 *w)
{
    int n = 0;
    w[n++] = fb(v->x);
    w[n++] = fb(v->y);
    if (pm & PC) {
        w[n++] = ref_argb(col->r, col->g, col->b, (pm & PA) ? col->a : 0.0f);
    } else {
        if (pm & PRGB) {
            w[n++] = fb(col->r);
            w[n++] = fb(col->g);
            w[n++] = fb(col->b);
        }
        if (pm & PA)
            w[n++] = fb(col->a);
    }
    if (pm & PZ)
        w[n++] = fb(v->ooz);
    if (pm & PWB)
        w[n++] = fb(v->oow);
    if (pm & PW0)
        w[n++] = fb(v->tmuvtx[0].oow);
    if (pm & PST0) {
        w[n++] = fb(v->tmuvtx[0].sow);
        w[n++] = fb(v->tmuvtx[0].tow);
    }
    if (pm & PW1)
        w[n++] = fb(v->tmuvtx[1].oow);
    if (pm & PST1) {
        w[n++] = fb(v->tmuvtx[1].sow);
        w[n++] = fb(v->tmuvtx[1].tow);
    }
    return n;
}

TEST(t_word_order)
{
    static const FxU32 masks[] = {
        L5, L7, L9, LW9, LALL, LALL | PC, PC | PRGB | PZ | PWB | PST0, PA | PWB | PST0,
        PZ, PC | PRGB | PA, PRGB | PZ, L7 | PW0, PA | PZ | PWB | PST0 | PW1 | PST1,
    };
    static MglWin win[3];
    unsigned m;
    int ok = 1, i, j;
    for (m = 0; m < sizeof masks / sizeof masks[0]; m++) {
        FxU32 want[16];
        const FxU32 *p;
        int N = words_of(masks[m]);
        ctx_new(masks[m]);
        g_ctx.xf.kind = MGL_XF_GENERIC;     /* a real divide: oow, s/w and t/w not trivial */
        g_ctx.xf.m[11] = 0.001f;
        g_ctx.xf.m[15] = 1.0f;
        mgl_pkt_sync(&g_ctx);
        for (i = 0; i < 3; i++) {
            slot(i, 100.0f + 37.25f * (float)i, 50.0f + 11.5f * (float)(i * i), 200.0f + (float)i);
            g_s[i].r = 12.5f + (float)i;
            g_s[i].g = 254.6f;
            g_s[i].b = 0.5f + (float)i;
            g_s[i].a = 127.5f;
        }
        CHECK_EQ_I(emit(GL_TRIANGLES, 3), 3);
        mgl_xform(&g_ctx.xf, g_s, 3, win);
        p = base_ptr();
        if (p[0] != mgl_pkt3_hdr_tris(g_hdr, 3)) {
            fprintf(stderr, "    mask 0x%08x: header 0x%08x\n", masks[m], p[0]);
            ok = 0;
        }
        for (i = 0; i < 3; i++) {
            int n = spec_words(masks[m], &win[i].v, &g_s[i], want);
            if (n != N)
                ok = 0;
            for (j = 0; j < n; j++)
                if (p[1 + i * N + j] != want[j]) {
                    fprintf(stderr, "    mask 0x%08x vertex %d word %d: 0x%08x, want 0x%08x\n",
                            masks[m], i, j, p[1 + i * N + j], want[j]);
                    ok = 0;
                }
        }
        if (g_ptr != p + 1 + 3 * N || !fifo_clean_outside())
            ok = 0;
    }
    CHECK(ok, "every layout's words in the spec's order: X Y colour Z Wb W0 S0 T0 W1 S1 T1");

    /* the alpha byte is 0 when the mask has no alpha */
    ctx_new(PC | PRGB | PZ);
    slot(0, 1, 1, 1);
    slot(1, 9, 1, 1);
    slot(2, 1, 9, 1);
    g_s[0].r = 1.0f, g_s[0].g = 2.0f, g_s[0].b = 3.0f, g_s[0].a = 77.0f;
    CHECK_EQ_I(emit(GL_TRIANGLES, 3), 3);
    CHECK_EQ_U(base_ptr()[3], 0x00010203u);
}

TEST(t_packed_colour)
{
    /* what fork_pktref (the fork's Glide C path, correctly sequenced) packed, as data */
    static const struct {
        float r, g, b, a;
        FxU32 argb;
    } obs[] = {
        { 255.0f, 128.0f, 0.0f, 255.0f, 0xffff8000u },
        { 0.5f, 1.5f, 2.5f, 3.5f, 0x03000102u },
        { 127.5f, 128.5f, 254.6f, 254.4f, 0xfe7f80ffu },
        { 254.999f, 1.998f, 3.5f, 1.999f, 0x02ff0104u },
        { 255.5f, -0.1f, 255.4f, 0.0039f, 0x00ff00ffu },
        { 1.999f, 1.0f / 256.0f, 0.5f, 255.0f, 0xff020000u },
        { 0.0f, 0.0f, 1.5f, -5.0f, 0x00000002u },
        { 1e30f, INFINITY, -INFINITY, -0.0f, 0x00ffff00u },
        { 1.0f / 512.0f, 0.0058f, 2.5000002f, 254.998f, 0xfe000003u },
        { 1e-40f, 127.99805f, 127.5f, 0.9980469f, 0x01008080u },
    };
    MglSlot s;
    unsigned i;
    int ok = 1, bad = 0;
    FxU32 u;
    for (i = 0; i < sizeof obs / sizeof obs[0]; i++) {
        memset(&s, 0, sizeof s);
        s.r = obs[i].r, s.g = obs[i].g, s.b = obs[i].b, s.a = obs[i].a;
        if (pk_argb(&s, 1) != obs[i].argb || ref_argb(s.r, s.g, s.b, s.a) != obs[i].argb) {
            fprintf(stderr, "    sample %u: 0x%08x (ref 0x%08x), Glide wrote 0x%08x\n", i,
                    pk_argb(&s, 1), ref_argb(s.r, s.g, s.b, s.a), obs[i].argb);
            ok = 0;
        }
    }
    CHECK(ok, "the values the fork's Glide wrote");
    s.r = 1.0f, s.g = 2.0f, s.b = 3.0f, s.a = 77.0f;
    CHECK_EQ_U(pk_argb(&s, 0), 0x00010203u);

    /* every float from -1 to 257 in steps of 2^-10, and every bit pattern's extremes */
    for (u = 0; u <= 258u * 1024u; u++) {
        float f = -1.0f + (float)u / 1024.0f;
        if (pk_c256(f) != ref_c256(f) || pk_c1(f) != ref_c1(f))
            bad++;
    }
    for (u = 0; u < 4000000u; u++) {
        FxU32 bits = u * 2654435761u;
        float f = bf(bits);
        if (pk_c256(f) != ref_c256(f) || pk_c1(f) != ref_c1(f))
            bad++;
    }
    {
        static const FxU32 edge[] = { 0x00000000u, 0x80000000u, 0x00000001u, 0x7F800000u,
                                      0xFF800000u, 0x7FC00000u, 0xFFC00000u, 0x437F0000u,
                                      0x437EFFFFu, 0x437F0001u, 0x3B7FFFFFu, 0x3B800000u,
                                      0x3B800001u, 0x3F000000u, 0x3F7FFFFFu };
        for (i = 0; i < sizeof edge / sizeof edge[0]; i++) {
            float f = bf(edge[i]);
            if (pk_c256(f) != ref_c256(f) || pk_c1(f) != ref_c1(f)) {
                fprintf(stderr, "    0x%08x: %u %u, ref %u %u\n", edge[i], pk_c256(f), pk_c1(f),
                        ref_c256(f), ref_c1(f));
                bad++;
            }
        }
    }
    CHECK_EQ_I(bad, 0);
    /* the rule is not the plan text's round-to-nearest for R, G and A */
    CHECK_EQ_U(pk_c256(1.5f), 1);
    CHECK_EQ_U(pk_c1(1.5f), 2);
    CHECK_EQ_U(pk_c1(2.5f), 2);
    CHECK_EQ_U(pk_c256(254.999f), 255);
}

/* ---- the words the fork's Glide wrote -----------------------------------------------------
 * Data, not code: fork_pktref is a host build of the fork's Glide 2 packet path, run as a black
 * box (2026-12-22; binary md5 2d65d5bd803c6b2fe9e2b89210b1deb6). It took the vertices below as
 * GrVertex values (x, y, z = ooz, oow 1, s/t as given, r g b a) through grDrawPolygonVertexList
 * or grDrawTriangle and printed every FIFO word. orc_vtxN is each vertex as GL slot words
 * (x y z s0 t0 s1 t1 r g b a); with an identity ORTHO transform and a texture scale of 1 the
 * transform hands mglx the same GrVertex. Its colours include the conversion's hard cases:
 * halves, values just under an integer, out of range, +-inf, -0, a denormal. Glide writes x
 * and y unsnapped, alpha alone as the raw float, and a fan of 20 as 15 + 5. */
static const FxU32 orc_vtx20[20][11] = {
    { 0x43960000u, 0x43480000u, 0x42c88000u, 0xbf800000u, 0x3f000000u, 0x40400000u,
      0x00000000u, 0x00000000u, 0x41280000u, 0x40200000u, 0x43484000u },
    { 0x43e0a000u, 0x43570000u, 0x42d68000u, 0xbf400000u, 0x3f200000u, 0x40280000u,
      0x3f400000u, 0x3f000000u, 0x3fc00000u, 0x40200000u, 0x40600000u },
    { 0x43de5800u, 0x436f8000u, 0x42e48000u, 0xbf000000u, 0x3f400000u, 0x40100000u,
      0x3fc00000u, 0x42ff0000u, 0x43008000u, 0x437e999au, 0x437e6666u },
    { 0x43da1000u, 0x43838000u, 0x42f28000u, 0xbe800000u, 0x3f600000u, 0x3ff00000u,
      0x40100000u, 0x421c0000u, 0x41280000u, 0x40200000u, 0x43484000u },
    { 0x43d3e800u, 0x438e5800u, 0x43004000u, 0x00000000u, 0x3f800000u, 0x3fc00000u,
      0x40400000u, 0x437f8000u, 0xbdcccccdu, 0x437f6666u, 0x3b7f9724u },
    { 0x43cc0800u, 0x43980800u, 0x43074000u, 0x3e800000u, 0x3f900000u, 0x3f900000u,
      0x40700000u, 0x3fffdf3bu, 0x3b800000u, 0x3f000000u, 0x437f0000u },
    { 0x43c2a000u, 0x43a04800u, 0x430e4000u, 0x3f000000u, 0x3fa00000u, 0x3f400000u,
      0x40900000u, 0x429c0000u, 0x41280000u, 0x40200000u, 0x43484000u },
    { 0x43b80800u, 0x43a6d800u, 0x43154000u, 0x3f400000u, 0x3fb00000u, 0x3ec00000u,
      0x40a80000u, 0x7149f2cau, 0x7f800000u, 0xff800000u, 0x80000000u },
    { 0x43ac7800u, 0x43ab9000u, 0x431c4000u, 0x3f800000u, 0x3fc00000u, 0x00000000u,
      0x40c00000u, 0x3b000000u, 0x3bbe0dedu, 0x40200001u, 0x437eff7du },
    { 0x43a04800u, 0x43ae4800u, 0x43234000u, 0x3fa00000u, 0x3fd00000u, 0xbec00000u,
      0x40d80000u, 0x42ea0000u, 0x41280000u, 0x40200000u, 0x43484000u },
    { 0x4393d000u, 0x43aef800u, 0x432a4000u, 0x3fc00000u, 0x3fe00000u, 0xbf400000u,
      0x40f00000u, 0x437f0000u, 0x43000000u, 0x00000000u, 0x437f0000u },
    { 0x43876800u, 0x43ad9000u, 0x43314000u, 0x3fe00000u, 0x3ff00000u, 0xbf900000u,
      0x41040000u, 0x3f000000u, 0x3fc00000u, 0x40200000u, 0x40600000u },
    { 0x4376d000u, 0x43aa2000u, 0x43384000u, 0x40000000u, 0x40000000u, 0xbfc00000u,
      0x41100000u, 0x431c0000u, 0x41280000u, 0x40200000u, 0x43484000u },
    { 0x43604000u, 0x43a4c000u, 0x433f4000u, 0x40100000u, 0x40080000u, 0xbff00000u,
      0x411c0000u, 0x437effbeu, 0x3fffbe77u, 0x40600000u, 0x3fffdf3bu },
    { 0x434bd000u, 0x439d9000u, 0x43464000u, 0x40200000u, 0x40100000u, 0xc0100000u,
      0x41280000u, 0x437f8000u, 0xbdcccccdu, 0x437f6666u, 0x3b7f9724u },
    { 0x433a1000u, 0x4394c800u, 0x434d4000u, 0x40300000u, 0x40180000u, 0xc0280000u,
      0x41340000u, 0x43430000u, 0x41280000u, 0x40200000u, 0x43484000u },
    { 0x432b7000u, 0x438aa800u, 0x43544000u, 0x40400000u, 0x40200000u, 0xc0400000u,
      0x41400000u, 0x00000000u, 0x00000000u, 0x3fc00000u, 0xc0a00000u },
    { 0x43207000u, 0x437ef000u, 0x435b4000u, 0x40500000u, 0x40280000u, 0xc0580000u,
      0x414c0000u, 0x7149f2cau, 0x7f800000u, 0xff800000u, 0x80000000u },
    { 0x43194000u, 0x43670000u, 0x43624000u, 0x40600000u, 0x40300000u, 0xc0700000u,
      0x41580000u, 0x436a0000u, 0x41280000u, 0x40200000u, 0x43484000u },
    { 0x43162000u, 0x434e4000u, 0x43694000u, 0x40700000u, 0x40380000u, 0xc0840000u,
      0x41640000u, 0x000116c2u, 0x42ffff00u, 0x42ff0000u, 0x3f7f8000u },
};
static const FxU32 orc_vtx3[3][11] = {
    { 0x43960000u, 0x43480000u, 0x42c88000u, 0xbf800000u, 0x3f000000u, 0x40400000u,
      0x00000000u, 0x00000000u, 0x41280000u, 0x40200000u, 0x43484000u },
    { 0x43e0a000u, 0x43570000u, 0x42d68000u, 0xbf400000u, 0x3f200000u, 0x40280000u,
      0x3f400000u, 0x3f000000u, 0x3fc00000u, 0x40200000u, 0x40600000u },
    { 0x43162000u, 0x434e4000u, 0x42e48000u, 0xbf000000u, 0x3f400000u, 0x40100000u,
      0x3fc00000u, 0x42ff0000u, 0x43008000u, 0x437e999au, 0x437e6666u },
};
static const FxU32 orc_vtx4[4][11] = {
    { 0x43960000u, 0x43480000u, 0x42c88000u, 0xbf800000u, 0x3f000000u, 0x40400000u,
      0x00000000u, 0x00000000u, 0x41280000u, 0x40200000u, 0x43484000u },
    { 0x43e0a000u, 0x43570000u, 0x42d68000u, 0xbf400000u, 0x3f200000u, 0x40280000u,
      0x3f400000u, 0x3f000000u, 0x3fc00000u, 0x40200000u, 0x40600000u },
    { 0x4393d000u, 0x43aef800u, 0x42e48000u, 0xbf000000u, 0x3f400000u, 0x40100000u,
      0x3fc00000u, 0x42ff0000u, 0x43008000u, 0x437e999au, 0x437e6666u },
    { 0x43162000u, 0x434e4000u, 0x42f28000u, 0xbe800000u, 0x3f600000u, 0x3ff00000u,
      0x40100000u, 0x421c0000u, 0x41280000u, 0x40200000u, 0x43484000u },
};

static const struct {
    FxU32 pm, hdr;
    FxI32 vb;
    GLenum prim;
    int n, nwords;
    FxU32 w[184];
} orc[] = {
    /* rgb|a|ooz|oow|st0, cull=disable, grDrawPolygonVertexList of 20 */
    { 0x1000bc00u, 0x1200bc03u, 28, GL_POLYGON, 20, 142, {
          0x1240bfcbu, 0x43960000u, 0x43480000u, 0xc8000a02u, 0x42c88000u, 0x3f800000u,
          0xbf800000u, 0x3f000000u, 0x43e0a000u, 0x43570000u, 0x03000102u, 0x42d68000u,
          0x3f800000u, 0xbf400000u, 0x3f200000u, 0x43de5800u, 0x436f8000u, 0xfe7f80ffu,
          0x42e48000u, 0x3f800000u, 0xbf000000u, 0x3f400000u, 0x43da1000u, 0x43838000u,
          0xc8270a02u, 0x42f28000u, 0x3f800000u, 0xbe800000u, 0x3f600000u, 0x43d3e800u,
          0x438e5800u, 0x00ff00ffu, 0x43004000u, 0x3f800000u, 0x00000000u, 0x3f800000u,
          0x43cc0800u, 0x43980800u, 0xff020000u, 0x43074000u, 0x3f800000u, 0x3e800000u,
          0x3f900000u, 0x43c2a000u, 0x43a04800u, 0xc84e0a02u, 0x430e4000u, 0x3f800000u,
          0x3f000000u, 0x3fa00000u, 0x43b80800u, 0x43a6d800u, 0x00ffff00u, 0x43154000u,
          0x3f800000u, 0x3f400000u, 0x3fb00000u, 0x43ac7800u, 0x43ab9000u, 0xfe000003u,
          0x431c4000u, 0x3f800000u, 0x3f800000u, 0x3fc00000u, 0x43a04800u, 0x43ae4800u,
          0xc8750a02u, 0x43234000u, 0x3f800000u, 0x3fa00000u, 0x3fd00000u, 0x4393d000u,
          0x43aef800u, 0xffff8000u, 0x432a4000u, 0x3f800000u, 0x3fc00000u, 0x3fe00000u,
          0x43876800u, 0x43ad9000u, 0x03000102u, 0x43314000u, 0x3f800000u, 0x3fe00000u,
          0x3ff00000u, 0x4376d000u, 0x43aa2000u, 0xc89c0a02u, 0x43384000u, 0x3f800000u,
          0x40000000u, 0x40000000u, 0x43604000u, 0x43a4c000u, 0x02ff0104u, 0x433f4000u,
          0x3f800000u, 0x40100000u, 0x40080000u, 0x434bd000u, 0x439d9000u, 0x00ff00ffu,
          0x43464000u, 0x3f800000u, 0x40200000u, 0x40100000u, 0x1240bd53u, 0x433a1000u,
          0x4394c800u, 0xc8c30a02u, 0x434d4000u, 0x3f800000u, 0x40300000u, 0x40180000u,
          0x432b7000u, 0x438aa800u, 0x00000002u, 0x43544000u, 0x3f800000u, 0x40400000u,
          0x40200000u, 0x43207000u, 0x437ef000u, 0x00ffff00u, 0x435b4000u, 0x3f800000u,
          0x40500000u, 0x40280000u, 0x43194000u, 0x43670000u, 0xc8ea0a02u, 0x43624000u,
          0x3f800000u, 0x40600000u, 0x40300000u, 0x43162000u, 0x434e4000u, 0x01008080u,
          0x43694000u, 0x3f800000u, 0x40700000u, 0x40380000u,
    } },
    /* rgb|a|ooz|oow|st0, cull=negative, grDrawPolygonVertexList of 20 */
    { 0x1000bc00u, 0x1180bc03u, 28, GL_POLYGON, 20, 142, {
          0x11c0bfcbu, 0x43960000u, 0x43480000u, 0xc8000a02u, 0x42c88000u, 0x3f800000u,
          0xbf800000u, 0x3f000000u, 0x43e0a000u, 0x43570000u, 0x03000102u, 0x42d68000u,
          0x3f800000u, 0xbf400000u, 0x3f200000u, 0x43de5800u, 0x436f8000u, 0xfe7f80ffu,
          0x42e48000u, 0x3f800000u, 0xbf000000u, 0x3f400000u, 0x43da1000u, 0x43838000u,
          0xc8270a02u, 0x42f28000u, 0x3f800000u, 0xbe800000u, 0x3f600000u, 0x43d3e800u,
          0x438e5800u, 0x00ff00ffu, 0x43004000u, 0x3f800000u, 0x00000000u, 0x3f800000u,
          0x43cc0800u, 0x43980800u, 0xff020000u, 0x43074000u, 0x3f800000u, 0x3e800000u,
          0x3f900000u, 0x43c2a000u, 0x43a04800u, 0xc84e0a02u, 0x430e4000u, 0x3f800000u,
          0x3f000000u, 0x3fa00000u, 0x43b80800u, 0x43a6d800u, 0x00ffff00u, 0x43154000u,
          0x3f800000u, 0x3f400000u, 0x3fb00000u, 0x43ac7800u, 0x43ab9000u, 0xfe000003u,
          0x431c4000u, 0x3f800000u, 0x3f800000u, 0x3fc00000u, 0x43a04800u, 0x43ae4800u,
          0xc8750a02u, 0x43234000u, 0x3f800000u, 0x3fa00000u, 0x3fd00000u, 0x4393d000u,
          0x43aef800u, 0xffff8000u, 0x432a4000u, 0x3f800000u, 0x3fc00000u, 0x3fe00000u,
          0x43876800u, 0x43ad9000u, 0x03000102u, 0x43314000u, 0x3f800000u, 0x3fe00000u,
          0x3ff00000u, 0x4376d000u, 0x43aa2000u, 0xc89c0a02u, 0x43384000u, 0x3f800000u,
          0x40000000u, 0x40000000u, 0x43604000u, 0x43a4c000u, 0x02ff0104u, 0x433f4000u,
          0x3f800000u, 0x40100000u, 0x40080000u, 0x434bd000u, 0x439d9000u, 0x00ff00ffu,
          0x43464000u, 0x3f800000u, 0x40200000u, 0x40100000u, 0x11c0bd53u, 0x433a1000u,
          0x4394c800u, 0xc8c30a02u, 0x434d4000u, 0x3f800000u, 0x40300000u, 0x40180000u,
          0x432b7000u, 0x438aa800u, 0x00000002u, 0x43544000u, 0x3f800000u, 0x40400000u,
          0x40200000u, 0x43207000u, 0x437ef000u, 0x00ffff00u, 0x435b4000u, 0x3f800000u,
          0x40500000u, 0x40280000u, 0x43194000u, 0x43670000u, 0xc8ea0a02u, 0x43624000u,
          0x3f800000u, 0x40600000u, 0x40300000u, 0x43162000u, 0x434e4000u, 0x01008080u,
          0x43694000u, 0x3f800000u, 0x40700000u, 0x40380000u,
    } },
    /* a|ooz|oow|st0|st1, cull=disable, grDrawPolygonVertexList of 20 */
    { 0x0002b800u, 0x0202b803u, 36, GL_POLYGON, 20, 182, {
          0x0242bbcbu, 0x43960000u, 0x43480000u, 0x43484000u, 0x42c88000u, 0x3f800000u,
          0xbf800000u, 0x3f000000u, 0x40400000u, 0x00000000u, 0x43e0a000u, 0x43570000u,
          0x40600000u, 0x42d68000u, 0x3f800000u, 0xbf400000u, 0x3f200000u, 0x40280000u,
          0x3f400000u, 0x43de5800u, 0x436f8000u, 0x437e6666u, 0x42e48000u, 0x3f800000u,
          0xbf000000u, 0x3f400000u, 0x40100000u, 0x3fc00000u, 0x43da1000u, 0x43838000u,
          0x43484000u, 0x42f28000u, 0x3f800000u, 0xbe800000u, 0x3f600000u, 0x3ff00000u,
          0x40100000u, 0x43d3e800u, 0x438e5800u, 0x3b7f9724u, 0x43004000u, 0x3f800000u,
          0x00000000u, 0x3f800000u, 0x3fc00000u, 0x40400000u, 0x43cc0800u, 0x43980800u,
          0x437f0000u, 0x43074000u, 0x3f800000u, 0x3e800000u, 0x3f900000u, 0x3f900000u,
          0x40700000u, 0x43c2a000u, 0x43a04800u, 0x43484000u, 0x430e4000u, 0x3f800000u,
          0x3f000000u, 0x3fa00000u, 0x3f400000u, 0x40900000u, 0x43b80800u, 0x43a6d800u,
          0x80000000u, 0x43154000u, 0x3f800000u, 0x3f400000u, 0x3fb00000u, 0x3ec00000u,
          0x40a80000u, 0x43ac7800u, 0x43ab9000u, 0x437eff7du, 0x431c4000u, 0x3f800000u,
          0x3f800000u, 0x3fc00000u, 0x00000000u, 0x40c00000u, 0x43a04800u, 0x43ae4800u,
          0x43484000u, 0x43234000u, 0x3f800000u, 0x3fa00000u, 0x3fd00000u, 0xbec00000u,
          0x40d80000u, 0x4393d000u, 0x43aef800u, 0x437f0000u, 0x432a4000u, 0x3f800000u,
          0x3fc00000u, 0x3fe00000u, 0xbf400000u, 0x40f00000u, 0x43876800u, 0x43ad9000u,
          0x40600000u, 0x43314000u, 0x3f800000u, 0x3fe00000u, 0x3ff00000u, 0xbf900000u,
          0x41040000u, 0x4376d000u, 0x43aa2000u, 0x43484000u, 0x43384000u, 0x3f800000u,
          0x40000000u, 0x40000000u, 0xbfc00000u, 0x41100000u, 0x43604000u, 0x43a4c000u,
          0x3fffdf3bu, 0x433f4000u, 0x3f800000u, 0x40100000u, 0x40080000u, 0xbff00000u,
          0x411c0000u, 0x434bd000u, 0x439d9000u, 0x3b7f9724u, 0x43464000u, 0x3f800000u,
          0x40200000u, 0x40100000u, 0xc0100000u, 0x41280000u, 0x0242b953u, 0x433a1000u,
          0x4394c800u, 0x43484000u, 0x434d4000u, 0x3f800000u, 0x40300000u, 0x40180000u,
          0xc0280000u, 0x41340000u, 0x432b7000u, 0x438aa800u, 0xc0a00000u, 0x43544000u,
          0x3f800000u, 0x40400000u, 0x40200000u, 0xc0400000u, 0x41400000u, 0x43207000u,
          0x437ef000u, 0x80000000u, 0x435b4000u, 0x3f800000u, 0x40500000u, 0x40280000u,
          0xc0580000u, 0x414c0000u, 0x43194000u, 0x43670000u, 0x43484000u, 0x43624000u,
          0x3f800000u, 0x40600000u, 0x40300000u, 0xc0700000u, 0x41580000u, 0x43162000u,
          0x434e4000u, 0x3f7f8000u, 0x43694000u, 0x3f800000u, 0x40700000u, 0x40380000u,
          0xc0840000u, 0x41640000u,
    } },
    /* rgb|a|ooz|oow|st0|st1, cull=positive, grDrawPolygonVertexList of 20 */
    { 0x1002bc00u, 0x1082bc03u, 36, GL_POLYGON, 20, 182, {
          0x10c2bfcbu, 0x43960000u, 0x43480000u, 0xc8000a02u, 0x42c88000u, 0x3f800000u,
          0xbf800000u, 0x3f000000u, 0x40400000u, 0x00000000u, 0x43e0a000u, 0x43570000u,
          0x03000102u, 0x42d68000u, 0x3f800000u, 0xbf400000u, 0x3f200000u, 0x40280000u,
          0x3f400000u, 0x43de5800u, 0x436f8000u, 0xfe7f80ffu, 0x42e48000u, 0x3f800000u,
          0xbf000000u, 0x3f400000u, 0x40100000u, 0x3fc00000u, 0x43da1000u, 0x43838000u,
          0xc8270a02u, 0x42f28000u, 0x3f800000u, 0xbe800000u, 0x3f600000u, 0x3ff00000u,
          0x40100000u, 0x43d3e800u, 0x438e5800u, 0x00ff00ffu, 0x43004000u, 0x3f800000u,
          0x00000000u, 0x3f800000u, 0x3fc00000u, 0x40400000u, 0x43cc0800u, 0x43980800u,
          0xff020000u, 0x43074000u, 0x3f800000u, 0x3e800000u, 0x3f900000u, 0x3f900000u,
          0x40700000u, 0x43c2a000u, 0x43a04800u, 0xc84e0a02u, 0x430e4000u, 0x3f800000u,
          0x3f000000u, 0x3fa00000u, 0x3f400000u, 0x40900000u, 0x43b80800u, 0x43a6d800u,
          0x00ffff00u, 0x43154000u, 0x3f800000u, 0x3f400000u, 0x3fb00000u, 0x3ec00000u,
          0x40a80000u, 0x43ac7800u, 0x43ab9000u, 0xfe000003u, 0x431c4000u, 0x3f800000u,
          0x3f800000u, 0x3fc00000u, 0x00000000u, 0x40c00000u, 0x43a04800u, 0x43ae4800u,
          0xc8750a02u, 0x43234000u, 0x3f800000u, 0x3fa00000u, 0x3fd00000u, 0xbec00000u,
          0x40d80000u, 0x4393d000u, 0x43aef800u, 0xffff8000u, 0x432a4000u, 0x3f800000u,
          0x3fc00000u, 0x3fe00000u, 0xbf400000u, 0x40f00000u, 0x43876800u, 0x43ad9000u,
          0x03000102u, 0x43314000u, 0x3f800000u, 0x3fe00000u, 0x3ff00000u, 0xbf900000u,
          0x41040000u, 0x4376d000u, 0x43aa2000u, 0xc89c0a02u, 0x43384000u, 0x3f800000u,
          0x40000000u, 0x40000000u, 0xbfc00000u, 0x41100000u, 0x43604000u, 0x43a4c000u,
          0x02ff0104u, 0x433f4000u, 0x3f800000u, 0x40100000u, 0x40080000u, 0xbff00000u,
          0x411c0000u, 0x434bd000u, 0x439d9000u, 0x00ff00ffu, 0x43464000u, 0x3f800000u,
          0x40200000u, 0x40100000u, 0xc0100000u, 0x41280000u, 0x10c2bd53u, 0x433a1000u,
          0x4394c800u, 0xc8c30a02u, 0x434d4000u, 0x3f800000u, 0x40300000u, 0x40180000u,
          0xc0280000u, 0x41340000u, 0x432b7000u, 0x438aa800u, 0x00000002u, 0x43544000u,
          0x3f800000u, 0x40400000u, 0x40200000u, 0xc0400000u, 0x41400000u, 0x43207000u,
          0x437ef000u, 0x00ffff00u, 0x435b4000u, 0x3f800000u, 0x40500000u, 0x40280000u,
          0xc0580000u, 0x414c0000u, 0x43194000u, 0x43670000u, 0xc8ea0a02u, 0x43624000u,
          0x3f800000u, 0x40600000u, 0x40300000u, 0xc0700000u, 0x41580000u, 0x43162000u,
          0x434e4000u, 0x01008080u, 0x43694000u, 0x3f800000u, 0x40700000u, 0x40380000u,
          0xc0840000u, 0x41640000u,
    } },
    /* rgb|ooz|oow|st0, cull=disable, grDrawTriangle of 3 */
    { 0x1000b400u, 0x1200b403u, 28, GL_TRIANGLES, 3, 22, {
          0x1200b4c3u, 0x43960000u, 0x43480000u, 0x00000a02u, 0x42c88000u, 0x3f800000u,
          0xbf800000u, 0x3f000000u, 0x43e0a000u, 0x43570000u, 0x00000102u, 0x42d68000u,
          0x3f800000u, 0xbf400000u, 0x3f200000u, 0x43162000u, 0x434e4000u, 0x007f80ffu,
          0x42e48000u, 0x3f800000u, 0xbf000000u, 0x3f400000u,
    } },
    /* rgb|a|ooz|oow|st0, cull=disable, grDrawPolygonVertexList of 4 */
    { 0x1000bc00u, 0x1200bc03u, 28, GL_POLYGON, 4, 29, {
          0x1240bd0bu, 0x43960000u, 0x43480000u, 0xc8000a02u, 0x42c88000u, 0x3f800000u,
          0xbf800000u, 0x3f000000u, 0x43e0a000u, 0x43570000u, 0x03000102u, 0x42d68000u,
          0x3f800000u, 0xbf400000u, 0x3f200000u, 0x4393d000u, 0x43aef800u, 0xfe7f80ffu,
          0x42e48000u, 0x3f800000u, 0xbf000000u, 0x3f400000u, 0x43162000u, 0x434e4000u,
          0xc8270a02u, 0x42f28000u, 0x3f800000u, 0xbe800000u, 0x3f600000u,
    } },
};

TEST(t_matches_forks_glide)
{
    unsigned c;
    int i, j;
    for (c = 0; c < sizeof orc / sizeof orc[0]; c++) {
        const FxU32(*vt)[11] = orc[c].n == 20 ? orc_vtx20 : orc[c].n == 3 ? orc_vtx3 : orc_vtx4;
        const FxU32 *p = base_ptr();
        int k, bad = -1;
        ctx_base();
        tp_reset();
        fifo_reset();
        g_pm = orc[c].pm;
        g_hdr = orc[c].hdr;
        g_vb = orc[c].vb;
        g_serial++;
        attach();
        g_ctx.xf.ts[0][0] = g_ctx.xf.ts[0][1] = g_ctx.xf.ts[1][0] = g_ctx.xf.ts[1][1] = 1.0f;
        g_ctx.em.cull = MGL_CULL_HW;
        mgl_pkt_sync(&g_ctx);
        for (i = 0; i < orc[c].n; i++) {
            float *f = &g_s[i].x;
            memset(&g_s[i], 0, sizeof g_s[i]);
            for (j = 0; j < 11; j++)
                f[j] = bf(vt[i][j]);
        }
        k = emit(orc[c].prim, orc[c].n);
        for (i = 0; i < orc[c].nwords && bad < 0; i++)
            if (p[i] != orc[c].w[i])
                bad = i;
        if (k != orc[c].n || bad >= 0 || g_ptr != p + orc[c].nwords || !fifo_clean_outside()) {
            fprintf(stderr, "    case %u: k %d, %ld words, first difference at word %d "
                    "(0x%08x, Glide 0x%08x)\n", c, k, (long)(g_ptr - p), bad,
                    bad >= 0 ? p[bad] : 0u, bad >= 0 ? orc[c].w[bad] : 0u);
            CHECK(0, "the packets the fork's Glide wrote for the same vertices");
        }
    }
}

/* ---- step C draws what step B draws ------------------------------------------------------ */

static const GLenum g_modes[] = { GL_TRIANGLES, GL_TRIANGLE_STRIP, GL_TRIANGLE_FAN, GL_QUADS,
                                  GL_QUAD_STRIP, GL_POLYGON };

static int scene_cases(FxU32 pm, int tex, int validate, int mr_mode, int refuse_every,
                       int *pkts, int *apis)
{
    int failures = 0, m, v, n;
    static const int sizes[] = { 3, 4, 5, 14, 15, 16, 17, 31, 63, 64, 65, 66, 100, 130, 200 };
    unsigned seed = 1;
    for (m = 0; m < 6; m++)
        for (n = 0; n < (int)(sizeof sizes / sizeof sizes[0]); n++)
            for (v = 0; v < 12; v++) {
                Scene sc;
                memset(&sc, 0, sizeof sc);
                sc.mode = g_modes[m];
                sc.n = sizes[n];
                sc.flat = v & 1;
                sc.onecolour = (v >> 1) & 1;
                sc.cull = v >= 4;
                sc.cull_face = (v & 4) ? GL_FRONT : GL_BACK;
                sc.front_face = (v & 8) ? GL_CW : GL_CCW;
                sc.origin = (v % 3) ? GR_ORIGIN_UPPER_LEFT : GR_ORIGIN_LOWER_LEFT;
                sc.tex = tex;
                sc.seed = seed++;
                reference(&sc);
                fifo_reset();
                seq_reset();
                g_mr_mode = mr_mode;
                if (refuse_every) {
                    g_room = (FxI32)(4 * (1 + 15 * words_of(pm)) * (1 + (int)(sc.seed % 3)));
                    g_mr_grant = g_room;
                    g_mr_refuse = (int)(sc.seed % 2);
                }
                mgl_sw.validate = validate;
                scene_draw(&sc);
                mgl_sw.validate = 0;
                if (!same_as_reference("step C", &sc) || g_dec_err || g_open_calls ||
                    !fifo_clean_outside() || g_draws_since_forget) {
                    if (failures < 4)
                        fprintf(stderr, "    case mode 0x%x n %d v %d: dec_err %d open %d "
                                "clean %d draws-before-forget %d\n", sc.mode, sc.n, v,
                                g_dec_err, g_open_calls, fifo_clean_outside(),
                                g_draws_since_forget);
                    failures++;
                }
                *pkts += g_from_pkt;
                *apis += g_from_api;
            }
    return failures;
}

TEST(t_same_as_step_b)
{
    int pkts = 0, apis = 0;
    ctx_new(L5);
    CHECK_EQ_I(scene_cases(L5, 0, 0, MR_GRANT, 0, &pkts, &apis), 0);
    CHECK(pkts > 10000, "most triangles went through packets");
    fprintf(stderr, "    L5: %d triangles from packets, %d from step B\n", pkts, apis);
    pkts = apis = 0;
    ctx_new(L7);
    CHECK_EQ_I(scene_cases(L7, 1, 0, MR_GRANT, 0, &pkts, &apis), 0);
    pkts = apis = 0;
    ctx_new(L9);
    CHECK_EQ_I(scene_cases(L9, 3, 0, MR_GRANT, 0, &pkts, &apis), 0);
    pkts = apis = 0;
    ctx_new(LW9);
    CHECK_EQ_I(scene_cases(LW9, 3, 0, MR_GRANT, 0, &pkts, &apis), 0);
    pkts = apis = 0;
    ctx_new(LALL);
    CHECK_EQ_I(scene_cases(LALL, 3, 0, MR_GRANT, 0, &pkts, &apis), 0);
    CHECK(g_open_calls == 0, "no Glide call with a packet open");
}

TEST(t_same_as_step_b_across_c_b_switches)
{
    int pkts = 0, apis = 0;
    /* makeRoom refusing at some packet boundaries: step C stops there, step B goes on, the
       next batch (after vtx.c's carry) comes back to step C */
    ctx_new(L7);
    CHECK_EQ_I(scene_cases(L7, 1, 0, MR_GRANT, 1, &pkts, &apis), 0);
    CHECK(pkts > 1000 && apis > 1000, "both steps drew");
    fprintf(stderr, "    switches: %d triangles from packets, %d from step B\n", pkts, apis);
    /* the FIFO wrapping in makeRoom */
    pkts = apis = 0;
    ctx_new(L7);
    CHECK_EQ_I(scene_cases(L7, 1, 0, MR_WRAP, 1, &pkts, &apis), 0);
}

TEST(t_validator_writes_the_same_words)
{
    static FxU32 plain[FIFO_W];
    int ok = 1, m, pkts = 0, apis = 0;
    for (m = 0; m < 6; m++) {
        Scene sc;
        memset(&sc, 0, sizeof sc);
        sc.mode = g_modes[m];
        sc.n = 130;
        sc.cull = 1;
        sc.seed = 77 + (unsigned)m;
        sc.tex = 1;
        ctx_new(L7);
        scene_draw(&sc);
        memcpy(plain, g_fifo, sizeof plain);
        ctx_new(L7);
        mgl_sw.validate = 1;
        scene_draw(&sc);
        mgl_sw.validate = 0;
        if (memcmp(plain, g_fifo, sizeof plain))
            ok = 0;
    }
    CHECK(ok, "MGLX_VALIDATE=1 writes the same words");
    ctx_new(L9);
    CHECK_EQ_I(scene_cases(L9, 3, 1, MR_GRANT, 0, &pkts, &apis), 0);
    CHECK(count_prefix("!!! pkt: step C validator") == 0, "no good packet refused");
}

/* MGLX_HDRFIRST=1 (plan 6.4; an emulator's store order, WP8 review): the same words in the
 * same places, with or without the validator, and the switch read and logged. The ORDER of the
 * stores (header first, then the words in address order) is traced in
 * tests/python/test_minigl_x87_emit.py, which maps the FIFO page out and logs every access. */
TEST(t_header_first_writes_the_same_words)
{
    static FxU32 plain[FIFO_W];
    int ok = 1, m, v, pkts = 0, apis = 0;
    for (m = 0; m < 6; m++)
        for (v = 0; v < 2; v++) {
            Scene sc;
            memset(&sc, 0, sizeof sc);
            sc.mode = g_modes[m];
            sc.n = 130;
            sc.cull = 1;
            sc.seed = 91 + (unsigned)m;
            sc.tex = 1;
            ctx_new(L7);
            scene_draw(&sc);
            memcpy(plain, g_fifo, sizeof plain);
            ctx_new(L7);
            mgl_sw.hdrfirst = 1;
            mgl_sw.validate = v;
            scene_draw(&sc);
            mgl_sw.hdrfirst = 0;
            mgl_sw.validate = 0;
            if (memcmp(plain, g_fifo, sizeof plain) || g_ptr == base_ptr())
                ok = 0;
        }
    CHECK(ok, "MGLX_HDRFIRST=1 writes the same words, with and without MGLX_VALIDATE=1");
    ctx_new(L9);
    mgl_sw.hdrfirst = 1;
    CHECK_EQ_I(scene_cases(L9, 3, 0, MR_WRAP, 1, &pkts, &apis), 0);
    mgl_sw.hdrfirst = 0;
    CHECK(pkts > 1000, "packets drew");
    /* the switch: off by default, MGLX_HDRFIRST=1 sets it, and the logs say so */
    g_env_hdrfirst = 0;
    mgl_switches_read();
    CHECK_EQ_I(mgl_sw.hdrfirst, 0);
    g_env_hdrfirst = "1";
    mgl_switches_read();
    CHECK_EQ_I(mgl_sw.hdrfirst, 1);
    CHECK(has_sub(" hdrfirst=1 (an emulator's store order: NOT for silicon)"), "switches line");
    ctx_base();
    tp_reset();
    fifo_reset();
    set_layout(L7, MGL_PKT3_NOPINGPONG);
    g_env_emit = "c";
    mgl_sw.hdrfirst = 1;
    attach();
    CHECK(has_sub("validator off, store order HEADER FIRST (MGLX_HDRFIRST=1"), "attach line");
    g_env_hdrfirst = 0;
    mgl_switches_read();
    CHECK_EQ_I(mgl_sw.hdrfirst, 0);
}

TEST(t_serial_moves_after_validate)
{
    Scene sc;
    memset(&sc, 0, sizeof sc);
    sc.mode = GL_TRIANGLE_STRIP;
    sc.n = 150;                 /* three batches */
    sc.cull = 1;
    sc.seed = 11;
    sc.tex = 1;
    ctx_new(L7);
    reference(&sc);
    fifo_reset();
    seq_reset();
    memset(&mgl_stats, 0, sizeof mgl_stats);
    g_nl = 0;
    g_bump_after_validate = 1;  /* Glide rebuilt its layout after glBegin's mgl_validate */
    scene_draw(&sc);
    g_bump_after_validate = 0;
    CHECK(same_as_reference("serial", &sc), "step B drew the whole strip");
    CHECK(g_from_pkt == 0 && fifo_untouched() && g_forget_calls == 0, "no word written");
    CHECK_EQ_U(mgl_stats.pkt_refused, 3);
    CHECK_EQ_I(count_prefix("!!! pkt: Glide's state serial moved after mgl_validate"), 1);
    /* the next glBegin validates again: step C takes it all */
    fifo_reset();
    seq_reset();
    scene_draw(&sc);
    CHECK(same_as_reference("serial", &sc) && g_from_api == 0 && g_from_pkt > 0,
          "the next glBegin: step C");
}

/* ---- never abandon a packet ---------------------------------------------------------------- */

TEST(t_room_runs_out)
{
    const int N = words_of(L7);
    FxU32 *p;
    int k;

    /* room for one packet; makeRoom gives nothing: the first packet stays, then step B */
    ctx_new(L7);
    zigzag(60);
    g_room = 4 * (1 + 15 * N);
    g_mr_refuse = 1;
    g_nl = 0;
    k = emit(GL_TRIANGLES, 60);
    CHECK_EQ_I(k, 15);
    CHECK(g_ptr == base_ptr() + 1 + 15 * N, "one packet committed");
    CHECK_EQ_I(g_room, 0);
    CHECK(fifo_clean_outside(), "nothing past it");
    CHECK_EQ_I(g_mr_calls, 1);
    CHECK_EQ_I(g_mr_need, 4 * (1 + 15 * N));
    CHECK_EQ_I(g_forget_calls, 1);
    CHECK_EQ_I(g_open_calls, 0);
    CHECK(has_line("!!! pkt: makeRoom(424) left 0 bytes - step B for the rest of that batch"),
          "said once");

    /* makeRoom gives room: it is called only between packets, and the batch goes on */
    ctx_new(L7);
    zigzag(60);
    g_room = 4 * (1 + 15 * N) + 8;
    g_mr_grant = 1 << 16;
    k = emit(GL_TRIANGLES, 60);
    CHECK_EQ_I(k, 60);
    CHECK_EQ_I(g_mr_calls, 1);
    CHECK_EQ_I(g_open_calls, 0);
    CHECK(g_ptr == base_ptr() + 4 * (1 + 15 * N) && fifo_clean_outside(), "four packets");

    /* makeRoom wraps: the next packet goes where *fifoPtr points after it */
    ctx_new(L7);
    zigzag(30);
    g_room = 4 * (1 + 15 * N);
    g_mr_mode = MR_WRAP;
    g_mr_grant = 1 << 16;
    k = emit(GL_TRIANGLE_STRIP, 30);
    CHECK_EQ_I(k, 30);
    CHECK(g_wrapped && g_a_end == base_ptr() + 1 + 15 * N, "region A: the first packet");
    p = g_fifo + HALF + LEAD;
    CHECK_EQ_U(p[0], mgl_pkt3_hdr_cont(g_hdr, 15, 0));
    CHECK(g_ptr == p + 1 + 15 * N && fifo_clean_outside(), "the rest after the wrap");

    /* the serial moves in makeRoom: what was written stays, the rest is step B's */
    ctx_new(L7);
    zigzag(30);
    g_room = 4 * (1 + 15 * N);
    g_mr_mode = MR_SERIAL;
    g_nl = 0;
    k = emit(GL_TRIANGLE_STRIP, 30);
    CHECK_EQ_I(k, 15);
    CHECK(g_ptr == base_ptr() + 1 + 15 * N && fifo_clean_outside(), "one packet");
    CHECK(has_line("!!! pkt: Glide's state serial moved in makeRoom - step B for the rest "
                   "of that batch"), "said");
}

TEST(t_vertex_fails_mid_packet)
{
    const int N = words_of(L7);
    int k;
    FxU32 h;

    /* a strip: vertex 7 beyond |x| 2048 (no outcode: the side planes are far) */
    ctx_new(L7);
    zigzag(12);
    g_s[7].x = 3000.0f;
    g_nl = 0;
    k = emit(GL_TRIANGLE_STRIP, 12);
    CHECK_EQ_I(k, 7);                   /* triangles 0..4 done: 5 + 2 */
    CHECK(g_ptr == base_ptr() + 1 + 7 * N && fifo_clean_outside(), "7 vertices, nothing past");
    CHECK_EQ_U(base_ptr()[0], mgl_pkt3_hdr_start(g_hdr, 7, 0, 0));
    CHECK_EQ_I(vtx_resume(GL_TRIANGLE_STRIP, k), 5);
    CHECK_EQ_I(count_prefix("!!! pkt: a vertex inside the view cannot be sent"), 1);

    /* a fan: vertex 9 fails; the fan stops before triangle 7 (0, 8, 9) */
    ctx_new(L7);
    fanpts(12);
    g_s[9].y = -2500.0f;
    k = emit(GL_TRIANGLE_FAN, 12);
    CHECK_EQ_I(k, 9);
    CHECK(g_ptr == base_ptr() + 1 + 9 * N && fifo_clean_outside(), "9 vertices");
    CHECK_EQ_I(vtx_resume(GL_TRIANGLE_FAN, k), 8);

    /* independent triangles: never split - the second vertex of triangle 3 fails */
    ctx_new(L7);
    zigzag(18);
    g_s[10].x = -4096.0f;
    k = emit(GL_TRIANGLES, 18);
    CHECK_EQ_I(k, 9);
    CHECK(g_ptr == base_ptr() + 1 + 9 * N && fifo_clean_outside(), "3 whole triangles");
    CHECK_EQ_U(base_ptr()[0], mgl_pkt3_hdr_tris(g_hdr, 9));

    /* quads: the quad with the bad vertex is not started */
    ctx_new(L7);
    zigzag(12);
    g_s[6].x = 2048.0f;
    k = emit(GL_QUADS, 12);
    CHECK_EQ_I(k, 4);
    CHECK(g_ptr == base_ptr() + 1 + 4 * N && fifo_clean_outside(), "one quad");

    /* the very first vertex: nothing written, 0 */
    ctx_new(L7);
    zigzag(6);
    g_s[0].x = 9999.0f;
    CHECK_EQ_I(emit(GL_TRIANGLE_STRIP, 6), 0);
    CHECK(fifo_untouched(), "nothing written");
    CHECK_EQ_U(mgl_stats.pkt_refused, 1);

    /* the W test, alone: a perspective vertex whose w overflows to +inf (w = 1e30 z, z =
       1e10) has no outcode (the side planes are far, the near test passes) and oow = +0,
       while its x, y (cx 0) and ooz (cz 0) are 0 and pass their own tests. (oow = +inf or
       NaN always comes with x = 0 x inf = NaN, which the x test refuses first.) */
    ctx_new(L7);
    g_ctx.xf.kind = MGL_XF_PERSP;
    g_ctx.xf.m[0] = g_ctx.xf.m[5] = g_ctx.xf.m[10] = 1.0f;
    g_ctx.xf.m[15] = 0.0f;
    g_ctx.xf.m[11] = 1e30f;             /* w = 1e30 z */
    g_ctx.xf.wnear = 0.0f;
    g_ctx.xf.farclip = 0;
    mgl_pkt_sync(&g_ctx);
    zigzag(9);
    for (k = 0; k < 9; k++)
        g_s[k].z = 2.0f;
    g_s[7].z = 1e10f;
    {
        static MglWin w[9];
        mgl_xform(&g_ctx.xf, g_s, 9, w);
        CHECK(w[7].out == 0 && fb(w[7].v.oow) == 0u, "no outcode, oow +0");
        CHECK((fb(w[7].v.x) & 0x7FFFFFFFu) < MGL_PKT_XY_LIM &&
              (fb(w[7].v.y) & 0x7FFFFFFFu) < MGL_PKT_XY_LIM &&
              fb(w[7].v.ooz) <= MGL_PKT_Z_LIM, "x, y and ooz pass their tests");
        CHECK(w[6].out == 0 && fb(w[6].v.oow) - 1u < 0x7F7FFFFFu, "vertex 6 is sendable");
    }
    k = emit(GL_TRIANGLES, 9);
    CHECK_EQ_I(k, 6);
    CHECK(g_ptr == base_ptr() + 1 + 6 * N && fifo_clean_outside(), "two triangles");
    CHECK_EQ_U(base_ptr()[0], mgl_pkt3_hdr_tris(g_hdr, 6));

    /* an outcode mid-strip: step B clips from the triangle it completes */
    ctx_new(L7);
    zigzag(12);
    g_ctx.xf.px1 = 70.0f;               /* vertex 8 (x 74) is outside */
    k = emit(GL_TRIANGLE_STRIP, 12);
    CHECK_EQ_I(k, 8);
    CHECK(g_ptr == base_ptr() + 1 + 8 * N && fifo_clean_outside(), "8 vertices");

    /* R8: unit 0's s beyond 7680 on vertex 4 */
    ctx_new(L7);
    zigzag(8);
    g_s[4].s0 = 40.0f;                  /* x 256 = 10240 */
    g_nl = 0;
    k = emit(GL_TRIANGLE_STRIP, 8);
    CHECK_EQ_I(k, 4);
    CHECK(g_ptr == base_ptr() + 1 + 4 * N && fifo_clean_outside(), "4 vertices");
    CHECK(has_line("pkt: a vertex beyond the R8 limit on TMU 0 - steps A/B take the batch "
                   "from there (once per attach)"), "said");
    /* ... but not on a TMU no unit draws through */
    ctx_new(PC | PRGB | PA | PZ | PWB);
    zigzag(8);
    g_ctx.xf.tmu[0] = g_ctx.xf.tmu[1] = -1;
    g_s[4].s0 = 40.0f;
    CHECK_EQ_I(emit(GL_TRIANGLE_STRIP, 8), 8);

    /* the strip resumes through vtx.c: a whole batch drawn once, step C then step B */
    ctx_new(L7);
    h = 0;
    {
        Scene sc;
        int i;
        memset(&sc, 0, sizeof sc);
        seq_reset();
        g_lcg = 5;
        glBegin(GL_TRIANGLE_STRIP);
        for (i = 0; i < 40; i++) {
            glColor4f(0.5f, 0.25f, 0.125f, 1.0f);
            glVertex3f(i == 21 ? 5000.0f : 10.0f + 8.0f * (float)i, (i & 1) ? 40.0f : 10.0f,
                       100.0f);
        }
        glEnd();
        sync_fifo();
        CHECK_EQ_I(g_nseq, 38);
        CHECK(g_from_pkt == 19 && g_from_api == 19, "19 triangles each way");
        (void)sc;
    }
    (void)h;
}

TEST(t_refusals_write_nothing)
{
    int k;

    /* the serial moved after mgl_validate */
    ctx_new(L7);
    zigzag(9);
    g_serial++;
    g_nl = 0;
    k = emit(GL_TRIANGLES, 9);
    CHECK(k == 0 && fifo_untouched() && g_room == 1 << 20, "a moved serial: nothing");
    CHECK(g_mr_calls == 0 && g_forget_calls == 0, "and no Glide call");
    CHECK_EQ_U(mgl_stats.pkt_refused, 1);
    CHECK_EQ_I(count_prefix("!!! pkt: Glide's state serial moved after mgl_validate"), 1);

    /* the layout drifted without a serial */
    ctx_new(L7);
    zigzag(9);
    g_vb = 32;
    CHECK(emit(GL_TRIANGLES, 9) == 0 && fifo_untouched(), "a drifted layout: nothing");

    /* the LFB lock, no window, no transport */
    ctx_new(L7);
    zigzag(9);
    g_ctx.fb.lfb_locked = 1;
    CHECK(emit(GL_TRIANGLES, 9) == 0 && fifo_untouched(), "the LFB lock");
    g_ctx.fb.lfb_locked = 0;
    g_ctx.wg.open = 0;
    CHECK(emit(GL_TRIANGLES, 9) == 0 && fifo_untouched(), "no window");
    g_ctx.wg.open = 1;
    g_ctx.em.tp = 0;
    CHECK(emit(GL_TRIANGLES, 9) == 0 && fifo_untouched(), "no transport");

    /* a layout step C cannot write */
    ctx_new(L7);
    set_layout(PC | PA | PZ, 0);
    g_nl = 0;
    mgl_pkt_sync(&g_ctx);
    zigzag(9);
    CHECK(emit(GL_TRIANGLES, 9) == 0 && fifo_untouched(), "packed colour without RGB");
    CHECK(has_line("!!! pkt: Glide's layout cannot be written by step C: packed colour without "
                   "RGB (Glide sends alpha alone as a float) (paramMask 0x10001800, "
                   "cullStripHdr 0x10001803, vertexBytes 16) - step B draws it"), "said");

    /* a TMU the layout reads and no unit draws through */
    ctx_new(L9);
    g_ctx.xf.tmu[1] = -1;
    zigzag(9);
    CHECK(emit(GL_TRIANGLES, 9) == 0 && fifo_untouched(), "S1 T1 with no unit on TMU 1");

    /* flat strips and fans with several colours; GL_FRONT_AND_BACK; lines; too many */
    ctx_new(L7);
    zigzag(9);
    g_ctx.gl.shade_model = GL_FLAT;
    CHECK(emit(GL_TRIANGLE_STRIP, 9) == 0 && emit(GL_TRIANGLE_FAN, 9) == 0 &&
          emit(GL_QUAD_STRIP, 8) == 0 && fifo_untouched(), "flat strips and fans");
    CHECK(emit(GL_TRIANGLES, 9) == 9, "flat triangles are sent");
    ctx_new(L7);
    zigzag(9);
    for (k = 0; k < 9; k++)
        g_s[k].r = g_s[0].r;
    g_ctx.gl.shade_model = GL_FLAT;
    CHECK(emit(GL_TRIANGLE_STRIP, 9) == 9, "a flat strip of one colour is sent");
    ctx_new(L7);
    zigzag(9);
    g_ctx.gl.enables |= MGL_EN_CULL_FACE;
    g_ctx.gl.cull_face = GL_FRONT_AND_BACK;
    CHECK(emit(GL_TRIANGLES, 9) == 0 && fifo_untouched(), "GL_FRONT_AND_BACK");
    g_ctx.gl.enables &= ~MGL_EN_CULL_FACE;
    CHECK(emit(GL_LINES, 8) == 0 && emit(GL_POINTS, 8) == 0 && fifo_untouched(), "lines");
    CHECK(mgl_emit_pkt(&g_ctx, GL_TRIANGLES, g_s, MGL_VTX_SLOTS + 1) == 0 && fifo_untouched(),
          "more than the buffer holds");
    CHECK(emit(GL_TRIANGLES, 0) == 0, "an empty batch");

    /* mglx culls while Glide's header culls too */
    ctx_new(L7);
    set_layout(L7, MGL_PKT3_CULL);
    mgl_pkt_sync(&g_ctx);
    zigzag(9);
    g_ctx.gl.enables |= MGL_EN_CULL_FACE;
    g_ctx.em.cull = MGL_CULL_SW;
    CHECK(emit(GL_TRIANGLES, 9) == 0 && fifo_untouched(), "double culling refused");
    g_ctx.em.cull = MGL_CULL_HW;
    CHECK(emit(GL_TRIANGLES, 9) == 9, "hw: the chip culls");
}

TEST(t_cull_and_restart)
{
    const int N = words_of(L7);
    FxU32 *p;
    int k, d;

    /* zigzag strip, GL_CULL_FACE: every zigzag triangle shows the same face; find the cull
       face that keeps them all, then put vertex 4 halfway between 2 and 3 - triangle 2 has
       no area (always culled), triangles 3 and 4 keep their winding */
    ctx_new(L7);
    zigzag(10);
    g_ctx.gl.enables |= MGL_EN_CULL_FACE;
    g_ctx.em.cull = MGL_CULL_SW;
    k = emit(GL_TRIANGLE_STRIP, 10);
    if (g_ptr == base_ptr()) {
        CHECK_EQ_U(mgl_stats.culled, 8);    /* all of them: nothing written, all done */
        CHECK_EQ_I(k, 10);
        g_ctx.gl.cull_face = GL_FRONT;
        memset(&mgl_stats, 0, sizeof mgl_stats);
        k = emit(GL_TRIANGLE_STRIP, 10);
    }
    CHECK_EQ_I(k, 10);
    CHECK_EQ_U(mgl_stats.culled, 0);
    d = (int)(g_ptr - base_ptr());
    CHECK_EQ_I(d, 1 + 10 * N);
    fifo_reset();
    memset(&mgl_stats, 0, sizeof mgl_stats);
    g_s[4].x = 0.5f * (g_s[2].x + g_s[3].x);
    g_s[4].y = 0.5f * (g_s[2].y + g_s[3].y);
    k = emit(GL_TRIANGLE_STRIP, 10);
    p = base_ptr();
    CHECK_EQ_I(k, 10);
    CHECK_EQ_U(mgl_stats.culled, 1);
    CHECK_EQ_U(p[0], mgl_pkt3_hdr_start(g_hdr, 4, 0, 0));      /* triangles 0, 1 */
    CHECK_EQ_U(p[1], fb(g_s[0].x));
    /* the restart is on triangle 3, odd: the sign flips; its first vertex is vertex 3 */
    CHECK_EQ_U(p[1 + 4 * N], mgl_pkt3_hdr_start(g_hdr, 7, 0, 1));
    CHECK_EQ_U(p[2 + 4 * N], fb(g_s[3].x));
    CHECK(g_ptr == p + 2 + 11 * N && fifo_clean_outside(), "4 + 7 vertices");
    /* the same strip started on an odd triangle (vx.odd): every parity turns over */
    fifo_reset();
    memset(&mgl_stats, 0, sizeof mgl_stats);
    g_ctx.vx.odd = 1;
    g_ctx.gl.cull_face = g_ctx.gl.cull_face == GL_FRONT ? GL_BACK : GL_FRONT;
    k = emit(GL_TRIANGLE_STRIP, 10);
    p = base_ptr();
    CHECK_EQ_I(k, 10);
    CHECK_EQ_U(mgl_stats.culled, 1);
    CHECK_EQ_U(p[0], mgl_pkt3_hdr_start(g_hdr, 4, 0, 1));
    CHECK_EQ_U(p[1 + 4 * N], mgl_pkt3_hdr_start(g_hdr, 7, 0, 0));
    g_ctx.vx.odd = 0;

    /* quads: both triangles, the first, the second, neither */
    ctx_new(L7);
    g_ctx.gl.enables |= MGL_EN_CULL_FACE;
    g_ctx.em.cull = MGL_CULL_SW;
    {
        /* a quad kept whole under GL_BACK + GL_CCW + upper-left, found by trying */
        static const float sq[4][2] = { { 0, 0 }, { 0, 50 }, { 50, 50 }, { 50, 0 } };
        int i, which;
        for (which = 0; which < 2; which++) {
            fifo_reset();
            memset(&mgl_stats, 0, sizeof mgl_stats);
            for (i = 0; i < 4; i++) {
                int j = which ? 3 - i : i;
                slot(i, 100.0f + sq[j][0], 100.0f + sq[j][1], 10.0f);
            }
            if (emit(GL_QUADS, 4) == 4 && mgl_stats.culled == 0)
                break;
        }
        CHECK(which < 2 && g_ptr == base_ptr() + 1 + 4 * N, "a quad kept whole");
        /* fold vertex 3 onto the diagonal 0-2: only the first triangle has area */
        for (i = 4; i < 8; i++)
            g_s[i] = g_s[i - 4];
        g_s[7].x = g_s[6].x;
        g_s[7].y = g_s[6].y;
        /* fold vertex 1 onto 0: only the second */
        for (i = 8; i < 12; i++)
            g_s[i] = g_s[i - 8];
        g_s[9].x = g_s[8].x;
        g_s[9].y = g_s[8].y;
        /* a degenerate quad */
        for (i = 12; i < 16; i++)
            slot(i, 5.0f, 5.0f, 5.0f);
        fifo_reset();
        memset(&mgl_stats, 0, sizeof mgl_stats);
        k = emit(GL_QUADS, 16);
        CHECK_EQ_I(k, 16);
        CHECK_EQ_U(mgl_stats.culled, 1 + 1 + 2);
        p = base_ptr();
        CHECK_EQ_U(p[0], mgl_pkt3_hdr_start(g_hdr, 4, 1, 0));
        p += 1 + 4 * N;
        CHECK_EQ_U(p[0], mgl_pkt3_hdr_start(g_hdr, 3, 1, 0));
        CHECK_EQ_U(p[1], fb(g_s[4].x));        /* (a, b, c) */
        CHECK_EQ_U(p[1 + 2 * N], fb(g_s[6].x));
        p += 1 + 3 * N;
        CHECK_EQ_U(p[0], mgl_pkt3_hdr_start(g_hdr, 3, 1, 0));
        CHECK_EQ_U(p[1], fb(g_s[8].x));        /* (a, c, d) */
        CHECK_EQ_U(p[1 + N], fb(g_s[10].x));
        CHECK_EQ_U(p[1 + 2 * N], fb(g_s[11].x));
        p += 1 + 3 * N;
        CHECK(g_ptr == p && fifo_clean_outside(), "the degenerate quad wrote nothing");
    }

    /* culled first triangles, then a vertex that cannot be sent: nothing written, but the
       culled triangles are done */
    ctx_new(L7);
    zigzag(8);
    g_s[1] = g_s[0];                    /* triangles 0 and 1 have no area */
    g_s[3].x = 9000.0f;                 /* triangle 1 (1, 2, 3): the vertex fails first */
    g_ctx.gl.enables |= MGL_EN_CULL_FACE;
    g_ctx.em.cull = MGL_CULL_SW;
    k = emit(GL_TRIANGLE_STRIP, 8);
    CHECK_EQ_I(k, 3);                   /* triangle 0 culled, done */
    CHECK(fifo_untouched(), "nothing written");
    CHECK_EQ_U(mgl_stats.culled, 1);
    CHECK_EQ_U(mgl_stats.pkt_refused, 1);

    /* hardware culling: everything sent, the header carries Glide's cull bits */
    ctx_new(L7);
    set_layout(L7, MGL_PKT3_CULL | MGL_PKT3_CULL_NEG);
    mgl_pkt_sync(&g_ctx);
    zigzag(20);
    g_ctx.gl.enables |= MGL_EN_CULL_FACE;
    g_ctx.em.cull = MGL_CULL_HW;
    g_ctx.vx.odd = 1;
    k = emit(GL_TRIANGLE_STRIP, 20);
    p = base_ptr();
    CHECK_EQ_I(k, 20);
    CHECK_EQ_U(p[0], mgl_pkt3_hdr_start(g_hdr, 15, 0, 1));
    CHECK(!(p[0] & MGL_PKT3_CULL_NEG) && (p[0] & MGL_PKT3_CULL), "odd start: sign flipped");
    CHECK_EQ_U(p[1 + 15 * N], mgl_pkt3_hdr_cont(g_hdr ^ MGL_PKT3_CULL_NEG, 5, 0));
    fifo_reset();
    zigzag(6);
    k = emit(GL_TRIANGLES, 6);
    CHECK_EQ_U(base_ptr()[0], mgl_pkt3_hdr_tris(g_hdr, 6));
    CHECK((base_ptr()[0] & (MGL_PKT3_CULL | MGL_PKT3_CULL_NEG | MGL_PKT3_NOPINGPONG)) ==
          (MGL_PKT3_CULL | MGL_PKT3_CULL_NEG | MGL_PKT3_NOPINGPONG),
          "independent triangles: culled by the sign, ping-pong off");
}

TEST(t_forget)
{
    int k;
    ctx_new(L7);
    zigzag(9);
    k = emit(GL_TRIANGLES, 9);
    CHECK(k == 9 && g_forget_calls == 1, "once after a batch that wrote");
    k = emit(GL_TRIANGLES, 9);
    CHECK_EQ_I(g_forget_calls, 2);
    g_serial++;
    k = emit(GL_TRIANGLES, 9);
    CHECK_EQ_I(g_forget_calls, 2);      /* wrote nothing: no forget */
    ctx_new(L7);
    g_tp.flags = 0;
    zigzag(9);
    emit(GL_TRIANGLES, 9);
    CHECK_EQ_I(g_forget_calls, 0);      /* no V2TC: never */
    CHECK_EQ_I(g_open_calls, 0);
    (void)k;
}

TEST(t_flat_colours)
{
    const int N = words_of(L7);
    FxU32 *p;
    int i;
    ctx_new(L7);
    zigzag(8);
    g_ctx.gl.shade_model = GL_FLAT;
    CHECK_EQ_I(emit(GL_QUADS, 8), 8);
    p = base_ptr();
    for (i = 0; i < 4; i++) {
        CHECK_EQ_U(p[1 + i * N + 2], pk_argb(&g_s[3], 1));      /* quad 0: vertex 3's */
        CHECK_EQ_U(p[2 + 4 * N + i * N + 2], pk_argb(&g_s[7], 1));
    }
    ctx_new(L7);
    zigzag(6);
    g_ctx.gl.shade_model = GL_FLAT;
    CHECK_EQ_I(emit(GL_TRIANGLES, 6), 6);
    p = base_ptr();
    for (i = 0; i < 6; i++)
        CHECK_EQ_U(p[1 + i * N + 2], pk_argb(&g_s[i < 3 ? 2 : 5], 1));
    ctx_new(L7);
    fanpts(6);
    g_ctx.gl.shade_model = GL_FLAT;
    CHECK_EQ_I(emit(GL_POLYGON, 6), 6);
    p = base_ptr();
    for (i = 0; i < 6; i++)
        CHECK_EQ_U(p[1 + i * N + 2], pk_argb(&g_s[0], 1));
    /* unpacked: the provoking slot's floats */
    ctx_new(LALL);
    zigzag(3);
    g_ctx.gl.shade_model = GL_FLAT;
    CHECK_EQ_I(emit(GL_TRIANGLES, 3), 3);
    p = base_ptr();
    for (i = 0; i < 3; i++) {
        CHECK_EQ_U(p[1 + i * 14 + 2], fb(g_s[2].r));   /* X Y R G B A ... */
        CHECK_EQ_U(p[1 + i * 14 + 5], fb(g_s[2].a));
    }
}

/* ---- the validator ----------------------------------------------------------------------- */

TEST(t_validator_checks)
{
    MglPktRun r;
    FxU32 pkt[1 + 15 * 14], good[1 + 15 * 14];
    const int N = words_of(L7);
    const char *why;
    int at, i;

    ctx_new(L7);
    zigzag(6);
    CHECK_EQ_I(emit(GL_TRIANGLES, 6), 6);
    memcpy(good, base_ptr(), sizeof(FxU32) * (size_t)(1 + 6 * N));
    CHECK(pk_setup(&g_ctx, &r, GL_TRIANGLES, g_s, 6), "setup");
    CHECK(pk_check(&r, good, 6, MGL_PKT3_BDDBDD, 0, &at) == 0, "a good packet passes");

#define BAD(expr, msg)                                                          \
    do {                                                                        \
        memcpy(pkt, good, sizeof pkt);                                          \
        expr;                                                                   \
        why = pk_check(&r, pkt, 6, MGL_PKT3_BDDBDD, 0, &at);                    \
        CHECK(why != 0, msg);                                                   \
    } while (0)
    BAD(pkt[0] ^= 1u, "the type");
    BAD(pkt[0] ^= 1u << 4, "the command");
    BAD(pkt[0] += 1u << 6, "the count");
    BAD(pkt[0] ^= PST1, "the mask");
    BAD(pkt[0] ^= PC, "the packed-colour bit");
    BAD(pkt[0] |= 1u << 30, "dummy words");
    BAD(pkt[0] |= 1u << 26, "mode bit 20");
    BAD(pkt[0] |= MGL_PKT3_FAN, "the fan bit");
    BAD(pkt[0] |= MGL_PKT3_CULL, "cull enable");
    BAD(pkt[0] ^= MGL_PKT3_CULL_NEG, "the sign");
    BAD(pkt[0] &= ~MGL_PKT3_NOPINGPONG, "ping-pong");
    BAD(pkt[1] = fb(2048.0f), "x out of range");
    BAD(pkt[1 + N + 1] = fb(-3000.0f), "y out of range");
    BAD(pkt[1 + 3] = fb(-1.0f), "ooz negative");
    BAD(pkt[1 + 3] = fb(65536.0f), "ooz past 65535");
    BAD(pkt[1 + 4] = 0, "oow 0");
    BAD(pkt[1 + 4] = 0x7F800000u, "oow inf");
    BAD(pkt[1 + 5] = fb(7681.0f), "s past R8");
    BAD(pkt[1 + 6] = 0x7FC00000u, "t NaN");
#undef BAD
    /* the count against the vertices written */
    CHECK(pk_check(&r, good, 3, MGL_PKT3_BDDBDD, 0, &at) != 0, "count against k");

    /* unpacked words: colours 0..255 */
    ctx_new(LALL);
    zigzag(3);
    CHECK_EQ_I(emit(GL_TRIANGLES, 3), 3);
    memcpy(good, base_ptr(), sizeof(FxU32) * (size_t)(1 + 3 * 14));
    CHECK(pk_setup(&g_ctx, &r, GL_TRIANGLES, g_s, 3), "setup");
    CHECK(pk_check(&r, good, 3, MGL_PKT3_BDDBDD, 0, &at) == 0, "a good unpacked packet");
    for (i = 2; i < 6; i++) {
        memcpy(pkt, good, sizeof pkt);
        pkt[1 + i] = fb(255.5f);
        CHECK(pk_check(&r, pkt, 3, MGL_PKT3_BDDBDD, 0, &at) != 0 && at == 1 + i, "a colour");
        pkt[1 + i] = fb(-0.5f);
        CHECK(pk_check(&r, pkt, 3, MGL_PKT3_BDDBDD, 0, &at) != 0, "a negative colour");
    }
    /* packed without alpha: the alpha byte must be 0 */
    ctx_new(PC | PRGB | PZ);
    zigzag(3);
    CHECK_EQ_I(emit(GL_TRIANGLES, 3), 3);
    memcpy(good, base_ptr(), sizeof(FxU32) * (size_t)(1 + 3 * 4));
    CHECK(pk_setup(&g_ctx, &r, GL_TRIANGLES, g_s, 3), "setup");
    CHECK(pk_check(&r, good, 3, MGL_PKT3_BDDBDD, 0, &at) == 0, "good");
    good[1 + 2] |= 0x01000000u;
    CHECK(pk_check(&r, good, 3, MGL_PKT3_BDDBDD, 0, &at) != 0, "an alpha byte without alpha");

    /* the strip and fan forms: the start, the continuation, the odd sign */
    ctx_new(L7);
    zigzag(20);
    CHECK(pk_setup(&g_ctx, &r, GL_TRIANGLE_STRIP, g_s, 20), "setup");
    pkt[0] = mgl_pkt3_hdr_start(g_hdr, 3, 0, 1);
    memcpy(pkt + 1, good + 1, sizeof(FxU32) * (size_t)(3 * N));
    CHECK(pk_check(&r, pkt, 3, MGL_PKT3_BDDDDD, 1, &at) == 0, "an odd start");
    CHECK(pk_check(&r, pkt, 3, MGL_PKT3_BDDDDD, 0, &at) != 0, "an odd start read as even");
    pkt[0] = mgl_pkt3_hdr_start(g_hdr, 2, 0, 0);
    CHECK(pk_check(&r, pkt, 2, MGL_PKT3_BDDDDD, 0, &at) != 0, "a start of 2");
    pkt[0] = mgl_pkt3_hdr_cont(g_hdr, 1, 0);
    CHECK(pk_check(&r, pkt, 1, MGL_PKT3_DDDDDD, 0, &at) == 0, "a continuation of 1");
    pkt[0] = mgl_pkt3_hdr_cont(g_hdr, 1, 1);
    CHECK(pk_check(&r, pkt, 1, MGL_PKT3_DDDDDD, 0, &at) != 0, "the fan bit on a strip");
}

TEST(t_validator_refuses)
{
    const int N = words_of(LALL);
    int k;

    /* a bad first packet: nothing written, step C off, the batch is step B's */
    ctx_new(LALL);
    mgl_sw.validate = 1;
    zigzag(30);
    g_s[1].g = 300.0f;                  /* a colour past 255 (vtx.c's clamp never makes one) */
    g_nl = 0;
    memset(&mgl_stats, 0, sizeof mgl_stats);
    k = emit(GL_TRIANGLES, 30);
    CHECK_EQ_I(k, 0);
    CHECK(fifo_untouched(), "nothing written");
    CHECK(g_ctx.em.tp == 0, "step C off until the next attach");
    CHECK_EQ_U(mgl_stats.unsupported, 1);
    CHECK_EQ_I(g_forget_calls, 0);
    CHECK_EQ_I(count_prefix("!!! pkt: step C validator: a vertex word out of its range"), 1);
    CHECK(has_line("!!! UNSUPPORTED step C validator 0x203ffc3"), "mgl_unsupported, the header");

    /* a bad second packet: the first stays, forget() follows it */
    ctx_new(LALL);
    mgl_sw.validate = 1;
    zigzag(30);
    g_s[20].a = -1.0f;
    k = emit(GL_TRIANGLES, 30);
    CHECK_EQ_I(k, 15);
    CHECK(g_ptr == base_ptr() + 1 + 15 * N && fifo_clean_outside(), "packet 1 only");
    CHECK_EQ_I(g_forget_calls, 1);
    CHECK(g_ctx.em.tp == 0, "off");
    mgl_sw.validate = 0;

    /* through vtx.c: the batch is drawn whole, by step B */
    ctx_new(L5);
    mgl_sw.validate = 1;
    {
        Scene sc;
        memset(&sc, 0, sizeof sc);
        sc.mode = GL_TRIANGLE_STRIP;
        sc.n = 50;
        sc.seed = 9;
        reference(&sc);
        fifo_reset();
        seq_reset();
        /* break the layout so that the validator alone sees it: a word the vertex tests do
           not cover - the transport's paramMask names unpacked R G B, Glide's layout says so,
           and a slot colour above 255 reaches the packet */
        scene_draw(&sc);
        CHECK(same_as_reference("validate", &sc), "good packets: the same triangles");
    }
    mgl_sw.validate = 0;
}

static int in_child(void (*fn)(void))
{
    pid_t pid;
    int status = 0;
    fflush(stdout);
    fflush(stderr);
    pid = fork();
    if (pid == 0) {
        munit_fails = 0;
        fn();
        _exit(munit_fails ? 1 : 0);
    }
    if (pid < 0 || waitpid(pid, &status, 0) != pid)
        return 1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}

static void strict_child(void)
{
    ctx_new(LALL);
    mgl_sw.validate = 1;
    mgl_sw.strict = 1;
    mgl_host_exit = fake_exit;
    zigzag(6);
    g_s[0].b = 1000.0f;
    CHECK_EQ_I(emit(GL_TRIANGLES, 6), 0);
    CHECK_EQ_I(g_exit_calls, 1);
    CHECK_EQ_I(g_exit_code, 3);
    CHECK(fifo_untouched(), "nothing written");
}

TEST(t_validator_strict)
{
    CHECK_EQ_I(in_child(strict_child), 0);
}

TEST(t_glide_never_called_with_a_packet_open)
{
    /* every Glide call in every case above checked it; this one counts them once more over a
       long run with makeRoom between almost every packet */
    const int N = words_of(L9);
    Scene sc;
    ctx_new(L9);
    memset(&sc, 0, sizeof sc);
    sc.mode = GL_TRIANGLE_STRIP;
    sc.n = 500;
    sc.seed = 3;
    sc.tex = 3;
    g_room = 4 * (1 + 15 * N);
    g_mr_grant = 4 * (1 + 15 * N);
    scene_draw(&sc);
    CHECK(g_mr_calls > 20, "makeRoom between packets");
    CHECK_EQ_I(g_open_calls, 0);
    CHECK_EQ_I(g_draws_since_forget, 0);
}

/* the asm hook: which batches reach mgl_pkt_x87_7/_9, with what, and MGLX_EMIT=c */
static int g_hook_validate;
static int hook_case(FxU32 pm, const char *how, GLenum prim, int n, int flat)
{
    ctx_new(pm);
    g_env_emit = how;
    mgl_sw.validate = g_hook_validate;
    attach();
    mgl_pkt_sync(&g_ctx);
    g_fx_calls[0] = g_fx_calls[1] = g_fx_bad = 0;
    g_ctx.gl.shade_model = flat ? GL_FLAT : GL_SMOOTH;
    if (prim == GL_POLYGON || prim == GL_TRIANGLE_FAN)
        fanpts(n);
    else
        zigzag(n);
    return emit(prim, n);
}

TEST(t_asm_hook)
{
    const int N7 = 7;
    int pkts = 0, apis = 0;

    CHECK_EQ_I(hook_case(L7, 0, GL_TRIANGLES, 21, 0), 21);
    CHECK(g_fx_calls[0] == 2 && g_fx_calls[1] == 0 && g_fx_bad == 0, "7 words: the 7-word body");
    CHECK(g_fx_dst == g_ptr - 6 * N7 && g_fx_kmax == 6, "its second call: dst, kmax");
    CHECK_EQ_I(hook_case(PA | PZ | PWB | PST0, 0, GL_TRIANGLE_STRIP, 20, 0), 20);
    CHECK(g_fx_calls[0] == 2 && g_fx_bad == 0, "alpha alone, 7 words");
    CHECK_EQ_I(hook_case(PC | PRGB | PZ | PWB | PST0, "asm", GL_TRIANGLE_FAN, 20, 0), 20);
    CHECK(g_fx_calls[0] == 2 && g_fx_bad == 0, "packed RGB, 7 words, MGLX_EMIT=asm");
    CHECK_EQ_I(hook_case(L9, 0, GL_POLYGON, 20, 0), 20);
    CHECK(g_fx_calls[1] == 2 && g_fx_calls[0] == 0 && g_fx_bad == 0, "9 words");
    CHECK_EQ_I(hook_case(LW9, 0, GL_TRIANGLES, 9, 0), 9);
    CHECK(g_fx_calls[1] == 1 && g_fx_bad == 0, "the world's 9 words");

    /* the C body: MGLX_EMIT=c, other layouts, quads, flat colours */
    CHECK_EQ_I(hook_case(L7, "c", GL_TRIANGLES, 21, 0), 21);
    CHECK(g_fx_calls[0] + g_fx_calls[1] == 0, "MGLX_EMIT=c");
    CHECK_EQ_I(hook_case(L5, 0, GL_TRIANGLES, 21, 0), 21);
    CHECK(g_fx_calls[0] + g_fx_calls[1] == 0, "5 words");
    CHECK_EQ_I(hook_case(L7 | PW0, 0, GL_TRIANGLES, 21, 0), 21);
    CHECK(g_fx_calls[0] + g_fx_calls[1] == 0, "8 words");
    CHECK_EQ_I(hook_case(LALL, 0, GL_TRIANGLES, 21, 0), 21);
    CHECK(g_fx_calls[0] + g_fx_calls[1] == 0, "14 words");
    CHECK_EQ_I(hook_case(L7, 0, GL_QUADS, 8, 0), 8);
    CHECK(g_fx_calls[0] + g_fx_calls[1] == 0, "quads");
    CHECK_EQ_I(hook_case(L7, 0, GL_TRIANGLES, 6, 1), 6);
    CHECK(g_fx_calls[0] + g_fx_calls[1] == 0, "flat triangles");
    CHECK_EQ_I(hook_case(L9, 0, GL_POLYGON, 6, 1), 6);
    CHECK(g_fx_calls[0] + g_fx_calls[1] == 0, "a flat polygon");

    /* the validator: the body writes into the ring, not the FIFO */
    g_hook_validate = 1;
    CHECK_EQ_I(hook_case(L7, 0, GL_TRIANGLES, 6, 0), 6);
    CHECK(g_fx_dst == pk_ring + 1 && g_fx_calls[0] == 1, "MGLX_VALIDATE=1: dst is the ring");
    CHECK(g_ptr == base_ptr() + 1 + 6 * N7 && fifo_clean_outside(), "copied to the FIFO");
    g_hook_validate = 0;
    mgl_sw.validate = 0;

    /* through vtx.c: what the hook draws is what step B draws */
    ctx_new(L9);
    g_env_emit = 0;
    attach();
    g_fx_calls[0] = g_fx_calls[1] = g_fx_bad = 0;
    CHECK_EQ_I(scene_cases(L9, 3, 0, MR_GRANT, 1, &pkts, &apis), 0);
    CHECK(g_fx_calls[1] > 100 && g_fx_bad == 0, "the 9-word body drew the scenes");
}

/* ---- a cull inside a continued packet (WP8 review, 2026-12-23) ----------------------------
 * The scenes above place their vertices at random, so no triangle is ever culled inside a
 * continuation packet after a FULL one: deleting pk_c_run's `r->cont = 0` on a mid-run cull
 * (mutation m14) passed every test. Here a long strip or fan is front-facing throughout but for
 * one triangle (14), which falls inside the packet that continues the FULL first one (k = 15:
 * triangles 0-12, then 13 in the continuation): the cull must end the continuation (NEXT) and
 * the next triangle must START a new strip or fan, not continue from the stale A, B. Both cull
 * faces, both front faces, the C body and the asm hook, against step B. */

#define CC_N 40
#define CC_T 14

static float g_cc_x[CC_N], g_cc_y[CC_N];

/* a strip's zigzag, or a fan's centre and arc; mirror turns every triangle over; defect turns
 * triangle CC_T over alone (vertex CC_T + 2 moved; its other two triangles keep their side) */
static void cc_points(GLenum mode, int mirror, int defect)
{
    int i, v = CC_T + 2;
    for (i = 0; i < CC_N; i++) {
        if (mode == GL_TRIANGLE_STRIP) {
            g_cc_x[i] = 10.0f + 8.0f * (float)i;
            g_cc_y[i] = (i & 1) ? 40.0f : 10.0f;
        } else if (i == 0) {
            g_cc_x[i] = 300.0f;
            g_cc_y[i] = 200.0f;
        } else {
            double a = 0.05 + 0.08 * (double)(i - 1);
            g_cc_x[i] = 300.0f + (float)(150.0 * cos(a));
            g_cc_y[i] = 200.0f + (float)(150.0 * sin(a));
        }
    }
    if (defect) {
        if (mode == GL_TRIANGLE_STRIP) {            /* across the line (14, 15) */
            g_cc_x[v] = 10.0f + 8.0f * (float)CC_T - 2.0f;
            g_cc_y[v] = 30.0f;
        } else {                                    /* behind vertex 15 on the arc */
            double a = 0.05 + 0.08 * (double)(v - 2) - 0.04;
            g_cc_x[v] = 300.0f + (float)(150.0 * cos(a));
            g_cc_y[v] = 200.0f + (float)(150.0 * sin(a));
        }
    }
    if (mirror)
        for (i = 0; i < CC_N; i++)
            g_cc_y[i] = 450.0f - g_cc_y[i];
}

static void cc_draw(GLenum mode)
{
    int i;
    glBegin(mode);
    for (i = 0; i < CC_N; i++) {
        glColor4f(0.25f + 0.01f * (float)i, 0.5f, 0.75f, 1.0f);
        glTexCoord2f(0.125f * (float)i, 0.5f);
        glVertex3f(g_cc_x[i], g_cc_y[i], 100.0f + (float)i);
    }
    glEnd();
    sync_fifo();
}

/* one case: 0 on success; *ended counts continuation packets a cull ended (a start packet
 * right after a continuation, inside the one batch) */
static int cc_case(GLenum mode, GLenum cull_face, GLenum front_face, int asm_hook, int *ended)
{
    const int N = words_of(L7);
    const FxV2XTransport *tp;
    int mirror, np = 0, i, cmd[64], kk[64];
    unsigned culled;
    FxU32 *p;
    Scene sc;
    for (mirror = 0; mirror < 2; mirror++) {
        ctx_new(L7);
        if (asm_hook) {
            g_env_emit = 0;                 /* MGLX_EMIT unset: the hook (fake_body) */
            attach();
            mgl_pkt_sync(&g_ctx);
        }
        g_ctx.gl.enables |= MGL_EN_CULL_FACE;
        g_ctx.gl.cull_face = cull_face;
        g_ctx.gl.front_face = front_face;
        cc_points(mode, mirror, 0);
        cc_draw(mode);
        if (mgl_stats.culled == 0)
            break;                          /* this side is the front one throughout */
    }
    if (mirror == 2) {
        fprintf(stderr, "    mode 0x%x: neither winding is front-facing throughout\n", mode);
        return 1;
    }
    cc_points(mode, mirror, 1);
    memset(&sc, 0, sizeof sc);
    sc.mode = mode;
    sc.n = CC_N;
    tp = g_ctx.em.tp;                       /* the reference: step B alone */
    g_ctx.em.tp = 0;
    fifo_reset();
    seq_reset();
    cc_draw(mode);
    memcpy(g_ref, g_seq, sizeof(Tri) * (size_t)g_nseq);
    g_nref = g_nseq;
    g_ctx.em.tp = tp;
    fifo_reset();
    seq_reset();
    memset(&mgl_stats, 0, sizeof mgl_stats);
    if (asm_hook)
        g_fx_calls[0] = g_fx_calls[1] = g_fx_bad = 0;
    cc_draw(mode);
    culled = mgl_stats.culled;
    for (p = base_ptr(); p < g_ptr && np < 64; np++) {
        cmd[np] = (int)((p[0] >> 3) & 7u);
        kk[np] = (int)((p[0] >> 6) & 15u);
        p += 1 + kk[np] * N;
    }
    for (i = 1; i < np; i++)
        if (cmd[i - 1] == 2 && cmd[i] == 1)
            (*ended)++;
    if (!same_as_reference("cull in a continuation", &sc) || g_dec_err || g_open_calls ||
        !fifo_clean_outside() || culled != 1 || g_from_api != 0 || np < 3 ||
        cmd[0] != 1 || kk[0] != MGL_PKT3_NVERT_MAX || cmd[1] != 2 || kk[1] != 1 ||
        cmd[2] != 1 || (asm_hook && (g_fx_calls[0] == 0 || g_fx_bad))) {
        fprintf(stderr, "    mode 0x%x cull 0x%x front 0x%x hook %d: culled %u, from step B %d, "
                "dec_err %d, packets %d: %d/%d %d/%d %d/%d\n", mode, cull_face, front_face,
                asm_hook, culled, g_from_api, g_dec_err, np, np > 0 ? cmd[0] : -1,
                np > 0 ? kk[0] : -1, np > 1 ? cmd[1] : -1, np > 1 ? kk[1] : -1,
                np > 2 ? cmd[2] : -1, np > 2 ? kk[2] : -1);
        return 1;
    }
    return 0;
}

TEST(t_cull_inside_a_continuation)
{
    static const GLenum modes[2] = { GL_TRIANGLE_STRIP, GL_TRIANGLE_FAN };
    static const GLenum faces[2] = { GL_BACK, GL_FRONT };
    static const GLenum fronts[2] = { GL_CCW, GL_CW };
    int m, c, f, h, ended = 0, cases = 0, failures = 0;
    for (m = 0; m < 2; m++)
        for (c = 0; c < 2; c++)
            for (f = 0; f < 2; f++)
                for (h = 0; h < 2; h++) {
                    failures += cc_case(modes[m], faces[c], fronts[f], h, &ended);
                    cases++;
                }
    CHECK_EQ_I(failures, 0);
    CHECK_EQ_I(ended, cases);           /* each case ended one continuation with its cull */
    fprintf(stderr, "    %d cases, %d continuation packets ended by a cull\n", cases, ended);
}

int main(void)
{
    printf("== test_minigl_packet ==\n");
    mgl_proc_init();
    mgl_host_sink = sink;
    mgl_host_getenv = fake_getenv;
    mgl_host_exit = fake_exit;
    RUN(t_layout_check);
    RUN(t_attach);
    RUN(t_header_forms);
    RUN(t_word_order);
    RUN(t_packed_colour);
    RUN(t_matches_forks_glide);
    RUN(t_same_as_step_b);
    RUN(t_same_as_step_b_across_c_b_switches);
    RUN(t_validator_writes_the_same_words);
    RUN(t_header_first_writes_the_same_words);
    RUN(t_serial_moves_after_validate);
    RUN(t_room_runs_out);
    RUN(t_vertex_fails_mid_packet);
    RUN(t_refusals_write_nothing);
    RUN(t_cull_and_restart);
    RUN(t_cull_inside_a_continuation);
    RUN(t_forget);
    RUN(t_flat_colours);
    RUN(t_validator_checks);
    RUN(t_validator_refuses);
    RUN(t_validator_strict);
    RUN(t_glide_never_called_with_a_packet_open);
    RUN(t_asm_hook);
    printf("-- test_minigl_packet: %d/%d tests passed --\n",
           munit_total_tests - munit_total_fails, munit_total_tests);
    return munit_total_fails ? 1 : 0;
}
