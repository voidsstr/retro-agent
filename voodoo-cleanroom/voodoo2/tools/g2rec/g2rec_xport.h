/*
** g2rec_xport.h - _fxV2XGetTransport@4, the private FIFO transport (ABI 1) of our Glide 2 fork,
** as g2rec offers it (README.md "The transport"). Included by g2rec_hooks.h, after rec_core.h.
**
** The transport hands a MiniGL (mglx's step C) Glide's command FIFO pointer and room, the
** packet 3 header and parameter mask of the layout in force, a state serial and two callbacks.
** The MiniGL then writes packet 3 triangles itself (Voodoo 2 spec 11.3.6) and commits them by
** moving *fifoPtr and *fifoRoom. The interface is minigl/src/mgl_transport.h's; nothing of the
** fork's code is used here.
**
** PROXY MODE forwards: the call goes to G2NEXT.DLL's own _fxV2XGetTransport@4 (looked up with
** GetProcAddress, so 3dfx's glide2x - which has no such export - still loads), and what it
** returned is passed back and logged on an "@xport get" line. From then on the MiniGL writes
** its triangles straight into Glide's FIFO: they are NOT in this log, and the line says so.
** A spy run that wants every draw as a Glide call runs mglx with MGLX_TRANSPORT=0 (step B).
**
** FAKE MODE answers: the FIFO is memory (G2REC_XPORT_WORDS dwords, default 4096), and every
** committed packet is decoded into the log ("@pkt3" + one "@pv" line a vertex) at the next
** Glide call, makeRoom or forget - so a packet sits in the log where the MiniGL sent it,
** between the Glide calls around it. The checks, each a "!!! XPORT" line:
**   - a word past the committed end: the FIFO is filled with a canary (XP_CANARY, a signalling
**     NaN as a float), and every word in the XP_SCAN words after *fifoPtr must still hold it;
**   - a hole: a canary word inside a committed packet (a word the header counts, never written);
**   - a header that does not count the words written: where a header is due, a word that is
**     not a packet 3 header (type 3, command 0-2, 1-15 vertices), or a header counting more
**     words than were committed;
**   - *fifoRoom not lowered by exactly the bytes committed; *fifoPtr outside the FIFO;
**   - a packet whose parameter mask is not the layout in force;
**   - packets committed while the LFB is locked;
**   - with G2REC_XPORT_V2TC=1 (flags bit 0, vertex continuation live): a grDraw* call after
**     packets with no forget() in between.
** The layout follows the state calls this fake already sees (xp_param_index): the combine
** units, the texture combine, the depth buffer and fog modes, the STW hint and the cull mode.
** That rule is ours, read from Glide 2's API, not from Glide's code: until observed, a
** different paramIndex than the fork would compute for the same calls. The mapping from
** paramIndex to paramMask, cullStripHdr and vertexBytes is the spec's word list plus what the
** fork's packet oracle reports (the colour form; the setup-mode bits of each cull mode), and
** tests/python/test_g2rec_xport.py compares it with the oracle for every paramIndex and cull
** mode, in both colour forms:
**   UNPACKED (the default): R, G, B and A each a float word, paramMask bit 28 clear - what the
**     fork builds with GLIDE_PACKED_RGB=0, as 3184842/e2706dd ship it (results/iter1222) and
**     the transport build on top of them (xport2);
**   PACKED (G2REC_XPORT_PACKED=1): one ARGB word whenever RGB is set, bit 28 set - the fork's
**     GLIDE_PACKED_RGB=1 build, as the first transport branch (voodoo2-g3-xport, 26b5243) is.
** Alpha alone is a float word in both. The form is read at each grSstWinOpen and named on the
** "@xport get" line. Every layout is logged ("@xport layout"), in a step B run too, so a tool
** can convert step B's Glide calls with the layout step C saw.
**
** Rules of the recorder, kept: integer code only (no x87), no C runtime, kernel32 only.
*/

