/*
** g2rec_hooks.h - g2rec's part of the recorder: what a Glide 2 call adds to its log line.
**
** The data a call hands over is logged as an md5 (texels, palettes, NCC tables, the state
** block, LFB writes) or inline (the 64-byte fog table), sized from the call's own arguments as
** Glide reads them. What comes back is logged after the call: the return value (.ret), and the
** outputs Glide fills in (.out, or an md5). The frame counter advances when grBufferSwap
** returns. README.md has the line formats.
*/

#include "g2rec_xport.h"          /* _fxV2XGetTransport@4: forwarded (proxy) or a memory FIFO (fake) */

static LARGE_INTEGER g2_swap_q;
static rt_u32 g2_swap_tick, g2_swap_cw;

/* the gu texture manager's mipmaps, so guTexDownloadMipMap's data can be sized */
#define G2_MMIDS 256
static struct { rt_u8 valid, small, large, aspect, fmt; } g2_mm[G2_MMIDS];

static void *tool_target(rt_u32 idx)
{
#ifdef G2REC_FAKE
    return rt_fake[idx];
#else
    return *rt_slot[idx];
#endif
}

static int tool_class(rt_u32 idx, const rt_u32 *a)
{
    (void)a;
    return rt_fns[idx].cls;
}

static rt_u32 tool_pv_count(rt_u32 pname)
{
    (void)pname;                 /* Glide has no pname-sized arrays */
    return 1;
}

static void tool_track(rt_u32 idx, const rt_u32 *a, rt_u32 cw)
{
    (void)a;
#ifdef G2REC_FAKE
    xp_track(idx, a);            /* the transport: its packets, then this call's layout state */
#endif
    if (idx == I_grBufferSwap) {
        QueryPerformanceCounter(&g2_swap_q);
        g2_swap_tick = (rt_u32)GetTickCount();
        g2_swap_cw = cw;
    } else if (idx == I_guTexMemReset) {
        rt_bytes_zero(g2_mm, sizeof g2_mm);      /* a tail call: nothing comes back to act on */
    }
}

static void tool_start(void)
{
}

static void tool_header(void)
{
    rt_s("# sigs md5=");
    rt_s(rt_sigs_md5);
    rt_s(" n=");
    rt_u(RT_N);
#ifdef G2REC_FAKE
    rt_s(" mode=fake");
    rt_commit();
#else
    rt_s(" mode=proxy");
    rt_commit();
    {
        char p[MAX_PATH];
        HMODULE h = GetModuleHandleA("G2NEXT.DLL");
        DWORD n = h ? GetModuleFileNameA(h, p, sizeof p) : 0;
        rt_s("# next ");
        rt_s(n ? p : "G2NEXT.DLL (not loaded?)");
        rt_commit();
    }
#endif
}

static void g2_hex_line(const rt_u8 *p, rt_u32 n, const char *note)
{
    rt_u32 i;
    if (!p) {
        rt_s(".hex null");
        rt_commit();
        return;
    }
    rt_s(".hex ");
    for (i = 0; i < n; i++)
        rt_xn(p[i], 2);
    rt_s(" n=");
    rt_u(n);
    if (note) {
        rt_c(' ');
        rt_s(note);
    }
    rt_commit();
}

static void g2_skip(const char *what)
{
    rt_s(".md5 skipped ");
    rt_s(what);
    rt_commit();
}

/* the md5 of every level from large to small, packed, as grTexDownloadMipMap and
   guTexDownloadMipMap read them */
static void g2_mip_md5(const void *data, rt_u32 small, rt_u32 large, rt_u32 aspect, rt_u32 fmt)
{
    rt_u32 lod, total = 0, w, h, bpp;
    char note[64];
    if (!data) {
        g2_skip("null data");
        return;
    }
    if (small > 8 || large > small) {
        g2_skip("bad lod range");
        return;
    }
    for (lod = large; lod <= small; lod++) {
        if (!g2_dims(lod, aspect, fmt, &w, &h, &bpp)) {
            g2_skip("bad aspect or format");
            return;
        }
        total += w * h * bpp;
    }
    wsprintfA(note, "mip lods=%u-%u aspect=%u fmt=%u", large, small, aspect, fmt);
    rt_hash_line(data, total, note);
}

