/*
 * vcrctl.c - the vcr-kmd harness on the box. One command per run, one JSON
 * object on stdout, run through the agent (`EXEC vcrctl ...`). Reusable tests
 * of specific things, and the golden-capture tool.
 *
 * Works on OUR driver (vcr escapes) and on ANY 3dfx driver that speaks the
 * HWCEXT protocol Glide uses - the vendor's included - because the register
 * commands reach the chip through the same GETLINEARADDR mapping Glide gets.
 * That is how golden captures are taken from the known-good driver:
 *
 *   vcrctl golden 1024 768 16 85     set the mode through GDI, then dump every
 *                                    IO register and the CRTC (via the MMIO
 *                                    VGA alias) - compare with our mode math
 *
 * Commands
 *   info                   our driver: what the miniport found (vcr_info)
 *   log [after]            our driver: flight-recorder entries (TSV lines)
 *   mark <text>            our driver: write a mark into the recorder
 *   bootok                 our driver: clear the boot-attempt counter
 *   reset-engine           our driver: reset a hung 3D engine / command stream
 *                          (unconditional - see fifo --guard)
 *   fifo [--guard]         our driver: Glide's command FIFOs on chip 0 (cmdFifo0/1
 *                          base, size, window, readPtr, aMin, aMax, depth, holes),
 *                          the status decoded (CMD0_BUSY ...), the slaves'
 *                          baseSize, the Glide owner slots (live / dead) and the
 *                          stale command FIFO guard's counters (G01,
 *                          include/vcr_fifoguard.h). Reads only. --guard asks for
 *                          the guarded reset instead: cmdFifo1 off + the engine
 *                          reset, ONLY for a FIFO no live process owns, with
 *                          SLI/AA off, and not while a Glide program holds the
 *                          board - whatever Diag\D3DSafe says (an operator's
 *                          request); every other answer writes nothing
 *   lab                    our driver: the tiled buffer lab's bits and what it did
 *                          since they last changed (targets programmed tiled /
 *                          refused, CPU/2D warnings) - MEASUREMENT ONLY
 *   lab set <hex>          our driver: set the lab's bits (1 = the Z tiled, 2 =
 *                          the colour buffer, 3 = both, 0 = off). VSA-100 only,
 *                          RAM only - a reboot clears them. Only with no 3D or
 *                          Glide program running: while a Direct3D context is
 *                          open or a Glide program holds the board the driver
 *                          answers BUSY (exit 3) and nothing changes; 0 is
 *                          always taken. Numbers taken with it are lab rows,
 *                          not product rows
 *   snapshot               our driver: every register of every chip
 *   reg <hexoff>           our driver: read one memBase0 register
 *   crtc <hexidx>          our driver: read one CRTC register
 *   pci <target> <hexoff>  our driver: read PCI config (target 0-3, 16 = bridge)
 *   modes                  any driver: EnumDisplaySettings
 *   setmode W H BPP [HZ]   any driver: ChangeDisplaySettings, with the result
 *                          (paced; the mode is held until the floor has passed)
 *   hwc                    any driver: the Glide HWCEXT handshake + mapping
 *                          validation exactly as our Glide checks it
 *   hwcregs                any driver: IO registers + CRTC through the mapping
 *   aafilter               any driver: every chip's overlay scaler, read through
 *                          the mappings Glide uses (GETLINEARADDR + GET_SLAVE_REGS)
 *                          WHILE a game runs, decoded (include/vcr_aafilter.h):
 *                          is the AA resolve filter of our Glide's
 *                          FX_GLIDE_AA_FILTER on, on which chips, at which phase -
 *                          the proof no screenshot can give (it acts at scan-out).
 *                          Plus each chip's cfgVideoCtrl0 (our driver). Reads only
 *   golden W H BPP HZ      any driver: setmode, then hwcregs (paced, held)
 *   gdi                    any driver: GDI draw + read-back pattern test
 *   modetest W H BPP HZ    switch + GDI test + registers in ONE process (a
 *                          CDS_FULLSCREEN mode reverts when its process exits);
 *                          paced, held, and the restore is paced
 *   ddraw W H BPP [HZ]     any driver: Glide's route to fullscreen (DirectDraw
 *                          exclusive + SetDisplayMode + RestoreDisplayMode);
 *                          the mode is held for the floor, not flashed
 *   modeseq PACE_MS W H BPP HZ [W H BPP HZ ...]
 *                          modetest over a LIST in ONE process: no bounce back
 *                          to the desktop between modes (every switch re-syncs
 *                          the monitor, and a CRT clicks its relays at each
 *                          band change), at least max(PACE_MS,
 *                          MODESEQ_MIN_PACE_MS) between switches - the first
 *                          one included - whatever the caller asks, at most
 *                          MODESEQ_MAX_MODES modes, one restore at the end.
 *                          PACE_MS is decimal 0..30000 (VCR_PACE_MAX_MS);
 *                          anything else is refused before anything switches.
 *                          One at a time: a named mutex, and a second run
 *                          answers "busy":true without switching anything.
 *                          To stop it from the host, create C:\vcr\modeseq.stop:
 *                          it is seen before the next switch and deleted, and
 *                          the run restores once (paced) and reports
 *                          "stopped":true
 *   restore                ChangeDisplaySettings(NULL) - back to the registry
 *                          mode (paced)
 *   pace-mark              stamp the box's last-switch time NOW (vcr_pace.h)
 *                          and switch nothing. For the host, right after it
 *                          KILLS a tool that may have held a temporary mode
 *                          (PROCKILL, EXECW's tree-kill on timeout, taskkill
 *                          /f): XP reverted that mode as the process died, a
 *                          kill runs no exit hold, and without the stamp the
 *                          next switch is measured from the killed tool's last
 *                          recorded one - possibly straight after the revert
 *   pace-kill PID          the kill made AS a switch, instead of a kill and a
 *                          pace-mark: under the pace lock, a floor after the
 *                          latest stamp, TerminateProcess, up to 10 s for it
 *                          to be gone, the revert stamped 5 s ahead. Only a
 *                          vcrctl / ddlab / d3dprobe / glidelab process - never
 *                          pid 0 or 4, never itself, never the agent. Answers
 *                          {"cmd":"pace-kill","ok":..,"pid":N,"exited":..};
 *                          "ok":false with "pace lock busy" when the victim
 *                          (or another tool) is stuck holding the lock - then
 *                          nothing was killed, and the host kills it by no
 *                          other route (a plain kill reverts its mode
 *                          unpaced): the survivor is reported for a person
 *   dump [path]            the flight recorder + bugcheck out of a crash dump,
 *                          scanned on the box (dumps exceed the agent's frames)
 *   probe-vga [HEXBASE]    vcrprobe.sys: the whole VGA register file (legacy
 *                          ports, or the alias in a 3dfx I/O BAR at HEXBASE)
 *   probe-pci BUS DEV FN [raw]  vcrprobe.sys: 256 bytes of PCI config space
 *                          (raw = 0xCF8 cycles: the V5's slave functions)
 *   probe-mem HEXPHYS LEN  vcrprobe.sys: physical memory, read only (<= 4 KB)
 *   (hwcregs/golden add the VGA file when vcrprobe.sys is loaded)
 *   clut [first] [count]   our driver: the CLUT as the DAC holds it - through
 *                          the miniport's read-only kind when it has one
 *                          (VCR_INFO_F_CLUT_READ, no AllowPoke), else the
 *                          dacAddr/dacData pokes (AllowPoke = 1)
 *   fbshot [path.bmp]      the frame the video processor scans out, as a BMP:
 *                          the desktop, or a fullscreen Glide game's overlay -
 *                          the whole SLI frame through lfbMemoryConfig's tile
 *                          aperture - following flips line by line. Read only;
 *                          refused while multi-chip AA is live (an LFB read
 *                          froze the V5 6000 there) - on a multi-chip board
 *                          the master's SLI/AA registers are read again at
 *                          every flip and every 64 lines, and the read stops
 *                          the moment they say AA. Black lines = ok:false,
 *                          partial:true. include/vcr_fbshot.h
 *   fbshot [path.bmp] --probe
 *                          the same frame through vcrprobe.sys alone (load it
 *                          first): no GDI, no escape. The default path's escapes
 *                          run under win32k's display lock, and a Direct3D game
 *                          holding it (Max Payne) parks fbshot in the kernel for
 *                          good. vcr-kmd only (memBase1's extent is its
 *                          MemorySize); the SLI/AA gate always runs (a VSA-100
 *                          counts as multi-chip); 8 bpp comes out greyscale (a
 *                          CLUT read writes dacAddr). JSON "io":"probe"
 *   fbshot [path.bmp] --clut
 *                          15-32 bpp go through the colour table the layer
 *                          reads (entry[r].R, [g].G, [b].B - what the DAC is
 *                          fed; exact at 24/32 bpp through a point-sampled
 *                          layer, tc_clut_exact false otherwise), read with
 *                          the kernel's read-only kind (Diag\ClutRead = 1):
 *                          without --clut only while the overlay is OFF. With
 *                          it on (a Glide session) --clut accepts the race: a
 *                          read landing inside one of Glide's gamma loads can
 *                          put that write in another entry of the live table
 *                          until the next full load. Unread, the JSON says
 *                          "colours":"UNVERIFIED ..." and tc_clut_applied
 *                          false; read, tc_clut_kind is identity, ramp or
 *                          palette (2026-12-14)
 *   sliaa N SLI AA HIGH ANALOG [NLINES BPP TILEMARK COL DEPTHLO DEPTHHI]
 *         --i-am-at-the-box [--force-desktop-pll]
 *                          any HWCEXT driver: Glide's HWCEXT_SLI_AA_REQUEST, sent
 *                          through ExtEscape exactly as Glide sends it, after
 *                          HWCSETEXCLUSIVE - the kernel-only probe of an SLI/AA
 *                          configuration (no Glide open, no LFB). A paced
 *                          switch. Answers the escape's status and, on our
 *                          driver, the kernel's result (sli_result, sli_chips,
 *                          clock_6k_hz). REFUSED before anything is sent: any
 *                          enable without --i-am-at-the-box, a shape with no
 *                          video mux, and AA on a desktop not in 2x mode
 *                          without --force-desktop-pll (tools/vcr_sliaa.h)
 *   sliaa off              Glide's disable (dwChips only), then HWCRLSEXCLUSIVE
 *                          (the desktop mode restored); paced
 *
 * Every command that changes the display mode (setmode, golden, modetest,
 * ddraw, modeseq, restore) goes through vcr_pace.h: at least 3 s since the
 * last switch by ANY tool on the box, and a temporary mode held 3 s before it
 * is given back - by us, or by XP when this process exits or crashes. Each
 * switch is a monitor re-sync; on 2026-09-26 a sweep on .124 did ~250 of them
 * at two a second to a 1998 Sony CRT, and the user heard every relay click.
 * A switch the gate cannot pace (its lock held by a stuck tool, a stamp that
 * never stops moving) is NOT made: the command answers "ok":false with
 * "error":"pace lock busy" (or "pace floor never passed") and switches
 * nothing more - a mode it already holds is left for the exit hold, which
 * paces XP's revert. The one exit no process can pace is being killed: a
 * host kills a vcrctl (or a lab) with `vcrctl pace-kill`, or runs
 * `vcrctl pace-mark` after any other kill.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <ddraw.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "vcr_types.h"
#include "vcr_ioctl.h"
#include "vcr_hwcext.h"
#include "vcr_regs.h"
#include "vcr_probe.h"
#include "vcr_fbshot.h"
#include <tlhelp32.h>
/* vcr_pace.h's paced kill (pace-kill), which only this tool compiles */
#define VCR_PACE_WANT_KILL
#include "vcr_pace.h"
#include "vcr_sliaa.h"          /* `sliaa`: parser, the at-the-box gate, Glide's request */
#include "vcr_clock.h"          /* `clock`: decode the pllCtrl1 words */
#include "vcr_fifoguard.h"      /* `fifo`: VCR_FG_*, VCR_PROC_*, the window and status bits */
#include "vcr_aafilter.h"       /* `aafilter`: decode a chip's overlay scaler */

static HDC g_dc;

static int esc(ULONG code, void *in, int cin, void *out, int cout)
{
    return ExtEscape(g_dc, (int)code, cin, (LPCSTR)in, cout, (LPSTR)out);
}

static int fail(const char *cmd, const char *why)
{
    printf("{\"cmd\":\"%s\",\"ok\":false,\"error\":\"%s\"}\n", cmd, why);
    return 1;
}

/* ---- our driver ------------------------------------------------------------- */

static int cmd_info(void)
{
    vcr_info v;
    int n, i;
    memset(&v, 0, sizeof v);
    n = esc(VCR_ESC_INFO, NULL, 0, &v, sizeof v);
    if (n <= 0)
        return fail("info", "VCR_ESC_INFO refused - not the vcr-kmd driver?");
    printf("{\"cmd\":\"info\",\"ok\":true,\"version\":\"%u.%u\",\"build\":%u,"
           "\"backend\":%u,\"vendor\":\"%04x\",\"device\":\"%04x\",\"subsys\":\"%08x\","
           "\"rev\":%u,\"bus\":%u,\"slot\":\"%x\",\"nchips\":%u,\"chip_slots\":[",
           v.version >> 16, v.version & 0xffff, v.build, v.backend, v.vendor, v.device,
           v.subsys, v.revision, v.bus, v.slot, v.nchips);
    for (i = 0; i < (int)v.nchips && i < VCR_MAX_CHIPS; i++)
        printf("%s\"%x\"", i ? "," : "", v.chip_slot[i]);
    printf("],\"mmio_phys\":[");
    for (i = 0; i < (int)v.nchips && i < VCR_MAX_CHIPS; i++)
        printf("%s\"%08x\"", i ? "," : "", v.mmio_phys[i]);
    printf("],\"lfb_phys\":\"%08x\",\"lfb_len\":%u,\"mmio_len\":%u,\"io_base\":\"%x\","
           "\"fb_per_chip\":%u,\"desktop_offset\":%u,\"cur_mode\":%d,\"cur\":\"%ux%ux%u@%u\","
           "\"stride\":%u,\"nmodes\":%u,\"boot_attempts\":%u,\"boot_good\":%u,"
           "\"sli_active\":%u,\"log_next_seq\":%u,\"flags\":%u,\"glide_chips\":%u,"
           "\"sli_chips\":%u,\"sli_result\":%d,\"clock_6k_hz\":%u,\"chip_bar0\":[",
           v.lfb_phys, v.lfb_len, v.mmio_len, v.io_base, v.fb_per_chip, v.desktop_offset,
           (int)v.cur_mode, v.cur_w, v.cur_h, v.cur_bpp, v.cur_hz, v.cur_stride, v.nmodes,
           v.boot_attempts, v.boot_good, v.sli_active, v.log_next_seq, v.flags,
           v.glide_chips, v.sli_chips, (int)v.sli_result, v.clock_6k_hz);
    for (i = 0; i < (int)v.nchips && i < VCR_MAX_CHIPS; i++)
        printf("%s\"%08x\"", i ? "," : "", v.slave_bar0[i]);
    v.mon_pnp[3] = 0;
    v.mon_name[15] = 0;
    printf("],\"edid_ok\":%u,\"mon_filter\":%u,\"monitor\":\"%s%04x %s\","
           "\"mon_h_khz\":[%u,%u],\"mon_v_hz\":[%u,%u],\"mon_max_pixclk_khz\":%u,\"edid\":\"",
           v.edid_ok, v.mon_filter, v.mon_pnp, v.mon_product, v.mon_name, v.mon_hmin_khz,
           v.mon_hmax_khz, v.mon_vmin_hz, v.mon_vmax_hz, v.mon_max_pixclk_khz);
    for (i = 0; i < (int)sizeof v.edid; i++)
        printf("%02x", v.edid[i]);
    /* whose limits mon_* are (VCR_MON_SRC_*: 1 EDID, 2 SAME, 3 ENVELOPE,
     * 4 DEFAULT, 0 none). A driver built before the field was appended fills
     * a shorter struct and says so in size: null then, not a 0 that would
     * read as "filter off" */
    if (v.size >= FIELD_OFFSET(vcr_info, mon_src) + sizeof v.mon_src)
        printf("\",\"mon_src\":%u", v.mon_src);
    else
        printf("\",\"mon_src\":null");
    /* the Direct3D plan's switch words (Diag\D3DSafe, D3DFeat; vcr_ioctl.h
     * M0.1), appended fields: null from a miniport older than them */
    if (VCR_INFO_HAS(v, d3dsafe) && VCR_INFO_HAS(v, d3dfeat))
        printf(",\"d3dsafe\":%u,\"d3dfeat\":%u", v.d3dsafe, v.d3dfeat);
    else
        printf(",\"d3dsafe\":null,\"d3dfeat\":null");
    /* Diag\\D3DFastSetup as the miniport latched it at boot (vcr_ioctl.h
     * VCR_FS_*; appended after log_send): the word the display DLL armed from,
     * read back before a credit boot - the ring's 513 what 33 says what of it
     * was armed. null from a miniport older than the field */
    if (VCR_INFO_HAS(v, d3d_fastsetup))
        printf(",\"d3d_fastsetup\":%u", v.d3d_fastsetup);
    else
        printf(",\"d3d_fastsetup\":null");
    /* Diag\\D3DCmdFifo as latched at boot (vcr_ioctl.h VCR_D3DCMDFIFO_*;
     * appended after d3d_fastsetup, G47): read back before a command FIFO
     * boot - the ring's 515 what 9 says whether this PDEV turned it on. null
     * from a miniport older than the field */
    if (VCR_INFO_HAS(v, d3d_cmdfifo))
        printf(",\"d3d_cmdfifo\":%u", v.d3d_cmdfifo);
    else
        printf(",\"d3d_cmdfifo\":null");
    /* The Glide exclusive owner lives in the DISPLAY driver (the screen's
     * PDEV, vcrdd_escape.c) - vcr_info.exclusive_pid is the miniport's and
     * nothing fills it - so it is asked for separately (VCR_ESC_DD_STATS):
     * whether a `sliaa off` or a Glide close left no owner behind is read
     * here, not inferred. null from a display driver that does not answer,
     * never a 0 that would read as "no owner". */
    {
        ULONG dd[4];
        memset(dd, 0, sizeof dd);
        if (esc(VCR_ESC_DD_STATS, NULL, 0, dd, sizeof dd) >= (int)sizeof dd)
            printf(",\"dd_mode\":%lu,\"exclusive_pid\":%lu,\"hwc_requests\":%lu}\n", dd[0],
                   dd[1], dd[2]);
        else
            printf(",\"dd_mode\":null,\"exclusive_pid\":null,\"hwc_requests\":null}\n");
    }
    return 0;
}

