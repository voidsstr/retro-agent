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
 * register write is the one it always was. The bits are ARMED only while no
 * Direct3D context is open and no Glide program holds the board
 * (VCR_LABR_BUSY), so a run's buffers keep one layout from its first draw to
 * its last; off is always taken.
 *
 * What it does not make right, and says so: the CPU (Lock, the HEL), the 2D
 * engine (Blt, a windowed Present) and the video processor (the flip) see
 * video memory LINEARLY. A tiled colour buffer shows scrambled on the monitor
 * and in a screenshot - the fill numbers are the 3D engine's and stand - and
 * a Lock, a Blt or a depth fill over a tiled buffer is logged as a warning
 * (VcrDdLabCpu), the first of each kind, every one counted. A colour target
 * that is a texture is never tiled (vcr_tiled_decide): the TMU samples it and
 * TEXBLT copies it linearly.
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
 * mode set's new layout is not judged by the old one's offsets. A buffer
 * leaves when its surface is destroyed (VcrDdLabForget, Dd_DestroySurface):
 * DirectDraw hands that memory out again only after it, so a later surface
 * there is never taken for a tiled one. With every slot taken the oldest
 * goes, and `untracked` says the warnings may be short. */
#define LAB_REGIONS 16
static struct { VCR_PDEV *pd; ULONG off, bytes, seq; } g_lab_rgn[LAB_REGIONS];
static ULONG g_lab_seq;

/* the Direct3D contexts open now: a change of the bits waits for none */
#ifdef VCR_HAVE_DDI
#define LAB_CONTEXTS()  VcrDdD3dContexts()
#else
#define LAB_CONTEXTS()  0u          /* DirectDraw compiled out: no context can exist */
#endif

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
    memset(g_lab_rgn, 0, sizeof g_lab_rgn);
    g_lab_seq = 0;
    lab_log(after ? VCR_LV_WARN : VCR_LV_INFO, VCR_LABE_BITS, before, after,
            "lab: bits %x -> %x (%s) by pid %u - measurement only, a reboot clears it",
            before, after, bits_name(after), (ULONG)(ULONG_PTR)EngGetCurrentProcessId());
}

static ULONG lab_regions(void)
{
    ULONG i, n = 0;
    for (i = 0; i < LAB_REGIONS; i++)
        n += g_lab_rgn[i].pd != NULL;
    return n;
}

ULONG VcrDdLabEscape(VCR_PDEV *pd, ULONG cjIn, PVOID pvIn, ULONG cjOut, PVOID pvOut)
{
    vcr_lab_req rq;
    vcr_lab_res *rs = (vcr_lab_res *)pvOut;
    ULONG before = g_vcr_lab, result = VCR_LABR_OK, after, contexts = LAB_CONTEXTS();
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
        /* a run keeps the layout its buffers started in: arming waits until
         * no Direct3D context is open and no Glide program holds the board.
         * Off is always taken - it is the way out short of a reboot */
        if (after != before && after && (contexts || pd->exclusive_pid))
            result = VCR_LABR_BUSY;
        else if (after != before)
            lab_set(before, after);
    }
    memcpy(rs, &g_lab, sizeof *rs);
    rs->size = sizeof *rs;
    rs->result = result;
    rs->bits = g_vcr_lab;
    rs->before = before;
    rs->changes = g_lab_changes;
    rs->writes_tiled = g_vcr_lab_writes;
    rs->regions = lab_regions();
    rs->contexts = contexts;
    rs->owner_pid = pd->exclusive_pid;
    return sizeof *rs;
}

static void lab_region(VCR_PDEV *pd, ULONG off, ULONG bytes)
{
    ULONG i, slot = LAB_REGIONS;
    for (i = 0; i < LAB_REGIONS; i++) {
        if (g_lab_rgn[i].pd == pd && g_lab_rgn[i].off == off) {
            if (bytes > g_lab_rgn[i].bytes)
                g_lab_rgn[i].bytes = bytes;     /* the same buffer, drawn for more rows */
            return;
        }
        if (slot == LAB_REGIONS && !g_lab_rgn[i].pd)
            slot = i;
    }
    if (slot == LAB_REGIONS) {
        /* every slot taken: the oldest goes, and the warnings may miss it */
        for (i = slot = 0; i < LAB_REGIONS; i++)
            if (g_lab_rgn[i].seq < g_lab_rgn[slot].seq)
                slot = i;
        g_lab.untracked++;
    }
    g_lab_rgn[slot].pd = pd;
    g_lab_rgn[slot].off = off;
    g_lab_rgn[slot].bytes = bytes;
    g_lab_rgn[slot].seq = ++g_lab_seq;
}

/* a surface of `pd` based at `off` is destroyed (Dd_DestroySurface): its
 * memory is no longer a buffer the lab tiled */
void VcrDdLabForget(VCR_PDEV *pd, ULONG off)
{
    ULONG i;
    if (!g_vcr_lab)
        return;
    for (i = 0; i < LAB_REGIONS; i++)
        if (g_lab_rgn[i].pd == pd && g_lab_rgn[i].off == off)
            memset(&g_lab_rgn[i], 0, sizeof g_lab_rgn[i]);
}