static void g2_level_md5(const void *data, rt_u32 lod, rt_u32 aspect, rt_u32 fmt, int t, int max_t)
{
    rt_u32 w, h, bpp, rows;
    char note[64];
    if (!g2_dims(lod, aspect, fmt, &w, &h, &bpp)) {
        g2_skip("bad lod, aspect or format");
        return;
    }
    if (t < 0) {                 /* a whole level */
        t = 0;
        max_t = (int)h - 1;
    }
    if (max_t < t) {
        g2_skip("no rows");
        return;
    }
    rows = (rt_u32)(max_t - t + 1);
    wsprintfA(note, "lod=%u %ux%ux%u rows=%d-%d", lod, w, h, bpp, t, max_t);
    rt_hash_line(data, rows * w * bpp, note);
}

static void g2_table_md5(rt_u32 type, const rt_u8 *data, int start, int end, int partial)
{
    char note[48];
    if (type == 2) {             /* GR_TEXTABLE_PALETTE: 256 ARGB entries */
        if (!partial) {
            start = 0;
            end = 255;
        }
        if (start < 0 || end > 255 || end < start) {
            g2_skip("bad palette range");
            return;
        }
        wsprintfA(note, "pal %d-%d", start, end);
        rt_hash_line(data ? data + 4 * start : 0, 4u * (rt_u32)(end - start + 1), note);
    } else if (type <= 1) {      /* GR_TEXTABLE_NCC0/1: a GuNccTable, 112 bytes */
        rt_hash_line(data, 112, "ncc");
    } else {
        g2_skip("unknown table type");
    }
}

/* an LFB region a call names: the Voodoo 2 has at most 1024x768 pixels (2048 with a stride);
   anything larger is not hashed - a wrong argument must not make the recorder read the whole
   address space */
static int g2_region(rt_u32 w, rt_u32 h)
{
    if (w <= 2048 && h <= 2048)
        return 1;
    g2_skip("region larger than 2048x2048");
    return 0;
}

static rt_u32 g2_lfb_bpp(rt_u32 fmt)
{
    if (fmt == 4 || fmt == 5)    /* GR_LFB_SRC_FMT_888, 8888 */
        return 4;
    if (fmt <= 2 || (fmt >= 0xc && fmt <= 0xf))
        return 2;
    return 0;                    /* RLE16 and unknown: not sized */
}

