/*
 * vcr_events.h - every event code the flight recorder can carry.
 *
 * ONE table, X-macro form, so the C side and the Python tools cannot drift:
 * tools/vcrlog.py parses the VCR_EVENT(...) lines of THIS file to name codes
 * (tests/python/test_vcr_kmd_tools.py checks it can).
 *
 * Codes are grouped by hundreds: 1xx miniport lifecycle, 2xx hardware
 * discovery, 3xx mode set, 4xx IOCTL, 5xx display DLL, 6xx HWCEXT/Glide,
 * 7xx SLI/multi-chip, 8xx safety, 9xx harness marks. NEVER renumber a code -
 * old dumps must keep decoding - only append.
 *
 *   VCR_EVENT(name, code, "what a b c d mean")
 */
#ifndef VCR_EVENTS_H
#define VCR_EVENTS_H

#define VCR_EVENT_TABLE \
    VCR_EVENT(VCR_EV_TEXT,            0, "free text") \
    /* 1xx miniport lifecycle */ \
    VCR_EVENT(VCR_EV_DRIVER_ENTRY,  100, "a=VideoPortInitialize status") \
    VCR_EVENT(VCR_EV_FIND_ENTER,    101, "a=boot attempt b=max attempts") \
    VCR_EVENT(VCR_EV_FIND_DONE,     102, "a=status b=backend c=chips d=fb bytes per chip") \
    VCR_EVENT(VCR_EV_INIT_ENTER,    103, "") \
    VCR_EVENT(VCR_EV_INIT_DONE,     104, "a=ok") \
    VCR_EVENT(VCR_EV_RESET_HW,      105, "a=columns b=rows") \
    VCR_EVENT(VCR_EV_POWER_GET,     106, "a=child id b=state") \
    VCR_EVENT(VCR_EV_POWER_SET,     107, "a=child id b=state c=result") \
    VCR_EVENT(VCR_EV_TIMER_STABLE,  108, "a=seconds since init (boot marked good)") \
    VCR_EVENT(VCR_EV_CHILD,         109, "a=child index b=result") \
    /* 2xx hardware discovery */ \
    VCR_EVENT(VCR_EV_PCI_ID,        200, "a=vendor b=device c=subsys d=rev") \
    VCR_EVENT(VCR_EV_ACCESS_RANGE,  201, "a=index b=phys lo c=length d=in io space") \
    VCR_EVENT(VCR_EV_MAP,           202, "a=what b=phys lo c=length d=kernel va") \
    VCR_EVENT(VCR_EV_REG_SNAPSHOT,  203, "a=register offset b=value c=chip") \
    VCR_EVENT(VCR_EV_MEMSIZE,       204, "a=dramInit0 b=dramInit1 c=bytes per chip") \
    VCR_EVENT(VCR_EV_CHIP_FOUND,    205, "a=chip b=slot (bus:dev:fn packed) c=bar0 d=bar1") \
    VCR_EVENT(VCR_EV_BRIDGE_FOUND,  206, "a=bus b=slot c=vendor:device") \
    VCR_EVENT(VCR_EV_MODES_BUILT,   207, "a=valid modes b=table size c=max pixclk kHz") \
    VCR_EVENT(VCR_EV_PCI_DECODE,    208, "a=cfgPciDecode/pciInit0 before b=written c=read back d=chip") \
    VCR_EVENT(VCR_EV_DDC,           209, "a=EDID read ok b=vidSerialParallelPort before c=after d=bytes") \
    VCR_EVENT(VCR_EV_CURSOR,        211, "a=on/flags b=pattern address/width c=hwCurLoc/height d=vidProcCfg") \
    VCR_EVENT(VCR_EV_EDID,          210, "a=pnp id (3x5 bits)|product<<16 b=hmin|hmax<<16 kHz c=vmin|vmax<<16 Hz d=max pixclk kHz") \
    /* 3xx mode set */ \
    VCR_EVENT(VCR_EV_MODESET_BEGIN, 300, "a=width b=height c=bpp d=refresh") \
    VCR_EVENT(VCR_EV_MODESET_PLL,   301, "a=target kHz b=achieved kHz c=pllCtrl0 d=2x") \
    VCR_EVENT(VCR_EV_MODESET_REG,   302, "a=register b=value written c=value read back") \
    VCR_EVENT(VCR_EV_MODESET_DONE,  303, "a=vidProcCfg b=vidScreenSize c=stride d=elapsed us") \
    VCR_EVENT(VCR_EV_MODESET_FAIL,  304, "a=mode index b=reason") \
    VCR_EVENT(VCR_EV_PALETTE,       305, "a=first b=count c=retries (d=1: a failed CLUT READ of entry a, c=VCR_CLUT_* bits)") \
    VCR_EVENT(VCR_EV_VGA_RESTORE,   306, "a=result") \
    VCR_EVENT(VCR_EV_IDLE_WAIT,     307, "a=status b=loops c=timed out") \
    VCR_EVENT(VCR_EV_ENGINE_RESET,  308, "a=status before b=status after c=idle d=chip") \
    VCR_EVENT(VCR_EV_FIFO_GUARD,    309, "a=where|result<<8 (VCR_FG_AT_* and VCR_FG_* of vcr_fifoguard.h) b=cmdFifo0 baseSize|cmdFifo1 baseSize<<16 c=cmdFifo0 readPtrL d=first live owner pid (0 none) - the stale command FIFO guard (G01)") \
    /* 4xx IOCTL */ \
    VCR_EVENT(VCR_EV_IOCTL,         400, "a=ioctl b=in len c=out len d=status") \
    VCR_EVENT(VCR_EV_IOCTL_UNKNOWN, 401, "a=ioctl") \
    VCR_EVENT(VCR_EV_USER_MAP,      402, "a=what b=phys lo c=length d=user va") \
    VCR_EVENT(VCR_EV_USER_UNMAP,    403, "a=user va b=status") \
    VCR_EVENT(VCR_EV_PCI_OP,        404, "a=function b=offset c=value d=write") \
    VCR_EVENT(VCR_EV_POKE,          405, "a=offset b=value c=chip d=write") \
    VCR_EVENT(VCR_EV_GLIDE_GONE,    406, "a=pid b=views c=why (VCR_PROC_GONE_*: 1 no such process 2 pid reused 3 exited, a zombie) d=by (0 the guard, 1 a new Glide mapping that found the slot table full) - the mapping slot of a dead Glide owner forgotten, never unmapped - its views died with it (G01)") \
    /* 5xx display DLL */ \
    VCR_EVENT(VCR_EV_DD_ENABLE_PDEV,   500, "a=width b=height c=bpp d=refresh") \
    VCR_EVENT(VCR_EV_DD_COMPLETE_PDEV, 501, "") \
    VCR_EVENT(VCR_EV_DD_ENABLE_SURF,   502, "a=lfb va b=stride c=shadow d=ok") \
    VCR_EVENT(VCR_EV_DD_DISABLE_SURF,  503, "") \
    VCR_EVENT(VCR_EV_DD_DISABLE_PDEV,  504, "") \
    VCR_EVENT(VCR_EV_DD_ASSERT_MODE,   505, "a=enable b=result") \
    VCR_EVENT(VCR_EV_DD_GET_MODES,     506, "a=modes b=bytes") \
    VCR_EVENT(VCR_EV_DD_ESCAPE,        507, "a=escape b=in len c=out len d=result") \
    VCR_EVENT(VCR_EV_DD_FAIL,          508, "a=step b=code") \
    VCR_EVENT(VCR_EV_DD_SET_PALETTE,   509, "a=first b=count (d=1 gamma ramp refused, 2 gamma ramp loaded: a/b = ramp entries 64/128; 3 a palette write under a Glide owner: c=owner; 4 palette reloaded after one: c=writes held)") \
    VCR_EVENT(VCR_EV_DD_FLUSH_STATS,   510, "a=flushes b=pixels (K)") \
    VCR_EVENT(VCR_EV_DD_DDRAW,         511, "a=what (1 info 2 map 3 flip 4 excl 5 togdi 6 enable 12 flip stats: b=flips c=by retrace d=by deadline 13 flip timing: b=longest read us c=longest wait us d=deadline us 14 DestroyDDLocal: b=pid c=flip owner d=1 when the counters were logged) b..d=values") \
    VCR_EVENT(VCR_EV_DD_2D,            512, "a=what (1 init 2 term 3 gdi stats 9 gave up) b..d=values") \
    VCR_EVENT(VCR_EV_DD_D3D,           513, "a=what (1 ctx 2 ctx gone 3 surface handle 5 unparsed and 6 short: b=opcode c=offset d=length; 9 handle table full: b=handle c=slots d=refusals; 41 handle table grew: b=handle c=slots d=live; 42 handle table could not grow: b=handle c=slots d=failures; 43 a context's texture refusals: b=context c=refusals d=logged; 44 a DD local's surface names forgotten: b=names c=left d=peak; 45 G49 census, one per drawing family a context used: b=context c=commands d=triangles; 46 G49 part A in shadow: b=context c=triangles d=vertices; 47 G49 part B in shadow: b=context c=STARTs d=CONTs; 48 G49 shadow refusals: b=context c=part A primitives d=part B triangles; 49 G49 vertices: b=context c=today d=with parts A and B, an upper bound; 50 G53 state sends: b=context c=first in a call d=again mid-call; 51 G49 part A sent (D3DFastSetup bit 2): b=context c=triangles d=vertices; 52 G49 part A armed: b=D3DFastSetup bits armed c=word as read d=S/W guard on; 53 G49 part B sent (D3DFastSetup bit 3): b=context c=triangles d=vertices; 54 G49 part B armed: b=D3DFastSetup bits armed c=word as read d=S/W guard on; 12 target refused: b=rt bpp c=z bits d=napalm; 15 target Z refused: b=why (2 not in video memory 3 pitch 4 size) c=z pitch d=z offset; 16 armed: b=32 bpp D3D c=Glide 3D reset d=flags; 17 target pitch refused: b=pitch c=width d=bpp; 18 armed D3DBigTex: b=to 2048 c=DXT d=A8R8G8B8; 19 compressed texture sized: b=fourcc c=w<<16|h d=bytes; 20 VSA-100 mip chain: b=base c=w<<16|h d=kind<<16|levels) b..d=values") \
    VCR_EVENT(VCR_EV_DD_ENGINE,        514, "a=what (1 armed: b=D3DSafe (bit 0 stale command FIFO guard, bit 1 D3D baseline - VSA-100 only; the text says which are ON) c=D3DFeat d=D3DSafe bits set that this build does not act on, ignored - shared by every D3DSafe and D3DFeat bit; 2 stale command FIFO guard asked, once per where and result per PDEV: b=where|result<<8 c=cmdFifo0 baseSize|cmdFifo1 baseSize<<16 d=first live owner pid; 3 ContextCreate refused, a Glide command FIFO is on: b=result c=cmdFifo0 baseSize|cmdFifo1 baseSize<<16 d=owner pid; 4 batch skipped, once per context: b=where (4 DP2 7 Clear2 8 SETRENDERTARGET) c=result d=context; 5 context gone after skipped batches: b=batches skipped c=context; 6 2D stall recovered by the guard: b=status c=recoveries this PDEV d=guard resets; 7-15 reserved for G02; 16 the D3D baseline's residue read found 3D state the HAL never leaves, once per context, log-only (G03): b=found (1 stencil enable/write mask 2 clip rectangle 1 4 renderMode bit 21/25 8 fbzMode bit 1/2/12) c=context d=stencilMode - the text has all six values read; 17-23 reserved for G03; 24 the tiled buffer lab, measurement only (vcrctl lab): b=line|... (1 bits changed: c=before d=after, the text names the pid; 2 a target, once per context and change: b=2|colour<<8|aux<<16|context<<24, colour and aux 0 linear 1 tiled 0x10|reason refused, c=colour offset d=aux offset or ffffffff; 3 a Lock/depth fill/Blt over a tiled buffer: b=3|kind<<8|harmless<<16 (kind 1 Lock 2 depth fill 3 Blt; harmless 1 = a fill of one value over the whole buffer, INFO) c=offset d=bytes, the first of each kind) - VCR_DDE_* of vcr_ioctl.h) b..d=values - the display DLL engine events, d3d-plan 2.0") \
    VCR_EVENT(VCR_EV_DD_CMDFIFO,       515, "a=what (1 the first arm of a PDEV: b=ring base c=size d=cmdFifo0 baseSize read back; 2 an arm refused, once per reason per PDEV: b=why (VCR_CF_R_*) c=cmdFifo0 baseSize d=cmdFifo1 baseSize; 3 a failure: b=why (VCR_CF_E_*) c=readPtrL d=status (an arm whose read-back was wrong: d=cmdFifo0 baseSize); 4 its fingerprint: b=aMin c=aMax d=depth<<16|holeCount; 5 after a failure, the engine reset: b=1 idle c=failures this PDEV d=the reset IOCTL's answer (0 = idle; else acceleration off) - the direct path from here; 6-8 the counters at the last context gone, DrvAssertMode(FALSE) or teardown: 6 b=arms c=disarms d=drains (+ wraps), 7 b=triangles c=state packets d=KB (+ polls), 8 b=refusals c=fences d=failures (+ stalls); 9 the switch at init: b=Diag\\D3DCmdFifo c=on for this PDEV d=ring size; 10 the disarms by reason, direct/texflush/assert/term/glide/tool/ctxgone/trt (trt: a tiled render target's resolve or unresolve copy, every fullscreen flip of a drawn target): b=direct c=texflush d=trt - VCR_CFE_* of vcr_ioctl.h) b..d=values - the Direct3D command FIFO, G47") \
    /* 6xx HWCEXT (Glide) */ \
    VCR_EVENT(VCR_EV_HWC_REQUEST,   600, "a=which b=pid c=resStatus d=return") \
    VCR_EVENT(VCR_EV_HWC_DEVCONFIG, 601, "a=device b=fbRam c=numChips") \
    VCR_EVENT(VCR_EV_HWC_LINADDR,   602, "a=base0 va b=base1 va c=base1 len") \
    VCR_EVENT(VCR_EV_HWC_SLAVE,     603, "a=chip b=io va c=cmd va d=3d va") \
    VCR_EVENT(VCR_EV_HWC_EXCLUSIVE, 604, "a=set (1 set, 0 release (c=2: a stale owner cleared at re-assert, d=its failed RESTORE_MODE rc or 0); 2 RESTORE_MODE failed, owner kept: b=pid d=rc; 3 Glide 3D state reset: c=result (0 off/not run 1 reset 2 chip not idle 3 command FIFO on 4 gave up) d=status/baseSize/2D on; 4 release refused, not the owner - no mode set: b=pid c=owner) b=pid c=result") \
    VCR_EVENT(VCR_EV_HWC_UNMAP,     605, "a=pid b=views") \
    VCR_EVENT(VCR_EV_HWC_CTXDWORD,  606, "a=user va b=pid") \
    VCR_EVENT(VCR_EV_HWC_SLIAA,     607, "a=chips b=sliEn c=aaEn d=nlines") \
    /* 7xx SLI / multi-chip */ \
    VCR_EVENT(VCR_EV_SLI_STEP,      700, "a=step b=chip c=register/offset d=value") \
    VCR_EVENT(VCR_EV_SLI_DONE,      701, "a=enabled b=chips c=result") \
    VCR_EVENT(VCR_EV_CLOCK_6K,      702, "a=target Hz b=programmed Hz c=24-bit word d=gpio after") \
    VCR_EVENT(VCR_EV_SLI_POKE_REFUSED, 703, "a=chip b=config offset c=value d=reason (phase: a=reason<<24|chip<<16|offset b=value; reason 0 = a kernel before the fix, AllowPoke=0) - a PCI_OP write to an SLI/AA register refused: VCR_POKE_R_* in vcr_sli.h") \
    VCR_EVENT(VCR_EV_CORE_CLOCK,    704, "a=what (0 VBIOS word captured, 1 step written, 2 request done, 3 refused, 4 a busy chip - waiting again) b=chip / step / VCR_CLOCK_R_* c=pllCtrl1 word d=kHz") \
    VCR_EVENT(VCR_EV_SLI_AA_GUARD,  705, "a=what (1 marker set: an AA session went live, 2 marker cleared: it ended, 3 AUTO-DISARM at boot: the last boot ended with AA live) b=chips / the boot that died c=Glide SSTH3_SLI_AA_CONFIGURATION before (-1 unreadable) d=after (or 0xffffffff unchanged)") \
    /* 8xx safety */ \
    VCR_EVENT(VCR_EV_SAFE_DECLINE,  800, "a=reason (1 disabled, 2 boot loop) b=attempts") \
    VCR_EVENT(VCR_EV_SAFE_MARK_OK,  801, "a=attempts cleared") \
    VCR_EVENT(VCR_EV_REG_FLUSH,     802, "a=ntstatus") \
    VCR_EVENT(VCR_EV_TIMEOUT,       803, "a=what b=loops c=status") \
    /* 804 reserved: G02's engine-lost event (VCR_RESERVED_EV_G02, vcr_ioctl.h M0.1) */ \
    /* 9xx harness */ \
    VCR_EVENT(VCR_EV_MARK,          900, "a..d = tool-defined") \

#define VCR_EVENT(name, code, desc) name = code,
enum vcr_event_code { VCR_EVENT_TABLE VCR_EV__END };
#undef VCR_EVENT

#endif /* VCR_EVENTS_H */
