/*
 * vcr_prof.h - Direct3D frame profile counters: where the kernel time of a
 * frame goes (Diag\D3DFeat bit 1, VCR_D3DFEAT_PROF; off unless armed).
 *
 * Why (2026-12-07, .124): System Shock 2's game thread spent 77 % of its time
 * in KERNEL mode - inside this driver - and 17 % in the game itself (wmic
 * Win32_Thread over 20 s in a level at ~33 fps; 16.1 h kernel against 3.3 h
 * user over the 20 h the title had been open). The counters split that time:
 *   room   waiting for room in chip 0's 31-entry PCI FIFO (VcrDdRoom), the
 *          status reads included - the CPU waiting for the chip to drain;
 *          with the command FIFO armed (Diag\D3DCmdFifo, G47) also the
 *          read-pointer polls for room in the ring and the arm's register
 *          reads (display/vcrdd_cmdfifo.c cf_prof): the same CPU-waits-for-
 *          the-chip time, so the ring path never reads as a free one;
 *   sync   waiting for the engine to go idle (VcrDd2dSync, the calls that
 *          found work queued), and the ring's drain inside a disarm
 *          (VcrDdCfDisarm with work queued - reached without VcrDd2dSync);
 *   copy   the tiled shadows' resolve/unresolve copies (vcrdd_trt.c copy(),
 *          its two syncs included);
 *   lock   DirectDraw Lock (Dd_Lock, a resolve copy and the sync included);
 *   flip   DirectDraw Flip (Dd_Flip, every call: a WASSTILLDRAWING answer the
 *          runtime retries counts as a call and as `busy`);
 *   dp2    the Direct3D calls (D3d_DrawPrimitives2 and D3d_Clear2, whole).
 * Each counter is INCLUSIVE of what it calls: a sync inside a Lock counts in
 * sync and in lock, a FIFO wait inside a DP2 call in room and in dp2 (and a
 * ring wait for room while a drain sends the last staged writes in room and
 * in sync). The window is the time between two accepted flips, so window -
 * (dp2 + lock + flip + the other DirectDraw calls) is what the game and the
 * D3D runtime spent in user mode.
 *
 * LOG-ONLY: the counters read the CPU's time-stamp counter (rdtsc) and add.
 * They write no register, read no extra status and change no decision. Every
 * caller tests pd->prof_on first, so unarmed (the default) nothing is read.
 * The time unit is the KILOCYCLE OF 1024 CYCLES ("kc"): a shift, so the
 * kernel build needs no 64-bit division (ms = kc * 1024 / MHz / 1000; .124's
 * Athlon XP runs 2004 MHz, so 1 kc = 0.511 us). On .124 the TSC rate is
 * constant (no Cool'n'Quiet on a Socket A Athlon XP).
 *
 * Win32-free: tests/native/test_vcr_kmd_prof.c compiles this header.
 */
#ifndef VCR_PROF_H
#define VCR_PROF_H

typedef unsigned long long vcr_cyc;

/* one report per this many accepted flips: at ~33 fps about every 8 s, five
 * ring lines each - a 60 s SS2 arm logs 7 reports, well inside the ring */
#define VCR_PROF_FRAMES     256u
#define VCR_PROF_KC_SHIFT   10u         /* 1 kc = 1024 cycles */

enum {
    VCR_PROF_DP2 = 0,       /* D3d_DrawPrimitives2 + D3d_Clear2 */
    VCR_PROF_ROOM,          /* VcrDdRoom; the ring's room waits and arm reads */
    VCR_PROF_SYNC,          /* VcrDd2dSync with work queued; a disarm's drain */
    VCR_PROF_LOCK,          /* Dd_Lock */
    VCR_PROF_COPY,          /* a tiled shadow's resolve or unresolve */
    VCR_PROF_FLIP,          /* Dd_Flip, every call */
    VCR_PROF_N
};

typedef struct vcr_prof_ctr {
    unsigned long n;
    vcr_cyc       cyc;
} vcr_prof_ctr;

