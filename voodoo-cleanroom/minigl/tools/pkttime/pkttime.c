/* SPDX-License-Identifier: MIT */
/*
 * pkttime.c - time step C's emitter bodies on the CPU alone (plan section 3.3, WP8/WP12).
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../../README.md.
 *
 *   pkttime time  <recording> [report] [reps]
 *   pkttime check <recording> [report]
 *   pkttime trace <recording> <trace> [every]          (a debugger: for the P5 model on a host)
 *
 * The batches Quake II demo1 sent to mgl_emit_pkt, as pktrec.c recorded them (pkttime.h), go
 * through mglx's OWN step C code - emit_pkt.c, emit_x87.S, xform.c and mem.c, the very objects
 * the DLL is linked from (build.sh links them from one `make dll`) - into a FIFO in MEMORY.
 * The transport is a fake this program makes (fk_*: GetModuleHandleA and GetProcAddress are
 * this program's own, so mgl_pkt_attach finds it); no Glide is loaded, no chip and no driver
 * is touched, nothing but this process's memory is written. A run is a plain CPU program: a
 * few seconds on a 166 MHz Pentium.
 *
 * Four passes over every batch, each with the layout and the emitter mgl_pkt_attach and
 * mgl_pkt_sync choose from the fake transport, exactly as in the game:
 *   UA  the recorded layout (unpacked colour: what the fork sends), MGLX_EMIT unset (the asm
 *       bodies where they apply)
 *   UC  the recorded layout, MGLX_EMIT=c
 *   PA  its packed twin (paramMask bit 28 with RGB: what GLIDE_PACKED_RGB=1 sends for the same
 *       state), MGLX_EMIT unset
 *   PC  the packed twin, MGLX_EMIT=c
 * Each call is timed with RDTSC, reps times (the minimum is kept: the batch's input stays in
 * the cache, as it is when glEnd flushes it in the game), less RDTSC's own cost. The FIFO is a
 * 64 KB buffer read into the cache first, so the figures are the bodies' CPU work with a free
 * bus; the CMDFIFO's own cost (WP13: 7.56 clocks a word back to back, 1.64 spread) is not in
 * these figures, and tools/pktcost.py does not add it either.
 *
 * Checks, which a run reports and counts as FAILED: pass UA returns what the game's call
 * returned and counts the same packets, vertices, refusals and culls (the recording holds
 * them); every pass sends the same vertices in the same packets; and UA and UC, PA and PC
 * write the same FIFO words, batch for batch (the asm bodies against the C body on demo1's
 * own batches). `check` runs them once without timing.
 *
 * `trace` runs this program again as its own debuggee (the Win32 debug API) and single-steps
 * one batch in `every` (50) of each pass: the trace file is the address of every instruction
 * those calls ran (pktcost.py p5 reads it with this exe's disassembly). It is for a host
 * (Wine): stepping costs a debug event an instruction.
 *
 * The report: one "key=value ..." line each - the head, the run (the nonce the caller passed
 * as the last argument, and the recording's size and MD5, computed here from the bytes it
 * read: run243.py checks both, so a report left over from an earlier run, or a recording
 * that did not arrive whole, is never taken for this one), the passes, their layouts, the
 * checks - then "END". tools/pktcost.py pkttime reads it; the format is pinned by
 * tests/python/test_minigl_pkttime.py.
 *
 * Win32 only from KERNEL32 and USER32 names that Windows 95 has; no C runtime (-nostdlib, as
 * the DLL); built for the P54C with the DLL's flags (build.sh). The objects of mglx's own are
 * unchanged: emit_pkt.c reads MGLX_EMIT with GetEnvironmentVariableA, which is the real one.
 */
#define MGL_WIN32_GLUE
#include "mgl.h"
#include "pkttime.h"
#include "pktmd5.h"

/* ---- what the DLL's log.c would give the four objects ------------------------------------ */

MglSwitches mgl_sw;
MglStats    mgl_stats;

#define REPORT_MAX (256 * 1024)
static char   rp_buf[REPORT_MAX];
static FxU32  rp_len;
static HANDLE rp_out = INVALID_HANDLE_VALUE;
static FxU32  pt_logged, pt_bangs;          /* mglx log lines, and those starting "!!!" */

static void rp_write(const char *s, FxU32 n)
{
    DWORD w;
    if (rp_out != INVALID_HANDLE_VALUE && rp_out)
        WriteFile(rp_out, s, n, &w, 0);
    if (rp_len + n < REPORT_MAX) {
        memcpy(rp_buf + rp_len, s, n);
        rp_len += n;
    }
}

static FxU32 pt_strlen(const char *s)
{
    FxU32 n = 0;
    while (s[n])
        n++;
    return n;
}

/* one report line (wsprintfA's format; at most 1023 characters) */
static void rp(const char *fmt, ...)
{
    char line[1100];
    va_list ap;
    int n;
    va_start(ap, fmt);
    n = wvsprintfA(line, fmt, ap);
    va_end(ap);
    if (n < 0)
        n = 0;
    line[n++] = '\r';
    line[n++] = '\n';
    rp_write(line, (FxU32)n);
}

void mgl_log(const char *fmt, ...)
{
    char line[1024];
    va_list ap;
    va_start(ap, fmt);
    wvsprintfA(line, fmt, ap);
    va_end(ap);
    pt_logged++;
    if (line[0] == '!' && line[1] == '!' && line[2] == '!')
        pt_bangs++;
    rp("log %s", line);
}

