/*
 * vcrdd_lab.c - the tiled buffer lab. MEASUREMENT ONLY, never a product path.
 *
 * One chip of the V5 6000 fills 0.236-0.955 px/clk under our Direct3D HAL and
 * 1.89-1.98 under Glide on the same chip (evidence/ss2_1204); Glide renders
 * into TILED colour and aux buffers, the HAL into linear ones. This lets an
 * operator A/B exactly that on silicon, between d3dprobe runs, with no
 * reboot: `vcrctl lab set 1` (the Z tiled), `set 3` (the Z and the colour
 * buffer), `set 0` (off again). The rules are include/vcr_tiled.h's; the ABI
 * (VCR_ESC_LAB, VCR_LAB_*, event 514 'what' 24) is include/vcr_ioctl.h's.
 *
 * Off by default and RAM only: g_vcr_lab is 0 when the DLL loads, nothing is
 * read from or written to the registry, so a reboot clears it (a mode set
 * does not: the PDEV is re-created, this global is not). VSA-100 only. With
 * the bits 0 every hook in the HAL returns at its first test and every
 * register write is the one it always was.
 *
 * What it does not make right, and says so: the CPU (Lock, the HEL), the 2D
 * engine (Blt, a windowed Present) and the video processor (the flip) see
 * video memory LINEARLY. A tiled colour buffer shows scrambled on the monitor
 * and in a screenshot - the fill numbers are the 3D engine's and stand - and
 * a Lock, a Blt or a depth fill over a tiled buffer is logged as a warning
 * (VcrDdLabCpu), the first of each kind, the rest counted.
 */
#include "vcrdd.h"
#include "vcrdd_3d.h"
#include "../include/vcr_tiled.h"

ULONG g_vcr_lab;                    /* VCR_LAB_* bits: 0 at load, RAM only */
ULONG g_vcr_lab_writes;             /* target writes that carried a tiled word (vcrdd_3d.c) */
static ULONG g_lab_gen;             /* moved at every change: each context logs its targets again */
static ULONG g_lab_changes;         /* changes since the DLL loaded */
static vcr_lab_res g_lab;           /* the counters since the last change */

/* the buffers the lab made tiled, for the CPU/2D warnings: per PDEV, so a
 * mode set's new layout is not judged by the old one's offsets */
#define LAB_REGIONS 8
static struct { VCR_PDEV *pd; ULONG off, bytes; } g_lab_rgn[LAB_REGIONS];
static ULONG g_lab_nrgn, g_lab_next;

/* the one 514/24 call site: every lab line goes through here */
static void lab_log(ULONG lv, ULONG b, ULONG c, ULONG d, const char *fmt, ...)
{
    char msg[VCR_LOG_MSG_LEN];
    va_list ap;
    va_start(ap, fmt);
    vcr_vsnprintf(msg, sizeof msg, fmt, ap);
    va_end(ap);
    VcrDd(lv, VCR_EV_DD_ENGINE, VCR_DDE_LAB, b, c, d, "%s", msg);
}

static const char *bits_name(ULONG bits)
{
    switch (bits & VCR_LAB_MASK) {
    case 0:                                     return "off - linear";
    case VCR_LAB_TILED_Z:                       return "TILED Z";
    case VCR_LAB_TILED_RT:                      return "TILED colour";
    }
    return "TILED Z + colour";
}

static void lab_set(ULONG before, ULONG after)
{
    g_vcr_lab = after;
    g_lab_gen++;
    g_lab_changes++;
    memset(&g_lab, 0, sizeof g_lab);    /* one read after a run says what that run did */
    g_vcr_lab_writes = 0;
    g_lab_nrgn = g_lab_next = 0;
    lab_log(after ? VCR_LV_WARN : VCR_LV_INFO, VCR_LABE_BITS, before, after,
            "lab: bits %x -> %x (%s) by pid %u - measurement only, a reboot clears it",
            before, after, bits_name(after), (ULONG)(ULONG_PTR)EngGetCurrentProcessId());
}

