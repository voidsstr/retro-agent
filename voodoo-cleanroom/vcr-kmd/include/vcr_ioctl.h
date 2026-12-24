/*
 * vcr_ioctl.h - the private contract of the vcr-kmd driver pair:
 *   miniport <-> display DLL : IOCTL_VCR_* (EngDeviceIoControl)
 *   user tools -> display DLL: VCR_ESC_* (ExtEscape), forwarded to the IOCTLs
 *
 * Escape codes sit above 0x10000 (Microsoft reserves 0..0x10000; the Glide
 * fork's hwcext.h records XP refusing low third-party codes). Structures are
 * fixed-width and identical for the kernel and for 32-bit user tools.
 */
#ifndef VCR_IOCTL_H
#define VCR_IOCTL_H

#include "vcr_types.h"
#include "vcr_log.h"

#define VCR_KMD_VERSION_MAJOR   0
#define VCR_KMD_VERSION_MINOR   1
#define VCR_KMD_VERSION_NUM     ((VCR_KMD_VERSION_MAJOR << 16) | VCR_KMD_VERSION_MINOR)
#ifndef VCR_KMD_BUILD
#define VCR_KMD_BUILD           0
#endif

/* CTL_CODE(FILE_DEVICE_VIDEO, fn, METHOD_BUFFERED, FILE_ANY_ACCESS) */
#define VCR_CTL(fn)             ((0x23u << 16) | ((fn) << 2))
#define IOCTL_VCR_INFO          VCR_CTL(0xa00)
#define IOCTL_VCR_LOG_WRITE     VCR_CTL(0xa01)
#define IOCTL_VCR_LOG_READ      VCR_CTL(0xa02)
#define IOCTL_VCR_MAP_GLIDE     VCR_CTL(0xa03)
#define IOCTL_VCR_UNMAP_GLIDE   VCR_CTL(0xa04)
#define IOCTL_VCR_PCI_OP        VCR_CTL(0xa05)
#define IOCTL_VCR_REG           VCR_CTL(0xa06)
#define IOCTL_VCR_SLI           VCR_CTL(0xa07)
#define IOCTL_VCR_BOOT_OK       VCR_CTL(0xa08)
#define IOCTL_VCR_SNAPSHOT      VCR_CTL(0xa09)
#define IOCTL_VCR_CTX_DWORD     VCR_CTL(0xa0a)
#define IOCTL_VCR_RESTORE_MODE  VCR_CTL(0xa0b)
#define IOCTL_VCR_RESET_ENGINE  VCR_CTL(0xa0c)
#define IOCTL_VCR_DDFLIP        VCR_CTL(0xa0d)
#define IOCTL_VCR_VBLANK        VCR_CTL(0xa0e)
#define IOCTL_VCR_CLOCK         VCR_CTL(0xa0f)  /* vcr_clock_req -> vcr_clock_res (include/vcr_clock.h) */
#define IOCTL_VCR_FIFO_GUARD    VCR_CTL(0xa10)  /* vcr_fifo_guard_req -> vcr_fifo_guard_res (include/vcr_fifoguard.h) */

#define VCR_ESC_BASE            0x56430000u     /* 'VC' */
#define VCR_ESC_INFO            (VCR_ESC_BASE + 1)
#define VCR_ESC_LOG_READ        (VCR_ESC_BASE + 2)
#define VCR_ESC_LOG_MARK        (VCR_ESC_BASE + 3)
#define VCR_ESC_REG             (VCR_ESC_BASE + 4)
#define VCR_ESC_PCI             (VCR_ESC_BASE + 5)
#define VCR_ESC_SNAPSHOT        (VCR_ESC_BASE + 6)
#define VCR_ESC_BOOT_OK         (VCR_ESC_BASE + 7)
#define VCR_ESC_DD_STATS        (VCR_ESC_BASE + 8)
#define VCR_ESC_RESET_ENGINE    (VCR_ESC_BASE + 9)
#define VCR_ESC_2D_STATS        (VCR_ESC_BASE + 10)  /* vcr_2d_stats: the display driver's 2D counters */
#define VCR_ESC_CLOCK           (VCR_ESC_BASE + 11)  /* IOCTL_VCR_CLOCK: the core clock, live */
#define VCR_ESC_FIFO            (VCR_ESC_BASE + 12)  /* IOCTL_VCR_FIFO_GUARD: Glide's command FIFOs, the guard */
#define VCR_ESC_LAB             (VCR_ESC_BASE + 14)  /* vcr_lab_req -> vcr_lab_res: the tiled buffer lab (display DLL, RAM only) */