void mgl_unsupported(const char *what, FxU32 value)
{
    pt_bangs++;
    rp("log !!! UNSUPPORTED %s 0x%x", what, (unsigned)value);
}

/* ---- the fake transport and the two imports mgl_pkt_attach finds it with ------------------ */

#define FK_BYTES (64u * 1024u)
static FxU32  fk_fifo[FK_BYTES / 4 + 16];
static FxU32 *fk_ptr;
static FxI32  fk_room;
static FxU32  fk_hdr, fk_pm, fk_serial;
static FxI32  fk_vb;
static FxU32  fk_rooms;

static void MGL_GRAPI fk_make_room(FxI32 bytes)
{
    (void)bytes;
    fk_rooms++;
    fk_ptr = fk_fifo;
    fk_room = (FxI32)FK_BYTES;
}

static void MGL_GRAPI fk_forget(void)
{
}

static FxV2XTransport fk_tp = {
    FXV2X_ABI, sizeof(FxV2XTransport), &fk_ptr, &fk_room, &fk_hdr, &fk_pm, &fk_vb, &fk_serial,
    0, fk_make_room, fk_forget
};

static const FxV2XTransport *MGL_GRAPI fk_get(FxU32 abi)
{
    return abi == FXV2X_ABI ? &fk_tp : 0;
}

static int fk_module;

static HMODULE WINAPI fk_GetModuleHandleA(LPCSTR name)
{
    return mgl_stricmp(name, "glide2x.dll") ? 0 : (HMODULE)&fk_module;
}

static FARPROC WINAPI fk_GetProcAddress(HMODULE m, LPCSTR name)
{
    if (m != (HMODULE)&fk_module || ((FxU32)name >> 16) == 0)
        return 0;
    return mgl_stricmp(name, MGL_TRANSPORT_EXPORT) ? 0 : (FARPROC)(void (*)(void))fk_get;
}

/* emit_pkt.c calls these two through its import table: these pointers are that table's
 * entries here (no other code in this program calls either function) */
void *pt_imp_gmh __asm__("__imp__GetModuleHandleA@4") = (void *)fk_GetModuleHandleA;
void *pt_imp_gpa __asm__("__imp__GetProcAddress@8") = (void *)fk_GetProcAddress;

/* ---- the recording -------------------------------------------------------------------------- */

typedef struct PtBatch {
    const PktRecBatch *b;
    const MglSlot     *s;
    const MglXf       *xf;
    FxU32              xf_serial;
} PtBatch;

static unsigned char *pt_rec;
static FxU32          pt_rec_bytes;
static char           pt_nonce[17] = "-";   /* the caller's, letters and digits only */
static char           pt_rec_md5[33];
static const PktRecHead *pt_head;
static PtBatch       *pt_batch;
static FxU32          pt_nbatch, pt_nxf;
static const PktRecEnd *pt_end;
static char           pt_why[200];

static void *pt_alloc(FxU32 bytes)
{
    return HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, bytes);
}

static int pt_load(const char *path)
{
    HANDLE h = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, 0);
    DWORD got = 0, size;
    FxU32 at, cap = 0;
    const MglXf *xf = 0;
    FxU32 xfser = 0;

    if (h == INVALID_HANDLE_VALUE) {
        wsprintfA(pt_why, "cannot open %s (error %u)", path, (unsigned)GetLastError());
        return 0;
    }
    size = GetFileSize(h, 0);
    if (size == 0xFFFFFFFFu || size < sizeof(PktRecHead) || size > 96u * 1024u * 1024u) {
        CloseHandle(h);
        wsprintfA(pt_why, "%s: %u bytes", path, (unsigned)size);
        return 0;
    }
    pt_rec = (unsigned char *)pt_alloc(size + 16);
    if (!pt_rec || !ReadFile(h, pt_rec, size, &got, 0) || got != size) {
        CloseHandle(h);
        wsprintfA(pt_why, "%s: read %u of %u bytes", path, (unsigned)got, (unsigned)size);
        return 0;
    }
    CloseHandle(h);
    pt_rec_bytes = size;
    pt_head = (const PktRecHead *)pt_rec;
    if (pt_head->magic[0] != PKTREC_MAGIC0 || pt_head->magic[1] != PKTREC_MAGIC1 ||
        pt_head->version != 1 || pt_head->head_bytes != sizeof(PktRecHead) ||
        pt_head->slot_bytes != sizeof(MglSlot) || pt_head->xf_bytes != sizeof(MglXf) ||
        pt_head->batch_bytes != sizeof(PktRecBatch)) {
        wsprintfA(pt_why, "%s is not a pktrec 1 recording of this mglx's structures", path);
        return 0;
    }
    for (at = sizeof(PktRecHead); at + 4 <= size;) {
        FxU32 tag = *(const FxU32 *)(pt_rec + at);
        at += 4;
        if (tag == PKTREC_TAG_X) {
            if (at + sizeof(PktRecXf) + sizeof(MglXf) > size)
                break;
            xfser = ((const PktRecXf *)(pt_rec + at))->xf_serial;
            xf = (const MglXf *)(pt_rec + at + sizeof(PktRecXf));
            at += sizeof(PktRecXf) + sizeof(MglXf);
            pt_nxf++;
        } else if (tag == PKTREC_TAG_B) {
            const PktRecBatch *b = (const PktRecBatch *)(pt_rec + at);
            if (at + sizeof(PktRecBatch) > size || b->n > MGL_VTX_SLOTS ||
                at + sizeof(PktRecBatch) + b->n * sizeof(MglSlot) > size)
                break;
            if (!xf) {
                wsprintfA(pt_why, "a batch before any transform at byte %u", (unsigned)at);
                return 0;
            }
            if (pt_nbatch == cap) {
                PtBatch *nb;
                cap = cap ? cap * 2 : 4096;
                nb = (PtBatch *)pt_alloc(cap * sizeof(PtBatch));
                if (!nb) {
                    wsprintfA(pt_why, "out of memory at batch %u", (unsigned)pt_nbatch);
                    return 0;
                }
                if (pt_batch) {
                    memcpy(nb, pt_batch, pt_nbatch * sizeof(PtBatch));
                    HeapFree(GetProcessHeap(), 0, pt_batch);
                }
                pt_batch = nb;
            }
            pt_batch[pt_nbatch].b = b;
            pt_batch[pt_nbatch].s = (const MglSlot *)(pt_rec + at + sizeof(PktRecBatch));
            pt_batch[pt_nbatch].xf = xf;
            pt_batch[pt_nbatch].xf_serial = xfser;
            pt_nbatch++;
            at += sizeof(PktRecBatch) + b->n * sizeof(MglSlot);
        } else if (tag == PKTREC_TAG_E) {
            if (at + sizeof(PktRecEnd) > size)
                break;
            pt_end = (const PktRecEnd *)(pt_rec + at);
            break;
        } else {
            wsprintfA(pt_why, "an unknown record 0x%x at byte %u", (unsigned)tag, (unsigned)(at - 4));
            return 0;
        }
    }
    if (!pt_end) {
        wsprintfA(pt_why, "%s was cut short: no end record (%u batches read)", path,
                  (unsigned)pt_nbatch);
        return 0;
    }
    if (pt_end->batches != pt_nbatch || pt_end->xfs != pt_nxf) {
        wsprintfA(pt_why, "%s: the end record counts %u batches and %u transforms, the file "
                  "holds %u and %u", path, (unsigned)pt_end->batches, (unsigned)pt_end->xfs,
                  (unsigned)pt_nbatch, (unsigned)pt_nxf);
        return 0;
    }
    if (!pt_nbatch) {
        wsprintfA(pt_why, "%s holds no batch", path);
        return 0;
    }
    return 1;
}