static void tsv_msg(const char *m)
{
    for (; *m; m++)
        putchar(*m == '\t' || *m == '\n' || *m == '\r' ? ' ' : *m);
}

static int cmd_log(ULONG after)
{
    static unsigned char buf[VCR_LOG_READ_RES_BYTES(256)];
    vcr_log_read_res *r = (vcr_log_read_res *)buf;
    vcr_log_read_req q;
    ULONG total = 0, i;
    for (;;) {
        q.after_seq = after;
        q.max = 256;
        if (esc(VCR_ESC_LOG_READ, &q, sizeof q, buf, sizeof buf) <= 0)
            return total ? 0 : fail("log", "VCR_ESC_LOG_READ refused");
        if (total == 0)
            printf("#vcrlog boot_count=%u version=%x entries=%u next_seq=%u created=%08x%08x\n",
                   r->hdr.boot_count, r->hdr.drv_version, r->hdr.nentries,
                   r->hdr.next_seq, r->hdr.created_hi, r->hdr.created_lo);
        for (i = 0; i < r->count; i++) {
            const vcr_log_entry *e = &r->e[i];
            printf("%u\t%u\t%u\t%u\t%u\t%u\t%08x\t%08x\t%08x\t%08x\t", e->seq, e->ms,
                   e->src, e->level, e->code, e->pid, e->a, e->b, e->c, e->d);
            tsv_msg(e->msg);
            putchar('\n');
        }
        total += r->count;
        if (r->count == 0 || r->last_seq == after)
            break;
        after = r->last_seq;
    }
    return 0;
}

static int cmd_mark(const char *text)
{
    vcr_log_write_req r;
    memset(&r, 0, sizeof r);
    r.code = 900;
    r.level = 2;
    r.src = VCR_SRC_TOOL;
    r.pid = GetCurrentProcessId();
    strncpy(r.msg, text, sizeof r.msg - 1);
    if (esc(VCR_ESC_LOG_MARK, &r, sizeof r, NULL, 0) <= 0)
        return fail("mark", "refused");
    printf("{\"cmd\":\"mark\",\"ok\":true}\n");
    return 0;
}

static int cmd_simple(const char *name, ULONG code)
{
    int n = esc(code, NULL, 0, NULL, 0);
    printf("{\"cmd\":\"%s\",\"ok\":%s}\n", name, n > 0 ? "true" : "false");
    return n > 0 ? 0 : 1;
}

static void print_bytes(const char *name, const vcr_u8 *b, int n)
{
    int i;
    printf("\"%s\":\"", name);
    for (i = 0; i < n; i++)
        printf("%02x", b[i]);
    printf("\"");
}

static int cmd_snapshot(void)
{
    static vcr_snapshot s;
    int c, i;
    if (esc(VCR_ESC_SNAPSHOT, NULL, 0, &s, sizeof s) <= 0)
        return fail("snapshot", "refused");
    printf("{\"cmd\":\"snapshot\",\"ok\":true,\"chips\":[");
    for (c = 0; c < (int)s.nchips && c < VCR_MAX_CHIPS; c++) {
        const vcr_chip_snapshot *k = &s.chip[c];
        printf("%s{\"io\":[", c ? "," : "");
        for (i = 0; i < 64; i++)
            printf("%s\"%08x\"", i ? "," : "", k->ioregs[i]);
        printf("],\"cfg\":[");
        for (i = 0; i < 64; i++)
            printf("%s\"%08x\"", i ? "," : "", k->cfg[i]);
        printf("],\"misc\":\"%02x\",", k->misc);
        print_bytes("crtc", k->crtc, sizeof k->crtc);
        printf(",");
        print_bytes("seq", k->seq, sizeof k->seq);
        printf(",");
        print_bytes("gfx", k->gfx, sizeof k->gfx);
        printf(",");
        print_bytes("attr", k->attr, sizeof k->attr);
        printf("}");
    }
    printf("]}\n");
    return 0;
}

static int cmd_regop(const char *name, ULONG kind, ULONG off, ULONG idx)
{
    vcr_reg_op op;
    memset(&op, 0, sizeof op);
    op.kind = kind;
    op.offset = off;
    op.vga_index = idx;
    if (esc(VCR_ESC_REG, &op, sizeof op, &op, sizeof op) <= 0)
        return fail(name, "refused");
    printf("{\"cmd\":\"%s\",\"ok\":true,\"offset\":\"%lx\",\"index\":\"%lx\",\"value\":\"%08x\"}\n",
           name, off, idx, op.value);
    return 0;
}

static int cmd_pci(ULONG target, ULONG off)
{
    vcr_pci_op op;
    memset(&op, 0, sizeof op);
    op.target = target;
    op.offset = off;
    op.size = 4;
    if (esc(VCR_ESC_PCI, &op, sizeof op, &op, sizeof op) <= 0)
        return fail("pci", "refused");
    printf("{\"cmd\":\"pci\",\"ok\":true,\"target\":%lu,\"offset\":\"%lx\",\"value\":\"%08x\"}\n",
           target, off, op.value);
    return 0;
}


static int clut_entry(ULONG index, int kernel, unsigned long *rgb);

/* the CLUT as the card holds it. Bank 0 is what a non-bypassed desktop at
 * 16/32 bpp looks every channel up in, so anything but an identity ramp there
 * is the scan-out's colours, not GDI's. Through the miniport's read-only kind
 * when it has one (VCR_INFO_F_CLUT_READ, no AllowPoke - include/
 * vcr_clutread.h), else dacAddr <- i / read dacData, which needs AllowPoke. */
static int cmd_clut(ULONG first, ULONG count)
{
    vcr_info v;
    ULONG i, nonid = 0;
    unsigned long rgb;
    int kernel;
    memset(&v, 0, sizeof v);
    kernel = esc(VCR_ESC_INFO, NULL, 0, &v, sizeof v) > 0 && (v.flags & VCR_INFO_F_CLUT_READ);
    for (i = first; i < first + count && i < 512; i++) {
        if (!clut_entry(i, kernel, &rgb)) {
            if (i > first)
                printf("],\"ok\":false,\"error\":\"entry %lu refused\"}\n", i);
            else if (kernel)
                fail("clut", "the miniport's read-only CLUT read failed");
            else
                fail("clut", "dacAddr write refused (no read-only CLUT kind - Diag\\\\ClutRead = 1 arms it; "
                             "the old path needs Diag\\\\AllowPoke)");
            return 1;
        }
        if (i == first)
            printf("{\"cmd\":\"clut\",\"source\":\"%s\",\"first\":%lu,\"entries\":[",
                   kernel ? "kernel" : "poke", first);
        if (rgb != ((i & 0xff) * 0x010101))
            nonid++;
        printf("%s\"%06lx\"", i > first ? "," : "", rgb);
    }
    if (i == first)
        printf("{\"cmd\":\"clut\",\"first\":%lu,\"entries\":[", first);
    printf("],\"not_identity\":%lu}\n", nonid);
    return 0;
}

/* ---- vcrprobe.sys (loaded on the fly: sc start vcrprobe) --------------------- */

static HANDLE probe_open(void)
{
    return CreateFileA("\\\\.\\VcrProbe", GENERIC_READ | GENERIC_WRITE, 0, NULL,
                       OPEN_EXISTING, 0, NULL);
}

static int probe_vga_at(vcr_probe_vga *v, ULONG base)
{
    HANDLE h = probe_open();
    DWORD got = 0;
    BOOL ok;
    if (h == INVALID_HANDLE_VALUE)
        return 0;
    memset(v, 0, sizeof *v);
    *(ULONG *)v = base;             /* in and out share the buffer */
    ok = DeviceIoControl(h, IOCTL_VCRPROBE_VGA, v, sizeof(ULONG), v, sizeof *v, &got, NULL);
    CloseHandle(h);
    return ok && got == sizeof *v;
}

static int probe_vga(vcr_probe_vga *v)
{
    return probe_vga_at(v, 0x300);
}

static void print_vga_json(const vcr_probe_vga *v)
{
    printf("{\"misc\":\"%02x\",", v->misc);
    print_bytes("seq", v->seq, sizeof v->seq);
    printf(",");
    print_bytes("crtc", v->crtc, sizeof v->crtc);
    printf(",");
    print_bytes("gfx", v->gfx, sizeof v->gfx);
    printf(",");
    print_bytes("attr", v->attr, sizeof v->attr);
    printf("}");
}

static int cmd_probe_vga(ULONG base)
{
    vcr_probe_vga v;
    if (!probe_vga_at(&v, base))
        return fail("probe-vga", "\\\\.\\VcrProbe not available (sc start vcrprobe)");
    printf("{\"cmd\":\"probe-vga\",\"ok\":true,\"base\":\"%lx\",\"vga\":", base);
    print_vga_json(&v);
    printf("}\n");
    return 0;
}

static int cmd_probe_pci(ULONG bus, ULONG dev, ULONG fn, ULONG raw)
{
    vcr_probe_pci q;
    HANDLE h = probe_open();
    DWORD got = 0;
    if (h == INVALID_HANDLE_VALUE)
        return fail("probe-pci", "\\\\.\\VcrProbe not available (sc start vcrprobe)");
    memset(&q, 0, sizeof q);
    q.bus = bus;
    q.dev = dev;
    q.fn = fn;
    q.offset = 0;
    q.len = 256;
    q.raw = raw;
    if (!DeviceIoControl(h, IOCTL_VCRPROBE_PCI, &q, sizeof q, &q, sizeof q, &got, NULL)) {
        CloseHandle(h);
        return fail("probe-pci", "ioctl failed");
    }
    CloseHandle(h);
    printf("{\"cmd\":\"probe-pci\",\"ok\":true,\"bus\":%lu,\"dev\":%lu,\"fn\":%lu,\"raw\":%lu,"
           "\"got\":%u,", bus, dev, fn, raw, q.got);
    print_bytes("cfg", q.data, q.got > 256 ? 256 : (int)q.got);
    printf("}\n");
    return 0;
}

static int cmd_probe_mem(ULONG phys, ULONG len)
{
    static vcr_probe_mem q;
    HANDLE h = probe_open();
    DWORD got = 0;
    ULONG i;
    if (h == INVALID_HANDLE_VALUE)
        return fail("probe-mem", "\\\\.\\VcrProbe not available (sc start vcrprobe)");
    memset(&q, 0, sizeof q);
    q.phys = phys;
    q.len = len;
    if (!DeviceIoControl(h, IOCTL_VCRPROBE_MEM, &q, sizeof q, &q, sizeof q, &got, NULL)) {
        CloseHandle(h);
        return fail("probe-mem", "ioctl refused (alignment, length or address)");
    }
    CloseHandle(h);
    printf("{\"cmd\":\"probe-mem\",\"ok\":true,\"phys\":\"%08lx\",\"dwords\":[", phys);
    for (i = 0; i < len / 4; i++)
        printf("%s\"%08x\"", i ? "," : "", ((vcr_u32 *)q.data)[i]);
    printf("]}\n");
    return 0;
}


/* ---- crash dumps: read the recorder out of MEMORY.DMP ON THE BOX ------------
 * A kernel dump is tens to hundreds of MB and the agent's frames stop at 32 MB,
 * so the scan happens here (the same logic as tools/vcrdump.py): header for the
 * bugcheck, then every copy of the recorder's magic, the newest ring decoded in
 * the `vcrctl log` TSV format. */
static int read_at(HANDLE f, DWORD off, void *buf, DWORD len)
{
    DWORD got = 0;
    if (SetFilePointer(f, (LONG)off, NULL, FILE_BEGIN) == INVALID_SET_FILE_POINTER &&
        GetLastError() != NO_ERROR)
        return 0;
    return ReadFile(f, buf, len, &got, NULL) && got == len;
}

static int cmd_dump(const char *path)
{
    static unsigned char chunk[(1 << 20) + 16];
    unsigned char hdr[0x1000];
    HANDLE f = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    DWORD size, off = 0, best_off = 0, best_seq = 0, nrings = 0, i;
    vcr_log_header lh;

    if (f == INVALID_HANDLE_VALUE)
        return fail("dump", "cannot open the dump file");
    size = GetFileSize(f, NULL);
    if (read_at(f, 0, hdr, sizeof hdr) && !memcmp(hdr, "PAGEDUMP", 8))
        printf("#vcrdump file=%s size=%lu bugcheck=%08x p1=%08x p2=%08x p3=%08x p4=%08x "
               "dump_type=%u\n", path, size, *(vcr_u32 *)&hdr[0x28], *(vcr_u32 *)&hdr[0x2c],
               *(vcr_u32 *)&hdr[0x30], *(vcr_u32 *)&hdr[0x34], *(vcr_u32 *)&hdr[0x38],
               *(vcr_u32 *)&hdr[0xf88]);
    else
        printf("#vcrdump file=%s size=%lu no PAGEDUMP header\n", path, size);

    while (off < size) {
        DWORD want = size - off > (1u << 20) + 16 ? (1u << 20) + 16 : size - off, j;
        if (!read_at(f, off, chunk, want))
            break;
        for (j = 0; j + 16 <= want; j++) {
            if (chunk[j] != 'V' || memcmp(chunk + j, VCR_LOG_MAGIC, VCR_LOG_MAGIC_LEN))
                continue;
            if (!read_at(f, off + j, &lh, sizeof lh) || lh.version != VCR_LOG_VERSION ||
                lh.header_size != sizeof lh || lh.entry_size != sizeof(vcr_log_entry) ||
                !lh.nentries || lh.nentries > 65536)
                continue;
            nrings++;
            printf("#ring offset=%lu entries=%u next_seq=%u boot_count=%u\n", off + j,
                   lh.nentries, lh.next_seq, lh.boot_count);
            if (lh.next_seq >= best_seq) {
                best_seq = lh.next_seq;
                best_off = off + j;
            }
        }
        if (want <= 16)
            break;
        off += want - 16;               /* overlap: a magic across the boundary */
    }
    if (!nrings) {
        CloseHandle(f);
        printf("#no vcr-kmd flight recorder in this file%s\n",
               *(vcr_u32 *)&hdr[0xf88] == 4 ? " (a minidump holds no pool)" : "");
        return 1;
    }
    read_at(f, best_off, &lh, sizeof lh);
    printf("#vcrlog boot_count=%u version=%x entries=%u next_seq=%u created=%08x%08x\n",
           lh.boot_count, lh.drv_version, lh.nentries, lh.next_seq, lh.created_hi,
           lh.created_lo);
    {
        /* oldest surviving sequence first */
        vcr_u32 first = lh.next_seq > lh.nentries ? lh.next_seq - lh.nentries + 1 : 1, s;
        for (s = first; s <= lh.next_seq; s++) {
            vcr_log_entry e;
            i = (s - 1) % lh.nentries;
            if (!read_at(f, best_off + sizeof lh + i * sizeof e, &e, sizeof e) || e.seq != s)
                continue;
            e.msg[VCR_LOG_MSG_LEN - 1] = 0;
            printf("%u\t%u\t%u\t%u\t%u\t%u\t%08x\t%08x\t%08x\t%08x\t", e.seq, e.ms, e.src,
                   e.level, e.code, e.pid, e.a, e.b, e.c, e.d);
            tsv_msg(e.msg);
            putchar('\n');
        }
    }
    CloseHandle(f);
    return 0;
}

/* ---- any driver ----------------------------------------------------------------- */