/* ---- M0.1: the Direct3D plan's allocation table (docs/d3d-plan.md 2.0) --------------
 * Every switch bit, vcr_info field, IOCTL, escape and event code a d3d-plan
 * item takes is allocated HERE, once, before its code is written: the
 * independent designs collided (eight claimed vcr_info flag 0x8000, about
 * seven display event 513/24-25, two IOCTL 0xa10, and G02's 514 'what'
 * codes reused G01's). A RESERVED entry belongs to a planned item whose code
 * has not landed: it is NOT free, and the item takes it under the name given
 * here. Pinned by tests/native/test_vcr_kmd_abi.c (every bit distinct and
 * single, nothing reserved reused, one owner per 514 'what') and
 * tests/python/test_vcr_kmd_fifoguard.py (these names defined nowhere else,
 * every 514 call site by name).
 *
 *   Diag\D3DSafe    ONE DWORD for stability (M1), read at boot, absent = 0 =
 *                   every bit off; reported to the display DLL in vcr_info.d3dsafe
 *     bit 0         VCR_D3DSAFE_FIFO - the stale command FIFO guard (G01, M1.1)
 *     bit 1         VCR_D3DSAFE_BASELINE - the Direct3D-owned 3D baseline (G03),
 *                   VSA-100 only, read from vcr_info.d3dsafe (no
 *                   VCR_INFO_F_ flag)
 *     bit 2         VCR_D3DSAFE_RECOVER, reserved - the give-up's engine reset
 *                   (G02 part B, M1.3)
 *     bit 3         VCR_D3DSAFE_REPORT, reserved - a lost engine answered to
 *                   Direct3D (G02 part C, M1.3: a bit of its own, not shared
 *                   with part B as G02.md had it)
 *     bit 4         VCR_D3DSAFE_FLIPWAIT - Direct3D waits out a pending flip
 *                   before it draws into the front that flip is replacing
 *                   (include/vcr_flip.h, 2026-12-06: System Shock 2's flicker)
 *     bit 7         VCR_D3DSAFE_FAULT, reserved - G02 part D's fault injection:
 *                   test runs only, never left armed
 *     bits 5-6, 8-31  free
 *   Diag\D3DFeat    ONE DWORD for features (M2/M3), absent = 0, read at boot,
 *                   reported in vcr_info.d3dfeat (since 2026-12-06)
 *     bit 0         VCR_D3DFEAT_TILEDRT - tiled render targets through private
 *                   shadows (include/vcr_tiledrt.h, display/vcrdd_trt.c), VSA-100
 *     bit 1         VCR_D3DFEAT_PROF - the frame profile counters, log-only
 *                   (include/vcr_prof.h): rdtsc around the FIFO waits, syncs,
 *                   copies, Lock, Flip and the D3D calls; 513 what 28-32 every
 *                   256 flips. Any chip
 *     bits 2-31     free
 *   Diag\D3DFastSetup  ONE DWORD for the Direct3D VERTEX TRANSPORT (perf.md P3,
 *                   designs G48 + G58, 2026-12-07), read at boot, reported in
 *                   vcr_info.d3d_fastsetup. ABSENT = VCR_FS_DEFAULT = 0x11
 *                   (bits 0 + 4) since 2026-12-23 - until then absent = 0.
 *                   A value that is present is used exactly as it is: 0 =
 *                   every bit off. Any chip: the setup unit, sARGB and the
 *                   PCI FIFO's free count are the Banshee's, the Voodoo3's
 *                   and the VSA-100's alike. With every bit off the register
 *                   traffic - registers, values, order and status reads - is
 *                   the proven driver's. A REG_DWORD: VcrDiagGet takes the
 *                   first 4 bytes of a value of any type that holds 4-12, so
 *                   a REG_SZ "19" would read as 0x00390031; any other value -
 *                   a REG_SZ "", or one of 6 or more characters - reads as
 *                   ABSENT: the default, not 0
 *     bit 0         VCR_FS_PACKED - the vertex colour as ONE packed sARGB write,
 *                   not four sRed..sAlpha floats (G58 part A)
 *     bit 1         VCR_FS_CREDIT - the PCI FIFO's free count spent as credit, a
 *                   write at a time, the low-water mark kept in reserve and
 *                   read again after any other user of the chip; refused on
 *                   a FIFO where full < reserve + 12 (G48, vcr_fifocredit.h)
 *     bit 2         VCR_FS_STRIP - strip and fan continuation (G49 part A,
 *                   2026-12-24; default OFF, host-proven, NOT yet run on
 *                   silicon): TRIANGLESTRIP, TRIANGLEFAN, INDEXEDTRIANGLE-
 *                   STRIP/FAN and TRIANGLEFAN_IMM reach the setup unit as one
 *                   vertex and an sDrawTriCMD a triangle after the first, a
 *                   fan with SM_FAN set at its start and put back after it;
 *                   a vertex whose S/W or T/W passes 256 sends the rest of
 *                   its primitive as three-vertex triangles (the S/W guard).
 *                   Refused - the old path - on a flat or wireframe state, a
 *                   vertex out of range, or with Diag\D3DCmdFifo's ring on
 *     bit 3         VCR_FS_AUTOSTRIP - autostrip of indexed lists (G49 part B,
 *                   2026-12-24; default OFF, host-proven, NOT yet run on
 *                   silicon; independent of bit 2): INDEXEDTRIANGLELIST and
 *                   INDEXEDTRIANGLELIST2 send a triangle that shares the
 *                   edge the setup unit keeps as one vertex and an
 *                   sDrawTriCMD, as a strip or a fan (SM_FAN put back after
 *                   the list); any other triangle as three vertices. The
 *                   same S/W guard and refusals as bit 2; culling as the
 *                   state sets SM_CULL (a list wound against the chip's
 *                   parity starts again). TRIANGLELIST is never autostripped
 *     bit 4         VCR_FS_W1SHARE - TMU1 takes W from W0: sSetupMode W1 clear,
 *                   no sOow1 (G58 part B)
 *     bit 5         VCR_FS_VERIFY - the credit checked at a status read before
 *                   every vertex and take (G48); nothing without bit 1
 *     bit 6         VCR_FS_NORESERVE - the credit spends the whole free count
 *                   (G48, an experiment for supervised runs); nothing without bit 1
 *     bit 7         VCR_FS_PRUNE, reserved - Glide's parameter pruning (G58 part C)
 *     bit 8         VCR_FS_NOGUARD - TEST ONLY: bits 2 and 3 without their S/W
 *                   guard (G49 experiment E4 - design 4.2's "bit 7", which G58
 *                   part C holds); nothing without bit 2 or 3; never left armed
 *     bits 9-31     free
 *   Diag\D3DCmdFifo  ONE DWORD for the Direct3D HAL's own COMMAND FIFO (design
 *                   G47, 2026-12-22), absent = 0 = every bit off, read at boot,
 *                   reported in vcr_info.d3d_cmdfifo. NOT yet run on silicon.
 *                   With every bit off the register traffic and the DirectDraw
 *                   heap are the proven driver's; with bit 0 the HAL fills
 *                   cmdFifo0 at Glide's window [0x18000, 0x117000) through the
 *                   LFB (include/vcr_cmdfifo.h, display/vcrdd_cmdfifo.c)
 *     bit 0         VCR_D3DCMDFIFO_ARM - arm the ring on a VSA-100 at the first
 *                   Direct3D draw (never at boot or at a mode set)
 *     bit 1         VCR_D3DCMDFIFO_V3 - allow it on a Banshee/Voodoo3: the 86Box
 *                   bed's pre-silicon pass. Never on a fleet box
 *     bit 2         VCR_D3DCMDFIFO_TEXFLUSH, reserved - phase 1b: the texture
 *                   cache flush through the ring instead of a disarm
 *     bit 3         VCR_D3DCMDFIFO_PARANOID - diagnosis: a fence after every
 *                   packet and a full range check of every read-pointer poll
 *     bit 4         VCR_D3DCMDFIFO_BISECT - diagnosis: drain at the end of every
 *                   DrawPrimitives2 and Clear2 (no run-ahead across calls)
 *     bits 5-31     free
 *   lab             NOT a d3d-plan item and NOT a switch: the tiled buffer lab
 *                   (measurement only, vcr_tiled.h) - escape +14 VCR_ESC_LAB,
 *                   514 'what' 24 VCR_DDE_LAB (past the reservations: escape
 *                   +13 is G02's, 'what' 7-15 G02's and 16-23 G03's). RAM
 *                   only, in the display DLL: no Diag bit, no vcr_info field,
 *                   no IOCTL
 *   vcr_info        grows by appended FIELDS (d3dsafe, d3dfeat, d3d_fastsetup,
 *                   d3d_cmdfifo),
 *                   never by more VCR_INFO_F_* bits for these words; read
 *                   through VCR_INFO_HAS
 *   IOCTL 0xa10     IOCTL_VCR_FIFO_GUARD (G01); 0xa11 reserved -
 *                   IOCTL_VCR_ENGINE_LOST (G02) - next free 0xa12
 *   escape +12      VCR_ESC_FIFO (G01); +13 reserved - VCR_ESC_ENGINE_FAULT
 *                   (G02 part D); +14 VCR_ESC_LAB (the lab, above) - next free
 *                   VCR_ESC_BASE + 15
 *   events          (vcr_events.h) 309 VCR_EV_FIFO_GUARD, 406 VCR_EV_GLIDE_GONE
 *                   (G01, miniport); 804 reserved - VCR_EV_ENGINE_LOST (G02,
 *                   miniport) - next free 310 / 407 / 805
 *                   514 VCR_EV_DD_ENGINE - the display DLL's engine events, one
 *                   id, by 'what' (VCR_DDE_* below): 1 armed (shared by every
 *                   D3DSafe/D3DFeat bit), 2-6 G01, 7-15 reserved for G02, 16 G03's
 *                   residue read, 17-23 reserved for G03, 24 VCR_DDE_LAB (the
 *                   lab, above) - next free what 25
 *                   515 VCR_EV_DD_CMDFIFO - the Direct3D command FIFO (G47), by
 *                   'what' (VCR_CFE_* below): 1 first arm, 2 refused, 3 failure,
 *                   4 its fingerprint, 5 the reset after it, 6-8 the counters,
 *                   9 the switch at init, 10 the disarms by reason - next free
 *                   event 516, what 11
 *                   513 VCR_EV_DD_D3D what 28-32: the profile report (D3DFeat
 *                   bit 1); 33-37: Diag\D3DFastSetup (G48/G58) - 33 armed,
 *                   34 a context's FIFO line, 35 its setup-payload line, 36 a
 *                   credit miss (VCR_FS_VERIFY), 37 the reserve re-read after
 *                   a stale mark moved it or turned the credit off;
 *                   24-27 and 38-40: tiled render targets (D3DFeat bit 0) -
 *                   24 a shadow not allocated, 25 a shadow made, 26 a copy
 *                   failed, 27 a context's summary, 38 a STALE shadow dropped
 *                   (its block is another surface's now), 39 a shadow freed
 *                   when a surface on its block was destroyed, 40 the stale
 *                   drop's new surface (size, pitch, caps);
 *                   41-44: the surface handle table (vcr_htab.h, 2026-12-23) -
 *                   41 it grew, 42 the pool refused a growth, 43 a context's
 *                   texture refusals, 44 a DirectDraw local's names forgotten;
 *                   45-50: G49's census, always on, log only (vcr_3dstrip.h in
 *                   shadow, 2026-12-23) - 45 a drawing family's commands and
 *                   triangles, 46 part A's shadow, 47 part B's, 48 their
 *                   refusals, 49 the vertices, 50 G53's state sends;
 *                   51-52: G49 part A (D3DFastSetup bit 2, 2026-12-24) - 51
 *                   what it SENT at a context's end, 52 its arming;
 *                   53-54: G49 part B (D3DFastSetup bit 3, 2026-12-24) - 53
 *                   what it SENT at a context's end, 54 its arming -
 *                   next free 513 what 55
 * ------------------------------------------------------------------------------------- */
