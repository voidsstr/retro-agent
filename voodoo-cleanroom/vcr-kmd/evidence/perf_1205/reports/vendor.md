# How 3dfx's own W2K driver ran Direct3D on all four VSA-100s

This is a read-only study of the vintage H5/Napalm W2K display driver, its D3D HAL and its miniport. It was done for the all-chip Direct3D work on the Voodoo 5 6000 at `.124` (2026-12-05). Nothing was built or deployed, and no fleet machine was contacted.

**Source prefixes used below**

- `VH5/` = `/home/voidsstr/development/retro-3dfx/3dfx Driver Code/H5/W2K/Src/Video/Displays/H5/`
- `VMP/` = `/home/voidsstr/development/retro-3dfx/3dfx Driver Code/H5/W2K/Src/Video/Miniport/H5/`
- `VBLD/` = `/home/voidsstr/development/retro-3dfx/3dfx Driver Code/H5/W2K/BUILD/`

**Line numbers and provenance**

- Line numbers are at retro-3dfx HEAD, counted with CRs stripped (`tr -d '\r' | nl -ba`), so they match an editor's.
- The 3dfx import is commit `67a6aff`.
- Lines that carry `retro3dfx`, `retroLogForce`, `V5DLog`, `V56K*` or `RETRO_WEDGE_BREAK_SPINS` are later retro3dfx edits. They are marked **[r3dfx]** where cited. Everything else is 3dfx's code.

**Relation to the existing designs.** The ground overlaps `voodoo-cleanroom/vcr-kmd/evidence/d3dplan_1112/designs/G51.md` (Direct3D on all four chips) and its G47/G50/G54 dependencies. This read confirms G51 §1.2 and adds the facts in §7 "New vs G51". The most important of them:
- The miniport never writes a slave's CMDFIFO registers, which is the strongest evidence that memBase0 register writes are snooped.
- `MAXPENDINGBUFFERS_TOAVOIDHANG` is 6, not 7.
- The C auto-stripper is compiled out.
- In multi-chip mode GDI punts to software wholesale.
- `DdGetFlipStatus` always answers DD_OK in 3D mode.
- The 2PPC exit rule needs 12 NOPs.

---

## 0. What this means for all-chip D3D (10 lines)

1. **SLI is per application, not per display mode.** The vendor turns it on only when a full-screen exclusive flipping chain with at least 2 buffers is created, and turns it off when that chain is destroyed. The desktop and windowed D3D stay single-chip.
   - Decision at create: `VH5/DDSURF.C:413-462`.
   - Call chain: `VH5/DDSURF.C:1134` → `VH5/DDFXNT.C:2405-2406` → `VMP/SLIAA.C:3481-3592`.
   - Exit: `VH5/DDSURF.C:1291`.
2. **Broadcast costs nothing.** The slaves snoop the master's memBase0 (registers) and memBase1 (LFB) (`VMP/SLIAA.C:2141-2169`), so one write to chip 0 reaches all four. The vendor never writes slave 3D or FIFO registers directly. It even starts the slaves' CMDFIFOs through the master's window: "reenable cmdfifo on master, slaves are snooping membase0" (`VH5/DDFXNT.C:3161-3166`).
3. **Chips differ in only three registers.**
   - `sliCtrl` compare mask, written per chip via `chipMask` = BIT(i) and then restored: `VH5/D6DP2.C:6027-6081`.
   - AA jitter and dither (AA only): `VH5/D6DP2.C:5471-5800`.
   - Per-chip LOD bias, for multitexture + trilinear only: `VH5/D6MT.C:4300-4330`, `VH5/D6DP2.C:6479-6498`.
4. **Scanned-out targets are tiled, and each chip packs only its own band rows.**
   - Each chip holds 1/N of colour and Z (`VH5/DDFXNT95.H:349-358`).
   - The buffers sit at the top of each chip's VRAM (`VH5/DDINIT.C:918-941`).
   - Bands are 32 lines from 768 up, else 16 (`VH5/DDFXNT.C:3015-3025`).
   - A linear render target is drawn whole by every chip, with `sliCtrl = 0` (`VH5/D6DP2.C:6073-6081`).
5. **Textures are linear and replicated.** Every chip holds a full copy, written once through the snooped LFB or FIFO, so effective texture memory is one chip's 32 MB.
   - Placement: `VH5/DDMEMMGR.C:81-108`.
   - FIFO texture download (PKT5 TEXPORT): `VH5/D3TXTR.C:3159`.
   - "Each Device has the same image": `VH5/DDSLI2D.C:796-801`.
6. **Transport is a 512 KB CMDFIFO at frame-buffer offset 0.** It is written through the LFB mapping with hole counting, and the CPU side is treated as write-combined.
   - FIFO setup: `VH5/ENABLE.C:1212-1302`.
   - Room is the minimum over every chip's own `readPtrL` (`VH5/CFIFO.C:266-399`).
   - The hardware is never allowed to auto-wrap; the driver jumps back to the start instead (`VH5/DRIVER.H:549-553`, `VH5/CFIFO.C:403-434`).
   - Triangles come from 3DNow!/KNI asm that emits START/CONT packets with packed colour (`VH5/D6DP2.C:2142-2241`).
7. **The 3D front buffer is shown through the overlay, and flips are two FIFO writes.**
   - Overlay: `VH5/DDFXNT.C:2522-2727`.
   - Flip: `leftOverlayBuf` + `swapbufferCMD(vsync)` (`VH5/DDFLIP.C:441-447`).
   - Throttle: the master's swaps-pending count must stay ≤ `WaitOnVsync + 1` = 2 with vsync (`VH5/DDFLIP.C:330-389`), and never above 6, "anything above this causes a hang" (`VH5/D3GLOBAL.H:748-749`).
   - The chips swap together over the external sli_syncin/syncout lines (`VMP/SLIAA.C:2129-2138`).
8. **A full-screen clear of a tiled target runs with SLI switched off.** The driver clears only `dwMaxHeight` packed rows, so all chips fill their own memory in parallel and the fastfill-under-SLI slowdown is avoided.
   - Full-screen trick: `VH5/D7DP2.C:883-940`.
   - `dwMaxHeight`: `VH5/DDFXNT.C:3029-3034`.
   - Partial clears run under SLI: `VH5/D7DP2.C:941-951`.
9. **2PPC is on by default** for flat-shaded or single-texture, non-trilinear state.
   - Default: `VH5/D3INIT.C:1046-1059`.
   - Conditions: `VH5/D6MT.C:4405-4456`, `VH5/D6MT.C:5671-5686`.
   - The 2PPC band log2 is 2 (`VH5/D3INIT.C:1062-1065`, `VH5/D6DP2.C:6352-6354`).
   - Leaving 2PPC needs 12 NOPs sent to TMU0/1 (`VH5/D6DP2.C:6404-6431`).
10. **Idle is the OR of all chips, and CPU locks need no shadow copy.**
   - Idle = every chip's `status` BUSY, ORed (`VH5/DDSURF.C:2495-2539`).
   - Locks wait for that idle in 3D mode (`VH5/DDSURF.C:1744-1762`), then go straight through the LFB tile aperture with SLI read-enable left on (`VH5/DDSURF.C:1828-1847`, `VMP/SLIAA.C:2206-2229`, `VH5/FXIOCTL.H:301`).

**For our HAL**, which today drives one chip with linear colour/Z, 1 px/clk and direct register writes, the vendor recipe has three independent multipliers, all needed:

- **Tiled targets.** Our measured single-chip texture+Z fill is 0.236 px/clk linear against 0.851 tiled (the HAL vs Glide numbers in the task brief).
- **Four chips through `sliCtrl` banding**, with buffers private to the flip chain.
- **2PPC** for single-texture 16-bpp work.

The transport needs fixing too: a snooped, write-combined CMDFIFO with all-chip room checks, so that UT2003-class scenes stop being transport-bound.

---

## 1. When and how the board goes into SLI for D3D, and how it coexists with GDI

