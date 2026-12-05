/*
 * vcrmp_map.c - mapping the card into the process that asks (Glide).
 *
 * DrvEscape runs on the calling application's thread, and videoprt calls
 * HwStartIO synchronously on that thread, so VideoPortMapMemory with the
 * USER_MODE flag and the NtCurrentProcess() handle maps into the Glide
 * process itself. Each BAR piece is its OWN view: our Glide validates every
 * address it is given with VirtualQuery (AllocationBase must equal the
 * address), so sub-offsets of one big view would be refused.
 *
 * Processes are keyed by (pid, EPROCESS, create time): a pid alone is
 * recycled, and unmapping "the same pid's" old views inside a NEW process
 * would unmap whatever that process has at those addresses.
 */
#include "vcrmp.h"
#include "../include/vcr_fifoguard.h"   /* vcr_proc_verdict, VCR_PROC_* */

#define NT_CURRENT_PROCESS ((PVOID)(LONG_PTR)-1)

/* ---- is the owner still alive? (the stale command FIFO guard, G01) ----------------
 * A Glide program that is killed, or that closes without UNMAP_GLIDE, leaves
 * its slot naming it after its views died with it. The guard (vcrmp_hw.c
 * VcrFifoGuard) may turn an enabled command FIFO off only when no LIVE
 * process holds a mapping, so each slot's process is looked up again by its
 * pid - and proc_find asks the same before it hands a full table's slot to
 * a new process. The EPROCESS the slot stored is compared as a pointer and NEVER
 * dereferenced - it may be freed pool by now. Alive = the same object with
 * the same create time, not signaled, whose exit status is still
 * STATUS_PENDING (vcr_proc_verdict); a terminated process that some handle
 * still keeps (a zombie) is gone. The signaled test is a wait with a ZERO
 * timeout - a test, never a wait: STATUS_SUCCESS once the process has
 * terminated, STATUS_TIMEOUT while it runs. It catches the zombie whose exit
 * code is 259 (STILL_ACTIVE = STATUS_PENDING), which the exit-status test
 * alone took for a live owner for good (review round 2); the exit-status
 * test stays, for the moment between the last thread's exit and the signal.
 * Every object the lookup hands back is dereferenced again on every path,
 * after the last use of it. PASSIVE_LEVEL only - StartIO; above it nothing
 * is looked up and the answer is ALIVE: what cannot be proven dead is an
 * owner, so the guard writes nothing. */
static ULONG vcr_proc_alive(const VCR_PROC *p)
{
    PVOID ep = NULL;
    LARGE_INTEGER zero;
    ULONG found, same_object = 0, same_ctime = 0, exit_pending = 0, signaled = 0;

    if (KeGetCurrentIrql() != VCR_PASSIVE_LEVEL)
        return VCR_PROC_ALIVE;
    found = PsLookupProcessByProcessId((HANDLE)(ULONG_PTR)p->pid, &ep) >= 0 && ep;
    if (found) {
        same_object = ep == p->eprocess;
        same_ctime = PsGetProcessCreateTimeQuadPart(ep) == p->created;
        exit_pending = PsGetProcessExitStatus(ep) == VCR_STATUS_PENDING;
        zero.QuadPart = 0;
        signaled = KeWaitForSingleObject(ep, VCR_WAIT_EXECUTIVE, VCR_KERNEL_MODE, FALSE, &zero) ==
                   VCR_STATUS_SUCCESS;
        ObfDereferenceObject(ep);           /* the lookup's reference - ours to drop */
    }
    return vcr_proc_verdict(found, same_object, same_ctime, exit_pending, signaled);
}

static const char *proc_gone_why(ULONG why)
{
    switch (why) {
    case VCR_PROC_GONE_NONE:    return "no such process";
    case VCR_PROC_GONE_REUSED:  return "pid reused";
    case VCR_PROC_GONE_EXITED:  return "exited - a zombie";
    }
    return "?";
}

