/*
 * vcrdd_escape.c - DrvEscape: the HWCEXT protocol our Glide speaks, XP's
 * OPENGL_GETINFO, and the vcr-kmd harness escapes.
 *
 * HWCEXT contract (docs/survey-glide-kernel-contract.md): success is an
 * ExtEscape return > 0 AND resStatus == 1. Fatal to Glide if refused:
 * GETDEVICECONFIG, GETLINEARADDR, HWCSETEXCLUSIVE (and GET_SLAVE_REGS when
 * numChips > 1). Every request is logged with its answer - Glide's own
 * failure messages name the step, the log names the reason.
 *
 * Multi-chip: GETDEVICECONFIG reports the chips the miniport has placed and
 * mapped (vcr_info.glide_chips - 1 when Diag\\Sli=0 or placement failed), and
 * SLI_AA_REQUEST goes to the miniport (IOCTL_VCR_SLI), which runs the Glide GPL
 * dos_mode.c sequence (vcrmp_sli.c) and programs the V5 6000's clock.
 */
#include "vcrdd.h"
#include "../include/vcr_3dseq.h"      /* VCR_R3D_*: the Glide 3D reset's outcome */
#include "../include/vcr_fifoguard.h"  /* VCR_FG_AT_*: the stale command FIFO guard (G01) */
#include "../include/vcr_palguard.h"   /* the 8 bpp palette back at a Glide release */

#ifndef QUERYESCSUPPORT
#define QUERYESCSUPPORT 8
#endif
#ifndef OPENGL_GETINFO
#define OPENGL_GETINFO 4353
#endif

typedef struct {
    ULONG ulVersion;
    ULONG ulDriverVersion;
    WCHAR awch[261];
} VCR_OPENGL_INFO;

static BOOL supported(ULONG esc)
{
    switch (esc) {
    case QUERYESCSUPPORT:
    case OPENGL_GETINFO:
    case VCR_EXT_HWC:
    case VCR_EXT_HWC_OLD:
    case VCR_EXT_HWC_WXP:
    case VCR_ESC_LAB:       /* the tiled buffer lab (vcrdd_lab.c, measurement only) */
    case VCR_ESC_FIFO:      /* past VCR_ESC_CLOCK: the stale command FIFO guard (G01) */
        return TRUE;
    }
    return esc > VCR_ESC_BASE && esc <= VCR_ESC_CLOCK;
}

static BOOL get_info(VCR_PDEV *pd, vcr_info *v)
{
    return VcrIoctl(pd->hDriver, IOCTL_VCR_INFO, NULL, 0, v, sizeof *v, NULL) == 0;
}

/* the Glide 3D reset's outcome, for the log line (VCR_R3D_*, vcr_3dseq.h) */
static const char *r3d_what(VCR_PDEV *pd, ULONG r)
{
    switch (r) {
    case VCR_R3D_DONE:      return "reset";
    case VCR_R3D_BUSY:      return "NOT reset - the chip was not idle (nothing written)";
    case VCR_R3D_CMDFIFO:   return "NOT reset - Glide's command FIFO is still on (nothing written)";
    case VCR_R3D_GAVEUP:    return "NOT reset - the FIFO or the settle wait ran out, acceleration off";
    }
    return pd->d3d_disabled ? "not reset - Direct3D is off (Diag\\D3D = 0)"
                            : "NOT reset - no 2D/3D engine (acceleration off)";
}

/* ---- HWCEXT ------------------------------------------------------------------ */