static int cmd_modes(void)
{
    DEVMODEA dm;
    DWORD i;
    int first = 1;
    printf("{\"cmd\":\"modes\",\"ok\":true,\"modes\":[");
    for (i = 0;; i++) {
        memset(&dm, 0, sizeof dm);
        dm.dmSize = sizeof dm;
        if (!EnumDisplaySettingsA(NULL, i, &dm))
            break;
        printf("%s\"%lux%lux%lu@%lu\"", first ? "" : ",", dm.dmPelsWidth, dm.dmPelsHeight,
               dm.dmBitsPerPel, dm.dmDisplayFrequency);
        first = 0;
    }
    memset(&dm, 0, sizeof dm);
    dm.dmSize = sizeof dm;
    EnumDisplaySettingsA(NULL, ENUM_CURRENT_SETTINGS, &dm);
    printf("],\"current\":\"%lux%lux%lu@%lu\"}\n", dm.dmPelsWidth, dm.dmPelsHeight,
           dm.dmBitsPerPel, dm.dmDisplayFrequency);
    return 0;
}

/* What set_mode answers when vcr_pace.h refused the switch (its lock busy, or
 * the floor never passed - g_vcr_pace_why): not a DISP_CHANGE_* value, and
 * nothing was switched, so there is nothing to give back either. */
#define CDS_NOT_MADE (-1000L)

/* The one place this tool switches INTO a mode, so setmode, golden, modetest
 * and modeseq are all paced by construction. The attempt is recorded even
 * when it FAILS: a driver can program the CRTC and then fail the switch, and
 * the monitor re-syncs just the same - an unrecorded one is how a retry loop
 * turns into the 2026-09-26 burst on .124. */
static LONG set_mode(DWORD w, DWORD h, DWORD bpp, DWORD hz)
{
    DEVMODEA dm;
    LONG r;
    memset(&dm, 0, sizeof dm);
    dm.dmSize = sizeof dm;
    dm.dmPelsWidth = w;
    dm.dmPelsHeight = h;
    dm.dmBitsPerPel = bpp;
    dm.dmFields = DM_PELSWIDTH | DM_PELSHEIGHT | DM_BITSPERPEL;
    if (hz) {
        dm.dmDisplayFrequency = hz;
        dm.dmFields |= DM_DISPLAYFREQUENCY;
    }
    if (!vcr_pace_before_switch())
        return CDS_NOT_MADE;
    r = ChangeDisplaySettingsA(&dm, CDS_FULLSCREEN);
    vcr_pace_after_switch();            /* CDS_FULLSCREEN: XP reverts it at exit */
    return r;
}

/* After a give-back (ChangeDisplaySettings(NULL) or RestoreDisplayMode) that
 * the caller paced going in like any switch. One that FAILED leaves the
 * temporary mode up for XP to revert when this process exits - one more
 * re-sync - so it is recorded as still holding one, and vcr_pace.h's exit
 * hook waits out the floor before that revert. Never retried: a restore
 * failing in a loop is a burst of re-syncs, the very thing the 2026-09-26
 * .124 sweep did to the CRT. */
static void pace_gave_back(int ok)
{
    vcr_pace_after_switch_ex(!ok);
}

/* ,"error":"<why vcr_pace.h refused>" after a switch that was not made */
static void print_not_made(LONG r)
{
    if (r == CDS_NOT_MADE)
        printf(",\"error\":\"%s\"", g_vcr_pace_why);
}

static int cmd_setmode(DWORD w, DWORD h, DWORD bpp, DWORD hz)
{
    LONG r = set_mode(w, h, bpp, hz);
    DEVMODEA dm;
    memset(&dm, 0, sizeof dm);
    dm.dmSize = sizeof dm;
    EnumDisplaySettingsA(NULL, ENUM_CURRENT_SETTINGS, &dm);
    printf("{\"cmd\":\"setmode\",\"ok\":%s,\"result\":%ld,\"asked\":\"%lux%lux%lu@%lu\","
           "\"current\":\"%lux%lux%lu@%lu\"", r == DISP_CHANGE_SUCCESSFUL ? "true" : "false",
           r, w, h, bpp, hz, dm.dmPelsWidth, dm.dmPelsHeight, dm.dmBitsPerPel,
           dm.dmDisplayFrequency);
    print_not_made(r);
    printf("}\n");
    return r == DISP_CHANGE_SUCCESSFUL ? 0 : 1;
}

/* the same check our Glide makes (minihwc.c): its own view, committed, mapped */
static int view_ok(ULONG va, ULONG min_len, char *why, int whylen)
{
    MEMORY_BASIC_INFORMATION mbi;
    if (!va) {
        _snprintf(why, whylen, "null");
        return 0;
    }
    if (!VirtualQuery((LPCVOID)(ULONG_PTR)va, &mbi, sizeof mbi)) {
        _snprintf(why, whylen, "VirtualQuery failed");
        return 0;
    }
    if (mbi.State != MEM_COMMIT || mbi.Type != MEM_MAPPED ||
        (ULONG)(ULONG_PTR)mbi.AllocationBase != va || mbi.RegionSize < min_len) {
        _snprintf(why, whylen, "state %lx type %lx base %p region %lu", mbi.State, mbi.Type,
                  mbi.AllocationBase, (unsigned long)mbi.RegionSize);
        return 0;
    }
    _snprintf(why, whylen, "ok");
    return 1;
}

static ULONG g_hwc_code;
static int hwc(ULONG which, vcr_hwc_req *rq, vcr_hwc_res *rs)
{
    static const ULONG codes[3] = { VCR_EXT_HWC, VCR_EXT_HWC_OLD, VCR_EXT_HWC_WXP };
    int i, n;
    rq->which = which;
    if (g_hwc_code)
        return esc(g_hwc_code, rq, sizeof *rq, rs, sizeof *rs);
    for (i = 0; i < 3; i++) {             /* Glide's own probe order */
        n = esc(codes[i], rq, sizeof *rq, rs, sizeof *rs);
        if (n > 0) {
            g_hwc_code = codes[i];
            return n;
        }
    }
    return 0;
}

typedef struct {
    ULONG base0, base1, device, fbram, nchips;
} hwc_state;

static int hwc_open(hwc_state *st, int verbose)
{
    vcr_hwc_req rq;
    vcr_hwc_res rs;
    char why0[96], why1[96];
    int n;

    memset(&rq, 0, sizeof rq);
    memset(&rs, 0, sizeof rs);
    rq.opt.deviceConfig.dc = (ULONG)(ULONG_PTR)g_dc;
    rq.opt.deviceConfig.devNo = 0;
    n = hwc(VCR_HWC_GETDEVICECONFIG, &rq, &rs);
    if (n <= 0 || rs.opt.deviceConfig.vendorID != VCR_PCI_VENDOR_3DFX) {
        if (verbose)
            printf("{\"cmd\":\"hwc\",\"ok\":false,\"step\":\"GETDEVICECONFIG\",\"ret\":%d,"
                   "\"vendor\":\"%x\"}\n", n, rs.opt.deviceConfig.vendorID);
        return 0;
    }
    st->device = rs.opt.deviceConfig.deviceID;
    st->fbram = rs.opt.deviceConfig.fbRam;
    st->nchips = rs.opt.deviceConfig.numChips;

    memset(&rq, 0, sizeof rq);
    memset(&rs, 0, sizeof rs);
    rq.opt.linearAddr.devNum = 0;
    rq.opt.linearAddr.pHandle = GetCurrentProcessId();
    n = hwc(VCR_HWC_GETLINEARADDR, &rq, &rs);
    st->base0 = rs.opt.linearAddr.baseAddresses[0];
    st->base1 = rs.opt.linearAddr.baseAddresses[1];
    if (n <= 0 || rs.resStatus != 1 || !st->base0) {
        if (verbose)
            printf("{\"cmd\":\"hwc\",\"ok\":false,\"step\":\"GETLINEARADDR\",\"ret\":%d,"
                   "\"resStatus\":%d}\n", n, rs.resStatus);
        return 0;
    }
    if (verbose) {
        int ok0 = view_ok(st->base0, 8u << 20, why0, sizeof why0);
        int ok1 = view_ok(st->base1, 1u << 20, why1, sizeof why1);
        printf("{\"cmd\":\"hwc\",\"ok\":%s,\"escape\":\"%lx\",\"device\":\"%04lx\","
               "\"fbRam\":%lu,\"numChips\":%lu,\"base0\":\"%08lx\",\"base0_check\":\"%s\","
               "\"base1\":\"%08lx\",\"base1_check\":\"%s\",\"status\":\"%08lx\","
               "\"vidProcCfg\":\"%08lx\"}\n",
               ok0 && ok1 ? "true" : "false", g_hwc_code, st->device, st->fbram, st->nchips,
               st->base0, why0, st->base1, why1,
               *(volatile ULONG *)(ULONG_PTR)(st->base0 + VCR_R_STATUS),
               *(volatile ULONG *)(ULONG_PTR)(st->base0 + VCR_R_VIDPROCCFG));
    }
    return 1;
}

static void hwc_close(void)
{
    vcr_hwc_req rq;
    vcr_hwc_res rs;
    memset(&rq, 0, sizeof rq);
    memset(&rs, 0, sizeof rs);
    rq.opt.unmapMemory.procHandle = GetCurrentProcessId();
    hwc(VCR_HWC_UNMAP_MEMORY, &rq, &rs);
}

/* The master's vidProcCfg 2x-mode bit, from our driver (VCR_ESC_REG, a read:
 * no AllowPoke needed); VCR_SLIAA_2X_UNKNOWN from any other driver. */
static int sliaa_vid2x(ULONG *vpc)
{
    vcr_reg_op op;
    memset(&op, 0, sizeof op);
    op.kind = VCR_REG_MMIO32;
    op.offset = VCR_R_VIDPROCCFG;
    *vpc = 0;
    if (esc(VCR_ESC_REG, &op, sizeof op, &op, sizeof op) <= 0)
        return VCR_SLIAA_2X_UNKNOWN;
    *vpc = op.value;
    return (op.value & VCR_VPC_2X_MODE_EN) ? 1 : 0;
}

/* Glide's SLI_AA_REQUEST, sent the way Glide sends it (minihwc.c): its
 * payload (vcr_sliaa_fill), through the HWCEXT escape Glide probes for
 * (hwc()), after GETDEVICECONFIG told it the board's chips and memory - and
 * in Glide's ORDER: HWCSETEXCLUSIVE first (the 2D engine drained, GDI
 * parked), then the request; `off` sends Glide's disable and then
 * HWCRLSEXCLUSIVE (the desktop mode restored, GDI back). An enable
 * reprograms the scan-out clocks, so the whole exchange is ONE paced switch
 * (vcr_pace.h), as Glide's open or close would be. The gates run FIRST: a
 * refused request opens no escape at all (vcr_sliaa.h). */
static int cmd_sliaa(int argc, char **argv)
{
    vcr_sliaa_cmd c;
    vcr_hwc_req rq;
    vcr_hwc_res rs;
    vcr_sli_aa_req *r = &rq.opt.sliAA;
    vcr_info v;
    const char *why = vcr_sliaa_parse(argc, argv, &c);
    int n, have_info, vid2x = VCR_SLIAA_2X_UNKNOWN, ok, excl = 0, rls = -1;
    ULONG chips, fb, vpc = 0;
    vcr_sli_aa_req sent;

    if (!why)
        why = vcr_sliaa_gate(&c);
    if (why)
        return fail("sliaa", why);

    /* what Glide knows when it builds the request: the board's chips and the
     * memory per chip (h3Mem) */
    memset(&rq, 0, sizeof rq);
    memset(&rs, 0, sizeof rs);
    rq.opt.deviceConfig.dc = (ULONG)(ULONG_PTR)g_dc;
    n = hwc(VCR_HWC_GETDEVICECONFIG, &rq, &rs);
    if (n <= 0 || rs.resStatus != VCR_HWC_OK || rs.opt.deviceConfig.vendorID != VCR_PCI_VENDOR_3DFX)
        return fail("sliaa", "GETDEVICECONFIG refused - not a 3dfx HWCEXT driver");
    chips = rs.opt.deviceConfig.numChips;
    fb = rs.opt.deviceConfig.fbRam;

    /* AA divides the video clock: only on a 2x desktop unless forced */
    if (!c.off && c.aa) {
        vid2x = sliaa_vid2x(&vpc);
        why = vcr_sliaa_pll_gate(&c, vid2x);
        if (why)
            return fail("sliaa", why);
    }

    vcr_sliaa_fill(&c, chips, fb, &sent);
    if (!vcr_pace_before_switch())
        return fail("sliaa", g_vcr_pace_why);
    /* `off` takes exclusive too: it runs as a NEW process, and the driver
     * refuses an HWCRLSEXCLUSIVE from anyone but the owner while there is
     * one (vcrdd_escape.c, 967b4aa) - the owner here is the `sliaa` enable
     * that already exited. HWCSETEXCLUSIVE makes this process the owner, as a
     * new Glide open would, so its release restores the desktop mode. */
    {
        memset(&rq, 0, sizeof rq);
        memset(&rs, 0, sizeof rs);
        n = hwc(VCR_HWC_HWCSETEXCLUSIVE, &rq, &rs);
        excl = n > 0 && rs.resStatus == VCR_HWC_OK;
        if (!excl) {
            vcr_pace_cancel();              /* nothing was switched */
            return fail("sliaa", "HWCSETEXCLUSIVE refused - the chip is not ours to reprogram");
        }
    }
    memset(&rq, 0, sizeof rq);
    memset(&rs, 0, sizeof rs);
    *r = sent;
    n = hwc(VCR_HWC_SLI_AA_REQUEST, &rq, &rs);
    ok = n > 0 && rs.resStatus == VCR_HWC_OK;
    /* `off`, or an enable the driver refused: give the chip back to GDI. The
     * release restores the desktop mode - on our kernel that also turns any
     * SLI/AA off - and is part of this same paced switch. An enable that was
     * done keeps exclusive until `sliaa off`, as Glide keeps it until close. */
    if (c.off || !ok) {
        vcr_hwc_req rq2;
        vcr_hwc_res rs2;
        memset(&rq2, 0, sizeof rq2);
        memset(&rs2, 0, sizeof rs2);
        rls = hwc(VCR_HWC_HWCRLSEXCLUSIVE, &rq2, &rs2) > 0 && rs2.resStatus == VCR_HWC_OK;
    }
    vcr_pace_after_switch_ex(0);            /* nothing for XP to revert at exit */

    /* the escape answers only OK / FAIL; our driver's info says what the
     * kernel did (< 0 refused and nothing written, > 0 the VCR_SLI_W_* mask) */
    memset(&v, 0, sizeof v);
    have_info = esc(VCR_ESC_INFO, NULL, 0, &v, sizeof v) > 0;
    printf("{\"cmd\":\"sliaa\",\"ok\":%s,\"escape\":\"%lx\",\"ret\":%d,\"resStatus\":%d,"
           "\"board_chips\":%lu,\"request\":{\"chips\":%u,\"sli\":%u,\"aa\":%u,\"high\":%u,"
           "\"analog\":%u,\"nlines\":%u,\"bpp\":%u,\"totalMemory\":\"%08x\",\"tileMark\":\"%08x\","
           "\"col\":\"%08x\",\"depth\":[\"%08x\",\"%08x\"],\"at_box\":%s},\"paced\":true,"
           "\"exclusive\":%s,\"released\":%s,\"vid2x\":%d,\"vidProcCfg\":\"%08lx\",\"forced_pll\":%s",
           ok ? "true" : "false", g_hwc_code, n, (int)rs.resStatus, chips, sent.ChipInfo.dwChips,
           sent.ChipInfo.dwsliEn, sent.ChipInfo.dwaaEn, sent.ChipInfo.dwaaSampleHigh,
           sent.ChipInfo.dwsliAaAnalog, sent.ChipInfo.dwsli_nlines, sent.MemInfo.dwBpp,
           sent.MemInfo.dwTotalMemory, sent.MemInfo.dwTileMark,
           sent.MemInfo.dwaaSecondaryColorBufBegin, sent.MemInfo.dwaaSecondaryDepthBufBegin,
           sent.MemInfo.dwaaSecondaryDepthBufEnd, c.at_box ? "true" : "false",
           excl ? "true" : "false", rls < 0 ? "null" : rls ? "true" : "false", vid2x, vpc,
           c.force_pll ? "true" : "false");
    if (have_info)
        printf(",\"sli_result\":%d,\"sli_chips\":%u,\"clock_6k_hz\":%u",
               (int)v.sli_result, v.sli_chips, v.clock_6k_hz);
    printf("}\n");
    return ok ? 0 : 1;
}

/* ---- fbshot: the frame the video processor is scanning out ------------------ */

/* one CLUT entry: the kernel's READ-ONLY kind when the miniport has it
 * (VCR_INFO_F_CLUT_READ - no Diag\AllowPoke, dacAddr put back, serialised
 * with the kernel's own CLUT writes; include/vcr_clutread.h), else the old
 * dacAddr-write + dacData-read pair, which needs Diag\AllowPoke = 1 and leaves
 * dacAddr moved. 1 = read. */
