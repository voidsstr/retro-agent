/* SPDX-License-Identifier: MIT */
/*
 * pktrec.c - record the batches mgl_emit_pkt is given, for pkttime (pkttime.h has the
 * format). Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../../README.md.
 *
 * Linked only into a RECORDER build of mglx (build.sh: mglx_rec.dll), never into mglx.dll:
 * emit_pkt.c's object is copied with mgl_emit_pkt renamed mgl_emit_pkt_real, and this file's
 * mgl_emit_pkt records each call in the frames asked for and passes it on. Nothing else in
 * the DLL changes, so the game draws exactly what mglx.dll draws.
 *
 *   MGLX_PKTREC=<path>               the recording (none: the recorder does nothing)
 *   MGLX_PKTREC_FRAMES=300-303,400   the frames, as g2rec counts them (frame N ends with the
 *                                    N-th wglSwapBuffers): at most 16 ranges, ascending
 *
 * The recording ends with an 'E' record when the first call past the last frame arrives;
 * a game that quits before that leaves a file pkttime refuses.
 */
#define MGL_WIN32_GLUE
#include "mgl.h"
#include "pkttime.h"

int mgl_emit_pkt_real(MglCtx *c, int prim, const MglSlot *s, int n);

#define REC_BUF 65536u
static unsigned char rec_buf[REC_BUF];
static FxU32  rec_used;
static HANDLE rec_h = INVALID_HANDLE_VALUE;
static int    rec_state;                    /* 0 not started, 1 recording, 2 done or off */
static FxU32  rec_lo[16], rec_hi[16];
static int    rec_ranges;
static MglXf  rec_xf;
static FxU32  rec_xfser;
static int    rec_have_xf;
static PktRecEnd rec_end;
static int    rec_failed;

static void rec_flush(void)
{
    DWORD w = 0;
    if (!rec_used)
        return;
    if (!WriteFile(rec_h, rec_buf, rec_used, &w, 0) || w != rec_used)
        rec_failed = 1;
    rec_used = 0;
}

static void rec_put(const void *p, FxU32 n)
{
    if (rec_used + n > REC_BUF)
        rec_flush();
    memcpy(rec_buf + rec_used, p, n);
    rec_used += n;
}

static void rec_tag(FxU32 tag)
{
    rec_put(&tag, 4);
}

static int rec_parse(const char *s)
{
    int n = 0;
    while (*s && n < 16) {
        FxU32 a = 0, b;
        if (*s < '0' || *s > '9')
            return 0;
        while (*s >= '0' && *s <= '9')
            a = a * 10 + (FxU32)(*s++ - '0');
        b = a;
        if (*s == '-') {
            s++;
            b = 0;
            if (*s < '0' || *s > '9')
                return 0;
            while (*s >= '0' && *s <= '9')
                b = b * 10 + (FxU32)(*s++ - '0');
        }
        if (b < a || (n && a <= rec_hi[n - 1]))
            return 0;
        rec_lo[n] = a;
        rec_hi[n] = b;
        n++;
        if (*s == ',')
            s++;
        else if (*s)
            return 0;
    }
    return *s ? 0 : n;
}