#define VCR_D3DSAFE_FIFO        0x1u    /* Diag\D3DSafe bit 0: the stale command FIFO guard (G01) */
#define VCR_D3DSAFE_BASELINE    0x2u    /* Diag\D3DSafe bit 1: the Direct3D baseline (G03, VSA-100) */
#define VCR_D3DSAFE_RECOVER     0x4u    /* bit 2, reserved: the give-up's engine reset (G02 B) */
#define VCR_D3DSAFE_REPORT      0x8u    /* bit 3, reserved: a lost engine answered (G02 C) */
#define VCR_D3DSAFE_FLIPWAIT    0x10u   /* Diag\D3DSafe bit 4: Direct3D waits out a pending flip */
#define VCR_D3DSAFE_FAULT       0x80u   /* bit 7, reserved: fault injection, tests only (G02 D) */
/* the D3DSafe bits this build acts on, and the bits a planned item holds. A
 * bit in RESERVED is read by nothing until its item lands (the display DLL's
 * "armed" line names it as ignored); a bit in neither is free. */
#define VCR_D3DSAFE_IMPLEMENTED (VCR_D3DSAFE_FIFO | VCR_D3DSAFE_BASELINE | \
                                 VCR_D3DSAFE_FLIPWAIT)
#define VCR_D3DSAFE_RESERVED    (VCR_D3DSAFE_RECOVER | VCR_D3DSAFE_REPORT | \
                                 VCR_D3DSAFE_FAULT)
#define VCR_D3DFEAT_TILEDRT     0x1u    /* Diag\D3DFeat bit 0: tiled render targets (shadows) */
#define VCR_D3DFEAT_PROF        0x2u    /* Diag\D3DFeat bit 1: frame profile counters (log-only) */
#define VCR_D3DFEAT_IMPLEMENTED (VCR_D3DFEAT_TILEDRT | VCR_D3DFEAT_PROF)
/* Diag\D3DFastSetup (the table above): the Direct3D vertex transport. The
 * display DLL acts on IMPLEMENTED bits only - a RESERVED bit (a G58 part C
 * build's) armed on this build does nothing. The armed line (513 what
 * 33) has b = the bits armed and c = the word as read, so c & ~b names every
 * bit not acted on; d is the credit's reserve. VERIFY and NORESERVE act only
 * with CREDIT, NOGUARD only with STRIP or AUTOSTRIP; with STRIP armed a
 * second line follows, 513 what 52, and with AUTOSTRIP another, 513 what 54,
 * each saying whether the S/W guard is on */
#define VCR_FS_PACKED           0x01u   /* bit 0: sARGB, one write (G58 A) */
#define VCR_FS_CREDIT           0x02u   /* bit 1: the PCI FIFO credit (G48) */
#define VCR_FS_STRIP            0x04u   /* bit 2: strip/fan continuation (G49 part A, default off) */
#define VCR_FS_AUTOSTRIP        0x08u   /* bit 3: indexed lists autostripped (G49 part B, default off) */
#define VCR_FS_W1SHARE          0x10u   /* bit 4: TMU1 takes W0, no sOow1 (G58 B) */
#define VCR_FS_VERIFY           0x20u   /* bit 5: the credit checked at every take (G48; needs bit 1) */
#define VCR_FS_NORESERVE        0x40u   /* bit 6: no low-water reserve (G48, supervised; needs bit 1) */
#define VCR_FS_PRUNE            0x80u   /* bit 7, reserved: parameter pruning (G58 C) */
#define VCR_FS_NOGUARD          0x100u  /* bit 8, TEST ONLY: bits 2/3 without the S/W guard (G49 E4; needs 2 or 3) */
#define VCR_FS_IMPLEMENTED      (VCR_FS_PACKED | VCR_FS_CREDIT | VCR_FS_W1SHARE | VCR_FS_VERIFY | \
                                 VCR_FS_NORESERVE | VCR_FS_STRIP | VCR_FS_AUTOSTRIP | VCR_FS_NOGUARD)
#define VCR_FS_RESERVED         (VCR_FS_PRUNE)
/* the word when Diag\\D3DFastSetup is ABSENT (miniport/vcrmp.c VcrFindAdapter;
 * since 2026-12-23, 0 before): G58 parts A and B, packed colour and TMU1's W
 * from W0. The FIFO credit (bit 1, G48: 1177 misses in 60 s of SS2 on
 * 2026-12-08) is never in it, so neither are VERIFY and NORESERVE. Evidence:
 *   System Shock 2, 2026-12-08: +1.8 %, pixel-exact, 26 % fewer setup words
 *     (evidence/fastsetup_boots)
 *   Counter-Strike: Source v34 timedemo, 2026-12-23: +5.2 % (4.47 fps against
 *     4.25), every B run above every A run, d3dprobe exactness 12/12 alike
 *     (evidence/perf_1223/css_fs)
 * A value that is present is used as it is: an explicit 0 turns it off */
#define VCR_FS_DEFAULT          (VCR_FS_PACKED | VCR_FS_W1SHARE)
/* Diag\\D3DCmdFifo (the table above): the Direct3D command FIFO, G47. The
 * display DLL acts on IMPLEMENTED bits only; TEXFLUSH is held for phase 1b */
#define VCR_D3DCMDFIFO_ARM      0x01u   /* bit 0: arm the ring on a VSA-100 */
#define VCR_D3DCMDFIFO_V3       0x02u   /* bit 1: ... and on a Banshee/Voodoo3 (the 86Box bed) */
#define VCR_D3DCMDFIFO_TEXFLUSH 0x04u   /* bit 2, reserved: the texture flush in the ring (phase 1b) */
#define VCR_D3DCMDFIFO_PARANOID 0x08u   /* bit 3: a fence after every packet, every poll range-checked */
#define VCR_D3DCMDFIFO_BISECT   0x10u   /* bit 4: drain at the end of every DP2/Clear2 */
#define VCR_D3DCMDFIFO_IMPLEMENTED (VCR_D3DCMDFIFO_ARM | VCR_D3DCMDFIFO_V3 | \
                                    VCR_D3DCMDFIFO_PARANOID | VCR_D3DCMDFIFO_BISECT)
