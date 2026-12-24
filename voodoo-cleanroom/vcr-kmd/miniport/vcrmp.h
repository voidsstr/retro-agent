/*
 * vcrmp.h - vcr-kmd video miniport (vcrmp.sys): private declarations.
 *
 * Built with mingw-w64 against its DDK headers. Those headers give us the
 * videoprt interface but none of ntddk.h (which does not coexist with
 * miniport.h), so the handful of ntoskrnl/hal entry points the flight recorder
 * and the multi-chip code need are declared here. Every one of them is checked
 * against the real XP SP3 export tables at build time (tools/check_imports.py).
 */
#ifndef VCRMP_H
#define VCRMP_H

#include <ntdef.h>
#include <guiddef.h>
#include <devioctl.h>
#include <ddk/miniport.h>
#include <ddk/dderror.h>
#include <ddk/video.h>
#include <stdarg.h>

#include "../include/vcr_types.h"
#include "../include/vcr_regs.h"
#include "../include/vcr_modes.h"
#include "../include/vcr_events.h"
#include "../include/vcr_ioctl.h"
#include "../include/vcr_log.h"
#include "../include/vcr_fmt.h"
#include "../include/vcr_edid.h"
#include "../include/vcr_sli.h"     /* vcr_sli_poke_memo */
#include "../include/vcr_clutread.h"

#ifndef ERROR_ACCESS_DENIED
#define ERROR_ACCESS_DENIED 5L
#endif

/* ---- ntoskrnl / hal, declared by hand (see header comment) -------------- */
typedef struct {
    ULONG TitleIndex, Type, DataLength;
    UCHAR Data[1];
} VCR_KEY_VALUE_PARTIAL;
#define VCR_KeyValuePartialInformation 2
#define VCR_NonPagedPool               0
#define VCR_DelayedWorkQueue           1
#define VCR_PCIConfiguration           4
#define VCR_REG_OPTION_NON_VOLATILE    0
#define VCR_KEY_ALL_ACCESS             0xF003F
#define VCR_KEY_READ_WRITE             0x2001F  /* KEY_READ | KEY_WRITE */
#define VCR_PASSIVE_LEVEL              0

typedef VOID (NTAPI *VCR_WORKER)(PVOID);
typedef struct {
    LIST_ENTRY List;
    VCR_WORKER WorkerRoutine;
    PVOID Parameter;
} VCR_WORK_QUEUE_ITEM;

NTSYSAPI NTSTATUS NTAPI ZwCreateKey(PHANDLE, ULONG, POBJECT_ATTRIBUTES, ULONG,
                                    PUNICODE_STRING, ULONG, PULONG);
NTSYSAPI NTSTATUS NTAPI ZwSetValueKey(HANDLE, PUNICODE_STRING, ULONG, ULONG,
                                      PVOID, ULONG);
NTSYSAPI NTSTATUS NTAPI ZwQueryValueKey(HANDLE, PUNICODE_STRING, ULONG, PVOID,
                                        ULONG, PULONG);