/* how many bytes from a colour buffer's base the lab KNOWS are its own: at
 * the desktop's place - which a flip chain's buffers take turns occupying -
 * the desktop's own pages (vcr_tiled_desk_room: on every layout, never the
 * video memory past them); any other buffer is a heap block of pitch x rows
 * and nothing past it is known */
static ULONG rt_room(VCR_PDEV *pd, const vcr3d_target *t)
{
    ULONG desk = (ULONG)(pd->pjScreen - (PUCHAR)pd->pvRamBase);
    if (t->rt_off != desk)
        return t->rt_pitch * t->height;
    return vcr_tiled_desk_room(desk, (ULONG)pd->lDelta * pd->cy, pd->cjVram);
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

void VcrDdLabTarget(VCR_PDEV *pd, struct vcr3d_target *t, ULONG rt_texture, ULONG z_alloc,
                    ULONG ctx, ULONG *lab, ULONG nlab)
{
    vcr_tiled_target d;
    char cs[40], zs[40];        /* "refused: " and the longest vcr_tiled_why fit */
    ULONG bits = g_vcr_lab, i, z_key, cc, zc;
    if (!bits)
        return;                         /* off: both words stay 0 - linear, today's writes */
    vcr_tiled_decide(pd->napalm, (bits & VCR_LAB_TILED_RT) != 0, (bits & VCR_LAB_TILED_Z) != 0,
                     t->rt_off, t->rt_pitch, rt_room(pd, t), rt_texture, t->z_on, t->z_off,
                     t->z_pitch, z_alloc, t->height, &d);
    t->col_word = d.col_word;
    t->aux_word = d.aux_word;
    if (d.col_word)
        lab_region(pd, t->rt_off, vcr_tiled_footprint(t->rt_pitch, t->height));
    if (d.aux_word)
        lab_region(pd, t->z_off, vcr_tiled_footprint(t->z_pitch, t->height));
    /* the log and the counters: once per context and target (a flip chain is
     * two or three targets). A record with no room for this target stops its
     * line and its counts, never the lab - and `untracked` says so */
    if (nlab < 4) {
        g_lab.untracked++;
        return;
    }
    if (lab[0] != g_lab_gen) {
        lab[0] = g_lab_gen;
        lab[1] = 0;
    }
    z_key = t->z_on ? t->z_off : 0xffffffffu;   /* offset 0 is a place (vcrdd_3d.h) */
    for (i = 0; i < lab[1]; i++)
        if (lab[2 + 2 * i] == t->rt_off && lab[3 + 2 * i] == z_key)
            return;
    if (2 + 2 * (lab[1] + 1) > nlab) {
        g_lab.untracked++;
        return;
    }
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

/* The CPU or the 2D engine is about to touch [off, off + bytes) of video
 * memory (vcrdd_ddraw.c lab_cpu: a Lock, a Blt, a depth fill - VCR_LABW_*).
 * Nothing tiled there: nothing to say. Otherwise it sees tiled bytes
 * LINEARLY: a warning - the first of each kind logged, every one counted,
 * because it disqualifies the run's pictures. One exception is counted apart
 * (whole_fills): `uniform` - a fill of ONE value over every byte of [off, off
 * + bytes) - with every tiled buffer it touches lying wholly inside those
 * bytes. Each such buffer then holds that value in every byte, and a tiled
 * reader reads it back exactly as a linear one. A buffer the lab accepted
 * with a part tile row reaches past its rows (vcr_tiled.h), so a fill of the
 * rows alone is a warning. */
void VcrDdLabCpu(VCR_PDEV *pd, ULONG kind, ULONG off, ULONG bytes, ULONG uniform)
{
    static const char *const what[VCR_LABW_COUNT] = { "?", "Lock", "depth fill", "Blt" };
    ULONG i, hit = 0, inside = 1;
    if (!g_vcr_lab || !kind || kind >= VCR_LABW_COUNT || !bytes)
        return;
    for (i = 0; i < LAB_REGIONS; i++) {
        ULONG ro = g_lab_rgn[i].off, rb = g_lab_rgn[i].bytes;
        if (g_lab_rgn[i].pd != pd || off >= ro + rb || ro >= off + bytes)
            continue;                   /* a free slot, another PDEV's, or apart */
        hit = 1;
        if (ro < off || ro + rb > off + bytes)
            inside = 0;                 /* part of this tiled buffer is not written */
    }
    if (!hit)
        return;
    if (uniform && inside) {
        if (++g_lab.whole_fills == 1)
            lab_log(VCR_LV_INFO, VCR_LABE_CPU | (kind << 8) | (1u << 16), off, bytes,
                    "lab: %s of one value over all of TILED %x, %u B: same bytes either way",
                    what[kind], off, bytes);
        return;
    }
    if (++g_lab.warn[kind] == 1)
        lab_log(VCR_LV_WARN, VCR_LABE_CPU | (kind << 8), off, bytes,
                "lab: %s on TILED %x, %u B: sees it LINEAR - wrong pixels", what[kind], off,
                bytes);
}