#define VCR_D3DCMDFIFO_RESERVED (VCR_D3DCMDFIFO_TEXFLUSH)
/* event 515 VCR_EV_DD_CMDFIFO by 'what' (its a field), one owner each */
#define VCR_CFE_FIRST_ARM       1u      /* the first arm of a PDEV: b=base c=size d=baseSize read back */
#define VCR_CFE_REFUSED         2u      /* an arm refused, once per reason per PDEV */
#define VCR_CFE_FAILED          3u      /* a failure: b=why (VCR_CF_E_*) c=readPtrL d=status */
#define VCR_CFE_PRINT           4u      /* its fingerprint: aMin, aMax, depth<<16|holeCount */
#define VCR_CFE_RESET           5u      /* the engine reset after a failure: the direct path from here */
#define VCR_CFE_COUNT_A         6u      /* counters: b=arms c=disarms d=drains (+ wraps) */
#define VCR_CFE_COUNT_B         7u      /* counters: b=triangles c=state packets d=KB (+ polls) */
#define VCR_CFE_COUNT_C         8u      /* counters: b=refusals c=fences d=failures (+ stalls) */
#define VCR_CFE_SWITCH          9u      /* the switch at init: b=word c=on for this PDEV d=ring size */
#define VCR_CFE_DISARMS         10u     /* the disarms by reason (VCR_CF_D_* order): b=direct c=texflush d=trt */
#define VCR_CFE_NEXT_FREE       11u
/* reserved codes: G02 defines IOCTL_VCR_ENGINE_LOST, VCR_ESC_ENGINE_FAULT and
 * VCR_EV_ENGINE_LOST with exactly these values, and nothing else takes them */
#define VCR_RESERVED_IOCTL_FN_G02   0xa11u               /* VCR_CTL(0xa11): IOCTL_VCR_ENGINE_LOST */
#define VCR_RESERVED_ESC_G02        (VCR_ESC_BASE + 13)  /* VCR_ESC_ENGINE_FAULT */
#define VCR_RESERVED_EV_G02         804u                 /* VCR_EV_ENGINE_LOST, 8xx safety */

/* event 514 VCR_EV_DD_ENGINE by 'what' (its a field). Every call site names
 * one of these, and the ABI test switches over them, so a 'what' taken twice
 * is a duplicate-case compile error rather than two meanings in one ring. */
#define VCR_DDE_ARMED           1u      /* a D3DSafe/D3DFeat bit is set: b=D3DSafe c=D3DFeat d=ignored bits */
#define VCR_DDE_FG_ASKED        2u      /* G01: the guard asked the miniport (once per where and answer) */
#define VCR_DDE_FG_CTX_REFUSED  3u      /* G01: ContextCreate refused, a Glide command FIFO is on */
#define VCR_DDE_FG_SKIPPED      4u      /* G01: a DP2/Clear2/SETRENDERTARGET batch skipped, once per context */
#define VCR_DDE_FG_CTX_GONE     5u      /* G01: a context gone after skipped batches */
#define VCR_DDE_FG_STALL_RESET  6u      /* G01: a 2D command-stream stall recovered by the guard */
#define VCR_DDE_G02_FIRST       7u      /* 7-15 reserved: G02, the engine-lost record/recover/report */
#define VCR_DDE_G02_LAST        15u
#define VCR_DDE_G03_FIRST       16u     /* 16-23: G03, the Direct3D baseline */
#define VCR_DDE_G03_RESIDUE     16u     /* G03: a context's residue read found 3D state the HAL never leaves */
#define VCR_DDE_G03_LAST        23u
#define VCR_DDE_LAB             24u     /* the tiled buffer lab (measurement only; its lines:
                                         * the VCR_LABE_* block at the end of this file) */
#define VCR_DDE_NEXT_FREE       25u

/* backends */
#define VCR_HW_NONE             0
#define VCR_HW_VOODOO           1   /* Banshee / Voodoo 3 / VSA-100 */
#define VCR_HW_BOCHS            2   /* QEMU std-vga, for chassis tests only */

#define VCR_MAX_CHIPS           4

/* IOCTL_VCR_INFO / VCR_ESC_INFO: what the miniport found. */
typedef struct vcr_info {
    vcr_u32 size;               /* sizeof(vcr_info) */
    vcr_u32 version;            /* VCR_KMD_VERSION_NUM */
    vcr_u32 build;
    vcr_u32 backend;            /* VCR_HW_* */
    vcr_u32 vendor, device, subsys, revision;
    vcr_u32 bus, slot;          /* slot = PCI_SLOT_NUMBER.u.AsULONG */
    vcr_u32 nchips;
    vcr_u32 chip_slot[VCR_MAX_CHIPS];
    vcr_u32 mmio_phys[VCR_MAX_CHIPS];
    vcr_u32 lfb_phys, lfb_len;  /* BAR1 of the master */
    vcr_u32 mmio_len;
    vcr_u32 io_base, io_len;
    vcr_u32 fb_per_chip;        /* bytes */
    vcr_u32 desktop_offset;     /* desktop start in video memory */
    vcr_u32 cur_mode;           /* index into the mode list, ~0 = none */
    vcr_u32 cur_w, cur_h, cur_bpp, cur_hz, cur_stride;
    vcr_u32 nmodes;
    vcr_u32 boot_attempts;
    vcr_u32 boot_good;          /* 1 once the stable-boot timer fired */
    vcr_u32 exclusive_pid;      /* Glide owner, 0 = none */
    vcr_u32 sli_active;
    vcr_u32 log_next_seq;
    vcr_u32 flags;              /* VCR_INFO_F_* */
    vcr_u32 ogl_version, ogl_driver_version;
    vcr_u16 ogl_name[32];       /* OpenGLDrivers key name (UTF-16) */
    /* multi-chip (appended - older tools read a shorter struct) */
    vcr_u32 glide_chips;        /* what GETDEVICECONFIG tells Glide: 1, 2 or 4 */
    vcr_u32 sli_chips;          /* chips in the live SLI/AA session, 0 = none */
    vcr_u32 sli_result;         /* last vcr_sli_set() result (int) */
    vcr_u32 clock_6k_hz;        /* last V5 6000 external clock programmed, 0 = never */
    vcr_u32 slave_bar0[VCR_MAX_CHIPS];
    /* the monitor (appended) */
    vcr_u32 edid_ok;            /* a valid EDID came over DDC */
    vcr_u32 mon_filter;         /* the mode list honours its range limits */
    vcr_u32 mon_hmin_khz, mon_hmax_khz, mon_vmin_hz, mon_vmax_hz, mon_max_pixclk_khz;
    char    mon_pnp[4];         /* "SNY" */
    vcr_u32 mon_product;
    char    mon_name[16];
    vcr_u8  edid[128];          /* the block as read */
    /* where the mon_* limits came from (appended): VCR_MON_SRC_* of
     * vcr_edid.h - 1 EDID, 2 SAME, 3 ENVELOPE, 4 DEFAULT, 0 none (filter off
     * or a virtual display). edid_ok alone cannot tell a same-monitor range
     * from the envelope or the default, and the host gate must. */
    vcr_u32 mon_src;
    /* the Direct3D plan's switch words (appended, M0.1 - the allocation table
     * above): Diag\D3DSafe and Diag\D3DFeat as the miniport read them at boot,
     * 0 = every bit off. A miniport that predates them answers a shorter
     * struct, so read them through VCR_INFO_HAS: absent reads as off. */
    vcr_u32 d3dsafe;
    vcr_u32 d3dfeat;            /* Diag\\D3DFeat as read at boot: VCR_D3DFEAT_* (bit 0 TILEDRT, 1 PROF) */
    /* the log gate (appended 2026-12-07, d3d-plan G52 part A): the highest
     * level the display DLL should SEND - the miniport's Diag\\LogLevel, read
     * once at boot and never changed after, so an event above it is dropped
     * before it is formatted or IOCTL'd and the ring is exactly what it was.
     * VCR_LV_TRACE (send everything, the miniport filters as before) when
     * Diag\\LogGate = 0. Absent (an older miniport): send everything */
    vcr_u32 log_send;
    /* Diag\\D3DFastSetup as read at boot (appended 2026-12-07, designs
     * G48/G58 - the M0.1 table above): VCR_FS_* bits, 0 = the proven vertex
     * transport; VCR_FS_DEFAULT (0x11) when the Diag value is absent, since
     * 2026-12-23 - the miniport decides it, so a miniport before that sends
     * 0 for an absent value. Absent from vcr_info (an older miniport): off */
    vcr_u32 d3d_fastsetup;
    /* Diag\\D3DCmdFifo as read at boot (appended 2026-12-22, design G47 - the
     * M0.1 table above): VCR_D3DCMDFIFO_* bits, 0 = no command FIFO of the
     * HAL's own. Absent (an older miniport): off */
    vcr_u32 d3d_cmdfifo;
} vcr_info;
/* did the miniport that answered fill `field`? It sets size to ITS
 * sizeof(vcr_info), so an appended field is told apart from a real 0. */