### 1.1 Not at mode set: at the creation of a full-screen 3D flipping chain

**Mode set**
- At mode set the driver only learns the chip count (`GetSLIAAInfo`, `VH5/DDFXNT.C:784-788`, function at `:2870-2895`).
- It sets 2PPC eligibility: `_FF(ModeUses2PixPerClkRender) = SST_CM_ENABLE_TWO_PIXELS_PER_CLOCK` on any Napalm (`VH5/DDFXNT.C:790-791`).
- The desktop is laid out single-chip, tiled when the depth allows (`VH5/ENABLE.C:2583-2616`). The full layout is in §2.1.

**Choosing the configuration (`DdCreateSurface`)**
- Chosen from the surface request at `VH5/DDSURF.C:413-462`, calling `Compute_SLIAA_Config` at `:452`.
- Chip-count default (`VH5/DDFXNT.C:3599-3613`): registry `SLI_AA_CONFIG_NAME` = **5** for 4 chips (`:3604-3606`, "default is 4-way SLI, AA disabled"), 2 for 2 chips, 0 for 1.
- Analog vs digital SLI with `SLI_ABOVE_1280` on: registry `SLI_COMPATIBILITY_SETTINGS`, default 0 (`VH5/DDFXNT.C:3587-3593`, `:3615-3619`).
- Config 5 maps to 4 ways, analog (`VH5/DDFXNT.C:3868-3873`).
- Configs invalid for 4 chips fall back to `SINGLE_CHIP_NOSLI_AA_DISABLED` (`VH5/DDFXNT.C:3630-3639`).

**When SLI is refused**
- Half (scan-doubled) modes (`VH5/DDFXNT.C:3680-3686`).
- Fewer than 2 buffers, i.e. no flipping chain (`VH5/DDFXNT.C:3814-3819`).
- So windowed D3D never gets SLI.

**Entering SLI (`DDSURF.C:1110-1135` → `Enter_3DApplication`, `VH5/DDFXNT.C:2382-2454`)**

| Lines | Step |
|---|---|
| `:2392-2397` | Video processor off |
| `:2405-2406` | `Promote_DeviceToSLIAA` (`:2952-3191`) |
| `:2409-2415` | `Promote_PrimaryToOverlay`: "Desktop flipping can't be pipelined" |
| `:2421-2431` | `Clear_SLIAA_Buffers` |
| `:2444` | `LoadGamma` |
| `:2446-2449` | `_D3(lastContext) = 0`, "force D3D to setup registers for both chips" |

**Inside `Promote_DeviceToSLIAA`**

| Lines | Step |
|---|---|
| `:2965-2967` | Wait for the graphics processor, then `CmdFifo0Disable` |
| `:2974` | `_FF(ddMultiChipConfig) = TRUE` |
| `:3015-3025` | Band height: 32 if `cyScreen >= 768` else 16; registry `SLI_BAND_HEIGHT` (2..128), capped at 32 unless overridden |
| `:3027` | Swap algorithm (registry, default 1) |
| `:3028-3034` | `dwlog2BandHeight`, `dwlog2NumChips` and `dwMaxHeight` (= packed rows per chip, rounded up to whole band groups) |
| `:3037-3039` | MemInfo: tile mark = tile compare mark = tiled heap start |
| `:3070-3077` | `IOCTL_3DFX_SLI_AA_ENABLE` |
| `:3109-3141` | Extra-heap `lfbMemoryConfig` |
| `:3143-3166` | FIFO pointers reset to the start; `CmdFifo0Init` on the master only |
| `:3168-3169` | "reload dac so slaves will snoop it" |
| `:3171-3176` | Primary `hwPtr = SLI_LfbPtrToHwPtr(...) \| SSTG_IS_TILED` |

**Leaving SLI**
- `Exit_3DApplication` (`VH5/DDFXNT.C:2464-2506`) runs at chain destroy (`VH5/DDSURF.C:1291`).
- `Demote_DeviceFromSLIAA` (`:3199-3337`) restores tile control *while still in SLI* (`:3226-3259`) and clears `ddMultiChipConfig` (`:3326`).

**The miniport (`EnableSLIAA`, `VMP/SLIAA.C:3481-3592`)**
- [r3dfx] Refuses a request whose chip count ≠ detected units (`:3502-3518`, "wedged the machine hard").
- [r3dfx] Programs the 4-chip external clock (`:3520-3526`).
- For each slave (`:3536-3563`) it:
  1. sets the master's mode with `H3SetMode`;
  2. copies `lfbMemoryConfig`, `vidDesktopStartAddr`, `vidProcCfg`, `vidOverlayDudxOffsetSrcWidth` and `vidDesktopOverlayStride` from the master.
- It then calls `H3_SETUP_SLI_AA` (`:3591`).
- It writes **no** CMDFIFO, 2D or 3D register on any slave. The `pSlaveCmdAgp`/`2D`/`3D` pointers exist only under `#if DBG` (`:3488-3491`, `:3549-3553`).

### 1.2 What `H3_SETUP_SLI_AA` programs (`VMP/SLIAA.C:2002-3439`)