ULONG VcrDdLabEscape(VCR_PDEV *pd, ULONG cjIn, PVOID pvIn, ULONG cjOut, PVOID pvOut)
{
    vcr_lab_req rq;
    vcr_lab_res *rs = (vcr_lab_res *)pvOut;
    ULONG before = g_vcr_lab, result = VCR_LABR_OK, after;
    if (!pvOut || cjOut < sizeof *rs)
        return 0;                       /* nowhere to answer: refused */
    memset(&rq, 0, sizeof rq);
    if (!pvIn || cjIn < sizeof rq)
        result = VCR_LABR_BAD_SIZE;
    else {
        memcpy(&rq, pvIn, sizeof rq);
        if (rq.size != sizeof rq)
            result = VCR_LABR_BAD_SIZE;
        else if (rq.mask & ~VCR_LAB_MASK)
            result = VCR_LABR_BAD_MASK;
        else if (rq.value & ~rq.mask)
            result = VCR_LABR_BAD_VALUE;
        else if (rq.reserved)
            result = VCR_LABR_BAD_RESERVED;
        else if (!pd->napalm)
            result = VCR_LABR_NOT_VSA100;   /* a Banshee/Voodoo3 or the VM: never armed */
    }
    if (result == VCR_LABR_OK) {
        after = (before & ~rq.mask) | rq.value;
        if (after != before)
            lab_set(before, after);
    }
    memcpy(rs, &g_lab, sizeof *rs);
    rs->size = sizeof *rs;
    rs->result = result;
    rs->bits = g_vcr_lab;
    rs->before = before;
    rs->changes = g_lab_changes;
    rs->writes_tiled = g_vcr_lab_writes;
    rs->regions = g_lab_nrgn;
    return sizeof *rs;
}

static void lab_region(VCR_PDEV *pd, ULONG off, ULONG bytes)
{
    ULONG i;
    for (i = 0; i < g_lab_nrgn; i++)
        if (g_lab_rgn[i].pd == pd && g_lab_rgn[i].off == off) {
            g_lab_rgn[i].bytes = bytes;
            return;
        }
    i = g_lab_nrgn < LAB_REGIONS ? g_lab_nrgn++ : g_lab_next++ % LAB_REGIONS;
    g_lab_rgn[i].pd = pd;
    g_lab_rgn[i].off = off;
    g_lab_rgn[i].bytes = bytes;
}

/* how many bytes from a colour buffer's base the lab KNOWS are its own: the
 * desktop's memory - which a flip chain's buffers take turns being - runs to
 * the end of video memory, or to the heap where the heap lies above it (the
 * VM layout, vcr_ddheap.h); any other buffer is a heap block of pitch x rows
 * and nothing past it is known */
static ULONG rt_room(VCR_PDEV *pd, const vcr3d_target *t)
{
    ULONG desk = (ULONG)(pd->pjScreen - (PUCHAR)pd->pvRamBase);
    vcr_u32 hs, he;
    if (t->rt_off != desk || desk >= pd->cjVram)
        return t->rt_pitch * t->height;
    vcr_dd_heap_range(desk, (vcr_u32)pd->lDelta * pd->cy, pd->cjVram,
                      pd->dd_heap_floor ? VCR_DD_HEAP_FLOOR : 0, &hs, &he);
    return (hs > desk ? hs : pd->cjVram) - desk;
}

/* one buffer's outcome: its VCR_LABT_* code, and a few words for the line */
static ULONG outcome(char *s, ULONG n, ULONG asked, ULONG word, ULONG why, ULONG off)
{
    if (!asked) {
        vcr_snprintf(s, n, "linear");
        return VCR_LABT_LINEAR;
    }
    if (word) {
        vcr_snprintf(s, n, "TILED %ut pg %s", word & VCR_TILE_STRIDE_MAX,
                     (off >> 12) & 1 ? "odd" : "even");
        return VCR_LABT_TILED;
    }
    vcr_snprintf(s, n, "refused: %s", vcr_tiled_why(why));
    return VCR_LABT_REFUSED | why;
}