#define VCR_INFO_HAS(v, field)  ((v).size >= __builtin_offsetof(vcr_info, field) + sizeof((v).field))
#define VCR_INFO_F_ALLOW_POKE   0x1
#define VCR_INFO_F_NO_TEXPORT   0x8     /* Diag\\TexPortFlush = 0: no texture-port write in the flush */
#define VCR_INFO_F_NO_D3D       0x4     /* Diag\\D3D = 0: no Direct3D HAL */
#define VCR_INFO_F_NO_ACCEL2D   0x2     /* Diag\\Accel2D = 0: the display driver draws in software */
/* default-OFF switches: a POSITIVE flag, so a miniport that predates one never arms it */
#define VCR_INFO_F_D3D32        0x10    /* Diag\\D3D32 = 1: 32 bpp Direct3D targets on a VSA-100 */
#define VCR_INFO_F_RESET3D      0x20    /* Diag\\Reset3D = 1: clear Glide's 3D state on chip 0 at release */
/* default OFF like the two above (a positive flag), but read at every
 * IOCTL_VCR_INFO: the display driver asks at each DrvEnableSurface, so a new
 * PDEV - a mode change - picks it up, no reboot. OFF because the engine text
 * path, though 0-bad on the 86Box bed, drew FEWER glyphs/s there than the
 * software path it replaces and has never run on silicon (2026-09-27). */
#define VCR_INFO_F_TEXT2D       0x40    /* Diag\\Accel2DText = 1: DrvTextOut on the 2D engine */
/* the same kind (positive, read at every IOCTL_VCR_INFO) for the 8x8 mono
 * pattern fills and the axis-aligned cosmetic lines (2026-09-27; default ON
 * in the miniport since 2026-09-28 - an older miniport never sets them) */
#define VCR_INFO_F_PAT2D        0x80    /* Diag\\Accel2DPattern = 1: mono brushes on the engine */
#define VCR_INFO_F_LINE2D       0x100   /* Diag\\Accel2DLine = 1: horizontal/vertical lines */
/* Diag\\D3DBigTex (read at boot, default 0 - positive flags, so a miniport
 * that predates them never arms them): the VSA-100 texture path, one bit
 * each. Any of them also gives the HAL's texBaseAddr its whole 26 bits
 * (include/vcr_texlod.h); a Banshee/Voodoo3 display driver ignores all three */
#define VCR_INFO_F_BIGTEX       0x200   /* D3DBigTex bit 0: textures up to 2048x2048 */
#define VCR_INFO_F_TEXDXT       0x400   /* D3DBigTex bit 1: DXT1/DXT3/DXT5 (FOURCC) textures */
#define VCR_INFO_F_TEX32        0x800   /* D3DBigTex bit 2: A8R8G8B8 textures */
/* default OFF, a positive flag read at every IOCTL_VCR_INFO (the next mode
 * change picks it up): the DirectDraw heap starts one page up instead of at
 * video-memory offset 0, which the heap manager answers for "no memory"
 * (include/vcr_ddheap.h, 2026-09-28) */
#define VCR_INFO_F_DDHEAPFLOOR  0x1000  /* Diag\\DdHeapFloor = 1: no DirectDraw block at offset 0 */
/* default OFF, positive like the rest: IOCTL_VCR_REG answers kind
 * VCR_REG_CLUT (a Voodoo, Diag\\ClutRead = 1 - read at boot; unproven on
 * silicon). An older miniport never sets it. (2026-09-28) */
#define VCR_INFO_F_CLUT_READ    0x2000  /* Diag\\ClutRead = 1: IOCTL_VCR_REG kind VCR_REG_CLUT */
#define VCR_INFO_F_NO_GDIGAMMA  0x4000  /* Diag\\GdiGamma = 0: refuse GDI's SetDeviceGammaRamp (include/vcr_gamma.h) */
/* default OFF, a positive flag read at every IOCTL_VCR_INFO (2026-12-14): an
 * 8 bpp palette is not written to the colour table while a Glide program owns
 * the chip, and the owner's release loads it again (include/vcr_palguard.h).
 * A GDI switch, not a d3d-plan word - those stay appended fields (M0.1), so
 * the d3d plan's "nothing takes 0x8000" still holds for its own words */
#define VCR_INFO_F_PALGUARD     0x8000  /* Diag\\PalGuard = 1: hold 8 bpp palette writes while Glide owns the chip */

/* VCR_ESC_2D_STATS: the display driver's 2D engine counters, since its PDEV
 * was created (a mode change starts them again). Answered only when the
 * caller's buffer holds the whole struct; `size` says how much was filled. */
#define VCR_2DS_F_ENGINE        0x1     /* the 2D engine is in use */
#define VCR_2DS_F_TEXT          0x2     /* the text path is on (Diag\\Accel2DText) */
#define VCR_2DS_F_PAT           0x4     /* mono pattern fills on (Diag\\Accel2DPattern) */
#define VCR_2DS_F_LINE          0x8     /* axis-aligned lines on (Diag\\Accel2DLine) */
#define VCR_2DS_PUNT_SLOTS      10      /* = VCR_TEXT_R_MAX (vcr_text.h) */
typedef struct vcr_2d_stats {
    vcr_u32 size;
    vcr_u32 flags;              /* VCR_2DS_F_* */
    vcr_u32 bpp;
    vcr_u32 ops;                /* engine operations of every kind */
    vcr_u32 gdi_copies, gdi_fills;
    vcr_u32 text_calls;         /* DrvTextOut calls the engine drew */
    vcr_u32 text_glyphs;        /* glyph blits */
    vcr_u32 text_clipped;       /* of those, cut by a clip rectangle */
    vcr_u32 text_rects;         /* clip rectangles visited */
    vcr_u32 text_blits;         /* engine blits for them (one per string and clip rectangle,
                                 * or per glyph without the mask buffer) */
    vcr_u32 text_fifo_waits;    /* times a text write found the PCI FIFO full and waited for
                                 * the engine to drain it (the 86Box bed: ~100 us each) */
    vcr_u32 text_punts;         /* DrvTextOut calls handed to EngTextOut */
    vcr_u32 text_punt_why[VCR_2DS_PUNT_SLOTS];  /* by VCR_TEXT_R_* */
    /* appended 2026-09-27: a caller built before asks for VCR_2DS_SIZE_V1
     * bytes and is answered with exactly those */
    vcr_u32 pat_fills, pat_punts;   /* DrvBitBlt mono-pattern calls on the engine / to GDI */
    vcr_u32 line_fills, line_punts; /* DrvLineTo + DrvStrokePath on the engine / to GDI */
} vcr_2d_stats;
#define VCR_2DS_SIZE_V1         (13 * 4 + VCR_2DS_PUNT_SLOTS * 4)   /* through text_punt_why[] */