#define XP_ABI 1u
#define XP_FLAG_V2TC 1u
#ifndef XP_STDCALL
#define XP_STDCALL __stdcall
#endif

typedef struct {
    rt_u32 abi, size;
    rt_u32 **fifoPtr;
    int *fifoRoom;
    const rt_u32 *cullStripHdr;
    const rt_u32 *paramMask;
    const int *vertexBytes;
    const rt_u32 *stateSerial;
    rt_u32 flags;
    void (XP_STDCALL *makeRoom)(int bytes);
    void (XP_STDCALL *forget)(void);
} xp_transport;

/* the packet 3 header (spec 11.3.6) */
#define XP_PM_RGB  (1u << 10)
#define XP_PM_A    (1u << 11)
#define XP_PM_Z    (1u << 12)
#define XP_PM_WB   (1u << 13)
#define XP_PM_W0   (1u << 14)
#define XP_PM_ST0  (1u << 15)
#define XP_PM_W1   (1u << 16)
#define XP_PM_ST1  (1u << 17)
#define XP_PC      (1u << 28)
#define XP_PMASK   (0xFFFu << 10 | XP_PC)
#define XP_FAN     (1u << 22)
#define XP_CULL    (1u << 23)
#define XP_NEG     (1u << 24)
#define XP_NOPP    (1u << 25)

/* the words of one vertex for a header's parameter mask and packed-colour bit (spec 11.3.6:
   X, Y, then the packed colour, or R G B and A, then Z, Wb, W0, S0 T0, W1, S1 T1) */
__attribute__((unused)) static rt_u32 xp_vwords(rt_u32 pm)
{
    rt_u32 n = 2;
    if (pm & XP_PC)
        n += (pm & (XP_PM_RGB | XP_PM_A)) ? 1u : 0u;
    else
        n += ((pm & XP_PM_RGB) ? 3u : 0u) + ((pm & XP_PM_A) ? 1u : 0u);
    n += (pm & XP_PM_Z) ? 1u : 0u;
    n += (pm & XP_PM_WB) ? 1u : 0u;
    n += (pm & XP_PM_W0) ? 1u : 0u;
    n += (pm & XP_PM_ST0) ? 2u : 0u;
    n += (pm & XP_PM_W1) ? 1u : 0u;
    n += (pm & XP_PM_ST1) ? 2u : 0u;
    return n;
}

/* ---- proxy mode: forward ------------------------------------------------------------------ */
#ifndef G2REC_FAKE
void *XP_STDCALL g2_xport_get(rt_u32 abi) __asm__("_g2_xport_get");
void *XP_STDCALL g2_xport_get(rt_u32 abi)
{
    HMODULE h = GetModuleHandleA("G2NEXT.DLL");
    void *(XP_STDCALL *fn)(rt_u32) =
        h ? (void *(XP_STDCALL *)(rt_u32))(void *)GetProcAddress(h, "_fxV2XGetTransport@4") : 0;
    void *r = fn ? fn(abi) : 0;
    if (!rt_started)
        rt_start();
    if (rt_on) {
        rt_s("@xport get abi=");
        rt_u(abi);
        if (!fn) {
            rt_s(" -> NULL: G2NEXT.DLL has no _fxV2XGetTransport@4 (mglx stays on step B)");
        } else {
            rt_s(" -> forwarded to G2NEXT.DLL, which returned p:");
            rt_xn((rt_u32)(unsigned long)r, 8);
            if (r)
                rt_s(" - the MiniGL now writes its triangles into Glide's FIFO itself: they are"
                     " NOT in this log (MGLX_TRANSPORT=0 logs them as Glide calls)");
            else
                rt_s(" (NULL: mglx stays on step B)");
        }
        rt_s(" frame=");
        rt_u(rt_frame);
        rt_commit();
        rt_flush();
    }
    return r;
}
#else
/* ---- fake mode: a memory FIFO ------------------------------------------------------------- */
/* the colour form (the top): 0 unpacked, the default; 1 packed (G2REC_XPORT_PACKED=1) */
static rt_u32 xp_packed;