static void tool_pre(rt_u32 idx, const rt_u32 *a)
{
    switch (idx) {
    case I_grGlideInit:
        rt_env_dump("grGlideInit");
        break;
    case I_grSstWinOpen:
        rt_env_dump("grSstWinOpen");
        break;
    case I_grTexDownloadMipMap: {
        const rt_u32 *ti = (const rt_u32 *)a[3];
        if (ti)
            g2_mip_md5((const void *)ti[4], ti[0], ti[1], ti[2], ti[3]);
        break;
    }
    case I_grTexDownloadMipMapLevel:
        g2_level_md5((const void *)a[7], a[2], a[4], a[5], -1, -1);
        break;
    case I_grTexDownloadMipMapLevelPartial:
        g2_level_md5((const void *)a[7], a[2], a[4], a[5], (int)a[8], (int)a[9]);
        break;
    case I_grTexDownloadTable:
        g2_table_md5(a[1], (const rt_u8 *)a[2], 0, 0, 0);
        break;
    case I_grTexDownloadTablePartial:
        g2_table_md5(a[1], (const rt_u8 *)a[2], (int)a[3], (int)a[4], 1);
        break;
    case I_grFogTable:
        g2_hex_line((const rt_u8 *)a[0], 64, "fog");
        break;
    case I_grGlideSetState:
        rt_hash_line((const void *)a[0], 312, "state");
        break;
    case I_grLfbWriteRegion: {
        rt_u32 bpp = g2_lfb_bpp(a[3]);
        char note[48];
        if (!bpp) {
            g2_skip("lfb source format not sized");
            break;
        }
        if (!g2_region(a[4], a[5]))
            break;
        wsprintfA(note, "lfbw %ux%ux%u", a[4], a[5], bpp);
        rt_hash_rows((const void *)a[7], a[4] * bpp, a[5], (int)a[6], note);
        break;
    }
    case I_guFbWriteRegion:
        if (g2_region(a[2], a[3]))
            rt_hash_rows((const void *)a[4], a[2] * 2u, a[3], (int)a[5], "fbw");
        break;
    case I_guTexDownloadMipMap:
        if (a[0] < G2_MMIDS && g2_mm[a[0]].valid)
            g2_mip_md5((const void *)a[1], g2_mm[a[0]].small, g2_mm[a[0]].large,
                       g2_mm[a[0]].aspect, g2_mm[a[0]].fmt);
        else
            g2_skip("mmid not allocated in this log");
        break;
    case I_guTexDownloadMipMapLevel:
        if (a[0] < G2_MMIDS && g2_mm[a[0]].valid && a[2])
            g2_level_md5(*(const void *const *)a[2], a[1], g2_mm[a[0]].aspect, g2_mm[a[0]].fmt, -1, -1);
        else
            g2_skip("mmid not allocated in this log");
        break;
#ifdef G2REC_FAKE
    case I_grLfbUnlock:          /* fake mode: what the caller wrote into our buffer */
        if (fk_locked && (fk_lock_type & 1) && fk_lfb)
            rt_hash_rows(fk_lfb, fk_w * fk_lock_bpp, fk_h, (int)fk_lock_stride, "lfb written");
        break;
#endif
    default:
        break;
    }
}

static void g2_swap_line(rt_u32 interval)
{
    LARGE_INTEGER q;
    QueryPerformanceCounter(&q);
    rt_s("@swap ");
    rt_u(rt_frame);
    rt_s(" interval=");
    rt_i(interval);
    rt_s(" tick=");
    rt_u(g2_swap_tick);
    rt_s(" qpc=");
    rt_xn((rt_u32)g2_swap_q.HighPart, 8);
    rt_xn(g2_swap_q.LowPart, 8);
    rt_s(" qpcx=");
    rt_xn((rt_u32)q.HighPart, 8);
    rt_xn(q.LowPart, 8);
    rt_s(" cw=");
    rt_xn(g2_swap_cw, 4);
    rt_s(" calls=");
    rt_u(rt_calls_frame);
    rt_commit();
}

static void g2_hw_line(const rt_u32 *hw)
{
    rt_u32 i, k;
    if (!hw)
        return;
    rt_s(".out num_sst=");
    rt_i(hw[0]);
    for (i = 0; i < hw[0] && i < 4; i++) {
        const rt_u32 *e = hw + 1 + 9 * i;        /* 36 bytes per board */
        rt_s(" sst");
        rt_u(i);
        rt_s(":type=");
        rt_u(e[0]);
        if (e[0] == 0 || e[0] == 3) {            /* Voodoo Graphics, Voodoo 2: VoodooConfig */
            rt_s(",fbRam=");
            rt_u(e[1]);
            rt_s(",fbiRev=");
            rt_u(e[2]);
            rt_s(",nTexelfx=");
            rt_u(e[3]);
            rt_s(",sli=");
            rt_u(e[4]);
            rt_s(",tmu0=");
            rt_u(e[5]);
            rt_c('/');
            rt_u(e[6]);
            rt_s(",tmu1=");
            rt_u(e[7]);
            rt_c('/');
            rt_u(e[8]);
        } else {
            for (k = 1; k < 9; k++) {
                rt_c(',');
                rt_x(e[k]);
            }
        }
    }
    rt_commit();
}