NTSYSAPI NTSTATUS NTAPI ZwOpenKey(PHANDLE, ULONG, POBJECT_ATTRIBUTES);
NTSYSAPI NTSTATUS NTAPI ZwFlushKey(HANDLE);
NTSYSAPI NTSTATUS NTAPI ZwClose(HANDLE);
NTSYSAPI VOID NTAPI RtlInitUnicodeString(PUNICODE_STRING, PCWSTR);
PVOID NTAPI ExAllocatePoolWithTag(ULONG PoolType, ULONG Bytes, ULONG Tag);
VOID NTAPI ExQueueWorkItem(VCR_WORK_QUEUE_ITEM *Item, ULONG QueueType);
VOID NTAPI KeQuerySystemTime(PLARGE_INTEGER);
ULONGLONG NTAPI KeQueryInterruptTime(VOID);
HANDLE NTAPI PsGetCurrentProcessId(VOID);
PVOID NTAPI PsGetCurrentProcess(VOID);
LONGLONG NTAPI PsGetProcessCreateTimeQuadPart(PVOID Process);
ULONG __cdecl DbgPrint(const char *, ...);
UCHAR NTAPI KeGetCurrentIrql(VOID);
/* ntoskrnl (XP SP3 exports all four; tools/xp_exports/ntoskrnl.exe.txt): the
 * stale command FIFO guard asks whether the process behind a Glide mapping
 * slot is still alive (vcrmp_map.c vcr_proc_alive). PASSIVE_LEVEL only, and
 * every object PsLookupProcessByProcessId hands back is dereferenced again;
 * a slot's own stored EPROCESS is only ever compared, never dereferenced.
 * KeWaitForSingleObject is wdm.h's, which does not coexist with miniport.h:
 * WaitReason is a KWAIT_REASON and WaitMode a KPROCESSOR_MODE (a CCHAR), each
 * passed in its own stack slot. Only ever called with a ZERO timeout - a test
 * of the process object's signal state, never a wait. */
NTSTATUS NTAPI PsLookupProcessByProcessId(HANDLE ProcessId, PVOID *Process);
NTSTATUS NTAPI PsGetProcessExitStatus(PVOID Process);
LONG_PTR __attribute__((fastcall)) ObfDereferenceObject(PVOID Object);
NTSTATUS NTAPI KeWaitForSingleObject(PVOID Object, ULONG WaitReason, CHAR WaitMode,
                                     BOOLEAN Alertable, PLARGE_INTEGER Timeout);
#define VCR_STATUS_PENDING ((NTSTATUS)0x00000103L)  /* the exit status of a live process */
#define VCR_STATUS_SUCCESS ((NTSTATUS)0x00000000L)  /* a zero-timeout wait: signaled */
#define VCR_WAIT_EXECUTIVE 0                        /* KWAIT_REASON Executive */
#define VCR_KERNEL_MODE    0                        /* KPROCESSOR_MODE KernelMode */
/* hal.dll (XP SP3 exports both; tools/xp_exports/hal.dll.txt): the core clock
 * raises to DISPATCH_LEVEL around its last idle check and its writes, so no
 * thread - a game queueing a frame - runs between the two on a 1-CPU box */
UCHAR __attribute__((fastcall)) KfRaiseIrql(UCHAR NewIrql);
VOID __attribute__((fastcall)) KfLowerIrql(UCHAR NewIrql);
#define VCR_DISPATCH_LEVEL 2
ULONG NTAPI HalGetBusDataByOffset(ULONG BusDataType, ULONG Bus, ULONG Slot,
                                  PVOID Buf, ULONG Offset, ULONG Len);
ULONG NTAPI HalSetBusDataByOffset(ULONG BusDataType, ULONG Bus, ULONG Slot,
                                  PVOID Buf, ULONG Offset, ULONG Len);

/* ---- device extension ------------------------------------------------------- */
#define VCR_MAX_MODES       400
#define VCR_MAX_PROCS       8
#define VCR_MMIO_MAP_LEN    0x400000    /* io + cmd + 2d + 3d register windows */
#define VCR_DD_MAP_LEN      0xa00000    /* the display driver's: + the texture port (0x600000,
                                         * TMU1 at 0x800000) - its texture-cache flush */

typedef struct VCR_CHIP {
    ULONG            slot;          /* PCI_SLOT_NUMBER.u.AsULONG on ext->bus */
    PHYSICAL_ADDRESS mmio_phys;     /* memBase0 */
    PHYSICAL_ADDRESS lfb_phys;      /* memBase1 */
    ULONG            io_phys;       /* ioBase */
    PUCHAR           regs;          /* kernel VA of memBase0[0 .. 4 MB) */
} VCR_CHIP;