/* paramIndex (bit 0 RGB, 1 A, 2 Z, 3 Wb, 4 W0, 5 S0/T0, 6 W1, 7 S1/T1) and the cull mode ->
   the three values the transport shows. Unpacked: R, G, B (3 words) and A (1) as floats, no
   bit 28. Packed: one colour word whenever RGB is set, bit 28; alpha alone goes as a float.
   Setup mode: GR_CULL_DISABLE -> ping-pong off and no culling, NEGATIVE -> culling with the
   negative sign, POSITIVE -> culling (as the fork's oracle reports them, in both forms). */
static void xp_layout_of(rt_u32 pi, rt_u32 cull, rt_u32 *pm, rt_u32 *hdr, int *vbytes)
{
    rt_u32 m = (pi & 0xFFu) << 10;
    if ((pi & 1u) && xp_packed)
        m |= XP_PC;
    *pm = m;
    *hdr = m | 3u | (cull == 1u ? XP_CULL | XP_NEG : cull == 2u ? XP_CULL : XP_NOPP);
    *vbytes = (int)(4u * xp_vwords(m));
}

/* ---- what the state calls ask Glide to iterate (our reading of Glide 2's API) -------------- */
/* a combine function's inputs: bit 0 local, 1 local alpha, 2 other, 3 the factor */
static rt_u32 xp_fn_reads(rt_u32 fn)
{
    switch (fn) {
    case 0x0: return 0;              /* ZERO */
    case 0x1: return 1;              /* LOCAL */
    case 0x2: return 2;              /* LOCAL_ALPHA */
    case 0x3: return 4 | 8;          /* SCALE_OTHER */
    case 0x4: return 4 | 8 | 1;      /* SCALE_OTHER_ADD_LOCAL */
    case 0x5: return 4 | 8 | 2;      /* SCALE_OTHER_ADD_LOCAL_ALPHA */
    case 0x6: return 4 | 8 | 1;      /* SCALE_OTHER_MINUS_LOCAL */
    case 0x7: return 4 | 8 | 1;      /* SCALE_OTHER_MINUS_LOCAL_ADD_LOCAL */
    case 0x8: return 4 | 8 | 1 | 2;  /* SCALE_OTHER_MINUS_LOCAL_ADD_LOCAL_ALPHA */
    case 0x9: return 8 | 1;          /* SCALE_MINUS_LOCAL_ADD_LOCAL */
    case 0x10: return 8 | 1 | 2;     /* SCALE_MINUS_LOCAL_ADD_LOCAL_ALPHA */
    default: return 1 | 2 | 4 | 8;   /* unknown: assume it reads everything */
    }
}
/* the factor's input (low 3 bits; the ONE_MINUS forms read the same): 1 local, 2 local alpha,
   4 other alpha, 16 texture */
static rt_u32 xp_factor_reads(rt_u32 f)
{
    switch (f & 7u) {
    case 1: return 1;                /* LOCAL */
    case 2: return 4;                /* OTHER_ALPHA */
    case 3: return 2;                /* LOCAL_ALPHA */
    case 4: case 5: return 16;       /* TEXTURE_ALPHA, TEXTURE_RGB */
    default: return 0;               /* ZERO, ONE */
    }
}
/* what a combine unit reads: bit 0 local, 1 local alpha, 2 other, 3 other alpha, 4 texture */
static rt_u32 xp_unit_reads(const rt_u32 *c)
{
    rt_u32 fr = xp_fn_reads(c[0]), r = fr & 7u;
    if (fr & 8u) {
        rt_u32 f = xp_factor_reads(c[1]);
        r |= (f & 1u) | (f & 2u) | ((f & 4u) << 1) | (f & 16u);
    }
    return r;
}
/* a TMU's texture combine reads its upstream TMU's output ("other") */
static int xp_tmu_reads_other(const rt_u32 *tc)
{
    rt_u32 rgb = xp_fn_reads(tc[0]), alpha = xp_fn_reads(tc[2]);
    return ((rgb & 4u) || (alpha & 4u)) ||
           ((rgb & 8u) && (xp_factor_reads(tc[1]) & 4u)) ||
           ((alpha & 8u) && (xp_factor_reads(tc[3]) & 4u));
}