static int clut_entry(ULONG index, int kernel, unsigned long *rgb)
{
    vcr_reg_op op;
    memset(&op, 0, sizeof op);
    if (kernel) {
        op.kind = VCR_REG_CLUT;
        op.offset = index;
        if (esc(VCR_ESC_REG, &op, sizeof op, &op, sizeof op) <= 0)
            return 0;
        *rgb = op.value & 0xffffff;
        return 1;
    }
    op.kind = VCR_REG_MMIO32;
    op.offset = VCR_R_DACADDR;
    op.value = index;
    op.write = 1;
    if (esc(VCR_ESC_REG, &op, sizeof op, &op, sizeof op) <= 0)
        return 0;
    memset(&op, 0, sizeof op);
    op.kind = VCR_REG_MMIO32;
    op.offset = VCR_R_DACDATA;
    if (esc(VCR_ESC_REG, &op, sizeof op, &op, sizeof op) <= 0)
        return 0;
    *rgb = op.value & 0xffffff;
    return 1;
}

/* 256 CLUT entries from `first` (0 or 256: the bank vidProcCfg selects).
 * Returns the source: "kernel", "poke", or NULL with *why set. */
static const char *clut_read(ULONG first, int kernel, unsigned long *out, const char **why)
{
    ULONG i;
    for (i = 0; i < 256; i++) {
        if (!clut_entry(first + i, kernel, &out[i])) {
            *why = kernel ? "the miniport's read-only CLUT read failed (dacAddr would not "
                            "hold the index)"
                          : "refused: this miniport offers no read-only CLUT read (vcr-kmd "
                            "before 2026-09-28, or Diag\\\\ClutRead not 1 - the default) "
                            "and the old path writes dacAddr, which needs "
                            "Diag\\\\AllowPoke = 1";
            return NULL;
        }
    }
    return kernel ? "kernel" : "poke";
}

static int pci_rd(ULONG target, ULONG off, ULONG *val)
{
    vcr_pci_op op;
    memset(&op, 0, sizeof op);
    op.target = target;
    op.offset = off;
    op.size = 4;
    if (esc(VCR_ESC_PCI, &op, sizeof op, &op, sizeof op) <= 0)
        return 0;
    *val = op.value;
    return 1;
}

/* ---- where fbshot's reads come from -----------------------------------------
 * The default: the display driver - VCR_ESC_INFO, the HWCEXT mapping of the
 * registers and memBase1, and VCR_ESC_PCI. `--probe`: vcrprobe.sys alone, no
 * GDI and no escape, because every escape runs under win32k's display lock and
 * a Direct3D game holding it parks the escape in the kernel for good
 * (include/vcr_fbshot.h, "fbshot --probe"). */
typedef struct fb_io {
    int probe;
    HANDLE h;                       /* \\.\VcrProbe */
    volatile UCHAR *regs, *lfb;     /* the HWCEXT mappings */
    ULONG bus, dev, device;         /* the board, function 0 (probe) */
    ULONG bar0, bar1;               /* physical (probe) */
    ULONG fb_per_chip;              /* vcr-kmd's MemorySize (probe) */
    ULONG ioctls, errors;
} fb_io;

/* one dword-aligned read of <= 4 KB of physical memory, through vcrprobe.sys */
static int fb_probe_mem(fb_io *io, ULONG phys, void *dst, ULONG len)
{
    static vcr_probe_mem q;
    DWORD got = 0;
    memset(&q, 0, sizeof q);
    q.phys = phys;
    q.len = len;
    io->ioctls++;
    if (!DeviceIoControl(io->h, IOCTL_VCRPROBE_MEM, &q, sizeof q, &q, sizeof q, &got, NULL) ||
        got != sizeof q) {
        io->errors++;
        return 0;
    }
    memcpy(dst, q.data, len);
    return 1;
}

/* `len` bytes of function 0's config space, through the HAL (never raw
 * 0xCF8 cycles: those race the HAL's own) */
static int fb_probe_cfg(fb_io *io, ULONG bus, ULONG dev, ULONG off, ULONG len, unsigned char *dst)
{
    static vcr_probe_pci q;
    DWORD got = 0;
    memset(&q, 0, sizeof q);
    q.bus = bus;
    q.dev = dev;
    q.offset = off;
    q.len = len;
    io->ioctls++;
    if (!DeviceIoControl(io->h, IOCTL_VCRPROBE_PCI, &q, sizeof q, &q, sizeof q, &got, NULL) ||
        q.got < len)
        return 0;
    memcpy(dst, q.data, len);
    return 1;
}

/* HardwareInformation.MemorySize of the video key whose AdapterString is
 * vcr-kmd's (DEVICEMAP\VIDEO names each key as \Registry\Machine\System\...).
 * 0 when there is none: another driver's MemorySize means something else. */
static ULONG fb_probe_memsize(void)
{
    HKEY map, k;
    char name[256], val[512];
    unsigned char as[128];
    DWORD i, nlen, vlen, type, alen, mlen, mem = 0;
    LONG r;
    if (RegOpenKeyExA(HKEY_LOCAL_MACHINE, "HARDWARE\\DEVICEMAP\\VIDEO", 0, KEY_READ, &map) !=
        ERROR_SUCCESS)
        return 0;
    for (i = 0;; i++) {
        const char *sub;
        nlen = sizeof name;
        vlen = sizeof val - 1;
        r = RegEnumValueA(map, i, name, &nlen, NULL, &type, (LPBYTE)val, &vlen);
        if (r == ERROR_NO_MORE_ITEMS)
            break;
        if (r != ERROR_SUCCESS || type != REG_SZ)
            continue;
        val[vlen] = 0;
        sub = vcr_fb_hklm_subkey(val);
        if (!sub || RegOpenKeyExA(HKEY_LOCAL_MACHINE, sub, 0, KEY_READ, &k) != ERROR_SUCCESS)
            continue;
        alen = sizeof as;
        mlen = sizeof mem;
        if (RegQueryValueExA(k, "HardwareInformation.AdapterString", NULL, NULL, as, &alen) ==
                ERROR_SUCCESS &&
            vcr_fb_probe_is_vcrkmd(as, alen) &&
            RegQueryValueExA(k, "HardwareInformation.MemorySize", NULL, NULL, (LPBYTE)&mem,
                             &mlen) == ERROR_SUCCESS &&
            mlen == sizeof mem) {
            RegCloseKey(k);
            break;
        }
        mem = 0;
        RegCloseKey(k);
    }
    RegCloseKey(map);
    return mem;
}

/* the board: the first 3dfx display chip the HAL lists, its two BARs, and
 * vcr-kmd's memory per chip */
static int fb_probe_open(fb_io *io, const char **why)
{
    unsigned char cfg[0x18];
    ULONG bus, dev;
    io->h = CreateFileA("\\\\.\\VcrProbe", GENERIC_READ | GENERIC_WRITE, 0, NULL, OPEN_EXISTING,
                        0, NULL);
    if (io->h == INVALID_HANDLE_VALUE) {
        *why = "\\\\.\\VcrProbe is not loaded: sc create vcrprobe type= kernel start= demand "
               "binPath= C:\\\\vcr\\\\vcrprobe.sys, then sc start vcrprobe";
        return 0;
    }
    for (bus = 0; bus < VCR_FB_PROBE_BUSES; bus++)
        for (dev = 0; dev < 32; dev++)
            if (fb_probe_cfg(io, bus, dev, 0, sizeof cfg, cfg) && vcr_fb_probe_is_board(cfg)) {
                io->bus = bus;
                io->dev = dev;
                io->device = cfg[2] | (ULONG)cfg[3] << 8;
                io->bar0 = *(ULONG *)(cfg + 0x10);
                io->bar1 = *(ULONG *)(cfg + 0x14);
                goto found;
            }
    *why = "no 3dfx display chip on PCI buses 0-15";
    return 0;
found:
    if ((io->bar0 & 1) || (io->bar1 & 1) || !(io->bar0 & ~0xfUL) || !(io->bar1 & ~0xfUL)) {
        *why = "the board's BAR0/BAR1 are not memory BARs";
        return 0;
    }
    io->bar0 &= ~0xfUL;
    io->bar1 &= ~0xfUL;
    io->fb_per_chip = fb_probe_memsize();
    if (!io->fb_per_chip) {
        *why = "no vcr-kmd video key with HardwareInformation.MemorySize - the probe path "
               "knows memBase1's extent only from vcr-kmd";
        return 0;
    }
    return 1;
}

static void fb_io_close(fb_io *io)
{
    if (!io->probe)
        hwc_close();
    else if (io->h && io->h != INVALID_HANDLE_VALUE)
        CloseHandle(io->h);
}

/* a register of the master, by its offset in memBase0 */
static int fb_reg(fb_io *io, ULONG off, ULONG *v)
{
    if (!io->probe) {
        *v = *(volatile ULONG *)(io->regs + off);
        return 1;
    }
    return fb_probe_mem(io, io->bar0 + off, v, 4);
}

/* the master's cfgSliLfbCtrl and cfgAALfbCtrl: the AA gate's two registers */
static int fb_sliaa(fb_io *io, ULONG *sli, ULONG *aa)
{
    unsigned char c[VCR_CFG_AALFBCTRL + 4 - VCR_CFG_SLILFBCTRL];
    if (!io->probe)
        return pci_rd(0, VCR_CFG_SLILFBCTRL, sli) && pci_rd(0, VCR_CFG_AALFBCTRL, aa);
    if (!fb_probe_cfg(io, io->bus, io->dev, VCR_CFG_SLILFBCTRL, sizeof c, c))
        return 0;
    *sli = *(ULONG *)c;
    *aa = *(ULONG *)(c + (VCR_CFG_AALFBCTRL - VCR_CFG_SLILFBCTRL));
    return 1;
}

/* `run` bytes of memBase1 from `off` */
static int fb_lfb(fb_io *io, ULONG off, unsigned char *dst, ULONG run)
{
    static unsigned char chunk[VCR_FB_PROBE_CHUNK];
    if (!io->probe) {
        memcpy(dst, (const void *)(io->lfb + off), run);
        return 1;
    }
    while (run) {
        unsigned long alen, skip, take;
        unsigned long a = vcr_fb_probe_chunk(off, run, &alen, &skip, &take);
        if (!fb_probe_mem(io, io->bar1 + a, chunk, alen))
            return 0;
        memcpy(dst, chunk + skip, take);
        dst += take;
        off += take;
        run -= take;
    }
    return 1;
}

/* Read-only: registers through the HWC mapping and config reads, then the
 * scanned-out memory through memBase1 as include/vcr_fbshot.h plans it - raw
 * memory below lfbMemoryConfig's tile aperture, and a tiled Glide buffer
 * through the aperture, where the chips hand over their SLI bands themselves.
 * The start register is read again before every line: when the game flips,
 * the rest of the picture comes from the new front buffer (counted in
 * "flips"), so no line is taken from a buffer being drawn. Writes a 24-bit
 * BMP to `path`. Nothing is read from memBase1 while multi-chip AA is live:
 * on a multi-chip board the master's cfgSliLfbCtrl / cfgAALfbCtrl are read
 * whatever the kernel's session count says, and read AGAIN before the first
 * line, at every flip followed and every VCR_FB_RECHECK_LINES lines - the
 * read stops ("ok":false, "stopped_at_line") the moment the gate says no
 * (an LFB read in an AA configuration once froze this board hard). A frame
 * with lines left black (a buffer flipped to that did not plan) is written
 * but reported "ok":false, "partial":true. (integration review, 2026-09-28) */