void VcrDdLabTarget(VCR_PDEV *pd, struct vcr3d_target *t, ULONG z_alloc, ULONG ctx,
                    ULONG *lab, ULONG nlab)
{
    vcr_tiled_target d;
    char cs[32], zs[32];
    ULONG bits = g_vcr_lab, i, z_key, cc, zc;
    if (!bits)
        return;                         /* off: both words stay 0 - linear, today's writes */
    vcr_tiled_decide(pd->napalm, (bits & VCR_LAB_TILED_RT) != 0, (bits & VCR_LAB_TILED_Z) != 0,
                     t->rt_off, t->rt_pitch, rt_room(pd, t), t->z_on, t->z_off, t->z_pitch,
                     z_alloc, t->height, &d);
    t->col_word = d.col_word;
    t->aux_word = d.aux_word;
    if (d.col_word)
        lab_region(pd, t->rt_off, vcr_tiled_footprint(t->rt_pitch, t->height));
    if (d.aux_word)
        lab_region(pd, t->z_off, vcr_tiled_footprint(t->z_pitch, t->height));
    /* the log and the counters: once per context and target (a flip chain is
     * two or three targets); a full record stops the lines, not the lab */
    if (nlab < 4)
        return;
    if (lab[0] != g_lab_gen) {
        lab[0] = g_lab_gen;
        lab[1] = 0;
    }
    z_key = t->z_on ? t->z_off : 0xffffffffu;   /* offset 0 is a place (vcrdd_3d.h) */
    for (i = 0; i < lab[1]; i++)
        if (lab[2 + 2 * i] == t->rt_off && lab[3 + 2 * i] == z_key)
            return;
    if (2 + 2 * (lab[1] + 1) > nlab)
        return;
    lab[2 + 2 * lab[1]] = t->rt_off;
    lab[3 + 2 * lab[1]] = z_key;
    lab[1]++;
    g_lab.targets++;
    g_lab.rt_tiled += d.col_word != 0;
    g_lab.rt_refused += d.col_asked && !d.col_word;
    g_lab.z_tiled += d.aux_word != 0;
    g_lab.z_refused += d.aux_asked && !d.aux_word;
    if (d.aux_asked && !d.aux_word) {
        g_lab.last_why = d.aux_why;
        g_lab.last_off = t->z_off;
        g_lab.last_pitch = t->z_pitch;
        g_lab.last_rows = t->height;
    }
    if (d.col_asked && !d.col_word) {
        g_lab.last_why = d.col_why;
        g_lab.last_off = t->rt_off;
        g_lab.last_pitch = t->rt_pitch;
        g_lab.last_rows = t->height;
    }
    cc = outcome(cs, sizeof cs, d.col_asked, d.col_word, d.col_why, t->rt_off);
    zc = outcome(zs, sizeof zs, d.aux_asked, d.aux_word, d.aux_why, t->z_off);
    lab_log((cc & VCR_LABT_REFUSED) || (zc & VCR_LABT_REFUSED) ? VCR_LV_WARN : VCR_LV_INFO,
            VCR_LABE_TARGET | (cc << 8) | (zc << 16) | (ctx << 24), t->rt_off, z_key,
            "lab ctx %u %ux%u: rt %x %s | z %x %s", ctx, t->width, t->height, t->rt_off, cs,
            t->z_on ? t->z_off : 0, t->z_on ? zs : "none");
}

void VcrDdLabCpu(VCR_PDEV *pd, ULONG kind, ULONG off, ULONG bytes, ULONG whole)
{
    static const char *const what[VCR_LABW_COUNT] = { "?", "Lock", "depth fill", "Blt" };
    ULONG i;
    if (!g_vcr_lab || !kind || kind >= VCR_LABW_COUNT)
        return;
    for (i = 0; i < g_lab_nrgn; i++)
        if (g_lab_rgn[i].pd == pd && off < g_lab_rgn[i].off + g_lab_rgn[i].bytes &&
            g_lab_rgn[i].off < off + bytes)
            break;
    if (i == g_lab_nrgn)
        return;
    if (++g_lab.warn[kind] == 1)
        lab_log(VCR_LV_WARN, VCR_LABE_CPU | (kind << 8) | (whole ? 1u << 16 : 0), off, bytes,
                "lab: %s on TILED %x, %u B: %s", what[kind], off, bytes,
                whole ? "whole surface, same bytes" : "sees it LINEAR - wrong pixels");
}