static rt_u32 xp_cc[5], xp_ac[5], xp_tc[2][6], xp_depth, xp_fog, xp_hint, xp_cull, xp_tmu1_fn;

/* paramIndex for the state this fake has seen */
static rt_u32 xp_param_index(void)
{
    rt_u32 pi = 0, cr = xp_unit_reads(xp_cc), ar = xp_unit_reads(xp_ac), tex = 0;
    /* the colour unit: local = its local RGB, other = its other RGB; its alpha inputs are the
       alpha unit's local and other */
    if (cr & 1u) {
        if (xp_cc[2] == 0) pi |= 0x01;              /* GR_COMBINE_LOCAL_ITERATED */
    }
    if (cr & 4u) {
        if (xp_cc[3] == 0) pi |= 0x01;              /* GR_COMBINE_OTHER_ITERATED */
        if (xp_cc[3] == 1) tex = 1;                 /* GR_COMBINE_OTHER_TEXTURE */
    }
    if (cr & 16u)
        tex = 1;
    /* the alpha unit: every input it reads is alpha */
    if ((ar & 3u) || (cr & 2u)) {
        if (xp_ac[2] == 0) pi |= 0x02;              /* iterated alpha */
        if (xp_ac[2] == 2) pi |= 0x04;              /* GR_COMBINE_LOCAL_DEPTH: Z as alpha */
    }
    if ((ar & 12u) || (cr & 8u)) {
        if (xp_ac[3] == 0) pi |= 0x02;
        if (xp_ac[3] == 1) tex = 1;
    }
    if (ar & 16u)
        tex = 1;
    switch (xp_depth) {
    case 1: case 3: pi |= 0x04; break;              /* Z buffer */
    case 2: case 4: pi |= 0x08; break;              /* W buffer */
    default: break;
    }
    switch (xp_fog & 0xFFu) {
    case 1: pi |= 0x02; break;                      /* fog with iterated alpha */
    case 2: pi |= 0x08; break;                      /* fog table: indexed by W */
    case 3: pi |= 0x04; break;                      /* fog with iterated Z */
    default: break;
    }
    if (tex) {
        pi |= 0x08 | 0x20;                          /* perspective W, TMU 0's s and t */
        if (xp_hint & 0x02u)                        /* GR_STWHINT_W_DIFF_TMU0 */
            pi |= 0x10;
        if (xp_tmu_reads_other(xp_tc[0]) || xp_tmu1_fn) {
            if (xp_hint & 0x10u)                    /* GR_STWHINT_ST_DIFF_TMU1 */
                pi |= 0x80;
            if (xp_hint & 0x08u)                    /* GR_STWHINT_W_DIFF_TMU1 */
                pi |= 0x40;
        }
    }
    return pi;
}

#define XP_MAXW 65536u              /* the largest FIFO G2REC_XPORT_WORDS may ask for */
#define XP_SCAN 256u                /* words after *fifoPtr that must still hold the canary */
#define XP_CANARY 0x7fbadbadu       /* a signalling NaN: no float the MiniGL computes */
static rt_u32 xp_mem[XP_MAXW + XP_SCAN];
static rt_u32 xp_words = 4096;
static rt_u32 *xp_ptr, *xp_seen;
static int xp_room, xp_room_seen;
static rt_u32 xp_pmask, xp_hdr, xp_serial, xp_pi;
static int xp_vbytes;
static rt_u32 xp_flags, xp_inited, xp_window, xp_dirty, xp_need_forget;
static rt_u32 xp_npkt, xp_nverts, xp_nwords, xp_nmakeroom, xp_nwrap, xp_nforget, xp_nalarm, xp_nget;
/* every decoded packet's words, header and dummies included, in commit order, as 32-bit FNV-1a
   over whole words: the "hash=" of the end line, so that two runs that must write the same
   packets can be compared over the whole session, not only the frames logged in full */