static void rec_start(void)
{
    char path[260], frames[200];
    PktRecHead h;
    DWORD n;
    int i;

    rec_state = 2;
    n = GetEnvironmentVariableA("MGLX_PKTREC", path, sizeof path);
    if (!n || n >= sizeof path)
        return;
    n = GetEnvironmentVariableA("MGLX_PKTREC_FRAMES", frames, sizeof frames);
    if (!n || n >= sizeof frames || !(rec_ranges = rec_parse(frames))) {
        mgl_log("!!! pktrec: MGLX_PKTREC_FRAMES must be N or N-M ranges, ascending - nothing "
                "recorded");
        return;
    }
    rec_h = CreateFileA(path, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (rec_h == INVALID_HANDLE_VALUE) {
        mgl_log("!!! pktrec: cannot create %s (error %u) - nothing recorded", path,
                (unsigned)GetLastError());
        return;
    }
    memset(&h, 0, sizeof h);
    h.magic[0] = PKTREC_MAGIC0;
    h.magic[1] = PKTREC_MAGIC1;
    h.version = 1;
    h.head_bytes = sizeof(PktRecHead);
    h.slot_bytes = sizeof(MglSlot);
    h.xf_bytes = sizeof(MglXf);
    h.batch_bytes = sizeof(PktRecBatch);
    h.frame_lo = rec_lo[0];
    h.frame_hi = rec_hi[rec_ranges - 1];
    for (i = 0; MGLX_GIT[i] && i < (int)sizeof h.mglx - 1; i++)
        h.mglx[i] = MGLX_GIT[i];
    rec_put(&h, sizeof h);
    rec_state = 1;
    mgl_log("pktrec: recording frames %s to %s", frames, path);
}

static void rec_finish(const char *why)
{
    rec_tag(PKTREC_TAG_E);
    rec_put(&rec_end, sizeof rec_end);
    rec_flush();
    CloseHandle(rec_h);
    rec_h = INVALID_HANDLE_VALUE;
    rec_state = 2;
    mgl_log("%spktrec: %u batches, %u transforms, %u not recorded (%s)",
            rec_failed ? "!!! " : "", (unsigned)rec_end.batches, (unsigned)rec_end.xfs,
            (unsigned)rec_end.skipped, rec_failed ? "a write FAILED" : why);
}

static int rec_wanted(FxU32 frame)
{
    int i;
    for (i = 0; i < rec_ranges; i++)
        if (frame >= rec_lo[i] && frame <= rec_hi[i])
            return 1;
    return 0;
}

int mgl_emit_pkt(MglCtx *c, int prim, const MglSlot *s, int n)
{
    const FxV2XTransport *tp = c->em.tp;
    PktRecBatch b;
    FxU32 frame, pkts0, verts0, ref0, cul0;
    int ret;

    if (rec_state == 0)
        rec_start();
    if (rec_state != 1)
        return mgl_emit_pkt_real(c, prim, s, n);
    frame = mgl_stats.frames + 1;
    if (frame > rec_hi[rec_ranges - 1]) {
        rec_finish("the last frame is past");
        return mgl_emit_pkt_real(c, prim, s, n);
    }
    if (!rec_wanted(frame))
        return mgl_emit_pkt_real(c, prim, s, n);
    if (n < 0 || n > MGL_VTX_SLOTS || !tp) {
        rec_end.skipped++;
        return mgl_emit_pkt_real(c, prim, s, n);
    }
    if (!rec_have_xf || rec_xfser != c->xf_serial || memcmp(&rec_xf, &c->xf, sizeof(MglXf))) {
        PktRecXf x;
        x.xf_serial = c->xf_serial;
        rec_tag(PKTREC_TAG_X);
        rec_put(&x, sizeof x);
        rec_put(&c->xf, sizeof(MglXf));
        memcpy(&rec_xf, &c->xf, sizeof(MglXf));
        rec_xfser = c->xf_serial;
        rec_have_xf = 1;
        rec_end.xfs++;
    }
    memset(&b, 0, sizeof b);
    b.frame = frame;
    b.prim = (FxU32)prim;
    b.n = (FxU32)n;
    b.shade_model = c->gl.shade_model;
    b.enables = c->gl.enables;
    b.cull_face = c->gl.cull_face;
    b.front_face = c->gl.front_face;
    b.em_cull = (FxU32)c->em.cull;
    b.origin = (FxU32)c->wg.origin;
    b.odd = (FxU32)c->vx.odd;
    b.pmask = *tp->paramMask;
    b.hdr = *tp->cullStripHdr;
    b.vbytes = *tp->vertexBytes;
    b.xf_serial = c->xf_serial;
    pkts0 = mgl_stats.pkts;
    verts0 = mgl_stats.pkt_verts;
    ref0 = mgl_stats.pkt_refused;
    cul0 = mgl_stats.culled;
    ret = mgl_emit_pkt_real(c, prim, s, n);
    b.ret = ret;
    b.pkts = mgl_stats.pkts - pkts0;
    b.verts = mgl_stats.pkt_verts - verts0;
    b.refused = mgl_stats.pkt_refused - ref0;
    b.culled = mgl_stats.culled - cul0;
    rec_tag(PKTREC_TAG_B);
    rec_put(&b, sizeof b);
    rec_put(s, (FxU32)n * sizeof(MglSlot));
    rec_end.batches++;
    return ret;
}