static rt_u32 tool_post(rt_u32 idx, rt_u32 eax, const rt_u32 *a, rt_u32 edx, int logged)
{
    const rt_fn *f = &rt_fns[idx];
    (void)edx;
    if (idx == I_grBufferSwap) {
        if (rt_on)
            g2_swap_line(a[0]);
        rt_frame_advance();
        rt_flush();
        return eax;
    }
    /* the gu texture manager's sizes are followed whether or not the call is logged */
    if (idx == I_guTexAllocateMemory && eax < G2_MMIDS) {
        g2_mm[eax].valid = 1;
        g2_mm[eax].small = (rt_u8)a[6];
        g2_mm[eax].large = (rt_u8)a[7];
        g2_mm[eax].aspect = (rt_u8)a[8];
        g2_mm[eax].fmt = (rt_u8)a[4];
    } else if (idx == I_guTexChangeAttributes && eax && a[0] < G2_MMIDS) {
        g2_mm[a[0]].valid = 1;
        g2_mm[a[0]].small = (rt_u8)a[5];
        g2_mm[a[0]].large = (rt_u8)a[6];
        g2_mm[a[0]].aspect = (rt_u8)a[7];
        g2_mm[a[0]].fmt = (rt_u8)a[3];
    }
    if (logged) {
        if (f->ret != R_VOID && f->ret != R_F)
            rt_ret_line(f->ret, eax);
        switch (idx) {
        case I_grSstQueryHardware:
        case I_grSstQueryBoards:
            if (eax)
                g2_hw_line((const rt_u32 *)a[0]);
            break;
        case I_grSstPerfStats:
            if (a[0]) {
                const rt_u32 *s = (const rt_u32 *)a[0];
                rt_s(".out pixelsIn=");
                rt_u(s[0]);
                rt_s(" chromaFail=");
                rt_u(s[1]);
                rt_s(" zFuncFail=");
                rt_u(s[2]);
                rt_s(" aFuncFail=");
                rt_u(s[3]);
                rt_s(" pixelsOut=");
                rt_u(s[4]);
                rt_commit();
            }
            break;
        case I_grTriStats:
            rt_s(".out processed=");
            rt_u(a[0] ? *(const rt_u32 *)a[0] : 0);
            rt_s(" drawn=");
            rt_u(a[1] ? *(const rt_u32 *)a[1] : 0);
            rt_commit();
            break;
        case I_grGlideGetVersion:
            rt_s(".out ");
            rt_str((const char *)a[0]);
            rt_commit();
            break;
        case I_grGlideGetState:
            rt_hash_line((const void *)a[0], 312, "state");
            break;
        case I_guFogGenerateExp:
        case I_guFogGenerateExp2:
        case I_guFogGenerateLinear:
            g2_hex_line((const rt_u8 *)a[0], 64, "fog");
            break;
        case I_grLfbLock:
            if (eax && a[5]) {
                const rt_u32 *in = (const rt_u32 *)a[5];
                rt_s(".out ptr=p:");
                rt_xn(in[1], 8);
                rt_s(" stride=");
                rt_u(in[2]);
                rt_s(" mode=");
                rt_u(in[3]);
                rt_s(" origin=");
                rt_u(in[4]);
                rt_commit();
            }
            break;
        case I_grLfbReadRegion:
            if (eax && g2_region(a[3], a[4]))
                rt_hash_rows((const void *)a[6], a[3] * 2u, a[4], (int)a[5], "lfbr");
            break;
        case I_guFbReadRegion:
            if (g2_region(a[2], a[3]))
                rt_hash_rows((const void *)a[4], a[2] * 2u, a[3], (int)a[5], "fbr");
            break;
        default:
            break;
        }
    }
    if (idx == I_grGlideShutdown)
        rt_summary("grGlideShutdown");
    return eax;
}