static rt_u32 xp_hash = 2166136261u;
static xp_transport xp_tr;

static void xp_fill(rt_u32 *p, rt_u32 *end)
{
    while (p < end)
        *p++ = XP_CANARY;
}
static void xp_reset_fifo(void)
{
    xp_fill(xp_mem, xp_mem + xp_words + XP_SCAN);
    xp_ptr = xp_seen = xp_mem;
    xp_room = xp_room_seen = (int)(xp_words * 4u);
}
static void xp_alarm_start(const char *what)
{
    xp_nalarm++;
    rt_s("!!! XPORT ");
    rt_s(what);
}
static void xp_layout_line(void)
{
    rt_s("@xport layout serial=");
    rt_u(xp_serial);
    rt_s(" paramIndex=0x");
    rt_xn(xp_pi, 2);
    rt_s(" paramMask=0x");
    rt_xn(xp_pmask, 8);
    rt_s(" cullStripHdr=0x");
    rt_xn(xp_hdr, 8);
    rt_s(" vertexBytes=");
    rt_u((rt_u32)xp_vbytes);
    rt_commit();
}
/* a state call that may change the layout: the serial moves (as the fork's does in
   _grUpdateParamIndex and _grUpdateTriPacketHdr), and a changed layout is logged */
static void xp_recompute(void)
{
    rt_u32 pm, hdr, pi = xp_param_index();
    int vb;
    xp_layout_of(pi, xp_cull, &pm, &hdr, &vb);
    xp_serial++;
    if (pm != xp_pmask || hdr != xp_hdr || vb != xp_vbytes || pi != xp_pi || !xp_inited) {
        xp_pi = pi;
        xp_pmask = pm;
        xp_hdr = hdr;
        xp_vbytes = vb;
        xp_dirty = 1;
    }
    xp_inited = 1;
}
static void xp_state_reset(void)
{
    rt_bytes_zero(xp_cc, sizeof xp_cc);
    rt_bytes_zero(xp_ac, sizeof xp_ac);
    rt_bytes_zero(xp_tc, sizeof xp_tc);
    xp_depth = xp_fog = xp_hint = xp_cull = xp_tmu1_fn = 0;
}

static const char *const xp_cmd_name[3] = { "tris", "start", "cont" };