| Lines | What | Why it matters |
|---|---|---|
| `:2046-2083` | Sanity checks, log2(nlines), log2(chips) | Rejects 3 or more than 4 chips |
| `:2087-2088` | `MEMBASE0`/`MEMBASE1` = the master's physical BARs | The snoop addresses |
| `:2097-2120` | `pciInit0`: "Each chip MUST use 2ws reads and 1ws writes. Snooping does not work with 0ws writes or 1ws reads"; retry interval ~12 | Snooping prerequisite |
| `:2122-2127` | TMUGBEINIT `aaClkOutDel` 2 + `AA_CLK_INVERT` | |
| `:2129-2138` | Swap: `CFG_SWAP_ALGORITHM` with the algorithm bit; `CFG_SWAP_MASTER` on chip 0; "use external sli_syncin/sli_syncout signals" | All chips swap together |
| `:2141-2146` | Master gets `CFG_SNOOP_EN` only | |
| `:2147-2169` | Slaves: `cfgPciDecode` snoop memBase1 = `(MEMBASE1>>22)&0x3ff`; `cfgInitEnable \|= SNOOP_EN \| SNOOP_MEMBASE0_EN \| SNOOP_MEMBASE1_EN \| SNOOP_SLAVE \| SNOOP_FBIINIT_WR_EN \| (MEMBASE0>>22)<<SNOOP_MEMBASE0_SHIFT \| (chips>2 ? CFG_SWAP_QUICK : 0)` | Broadcast of registers and LFB |
| `:2206-2237` | Plain SLI: `cfgSliLfbCtrl` = renderMask `(chips-1)<<log2(nlines)`, compareMask `i<<log2(nlines)`, scanMask `nlines-1`, log2 chips, `CPU_WR_EN \| DPTCH_WR_EN \| SLI_RD_EN` (RD_EN omitted only under `RD_ABORT_ERROR`); `sliCtrl` same masks `\| SLICTL_3D_EN` | LFB writes and reads routed to the band owner |
| `:2293-2302` | Masks must be ≤ 255 | |
| `:2304-2341` | SLI-only aperture: nothing to do (the `lfbMemoryConfig` writes are commented out at `:2309-2324`) | |
| `:2384-2391` | "hardware will not properly support averaging the subsamples coming from 4 separate chips, we just punt" | No 4-chip AA averaging |
| `:2459-2516` | Slave `vga_vsync_offset` (pixels 7, chars 4 analog / 5 digital, "Run slave 8 clocks ahead"): a vga_crtc_fast bug workaround | Display sync |
| `:2677-2724` | 2/4-way **analog** SLI video: chip 0 `ENHANCED_VIDEO_EN`, OTHERMUX PIPE/PIPE, CTRL1 fetch/CRT render mask `(chips-1)<<log2`, compare 0; slaves add `ENHANCED_VIDEO_SLV` with compare `i<<log2` | Scan-out of the bands |
| `:3127-3175` | 4-way **digital** SLI (OTHERMUX AAFIFO, `CFG_SLI_AAFIFO_COMPARE_INV`) | |
| `:3421-3433` | Slaves: `CFG_VIDPLL_SEL` (video PLL on the master's sync_clk_out); `MISCINIT1 \|= SST_POWERDOWN_DAC` | |
| `:3434-3435` | "TO DO: Adjust pci fifo thresholds?" | Never tuned by 3dfx |

**`H3_DISABLE_SLI_AA` (`VMP/SLIAA.C:1858-1980`)**
- Undoes the snoop, LFB and `sliCtrl` setup (`:1888-1908`).
- Tristates the slave syncs (`:1924-1932`).
- On PCI-66 the AGP board keeps `SST_PCI_DISABLE_IO|DISABLE_MEM` "in order to pass Win2000 GDI tests" (`:1956-1968`).
- Turns slave DPMS on and the slave video processors off (`:1971-1976`).

### 1.3 Coexistence with GDI and DirectDraw 2D while SLI is on

**GDI drawing punts to software through the LFB** whenever `ddMultiChipConfig` is set:
- `DrvBitBlt` (`VH5/BITBLT.C:1000-1014`) and gradient fill (`:2949-2952`).
- `DrvTextOut` (`VH5/TEXTOUT.C:1847-1860`).
- Paths (`VH5/FILLPATH.C:203`), lines (`VH5/LINETO.C:225`, `VH5/LINES.C:1414`) and stretch (`VH5/STRETCH.C:1576`).
- `START_DIRECT_ACCESS_H3` waits for the graphics engine first (`VH5/H3G.H:22-24`).

The LFB routes each scanline's access to the chip that owns it, so software drawing is correct with no special code.

**DirectDraw blits go to the SLI 2D layer** (`SLI_AA_2D` is defined on NT, `VH5/DDFXNT95.H:150`). Routing is in `VH5/DDBLT32.C`:

| Case | Lines | Destination |
|---|---|---|
| Colour fill | `:452-466` | `DdSliColorFill` |
| No-source ROPs | `:475-481` | `DdSliBltNoSP` |
| Video→video | `:837-848` | `DdSli2DScn2Scn` |
| System→video | `:855-862` | `DdSli2DSystem2Scn` |

The 2D engine "does not understand SLI". The vendor relies instead on the packed per-chip layout:

- **Full-screen fill or blit of a tiled (distributed) surface.**
  - One 2D packet is issued with its height cut to `YMAX()` = `dwMaxHeight` packed rows (`VH5/DDSLI2D.C:42-43`).
  - Every chip executes it on its own memory, in parallel.
  - Sites: `VH5/DDSLI2D.C:548-617` (fill), `:724-753` (no-source), `:849-897` (same-size screen→screen). The last waits for idle when `DDBLT_WAIT` is set: "If we Don't wait here Half-Life Looks bad" (`:876-878`).
- **Partial rectangles on a distributed surface** go to software through the LFB with scan-line buffers.
  - Sites: `VH5/DDSLI2D.C:619-626`, `:771-774`, `:919`, `:929-932`, `:1052`.
  - Implementation: `VH5/DDSLIBLT.C:23-34`, `:53-54`.
- **Linear (replicated) source → distributed destination, SRCCOPY, 16 or 32 bpp.**
  - Drawn by the **3D engine**: a point-sampled textured quad (PKT3 fan with `SST_SETUP_FAN`) with SLI on, so each chip draws its own bands from its copy of the source (`VH5/DDSLI2D.C:950-973`, `VH5/DDSLIBLT.C:1855-2140`, quad at `:2096-2119`).
  - The source is first promoted to a power-of-two width (`VH5/DDSLI2D.C:960-967`).
  - Afterwards the D3D state is marked dirty (`VH5/DDSLIBLT.C:2124-2130`).

---

## 2. SLI surface layout

### 2.1 Per-chip memory map

- `TotalVRAM` is **per chip** (`TotalVRAM = cjBank`, `VH5/ENABLE.C:2147`). The layout comment, bottom to top, is at `VH5/ENABLE.C:2128-2144`.
- **CMDFIFO** at offset 0 on W2K (`VH5/ENABLE.C:1073-1077`, `:1217-1223`). The desktop follows it (`ulScreenOffset = fifoSize + offset`, `:1281-1287`).
- **Tiled heaps** at the top of memory: in the base layout they hold the back buffer (heap 0), Z (heap 1) and the third buffer (heap 2) (`VH5/DDINIT.C:1238-1291`). They never hold textures or overlays.
  - Tiling is used only at 16 bpp, or Napalm at 32 bpp (`VH5/ENABLE.C:2196`).
  - `tileInX`/`tileInY` are made even, and `tileInY` a multiple of the chip count when there are more than 2 chips (`:2227-2240`).
  - Tile mark and `lfbMemoryConfig`: `:2343-2353`.
  - 2048x1536x16 and 1920x1080x32 are forced linear (`:2355-2362`).
  - The SLI LFB space must fit in 2×`cjBank` (`:2432-2450`), matching the 2×bank `ViewSize` mapping (`VH5/DDFXNT.C:340`).
- **SLI placement** (`ComputeOptimalSliConfig`, `VH5/DDINIT.C:918-1108`). Each buffer is `gdiDesktopSize / dwNumUnits` (`:929`):
  - back buffer at `TotalVRAM - size` (`:931`);
  - Z below it at `BB - size - ddTileStride*TILE_SIZE + TILE_SIZE`: an odd tile offset (`:934-935`), probably for bank separation (inferred, not stated);
  - third buffer below Z (`:938`);
  - front buffer below that (`:941`);
  - `sliTileCtrl`/`sliTileCompare` at `:1065-1066`.
- **Extra SLI linear heap.** The space the packed buffers free up becomes a linear heap (`VH5/DDINIT.C:1327-1389`). `SLI_LfbPtrToHwPtr` passes addresses below `sliTileCompare` through unchanged (`VH5/DDFXNT95.H:331-343`).

### 2.2 Tiled, packed, banded

**Address math** (`SLI_LfbPtrToHwPtr`, `VH5/DDFXNT95.H:322-360`):

```
hwPtr = ((tileInY * ddTileStride) * SST_TILE_SIZE) / dwNumUnits
      + tileInX * SST_TILE_SIZE + ddTileMark
```

(`VH5/DDFXNT95.H:349-358`.) The inverse is at `:406-409`. Each chip therefore stores only 1/N of each colour and Z buffer, packed: its own band rows, back to back.

**Example** (assuming each buffer is exactly 1/4 of a full one): at 1024x768x16 a full buffer is 1.5 MB, so each chip stores about 384 KB per buffer. Front, back, third and Z together cost about 1.5 MB per chip, leaving most of the 32 MB for the replicated textures.

**Render targets**
- `bufferStateSetup` (`VH5/D6DP2.C:5010-5300`) writes `colBufferAddr`/`Stride` (`:5039-5060`) and `auxBufferAddr`/`Stride` (`:5217-5266`):
  - tiled: `addr & 0x7FFFFFFF` (bit 31 = `SSTG_IS_TILED` stripped), stride `(ddTileStride & SST_BUFFER_TILE_STRIDE) | SST_BUFFER_MEMORY_TILED` (bit 15, `VH5/H3DEFS.H:1015-1017`);
  - linear: the surface pitch.
- Z must have the colour buffer's depth (`VH5/DDSURF.C:559-628`).
- SLI offscreen surfaces are rounded up to power-of-two sizes (`VH5/DDSURF.C:721-738`).

**Who gets which memory (`memMgr_allocSurface`, `VH5/DDMEMMGR.C:47-509`)**

| Surface | Lines | Placement |
|---|---|---|
| Textures | `:81-108` | Linear, the SLI extra linear heap first |
| Back buffer | `:109-124` | `sliBackBuffer` |
| Z | `:139-184` | `sliZBuffer` |
| Third buffer | `:214-239` | `sliThirdBuffer` |
| Any tiled allocation | `:474-496` | Returned as `SLI_LfbPtrToHwPtr \| TILED` |

**The banding registers**
- `sliCtrl` per chip, written when the target is tiled: `rMask = (chips-1) << log2band`, `cMask = i << log2band`, `sMask = nlines-1`, `log2NChips`, `SLI_ENABLE` (`VH5/D6DP2.C:6045-6071`).
- The same masks in `cfgSliLfbCtrl` route the LFB (`VMP/SLIAA.C:2206-2237`).

### 2.3 How a CPU Lock of a tiled or SLI surface is served: by the aperture, with no shadow copy

**Before the lock.** In 3D mode (accelerator used, overlay mode, or a 3D-device surface) a lock flushes the pipeline first (`VH5/DDSURF.C:1744-1762`). The comment there: it "flush[es] previous swap buffer commands, which ends up causing a wait on vertical retrace". The idle test ORs every chip (§3.6).

**The lock itself**
- On W2K `DdLock` returns `DDHAL_DRIVER_NOTHANDLED`, "let MS figure out the surface address" (`VH5/DDSURF.C:1828-1847`). DirectDraw hands the application the surface's LFB address (`fpVidMem`).
- The hardware LFB tile translation, `lfbMemoryConfig` copied to every slave (`VMP/SLIAA.C:3555`), plus `cfgSliLfbCtrl` CPU write-enable and SLI read-enable, de-tile the access and send it to the owning chip.
- `MODIFY_SLI_READ` is a no-op (`VH5/DDGLOBAL.H:326-353`), because `RD_ABORT_ERROR` is commented out (`VH5/FXIOCTL.H:301`). Read-enable therefore stays on for the whole SLI session (`VMP/SLIAA.C:2221-2229`).
- After the lock: `DdUnlock` does a `P6FENCE` "Flush write combine buffers" (`VH5/DDSURF.C:1907`).

### 2.4 Where textures go

- **Allocation.** Textures are linear (`VH5/DDMEMMGR.C:81-108`). The SLI extra linear heap is preferred, and they are never tiled (`VH5/DDINIT.C:1238-1291` excludes them from tiled heaps).
- **Download.** Through the CMDFIFO as PKT5 `TEXPORT` packets (`VH5/D3TXTR.C:3159`, `:3404`, `:3428`, `:3435`, `:3549-3550`, `:3600-3601`, `:3688-3689`). The FIFO is snooped, so every chip gets the texture: **replicated**.
- **Linear 2D surfaces** follow the same rule. "Non-Distributed ... Each Device has the same image" (`VH5/DDSLI2D.C:796-801`).
- **Render to texture.** A non-tiled target is drawn with `sliCtrl = 0` on all chips (`VH5/D6DP2.C:6073-6081`), so every chip's copy stays whole.
- **2PPC** reads the same texture through both TMUs: `baseAddr1 = baseAddr0` (`VH5/D3TXTR.C:2191`, `VH5/D6MT.C:5657-5658`).

---

## 3. The CMDFIFO

### 3.1 Location, size and enable

**Location and size (`VH5/ENABLE.C:1212-1302`)**
- Placed in frame-buffer memory: `fifoStart = pjScreenBase + CMDFIFO_START_OFFSET`, with offset 0 on W2K (`:1073-1077`, `:1217-1223`).
- So the FIFO *data* is written through the LFB (memBase1), which the slaves snoop.
- Size:
  - 512 KB by default in 16 bpp, or Napalm 32 bpp (`:1253-1254`);
  - registry `CmdfifoSize`, clamped to 64 KB..1 MB in 4 KB steps (`:1231-1250`);
  - otherwise `HW_CMDFIFO_TOTAL_SIZE` = 64 KB (`VH5/DRIVER.H:545`).

**No hardware auto-wrap**
- The driver reserves `H3_FIFO_END_ADJUST` = 3 dwords, one NOP and one 2-word jump (`VH5/DRIVER.H:549-553`, `VH5/ENABLE.C:1265-1275`, `:1301`).
- It precomputes `fifoJmpHdr = SSTCP_PKT0_JMP_LOCAL | (start << (SSTCP_PKT0_ADDR_SHIFT-2))` (`VH5/ENABLE.C:1277-1279`).

**AGP FIFO.** Not compiled: `AFIFO=0` (`VH5/SOURCES:153-158`), so `AGP_CMDFIFO` is undefined. The AGP promote/demote paths (`VH5/DDFLIP.C:1157`, `:1271`; `VH5/ENABLE.C:1153-1209`) are dead code.

**`CmdFifo0Init` (`VH5/CFIFO.C:86-168`)**
1. `baseSize = 0` (`:102`).
2. `baseAddrL = start>>12`, `readPtrL = start`, `aMin = aMax = start-4` (`:127-136`).
3. `depth = holeCount = 0` (`:139-140`).
4. `cmdFifoThresh = (0x14<<5)|0x8` on Napalm (`:141-148`).
5. `baseSize = size | SST_EN_CMDFIFO | (disableHoles ? SST_CMDFIFO_DISABLE_HOLES : 0)` (`:163`).
6. It is called with holes **enabled** and no AGP (`VH5/ENABLE.C:1292-1296`, `VH5/DDFXNT.C:3162-3166`).

So there is no explicit pointer "bump": the chip counts contiguous writes into the FIFO range.
- The CPU side fences every 0xFFFF words (`CMDFIFO_CHECKBUMP`, `VH5/FIFOMGR.H:108-114`).
- `CMDFIFO_PROLOG`/`EPILOG` just carry the write pointer and room counters (`VH5/FIFOMGR.H:215-218`, `:290-297`).

**Disabling.** `CmdFifo0Disable` (`VH5/CFIFO.C:171-182`) writes `baseSize = 0`. It is used around every SLI change (`VH5/DDFXNT.C:2965-2967`), and the revision notes say always to do so (`VH5/DDFXNT.C:106-107`, `:129-133`).

### 3.2 Room checks across all chips

`H3MakeRoom` (D3D version) is at `VH5/CFIFO.C:185-442`:
- **Room math.** The comment at `:185-198` explains why it is absolute: D3D over-reserves, and relative math "causes the sw to get into an infinite loop".
- **Chip count.** `numChips = dwNumUnits` while `ddMultiChipConfig` is set (`:266-272`).
- **Per-chip poll** (`:282-391`). For each chip it reads **that chip's own** `cmdFifo0.readPtrL` through the chip's register mapping (`:285-286`). Full vs empty is resolved with `fifo->depth` (`:367-386`).
- **Smallest room wins** (`:389-399`).
- **Wrap** (`:403-434`): write `fifoJmpHdr`, `P6_FENCE`, then restart at `fifoStart`.

### 3.3 Packet types and builders

**Packet types** (`VH5/H3GDEFS.H:178-280`)

| Type | Use |
|---|---|
| PKT0 | NOP, JSR, RET, JMP_LOCAL (3<<3), JMP_AGP (4<<3) |
| PKT1 | Register run with count + increment |
| PKT2 | 2D register mask |
| PKT3 | Vertices: cmd at bits 5:3 (TRI 0, START 1, CONT 2: `VH5/D3GLOBAL.H:787-789`); vertex count at 9:6; parameter mask from bit 10; setup-mode bits 22-27; packed colour BIT28 (`VH5/H3GDEFS.H:222-234`) |
| PKT4 | Register mask R0..R31 (`VH5/CMDDEFS.H:10-41`) |
| PKT5 | Linear writes to the LFB, YUV, 3D-LFB or texture port (`TEXPORT` = 3<<30) |
| PKT6 | AGP move |

**Builders** (`VH5/FIFOMGR.H`)

| Builder | Lines |
|---|---|
| `PK1` | `:70-72` |
| `PK1CHIP` (adds `chip<<11`) | `:74-75` |
| `PK2` | `:88-89` |
| `PK3` | `:91-93` |
| `PK4` (`chip<<11`) | `:95-97` |
| `PK5` | `:99-101` |

**The "chip" field in PK1CHIP/PK4 is not SLI.** It selects the FBI or a TMU inside one VSA-100: `TMU2CHIP(tmu) = 0x2<<tmu`, `CHIP_FBI = 1` (`VH5/D3GLOBAL.H:943-951`). For example, `PK1CHIP(...,0x6)` addresses TMU0 and TMU1 (`VH5/D6DP2.C:6424`).

### 3.4 How triangles, strips, fans and indexed primitives are emitted

**Hot path: assembly.** `NEWASMTRI`, `STBKNI` and `K6_2` are on (`VBLD/STBPERF.INC:36-39`).
- `D6DP2.C` fills `_asm_data` with the FIFO pointer, the room left, FVF offsets and three prebuilt headers (`VH5/D6DP2.C:2162-2196`):
  - `CMD_Start = PK3(CMD_START, 3, sSetupMode, packed=1) | (1<<22)`;
  - `CMD_Cont = PK3(CMD_CONT, 1, ...)`;
  - `CMD_Tri`;
  - plus specular variants.
- The asm (`VH5/I386/AXTRIKNI.ASM`, `axtriK.asm`, `AFAN.ASM`, `AMESH2.ASM`) emits a START for a new triangle and one-vertex CONTs for continuations (`VH5/I386/axtriK.asm:2543-2544`, `:3933`; `VH5/I386/AXTRIKNI.ASM:2613-2628`, `:3990`).
- Selection (`VH5/D6DP2.C:2198-2241`):
  - KNI needs an Intel CPU with KNI;
  - 3DNow! needs `_3DNowAllowed`;
  - both need Z enabled, no AA, solid fill;
  - otherwise the FPU/C code runs.

**C path.** `C_AUTOSTRIP` is **commented out** (`VBLD/STBPERF.INC:33`), so the C emitters send independent `CMD_TRI` packets of 3 vertices (`VH5/D6STRIPI.C:1156-1162`).
- The strip and fan detection (`:1113-1153`) and the continuation code (`:1275-1318`) are compiled out.
- `D6STRIP.C` includes `D6STRIPI.C` twice, once for non-indexed and once for indexed primitives (`VH5/D6STRIP.C:17-27`).

**Vertex layout** (`VH5/D6STRIPI.C:1167-1273`), in order:
1. `sVx`, `sVy`;
2. `sARGB` (one packed dword, the packed bit set in the header);
3. `sVz`;
4. `sOowfbi`, `sOow0`;
5. `sSow0`/`sTow0`, then `sSow1`/`sTow1`.

All are floats, with the chip's triangle-setup unit doing setup. A one-texture vertex is 7 dwords: a CONT strip triangle costs 8 dwords, an independent triangle 22.

**Other PKT3 sites**
- `VH5/D6TRI2I.C`: `1121`, `1124`, `1242`, `2119`, `2122`, `2233`.
- `VH5/D6FANI.C`: `949`, `1719`.
- `VH5/D6POINT.C:254`.
- `VH5/D6LINE.C`: `640`, `815`, `1274`, `1429`.

**Erratum, kept for the record:** the "continuation WRAP bug". An s or t above 256 must stop continuation (`VH5/D6STRIPI.C:1099-1108`). It lives inside `C_AUTOSTRIP`, but it applies to anyone emitting CONT packets.

### 3.5 State changes: batching and broadcast

**Batching.** State is kept in the context's `pRc->sst` shadow. The hardware is written only when `HW_STATE_CHANGED`, in grouped PK4 writes. For example, `fbzColorPath`, `alphaMode` and `fbzMode` go as one PK4, with a `nopCMD` when needed (`VH5/D6DP2.C:6084-6103`).
- A context switch forces fog, texture factor, Z bias and NOP, and re-dirties both texture stages (`VH5/D6DP2.C:6373-6386`).
- `bufferStateSetup` runs only on a context change, a forced reset, or an address change (`VH5/D6DP2.C:5029-5031`).
- Entering SLI clears `_D3(lastContext)`, so the next draw re-sends everything (`VH5/DDFXNT.C:2446-2449`).

**Broadcast.** Everything in the FIFO reaches every chip. Per-chip values are written as `PK1 chipMask = BIT(i)`, the register, then `chipMask` restored to the context value:

| Per-chip register | Lines |
|---|---|
| `sliCtrl` | `VH5/D6DP2.C:6058-6071` |
| AA jitter `aaCtrl` and dither `fogMode` | `VH5/D6DP2.C:5471-5800` |
| Per-chip LOD bias (texture mode and LOD) | `VH5/D6DP2.C:6490-6500` |

- The context's `chipMask` is 0x1 / 0x3 / 0xF for 1 / 2 / 4 chips (`VH5/D3RSTATE.C:3785-3805`). The escape path writes `SST_CHIP_MASK_ALL_CHIPS` (`VH5/ESCAPE.C:153`).
- The revision log records the trap this protects against: "the chip mask was getting reset so that the first chip was missing register writes" (`VH5/D6DP2.C:111-113`).
- `HandleSLIAA` (`VH5/D6DP2.C:5386-6210`) holds the AA writes, the `sliCtrl` fixup (`:6027-6081`) and the `fbzColorPath`/`alphaMode`/`fbzMode` group (`:6084-6103`). It runs on every draw whose hardware state changed: the call at `:7009-7011` sits inside `if (HW_STATE_CHANGED)`, opened at `:6392`. It also runs before every Clear (`:4189`). So `sliCtrl` is re-asserted whenever any state changes, not only when the target changes.

**Napalm untextured draws.** Napalm needs `textureMode` written even for untextured draws, because it routes iterated data through the TCUs (PRS 11235, `VH5/D6DP2.C:233-237`).

### 3.6 Idle

`FXGETBUSYSTATUS` ORs `status` over every chip whenever `ddMultiChipConfig` is set (`VH5/DDSURF.C:2495-2539`). `FXBUSYWAIT` loops on it; it is bounded since **[r3dfx]** (`VH5/DDGLOBAL.H:425-437`).

---

## 4. 2PPC, Clear, Blt, Flip and vsync in SLI

### 4.1 2PPC (two pixels per clock)

**Default and eligibility**
- `_D3(TwoPpc) = SST_CM_ENABLE_TWO_PIXELS_PER_CLOCK` unless the `TWOPPC` registry value is 0 (`VH5/D3INIT.C:1046-1059`).
- Mode eligibility is set on every Napalm (`VH5/DDFXNT.C:790-791`). The revision note says this is what made 2PPC work on W2K (`:51-53`).

**Use (`setupTexturing`)**
- With 0 or 1 texture stages, `combineModeFBI/T0/T1 = (TwoPpc & ModeUses2PixPerClkRender) | USE_COMBINE_MODE | DISABLE_CHROMA_SUBSTITUTION` (`VH5/D6MT.C:4405-4415`, `:4436-4456`).
- The code comment states the intent: "only ... in a 15/16 bpp mode in a 'non-high' refresh/resolution screen mode and rendering single textured triangles" (`:4411`, `:4453`). The code itself does not check the depth.
- For one stage with a non-LINEAR mip filter, the texture home is `HOME_BOTH_2PIX_PER_CLOCK`: both TMUs fetch independently (`VH5/D6MT.C:5671-5678`, `VH5/D3GLOBAL.H:1421`).
- Trilinear (LINEAR mip filter) **clears** 2PPC: "We can't do trilinear and 2ppc" (`VH5/D6MT.C:5679-5686`).
- Two-stage multitexture does not take the 2PPC home.

**Band and column control** (Napalm, per draw, `VH5/D6DP2.C:6338-6355`)
- `renderMode[24:22] = TwoPpcLog2BandHeight`: default 2, registry clamped 0..7 (`VH5/D3INIT.C:1062-1080`).
- The note there: the 2PPC band "must specify a band height that is less than the band height used to setup the sliCtrl register" (`:1070-1073`). With SLI bands of 16 or 32 and a 2PPC band of 4, that holds.
- `fbzColorPath` column-band control is set from `_D3(columnBandControl)`.
  - It is **0** (column-of-8) on W2K, because `COLUMNBANDCONTROL_DEFAULT` is defined (`VH5/DDFXNT95.H:71`, `VH5/D3INIT.C:955-967`).
  - A 2000-03-23 note says the value 2 "bought us 6 MTexels/s in 3DMark 2000's fill rate test" (`VH5/D3INIT.C:66-68`). The W2K default went back to 0.

**Exit rule (hardware "feature")**
- Going from 2PPC to 1PPC needs **12 NOPs sent to TMU0 and TMU1** (`PK1CHIP(12, ..., nopCMD, 0x6)`).
- `NapalmIsIn2ppc` tracks the state (`VH5/D6DP2.C:6404-6440`; notes at `:233-234`, `:409-411`).

### 4.2 Clear (fastfill)

D3D Clear on Napalm calls `FastFill` after `HandleSLIAA` (`VH5/D6DP2.C:4170-4190`). `FastFill` is at `VH5/D7DP2.C:627-984`.

**Setup**
1. Disable dither rotation, "Broken for fastfills" (`:667-669`).
2. Set colour (`c1`) and Z/aux buffer addresses, tiled or linear (`:672-843`).
3. Set the Z value in `zaColor` (`:847-860`) and the stencil value or stencil-disable (`:862-874`).
4. Write `fbzMode` with the write masks (`:876-877`).

**Per rectangle (`:881-951`)**
- If SLI is on, a target is tiled, and the rectangle spans rows 0..`cyScreen`:
  1. `sliCtrl = 0`;
  2. clip to `(left..right, top..dwMaxHeight)`;
  3. `fastfillCMD`;
  4. re-enable `sliCtrl` per chip through `chipMask`;
  5. restore `chipMask` (`:883-940`).
  - Each chip fills only its own packed rows, in parallel. This sidesteps fastfill running at single-chip speed under SLI.
- Otherwise: a plain fastfill under the current SLI state (`:941-951`).

**Afterwards.** Restore the clip registers and `zaColor`, which doubles as the Z bias (`:955-977`). Mark `_D3(last).changed` (`:979`).

**Z-clear optimisation.** `Z_ACCESS_OPT` resets the "flips without Z clear" counter (`:763-779`).

### 4.3 Blt

See §1.3. In one line:
- full-screen distributed fills and blits: the 2D engine with Y cut to `dwMaxHeight`, every chip in parallel;
- linear→distributed SRCCOPY: the 3D engine textured quad;
- everything else: a software LFB copy.

### 4.4 Flip

`DdFlip` is at `VH5/DDFLIP.C:109`.

1. **Vsync setting.** `waitOnVsync = _DD(WaitOnVsync)`, default 1 (`VH5/DDFXNT.C:652`). `DDFLIP_NOVSYNC` clears it (`VH5/DDFLIP.C:150-176`); this support is compiled, since `STBPERF_USE_FLIPNOVSYNC` is defined at `VBLD/STBPERF.INC:31`.
2. **Desktop flips** (not in overlay mode) wait for idle and write `vidDesktopStartAddr` directly: "Banshee cannot pipeline writes to the desktop start address" (`VH5/DDFLIP.C:257-279`).
3. **Target address.** `swapToAddr = hwAddr & ~SSTG_IS_TILED` (`:299`).
4. **Throttle** (`:330-389`):
   - `swapsQueued = WaitOnVsync + 1` (= 2) with vsync. The comment says "allow 3".
   - Without vsync it is `MAXPENDINGBUFFERS_TOAVOIDHANG`, which is **6** (`VH5/D3GLOBAL.H:748-749`), though the comment says "allow 7".
   - The registry can override, still capped at 6 (`VH5/D3INIT.C:994-1012`).
   - The driver spins while `READSWAPCOUNT() > swapsQueued`, reading the master's `status[30:28]` (`VH5/DDFLIP.C:78`, `:377`). The spin is bounded since **[r3dfx]** (`:369-388`).
5. **Count the swap.** `INCSWAPCOUNT()` writes the master's `swapBufferPend` (`VH5/DDFLIP.C:77`, `:394`).
6. **AA only:** `leftDesktopBuf = AA address` plus `SST_SWAP_DESKTOP_EN` (`:396-419`). This is A0-Napalm tearing territory.
7. **The 3D flip itself:** in the FIFO, `PK1 leftOverlayBuf = swapToAddr`, then `PK1 swapbufferCMD = waitOnVsync` (`VH5/DDFLIP.C:441-447`). The chips swap in lock-step through `CFG_SWAP_*` (`VMP/SLIAA.C:2129-2138`).

**Related paths**
- **Overlay promotion** at SLI entry (`VH5/DDFXNT.C:2522-2727`):
  - in SLI, `vidOverlayDudx = cx>>1`, "hsync in the middle of the line" (`:2606-2611`);
  - no 2X2 or bilinear overlay filter in SLI (`:2674-2695`);
  - the overlay is pointed at the primary with `swapbufferCMD 0` (`:2700-2713`);
  - `dd3DInOverlay = 1` (`:2717`).
- **`FlipToGDISurface`** restores `leftOverlayBuf = gdiDesktopStart` (`VH5/DDFLIP.C:904-971`).

### 4.5 Vsync and retrace

**Vertical blank (`FXINVERTICALBLANK`).** Reads the master's `status & SST_VRETRACE`, XORed with the polarity flag (`VH5/DDFLIP.C:1047-1058`). When DPMS or TV-out stops VSYNC, it returns a fake toggle so callers cannot hang (`:1050-1067`).

**Scan line (`FXGETSCANLINE`).** Master `vidCurrentLine & 0x7FF`, halved in scan-doubled modes, 0 past the visible area (`VH5/DDFLIP.C:1083-1106`).

**`DdGetFlipStatus`** returns DD_OK unconditionally in 3D overlay mode: "Ignore device status and return DD_OK for 3D applications" (`VH5/DDFLIP.C:697-747`). In 3D the swap-pending throttle in `DdFlip` is the only back-pressure.

---

## 5. Traps the vendor works around

| # | Trap | Vendor's handling | Where |
|---|---|---|---|
| 1 | Snooping needs PCI wait states | 2 ws reads, 1 ws writes, retry ~12 on every chip | `VMP/SLIAA.C:2097-2120` |
| 2 | FIFO must never auto-wrap | 3-dword tail reserve; explicit `JMP_LOCAL`; `P6_FENCE` before restarting | `VH5/DRIVER.H:549-553`, `VH5/ENABLE.C:1265-1279`, `VH5/CFIFO.C:403-434` |
| 3 | A FIFO must not run across an SLI change | Disable before the IOCTL; re-init at the start afterwards; reload the DAC "so slaves will snoop it" | `VH5/DDFXNT.C:2965-2967`, `:3143-3169`; notes `:106-107`, `:129-133` |
| 4 | Room math can loop forever | Absolute room math (D3D over-reserves) | `VH5/CFIFO.C:185-198` |
| 5 | Write-combine ordering | `P6_FENCE` every 0xFFFF FIFO words and at the wrap; `P6FENCE` before status reads and in Unlock | `VH5/FIFOMGR.H:108-114`, `VH5/DDSURF.C:1907`, `:2499` |
| 6 | Too many pending swaps hang Voodoo5 | Cap at 6; 2 with vsync | `VH5/D3GLOBAL.H:748-749`, `VH5/DDFLIP.C:330-389` |
| 7 | The desktop start address cannot be pipelined | 3D apps scan out through the overlay; desktop flips wait for idle and write directly | `VH5/DDFXNT.C:2409-2415`, `VH5/DDFLIP.C:257-279` |
| 8 | A0 Napalm: desktop and overlay do not swap together with NOVSYNC in AA | Swap-desktop-enable path | `VH5/DDFLIP.C:396-419` |
| 9 | 2PPC → 1PPC transition | 12 NOPs sent to TMU0/1 | `VH5/D6DP2.C:6404-6431` |
| 10 | 2PPC with trilinear does not work | 2PPC cleared in combineMode | `VH5/D6MT.C:5679-5686` |
| 11 | 2PPC band must be smaller than the SLI band | Default log2 2 (4 lines) vs SLI 16/32 | `VH5/D3INIT.C:1062-1080` |
| 12 | Dither rotation broken for fastfill | Cleared in renderMode before the fill | `VH5/D7DP2.C:667-669` |
| 13 | Fastfill under SLI is slow | Full-screen clears with SLI off over the packed rows | `VH5/D7DP2.C:883-940` |
| 14 | `zaColor` is both clear value and Z bias | Restored after a clear | `VH5/D7DP2.C:971-977` |
| 15 | CONT packets break when s or t exceed 256 | Stop continuing (C path; compiled out here) | `VH5/D6STRIPI.C:1099-1108` |
| 16 | Napalm pulls iterated data through the TCUs | Write `textureMode` even untextured (PRS 11235) | `VH5/D6DP2.C:233-237` |
| 17 | Per-chip writes leaving `chipMask` wrong lost chip 0's writes | Always restore `chipMask` | `VH5/D6DP2.C:111-113`, `:6069-6070` |
| 18 | Z and colour of different depths | Z depth must equal the primary's | `VH5/DDSURF.C:559-628` |
| 19 | SLI impossible in half modes or single-buffered | Fall back to one chip | `VH5/DDFXNT.C:3680-3686`, `:3814-3819` |
| 20 | Modes too big to tile | 2048x1536x16 and 1920x1080x32 forced linear | `VH5/ENABLE.C:2355-2362` |
| 21 | Tiling granularity | `tileInY` a multiple of the chip count above 2 chips | `VH5/ENABLE.C:2227-2240` |
| 22 | LFB aperture size | SLI LFB space ≤ 2×bank; `ViewSize = 2*cjBank` | `VH5/ENABLE.C:2432-2450`, `VH5/DDFXNT.C:340` |
| 23 | Overlay in SLI | `dudx = cx>>1`; no 2x2 or bilinear filter | `VH5/DDFXNT.C:2606-2611`, `:2674-2695` |
| 24 | Slave CRTC timing bug | Slave vsync offset (8 clocks ahead) | `VMP/SLIAA.C:2459-2516` |
| 25 | Slave video clocks and DACs | Slave PLL on the master's sync clock; slave DACs off | `VMP/SLIAA.C:3421-3433` |
| 26 | Leaving SLI | Restore tile control while still in SLI; tristate slave syncs; keep `DISABLE_IO/MEM` on PCI-66 for the W2K GDI tests | `VH5/DDFXNT.C:3226-3259`, `VMP/SLIAA.C:1924-1968` |
| 27 | No 4-chip AA averaging | Punt | `VMP/SLIAA.C:2384-2391` |
| 28 | Several Z buffers in AA | `BailOutOfAA` (PRS 14389/14419) | `VH5/DDFXNT.C:3365-3532` |
| 29 | Homeworld zWrite | Disable Z when zEnable=0 and zWrite=1 (PRS 14417) | `VH5/D6DP2.C:5268-5274`, note `:61-62` |
| 30 | A lock in 3D must see finished frames | Flush (wait for all-chip idle) before handing out the pointer | `VH5/DDSURF.C:1744-1762` |
| 31 | [r3dfx] 4 chips need the external clock | HiNT GPIO clock synthesizer | `VMP/SLIAA.C:511-731`, `:3520-3526` |
| 32 | [r3dfx] Half-programmed board wedges | Refuse a chip-count mismatch | `VMP/SLIAA.C:3502-3518` |
| 33 | [r3dfx] Unbounded spins froze the box | Wedge-break bounds on FIFO, flip and lock spins | `VH5/CFIFO.C:11-18`, `:307-343`; `VH5/DDFLIP.C:369-388`; `VH5/DDSURF.C:1789-1798` |

---

## 6. Gap map for `vcrdd` (our HAL), in the vendor's terms

Our HAL's state is taken from the task brief. Each line below is "what the vendor does → what we lack". Ordering by impact is a judgment.

1. **Tiled colour and Z.** The vendor draws D3D into tiled buffers (`VH5/D6DP2.C:5039-5060`, `:5217-5266`). We draw linear. Even on one chip this is the measured 0.236 → 0.851 px/clk gap.
2. **Private, packed flip chain plus overlay scan-out** (`VH5/DDINIT.C:918-941`, `VH5/DDFXNT.C:2522-2727`). Our desktop is linear and must stay usable, which is why G51 keeps every other surface linear. The vendor's layout makes that natural: everything below the tile-compare mark is a replicated linear heap (`VH5/DDFXNT95.H:331-343`).
3. **`sliCtrl` per chip for tiled targets, 0 for linear targets, set on every target change** (`VH5/D6DP2.C:6027-6081`). Our kernel already programs the snoop, swap and LFB side for Glide. The HAL needs only the 3D `sliCtrl` and the `chipMask` discipline.
4. **Transport.** The vendor emits PKT3 START/CONT with packed colour into a snooped, write-combined FIFO (§3.1-3.4). We write registers to chip 0.
   - If memBase0 writes are snooped (open question 1), today's direct writes already reach all four chips, and the FIFO becomes a throughput fix rather than a prerequisite.
   - The vendor's room checks must then cover every chip, and so must ours: `VH5/CFIFO.C:282-391`, and the idle test at `VH5/DDSURF.C:2519-2527`.
5. **Clears.** Full-screen clears need SLI off over the packed rows (`VH5/D7DP2.C:883-940`), or clears run at one chip's speed.
6. **2PPC.** Single-texture, non-trilinear state; 12-NOP exit; band log2 2 (§4.1).
7. **Flip.** Two FIFO writes plus a swap-pending throttle of 2 with vsync, never above 6 (§4.4). In 3D mode `GetFlipStatus` always answers OK.
8. **Locks and 2D.** Rely on the LFB aperture and the routing of `cfgSliLfbCtrl` (already set by our kernel). Software is used for partial blits. Full-screen fills and blits go to each chip's 2D engine with Y cut to `dwMaxHeight`.
9. **Entering SLI.** Only on a full-screen flip chain of 2 or more buffers. Afterwards mark all D3D state dirty and re-send it (`VH5/DDFXNT.C:2446-2449`).

---

## 7. New vs G51 (what this read adds or corrects)

1. **The miniport writes no slave CMDFIFO register.** `EnableSLIAA` copies only IO and video registers (`VMP/SLIAA.C:3555-3559`), and the CMDFIFO is initialised only on the master (`VH5/DDFXNT.C:3161-3166`). Yet `H3MakeRoom` waits on every slave's own `readPtrL` (`VH5/CFIFO.C:285-286`), which can only move if the slave FIFO was enabled. The vendor's working D3D SLI therefore *depends on* memBase0 register writes being snooped, at least to the CMDAGP block. This strengthens G51's E1 premise, but it is not a measurement.
2. **The cap is 6, not 7.** `MAXPENDINGBUFFERS_TOAVOIDHANG` = **6** (`VH5/D3GLOBAL.H:749`); the DDFLIP comments say 7. With vsync the queue is 2 (`VH5/DDFLIP.C:344`), not the 3 its comment claims.
3. **`C_AUTOSTRIP` is off** (`VBLD/STBPERF.INC:33`). Strip and fan continuations exist only in the asm emitters (`VH5/D6DP2.C:2185-2194`; `VH5/I386/axtriK.asm:2544`, `:3933`). The C fallback sends one `CMD_TRI` per triangle.
4. **GDI punts wholesale** to `Eng*` in multi-chip mode (`VH5/BITBLT.C:1010-1014`, `VH5/TEXTOUT.C:1847-1860`, etc.). Only DirectDraw has SLI 2D code.
5. **`DdGetFlipStatus` returns DD_OK in 3D overlay mode** (`VH5/DDFLIP.C:703-706`, `:732-735`).
6. **`DdLock` is not handled on W2K** (`VH5/DDSURF.C:1828-1847`), and SLI read-enable stays on (`VH5/FXIOCTL.H:301`).
7. **2PPC specifics.** Default on (`VH5/D3INIT.C:1046-1059`); band log2 2, which must be below the SLI band (`:1062-1080`); 12-NOP exit (`VH5/D6DP2.C:6404-6431`); no trilinear (`VH5/D6MT.C:5679-5686`); both TMUs read the same texture (`VH5/D3TXTR.C:2191`).
8. **Column band control is 0 on W2K** (`VH5/DDFXNT95.H:71`, `VH5/D3INIT.C:959-963`), although 2 measured faster in 3dfx's own note (`VH5/D3INIT.C:66-68`). It is worth an A/B on our silicon.
9. **Z sits at an odd tile offset** from colour in the SLI layout (`VH5/DDINIT.C:934-935`).

---

## 8. Open questions

1. **Are memBase0 register writes snooped by the slaves on the V5 6000?** The SPEC note cited by G51 (L5426) says memBase0 *memory* writes are not snooped. The vendor's code requires register writes to be (item 7.1). Settle it on silicon (G51 E1) before deciding whether direct writes or the FIFO carry SLI.
2. **Does fastfill under SLI honour band ownership at single-chip speed, or is it wrong?** The vendor avoids it only for full-screen rectangles (`VH5/D7DP2.C:883-940`). Partial rectangles run under SLI (`:941-951`).
3. **Is the master's swaps-pending count enough to throttle four chips?** The vendor reads only the master (`VH5/DDFLIP.C:78`) and relies on sli_sync lock-step. It is untested on our kernel.
4. **Which 3DNow!/KNI path does an Athlon XP take?** The vendor's KNI gate requires an *Intel* KNI CPU (`VH5/D6DP2.C:2221`, `:2232`), and we cannot reuse the asm anyway. The question for us is only how many dwords per triangle our emitter should spend (START/CONT vs TRI).
5. **Column band control 0 vs 2** (item 7.8): which is faster for our triangle mix?
6. **AGP FIFO vs FB FIFO.** The vendor never shipped the AGP FIFO on W2K (`VH5/SOURCES:153-158`). On the 6000, behind its PCI bridge, an FB-resident FIFO is likely the only option. Not examined further.
7. **Not traced:** the exact per-chip `cfgVideoCtrl1/2` values for 4-way *analog* SLI on this board vs our kernel's. Glide already scans out correctly through our kernel, so this matters only if D3D changes the band height.

---

## 9. File index (functions referenced)

**Display driver (`VH5/`)**

| File | Functions and lines |
|---|---|
| `DDSURF.C` | `DdCreateSurface` 309-1161 (SLI decision 413-462, enter 1110-1135, exit 1291); `DdLock` 1523-1878; `DdUnlock` 1890; `FXGETBUSYSTATUS` 2495-2541 |
| `DDFXNT.C` | `bEnableDirectDraw` (WaitOnVsync 652; GetSLIAAInfo 784-788; 2PPC flag 790-791); `Enter_3DApplication` 2382-2454; `Exit_3DApplication` 2464-2506; `Promote_PrimaryToOverlay` 2522-2727; `Clear_SLIAA_Buffers` 2801-2864; `GetSLIAAInfo` 2870-2895; `Promote_DeviceToSLIAA` 2952-3191; `Demote_DeviceFromSLIAA` 3199-3337; `BailOutOfAA` 3365-3532; `Compute_SLIAA_Config` 3572-3901 |
| `DDFXNT95.H` | W2K feature defines 68-76; `SLI_AA_2D` 150; `SLI_LfbPtrToHwPtr` 322-360; inverse ~406-409 |
| `DDINIT.C` | `ComputeOptimalSliConfig` 918-1108; `ReportNTDDrawHeaps` 1124-1454 |
| `ENABLE.C` | FIFO allocation 1212-1302; `reconfigureVideoMemory` 2117-2717 |
| `DDMEMMGR.C` | `memMgr_allocSurface` 47-509 |
| `CFIFO.C` | `CmdFifo0Init` 86-168; `CmdFifo0Disable` 171-182; `H3MakeRoom` 185-442 |
| `FIFOMGR.H` | Builders 65-101; CHECKBUMP 108-114; CHECKROOM 122-132; PROLOG 215-218; EPILOG 290-297 |
| `DDFLIP.C` | `DdFlip` 109 (throttle 330-389, flip 441-447); `DdGetFlipStatus` 687-754; `DdWaitForVerticalBlank` 775; `DdGetScanLine` 844; `DdFlipToGDISurface` 881; `FXINVERTICALBLANK` 1031-1070; `FXGETSCANLINE` 1083-1106 |
| `D6DP2.C` | DP2 Clear 4170-4193; `bufferStateSetup` 5010-5300; `HandleSLIAA` 5386-6210 (AA jitter/dither 5471-5994, SLI fixup 6027-6081, misc state 6084-); `setDX6state` 6219- (2PPC band 6338-6355; context 6373-6386; `HW_STATE_CHANGED` block 6392-; 12 NOPs 6404-6440; per-chip LOD 6479-6500; `HandleSLIAA` call 7009-7011); asm dispatch 2142-2241 |
| `D7DP2.C` | `FastFill_2pass` 416-616; `FastFill` 627-984 |
| `D6MT.C` | `CalcPerChipLodBias` 4300-4348; 2PPC enable 4405-4456; 2PPC/trilinear 5671-5686; LOD-bias dispatch 5401-5448 |
| `D3INIT.C` | CBC 955-967; LOD bias 970-992; max pending 994-1012; TwoPpc 1046-1059; TwoPpcLog2BandHeight 1062-1080 |
| `D3RSTATE.C` | Context `chipMask` defaults 3785-3805 |
| `D3GLOBAL.H` | `MAXPENDINGBUFFERS_TOAVOIDHANG` 749; CMD_* 787-789; TMU2CHIP 943-951; HOME_BOTH_2PIX_PER_CLOCK 1421 |
| `D6STRIP.C` / `D6STRIPI.C` | Strip emitters (CMD_TRI path 1156-1162; vertex layout 1167-1273) |
| `DDSLI2D.C` | `SliClear` 85; `DdSliColorFill` 341; `DdSli2DSolidColor` 513-667; `DdSliBltNoSP` 691-786; `DdSli2DScn2Scn` 809-983; `DdSli2DSystem2Scn` 1006-1067 |
| `DDSLIBLT.C` | Software SLI blits (index 23-34); `sli_3DDoBltS` 1855-2140 |
| `DDBLT32.C` | SLI routing 452-466, 475-481, 837-848, 855-862 |
| `DDGLOBAL.H` | `MODIFY_SLI_READ` 326-353; `FXBUSYWAIT` 425-437 |
| `H3DEFS.H` | Status bits 95-108; renderMode 110-131; 2PPC combine bit 457; `sliCtrl` 542-551; `chipMask` 624-657; setup mode 987-998; buffer tiled bits 1010-1017 |
| `H3GDEFS.H` | Packet definitions 172-280 |

**Miniport (`VMP/`)**

| File | Functions and lines |
|---|---|
| `SLIAA.C` | [r3dfx] V56K clock 511-731; `H3_DISABLE_SLI_AA` 1858-1980; `H3_SETUP_SLI_AA` 2002-3439; [r3dfx] `V56KRecordSliState` 3451-3467; `EnableSLIAA` 3481-3592; `DisableSLIAA` 3604-3627; `SLI_Read_Enable`/`Disable` 3641-3699 |
| `FXIOCTL.H` | `RD_ABORT_ERROR` commented out at 301 (same line in `VH5/FXIOCTL.H`) |

**Build**

| File | What |
|---|---|
| `VH5/SOURCES` | CF/CMDFIFO 46-52; USE_D3D_CODE 75; SA/SLI_AA 86-90; AFIFO 153-158 |
| `VBLD/STBPERF.INC` | `STBPERF_USE_FLIPNOVSYNC` 31; `C_AUTOSTRIP` off 33; `K6_2`/`STBKNI`/`NEWASMTRI` 36-39 |