/* trace: the INT3 markers (EAX) and the trace file's separators */
#define TR_START 0x7E57A000u
#define TR_END   0x7E57A0FFu
#define TR_MARK_START 0xFFFFFFFFu
#define TR_MARK_END   0xFFFFFFFEu

/* ---- passes, layouts and their totals --------------------------------------------------------- */

/* U/P: the colour unpacked (as recorded) or its packed twin; A: the default emitter (the x87
 * bodies where emit_pkt.c takes them), C: MGLX_EMIT=c (the C body for every layout). UX (plan F7,
 * 2026-12-23): unpacked under MGLX_EMIT=asmu - emit_x87u.S's bodies for the unpacked layouts too.
 * UX runs only in the modes that end in u (checku, timeu, traceu) of a pkttime built with
 * emit_x87u.S (build.sh: PT_X87U); the plain modes run and report the four passes they always
 * did. */
#ifndef PT_X87U
#define PT_X87U 0
#endif
#define PASSES 5
static const char *const pass_name[PASSES] = { "UA", "UC", "PA", "PC", "UX" };
static const char *const pass_emit[PASSES] = { 0, "c", 0, "c", "asmu" };
static const char pass_packed[PASSES] = { 0, 0, 1, 1, 0 };
static int pt_npass = 4;

/* the words a vertex sends for paramMask pm (spec 11.3.6: X Y, the colour, Z Wb W0 S0 T0 W1
 * S1 T1) */
static int pt_words(FxU32 pm)
{
    int n = 2;
    if ((pm & MGL_PKT3_PACKEDCOLOR) && (pm & MGL_PKT3_P_RGB))
        n += 1;
    else
        n += ((pm & MGL_PKT3_P_RGB) ? 3 : 0) + ((pm & MGL_PKT3_P_A) ? 1 : 0);
    n += (pm & MGL_PKT3_P_Z) ? 1 : 0;
    n += (pm & MGL_PKT3_P_WFBI) ? 1 : 0;
    n += (pm & MGL_PKT3_P_W0) ? 1 : 0;
    n += (pm & MGL_PKT3_P_ST0) ? 2 : 0;
    n += (pm & MGL_PKT3_P_W1) ? 1 : 0;
    n += (pm & MGL_PKT3_P_ST1) ? 2 : 0;
    return n;
}

/* the pass's layout of a batch: the recorded one, or its packed twin */
static void pt_layout(int pass, const PktRecBatch *b, FxU32 *pm, FxU32 *hdr, FxI32 *vb)
{
    *pm = b->pmask;
    *hdr = b->hdr;
    *vb = b->vbytes;
    if (pass_packed[pass] && (b->pmask & MGL_PKT3_P_RGB)) {
        *pm |= MGL_PKT3_PACKEDCOLOR;
        *hdr |= MGL_PKT3_PACKEDCOLOR;
        *vb = 4 * pt_words(*pm);
    }
}

#define MAXLAY 32
typedef struct PtTot {
    FxU32 pm;
    int   words;
    FxU32 calls, refused, verts, pkts, fifo_words, culled;
    unsigned long long clk_min, clk_first;
} PtTot;

static PtTot pt_tot[PASSES][MAXLAY];
static int   pt_ntot[PASSES];
static PtTot pt_all[PASSES];