static int cmd_fbshot(const char *path, int probe, int want_clut)
{
    static unsigned long clut[256];
    hwc_state st;
    MEMORY_BASIC_INFORMATION mbi;
    ULONG vpc = 0, lmc = 0, stride_reg = 0, ss = 0, sreg = 0;
    ULONG fmt, start_off, cur, x, y, xb, rowbytes, lfb_len, limit;
    ULONG sli_ctrl = 0, aa_ctrl = 0, sli_chips, board_chips, bufs[4], stop_line = 0;
    double luma = 0;
    int overlay, have_info, have_cfg = 0, gate, flips = 0, unmapped = 0, nbufs = 0, planned, i;
    int multi, rechecks = 0, stop_gate = 0, read_errors = 0;
    unsigned pitch_bpp = 0;
    const char *layer, *clut_src = NULL, *clut_why = NULL, *why = NULL;
    /* 15-32 bpp: the colour table the layer reads, applied per channel
     * (include/vcr_fbshot.h vcr_fb_clut_*); tc_src NULL = not applied */
    const char *tc_src = NULL, *tc_why = NULL;
    int tc_kind = 0, tc_bypass = 0, tc_exact = 0, is_overlay;
    unsigned tc_first = 0;
    unsigned char *line, *bmp;
    FILE *f;
    vcr_info v;
    vcr_fb_layer l;
    vcr_fb_aperture ap;
    vcr_fb_plan plan, next;
    fb_io io;

    memset(&v, 0, sizeof v);
    memset(&io, 0, sizeof io);
    io.probe = probe;
    if (probe) {
        /* vcrprobe.sys alone: no GDI, no escape (include/vcr_fbshot.h) */
        if (!fb_probe_open(&io, &why)) {
            fb_io_close(&io);
            return fail("fbshot", why);
        }
        have_info = 0;
        /* no kernel session count: SLI is what the register's units say */
        sli_chips = 0;
        /* a Napalm part counts as multi-chip: the SLI/AA registers are read */
        board_chips = vcr_fb_probe_board_chips(io.device);
    } else {
        have_info = esc(VCR_ESC_INFO, NULL, 0, &v, sizeof v) > 0;
        if (!hwc_open(&st, 0))
            return fail("fbshot", "HWCEXT mapping refused");
        io.regs = (volatile UCHAR *)(ULONG_PTR)st.base0;
        io.lfb = (volatile UCHAR *)(ULONG_PTR)st.base1;
        /* the chips in a live SLI/AA session: our kernel says; any other driver
         * on a multi-chip board is an unknown (refused below) */
        sli_chips = have_info ? v.sli_chips : (st.nchips > 1 ? 0xffffffffUL : 0);
        /* the chips on the CARD: on a multi-chip Napalm board the master's two
         * SLI/AA registers are read whatever the kernel's session count says -
         * an AA read hand-off it did not set up freezes the board the same */
        board_chips = have_info ? v.nchips : 0;
        if ((ULONG)st.nchips > board_chips)
            board_chips = st.nchips;
    }
    multi = board_chips > 1 || sli_chips > 1;
    if (multi && (have_info || io.probe))
        have_cfg = fb_sliaa(&io, &sli_ctrl, &aa_ctrl);
    gate = vcr_fb_mb1_gate_board(board_chips, sli_chips, have_cfg, sli_ctrl, aa_ctrl);

    fb_reg(&io, VCR_R_VIDPROCCFG, &vpc);
    fb_reg(&io, VCR_R_LFBMEMORYCONFIG, &lmc);
    fb_reg(&io, VCR_R_VIDDESKTOPOVERLAYSTRIDE, &stride_reg);
    fb_reg(&io, VCR_R_VIDSCREENSIZE, &ss);
    if (io.errors) {
        fb_io_close(&io);
        return fail("fbshot", "vcrprobe.sys refused a register read");
    }
    overlay = (vpc & VCR_VPC_OVERLAY_EN) != 0;
    memset(&l, 0, sizeof l);
    l.w = ss & 0xfff;
    l.h = ss >> 12 & 0xfff;
    if (!(vpc & VCR_VPC_DESKTOP_EN) && overlay) {
        /* a fullscreen Glide game: its front buffer is scanned out through
         * the overlay (include/vcr_fbshot.h) */
        layer = "overlay";
        start_off = VCR_R_VIDCURROVERLAYSTARTADDR;
        l.tiled = (vpc & VCR_VPC_OVERLAY_TILED_EN) != 0;
        l.stride = vcr_fb_overlay_stride(stride_reg);
        fmt = vcr_fb_overlay_fmt(vpc);
        pitch_bpp = vcr_fb_overlay_bytespp(vcr_fb_pitch(l.stride, l.tiled), l.w);
    } else {
        layer = (vpc & VCR_VPC_DESKTOP_EN) ? "desktop" : "none";
        start_off = VCR_R_VIDDESKTOPSTARTADDR;
        l.tiled = (vpc & VCR_VPC_DESKTOP_TILED_EN) != 0;
        l.stride = stride_reg & 0x7fff;
        fmt = (vpc & VCR_VPC_DESKTOP_FMT_MASK) >> VCR_VPC_DESKTOP_FMT_SHIFT;
    }
    l.bpp = vcr_fb_bytespp(fmt);
    fb_reg(&io, start_off, &sreg);
    cur = l.start = vcr_fb_start(sreg);
    bufs[nbufs++] = cur;

    memset(&ap, 0, sizeof ap);
    ap.base = vcr_fb_ap_base(lmc);
    ap.lfb_stride = vcr_fb_ap_lfb_stride(lmc);
    ap.tile_stride = vcr_fb_ap_tile_stride(lmc);
    ap.sli_shift = have_cfg ? vcr_fb_sli_shift(sli_ctrl) : 0;

    /* memBase1 decodes twice the memory a chip has (vcr_sli.h fb_bytes) */
    if (io.probe)
        lfb_len = io.fb_per_chip * 2;   /* the miniport keeps it to half of BAR1 */
    else
        lfb_len = VirtualQuery((LPCVOID)io.lfb, &mbi, sizeof mbi) ? (ULONG)mbi.RegionSize : 0;
    limit = lfb_len;
    if (have_info && v.fb_per_chip && v.fb_per_chip * 2 < limit)
        limit = v.fb_per_chip * 2;
    vcr_fb_plan_make(&plan, &l, &ap, limit);
    if (!lfb_len)
        plan.method = VCR_FB_R_RANGE;

    printf("{\"cmd\":\"fbshot\",\"vidProcCfg\":\"%08lx\",\"start\":\"%08lx\",\"stride\":\"%08lx\","
           "\"w\":%u,\"h\":%u,\"fmt\":%lu,\"tiled\":%d,\"overlay\":%d,\"sli_active\":%d,"
           "\"lfb_view\":%lu,\"layer\":\"%s\",\"lfbMemoryConfig\":\"%08lx\",\"ap_base\":\"%08lx\","
           "\"ap_line\":%lu,\"ap_tiles\":%lu,\"board_chips\":%lu,\"sli_chips\":%ld,\"cfgSliLfbCtrl\":\"%08lx\","
           "\"cfgAALfbCtrl\":\"%08lx\",\"sli_shift\":%u,\"pitch_bpp\":%u,\"gate\":\"%s\","
           "\"method\":\"%s\",\"mb1_first\":\"%08lx\",\"mb1_end\":\"%08lx\",\"limit\":\"%08lx\",",
           vpc, l.start, l.stride, l.w, l.h, fmt, l.tiled, overlay,
           have_info ? (int)v.sli_active : -1, lfb_len, layer, lmc, ap.base, ap.lfb_stride,
           ap.tile_stride, board_chips, sli_chips == 0xffffffffUL ? -1L : (long)sli_chips,
           sli_ctrl, aa_ctrl,
           ap.sli_shift, pitch_bpp, vcr_fb_gate_name(gate), vcr_fb_method_name(plan.method),
           plan.first, plan.end, limit);
    if (io.probe)
        printf("\"io\":\"probe\",\"pci\":\"%lu:%lu.0\",\"device\":\"%04lx\",\"bar0\":\"%08lx\","
               "\"bar1\":\"%08lx\",\"fb_per_chip\":%lu,", io.bus, io.dev, io.device, io.bar0,
               io.bar1, io.fb_per_chip);
    else
        printf("\"io\":\"hwcext\",");
    if (gate || plan.method <= 0 || !strcmp(layer, "none")) {
        printf("\"ok\":false,\"error\":\"%s\"}\n",
               gate ? vcr_fb_gate_name(gate)
               : !strcmp(layer, "none") ? "neither the desktop nor the overlay is on"
               : vcr_fb_method_name(plan.method));
        fb_io_close(&io);
        return 1;
    }
    fflush(stdout);             /* what it was about to read, should the read go wrong */

    is_overlay = !strcmp(layer, "overlay");
    tc_first = vcr_fb_clut_first(vpc, is_overlay);
    tc_bypass = vcr_fb_clut_bypassed(vpc, is_overlay);
    tc_exact = vcr_fb_clut_exact(fmt, vpc, is_overlay);
    if (fmt == VCR_VPC_FMT_PAL8 && io.probe) {
        clut_why = "the probe path writes nothing, and reading the CLUT writes dacAddr: "
                   "8 bpp comes out greyscale";
    } else if (fmt == VCR_VPC_FMT_PAL8) {
        int kernel = have_info && (v.flags & VCR_INFO_F_CLUT_READ);
        clut_src = clut_read(vpc & VCR_VPC_DESKTOP_CLUT_SELECT ? 256 : 0, kernel, clut, &clut_why);
    } else if (!tc_bypass) {
        /* 15-32 bpp through a table that is NOT bypassed: the monitor gets
         * entry[r].red, entry[g].green, entry[b].blue - read it, or say the
         * colours are unverified, in the JSON (include/vcr_fbshot.h,
         * 2026-12-14; never on stderr: the agent's EXEC gives a child ONE pipe
         * for both, and a banner there would split the JSON object). Only the
         * kernel's read-only kind (no dacAddr left moved), and with the
         * overlay on (a Glide session) only when asked: Glide writes the DAC
         * from user mode, and a read that lands between its dacAddr and its
         * dacData can put that gamma write into ANOTHER entry of the live
         * table, there until the next full load (include/vcr_clutread.h) */
        if (io.probe)
            tc_why = "--probe reads no CLUT (a CLUT read writes dacAddr)";
        else if (!have_info || !(v.flags & VCR_INFO_F_CLUT_READ))
            tc_why = "the miniport's read-only CLUT kind is off (Diag\\\\ClutRead = 1, at boot)";
        else if ((vpc & VCR_VPC_OVERLAY_EN) && !want_clut)
            tc_why = "the overlay is on (a Glide session): its CLUT is read only with --clut - a "
                     "read racing one of Glide's gamma loads can misplace that write in the live table";
        else if ((tc_src = clut_read(tc_first, 1, clut, &tc_why)) != NULL)
            tc_kind = vcr_fb_clut_kind(clut);
    }
    rowbytes = plan.rowbytes;
    line = (unsigned char *)calloc(rowbytes, 1);
    bmp = (unsigned char *)calloc((l.w * 3 + 3) & ~3u, l.h);
    if (!line || !bmp) {
        printf("\"ok\":false,\"error\":\"out of memory\"}\n");
        fb_io_close(&io);
        return 1;
    }
    planned = 1;
    for (y = 0; y < l.h; y++) {
        /* a probe read that failed is not a flip */
        ULONG s = fb_reg(&io, start_off, &sreg) ? vcr_fb_start(sreg) : cur;
        unsigned char *row = bmp + (l.h - 1 - y) * ((l.w * 3 + 3) & ~3u);
        int flipped = s != cur;
        if (flipped) {
            /* a flip: follow the new front buffer from this line on */
            flips++;
            cur = s;
            l.start = s;
            planned = vcr_fb_plan_make(&next, &l, &ap, limit) > 0;
            if (planned)
                plan = next;
            for (i = 0; i < nbufs && bufs[i] != s; i++)
                ;
            if (i == nbufs && nbufs < 4)
                bufs[nbufs++] = s;
        }
        if (multi && vcr_fb_recheck_due(y, flipped)) {
            /* the gate again, from the registers as they are NOW - before
             * this line's memBase1 read (include/vcr_fbshot.h) */
            ULONG s2 = 0, a2 = 0;
            int hc = fb_sliaa(&io, &s2, &a2);
            rechecks++;
            stop_gate = vcr_fb_mb1_recheck(board_chips, sli_chips, hc, s2, a2, ap.sli_shift);
            if (stop_gate) {
                stop_line = y;
                sli_ctrl = s2;
                aa_ctrl = a2;
                break;
            }
        }
        if (!planned) {
            unmapped++;         /* left black: the new buffer did not plan */
            continue;
        }
        for (xb = 0; xb < rowbytes;) {
            ULONG run;
            ULONG off = vcr_fb_plan_addr(&plan, xb, y, &run);
            if (!fb_lfb(&io, off, line + xb, run)) {
                memset(line + xb, 0, run);      /* a probe read refused: left black */
                read_errors++;
            }
            xb += run;
        }
        for (x = 0; x < l.w; x++) {
            unsigned long c = vcr_fb_rgb(fmt, line + x * l.bpp, clut_src ? clut : NULL);
            unsigned char *d = row + x * 3;
            if (tc_src)
                c = vcr_fb_clut_apply(c, clut);     /* what the DAC is fed */
            d[0] = (unsigned char)c;
            d[1] = (unsigned char)(c >> 8);
            d[2] = (unsigned char)(c >> 16);
            luma += (0.299 * (c >> 16 & 255) + 0.587 * (c >> 8 & 255) + 0.114 * (c & 255));
        }
    }
    fb_io_close(&io);
    if (stop_gate) {
        /* nothing more was read: no picture of a frame that was not taken */
        free(line);
        free(bmp);
        printf("\"ok\":false,\"stopped_at_line\":%lu,\"rechecks\":%d,\"flips\":%d,"
               "\"cfgSliLfbCtrl_now\":\"%08lx\",\"cfgAALfbCtrl_now\":\"%08lx\",\"error\":\"%s\"}\n",
               stop_line, rechecks, flips, sli_ctrl, aa_ctrl, vcr_fb_gate_name(stop_gate));
        return 1;
    }
    f = fopen(path, "wb");
    if (!f) {
        printf("\"ok\":false,\"error\":\"cannot write the BMP\"}\n");
        free(line);
        free(bmp);
        return 1;
    }
    {
        ULONG img = ((l.w * 3 + 3) & ~3u) * l.h;
        unsigned char hd[54];
        memset(hd, 0, sizeof hd);
        hd[0] = 'B'; hd[1] = 'M';
        *(ULONG *)(hd + 2) = 54 + img;
        *(ULONG *)(hd + 10) = 54;
        *(ULONG *)(hd + 14) = 40;
        *(LONG *)(hd + 18) = (LONG)l.w;
        *(LONG *)(hd + 22) = (LONG)l.h;
        *(USHORT *)(hd + 26) = 1;
        *(USHORT *)(hd + 28) = 24;
        *(ULONG *)(hd + 34) = img;
        fwrite(hd, 1, sizeof hd, f);
        fwrite(bmp, 1, img, f);
    }
    fclose(f);
    free(line);
    free(bmp);
    /* a line left black is not a picture of the frame: written, and said */
    printf("\"ok\":%s,%s%s\"flips\":%d,\"rechecks\":%d,\"read_errors\":%d,\"buffers\":[",
           unmapped || read_errors ? "false" : "true",
           unmapped ? "\"partial\":true,\"error\":\"lines left black: a buffer the game flipped "
                      "to did not plan\"," : "",
           !unmapped && read_errors ? "\"partial\":true,\"error\":\"vcrprobe.sys refused reads: "
                                      "those runs are black\"," : "",
           flips, rechecks, read_errors);
    for (i = 0; i < nbufs; i++)
        printf("%s\"%08lx\"", i ? "," : "", bufs[i]);
    printf("],\"unmapped_lines\":%d,\"clut\":%d,\"clut_source\":\"%s\",", unmapped,
           clut_src != NULL, clut_src ? clut_src : fmt == VCR_VPC_FMT_PAL8 ? "none" : "n/a");
    if (clut_why)
        printf("\"clut_error\":\"%s\",", clut_why);
    /* 15-32 bpp: was the colour table applied, and what is in it */
    if (fmt != VCR_VPC_FMT_PAL8) {
        printf("\"tc_clut_bank\":%u,\"tc_clut_bypass\":%d,\"tc_clut_applied\":%s,",
               tc_first / 256, tc_bypass, tc_src ? "true" : "false");
        /* applied at 15/16 bpp (or through a filtering overlay) the picture is
         * an approximation; tc_clut_kind stays exact (vcr_fb_clut_exact) */
        if (tc_src)
            printf("\"tc_clut_exact\":%s,", tc_exact ? "true" : "false");
        if (tc_src)
            printf("\"tc_clut_kind\":\"%s\",\"tc_clut_1\":\"%06lx\",\"tc_clut_7\":\"%06lx\","
                   "\"tc_clut_128\":\"%06lx\",\"tc_clut_255\":\"%06lx\",",
                   vcr_fb_clut_kind_name(tc_kind), clut[1], clut[7], clut[128], clut[255]);
        else if (!tc_bypass)
            printf("\"colours\":\"UNVERIFIED - the colour table was not applied: %s\",",
                   tc_why ? tc_why : "not read");
    }
    printf("\"mean_luma\":%.1f,\"probe_ioctls\":%lu,\"path\":\"", luma / ((double)l.w * l.h),
           io.ioctls);
    for (; *path; path++)
        printf(*path == '\\' ? "\\\\" : "%c", *path);
    printf("\"}\n");
    return unmapped || read_errors ? 1 : 0;
}

static int cmd_hwc(void)
{
    hwc_state st;
    int ok = hwc_open(&st, 1);
    if (ok)
        hwc_close();
    return ok ? 0 : 1;
}

/* The IO registers through the mapping. NOT the VGA registers: measured on
 * the V5 6000 (2026-09-25), the MMIO alias of 0xb0-0xdf does not read back -
 * CRTC reads 0 and 0xcc returns the status byte - so VGA state is only
 * reachable through the I/O BAR, i.e. from the kernel (`vcrctl snapshot` on
 * our driver). */
static int cmd_hwcregs(const char *tag)
{
    hwc_state st;
    volatile UCHAR *b;
    int i;
    DEVMODEA dm;
    if (!hwc_open(&st, 0))
        return fail("hwcregs", "HWCEXT mapping refused");
    b = (volatile UCHAR *)(ULONG_PTR)st.base0;
    memset(&dm, 0, sizeof dm);
    dm.dmSize = sizeof dm;
    EnumDisplaySettingsA(NULL, ENUM_CURRENT_SETTINGS, &dm);
    printf("{\"cmd\":\"hwcregs\",\"ok\":true,\"tag\":\"%s\",\"mode\":\"%lux%lux%lu@%lu\","
           "\"device\":\"%04lx\",\"io\":[", tag, dm.dmPelsWidth, dm.dmPelsHeight,
           dm.dmBitsPerPel, dm.dmDisplayFrequency, st.device);
    for (i = 0; i < 64; i++)
        printf("%s\"%08lx\"", i ? "," : "", *(volatile ULONG *)(b + i * 4));
    printf("]");
    {
        vcr_probe_vga v;
        if (probe_vga(&v)) {
            printf(",\"vga\":");
            print_vga_json(&v);
        }
    }
    printf("}\n");
    hwc_close();
    return 0;
}

/* `aafilter`: the overlay scaler of every chip, read while a game runs. The
 * master's register page through GETLINEARADDR (hwc_open), each slave's
 * through GET_SLAVE_REGS - the same 4 KB pages our Glide's FX_GLIDE_AA_FILTER
 * writes through. Reads only; the mapping is released before the exit
 * (UNMAP). cfgVideoCtrl0 (our driver's PCI read, no AllowPoke) shows each
 * chip's place in the merge: a feeder carries ENHANCED_VIDEO_SLV and PIPE. */
static int cmd_aafilter(void)
{
    hwc_state st;
    vcr_hwc_req rq;
    vcr_hwc_res rs;
    ULONG c, base[4], resolve = 0;
    int n;

    if (!hwc_open(&st, 0))
        return fail("aafilter", "HWCEXT mapping refused");
    if (st.nchips < 1 || st.nchips > 4)
        st.nchips = 1;
    memset(base, 0, sizeof base);
    base[0] = st.base0;
    for (c = 1; c < st.nchips; c++) {
        memset(&rq, 0, sizeof rq);
        memset(&rs, 0, sizeof rs);
        rq.opt.slaveReg.DeviceId = c;
        n = hwc(VCR_HWC_GET_SLAVE_REGS, &rq, &rs);
        if (n > 0 && rs.resStatus == 1)
            base[c] = rs.opt.slaveReg.Regs[0];
    }
    printf("{\"cmd\":\"aafilter\",\"ok\":true,\"chips\":%lu,\"chip\":[", st.nchips);
    for (c = 0; c < st.nchips; c++) {
        volatile UCHAR *b = (volatile UCHAR *)(ULONG_PTR)base[c];
        vcr_pci_op op;
        vcr_aaf_chip a;
        ULONG cfg, size, dudx, dudxofs, dvdy, dvdyofs, thold, stride, vc0 = 0;
        int have_vc0;
        if (c)
            printf(",");
        if (!b) {
            printf("{\"chip\":%lu,\"mapped\":false}", c);
            continue;
        }
        cfg = *(volatile ULONG *)(b + VCR_R_VIDPROCCFG);
        size = *(volatile ULONG *)(b + VCR_R_VIDSCREENSIZE);
        dudx = *(volatile ULONG *)(b + VCR_R_VIDOVERLAYDUDX);
        dudxofs = *(volatile ULONG *)(b + VCR_R_VIDOVERLAYDUDXOFFSETSRCWIDTH);
        dvdy = *(volatile ULONG *)(b + VCR_R_VIDOVERLAYDVDY);
        dvdyofs = *(volatile ULONG *)(b + VCR_R_VIDOVERLAYDVDYOFFSET);
        thold = *(volatile ULONG *)(b + VCR_R_VIDPIXELBUFTHOLD);
        stride = *(volatile ULONG *)(b + VCR_R_VIDDESKTOPOVERLAYSTRIDE);
        memset(&op, 0, sizeof op);
        op.target = c;
        op.offset = VCR_CFG_VIDEOCTRL0;
        op.size = 4;
        have_vc0 = esc(VCR_ESC_PCI, &op, sizeof op, &op, sizeof op) > 0;
        if (have_vc0)
            vc0 = op.value;
        vcr_aaf_decode(cfg, size, dudx, dudxofs, dvdy, dvdyofs, &a);
        if (a.kind == VCR_AAF_RESOLVE)
            resolve |= 1u << c;
        printf("{\"chip\":%lu,\"mapped\":true,\"state\":\"%s\",\"filter\":\"%s\","
               "\"hscale\":%u,\"vscale\":%u,\"step_x\":\"%05x\",\"step_y\":\"%05x\","
               "\"phase_x\":\"%05x\",\"phase_y\":\"%05x\",\"screen\":\"%ux%u\",\"video2x\":%u,"
               "\"processor\":%u,\"vidProcCfg\":\"%08lx\",\"vidOverlayDudx\":\"%08lx\","
               "\"vidOverlayDudxOffsetSrcWidth\":\"%08lx\",\"vidOverlayDvdy\":\"%08lx\","
               "\"vidOverlayDvdyOffset\":\"%08lx\",\"vidPixelBufThold\":\"%08lx\","
               "\"vidDesktopOverlayStride\":\"%08lx\",\"cfgVideoCtrl0\":",
               c, vcr_aaf_kind_name(a.kind), vcr_aaf_filter_name(a.filter), a.hscale, a.vscale,
               a.stepx, a.stepy, a.phasex, a.phasey, a.width, a.height, a.video2x, a.processor,
               cfg, dudx, dudxofs, dvdy, dvdyofs, thold, stride);
        if (have_vc0)
            printf("\"%08lx\"}", vc0);
        else
            printf("null}");
    }
    printf("],\"resolve_chips\":\"%lx\"}\n", resolve);
    hwc_close();
    return 0;
}