static void hwc(VCR_PDEV *pd, const vcr_hwc_req *rq, vcr_hwc_res *rs, ULONG cjOut)
{
    vcr_info info;
    vcr_glide_map map;
    ULONG pid = (ULONG)(ULONG_PTR)EngGetCurrentProcessId(), i;
    DWORD rc;

    memset(rs, 0, cjOut < sizeof *rs ? cjOut : sizeof *rs);
    rs->resStatus = VCR_HWC_FAIL;
    pd->hwc_requests++;
    /* a Glide program is (or was) on the chip: the Direct3D FIFO credit's
     * reserve may be stale (Diag\\D3DFastSetup bit 1, include/vcr_fifocredit.h).
     * h5 Glide's hwcInitVideo rewrites pciInit0's low-water mark from
     * SST_PCI_LOWTHRESH after its HWCSETEXCLUSIVE, and no Direct3D call draws
     * while a program holds the chip (exclusive_pid), so the mark set by the
     * release and the unmap - both after that write - is the one the next
     * refill sees; a killed owner is cleared only by DrvAssertMode, which
     * marks it too. Stores only, armed or not */
    vcr_cr_reserve_stale(&pd->cr);
    /* the Direct3D command FIFO (Diag\\D3DCmdFifo, vcrdd_cmdfifo.c): a Glide
     * program is about to map, own or reprogram the chip - drained and off
     * first, whatever the request. Re-armed by the next Direct3D draw */
    if (pd->cf.armed)
        VcrDdQuiesce(pd, VCR_CF_D_GLIDE);

    switch (rq->which) {
    case VCR_HWC_GETDRIVERVERSION:
        rs->opt.driverVersion.major = VCR_KMD_VERSION_MAJOR;
        rs->opt.driverVersion.minor = VCR_KMD_VERSION_MINOR;
        rs->resStatus = VCR_HWC_OK;
        break;

    case VCR_HWC_GETDEVICECONFIG:
        if (!get_info(pd, &info))
            break;
        rs->opt.deviceConfig.devNum = rq->opt.deviceConfig.devNo;
        rs->opt.deviceConfig.vendorID = info.vendor;
        rs->opt.deviceConfig.deviceID = info.device;
        rs->opt.deviceConfig.fbRam = info.fb_per_chip;
        rs->opt.deviceConfig.chipRev = info.revision;
        rs->opt.deviceConfig.pciStride = 0;     /* windowed Glide only */
        rs->opt.deviceConfig.hwStride = 0;
        rs->opt.deviceConfig.tileMark = 0;
        rs->opt.deviceConfig.isMaster = 1;
        rs->opt.deviceConfig.numChips = info.glide_chips ? info.glide_chips : 1;
        rs->resStatus = VCR_HWC_OK;
        VcrDd(VCR_LV_INFO, VCR_EV_HWC_DEVCONFIG, info.device, info.fb_per_chip,
              rs->opt.deviceConfig.numChips, 0, "GETDEVICECONFIG vendor %x", info.vendor);
        break;

    case VCR_HWC_GETLINEARADDR:
        VcrDd2dSync(pd);            /* Glide is about to program the chip */
        rc = VcrIoctl(pd->hDriver, IOCTL_VCR_MAP_GLIDE, NULL, 0, &map, sizeof map, NULL);
        if (rc || map.status)
            break;
        rs->opt.linearAddr.numBaseAddrs = 2;
        rs->opt.linearAddr.baseAddresses[0] = map.base0;
        rs->opt.linearAddr.baseAddresses[1] = map.base1;
        rs->resStatus = VCR_HWC_OK;
        VcrDd(VCR_LV_INFO, VCR_EV_HWC_LINADDR, map.base0, map.base1, map.base1_len, pid,
              "GETLINEARADDR");
        break;

    case VCR_HWC_GET_SLAVE_REGS:
        i = rq->opt.slaveReg.DeviceId;
        rc = VcrIoctl(pd->hDriver, IOCTL_VCR_MAP_GLIDE, NULL, 0, &map, sizeof map, NULL);
        if (rc || i == 0 || i >= map.nchips || i >= VCR_MAX_CHIPS)
            break;
        for (rc = 0; rc < 4; rc++)
            rs->opt.slaveReg.Regs[rc] = map.slave[i][rc];
        rs->resStatus = rs->opt.slaveReg.Regs[0] ? VCR_HWC_OK : VCR_HWC_FAIL;
        VcrDd(VCR_LV_INFO, VCR_EV_HWC_SLAVE, i, map.slave[i][0], map.slave[i][1],
              map.slave[i][3], "GET_SLAVE_REGS");
        break;

    case VCR_HWC_HWCSETEXCLUSIVE:
        VcrDd2dSync(pd);            /* the chip is Glide's from here: nothing of ours queued */
        pd->exclusive_pid = pid;
        pd->restore_failed = 0;     /* a new session: an older failed release is not its story */
        rs->resStatus = VCR_HWC_OK;
        VcrDd(VCR_LV_INFO, VCR_EV_HWC_EXCLUSIVE, 1, pid, 1, 0, "HWCSETEXCLUSIVE");
        break;

    case VCR_HWC_HWCRLSEXCLUSIVE:
        /* A release from a process that is NOT the owner, while there is
         * one, is refused before anything else - no mode set, no register
         * write, resStatus FAIL. Any process can send this escape (a second
         * Glide program whose own open failed calls hwcRestoreVideo, which
         * sends it), and RESTORE_MODE below is a full mode set plus the SLI
         * disable: made under a live owner's command stream, it is exactly
         * the mode set this driver must not make. The owner releases for
         * itself, or DrvAssertMode(TRUE) clears it. The price: an owner that
         * was KILLED in a mode change-free session (the Glide mode = the
         * desktop mode) is no longer cleared as a side effect of another
         * program's failed open - it stays until the next mode change, lock
         * or DOS switch; and the refused program (whose open never reached
         * HWCSETEXCLUSIVE - that would have made it the owner) skips Glide's
         * own resetVideo, since hwcRestoreVideo returns on a failed release:
         * its DirectDraw display mode is undone by the runtime when it exits.
         * A hidden pointer until then beats a mode set and SLI disable under
         * a live SLI/AA stream. A release with NO owner
         * (a second release in one close, an open that failed before
         * HWCSETEXCLUSIVE, an owner DrvAssertMode already cleared) goes on as
         * it always has and restores the desktop mode - so the owner's own
         * close is unchanged, write for write. */
        if (pd->exclusive_pid && pid != pd->exclusive_pid) {
            VcrDd(VCR_LV_WARN, VCR_EV_HWC_EXCLUSIVE, 4, pid, pd->exclusive_pid, 0,
                  "HWCRLSEXCLUSIVE from %u refused: the chip is owned by %u - no mode set, "
                  "nothing written", pid, pd->exclusive_pid);
            break;
        }
        /* Glide reprogrammed the video processor, the LFB tiling and the Y
         * origin for itself: put the desktop mode back before GDI draws. */
        rc = VcrIoctl(pd->hDriver, IOCTL_VCR_RESTORE_MODE, NULL, 0, NULL, 0, NULL);
        rs->resStatus = rc ? VCR_HWC_FAIL : VCR_HWC_OK;
        VcrDd(rc ? VCR_LV_WARN : VCR_LV_INFO, VCR_EV_HWC_EXCLUSIVE, 0, pid, rs->resStatus, rc,
              "HWCRLSEXCLUSIVE");
        if (rc) {
            /* the desktop mode is NOT back (and SLI may still be on: the mode
             * set is what turns it off) - the chip stays out of bounds to the
             * 2D engine, DirectDraw and D3D, and the hardware pointer stays
             * hidden, until DrvAssertMode(TRUE) (the next mode change, lock
             * or DOS switch) re-programs the mode and clears the owner. No
             * retry here: a second mode set straight after a failed one is
             * the rapid-fire switching a CRT must not get (vcr_pace.h); the
             * owner's next HWCRLSEXCLUSIVE, if it sends one, tries again.
             * restore_failed lets DrvAssertMode say the owner DID release. */
            pd->restore_failed = rc;
            VcrDd(VCR_LV_WARN, VCR_EV_HWC_EXCLUSIVE, 2, pd->exclusive_pid, 0, rc,
                  "RESTORE_MODE failed (%u): exclusive owner %u kept", rc, pd->exclusive_pid);
            break;
        }
        /* VSA-100 with Diag\\Reset3D = 1: what the session left on chip 0
         * (chip mask, SLI compare, AA, combine, stencil) cleared for the next
         * user - at the OWNER's own release only (a non-owner's was refused
         * above; one with no owner resets nothing: whoever programmed the
         * chip is not known to be done with it), and only on an idle chip
         * with Glide's command FIFO off (VcrDdGlideReset3d checks both before
         * its first write). */
        if (pd->reset3d && pd->exclusive_pid && pid == pd->exclusive_pid) {
            ULONG detail, r = VcrDdGlideReset3d(pd, &detail);
            VcrDd(r == VCR_R3D_DONE || (r == VCR_R3D_OFF && pd->d3d_disabled) ? VCR_LV_INFO
                  : VCR_LV_WARN, VCR_EV_HWC_EXCLUSIVE, 3, pid, r, detail,
                  "3D state after Glide %s", r3d_what(pd, r));
        } else if (pd->reset3d) {
            VcrDd(VCR_LV_INFO, VCR_EV_HWC_EXCLUSIVE, 3, pid, VCR_R3D_OFF, 0,
                  "3D state not reset: a release with no exclusive owner");
        }
        pd->exclusive_pid = 0;
        pd->restore_failed = 0;
        /* Diag\\PalGuard (include/vcr_palguard.h): RESTORE_MODE loaded an
         * identity table, so an 8 bpp PDEV gets its palette back - with the
         * writes held while the owner had the chip. Off: as before, nothing */
        if (vcr_pal_reload_at_release(pd->bpp, pd->pal_guard)) {
            VcrDdLoadPalette(pd, 0, 256);
            VcrDd(VCR_LV_INFO, VCR_EV_DD_SET_PALETTE, 0, 256, pd->pal_held, 4,
                  "palette reloaded at the Glide release (%u write(s) held)", pd->pal_held);
        }
        pd->pal_held = 0;
        pd->pal_logged_for = 0;
        /* RESTORE_MODE's mode set turned SLI/AA off: the command FIFO's next
         * arm decides on the miniport's count (Diag\\D3DCmdFifo) */
        if (pd->cf.on)
            VcrDdCfSliRefresh(pd);
        break;

    case VCR_HWC_UNMAP_MEMORY:
        VcrIoctl(pd->hDriver, IOCTL_VCR_UNMAP_GLIDE, NULL, 0, NULL, 0, NULL);
        /* the stale command FIFO guard (G01, vcrdd_2d.c): this process's
         * views are gone, so it can no longer feed a command FIFO its close
         * left on, and the miniport counts what else is alive. Diag\\D3DSafe
         * bit 0 only: unarmed, nothing here reads a register */
        if (pd->fifo_guard)
            VcrDdFifoGuard(pd, VCR_FG_AT_UNMAP);
        rs->resStatus = VCR_HWC_OK;
        break;

    case VCR_HWC_PCI_OP: {
        vcr_pci_op op;
        op.target = rq->opt.pciOp.DeviceId & 3;
        op.write = rq->opt.pciOp.Operation == VCR_HWC_PCI_WRITE;
        op.offset = rq->opt.pciOp.Offset;
        op.value = rq->opt.pciOp.Value;
        op.size = 4;
        rc = VcrIoctl(pd->hDriver, IOCTL_VCR_PCI_OP, &op, sizeof op, &op, sizeof op, NULL);
        rs->opt.pciOp.Value = op.value;
        rs->resStatus = rc ? VCR_HWC_FAIL : VCR_HWC_OK;
        break;
    }

    case VCR_HWC_SLI_AA_REQUEST: {
        const vcr_sli_chipinfo *ci = &rq->opt.sliAA.ChipInfo;
        vcr_sli_res sr;
        memset(&sr, 0, sizeof sr);
        rc = VcrIoctl(pd->hDriver, IOCTL_VCR_SLI, (PVOID)&rq->opt.sliAA,
                      sizeof rq->opt.sliAA, &sr, sizeof sr, NULL);
        if (pd->cf.on && !rc)       /* Diag\\D3DCmdFifo: no arm while SLI/AA is live */
            pd->cf.sli_chips = sr.sli_chips;
        /* < 0 refused, nothing written - a bad request, a shape with no
         * video mux (EINVAL), memory info the vendor AA recipe cannot place
         * (EINVAL), or AA while Diag\SliAA = 0 (EDENIED) - and Glide (or
         * `vcrctl sliaa`, which sends the same request) is told FAIL; > 0
         * done with warnings - still done.
         * FAIL is all the kernel can do: this request comes AFTER Glide's
         * HWCSETEXCLUSIVE and every escape an open checks, and Glide renders
         * by MMIO from here on. A Glide that ignores the answer (upstream,
         * and our fork before SLIAA-GUARD 631221b) carries on with its
         * multi-chip AA buffer layout on a board the kernel left as it was -
         * a state never measured. So the kernel's refusal protects .124 only
         * TOGETHER with the SLIAA-GUARD glide3x.dll, or with the Glide AA
         * configuration verified 0/2/5 before a Glide app runs. */
        rs->resStatus = (!rc && (LONG)sr.result >= 0) ? VCR_HWC_OK : VCR_HWC_FAIL;
        VcrDd(rs->resStatus == VCR_HWC_OK && !sr.result ? VCR_LV_INFO : VCR_LV_WARN,
              VCR_EV_HWC_SLIAA, ci->dwChips, ci->dwsliEn | (ci->dwaaEn << 1), sr.result,
              sr.clock_6k_hz, "SLI_AA_REQUEST -> ioctl %u, result %d, %u chips live", rc,
              (LONG)sr.result, sr.sli_chips);
        break;
    }

    case VCR_HWC_VIDTIMING:             /* Glide ignores the answer */
        rs->resStatus = VCR_HWC_OK;
        break;

    default:                            /* windowed-surface ops, AGP, ctx dword */
        break;
    }
    VcrDd(rs->resStatus == VCR_HWC_OK ? VCR_LV_DEBUG : VCR_LV_WARN, VCR_EV_HWC_REQUEST,
          rq->which, pid, (ULONG)rs->resStatus, 1, "hwcext %x", rq->which);
}