typedef struct VCR_PROC {
    ULONG     pid;
    PVOID     eprocess;
    LONGLONG  created;
    ULONG     nva;
    PVOID     va[2 + 4 * (VCR_MAX_CHIPS - 1)];
    vcr_glide_map map;              /* what we told this process */
} VCR_PROC;

typedef struct VCR_BOOTSTATE {      /* what the BIOS left, for HwResetHw */
    ULONG saved;
    ULONG vidproccfg, dacmode, pllctrl0, vgainit0, vgainit1, miscinit0, lfbmemcfg,
          desktopstart, stride, screensize;
    UCHAR misc, crtc[0x1c], seq[5], gfx[9], attr[0x15];
} VCR_BOOTSTATE;

typedef struct VCR_EXT {
    ULONG     backend;              /* VCR_HW_* */
    ULONG     vendor, device, subsys, revision;
    ULONG     bus, slot;
    ULONG     nchips;
    VCR_CHIP  chip[VCR_MAX_CHIPS];
    ULONG     mmio_len, lfb_len;
    PUCHAR    io;                   /* mapped I/O BAR (port base) */
    ULONG     io_len;
    PUCHAR    lfb_kernel;           /* only mapped on demand (MAP_VIDEO_MEMORY) */
    ULONG     fb_per_chip;
    ULONG     desktop_offset;       /* where the desktop starts (current mode) */
    ULONG     desktop_fixed;        /* Diag\\DesktopOffset, 0 = top of memory */
    ULONG     lfbmemcfg_linear;     /* lfbMemoryConfig for a linear desktop */
    vcr_hwcaps caps;

    ULONG     nmodes;
    vcr_mode  modes[VCR_MAX_MODES];
    LONG      cur_mode;             /* -1 = VGA / none */
    vcr_modeset cur_set;
    ULONG     cur_stride;

    /* bochs backend */
    volatile USHORT *dispi;         /* BAR2 + 0x500 */
    PUCHAR    bochs_vga;            /* BAR2 + 0x400 (0x3c0 alias) */
    ULONG     bochs_vram;

    VCR_BOOTSTATE boot;
    VCR_PROC  procs[VCR_MAX_PROCS];
    ULONG     allow_poke;
    ULONG     accel2d;              /* Diag\\Accel2D (default 1) */
    ULONG     d3d;                  /* Diag\\D3D (default 1) */
    ULONG     texport;              /* Diag\\TexPortFlush (default 1) */
    ULONG     d3d32;                /* Diag\\D3D32 (default 0): 32 bpp D3D targets */
    ULONG     reset3d;              /* Diag\\Reset3D (default 0): 3D state reset at Glide release */
    ULONG     d3dbigtex;            /* Diag\\D3DBigTex (default 0): VSA-100 texture path, bits 0-2 */
    ULONG     clut_read;            /* Diag\\ClutRead (default 0): IOCTL_VCR_REG kind VCR_REG_CLUT */
    ULONG     d3dsafe;              /* Diag\\D3DSafe (default 0): the Direct3D plan's stability word
                                     * (vcr_ioctl.h M0.1); bit 0 = the stale command FIFO guard */
    ULONG     d3dfeat;              /* Diag\\D3DFeat (default 0): the feature word; bit 0 = tiled
                                     * render targets (vcr_tiledrt.h) - the display DLL acts on it */
    ULONG     d3dfastsetup;         /* Diag\\D3DFastSetup (default VCR_FS_DEFAULT = 0x11 since
                                     * 2026-12-23, 0 before; an explicit 0 = off): the Direct3D
                                     * vertex transport (vcr_ioctl.h VCR_FS_*) - the display DLL
                                     * acts on it */
    ULONG     d3dcmdfifo;           /* Diag\\D3DCmdFifo (default 0): the Direct3D command FIFO
                                     * (G47, vcr_ioctl.h VCR_D3DCMDFIFO_*) - the display DLL acts on it */
    ULONG     bridge_bus, bridge_slot, bridge_found;
    ULONG     sli_active;           /* = sli_chips != 0 */
    ULONG     glide_chips;          /* chips Glide is told about (1 until slaves are mapped) */
    ULONG     sli_chips;            /* chips in the live SLI/AA session, 0 = none */
    LONG      sli_result;           /* last vcr_sli_set() result */
    ULONG     clock_6k_hz;          /* last external clock programmed */
    ULONG     sli_aa_live;          /* an AA session is live: Diag\\SliAALive = 1 (vcr_aaguard.h) */
    ULONG     sli_persist_all;      /* Diag\\SliPersistAll: every SLI step is a flushed phase */
    ULONG     sli_off_aactrl;       /* Diag\\SliOffAaCtrl: the disable zeroes aaCtrl too (vcr_sli.h) */
    vcr_sli_poke_memo poke_memo;    /* PCI_OP refusals already persisted (vcr_sli_poke_first) */
    vcr_u32   sli_pci0[VCR_SLI_MAX_CHIPS];  /* pciInit0 as the last enable WROTE it (k_log) */
    vcr_u32   sli_pci0_mask;        /* bit c: sli_pci0[c] was written by that enable */

    ULONG     dd_scan;              /* DirectDraw: offset being scanned out */
    ULONG     dd_refresh_mhz;       /* ... the achieved refresh the flip deadline may use:
                                     * set at mode set with Diag\FlipDeadline = 1, else 0 */

    /* the hardware cursor (vcrmp_cursor.c) */
    UCHAR     cur_pat[1024];
    ULONG     cur_valid, cur_on, cur_addr;
    LONG      cur_x, cur_y;
    PUCHAR    cur_map;
    PHYSICAL_ADDRESS cur_map_phys;

    /* the monitor (vcrmp_ddc.c) */
    UCHAR     edid[VCR_EDID_BLOCK];
    ULONG     edid_ok;
    vcr_edid_info mon;
    ULONG     mon_src;              /* VCR_MON_SRC_*: where x->caps' limits came from */

    /* the core clock, live (vcrmp_clock.c VcrCoreClock, include/vcr_clock.h) */
    ULONG     core_boot_pll[VCR_MAX_CHIPS];     /* pllCtrl1 as the VBIOS left it, 0 = not read */
    ULONG     core_changed;                     /* 1 once a SET wrote pllCtrl1: nothing is
                                                 * captured as "boot" after that */

    /* the stale command FIFO guard (G01: vcrmp_hw.c VcrFifoGuard, include/vcr_fifoguard.h).
     * Touched only in StartIO - videoprt's device lock is its lock. */
    ULONG     fg_resets;            /* guard resets since boot (the cure applied, worked or not) */
    ULONG     fg_fails;             /* failed guard resets in a row: VCR_FG_MAX_FAILS = GAVE_UP */
    ULONG     fg_refusals;          /* GUARD answers that found a FIFO on and wrote nothing */
    ULONG     fg_memo[4];           /* the last 309 line logged at its own level (op|result, both
                                     * baseSize words, the owner): a repeat drops to TRACE */

    /* stable-boot timer */
    ULONG     seconds;
    ULONG     boot_marked;
    VCR_WORK_QUEUE_ITEM work;
    ULONG     work_queued;
} VCR_EXT;