static int cmd_golden(DWORD w, DWORD h, DWORD bpp, DWORD hz)
{
    char tag[64];
    LONG r = set_mode(w, h, bpp, hz);
    if (r == CDS_NOT_MADE) {
        printf("{\"cmd\":\"golden\",\"ok\":false,\"error\":\"%s\","
               "\"asked\":\"%lux%lux%lu@%lu\"}\n", g_vcr_pace_why, w, h, bpp, hz);
        return 1;
    }
    if (r != DISP_CHANGE_SUCCESSFUL) {
        printf("{\"cmd\":\"golden\",\"ok\":false,\"error\":\"ChangeDisplaySettings %ld\","
               "\"asked\":\"%lux%lux%lu@%lu\"}\n", r, w, h, bpp, hz);
        return 1;
    }
    Sleep(1500);
    _snprintf(tag, sizeof tag, "%lux%lux%lu@%lu", w, h, bpp, hz);
    return cmd_hwcregs(tag);
}

/* GDI draws a pattern, reads it back, and counts mismatches per colour band.
 * A mode switch makes the desktop repaint asynchronously, which can land
 * between the draw and the read-back (seen once in 112 modes in the VM), so
 * settle first and retry: a driver fault fails every attempt the same way. */
/* What a colour reads back as at the current depth: 16 bpp keeps 5-6-5 bits
 * and GDI expands them by shifting, so pure red reads 248,0,0 on ANY driver.
 * Tolerate exactly that quantisation - nothing looser. */
static ULONG g_first_bad_got, g_first_bad_want;
static int g_first_bad_x = -1, g_first_bad_y = -1;

static int color_ok(COLORREF got, COLORREF want, int bpp)
{
    int tol = bpp == 16 ? 8 : 0, i;
    for (i = 0; i < 3; i++) {
        int g = (got >> (8 * i)) & 0xff, w = (want >> (8 * i)) & 0xff;
        if (g > w || w - g > tol)
            return 0;
    }
    return 1;
}

/* Draw into OUR OWN topmost popup, never the bare screen DC: after a mode
 * switch Explorer repaints and re-arranges the desktop for seconds, and a
 * pattern FillRect'ed onto GetDC(NULL) was painted over before it could be
 * read back (every sample at (0,0) read the desktop background, on .124). */
static HWND test_window(void)
{
    static HWND w;
    MSG msg;
    if (!w) {
        w = CreateWindowExA(WS_EX_TOPMOST | WS_EX_TOOLWINDOW, "STATIC", "",
                            WS_POPUP | WS_VISIBLE, 0, 0, 256, 64, NULL, NULL,
                            GetModuleHandleA(NULL), NULL);
        SetWindowPos(w, HWND_TOPMOST, 0, 0, 256, 64, SWP_SHOWWINDOW);
    }
    UpdateWindow(w);
    while (PeekMessageA(&msg, NULL, 0, 0, PM_REMOVE)) {
        TranslateMessage(&msg);
        DispatchMessageA(&msg);
    }
    return w;
}

static int gdi_once(int band_bad[4])
{
    int bpp = GetDeviceCaps(g_dc, BITSPIXEL);
    HWND wnd = test_window();
    HDC wdc = GetDC(wnd), mem;
    HBITMAP bm;
    int x, y, bad = 0;
    static const COLORREF c[4] = { RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255),
                                   RGB(255, 255, 255) };
    for (y = 0; y < 4; y++) {
        HBRUSH br = CreateSolidBrush(c[y]);
        RECT r;
        r.left = 0;
        r.top = y * 16;
        r.right = 256;
        r.bottom = y * 16 + 16;
        FillRect(wdc, &r, br);
        DeleteObject(br);
        band_bad[y] = 0;
    }
    GdiFlush();
    mem = CreateCompatibleDC(wdc);
    bm = CreateCompatibleBitmap(wdc, 256, 64);
    SelectObject(mem, bm);
    BitBlt(mem, 0, 0, 256, 64, wdc, 0, 0, SRCCOPY);
    for (y = 0; y < 64; y += 3)
        for (x = 0; x < 256; x += 7)
            if (!color_ok(GetPixel(mem, x, y), c[y / 16], bpp)) {
                if (!bad) {
                    g_first_bad_got = GetPixel(mem, x, y);
                    g_first_bad_want = c[y / 16];
                    g_first_bad_x = x;
                    g_first_bad_y = y;
                }
                bad++;
                band_bad[y / 16]++;
            }
    DeleteDC(mem);
    DeleteObject(bm);
    ReleaseDC(wnd, wdc);
    return bad;
}

static int gdi_test(int band[4], int *attempts)
{
    int bad = 0, attempt;
    Sleep(400);
    for (attempt = 1; attempt <= 3; attempt++) {
        bad = gdi_once(band);
        if (!bad)
            break;
        Sleep(500);
    }
    *attempts = attempt > 3 ? 3 : attempt;
    return bad;
}

static int cmd_gdi(void)
{
    int band[4], bad = 0, attempt;
    Sleep(400);
    for (attempt = 1; attempt <= 3; attempt++) {
        bad = gdi_once(band);
        if (!bad)
            break;
        Sleep(500);
    }
    InvalidateRect(NULL, NULL, TRUE);
    printf("{\"cmd\":\"gdi\",\"ok\":%s,\"checked\":814,\"mismatches\":%d,\"attempts\":%d,"
           "\"band_mismatches\":[%d,%d,%d,%d]}\n", bad ? "false" : "true", bad,
           attempt > 3 ? 3 : attempt, band[0], band[1], band[2], band[3]);
    return bad ? 1 : 0;
}


/* The path Glide takes to its fullscreen mode (minihwc/win_mode.c):
 * DirectDrawCreate, EXCLUSIVE|FULLSCREEN, SetDisplayMode(w, h, bpp, refresh),
 * then RestoreDisplayMode. ddraw.dll is loaded at run time.
 * FOCUS: unlike the labs this needs no WM_ACTIVATEAPP handler. DirectDraw gives
 * the desktop back on a deactivation from its hook on the window's messages,
 * and this thread dispatches none between the switch in and the paced
 * restore (the hold is a Sleep inside vcr_pace.h), so a lost foreground cannot
 * make it switch behind the gate's back. Keep it that way: a message pump
 * added here needs the labs' handler too. */
typedef HRESULT (WINAPI *PFN_DDCREATEEX)(GUID *, LPVOID *, REFIID, IUnknown *);

static int cmd_ddraw(DWORD w, DWORD h, DWORD bpp, DWORD hz)
{
    static const GUID iid7 = { 0x15e65ec0, 0x3b9c, 0x11d2,
                               { 0xb9, 0x2f, 0x00, 0x60, 0x97, 0x97, 0xea, 0x5b } };
    HMODULE lib = LoadLibraryA("ddraw.dll");
    PFN_DDCREATEEX create = lib ? (PFN_DDCREATEEX)GetProcAddress(lib, "DirectDrawCreateEx") : NULL;
    LPDIRECTDRAW7 dd = NULL;
    HWND wnd;
    HRESULT hr, hr_coop = 0, hr_mode = 0, hr_restore = 0;
    DEVMODEA during;
    int switched = 0, left = 0;         /* left: the mode is left up for the exit hold */
    const char *why = NULL;             /* why vcr_pace.h refused a switch */

    if (!create)
        return fail("ddraw", "no DirectDrawCreateEx");
    wnd = CreateWindowExA(WS_EX_TOPMOST, "STATIC", "vcrctl ddraw", WS_POPUP | WS_VISIBLE,
                          0, 0, 64, 64, NULL, NULL, GetModuleHandleA(NULL), NULL);
    hr = create(NULL, (LPVOID *)&dd, &iid7, NULL);
    if (FAILED(hr) || !dd) {
        DestroyWindow(wnd);
        printf("{\"cmd\":\"ddraw\",\"ok\":false,\"step\":\"create\",\"hr\":\"%08lx\"}\n", hr);
        return 1;
    }
    hr_coop = IDirectDraw7_SetCooperativeLevel(dd, wnd, DDSCL_EXCLUSIVE | DDSCL_FULLSCREEN);
    if (SUCCEEDED(hr_coop)) {
        /* refused: no SetDisplayMode, and leaving exclusive mode below
         * changes no mode, since DirectDraw changed none */
        if (!vcr_pace_before_switch()) {
            why = g_vcr_pace_why;
        } else {
            hr_mode = IDirectDraw7_SetDisplayMode(dd, w, h, bpp, hz, 0);
            vcr_pace_after_switch();    /* recorded even if it failed: see set_mode */
            switched = 1;
        }
    }
    memset(&during, 0, sizeof during);
    during.dmSize = sizeof during;
    EnumDisplaySettingsA(NULL, ENUM_CURRENT_SETTINGS, &during);
    if (switched) {
        /* this was a fixed 500 ms: in and out of a mode inside a second, two
         * re-syncs the tube cannot finish. Now the mode is held for the floor.
         * Refused, it is not given back here by ANY route - RestoreDisplayMode,
         * leaving exclusive mode and the Release all would, unpaced - but left
         * for XP to revert at exit, after vcr_pace.h's exit hold */
        if (!vcr_pace_before_switch()) {
            why = g_vcr_pace_why;
            left = 1;
        } else {
            hr_restore = IDirectDraw7_RestoreDisplayMode(dd);
            pace_gave_back(SUCCEEDED(hr_restore));
            /* DirectDraw puts back a mode it changed when exclusive mode ends,
             * so after a FAILED restore, leaving exclusive mode can be a
             * second attempt at once - pace it as the switch it may be */
            if (FAILED(hr_restore) && !vcr_pace_before_switch()) {
                why = g_vcr_pace_why;
                left = 1;
            }
        }
    }
    if (!left) {
        IDirectDraw7_SetCooperativeLevel(dd, wnd, DDSCL_NORMAL);
        IDirectDraw7_Release(dd);
        if (FAILED(hr_restore))
            vcr_pace_after_switch();    /* state unknown: hold again before exit */
        DestroyWindow(wnd);
    }
    printf("{\"cmd\":\"ddraw\",\"ok\":%s,\"asked\":\"%lux%lux%lu@%lu\",\"coop\":\"%08lx\","
           "\"setmode\":\"%08lx\",\"restore\":\"%08lx\",\"during\":\"%lux%lux%lu@%lu\"",
           switched && !why && SUCCEEDED(hr_coop) && SUCCEEDED(hr_mode) && during.dmPelsWidth == w &&
           during.dmBitsPerPel == bpp ? "true" : "false",
           w, h, bpp, hz, hr_coop, hr_mode, hr_restore, during.dmPelsWidth,
           during.dmPelsHeight, during.dmBitsPerPel, during.dmDisplayFrequency);
    if (why)
        printf(",\"error\":\"%s\",\"left_for_exit\":%s", why, left ? "true" : "false");
    printf("}\n");
    return switched && !why && SUCCEEDED(hr_mode) ? 0 : 1;
}


/* One mode, proven inside ONE process: a CDS_FULLSCREEN mode is TEMPORARY and
 * XP restores the registry mode when the process that set it exits - measured
 * on .124: `setmode` then `modes` in a new process showed the old mode again.
 * A sweep that switched in one process and tested in the next tested the
 * desktop mode every time. So: switch, draw + read back, and read the
 * registers (VCR_ESC_SNAPSHOT) before this process ends. */

/* The flight recorder's next sequence number AFTER a mode: the host
 * attributes log entries to modes by these boundaries - and a switch that
 * FAILED is the one whose entries it most needs. */
static void print_log_next_seq(void)
{
    vcr_info v;
    memset(&v, 0, sizeof v);
    if (esc(VCR_ESC_INFO, NULL, 0, &v, sizeof v) > 0)
        printf(",\"log_next_seq\":%u", v.log_next_seq);
}

/* modetest_one's answer when vcr_pace.h refused the switch: nothing switched */
#define MODETEST_NOT_MADE 2

static int modetest_one(DWORD w, DWORD h, DWORD bpp, DWORD hz, int seq_index)
{
    static vcr_snapshot snap;
    int band[4], bad, attempts, i, have_snap;
    LONG r = set_mode(w, h, bpp, hz);
    DEVMODEA cur;
    memset(&cur, 0, sizeof cur);
    cur.dmSize = sizeof cur;
    EnumDisplaySettingsA(NULL, ENUM_CURRENT_SETTINGS, &cur);
    if (r != DISP_CHANGE_SUCCESSFUL) {
        printf("{\"cmd\":\"modetest\",\"ok\":false,\"index\":%d,\"result\":%ld,"
               "\"asked\":\"%lux%lux%lu@%lu\"", seq_index, r, w, h, bpp, hz);
        print_not_made(r);
        print_log_next_seq();
        printf("}\n");
        /* out NOW: a host timeout tree-kills a modeseq, and a line still in
         * the pipe buffer is a failed mode nobody hears about */
        fflush(stdout);
        return r == CDS_NOT_MADE ? MODETEST_NOT_MADE : 1;
    }
    bad = gdi_test(band, &attempts);
    have_snap = esc(VCR_ESC_SNAPSHOT, NULL, 0, &snap, sizeof snap) > 0;
    printf("{\"cmd\":\"modetest\",\"ok\":%s,\"asked\":\"%lux%lux%lu@%lu\","
           "\"current\":\"%lux%lux%lu@%lu\",\"gdi\":{\"mismatches\":%d,\"attempts\":%d,"
           "\"band_mismatches\":[%d,%d,%d,%d],\"first_bad\":[%d,%d,\"%06lx\",\"%06lx\"]}",
           (!bad && cur.dmPelsWidth == w && cur.dmPelsHeight == h && cur.dmBitsPerPel == bpp)
               ? "true" : "false", w, h, bpp, hz, cur.dmPelsWidth, cur.dmPelsHeight,
           cur.dmBitsPerPel, cur.dmDisplayFrequency, bad, attempts, band[0], band[1],
           band[2], band[3], g_first_bad_x, g_first_bad_y, g_first_bad_got, g_first_bad_want);
    if (have_snap) {
        const vcr_chip_snapshot *k = &snap.chip[0];
        printf(",\"snapshot\":{\"cmd\":\"snapshot\",\"ok\":true,\"chips\":[{\"io\":[");
        for (i = 0; i < 64; i++)
            printf("%s\"%08x\"", i ? "," : "", k->ioregs[i]);
        printf("],\"misc\":\"%02x\",", k->misc);
        print_bytes("crtc", k->crtc, sizeof k->crtc);
        printf("}]}");
    }
    print_log_next_seq();
    printf(",\"index\":%d}\n", seq_index);
    fflush(stdout);
    return bad ? 1 : 0;
}

static int cmd_modetest(DWORD w, DWORD h, DWORD bpp, DWORD hz)
{
    int rc = modetest_one(w, h, bpp, hz, 0);
    LONG r = CDS_NOT_MADE;
    if (rc == MODETEST_NOT_MADE)
        return 1;                       /* nothing switched: nothing to give back */
    /* holds the tested mode for the floor. Refused, the mode stays up for
     * XP to revert at exit, after vcr_pace.h's exit hold - never given back
     * unpaced */
    if (vcr_pace_before_switch()) {
        r = ChangeDisplaySettingsA(NULL, 0);
        pace_gave_back(r == DISP_CHANGE_SUCCESSFUL);
    }
    if (r != DISP_CHANGE_SUCCESSFUL) {
        /* a second line only when it matters: the box may be left in the
         * test mode, and the modetest line alone would not say so */
        printf("{\"cmd\":\"restore\",\"ok\":false,\"result\":%ld,\"after\":\"modetest\"", r);
        print_not_made(r);
        printf("}\n");
        rc = 1;
    }
    return rc;
}