static PtTot *pt_find(int pass, FxU32 pm)
{
    int i;
    for (i = 0; i < pt_ntot[pass]; i++)
        if (pt_tot[pass][i].pm == pm)
            return &pt_tot[pass][i];
    if (pt_ntot[pass] == MAXLAY)
        return 0;
    pt_tot[pass][i].pm = pm;
    pt_tot[pass][i].words = pt_words(pm);
    pt_ntot[pass]++;
    return &pt_tot[pass][i];
}

/* per batch: what each pass wrote (for the checks) */
typedef struct PtSeen {
    FxU32 sum[PASSES];
    FxU32 verts[PASSES], pkts[PASSES], words[PASSES];
    FxI32 ret[PASSES];
} PtSeen;
static PtSeen *pt_seen;

static FxU32 fails_ret, fails_count, fails_words, fails_pass, fails_room;
static int   first_fail_batch = -1;

static MglCtx pt_ctx;

static FxU32 pt_tsc(void)
{
    FxU32 lo, hi;
    __asm__ __volatile__("rdtsc" : "=a"(lo), "=d"(hi));
    (void)hi;
    return lo;
}

static FxU32 pt_sum(const FxU32 *p, const FxU32 *e)
{
    FxU32 h = 2166136261u;
    for (; p < e; p++)
        h = (h ^ *p) * 16777619u;
    return h;
}

static void pt_attach(int pass)
{
    SetEnvironmentVariableA("MGLX_EMIT", pass_emit[pass]);
    fk_pm = fk_hdr = 0;
    fk_vb = 0;
    fk_serial += 0x100;
    mgl_pkt_attach(&pt_ctx);
}

static FxU32 pt_overhead;

static void pt_calibrate(void)
{
    FxU32 best = 0xFFFFFFFFu, t0, t1;
    int i;
    for (i = 0; i < 64; i++) {
        t0 = pt_tsc();
        t1 = pt_tsc();
        if (t1 - t0 < best)
            best = t1 - t0;
    }
    pt_overhead = best;
}

/* the FIFO lines a call will write, read into the data cache first (the P54C allocates a
 * line on a read miss only), so its stores cost what they cost the CPU and not a memory bus */
static FxU32 pt_touch(FxU32 words)
{
    FxU32 i, x = 0;
    if (words > FK_BYTES / 4)
        words = FK_BYTES / 4;
    for (i = 0; i < words; i += 8)
        x += ((volatile FxU32 *)fk_fifo)[i];
    return x;
}

static int   pt_tracing;        /* the child of `trace`: an INT3 either side of each call */
static FxU32 pt_trace_id;
static const MglXf *pt_cur_xf;

/* one batch under the current pass: returns the minimum clocks over reps */
static FxU32 pt_one(int pass, FxU32 i, int reps, FxU32 *first)
{
    const PtBatch *B = &pt_batch[i];
    const PktRecBatch *b = B->b;
    FxU32 best = 0xFFFFFFFFu, t0, t1, d, pkts0, verts0, ref0, cul0, touch;
    int r;
    FxI32 ret = 0;
    PtTot *T = 0;
    FxU32 pm, hdr;
    FxI32 vb;

    pt_layout(pass, b, &pm, &hdr, &vb);
    if (pm != fk_pm || hdr != fk_hdr || vb != fk_vb) {
        fk_pm = pm;
        fk_hdr = hdr;
        fk_vb = vb;
        fk_serial++;
        mgl_pkt_sync(&pt_ctx);
    }
    if (B->xf != pt_cur_xf) {
        memcpy(&pt_ctx.xf, B->xf, sizeof(MglXf));
        pt_cur_xf = B->xf;
    }
    pt_ctx.xf_serial = B->xf_serial;
    pt_ctx.gl.shade_model = b->shade_model;
    pt_ctx.gl.enables = b->enables;
    pt_ctx.gl.cull_face = b->cull_face;
    pt_ctx.gl.front_face = b->front_face;
    pt_ctx.em.cull = (int)b->em_cull;
    pt_ctx.wg.origin = (FxI32)b->origin;
    touch = 1 + b->n * 15u;
    *first = 0;
    for (r = 0; r < reps; r++) {
        FxU32 rooms = fk_rooms, sum;
        pkts0 = mgl_stats.pkts;
        verts0 = mgl_stats.pkt_verts;
        ref0 = mgl_stats.pkt_refused;
        cul0 = mgl_stats.culled;
        pt_ctx.vx.odd = (int)b->odd;
        fk_ptr = fk_fifo;
        fk_room = (FxI32)FK_BYTES;
        pt_touch(touch);
        if (pt_tracing) {
            __asm__ __volatile__("int3" : : "a"(TR_START), "d"(pt_trace_id) : "memory");
            ret = mgl_emit_pkt(&pt_ctx, (int)b->prim, B->s, (int)b->n);
            __asm__ __volatile__("int3" : : "a"(TR_END) : "memory");
            t0 = t1 = 0;
        } else {
            t0 = pt_tsc();
            ret = mgl_emit_pkt(&pt_ctx, (int)b->prim, B->s, (int)b->n);
            t1 = pt_tsc();
        }
        d = t1 - t0;
        d = d > pt_overhead ? d - pt_overhead : 0;
        if (d < best)
            best = d;
        if (r)
            continue;
        *first = d;
        if (fk_rooms != rooms)
            fails_room++;
        sum = pt_sum(fk_fifo, fk_ptr);
        pt_seen[i].sum[pass] = sum;
        pt_seen[i].words[pass] = (FxU32)(fk_ptr - fk_fifo);
        pt_seen[i].ret[pass] = ret;
        pt_seen[i].pkts[pass] = mgl_stats.pkts - pkts0;
        pt_seen[i].verts[pass] = mgl_stats.pkt_verts - verts0;
        touch = (FxU32)(fk_ptr - fk_fifo) + 1;
        T = pt_find(pass, pm);
        if (T) {
            T->calls++;
            T->refused += mgl_stats.pkt_refused - ref0;
            T->verts += mgl_stats.pkt_verts - verts0;
            T->pkts += mgl_stats.pkts - pkts0;
            T->culled += mgl_stats.culled - cul0;
            T->fifo_words += (FxU32)(fk_ptr - fk_fifo);
        }
        if (pass == 0 && (ret != b->ret || mgl_stats.pkts - pkts0 != b->pkts ||
                          mgl_stats.pkt_verts - verts0 != b->verts ||
                          mgl_stats.pkt_refused - ref0 != b->refused ||
                          mgl_stats.culled - cul0 != b->culled)) {
            if (ret != b->ret)
                fails_ret++;
            else
                fails_count++;
            if (first_fail_batch < 0)
                first_fail_batch = (int)i;
        }
    }
    if (T) {
        T->clk_min += best;
        T->clk_first += *first;
    }
    return best;
}