/* IOCTL_VCR_LOG_WRITE */
typedef struct vcr_log_write_req {
    vcr_u32 code, level, src, pid, a, b, c, d;
    char    msg[VCR_LOG_MSG_LEN];
} vcr_log_write_req;

/* IOCTL_VCR_LOG_READ: in {after_seq, max}, out {hdr, count, last_seq, e[]} */
typedef struct vcr_log_read_req {
    vcr_u32 after_seq;
    vcr_u32 max;
} vcr_log_read_req;
typedef struct vcr_log_read_res {
    vcr_log_header hdr;
    vcr_u32 count;
    vcr_u32 last_seq;
    vcr_log_entry e[1];         /* count of them */
} vcr_log_read_res;
#define VCR_LOG_READ_RES_BYTES(n) (sizeof(vcr_log_header) + 8 + (n) * sizeof(vcr_log_entry))

/* IOCTL_VCR_MAP_GLIDE: map the BARs into the CALLING process. Every address is
 * the start of its own view (Glide validates AllocationBase == address). */
typedef struct vcr_glide_map {
    vcr_u32 status;             /* 0 = ok, else an NTSTATUS-ish VP error */
    vcr_u32 base0;              /* memBase0, the whole 32 MB */
    vcr_u32 base1;              /* memBase1, the LFB */
    vcr_u32 base1_len;
    vcr_u32 nchips;
    vcr_u32 slave[VCR_MAX_CHIPS][4];    /* [chip][IO, CMD, 2D, 3D]; chip 0 unused */
} vcr_glide_map;

/* IOCTL_VCR_SLI: in = Glide's SLI_AA_REQUEST payload (vcr_sli_aa_req,
 * vcr_hwcext.h), out = this. result: < 0 refused (nothing written), 0 done,
 * > 0 done with VCR_SLI_W_* warnings (vcr_sli.h). */
typedef struct vcr_sli_res {
    vcr_u32 result;             /* int */
    vcr_u32 sli_chips;          /* chips now in SLI/AA, 0 = off */
    vcr_u32 clock_6k_hz;
    vcr_u32 reserved;
} vcr_sli_res;

/* IOCTL_VCR_DDFLIP (in): scan out from this byte offset of video memory - a
 * DirectDraw flip. The primary itself is at vcr_info.desktop_offset. */
typedef struct vcr_dd_flip {
    vcr_u32 offset;
} vcr_dd_flip;

/* IOCTL_VCR_VBLANK (out). 16 bytes; refresh_mhz is the word that was
 * `reserved` (always 0 from an older miniport), so either half of the driver
 * pair can be older than the other. */
typedef struct vcr_dd_vblank {
    vcr_u32 in_vblank;          /* 1 while in vertical retrace */
    vcr_u32 scanline;           /* vidCurrentLine & 0x7ff - for GetScanLine ONLY, never
                                 * for flip completion (include/vcr_flip.h) */
    vcr_u32 scan_offset;        /* the offset now being scanned out */
    vcr_u32 refresh_mhz;        /* the current mode's ACHIEVED refresh (vcr_modeset.
                                 * refresh_mhz), sent only with Diag\FlipDeadline = 1 on
                                 * the Voodoo: 0 = the flip deadline keeps the nominal rule */
} vcr_dd_vblank;

/* IOCTL_VCR_PCI_OP */
#define VCR_PCI_TARGET_BRIDGE   0x10    /* the V5 6000 HiNT bridge */
typedef struct vcr_pci_op {
    vcr_u32 target;             /* 0..3 = chip, VCR_PCI_TARGET_BRIDGE */
    vcr_u32 write;
    vcr_u32 offset;
    vcr_u32 value;
    vcr_u32 size;               /* 1, 2 or 4 */
} vcr_pci_op;

/* IOCTL_VCR_REG: MMIO peek/poke on memBase0 of a chip (poke gated). */
typedef struct vcr_reg_op {
    vcr_u32 chip;
    vcr_u32 write;
    vcr_u32 offset;             /* byte offset into memBase0, dword aligned */
    vcr_u32 value;
    vcr_u32 vga_index;          /* for VCR_REG_VGA_*: the index register value */
    vcr_u32 kind;               /* VCR_REG_* */
} vcr_reg_op;
#define VCR_REG_MMIO32          0
#define VCR_REG_VGA_CRTC        1
#define VCR_REG_VGA_SEQ         2
#define VCR_REG_VGA_GFX         3
#define VCR_REG_VGA_ATTR        4
#define VCR_REG_VGA_PORT        5   /* offset = port (0x3c0..0x3df), 8 bit */
/* offset = CLUT index 0..511, chip 0, READ ONLY - no Diag\\AllowPoke; value =
 * 0x00RRGGBB, vga_index = the VCR_CLUT_* bits (vcr_clutread.h). Refused
 * unless Diag\\ClutRead = 1 (default 0, read at boot); a miniport that
 * predates it answers INVALID_PARAMETER,
 * and one that has it sets VCR_INFO_F_CLUT_READ. (2026-09-28) */
#define VCR_REG_CLUT            6

/* IOCTL_VCR_SNAPSHOT: every video register of every chip, for golden
 * comparisons against the vendor driver. */
typedef struct vcr_chip_snapshot {
    vcr_u32 ioregs[64];         /* memBase0 + 0x00 .. 0xfc */
    vcr_u8  crtc[0x40];
    vcr_u8  seq[8];
    vcr_u8  gfx[16];
    vcr_u8  attr[0x20];
    vcr_u8  misc;
    vcr_u8  pad[3];
    vcr_u32 cfg[64];            /* PCI config space dwords 0..0xfc */
} vcr_chip_snapshot;
typedef struct vcr_snapshot {
    vcr_u32 nchips;
    vcr_u32 reserved;
    vcr_chip_snapshot chip[VCR_MAX_CHIPS];
} vcr_snapshot;

/* IOCTL_VCR_CTX_DWORD: a per-process DWORD the driver can set to tell Glide
 * its context was lost. out: user address. */
typedef struct vcr_ctx_dword {
    vcr_u32 user_va;
    vcr_u32 status;
} vcr_ctx_dword;

/* IOCTL_VCR_CLOCK / VCR_ESC_CLOCK: the VSA-100 core (and memory) clock, read
 * or set LIVE (include/vcr_clock.h, miniport/vcrmp_clock.c VcrCoreClock,
 * 2026-09-29). GET changes nothing and reports every chip. SET ramps the
 * MASTER (chip 0) in <= 5 MHz steps, each written while every chip is idle
 * and read back; the slaves take the master's word at the next SLI enable
 * (each Glide game start copies it, vcrmp_sli.c init_slave). RESTORE ends on
 * the exact word the VBIOS left (captured before our first write).
 * Diag\CoreClock = 0 refuses SET and RESTORE (GET still answers), and so does
 * a Glide program holding the board: the escape turns the request into a GET
 * and answers EXCLUSIVE. */