/* Every mode switch makes the monitor lose and re-acquire sync; on a CRT a
 * change of horizontal-frequency band also clicks its mode relays and steps
 * the high voltage. A sweep of 123 modes with a return to the desktop after
 * each one was ~250 re-syncs at two a second (.124, 2026-09-26) - needless
 * wear on a 1998 tube. These limits are enforced HERE, in the tool that
 * switches, and every switch - the first, each mode, the restore - waits on
 * vcr_pace.h's floor, which is measured from the last switch made by ANY
 * process on the box. So no caller can fire switches faster than a person
 * would: not by a short PACE_MS, not by running modeseq back to back, not by
 * running two at once (the mutex below). */
#define MODESEQ_MIN_PACE_MS 3000
#define MODESEQ_MAX_MODES   16
/* the literal above is what the safety test reads; it must not undercut the
 * shared floor, or the usage text would promise a pace the gate overrides */
#if MODESEQ_MIN_PACE_MS < VCR_PACE_MIN_MS
#error "MODESEQ_MIN_PACE_MS is below vcr_pace.h's floor"
#endif

/* Stopping from the host. Killing the process (a PROCKILL, an EXECW timeout)
 * skips the exit hold: XP drops the test mode the instant the process dies,
 * possibly right after a switch - two re-syncs back to back. A file the loop
 * looks for before each switch lets the run end the civil way: finish the
 * mode it is in, hold it, restore once. The file is consumed so the next run
 * is not stopped by it; one left over from a finished run stops the next run
 * before its first switch, which fails safe (nothing switched, it says so). */
#define MODESEQ_STOP_FILE "C:\\vcr\\modeseq.stop"
/* One run at a time: two sweeps share the floor's timestamp file but race
 * between reading it and switching, and a host that times out and re-issues
 * a sweep while the first is still running would double the re-syncs. */
#define MODESEQ_MUTEX     "vcrctl-modeseq"

static int modeseq_stop_asked(void)
{
    if (GetFileAttributesA(MODESEQ_STOP_FILE) == INVALID_FILE_ATTRIBUTES)
        return 0;
    DeleteFileA(MODESEQ_STOP_FILE);
    return 1;
}

static int cmd_modeseq(int argc, char **argv)
{
    DWORD pace = 0, got;
    int n = (argc - 3) / 4, i, bad = 0, stopped = 0;
    LONG r = DISP_CHANGE_SUCCESSFUL;
    const char *refused = NULL;         /* why vcr_pace.h refused a switch */
    HANDLE one;
    if (n < 1 || (argc - 3) % 4)
        return fail("modeseq", "usage: modeseq PACE_MS W H BPP HZ [W H BPP HZ ...]");
    if (n > MODESEQ_MAX_MODES)
        return fail("modeseq", "too many modes for one run (each is a monitor re-sync)");
    /* strtoul took "-1" as 0xFFFFFFFF: a pace nobody meant, on every switch
     * of the run. Refused here, before anything switches */
    if (!vcr_pace_parse_ms(argv[2], &pace))
        return fail("modeseq", "PACE_MS must be decimal milliseconds, 0 to 30000");
    if (pace < MODESEQ_MIN_PACE_MS)
        pace = MODESEQ_MIN_PACE_MS;
    /* WAIT_ABANDONED is ours too: its owner has exited, and a run that
     * crashed is not a run in progress */
    one = CreateMutexA(NULL, FALSE, MODESEQ_MUTEX);
    got = one ? WaitForSingleObject(one, 0) : WAIT_FAILED;
    if (got != WAIT_OBJECT_0 && got != WAIT_ABANDONED) {
        if (one)
            CloseHandle(one);
        printf("{\"cmd\":\"modeseq\",\"ok\":false,\"busy\":true,\"error\":\"another modeseq "
               "is running - one sweep at a time\"}\n");
        return 1;
    }
    /* the caller's pace governs every wait in this process, the first
     * switch's included: the previous tool's last switch may be a moment ago */
    vcr_pace_set_min(pace);
    for (i = 0; i < n; i++) {
        char **m = argv + 3 + 4 * i;
        int go, t;
        /* wait out the floor BEFORE looking for the stop file, so a stop that
         * arrives during the wait is honoured before this switch, not after.
         * set_mode paces the same switch again inside modetest_one: nested in
         * this wait, it does not wait a second floor */
        go = vcr_pace_before_switch();
        if (modeseq_stop_asked()) {
            stopped = 1;
            /* waited for a switch it will not make: give the pace lock back
             * (a no-op when it was refused), or the next tool finds it
             * abandoned and waits a floor for nothing */
            vcr_pace_cancel();
            break;
        }
        if (!go) {
            /* the gate could not pace this switch: none is made, and the run
             * ends here - the mode it is in is given back below if the gate
             * lets it, else held for XP's revert by the exit hold */
            refused = g_vcr_pace_why;
            break;
        }
        t = modetest_one(atoi(m[0]), atoi(m[1]), atoi(m[2]), atoi(m[3]), i);
        if (t == MODETEST_NOT_MADE) {   /* cannot happen nested; said, not assumed */
            refused = g_vcr_pace_why;
            break;
        }
        bad += t;
    }
    /* stopped before the first mode: nothing of ours to give back, and a
     * restore would be one more re-sync for nothing */
    if (i) {
        /* the restore is a switch too: held, paced, and never retried - and
         * when the gate refuses it, not made at all (the exit hold paces the
         * revert XP makes instead) */
        if (vcr_pace_before_switch()) {
            stopped |= modeseq_stop_asked();    /* consume a stop that came in late */
            r = ChangeDisplaySettingsA(NULL, 0);
            pace_gave_back(r == DISP_CHANGE_SUCCESSFUL);
        } else {
            r = CDS_NOT_MADE;
            if (!refused)
                refused = g_vcr_pace_why;
        }
    }
    printf("{\"cmd\":\"modeseq\",\"ok\":%s,\"modes\":%d,\"ran\":%d,\"failed\":%d,"
           "\"stopped\":%s,\"pace_ms\":%lu,\"restore\":%ld",
           !bad && !stopped && !refused && r == DISP_CHANGE_SUCCESSFUL ? "true" : "false", n, i,
           bad, stopped ? "true" : "false", pace, r);
    if (refused)
        printf(",\"error\":\"%s\"", refused);
    printf("}\n");
    /* `one` is deliberately NOT released: after a failed restore the exit
     * hold still has to run, and a queued second run must not switch in the
     * moment XP reverts ours. Process exit releases it. */
    return bad || stopped || refused || r != DISP_CHANGE_SUCCESSFUL;
}

/* The host's half of the exit hold (see the usage above). Deliberately
 * without the pace lock: the stamp must carry the time of the kill's revert,
 * not the moment a lock came free, and a tool waiting under the lock reads
 * the stamp again after every sleep, so it still sees this one. */
static int cmd_pace_mark(void)
{
    if (!vcr_pace_mark())       /* vcr_pace.h has said why on stderr */
        return fail("pace-mark", "cannot write the switch stamp C:\\\\vcr\\\\lastswitch.dat");
    printf("{\"cmd\":\"pace-mark\",\"ok\":true}\n");
    return 0;
}

/* The image name of a live process, from a Toolhelp snapshot (XP has it).
 * 0 = no such process in the list. */
static int image_of(DWORD pid, char *out, int outlen)
{
    PROCESSENTRY32 pe;
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    int found = 0;
    if (snap == INVALID_HANDLE_VALUE)
        return 0;
    memset(&pe, 0, sizeof pe);
    pe.dwSize = sizeof pe;
    if (Process32First(snap, &pe)) {
        do {
            if (pe.th32ProcessID == pid) {
                _snprintf(out, outlen, "%s", pe.szExeFile);
                out[outlen - 1] = 0;
                found = 1;
                break;
            }
        } while (Process32Next(snap, &pe));
    }
    CloseHandle(snap);
    return found;
}

static int pace_kill_answer(DWORD pid, int ok, int exited, const char *image, const char *why,
                            DWORD err)
{
    printf("{\"cmd\":\"pace-kill\",\"ok\":%s,\"pid\":%lu,\"exited\":%s",
           ok ? "true" : "false", pid, exited ? "true" : "false");
    if (image)
        printf(",\"image\":\"%s\"", image);
    if (why)
        printf(",\"error\":\"%s\"", why);
    if (err)
        printf(",\"win32_error\":%lu", err);
    printf("}\n");
    return ok ? 0 : 1;
}

/* A host that must stop a tool (its budget ran out, a sweep is being
 * abandoned) kills it THROUGH the gate instead of around it: a PROCKILL or
 * EXECW's tree-kill drops the tool's mode the instant it dies, possibly right
 * after a switch, and records nothing. Only our own mode-switching tools, so
 * this cannot be pointed at the agent or the system. The process is OPENED
 * before its image is checked: the open handle pins the pid, which then
 * cannot be recycled for another process between the check and the kill. */
static int cmd_pace_kill(const char *arg)
{
    DWORD pid = 0, err = 0;
    char image[MAX_PATH];
    const char *why, *p, *img;
    HANDLE proc;
    int r, exited = 0;
    for (p = arg; *p >= '0' && *p <= '9' && pid <= 0x0fffffffu; p++)
        pid = pid * 10 + (DWORD)(*p - '0');
    if (p == arg || *p)
        return pace_kill_answer(pid, 0, 0, NULL, "PID must be a decimal process id", 0);
    why = vcr_pace_kill_pid_refusal(pid, GetCurrentProcessId());
    if (why)                            /* pid 0, 4 or itself: refused before any open */
        return pace_kill_answer(pid, 0, 0, NULL, why, 0);
    proc = OpenProcess(PROCESS_TERMINATE | SYNCHRONIZE, FALSE, pid);
    if (!proc)
        return pace_kill_answer(pid, 0, 0, NULL, "cannot open the process (gone already?)",
                                GetLastError());
    img = image_of(pid, image, sizeof image) ? image : NULL;
    why = vcr_pace_kill_refusal(pid, GetCurrentProcessId(), img);
    if (why) {
        CloseHandle(proc);
        return pace_kill_answer(pid, 0, 0, img, why, 0);
    }
    r = vcr_pace_kill(proc, &exited, &err);
    CloseHandle(proc);
    if (r == 0)                         /* the gate refused: nothing was killed */
        return pace_kill_answer(pid, 0, 0, image, g_vcr_pace_why, 0);
    if (r < 0)
        return pace_kill_answer(pid, 0, 0, image, "TerminateProcess failed", err);
    /* killed, but not gone in 10 s (a thread stuck in the kernel): its mode
     * goes when it does, later than the stamp says - the host must not
     * switch until it is gone, then pace-mark */
    return pace_kill_answer(pid, exited, exited, image,
                            exited ? NULL : "terminated but not gone after 10 s", 0);
}

/* ---- the core clock, live (IOCTL_VCR_CLOCK, include/vcr_clock.h) -------------- */

static const char *clock_result(ULONG r)
{
    switch (r) {
    case VCR_CLOCK_R_OK:          return "ok";
    case VCR_CLOCK_R_RANGE:       return "outside the range - nothing written";
    case VCR_CLOCK_R_BUSY:        return "the board never went idle - stopped at the last good step";
    case VCR_CLOCK_R_NOT_VOODOO:  return "not a Voodoo backend";
    case VCR_CLOCK_R_READBACK:    return "the master read back another word - stopped there";
    case VCR_CLOCK_R_CHIPS:       return "the master is not mapped or its VBIOS word was never read";
    case VCR_CLOCK_R_DISABLED:    return "Diag\\CoreClock = 0";
    case VCR_CLOCK_R_BAD_REQUEST: return "bad request";
    case VCR_CLOCK_R_EXCLUSIVE:   return "a Glide program holds the board - nothing written";
    }
    return "?";
}

/* `clock` (read), `clock set <MHz>` (e.g. 150 or 150.5), `clock restore`.
 * The answer is the post-condition: every chip's word read back, not "OK".
 * A SET moves the master (chip 0) now; the slaves take its word at the next
 * SLI enable (a Glide game starting), so between games they may still show
 * their reset word (0x0C01, 50 MHz) or the clock of the last game. */
static int cmd_clock(int argc, char **argv)
{
    vcr_clock_req rq;
    vcr_clock_res rs;
    ULONG c;
    int n;

    memset(&rq, 0, sizeof rq);
    memset(&rs, 0, sizeof rs);
    rq.size = sizeof rq;
    rq.op = VCR_CLOCK_OP_GET;
    if (argc > 2 && !strcmp(argv[2], "set")) {
        if (argc < 4)
            return fail("clock", "usage: clock set <MHz>");
        rq.op = VCR_CLOCK_OP_SET;
        rq.target_khz = (ULONG)(atof(argv[3]) * 1000.0 + 0.5);
    } else if (argc > 2 && !strcmp(argv[2], "restore")) {
        rq.op = VCR_CLOCK_OP_RESTORE;
    } else if (argc > 2 && strcmp(argv[2], "get")) {
        return fail("clock", "usage: clock [get | set <MHz> | restore]");
    }
    n = esc(VCR_ESC_CLOCK, &rq, sizeof rq, &rs, sizeof rs);
    if (n <= 0)
        return fail("clock", "VCR_ESC_CLOCK refused - a vcr-kmd older than the live clock?");
    printf("{\"cmd\":\"clock\",\"ok\":%s,\"op\":\"%s\",\"result\":%u,\"why\":\"%s\","
           "\"nchips\":%u,\"boot_khz\":%u,\"cur_khz\":%u,\"target_khz\":%u,\"steps\":%u,"
           "\"idle_retries\":%u,\"glide_pid\":%u,\"min_khz\":%u,\"max_khz\":%u,\"chips\":[",
           rs.result == VCR_CLOCK_R_OK ? "true" : "false",
           rq.op == VCR_CLOCK_OP_SET ? "set" : rq.op == VCR_CLOCK_OP_RESTORE ? "restore" : "get",
           rs.result, clock_result(rs.result), rs.nchips, rs.boot_khz, rs.cur_khz, rs.target_khz,
           rs.steps, rs.idle_retries, rs.exclusive_pid, rs.min_khz, rs.max_khz);
    for (c = 0; c < rs.nchips && c < VCR_MAX_CHIPS; c++)
        printf("%s{\"chip\":%u,\"role\":\"%s\",\"boot\":\"%08x\",\"boot_khz\":%u,"
               "\"cur\":\"%08x\",\"cur_khz\":%u}",
               c ? "," : "", (unsigned)c, c ? "slave: takes the master's word at SLI enable"
                                             : "master: set live",
               rs.boot_pll[c], vcr_clock_pll_khz(rs.boot_pll[c]), rs.cur_pll[c],
               vcr_clock_pll_khz(rs.cur_pll[c]));
    printf("]}\n");
    return rs.result == VCR_CLOCK_R_OK ? 0 : 2;
}

/* ---- fifo: Glide's command FIFOs and the stale command FIFO guard (G01) ------ */

/* VCR_FG_* (include/vcr_fifoguard.h); a QUERY's RESET is what a GUARD would do */
static const char *fifo_answer(ULONG r, int guard)
{
    switch (r) {
    case VCR_FG_NOTHING:      return "both FIFOs off";
    case VCR_FG_RESET:        return guard ? "reset: both FIFOs off and the chip idle again"
                                           : "on and owned by no live process: fifo --guard would reset it";
    case VCR_FG_OWNED:        return "on, and a live process holds Glide mappings (or the board): nothing written";
    case VCR_FG_SLI:          return "on, and SLI/AA is live: nothing written";
    case VCR_FG_UNARMED:      return "on, the guard is not armed: nothing written";
    case VCR_FG_RESET_FAILED: return "RESET FAILED: a FIFO stayed on or the chip stayed busy";
    case VCR_FG_GAVE_UP:      return "on, and the guard gave up after failed resets: nothing written";
    case VCR_FG_NO_BUS:       return "a baseSize read all-ones (no chip answered): nothing written";
    case VCR_FG_BAD_REQUEST:  return "bad request";
    case VCR_FG_NOT_VOODOO:   return "not a Voodoo backend: no command FIFO";
    }
    return "?";
}

/* a slot's verdict (VCR_PROC_*) */
static const char *fifo_proc_why(ULONG v)
{
    switch (v) {
    case VCR_PROC_ALIVE:       return "alive";
    case VCR_PROC_GONE_NONE:   return "no such process";
    case VCR_PROC_GONE_REUSED: return "pid reused";
    case VCR_PROC_GONE_EXITED: return "exited - a zombie";
    }
    return "?";
}

static void fifo_status_json(const char *name, ULONG s)
{
    printf(",\"%s\":{\"raw\":\"%08lx\",\"pci_fifo_free\":%lu,\"busy\":%d,\"fbi_busy\":%d,"
           "\"tmu_busy\":%d,\"gui_busy\":%d,\"cmd0_busy\":%d,\"cmd1_busy\":%d}", name, s,
           s & VCR_STATUS_FIFOLEVEL_MASK, (s & VCR_STATUS_BUSY) != 0, (s & VCR_STATUS_FBI_BUSY) != 0,
           (s & VCR_STATUS_TMU_BUSY) != 0, (s & VCR_STATUS_GUI_BUSY) != 0,
           (s & VCR_STATUS_CMD0_BUSY) != 0, (s & VCR_STATUS_CMD1_BUSY) != 0);
}