/* ---- vcrmp_log.c: flight recorder + registry diagnostics ------------------ */
void    VcrLogCreate(PUNICODE_STRING RegistryPath);
ULONG   VcrLog(ULONG level, ULONG code, ULONG a, ULONG b, ULONG c, ULONG d,
               const char *fmt, ...);
void    VcrLogFromUser(const vcr_log_write_req *r);
ULONG   VcrLogRead(ULONG after_seq, vcr_log_read_res *out, ULONG max);
ULONG   VcrLogNextSeq(void);
ULONG   VcrLogSendMax(void);    /* vcr_info.log_send: Diag\\LogLevel, or TRACE with LogGate = 0 */
/* A boot phase: logged, AND persisted to the registry and flushed, so the
 * last phase reached survives a hang that needs a power cycle. PASSIVE only. */
void    VcrPhase(ULONG code, ULONG a, ULONG b, const char *what);
/* Glide's SSTH3_SLI_AA_CONFIGURATION (Services\3dfxvs\Device0\glide): if it holds an
 * AA value, write `safe` and flush. Returns the old value (-1 unreadable or key
 * absent), *changed = 1 when it wrote. Never creates the key. */
LONG    VcrGlideAaConfigReset(ULONG safe, ULONG *changed);
ULONG   VcrDiagGet(PCWSTR name, ULONG dflt);
void    VcrDiagSet(PCWSTR name, ULONG value, BOOLEAN flush);
void    VcrDiagSetBinary(PCWSTR name, const void *data, ULONG len, BOOLEAN flush);
ULONG   VcrDiagGetString(PCWSTR name, USHORT *buf, ULONG maxchars);
ULONG   VcrMs(void);
extern  ULONG VcrBootAttempts;