#define VCR_CLOCK_OP_GET        0
#define VCR_CLOCK_OP_SET        1
#define VCR_CLOCK_OP_RESTORE    2
typedef struct vcr_clock_req {
    vcr_u32 size;               /* sizeof(vcr_clock_req) */
    vcr_u32 op;                 /* VCR_CLOCK_OP_* */
    vcr_u32 target_khz;         /* SET: 120000..219000 */
    vcr_u32 reserved;
} vcr_clock_req;
#define VCR_CLOCK_R_OK          0
#define VCR_CLOCK_R_RANGE       1   /* the target is outside min..max: nothing written */
#define VCR_CLOCK_R_BUSY        2   /* a chip never went idle: stopped at the last good step */
#define VCR_CLOCK_R_NOT_VOODOO  3   /* not a Voodoo backend (the QEMU bed): nothing to clock */
#define VCR_CLOCK_R_READBACK    4   /* a chip read back another word: stopped there */
#define VCR_CLOCK_R_CHIPS       5   /* the master is not mapped or its VBIOS word was never read */
#define VCR_CLOCK_R_DISABLED    6   /* Diag\CoreClock = 0 */
#define VCR_CLOCK_R_BAD_REQUEST 7   /* an unknown op or a short request */
#define VCR_CLOCK_R_EXCLUSIVE   8   /* a Glide program holds the board (exclusive_pid):
                                     * nothing written - change the clock on the desktop */
typedef struct vcr_clock_res {
    vcr_u32 size;               /* sizeof(vcr_clock_res) */
    vcr_u32 result;             /* VCR_CLOCK_R_* */
    vcr_u32 nchips;             /* chips of the board (the slaves follow the master at SLI enable) */
    vcr_u32 min_khz, max_khz, step_khz;
    vcr_u32 boot_khz;           /* chip 0 as the VBIOS left it */
    vcr_u32 cur_khz;            /* chip 0 now */
    vcr_u32 target_khz;         /* what was asked (SET) or the boot clock (RESTORE) */
    vcr_u32 steps;              /* ramp steps written by this request */
    vcr_u32 idle_retries;       /* times a step found a chip busy and waited again */
    vcr_u32 exclusive_pid;      /* a Glide program holding the board, 0 = none */
    vcr_u32 boot_pll[VCR_MAX_CHIPS];
    vcr_u32 cur_pll[VCR_MAX_CHIPS];
} vcr_clock_res;

/* IOCTL_VCR_FIFO_GUARD / VCR_ESC_FIFO: chip 0's command FIFOs, and the stale
 * command FIFO guard (G01, d3d-plan M1.1; the decision and the VCR_FG_*
 * codes are include/vcr_fifoguard.h). QUERY writes no register and forgets no
 * slot; finding both FIFOs off, it ends the failed-reset count as a GUARD
 * does (vcr_fifo_fails_next - the display DLL's both-off report). GUARD
 * turns cmdFifo0 AND cmdFifo1 off with the engine reset, only on
 * vcr_fifo_guard's VCR_FG_RESET: Diag\D3DSafe bit 0 set (or where =
 * VCR_FG_AT_TOOL, an operator's vcrctl fifo --guard), no live process holding
 * a Glide mapping, SLI/AA off, fewer than VCR_FG_MAX_FAILS failed resets in a
 * row. Every other answer writes nothing. Chip 0 only: the slaves are read,
 * never reset. Next free op: 2. */
#define VCR_FG_OP_QUERY         0
#define VCR_FG_OP_GUARD         1
typedef struct vcr_fifo_guard_req {
    vcr_u32 size;               /* sizeof(vcr_fifo_guard_req) */
    vcr_u32 op;                 /* VCR_FG_OP_* */
    vcr_u32 where;              /* VCR_FG_AT_*: the asking site, for the log */
    vcr_u32 pid;                /* the process the request is made in (the display DLL fills it) */
    vcr_u32 excl_pid;           /* the display DLL's Glide exclusive owner, 0 = none - for the
                                 * log; the decision counts live mappings, never this */
} vcr_fifo_guard_req;
typedef struct vcr_cmdfifo_regs {   /* one CmdFifo block of chip 0, as read */
    vcr_u32 baseaddr;           /* baseAddrL: base >> 12 */
    vcr_u32 basesize;           /* [7:0] pages - 1, bit 8 on, 9 AGP, 10 hole count off */
    vcr_u32 readptr;            /* readPtrL */
    vcr_u32 amin, amax;
    vcr_u32 depth;
    vcr_u32 holes;              /* holeCount */
} vcr_cmdfifo_regs;
/* one slot of the miniport's Glide owner table (x->procs, keyed by pid +
 * EPROCESS + create time), as this request found it - vcrctl fifo's
 * live/dead table. Only slots naming a process are reported, in table order. */
#define VCR_FG_MAX_SLOTS        8       /* = the miniport's VCR_MAX_PROCS (asserted there) */
typedef struct vcr_fifo_slot {
    vcr_u32 pid;
    vcr_u32 views;              /* views mapped into it; a slot with none is never an owner */
    vcr_u32 verdict;            /* VCR_PROC_* (vcr_fifoguard.h): 0 alive, else why it is gone */
    vcr_u32 forgotten;          /* 1 = this GUARD dropped the slot (event 406); a QUERY keeps it */
} vcr_fifo_slot;
typedef struct vcr_fifo_guard_res {
    vcr_u32 size;               /* sizeof(vcr_fifo_guard_res) */
    vcr_u32 result;             /* VCR_FG_* */
    vcr_cmdfifo_regs fifo[2];   /* cmdFifo0, cmdFifo1 - BEFORE anything was written */
    vcr_u32 basesize_after[2];  /* both baseSize words at the end (= before when nothing was written) */
    vcr_u32 status_before;      /* chip 0 status at the start ... */
    vcr_u32 status_after;       /* ... and at the end */
    vcr_u32 owners;             /* live processes holding Glide mappings */
    vcr_u32 owner_pid;          /* the first of them, 0 = none */
    vcr_u32 forgotten;          /* dead owners' slots this request dropped (event 406 each) */
    vcr_u32 sli_chips;          /* chips in the live SLI/AA session, 0 = off */
    vcr_u32 nchips;             /* chips on the board; slaves_read says which slave words are real */
    vcr_u32 slave_basesize[VCR_MAX_CHIPS - 1];  /* chips 1-3: cmdFifo0.baseSize, read only */
    vcr_u32 resets;             /* guard resets since boot */
    vcr_u32 fails;              /* failed guard resets in a row (VCR_FG_MAX_FAILS stops them),
                                 * after this request: the display DLL tells the miniport the
                                 * FIFOs are off again while this is not 0 */
    vcr_u32 refusals;           /* GUARD requests since boot that found a FIFO on and wrote nothing */
    vcr_u32 nslots;             /* slot[0 .. nslots - 1] are filled (appended before any build
                                 * shipped: every field above kept its offset) */
    vcr_fifo_slot slot[VCR_FG_MAX_SLOTS];
    vcr_u32 slaves_read;        /* slave_basesize[0 .. slaves_read - 1] were READ: the slaves
                                 * the miniport mapped (vcr_info.glide_chips - 1). The others
                                 * - Diag\Sli=0, a failed placement - were never read and
                                 * are not "off" either (appended, review round 3) */
} vcr_fifo_guard_res;
VCR_STATIC_ASSERT(fifo_guard_req_size, sizeof(vcr_fifo_guard_req) == 20);
VCR_STATIC_ASSERT(cmdfifo_regs_size, sizeof(vcr_cmdfifo_regs) == 28);
VCR_STATIC_ASSERT(fifo_slot_size, sizeof(vcr_fifo_slot) == 16);
VCR_STATIC_ASSERT(fifo_guard_res_size, sizeof(vcr_fifo_guard_res) == 260);