/* one CmdFifo block as read: the window is the video memory its ring covers
 * (vcr_fifo_window - empty for an AGP FIFO) */
static void fifo_regs_json(int n, const vcr_cmdfifo_regs *f)
{
    unsigned lo, hi, pages = (f->basesize & VCR_CMDFIFO_PAGES_MASK) + 1;
    vcr_fifo_window(f->baseaddr, f->basesize, &lo, &hi);
    printf("%s{\"fifo\":%d,\"on\":%s,\"basesize\":\"%x\",\"pages\":%u,\"bytes\":%u,"
           "\"agp\":%d,\"holes_off\":%d,\"baseaddr\":\"%x\",", n ? "," : "", n,
           vcr_fifo_on(f->basesize) ? "true" : "false", f->basesize, pages, pages << 12,
           (f->basesize & VCR_CMDFIFO_AGP) != 0, (f->basesize & VCR_CMDFIFO_HOLES_OFF) != 0,
           f->baseaddr);
    if (lo < hi)
        printf("\"window\":[\"%08x\",\"%08x\"],", lo, hi);
    else
        printf("\"window\":null,");
    printf("\"readptr\":\"%08x\",\"amin\":\"%08x\",\"amax\":\"%08x\",\"depth\":%u,"
           "\"holes\":%u}", f->readptr, f->amin, f->amax, f->depth, f->holes);
}

/* `fifo` (QUERY: reads only) / `fifo --guard` (GUARD: the guarded reset).
 * Exit 0 when the driver answered with a decision, 2 for RESET FAILED or a
 * request it could not take, 1 when the escape is refused (not vcr-kmd, or a
 * vcr-kmd older than the guard). */
static int cmd_fifo(int argc, char **argv)
{
    vcr_fifo_guard_req rq;
    vcr_fifo_guard_res rs;
    int n, guard = 0, i;
    ULONG c;

    for (i = 2; i < argc; i++) {
        if (!strcmp(argv[i], "--guard"))
            guard = 1;
        else
            return fail("fifo", "usage: fifo [--guard]");
    }
    memset(&rq, 0, sizeof rq);
    memset(&rs, 0, sizeof rs);
    rq.size = sizeof rq;
    rq.op = guard ? VCR_FG_OP_GUARD : VCR_FG_OP_QUERY;
    rq.where = VCR_FG_AT_TOOL;          /* the display driver sets it again, and the pids */
    n = esc(VCR_ESC_FIFO, &rq, sizeof rq, &rs, sizeof rs);
    if (n < (int)sizeof rs || rs.size < sizeof rs)
        return fail("fifo", "VCR_ESC_FIFO refused - not vcr-kmd, or one older than the "
                    "stale command FIFO guard?");
    printf("{\"cmd\":\"fifo\",\"ok\":%s,\"op\":\"%s\",\"result\":%u,\"answer\":\"%s\","
           "\"on_before\":%s,\"on_after\":%s,\"nchips\":%u,\"sli_chips\":%u",
           rs.result == VCR_FG_RESET_FAILED || rs.result == VCR_FG_BAD_REQUEST ? "false" : "true",
           guard ? "guard" : "query", rs.result, fifo_answer(rs.result, guard),
           vcr_fifo_on(rs.fifo[0].basesize) || vcr_fifo_on(rs.fifo[1].basesize) ? "true" : "false",
           vcr_fifo_on(rs.basesize_after[0]) || vcr_fifo_on(rs.basesize_after[1]) ? "true" : "false",
           rs.nchips, rs.sli_chips);
    fifo_status_json("status_before", rs.status_before);
    fifo_status_json("status_after", rs.status_after);
    printf(",\"cmdfifo\":[");
    fifo_regs_json(0, &rs.fifo[0]);
    fifo_regs_json(1, &rs.fifo[1]);
    printf("],\"basesize_after\":[\"%x\",\"%x\"],\"slaves\":[", rs.basesize_after[0],
           rs.basesize_after[1]);
    /* a slave the miniport never mapped was never read: "read":false and
     * nulls, never "on" - and a read of all ones is no chip answering
     * (VCR_FG_NO_BUS), not an enabled FIFO */
    for (c = 1; c < rs.nchips && c < VCR_MAX_CHIPS; c++) {
        vcr_u32 bs = rs.slave_basesize[c - 1];
        if (c > rs.slaves_read)
            printf("%s{\"chip\":%lu,\"read\":false,\"basesize\":null,\"on\":null}",
                   c > 1 ? "," : "", c);
        else
            printf("%s{\"chip\":%lu,\"read\":true,\"basesize\":\"%x\",\"on\":%s}",
                   c > 1 ? "," : "", c, bs,
                   bs == 0xffffffffu ? "null" : vcr_fifo_on(bs) ? "true" : "false");
    }
    printf("],\"owners\":%u,\"owner_pid\":%u,\"forgotten\":%u,\"slots\":[", rs.owners,
           rs.owner_pid, rs.forgotten);
    for (c = 0; c < rs.nslots && c < VCR_FG_MAX_SLOTS; c++) {
        const vcr_fifo_slot *sl = &rs.slot[c];
        printf("%s{\"pid\":%u,\"views\":%u,\"state\":\"%s\",\"why\":\"%s\",\"forgotten\":%s}",
               c ? "," : "", sl->pid, sl->views,
               !sl->views ? "no views" : sl->verdict == VCR_PROC_ALIVE ? "live" : "dead",
               fifo_proc_why(sl->verdict), sl->forgotten ? "true" : "false");
    }
    printf("],\"resets\":%u,\"fails\":%u,\"refusals\":%u}\n", rs.resets, rs.fails,
           rs.refusals);
    return rs.result == VCR_FG_RESET_FAILED || rs.result == VCR_FG_BAD_REQUEST ? 2 : 0;
}

/* `lab` (read) / `lab set <hex>` (the bits: VCR_LAB_TILED_Z 1, VCR_LAB_TILED_RT
 * 2) - the tiled buffer lab, MEASUREMENT ONLY (display/vcrdd_lab.c,
 * include/vcr_tiled.h). Exit 0 when the driver answered and did it, 2 for a
 * request it (or this parser) would not take, 1 when the escape is refused
 * or the board is not a VSA-100, 3 when it is BUSY (a Direct3D context open,
 * a Glide program holding the board): nothing changed - close it, ask again.
 * Never 0 for a request the driver refused: a script that sees 0 may take
 * the bits it asked for as the bits now. */
static const char *lab_result(ULONG r)
{
    switch (r) {
    case VCR_LABR_OK:           return "ok";
    case VCR_LABR_BAD_SIZE:     return "bad request size";
    case VCR_LABR_BAD_MASK:     return "a bit outside the lab's";
    case VCR_LABR_BAD_VALUE:    return "a value outside the mask";
    case VCR_LABR_BAD_RESERVED: return "reserved not 0";
    case VCR_LABR_NOT_VSA100:   return "not a VSA-100: the lab is never armed here";
    case VCR_LABR_BUSY:         return "busy: a Direct3D context is open or a Glide program "
                                       "holds the board - nothing changed (0 is always taken)";
    }
    return "?";
}

static const char *lab_why(ULONG w)
{
    switch (w) {
    case 0:                     return "none";
    case 1:                     return "base off a 4K page";
    case 2:                     return "pitch not n*128";
    case 3:                     return "pitch past 127 tiles";
    case 4:                     return "rows not n*32";
    case 5:                     return "a texture: TMU reads linear";
    }
    return "?";
}

static int cmd_lab(int argc, char **argv)
{
    vcr_lab_req rq;
    vcr_lab_res rs;
    char *end = NULL;
    unsigned long v = 0;
    int n, set = 0;

    if (argc > 2) {
        if (argc != 4 || strcmp(argv[2], "set")) {
            fail("lab", "usage: lab | lab set <hex>");
            return 2;
        }
        v = strtoul(argv[3], &end, 16);
        if (!*argv[3] || !end || *end) {
            fail("lab", "lab set: <hex> is a hex number - 1 = the Z tiled, 2 = the colour "
                 "buffer, 3 = both, 0 = off");
            return 2;
        }
        set = 1;
    }
    memset(&rq, 0, sizeof rq);
    memset(&rs, 0, sizeof rs);
    rq.size = sizeof rq;
    rq.mask = set ? VCR_LAB_MASK : 0;   /* set: the whole word; read: nothing changes */
    rq.value = set ? (ULONG)v : 0;      /* a bit outside the mask: the driver answers BAD_VALUE */
    n = esc(VCR_ESC_LAB, &rq, sizeof rq, &rs, sizeof rs);
    if (n < (int)sizeof rs || rs.size < sizeof rs)
        return fail("lab", "VCR_ESC_LAB refused - not vcr-kmd, or one older than the tiled "
                    "buffer lab?");
    printf("{\"cmd\":\"lab\",\"ok\":%s,\"op\":\"%s\",\"result\":%u,\"answer\":\"%s\","
           "\"bits\":\"%x\",\"before\":\"%x\",\"tiled_z\":%s,\"tiled_rt\":%s,\"changes\":%u,"
           "\"targets\":%u,\"rt_tiled\":%u,\"rt_refused\":%u,\"z_tiled\":%u,\"z_refused\":%u,"
           "\"writes_tiled\":%u,\"last_refusal\":{\"why\":%u,\"reason\":\"%s\",\"off\":\"%x\","
           "\"pitch\":%u,\"rows\":%u},\"warnings\":{\"lock\":%u,\"depth_fill\":%u,\"blt\":%u},"
           "\"regions\":%u,\"whole_fills\":%u,\"untracked\":%u,\"contexts\":%u,"
           "\"owner_pid\":%u,\"measurement_only\":true}\n",
           rs.result == VCR_LABR_OK ? "true" : "false", set ? "set" : "read", rs.result,
           lab_result(rs.result), rs.bits, rs.before,
           (rs.bits & VCR_LAB_TILED_Z) ? "true" : "false",
           (rs.bits & VCR_LAB_TILED_RT) ? "true" : "false", rs.changes, rs.targets,
           rs.rt_tiled, rs.rt_refused, rs.z_tiled, rs.z_refused, rs.writes_tiled, rs.last_why,
           lab_why(rs.last_why), rs.last_off, rs.last_pitch, rs.last_rows,
           rs.warn[VCR_LABW_LOCK], rs.warn[VCR_LABW_DEPTHFILL], rs.warn[VCR_LABW_BLT],
           rs.regions, rs.whole_fills, rs.untracked, rs.contexts, rs.owner_pid);
    if (rs.result == VCR_LABR_OK)
        return 0;
    if (rs.result == VCR_LABR_BUSY)
        return 3;
    return rs.result == VCR_LABR_NOT_VSA100 ? 1 : 2;
}

int main(int argc, char **argv)
{
    const char *cmd = argc > 1 ? argv[1] : "info";
    const char *fbpath = "C:\\vcr\\fbshot.bmp";
    int rc, i, fbprobe = 0, fbclut = 0;
    /* EXEC runs us hidden: a Watson or critical-error box would sit where
     * nobody can dismiss it, holding a test mode on the monitor and the agent
     * command until its timeout. Fail at once and let the host see it. */
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
    if (!strcmp(cmd, "fbshot"))
        for (i = 2; i < argc; i++) {
            if (!strcmp(argv[i], "--probe"))
                fbprobe = 1;
            else if (!strcmp(argv[i], "--clut"))
                fbclut = 1;
            else
                fbpath = argv[i];
        }
    /* `fbshot --probe` touches no GDI at all: not even a DC (include/vcr_fbshot.h) */
    if (!fbprobe) {
        g_dc = GetDC(NULL);
        if (!g_dc)
            return fail(cmd, "GetDC failed");
    }
    if (!strcmp(cmd, "info"))
        rc = cmd_info();
    else if (!strcmp(cmd, "log"))
        rc = cmd_log(argc > 2 ? strtoul(argv[2], NULL, 0) : 0);
    else if (!strcmp(cmd, "mark"))
        rc = cmd_mark(argc > 2 ? argv[2] : "mark");
    else if (!strcmp(cmd, "reset-engine"))
        rc = cmd_simple("reset-engine", VCR_ESC_RESET_ENGINE);
    else if (!strcmp(cmd, "bootok"))
        rc = cmd_simple("bootok", VCR_ESC_BOOT_OK);
    else if (!strcmp(cmd, "snapshot"))
        rc = cmd_snapshot();
    else if (!strcmp(cmd, "clock"))
        rc = cmd_clock(argc, argv);
    else if (!strcmp(cmd, "fifo"))
        rc = cmd_fifo(argc, argv);
    else if (!strcmp(cmd, "lab"))
        rc = cmd_lab(argc, argv);
    else if (!strcmp(cmd, "reg") && argc > 2)
        rc = cmd_regop("reg", VCR_REG_MMIO32, strtoul(argv[2], NULL, 16), 0);
    else if (!strcmp(cmd, "clut"))
        rc = cmd_clut(argc > 2 ? strtoul(argv[2], NULL, 0) : 0, argc > 3 ? strtoul(argv[3], NULL, 0) : 256);
    else if (!strcmp(cmd, "fbshot"))
        rc = cmd_fbshot(fbpath, fbprobe, fbclut);
    else if (!strcmp(cmd, "crtc") && argc > 2)
        rc = cmd_regop("crtc", VCR_REG_VGA_CRTC, 0, strtoul(argv[2], NULL, 16));
    else if (!strcmp(cmd, "pci") && argc > 3)
        rc = cmd_pci(strtoul(argv[2], NULL, 0), strtoul(argv[3], NULL, 16));
    else if (!strcmp(cmd, "modes"))
        rc = cmd_modes();
    else if (!strcmp(cmd, "setmode") && argc > 4)
        rc = cmd_setmode(atoi(argv[2]), atoi(argv[3]), atoi(argv[4]),
                         argc > 5 ? atoi(argv[5]) : 0);
    else if (!strcmp(cmd, "hwc"))
        rc = cmd_hwc();
    else if (!strcmp(cmd, "sliaa"))
        rc = cmd_sliaa(argc - 2, argv + 2);
    else if (!strcmp(cmd, "hwcregs"))
        rc = cmd_hwcregs(argc > 2 ? argv[2] : "current");
    else if (!strcmp(cmd, "aafilter"))
        rc = cmd_aafilter();
    else if (!strcmp(cmd, "golden") && argc > 5)
        rc = cmd_golden(atoi(argv[2]), atoi(argv[3]), atoi(argv[4]), atoi(argv[5]));
    else if (!strcmp(cmd, "ddraw") && argc > 4)
        rc = cmd_ddraw(atoi(argv[2]), atoi(argv[3]), atoi(argv[4]),
                       argc > 5 ? atoi(argv[5]) : 0);
    else if (!strcmp(cmd, "dump"))
        rc = cmd_dump(argc > 2 ? argv[2] : "C:\\WINDOWS\\MEMORY.DMP");
    else if (!strcmp(cmd, "probe-vga"))
        rc = cmd_probe_vga(argc > 2 ? strtoul(argv[2], NULL, 16) : 0x300);
    else if (!strcmp(cmd, "probe-pci") && argc > 4)
        rc = cmd_probe_pci(strtoul(argv[2], NULL, 0), strtoul(argv[3], NULL, 0),
                           strtoul(argv[4], NULL, 0), argc > 5 && !strcmp(argv[5], "raw"));
    else if (!strcmp(cmd, "probe-mem") && argc > 3)
        rc = cmd_probe_mem(strtoul(argv[2], NULL, 16), strtoul(argv[3], NULL, 0));
    else if (!strcmp(cmd, "modetest") && argc > 5)
        rc = cmd_modetest(atoi(argv[2]), atoi(argv[3]), atoi(argv[4]), atoi(argv[5]));
    else if (!strcmp(cmd, "modeseq") && argc > 6)
        rc = cmd_modeseq(argc, argv);
    else if (!strcmp(cmd, "gdi"))
        rc = cmd_gdi();
    else if (!strcmp(cmd, "pace-mark"))
        rc = cmd_pace_mark();
    else if (!strcmp(cmd, "pace-kill") && argc > 2)
        rc = cmd_pace_kill(argv[2]);
    else if (!strcmp(cmd, "restore")) {
        LONG r = CDS_NOT_MADE;
        if (vcr_pace_before_switch()) {
            r = ChangeDisplaySettingsA(NULL, 0);
            pace_gave_back(r == DISP_CHANGE_SUCCESSFUL);
        }
        printf("{\"cmd\":\"restore\",\"ok\":%s,\"result\":%ld",
               r == DISP_CHANGE_SUCCESSFUL ? "true" : "false", r);
        print_not_made(r);
        printf("}\n");
        rc = r == DISP_CHANGE_SUCCESSFUL ? 0 : 1;
    } else
        rc = fail(cmd, "unknown command or missing arguments");
    if (g_dc)
        ReleaseDC(NULL, g_dc);
    /* vcr_pace.h's exit hold can keep this process alive for the floor after
     * main returns; what it printed must already be out if the host's
     * timeout kills it there */
    fflush(stdout);
    return rc;
}