static void pt_pass(int pass, int reps)
{
    FxU32 i, first;
    pt_attach(pass);
    for (i = 0; i < pt_nbatch; i++)
        pt_one(pass, i, reps, &first);
}

static void pt_checks(void)
{
    FxU32 i;
    for (i = 0; i < pt_nbatch; i++) {
        const PtSeen *v = &pt_seen[i];
        int p, bad = 0;
        int ux;
        for (p = 1; p < pt_npass; p++)
            if (v->ret[p] != v->ret[0] || v->pkts[p] != v->pkts[0] || v->verts[p] != v->verts[0])
                bad = 1;
        if (bad)
            fails_pass++;
        /* UX against UC: emit_x87u.S's words against the C body's, word for word (the hash
           and the count of every batch's FIFO words) */
        ux = pt_npass > 4 && (v->sum[4] != v->sum[1] || v->words[4] != v->words[1]);
        if (v->sum[0] != v->sum[1] || v->words[0] != v->words[1] || v->sum[2] != v->sum[3] ||
            v->words[2] != v->words[3] || ux)
            fails_words++;
        if ((bad || v->sum[0] != v->sum[1] || v->sum[2] != v->sum[3] || ux) && first_fail_batch < 0)
            first_fail_batch = (int)i;
    }
}

/* ---- numbers in the report ------------------------------------------------------------------- */

static char *pt_u64(char *buf, unsigned long long v)
{
    /* by subtraction of powers of ten: no 64-bit division (libgcc's is not built for the P54C) */
    static const unsigned long long pow10[20] = {
        1ull, 10ull, 100ull, 1000ull, 10000ull, 100000ull, 1000000ull, 10000000ull,
        100000000ull, 1000000000ull, 10000000000ull, 100000000000ull, 1000000000000ull,
        10000000000000ull, 100000000000000ull, 1000000000000000ull, 10000000000000000ull,
        100000000000000000ull, 1000000000000000000ull, 10000000000000000000ull };
    int k, n = 0, started = 0;
    for (k = 19; k >= 0; k--) {
        int d = 0;
        while (v >= pow10[k]) {
            v -= pow10[k];
            d++;
        }
        if (d || started || k == 0) {
            buf[n++] = (char)('0' + d);
            started = 1;
        }
    }
    buf[n] = 0;
    return buf;
}

/* a / b with one decimal, as text (a / b below 400 million) */
static char *pt_ratio(char *buf, unsigned long long a, FxU32 b)
{
    FxU32 q10, i;
    char t[24];
    if (!b) {
        buf[0] = '-';
        buf[1] = 0;
        return buf;
    }
    q10 = (FxU32)(long long)(((double)(long long)a * 10.0 + (double)b / 2.0) / (double)b);
    pt_u64(t, q10 / 10u);
    for (i = 0; t[i]; i++)
        buf[i] = t[i];
    buf[i++] = '.';
    buf[i++] = (char)('0' + q10 % 10u);
    buf[i] = 0;
    return buf;
}

static void pt_cpu(char *vendor, FxU32 *sig)
{
    FxU32 a = 0, b = 0, c = 0, d = 0;
    __asm__ __volatile__("cpuid" : "=a"(a), "=b"(b), "=c"(c), "=d"(d) : "a"(0));
    memcpy(vendor, &b, 4);
    memcpy(vendor + 4, &d, 4);
    memcpy(vendor + 8, &c, 4);
    vendor[12] = 0;
    __asm__ __volatile__("cpuid" : "=a"(a), "=b"(b), "=c"(c), "=d"(d) : "a"(1));
    *sig = a;
}