#define VLOG(lv, code, a, b, c, d, ...) VcrLog((lv), (code), (ULONG)(a), (ULONG)(b), (ULONG)(c), (ULONG)(d), __VA_ARGS__)

/* ---- vcrmp_hw.c --------------------------------------------------------------- */
ULONG   VcrRd(VCR_EXT *x, ULONG chip, ULONG off);
void    VcrWr(VCR_EXT *x, ULONG chip, ULONG off, ULONG v);
UCHAR   VcrVgaRd(VCR_EXT *x, ULONG port);
void    VcrVgaWr(VCR_EXT *x, ULONG port, UCHAR v);
UCHAR   VcrVgaIdxRd(VCR_EXT *x, ULONG port, UCHAR idx);
void    VcrVgaIdxWr(VCR_EXT *x, ULONG port, UCHAR idx, UCHAR v);
UCHAR   VcrAttrRd(VCR_EXT *x, UCHAR idx);
ULONG   VcrPciRead(VCR_EXT *x, ULONG slot, ULONG off, ULONG size);
void    VcrPciWrite(VCR_EXT *x, ULONG slot, ULONG off, ULONG v, ULONG size);
ULONG   VcrPciSlot(ULONG dev, ULONG fn);

VP_STATUS VcrHwDiscover(VCR_EXT *x);            /* chips, memory size, caps */
void    VcrHwSaveBootState(VCR_EXT *x);
void    VcrHwSnapshotToLog(VCR_EXT *x, const char *why);
VP_STATUS VcrHwSetMode(VCR_EXT *x, ULONG mode_index);
VP_STATUS VcrHwRestoreMode(VCR_EXT *x);
void    VcrHwResetToVga(VCR_EXT *x);
VP_STATUS VcrHwSetClut(VCR_EXT *x, const VIDEO_CLUT *clut, ULONG len);
ULONG   VcrHwClutRead(VCR_EXT *x, ULONG index, ULONG *rgb);   /* VCR_CLUT_* (vcr_clutread.h) */
void    VcrHwSnapshot(VCR_EXT *x, vcr_snapshot *s);
ULONG   VcrHwWaitIdle(VCR_EXT *x, ULONG chip, ULONG loops);
ULONG   VcrHwResetEngine(VCR_EXT *x, ULONG chip, const char *why);
/* the stale command FIFO guard (G01, include/vcr_fifoguard.h): IOCTL_VCR_FIFO_GUARD,
 * and the mode set's own GUARD on an idle chip (voodoo_program, Diag\D3DSafe bit 0
 * only). StartIO / PASSIVE_LEVEL only - never VcrTimer, HwResetHw or the display
 * reset. The result is in rs->result (VCR_FG_*); the status is always NO_ERROR. */
VP_STATUS VcrFifoGuard(VCR_EXT *x, const vcr_fifo_guard_req *rq, ULONG rqlen,
                       vcr_fifo_guard_res *rs);