static VCR_PROC *proc_find(VCR_EXT *x, BOOLEAN create)
{
    ULONG pid = (ULONG)(ULONG_PTR)PsGetCurrentProcessId(), i;
    PVOID ep = PsGetCurrentProcess();
    LONGLONG created = PsGetProcessCreateTimeQuadPart(ep);
    VCR_PROC *freeslot = NULL;

    for (i = 0; i < VCR_MAX_PROCS; i++) {
        VCR_PROC *p = &x->procs[i];
        if (p->pid == pid && p->eprocess == ep && p->created == created)
            return p;
        if (p->pid == 0 && !freeslot)
            freeslot = p;
    }
    if (!create)
        return NULL;
    /* every slot names a process that has not unmapped. One whose process is
     * provably gone (vcr_proc_alive: no such process, its pid reused, or
     * exited) is forgotten - its views died with it; nothing is unmapped
     * from here, which would act on the CALLER's address space. A slot that
     * holds no view is judged the same way: a map that failed leaves one.
     * With the guard armed (Diag\D3DSafe bit 0) a table of LIVE processes
     * is never evicted - forgetting a live Glide owner would let the stale
     * command FIFO guard reset the engine under it - so the new map is
     * refused instead (VcrMapGlide answers it). Unarmed, nothing acts on the
     * table, so the new program gets slot 0 as it always did (event 403):
     * a default-off build never refuses a Glide map it used to grant. */
    for (i = 0; i < VCR_MAX_PROCS && !freeslot; i++) {
        VCR_PROC *p = &x->procs[i];
        ULONG why = vcr_proc_alive(p);
        if (why == VCR_PROC_ALIVE)
            continue;
        VLOG(VCR_LV_WARN, VCR_EV_GLIDE_GONE, p->pid, p->nva, why, 1,
             "Glide pid %u gone (%s): its slot goes to pid %u, its %u views died with it",
             p->pid, proc_gone_why(why), pid, p->nva);
        freeslot = p;
    }
    if (!freeslot && !(x->d3dsafe & VCR_D3DSAFE_FIFO)) {
        freeslot = &x->procs[0];
        VLOG(VCR_LV_WARN, VCR_EV_USER_UNMAP, freeslot->pid, 0, 0, 0,
             "slot table full - forgetting pid %u", freeslot->pid);
    }
    if (!freeslot) {
        VLOG(VCR_LV_ERROR, VCR_EV_USER_MAP, pid, VCR_MAX_PROCS, 0, 0,
             "Glide map refused for pid %u: all %u slots hold LIVE processes - none is "
             "forgotten", pid, VCR_MAX_PROCS);
        return NULL;
    }
    VideoPortZeroMemory(freeslot, sizeof *freeslot);
    freeslot->pid = pid;
    freeslot->eprocess = ep;
    freeslot->created = created;
    return freeslot;
}

static ULONG map_user(VCR_EXT *x, VCR_PROC *p, PHYSICAL_ADDRESS pa, ULONG len,
                      BOOLEAN wc, ULONG what)
{
    ULONG inio = VIDEO_MEMORY_SPACE_MEMORY | VIDEO_MEMORY_SPACE_USER_MODE |
                 (wc ? VIDEO_MEMORY_SPACE_P6CACHE : 0);
    PVOID va = NT_CURRENT_PROCESS;
    ULONG l = len;
    VP_STATUS st;

    if (!pa.QuadPart || !len || p->nva >= sizeof p->va / sizeof p->va[0])
        return 0;
    st = VideoPortMapMemory(x, pa, &l, &inio, &va);
    VLOG(st == NO_ERROR ? VCR_LV_INFO : VCR_LV_ERROR, VCR_EV_USER_MAP, what, pa.LowPart,
         l, st == NO_ERROR ? (ULONG)(ULONG_PTR)va : (ULONG)st, "map %u into pid %u: %s", what,
         p->pid, st == NO_ERROR ? "ok" : "FAILED");
    if (st != NO_ERROR)
        return 0;
    p->va[p->nva++] = va;
    return (ULONG)(ULONG_PTR)va;
}