typedef struct vcr_prof {
    vcr_cyc       t0;           /* the accepted flip that began the window; 0 = none yet */
    unsigned long frames;       /* accepted flips since t0 */
    unsigned long room_reads;   /* status reads VcrDdRoom made; the ring's reads in room */
    unsigned long flip_busy;    /* Flip calls answered WASSTILLDRAWING */
    unsigned long tris;         /* triangles sent to the setup unit */
    vcr_prof_ctr  c[VCR_PROF_N];
} vcr_prof;

typedef struct vcr_prof_report {
    unsigned long frames, window_kc, room_reads, flip_busy, tris;
    unsigned long n[VCR_PROF_N], kc[VCR_PROF_N];
} vcr_prof_report;

static inline vcr_cyc vcr_rdtsc(void)
{
#if defined(__GNUC__) && (defined(__i386__) || defined(__x86_64__))
    unsigned int lo, hi;
    __asm__ __volatile__("rdtsc" : "=a"(lo), "=d"(hi));
    return ((vcr_cyc)hi << 32) | lo;
#else
    return 0;
#endif
}

/* kc, saturated at 32 bits (unsigned long is 32 bits in the kernel build):
 * 2^32 kc is 36 minutes at 2 GHz, far past a 256-flip window, but a window
 * held open without flips must read "huge", never wrap to small */
static inline unsigned long vcr_prof_kc(vcr_cyc cyc)
{
    vcr_cyc kc = cyc >> VCR_PROF_KC_SHIFT;
    return kc > 0xffffffffull ? 0xfffffffful : (unsigned long)kc;
}

/* the counters to zero and a new window from `now` (explicit stores, no
 * memset: the header is used in kernel mode) */
static inline void vcr_prof_restart(vcr_prof *p, vcr_cyc now)
{
    unsigned k;
    p->t0 = now;
    p->frames = p->room_reads = p->flip_busy = p->tris = 0;
    for (k = 0; k < VCR_PROF_N; k++) {
        p->c[k].n = 0;
        p->c[k].cyc = 0;
    }
}

/* back to "no window yet" (a context ended, a mode left the screen): the next
 * accepted flip starts a fresh one, so a gap between two sessions is never
 * reported as one long frame */
static inline void vcr_prof_stop(vcr_prof *p)
{
    vcr_prof_restart(p, 0);
}

static inline void vcr_prof_add(vcr_prof *p, unsigned k, vcr_cyc cyc)
{
    if (k < VCR_PROF_N) {
        p->c[k].n++;
        p->c[k].cyc += cyc;
    }
}

/* a flip was accepted at `now`. The first one only opens the window (what ran
 * before it belongs to no measured frame); each later one closes a frame.
 * 1 = the window holds VCR_PROF_FRAMES frames: report, then restart at `now` */
static inline int vcr_prof_frame(vcr_prof *p, vcr_cyc now)
{
    if (!p->t0) {
        vcr_prof_restart(p, now ? now : 1);
        return 0;
    }
    p->frames++;
    return p->frames >= VCR_PROF_FRAMES;
}

/* the window ending at `now`, in kc. A window that never opened, or a clock
 * that went backwards, reports 0 frames - and the caller logs nothing */
static inline void vcr_prof_report_of(const vcr_prof *p, vcr_cyc now, vcr_prof_report *r)
{
    unsigned k;
    int ok = p->t0 && now >= p->t0;
    r->frames = ok ? p->frames : 0;
    r->window_kc = ok ? vcr_prof_kc(now - p->t0) : 0;
    r->room_reads = p->room_reads;
    r->flip_busy = p->flip_busy;
    r->tris = p->tris;
    for (k = 0; k < VCR_PROF_N; k++) {
        r->n[k] = p->c[k].n;
        r->kc[k] = vcr_prof_kc(p->c[k].cyc);
    }
}

#endif /* VCR_PROF_H */