ULONG   VcrFifoGuardKernel(VCR_EXT *x, ULONG where);  /* a GUARD from the kernel: VCR_FG_* */

void    VcrHwPower(VCR_EXT *x, ULONG state);

/* ---- vcrmp_clock.c: the V5 6000 external clock --------------------------- */
ULONG   VcrClock6k(VCR_EXT *x, ULONG pllctrl0);
void    VcrCoreClockCapture(VCR_EXT *x, const char *when);  /* the VBIOS words, before any write */
VP_STATUS VcrCoreClock(VCR_EXT *x, const vcr_clock_req *rq, ULONG rqlen, vcr_clock_res *rs);

/* ---- vcrmp_multi.c: slaves and SLI/AA (the port is vcrmp_sli.c) ------------ */
void    VcrMultiInit(VCR_EXT *x);                     /* place + map the slaves */
VP_STATUS VcrSliRequest(VCR_EXT *x, const void *req, ULONG len, vcr_sli_res *out);
void      VcrSliAABootGuard(VCR_EXT *x);
void    VcrSliOff(VCR_EXT *x, const char *why);       /* no-op when SLI is off */
ULONG   VcrSliAAAllowed(void);  /* Diag\SliAA (the AA kill switch), read now: 1 = AA allowed */
/* vcrmp_sli.c: the video half of the SLI/AA disable, for the reset path (any
 * IRQL with any-IRQL accessors). Declared here because the miniport is its
 * only caller; its natural home is include/vcr_sli.h. */
struct vcr_sli_io;
int     vcr_sli_reset_video(const struct vcr_sli_io *io, vcr_u32 n);

/* ---- vcrmp_ddc.c: the monitor ----------------------------------------------- */
void    VcrMonitorInit(VCR_EXT *x);                   /* EDID over DDC, mode limits */
VP_STATUS VcrMonitorChild(VCR_EXT *x, PVIDEO_CHILD_ENUM_INFO ci, PVIDEO_CHILD_TYPE type,
                          PUCHAR desc, PULONG uid);

/* ---- vcrmp_dd.c: DirectDraw's needs ------------------------------------------ */
VP_STATUS VcrDdIoctl(VCR_EXT *x, ULONG code, PVOID in, ULONG inlen, PVOID out, ULONG outlen,
                     PULONG info);

/* ---- vcrmp_cursor.c: the hardware cursor ------------------------------------- */
void    VcrCursorApply(VCR_EXT *x);                   /* after every mode set */
VP_STATUS VcrCursorIoctl(VCR_EXT *x, ULONG code, PVOID in, ULONG inlen, PVOID out,
                         ULONG outlen, PULONG info);

/* ---- vcrmp_map.c: user mappings for Glide and GDI --------------------------- */
/* maps the BARs into the calling process. A full slot table gives the slot of
 * a provably dead process to the caller (event 406, d=1) and never one of a
 * live process: with every slot alive the map is refused, m->status 1 and
 * ERROR_NOT_ENOUGH_MEMORY. */
VP_STATUS VcrMapGlide(VCR_EXT *x, vcr_glide_map *m);
VP_STATUS VcrUnmapGlide(VCR_EXT *x, ULONG pid);
/* the processes the stale command FIFO guard must not reset under: answers how
 * many slots hold views of a process that is provably alive (vcr_proc_verdict),
 * and fills rs->owner_pid (the first of them, 0 = none), rs->slot[] / nslots
 * (every slot naming a process, with its verdict) and rs->forgotten. forget != 0
 * (a GUARD) zeroes each DEAD process's slot, with views or without - never
 * unmapped, its views died with it - with one event 406 per slot. PASSIVE_LEVEL
 * for the liveness lookup: above it every slot counts as alive and nothing is
 * forgotten. StartIO only. */
ULONG   VcrGlideLiveOwners(VCR_EXT *x, ULONG forget, vcr_fifo_guard_res *rs);

#endif /* VCRMP_H */