/* decode what was committed since the last look; `at` names the occasion for the alarms */
static void xp_drain(const char *at)
{
    rt_u32 *p = xp_seen, *end = xp_ptr, *q, *lim;
    int logs = rt_logs(C_DRAW);
    rt_u32 past = 0, first_past = 0;
    if (!xp_ptr)
        return;
    if (xp_ptr < xp_seen || xp_ptr > xp_mem + xp_words) {
        xp_alarm_start("fifoPtr moved outside the FIFO (or backwards) - p:");
        rt_xn((rt_u32)(unsigned long)xp_ptr, 8);
        rt_s(" at ");
        rt_s(at);
        rt_commit();
        xp_reset_fifo();
        return;
    }
    if (end != xp_seen) {
        int want = xp_room_seen - (int)(4u * (rt_u32)(end - xp_seen));
        if (xp_room != want) {
            xp_alarm_start("fifoRoom is ");
            rt_i((rt_u32)xp_room);
            rt_s(" bytes; the ");
            rt_u((rt_u32)(end - xp_seen));
            rt_s(" word(s) committed leave ");
            rt_i((rt_u32)want);
            rt_s(" - at ");
            rt_s(at);
            rt_commit();
        }
        if (fk_locked) {
            xp_alarm_start("packets committed while the LFB is locked - at ");
            rt_s(at);
            rt_commit();
        }
    }
    while (p < end) {
        rt_u32 h = *p, cmd = (h >> 3) & 7u, k = (h >> 6) & 15u, pm = h & XP_PMASK;
        rt_u32 n = xp_vwords(pm), len = 1u + k * n + (h >> 29), i, j;
        if (h == XP_CANARY || (h & 7u) != 3u || cmd > 2u || k == 0u) {
            xp_alarm_start(h == XP_CANARY ? "hole: the header slot was never written"
                                          : "no packet 3 header where one is due (the header before did not count the words written)");
            rt_s(" - word 0x");
            rt_xn(h, 8);
            rt_s(" at +");
            rt_u((rt_u32)(p - xp_seen));
            rt_s(" of ");
            rt_u((rt_u32)(end - xp_seen));
            rt_s(" committed, at ");
            rt_s(at);
            rt_commit();
            break;
        }
        if (len > (rt_u32)(end - p)) {
            xp_alarm_start("a header counts ");
            rt_u(len);
            rt_s(" words; ");
            rt_u((rt_u32)(end - p));
            rt_s(" were committed - header 0x");
            rt_xn(h, 8);
            rt_s(", at ");
            rt_s(at);
            rt_commit();
            break;
        }
        if (pm != xp_pmask) {
            xp_alarm_start("a packet's parameter mask 0x");
            rt_xn(pm, 8);
            rt_s(" is not the layout in force (0x");
            rt_xn(xp_pmask, 8);
            rt_s(") - header 0x");
            rt_xn(h, 8);
            rt_commit();
        }
        for (i = 1; i < len; i++)
            if (p[i] == XP_CANARY) {
                xp_alarm_start("hole: word ");
                rt_u(i);
                rt_s(" of a ");
                rt_u(len);
                rt_s("-word packet was never written - header 0x");
                rt_xn(h, 8);
                rt_s(", at ");
                rt_s(at);
                rt_commit();
                break;
            }
        xp_npkt++;
        xp_nverts += k;
        xp_nwords += len;
        for (i = 0; i < len; i++)
            xp_hash = (xp_hash ^ p[i]) * 16777619u;
        if (logs) {
            rt_s("@pkt3 hdr=0x");
            rt_xn(h, 8);
            rt_s(" cmd=");
            rt_s(xp_cmd_name[cmd]);
            rt_s(" k=");
            rt_u(k);
            rt_s(" words=");
            rt_u(n);
            rt_s(" pmask=0x");
            rt_xn(pm, 8);
            rt_s(" pc=");
            rt_u((h >> 28) & 1u);
            rt_s(" fan=");
            rt_u((h >> 22) & 1u);
            rt_s(" cull=");
            rt_u((h >> 23) & 1u);
            rt_s(" neg=");
            rt_u((h >> 24) & 1u);
            rt_s(" nopp=");
            rt_u((h >> 25) & 1u);
            if (h >> 29) {
                rt_s(" pad=");
                rt_u(h >> 29);
            }
            rt_commit();
            for (i = 0; i < k; i++) {
                rt_s("@pv");
                for (j = 0; j < n; j++) {
                    rt_c(' ');
                    rt_xn(p[1 + i * n + j], 8);
                }
                rt_commit();
            }
        }
        p += len;
    }
    /* nothing may be written past the committed end */
    lim = xp_ptr + XP_SCAN;
    for (q = xp_ptr; q < lim; q++)
        if (*q != XP_CANARY) {
            if (!past)
                first_past = (rt_u32)(q - xp_ptr);
            past++;
            *q = XP_CANARY;
        }
    if (past) {
        xp_alarm_start("a word past the committed end: ");
        rt_u(past);
        rt_s(" word(s) written in the ");
        rt_u(XP_SCAN);
        rt_s(" after *fifoPtr, the first at +");
        rt_u(first_past);
        rt_s(" - at ");
        rt_s(at);
        rt_commit();
    }
    if (end != xp_seen && (xp_flags & XP_FLAG_V2TC))
        xp_need_forget = 1;
    xp_seen = xp_ptr;
    xp_room_seen = xp_room;
}