VP_STATUS VcrMapGlide(VCR_EXT *x, vcr_glide_map *m)
{
    VCR_PROC *p = proc_find(x, TRUE);
    ULONG c;
    PHYSICAL_ADDRESS pa;

    if (!p) {               /* every slot holds a live process: refused, nothing mapped */
        VideoPortZeroMemory(m, sizeof *m);
        m->status = 1;
        return ERROR_NOT_ENOUGH_MEMORY;
    }
    if (p->nva) {           /* same live process asking again: same answer */
        *m = p->map;
        return NO_ERROR;
    }
    VideoPortZeroMemory(m, sizeof *m);
    m->nchips = x->glide_chips ? x->glide_chips : 1;   /* > 1 once the slaves are mapped */
    m->base0 = map_user(x, p, x->chip[0].mmio_phys, VCR_MB0_SIZE, FALSE, 0);
    m->base1_len = x->lfb_len;
    m->base1 = map_user(x, p, x->chip[0].lfb_phys, x->lfb_len, TRUE, 1);
    for (c = 1; c < m->nchips; c++) {
        static const ULONG piece[4] = { VCR_MB0_IOREGS, VCR_MB0_CMDAGP, VCR_MB0_2D, VCR_MB0_3D };
        ULONG k;
        for (k = 0; k < 4; k++) {
            pa.QuadPart = x->chip[c].mmio_phys.QuadPart + piece[k];
            m->slave[c][k] = map_user(x, p, pa, 0x1000, FALSE, 0x10 * c + k);
        }
    }
    m->status = (m->base0 && m->base1) ? 0 : 1;
    p->map = *m;
    return m->status ? ERROR_NOT_ENOUGH_MEMORY : NO_ERROR;
}

VP_STATUS VcrUnmapGlide(VCR_EXT *x, ULONG pid)
{
    VCR_PROC *p = proc_find(x, FALSE);
    ULONG i, n;
    (void)pid;
    if (!p)
        return NO_ERROR;
    n = p->nva;
    for (i = 0; i < n; i++) {
        VP_STATUS st = VideoPortUnmapMemory(x, p->va[i], NT_CURRENT_PROCESS);
        VLOG(st == NO_ERROR ? VCR_LV_DEBUG : VCR_LV_WARN, VCR_EV_USER_UNMAP,
             (ULONG)(ULONG_PTR)p->va[i], st, 0, 0, "unmap");
    }
    VLOG(VCR_LV_INFO, VCR_EV_HWC_UNMAP, p->pid, n, 0, 0, "released %u views", n);
    VideoPortZeroMemory(p, sizeof *p);
    return NO_ERROR;
}

/* the slot table the result reports is the whole of x->procs */
VCR_STATIC_ASSERT(fg_slots_cover_procs, VCR_MAX_PROCS <= VCR_FG_MAX_SLOTS);

/* Counts the LIVE owners - slots with a view whose process passes
 * vcr_proc_alive - and fills rs->owner_pid (the first of them),
 * rs->forgotten and the slot table rs->slot[] (every slot naming a process,
 * with its verdict: what vcrctl fifo prints). forget (a GUARD) drops every
 * dead slot, with views or without (a map that failed leaves a slot with
 * none); a QUERY (forget 0) keeps them and reports them dead. A LIVE slot
 * with no view is reported and kept, never counted: it cannot reach the
 * chip. */
ULONG VcrGlideLiveOwners(VCR_EXT *x, ULONG forget, vcr_fifo_guard_res *rs)
{
    ULONG i, n = 0, why;

    rs->owner_pid = 0;
    rs->forgotten = 0;
    rs->nslots = 0;
    if (KeGetCurrentIrql() != VCR_PASSIVE_LEVEL)
        forget = 0;                         /* nothing proven dead: forget nothing */
    for (i = 0; i < VCR_MAX_PROCS; i++) {
        VCR_PROC *p = &x->procs[i];
        vcr_fifo_slot *s;
        if (!p->pid)
            continue;                       /* empty */
        why = vcr_proc_alive(p);
        s = &rs->slot[rs->nslots++];
        s->pid = p->pid;
        s->views = p->nva;
        s->verdict = why;
        if (why == VCR_PROC_ALIVE) {
            if (!p->nva)
                continue;                   /* alive, no view to reach the chip through: kept */
            if (!n++)
                rs->owner_pid = p->pid;
            continue;
        }
        if (!forget)
            continue;
        /* as proc_find's full-table path: forgotten, never unmapped from here -
         * VideoPortUnmapMemory would act on the CALLER's address space */
        VLOG(VCR_LV_WARN, VCR_EV_GLIDE_GONE, p->pid, p->nva, why, 0,
             "Glide pid %u gone (%s): slot forgotten, its %u views died with it", p->pid,
             proc_gone_why(why), p->nva);
        VideoPortZeroMemory(p, sizeof *p);
        s->forgotten = 1;
        rs->forgotten++;
    }
    return n;
}