static void pt_report_head(const char *mode, const char *recpath, int reps)
{
    char vendor[16], id[sizeof pt_head->mglx + 1];
    FxU32 sig, k, fam, mod;
    pt_cpu(vendor, &sig);
    for (k = 0; k < sizeof pt_head->mglx && pt_head->mglx[k] > ' ' && pt_head->mglx[k] < 127; k++)
        id[k] = pt_head->mglx[k];
    id[k] = 0;
    rp("pkttime 1 mode=%s recording=%s mglx=%s frames=%u-%u batches=%u transforms=%u reps=%d",
       mode, recpath, id, (unsigned)pt_head->frame_lo, (unsigned)pt_head->frame_hi,
       (unsigned)pt_nbatch, (unsigned)pt_nxf, reps);
    rp("run nonce=%s recording_bytes=%u recording_md5=%s", pt_nonce, (unsigned)pt_rec_bytes,
       pt_rec_md5);
    /* the display family and model (Intel's rule: the extended fields count only for family
       6 and 15); a P54C reads family 5, model 2 */
    fam = (sig >> 8) & 15;
    mod = (sig >> 4) & 15;
    if (fam == 6 || fam == 15)
        mod += ((sig >> 16) & 15) << 4;
    if (fam == 15)
        fam += (sig >> 20) & 255;
    rp("cpu vendor=%s family=%u model=%u stepping=%u signature=0x%08x tsc_overhead=%u", vendor,
       (unsigned)fam, (unsigned)mod, (unsigned)(sig & 15), (unsigned)sig, (unsigned)pt_overhead);
}

static void pt_report_tot(void)
{
    int p, i;
    char a[24], b[24], c[24], d[24];
    for (p = 0; p < pt_npass; p++) {
        PtTot *A = &pt_all[p];
        for (i = 0; i < pt_ntot[p]; i++) {
            PtTot *T = &pt_tot[p][i];
            A->calls += T->calls;
            A->refused += T->refused;
            A->verts += T->verts;
            A->pkts += T->pkts;
            A->fifo_words += T->fifo_words;
            A->culled += T->culled;
            A->clk_min += T->clk_min;
            A->clk_first += T->clk_first;
        }
        rp("pass %s emit=%s colour=%s calls=%u refused=%u vertices=%u packets=%u fifo_words=%u "
           "culled=%u clocks_min=%s clocks_first=%s clocks_per_vertex=%s", pass_name[p],
           pass_emit[p] ? pass_emit[p] : "default", pass_packed[p] ? "packed" : "unpacked",
           (unsigned)A->calls,
           (unsigned)A->refused, (unsigned)A->verts, (unsigned)A->pkts,
           (unsigned)A->fifo_words, (unsigned)A->culled, pt_u64(a, A->clk_min),
           pt_u64(b, A->clk_first), pt_ratio(c, A->clk_min, A->verts));
        for (i = 0; i < pt_ntot[p]; i++) {
            PtTot *T = &pt_tot[p][i];
            rp("layout %s pmask=0x%08x words=%d calls=%u refused=%u vertices=%u packets=%u "
               "fifo_words=%u culled=%u clocks_min=%s clocks_first=%s clocks_per_vertex=%s "
               "clocks_per_call=%s", pass_name[p], (unsigned)T->pm, T->words,
               (unsigned)T->calls, (unsigned)T->refused, (unsigned)T->verts,
               (unsigned)T->pkts, (unsigned)T->fifo_words, (unsigned)T->culled,
               pt_u64(a, T->clk_min), pt_u64(b, T->clk_first),
               pt_ratio(c, T->clk_min, T->verts), pt_ratio(d, T->clk_min, T->calls));
        }
    }
}

static int pt_report_checks(void)
{
    int ok = !fails_ret && !fails_count && !fails_words && !fails_pass && !fails_room &&
             !pt_bangs;
    rp("check recorded_ret_mismatch=%u recorded_count_mismatch=%u passes_disagree=%u "
       "words_differ=%u makeroom_inside_a_call=%u bang_lines=%u first_bad_batch=%d verdict=%s",
       (unsigned)fails_ret, (unsigned)fails_count, (unsigned)fails_pass, (unsigned)fails_words,
       (unsigned)fails_room, (unsigned)pt_bangs, first_fail_batch, ok ? "PASS" : "FAILED");
    return ok;
}

/* ---- trace: this program as its own debuggee -------------------------------------------------- */