static void XP_STDCALL xp_make_room(int bytes)
{
    xp_nmakeroom++;
    xp_drain("makeRoom");
    if (bytes <= 0 || bytes > (int)(xp_words * 4u)) {
        xp_alarm_start("makeRoom(");
        rt_i((rt_u32)bytes);
        rt_s(") - the FIFO holds ");
        rt_u(xp_words * 4u);
        rt_s(" bytes");
        rt_commit();
    }
    if (xp_room < bytes) {                 /* wrap: the FIFO starts over, all canary again */
        xp_nwrap++;
        xp_reset_fifo();
    }
    if (rt_logs(C_DRAW)) {
        rt_s("@xport makeroom bytes=");
        rt_i((rt_u32)bytes);
        rt_s(" room=");
        rt_i((rt_u32)xp_room);
        rt_commit();
    }
}
static void XP_STDCALL xp_forget(void)
{
    xp_nforget++;
    xp_drain("forget");
    xp_need_forget = 0;
}

static void xp_end_line(const char *why)
{
    rt_s("@xport end at=");
    rt_s(why);
    rt_s(" gets=");
    rt_u(xp_nget);
    rt_s(" packets=");
    rt_u(xp_npkt);
    rt_s(" vertices=");
    rt_u(xp_nverts);
    rt_s(" words=");
    rt_u(xp_nwords);
    rt_s(" makeroom=");
    rt_u(xp_nmakeroom);
    rt_s(" wraps=");
    rt_u(xp_nwrap);
    rt_s(" forget=");
    rt_u(xp_nforget);
    rt_s(" hash=0x");
    rt_xn(xp_hash, 8);
    rt_s(" alarms=");
    rt_u(xp_nalarm);
    rt_commit();
}

void *XP_STDCALL g2_xport_get(rt_u32 abi) __asm__("_g2_xport_get");
void *XP_STDCALL g2_xport_get(rt_u32 abi)
{
    char v[32];
    rt_u32 u;
    void *r = 0;
    if (!rt_started)
        rt_start();
    xp_nget++;
    if (rt_getenv("XPORT_WORDS", v, sizeof v) && rt_parse_u(v, &u) && u >= 512u && u <= XP_MAXW &&
        u != xp_words) {
        xp_words = u;
        xp_ptr = 0;
    }
    xp_flags = rt_getenv("XPORT_V2TC", v, sizeof v) && v[0] == '1' ? XP_FLAG_V2TC : 0u;
    if (abi == XP_ABI && xp_window && !(rt_getenv("XPORT", v, sizeof v) && v[0] == '0')) {
        if (!xp_ptr)
            xp_reset_fifo();
        else
            xp_drain("fxV2XGetTransport");
        if (!xp_inited)
            xp_recompute();
        xp_tr.abi = XP_ABI;
        xp_tr.size = sizeof xp_tr;
        xp_tr.fifoPtr = &xp_ptr;
        xp_tr.fifoRoom = &xp_room;
        xp_tr.cullStripHdr = &xp_hdr;
        xp_tr.paramMask = &xp_pmask;
        xp_tr.vertexBytes = &xp_vbytes;
        xp_tr.stateSerial = &xp_serial;
        xp_tr.flags = xp_flags;
        xp_tr.makeRoom = xp_make_room;
        xp_tr.forget = xp_forget;
        r = &xp_tr;
    }
    if (rt_on) {
        rt_s("@xport get abi=");
        rt_u(abi);
        if (r) {
            rt_s(" -> p:");
            rt_xn((rt_u32)(unsigned long)r, 8);
            rt_s(" fake: a memory FIFO of ");
            rt_u(xp_words);
            rt_s(" words, flags 0x");
            rt_xc(xp_flags);
            rt_s(xp_packed ? ", colour packed (G2REC_XPORT_PACKED=1: the GLIDE_PACKED_RGB=1 build)"
                           : ", colour unpacked (R G B A floats: the GLIDE_PACKED_RGB=0 build)");
            rt_s(", every committed packet decoded into this log");
        } else {
            rt_s(abi != XP_ABI ? " -> NULL: the fake speaks ABI 1 only"
                 : !xp_window ? " -> NULL: no window is open"
                              : " -> NULL: G2REC_XPORT=0");
        }
        rt_s(" frame=");
        rt_u(rt_frame);
        rt_commit();
        if (r)
            xp_layout_line();
        xp_dirty = 0;
    }
    return r;
}