/* ---- DrvEscape --------------------------------------------------------------- */

/* the harness escapes that reach the chip behind the HAL's back: a register
 * or PCI poke, a snapshot, the engine reset, the core clock, G01's FIFO
 * guard, the tiled buffer lab */
static int cf_tool_escape(ULONG iEsc)
{
    return iEsc == VCR_ESC_REG || iEsc == VCR_ESC_PCI || iEsc == VCR_ESC_SNAPSHOT ||
           iEsc == VCR_ESC_RESET_ENGINE || iEsc == VCR_ESC_CLOCK || iEsc == VCR_ESC_FIFO ||
           iEsc == VCR_ESC_LAB;
}

ULONG APIENTRY DrvEscape(SURFOBJ *pso, ULONG iEsc, ULONG cjIn, PVOID pvIn,
                         ULONG cjOut, PVOID pvOut)
{
    VCR_PDEV *pd = pso ? (VCR_PDEV *)pso->dhpdev : NULL;
    DWORD rc, got = 0;

    if (!pd)
        return 0;
    /* the Direct3D command FIFO (Diag\\D3DCmdFifo, vcrdd_cmdfifo.c): drained
     * and off before a tool touches the chip. "No vcrctl while a Direct3D game
     * runs" stands - this only makes a slip harmless */
    if (pd->cf.armed && cf_tool_escape(iEsc))
        VcrDdQuiesce(pd, VCR_CF_D_TOOL);

    switch (iEsc) {
    case QUERYESCSUPPORT:
        return (cjIn >= sizeof(ULONG) && pvIn && supported(*(ULONG *)pvIn)) ? 1 : 0;

    case OPENGL_GETINFO: {
        vcr_info info;
        VCR_OPENGL_INFO *oi = (VCR_OPENGL_INFO *)pvOut;
        ULONG i;
        if (!oi || cjOut < sizeof *oi || !get_info(pd, &info))
            return 0;
        memset(oi, 0, sizeof *oi);
        oi->ulVersion = info.ogl_version;
        oi->ulDriverVersion = info.ogl_driver_version;
        for (i = 0; i < 31 && info.ogl_name[i]; i++)
            oi->awch[i] = info.ogl_name[i];
        VcrDd(VCR_LV_INFO, VCR_EV_DD_ESCAPE, iEsc, cjIn, cjOut, 1, "OPENGL_GETINFO");
        return 1;
    }

    case VCR_EXT_HWC:
    case VCR_EXT_HWC_OLD:
    case VCR_EXT_HWC_WXP:
        if (!pvIn || cjIn < 8 || !pvOut || cjOut < sizeof(vcr_i32))
            return 0;
        hwc(pd, (const vcr_hwc_req *)pvIn, (vcr_hwc_res *)pvOut, cjOut);
        return 1;

    case VCR_ESC_INFO:
        rc = VcrIoctl(pd->hDriver, IOCTL_VCR_INFO, NULL, 0, pvOut, cjOut, &got);
        return rc ? 0 : got;

    case VCR_ESC_LOG_READ:
        rc = VcrIoctl(pd->hDriver, IOCTL_VCR_LOG_READ, pvIn, cjIn, pvOut, cjOut, &got);
        return rc ? 0 : got;

    case VCR_ESC_LOG_MARK:
        if (!pvIn || cjIn < sizeof(vcr_log_write_req))
            return 0;
        ((vcr_log_write_req *)pvIn)->src = VCR_SRC_TOOL;
        return VcrIoctl(pd->hDriver, IOCTL_VCR_LOG_WRITE, pvIn, cjIn, NULL, 0, NULL) ? 0 : 1;

    case VCR_ESC_REG:
        /* a poke (Diag\\AllowPoke) can rewrite pciInit0's low-water mark: the
         * Direct3D FIFO credit reads it again before its next refill (a store) */
        vcr_cr_reserve_stale(&pd->cr);
        rc = VcrIoctl(pd->hDriver, IOCTL_VCR_REG, pvIn, cjIn, pvOut, cjOut, &got);
        return rc ? 0 : got;

    case VCR_ESC_PCI:
        rc = VcrIoctl(pd->hDriver, IOCTL_VCR_PCI_OP, pvIn, cjIn, pvOut, cjOut, &got);
        return rc ? 0 : got;

    case VCR_ESC_SNAPSHOT:
        rc = VcrIoctl(pd->hDriver, IOCTL_VCR_SNAPSHOT, NULL, 0, pvOut, cjOut, &got);
        return rc ? 0 : got;

    case VCR_ESC_RESET_ENGINE:
        return VcrIoctl(pd->hDriver, IOCTL_VCR_RESET_ENGINE, NULL, 0, NULL, 0, NULL) ? 0 : 1;

    case VCR_ESC_BOOT_OK:
        return VcrIoctl(pd->hDriver, IOCTL_VCR_BOOT_OK, NULL, 0, NULL, 0, NULL) ? 0 : 1;

    case VCR_ESC_CLOCK: {
        /* the core clock, live (include/vcr_clock.h). The miniport cannot see
         * which process holds the board for Glide - this PDEV can. While one
         * does, its register writes come straight from user mode and every 2D
         * path here stands back from the chip; a clock change stands back too:
         * the request becomes a GET (the answer still carries the clocks) and
         * says EXCLUSIVE. A short request goes through as it came, for the
         * miniport to answer BAD_REQUEST. */
        vcr_clock_req rq;
        ULONG refused = 0;
        PVOID in = pvIn;
        ULONG inlen = cjIn;
        if (!pvOut || cjOut < sizeof(vcr_clock_res))
            return 0;
        if (pvIn && cjIn >= sizeof rq) {
            memcpy(&rq, pvIn, sizeof rq);
            if ((rq.op == VCR_CLOCK_OP_SET || rq.op == VCR_CLOCK_OP_RESTORE) && pd->exclusive_pid) {
                refused = rq.op;
                rq.op = VCR_CLOCK_OP_GET;
            }
            in = &rq;
            inlen = sizeof rq;
        }
        rc = VcrIoctl(pd->hDriver, IOCTL_VCR_CLOCK, in, inlen, pvOut, cjOut, &got);
        if (rc)
            return 0;
        ((vcr_clock_res *)pvOut)->exclusive_pid = pd->exclusive_pid;
        if (refused) {
            ((vcr_clock_res *)pvOut)->result = VCR_CLOCK_R_EXCLUSIVE;
            ((vcr_clock_res *)pvOut)->target_khz = refused == VCR_CLOCK_OP_SET ? rq.target_khz
                                                   : ((vcr_clock_res *)pvOut)->boot_khz;
            VcrDd(VCR_LV_WARN, VCR_EV_CORE_CLOCK, 3, VCR_CLOCK_R_EXCLUSIVE, pd->exclusive_pid,
                  rq.target_khz, "core clock change refused: Glide program %u holds the board",
                  pd->exclusive_pid);
        }
        return got;
    }

    case VCR_ESC_FIFO:
        /* the stale command FIFO guard (G01): chip 0's command FIFOs and the
         * guard's counters (QUERY), or the guarded reset (GUARD) - vcrctl
         * fifo, d3dprobe. vcrdd_2d.c VcrDdFifoEscape: while a Glide program
         * holds the board a GUARD becomes a QUERY, and both answer OWNED where
         * a GUARD would have reset - as the clock above answers EXCLUSIVE */
        return VcrDdFifoEscape(pd, cjIn, pvIn, cjOut, pvOut);

    case VCR_ESC_LAB:
        /* the tiled buffer lab - MEASUREMENT ONLY (vcrdd_lab.c, vcr_tiled.h):
         * read the bits (vcrctl lab) or change them (vcrctl lab set <hex>).
         * VSA-100 only, RAM only - a reboot clears them - and every request
         * is answered with what the lab did since the bits last changed */
        return VcrDdLabEscape(pd, cjIn, pvIn, cjOut, pvOut);

    case VCR_ESC_DD_STATS:
        if (!pvOut || cjOut < 4 * sizeof(ULONG))
            return 0;
        ((ULONG *)pvOut)[0] = pd->ulMode;
        ((ULONG *)pvOut)[1] = pd->exclusive_pid;
        ((ULONG *)pvOut)[2] = pd->hwc_requests;
        ((ULONG *)pvOut)[3] = (ULONG)(ULONG_PTR)pd->pjScreen;
        return 4 * sizeof(ULONG);

    case VCR_ESC_2D_STATS: {
        /* read only: what the 2D engine did on this PDEV (gdilab reads it
         * around each text case, so a pass is known to be the engine's).
         * A caller built before the pattern/line counters were appended asks
         * for the shorter struct and gets exactly that much. */
        vcr_2d_stats all, *st = &all;
        ULONG i, n = cjOut < sizeof all ? cjOut : (ULONG)sizeof all;
        if (!pvOut || n < VCR_2DS_SIZE_V1)
            return 0;
        memset(st, 0, sizeof *st);
        st->size = n;
        st->flags = (pd->g2d_ok ? VCR_2DS_F_ENGINE : 0) |
                    (pd->g2d_ok && !pd->text_off ? VCR_2DS_F_TEXT : 0) |
                    (pd->g2d_ok && pd->pat_on ? VCR_2DS_F_PAT : 0) |
                    (pd->g2d_ok && pd->line_on ? VCR_2DS_F_LINE : 0);
        st->bpp = pd->bpp;
        st->ops = pd->g2d_ops;
        st->gdi_copies = pd->g2d_gdi_copies;
        st->gdi_fills = pd->g2d_gdi_fills;
        st->text_calls = pd->text_calls;
        st->text_glyphs = pd->text_glyphs;
        st->text_clipped = pd->text_clipped;
        st->text_rects = pd->text_rects;
        st->text_blits = pd->text_blits;
        st->text_fifo_waits = pd->text_fifo_waits;
        st->text_punts = pd->text_punts;
        for (i = 0; i < VCR_2DS_PUNT_SLOTS; i++)
            st->text_punt_why[i] = pd->text_punt_why[i];
        st->pat_fills = pd->pat_fills;
        st->pat_punts = pd->pat_punts;
        st->line_fills = pd->line_fills;
        st->line_punts = pd->line_punts;
        memcpy(pvOut, st, n);
        return n;
    }
    }
    return 0;
}