static int tr_child(const char *idxpath, FxU32 every)
{
    HANDLE h = CreateFileA(idxpath, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    FxU32 i, id = 0;
    int p;
    DWORD w;
    if (h == INVALID_HANDLE_VALUE)
        return 3;
    for (p = 0; p < pt_npass; p++) {
        pt_attach(p);
        for (i = 0; i < pt_nbatch; i++) {
            FxU32 rec[8];
            FxU32 pm, hdr;
            FxI32 vb;
            FxU32 first;
            pt_tracing = (i % every) == 0;
            pt_trace_id = id;
            pt_one(p, i, 1, &first);    /* every batch runs: the state goes as the game's did */
            if (!pt_tracing)
                continue;
            pt_tracing = 0;
            pt_layout(p, pt_batch[i].b, &pm, &hdr, &vb);
            rec[0] = id;
            rec[1] = (FxU32)p;
            rec[2] = i;
            rec[3] = pm;
            rec[4] = (FxU32)pt_seen[i].ret[p];
            rec[5] = pt_seen[i].pkts[p];
            rec[6] = pt_seen[i].verts[p];
            rec[7] = pt_seen[i].words[p];
            WriteFile(h, rec, sizeof rec, &w, 0);
            id++;
        }
    }
    CloseHandle(h);
    return 0;
}

#define TR_BUF (1u << 16)
static FxU32 tr_buf[TR_BUF];
static FxU32 tr_n;
static HANDLE tr_h;
static int tr_bad;

static void tr_put(FxU32 v)
{
    DWORD w;
    tr_buf[tr_n++] = v;
    if (tr_n == TR_BUF) {
        if (!WriteFile(tr_h, tr_buf, tr_n * 4, &w, 0) || w != tr_n * 4)
            tr_bad = 1;
        tr_n = 0;
    }
}

typedef struct TrThread {
    DWORD  id;
    HANDLE h;
} TrThread;

static int tr_parent(const char *recpath, const char *trpath, FxU32 every, const char *self, int ux)
{
    static char cmd[1024];
    static char idx[300];
    static TrThread th[64];
    STARTUPINFOA si;
    PROCESS_INFORMATION pi;
    DEBUG_EVENT ev;
    int nth = 0, tracing = 0, done = 0, rc = 1;
    FxU32 steps = 0, calls = 0, ends = 0, t0 = GetTickCount();
    DWORD w, exitcode = 0;

    wsprintfA(idx, "%s.idx", trpath);
    tr_h = CreateFileA(trpath, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (tr_h == INVALID_HANDLE_VALUE) {
        rp("trace FAILED cannot create %s (error %u)", trpath, (unsigned)GetLastError());
        return 1;
    }
    wsprintfA(cmd, "\"%s\" %s \"%s\" \"%s\" %u", self, ux ? "childu" : "child", recpath, idx,
              (unsigned)every);
    memset(&si, 0, sizeof si);
    si.cb = sizeof si;
    if (!CreateProcessA(0, cmd, 0, 0, FALSE, DEBUG_ONLY_THIS_PROCESS, 0, 0, &si, &pi)) {
        rp("trace FAILED CreateProcessA (error %u)", (unsigned)GetLastError());
        return 1;
    }
    while (!done) {
        DWORD cont = DBG_CONTINUE;
        if (!WaitForDebugEvent(&ev, 600000)) {
            rp("trace FAILED no debug event in 600 s");
            TerminateProcess(pi.hProcess, 9);
            break;
        }
        switch (ev.dwDebugEventCode) {
        case CREATE_PROCESS_DEBUG_EVENT:
            if (nth < 64) {
                th[nth].id = ev.dwThreadId;
                th[nth++].h = ev.u.CreateProcessInfo.hThread;
            }
            if (ev.u.CreateProcessInfo.hFile)
                CloseHandle(ev.u.CreateProcessInfo.hFile);
            break;
        case CREATE_THREAD_DEBUG_EVENT:
            if (nth < 64) {
                th[nth].id = ev.dwThreadId;
                th[nth++].h = ev.u.CreateThread.hThread;
            }
            break;
        case LOAD_DLL_DEBUG_EVENT:
            if (ev.u.LoadDll.hFile)
                CloseHandle(ev.u.LoadDll.hFile);
            break;
        case EXIT_PROCESS_DEBUG_EVENT:
            exitcode = ev.u.ExitProcess.dwExitCode;
            done = 1;
            break;
        case EXCEPTION_DEBUG_EVENT: {
            DWORD code = ev.u.Exception.ExceptionRecord.ExceptionCode;
            HANDLE h = 0;
            CONTEXT c;
            int k;
            for (k = 0; k < nth; k++)
                if (th[k].id == ev.dwThreadId)
                    h = th[k].h;
            if (code != EXCEPTION_BREAKPOINT && code != EXCEPTION_SINGLE_STEP) {
                cont = DBG_EXCEPTION_NOT_HANDLED;
                break;
            }
            if (!h)
                break;
            memset(&c, 0, sizeof c);
            c.ContextFlags = CONTEXT_FULL;
            if (!GetThreadContext(h, &c))
                break;
            if (code == EXCEPTION_BREAKPOINT) {
                unsigned char op = 0;
                SIZE_T got = 0;
                /* resume after our INT3 wherever the system left EIP */
                if (ReadProcessMemory(pi.hProcess, (LPCVOID)(FxU32)c.Eip, &op, 1, &got) &&
                    got == 1 && op == 0xCC)
                    c.Eip++;
                if (c.Eax == TR_START && !tracing) {
                    tracing = 1;
                    calls++;
                    tr_put(TR_MARK_START);
                    tr_put(c.Edx);
                } else if (c.Eax == TR_END && tracing) {
                    tracing = 0;
                    ends++;
                    tr_put(TR_MARK_END);
                }
            } else if (tracing) {
                tr_put(c.Eip);
                steps++;
            }
            if (tracing)
                c.EFlags |= 0x100u;
            else
                c.EFlags &= ~0x100u;
            SetThreadContext(h, &c);
            break;
        }
        default:
            break;
        }
        ContinueDebugEvent(ev.dwProcessId, ev.dwThreadId, cont);
    }
    if (tr_n && (!WriteFile(tr_h, tr_buf, tr_n * 4, &w, 0) || w != tr_n * 4))
        tr_bad = 1;
    CloseHandle(tr_h);
    if (done && exitcode == 0 && calls == ends && calls && !tr_bad)
        rc = 0;
    rp("trace calls=%u steps=%u every=%u child_exit=%u seconds=%u index=%s verdict=%s",
       (unsigned)calls, (unsigned)steps, (unsigned)every, (unsigned)exitcode,
       (unsigned)((GetTickCount() - t0) / 1000), idx, rc ? "FAILED" : "PASS");
    return rc;
}

/* ---- the command line ------------------------------------------------------------------------- */

static int pt_args(char *line, char **argv, int max)
{
    int n = 0;
    while (*line && n < max) {
        while (*line == ' ' || *line == '\t')
            line++;
        if (!*line)
            break;
        if (*line == '"') {
            argv[n++] = ++line;
            while (*line && *line != '"')
                line++;
        } else {
            argv[n++] = line;
            while (*line && *line != ' ' && *line != '\t')
                line++;
        }
        if (*line)
            *line++ = 0;
    }
    return n;
}

static FxU32 pt_atou(const char *s)
{
    FxU32 v = 0;
    while (*s >= '0' && *s <= '9')
        v = v * 10 + (FxU32)(*s++ - '0');
    return v;
}

static void pt_fpu(void)
{
    /* what mgl_flush gives the step C code: PC24, round to nearest, every exception masked */
    FxU16 cw;
    __asm__ __volatile__("fnstcw %0" : "=m"(cw));
    cw = (FxU16)((cw & ~0x0F00u) | 0x003Fu);
    __asm__ __volatile__("fldcw %0" : : "m"(cw));
}

static int pt_main(void)
{
    static char line[2048];
    char *argv[8];
    const char *cl = GetCommandLineA();
    int argc, i, reps = 3, ok;
    FxU32 n = pt_strlen(cl);
    const char *mode, *rec;
    HANDLE rf = INVALID_HANDLE_VALUE;

    if (n >= sizeof line)
        n = sizeof line - 1;
    memcpy(line, cl, n);
    line[n] = 0;
    argc = pt_args(line, argv, 8);
    rp_out = GetStdHandle(STD_OUTPUT_HANDLE);
    if (argc < 3) {
        rp("usage: pkttime time <recording> [report] [reps] [nonce] | check <recording> [report] "
           "[reps] [nonce] | trace <recording> <trace> [every]; timeu, checku, traceu: the same "
           "with pass UX (emit_x87u.S)");
        return 2;
    }
    mode = argv[1];
    rec = argv[2];
    {
        /* timeu, checku, traceu (and the trace's childu): pass UX too */
        static char m[16];
        FxU32 k = pt_strlen(mode);
        if (k < sizeof m && (!mgl_stricmp(mode, "timeu") || !mgl_stricmp(mode, "checku") ||
                             !mgl_stricmp(mode, "traceu") || !mgl_stricmp(mode, "childu"))) {
            if (!PT_X87U) {
                rp("pkttime FAILED mode %s: this pkttime.exe was built without emit_x87u.S", mode);
                return 2;
            }
            memcpy(m, mode, k - 1);
            m[k - 1] = 0;
            mode = m;
            pt_npass = 5;
        }
    }
    if (argc >= 6 && mgl_stricmp(mode, "trace") && mgl_stricmp(mode, "child")) {
        FxU32 k;
        const char *v = argv[5];
        for (k = 0; k < 16 && ((v[k] >= '0' && v[k] <= '9') || (v[k] >= 'a' && v[k] <= 'z') ||
                               (v[k] >= 'A' && v[k] <= 'Z')); k++)
            pt_nonce[k] = v[k];
        if (!k || v[k]) {          /* empty, too long or not letters and digits: not a nonce */
            pt_nonce[0] = '?';
            k = 1;
        }
        pt_nonce[k] = 0;
    }
    mgl_sw.transport = 1;
    pt_ctx.wg.open = 1;
    pt_fpu();
    if (!pt_load(rec)) {
        rp("pkttime FAILED %s", pt_why);
        return 1;
    }
    pkt_md5_hex(pt_rec, pt_rec_bytes, pt_rec_md5);
    pt_seen = (PtSeen *)pt_alloc(pt_nbatch * sizeof(PtSeen));
    if (!pt_seen) {
        rp("pkttime FAILED out of memory");
        return 1;
    }
    if (!mgl_stricmp(mode, "child"))
        return argc >= 5 ? tr_child(argv[3], argc >= 5 ? pt_atou(argv[4]) : 50) : 2;
    if (!mgl_stricmp(mode, "trace")) {
        static char self[300];
        FxU32 every = argc >= 5 ? pt_atou(argv[4]) : 50;
        if (argc < 4)
            return 2;
        if (!every)
            every = 1;
        GetModuleFileNameA(0, self, sizeof self);
        rp_out = GetStdHandle(STD_OUTPUT_HANDLE);
        return tr_parent(rec, argv[3], every, self, pt_npass > 4);
    }
    if (!mgl_stricmp(mode, "check"))
        reps = 1;
    else if (mgl_stricmp(mode, "time")) {
        rp("pkttime FAILED unknown mode %s", mode);
        return 2;
    } else if (argc >= 5) {
        reps = (int)pt_atou(argv[4]);
        if (reps < 1 || reps > 20)
            reps = 3;
    }
    if (argc >= 4) {
        rf = CreateFileA(argv[3], GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
        if (rf == INVALID_HANDLE_VALUE) {
            rp("pkttime FAILED cannot create %s", argv[3]);
            return 1;
        }
    }
    pt_calibrate();
    pt_report_head(argv[1], rec, reps);         /* as typed: timeu and checku say so */
    for (i = 0; i < pt_npass; i++) {
        pt_pass(i, reps);
        mgl_pkt_detach(&pt_ctx);
    }
    pt_checks();
    pt_report_tot();
    ok = pt_report_checks();
    rp("END");
    if (rf != INVALID_HANDLE_VALUE) {
        DWORD w;
        WriteFile(rf, rp_buf, rp_len, &w, 0);
        CloseHandle(rf);
    }
    return ok ? 0 : 1;
}

void __stdcall pkt_start(void)
{
    ExitProcess((UINT)pt_main());
}