static int xp_is_draw(rt_u32 idx)
{
    return idx == I_grDrawTriangle || idx == I_grDrawPolygonVertexList || idx == I_grDrawLine ||
           idx == I_grDrawPoint || idx == I_grDrawPolygon || idx == I_grDrawPlanarPolygon ||
           idx == I_grDrawPlanarPolygonVertexList || idx == I_grAADrawTriangle ||
           idx == I_grAADrawPolygon || idx == I_grAADrawPolygonVertexList ||
           idx == I_grAADrawLine || idx == I_grAADrawPoint;
}

/* every Glide call, at its entry (tool_track): the pending layout line, then the packets
   committed since the last look, then this call's state */
static void xp_track(rt_u32 idx, const rt_u32 *a)
{
    const char *name = rt_fns[idx].name;
    if (xp_dirty && xp_inited) {
        if (rt_logs(C_STATE))
            xp_layout_line();
        xp_dirty = 0;
    }
    xp_drain(name);
    if (xp_need_forget && xp_is_draw(idx)) {
        xp_alarm_start("a Glide draw after packets with no forget() (vertex continuation is live) - ");
        rt_s(name);
        rt_commit();
        xp_need_forget = 0;
    }
    switch (idx) {
    case I_grSstWinOpen: {
        char v[8];
        xp_window = 1;
        if (xp_ptr)
            xp_reset_fifo();
        xp_packed = rt_getenv("XPORT_PACKED", v, sizeof v) && v[0] == '1';
        xp_state_reset();
        xp_recompute();
        break;
    }
    case I_grSstWinClose:
        xp_window = 0;
        break;
    case I_grGlideShutdown:
        xp_window = 0;
        if (rt_on && (xp_nget || xp_npkt))
            xp_end_line("grGlideShutdown");
        break;
    case I_grColorCombine:
        rt_bytes_cpy(xp_cc, a, sizeof xp_cc);
        xp_recompute();
        break;
    case I_grAlphaCombine:
        rt_bytes_cpy(xp_ac, a, sizeof xp_ac);
        xp_recompute();
        break;
    case I_grTexCombine:
        if (a[0] < 2u)
            rt_bytes_cpy(xp_tc[a[0]], a + 1, sizeof xp_tc[0]);
        xp_recompute();
        break;
    case I_grTexCombineFunction:
        /* GR_TEXTURECOMBINE_*: OTHER, ADD, MULTIPLY, SUBTRACT, DETAIL_OTHER and the trilinear
           pair read the upstream TMU */
        if (a[0] == 0u) {
            rt_u32 f = a[1];
            xp_tmu1_fn = (f >= 2u && f <= 5u) || (f >= 7u && f <= 9u);
            rt_bytes_zero(xp_tc[0], sizeof xp_tc[0]);
        }
        xp_recompute();
        break;
    case I_grDepthBufferMode:
        xp_depth = a[0];
        xp_recompute();
        break;
    case I_grFogMode:
        xp_fog = a[0];
        xp_recompute();
        break;
    case I_grHints:
        if (a[0] == 0u)                         /* GR_HINT_STWHINT */
            xp_hint = a[1];
        xp_recompute();
        break;
    case I_grCullMode:
        xp_cull = a[0];
        xp_recompute();
        break;
    case I_grDisableAllEffects:
        xp_depth = xp_fog = 0;
        xp_recompute();
        break;
    case I_grAlphaControlsITRGBLighting:
    case I_grGlideSetState:
        xp_recompute();
        break;
    default:
        break;
    }
}
#endif