/* ---- the tiled buffer lab (VCR_ESC_LAB) ----------------------------------------------
 * MEASUREMENT ONLY, and not a product switch: lets an operator A/B one chip's
 * fill rate with the Direct3D HAL rendering into TILED buffers, as Glide does
 * (include/vcr_tiled.h has the layout and the rules), between d3dprobe runs
 * and with no reboot. The bits live in ONE display-DLL global, 0 when the DLL
 * loads: nothing is read from or written to the registry, so a reboot (the
 * DLL reloading) clears them; a mode set does not (the PDEV is re-created,
 * the global is not). VSA-100 only - the escape refuses anything else - and
 * the bits are ARMED only while no Direct3D context is open and no Glide
 * program holds the board (VCR_LABR_BUSY), so a run's buffers keep one layout
 * from its first draw to its last; `set 0` is always taken. Armed, every
 * target the HAL programs asks vcr_tiled_check for each buffer the bits name:
 * an accepted buffer gets its tiled stride word, a refused one stays linear
 * and the reason is logged (514/24, once per context and target). A colour
 * target that is also a texture is never tiled (the TMU and TEXBLT read it
 * linear). The CPU, the 2D engine and the video processor still see LINEAR
 * memory: a Lock, a Blt or a depth fill that touches a tiled buffer is logged
 * as a warning (the first of each kind) and counted - never corrected - and
 * the screen shows a tiled colour buffer scrambled. The one exception is
 * counted apart (whole_fills): a fill of ONE value over every byte of every
 * tiled buffer it touches reads back the same in either layout. Numbers taken
 * this way are LAB rows, never product rows (README "TILED BUFFER LAB"). */
#define VCR_LAB_TILED_Z         0x1u    /* the aux (depth) buffer tiled */
#define VCR_LAB_TILED_RT        0x2u    /* the colour buffer (render target) tiled */
#define VCR_LAB_MASK            (VCR_LAB_TILED_Z | VCR_LAB_TILED_RT)

/* event 514 VCR_EV_DD_ENGINE, 'what' 24 (its a field): every lab line. b's
 * low byte is the line's VCR_LABE_*; the rest of b, and c and d, by line:
 *   1 bits changed     b = 1; c = the bits before, d = after (the text names
 *                      the pid)
 *   2 a target         b = 2 | colour << 8 | aux << 16 | context << 24, colour
 *                      and aux each a VCR_LABT_* byte, the context its handle
 *                      (1-based, as every other context line); c = colour
 *                      offset, d = aux offset (0xffffffff: no Z) - once per
 *                      context and target
 *   3 CPU/2D access    b = 3 | VCR_LABW_* << 8 | harmless << 16; c = the
 *                      access's offset, d = its bytes. harmless 0: a WARNING,
 *                      the first of each kind after the bits changed (the rest
 *                      counted in warn[]); harmless 1: a fill of one value
 *                      over every byte of each tiled buffer it touches (the
 *                      same bytes tiled), at INFO, the first one (the rest
 *                      counted in whole_fills) */
/* (VCR_DDE_LAB 24 is defined with the other 'what' codes, M0.1 above: past
 * G02's reserved 7-15 and G03's 16-23) */
#define VCR_LABE_BITS           1u
#define VCR_LABE_TARGET         2u
#define VCR_LABE_CPU            3u
#define VCR_LABT_LINEAR         0u      /* not asked (its bit is off, or no Z): today's write */
#define VCR_LABT_TILED          1u      /* programmed tiled */
#define VCR_LABT_REFUSED        0x10u   /* | VCR_TILED_WHY_*: asked, refused, left linear */
#define VCR_LABW_LOCK           1u      /* a DirectDraw Lock (the CPU, the HEL) */
#define VCR_LABW_DEPTHFILL      2u      /* a DDBLT_DEPTHFILL that reaches Dd_Blt. This HAL lists no
                                         * DDCAPS_BLTDEPTHFILL, so DirectDraw normally emulates
                                         * one: the HEL Locks the surface and it counts as a Lock */
#define VCR_LABW_BLT            3u      /* any other Blt from or to it (the 2D engine, a windowed
                                         * Present, a colour fill) */
#define VCR_LABW_COUNT          4u

/* VCR_ESC_LAB in: change the bits in `mask` to `value` (mask 0 = read only) */
typedef struct vcr_lab_req {
    vcr_u32 size;               /* sizeof(vcr_lab_req) */
    vcr_u32 mask;               /* bits to change, inside VCR_LAB_MASK */
    vcr_u32 value;              /* their new values, inside mask */
    vcr_u32 reserved;           /* 0 */
} vcr_lab_req;
/* the answer's result */
#define VCR_LABR_OK             0u      /* done: read, or the bits changed as asked */
#define VCR_LABR_BAD_SIZE       1u      /* no request, or its size is not sizeof(vcr_lab_req) */
#define VCR_LABR_BAD_MASK       2u      /* mask names a bit outside VCR_LAB_MASK */
#define VCR_LABR_BAD_VALUE      3u      /* value sets a bit outside mask */
#define VCR_LABR_BAD_RESERVED   4u      /* reserved is not 0 */
#define VCR_LABR_NOT_VSA100     5u      /* not a VSA-100: nothing armed, the bits stay 0 */
#define VCR_LABR_BUSY           6u      /* a change to non-zero bits while a Direct3D context is
                                         * open (contexts) or a Glide program holds the board
                                         * (owner_pid): nothing changed. Off (0) is always taken */
/* VCR_ESC_LAB out. The counters start again whenever the bits change, so one
 * read after a run says what that run did; `changes` does not. */
typedef struct vcr_lab_res {
    vcr_u32 size;               /* sizeof(vcr_lab_res) */
    vcr_u32 result;             /* VCR_LABR_*; on anything but OK no bit changed */
    vcr_u32 bits;               /* the lab bits now */
    vcr_u32 before;             /* the bits when the request arrived */
    vcr_u32 changes;            /* times the bits changed since the DLL loaded */
    vcr_u32 targets;            /* targets decided (once per context and target) */
    vcr_u32 rt_tiled, rt_refused;   /* their colour buffers: tiled / asked and refused */
    vcr_u32 z_tiled, z_refused;     /* their aux (Z) buffers, the same */
    vcr_u32 writes_tiled;       /* target writes that carried a tiled word (every DP2,
                                 * Clear2, SETRENDERTARGET) */
    vcr_u32 last_why;           /* VCR_TILED_WHY_* of the last refusal, 0 = none */
    vcr_u32 last_off, last_pitch, last_rows;    /* the buffer it refused */
    vcr_u32 warn[VCR_LABW_COUNT];   /* [VCR_LABW_*]: CPU/2D accesses to a tiled buffer that
                                     * see the wrong layout - any of them disqualifies the
                                     * run's pictures ([0] unused) */
    vcr_u32 regions;            /* tiled buffers the warnings know of now */
    vcr_u32 whole_fills;        /* fills of one value over every byte of the tiled buffers
                                 * they touch: the same bytes either way, no warning */
    vcr_u32 untracked;          /* decisions the counters or the warnings could not keep
                                 * (a context's record full, the region table full): when
                                 * not 0, the counts above are short */
    vcr_u32 contexts;           /* Direct3D contexts open now (a change waits for 0) */
    vcr_u32 owner_pid;          /* the Glide program holding the board, 0 = none */
} vcr_lab_res;
VCR_STATIC_ASSERT(lab_req_size, sizeof(vcr_lab_req) == 16);
VCR_STATIC_ASSERT(lab_res_size, sizeof(vcr_lab_res) == 96);

#endif /* VCR_IOCTL_H */
