# Glide on all four VSA-100s: how our h5 Glide makes SLI fast, and what Direct3D must copy

perf_1205, research report `glide.md`, 2026-12-05. This is a read-only source study: no box was touched and nothing was built. Glide traces already recorded on `.124` are used where they settle a question.

**Path prefixes**

| prefix | location | version / note |
|---|---|---|
| (none) | `voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/`, our h5 Glide | Read at clone HEAD `0401004` (2026-09-30). The DLL on `.124` is reported as `07c96fd9`, which is not an object in this clone. Line numbers are `0401004`'s. |
| `KMD/` | `voodoo-cleanroom/vcr-kmd/` | worktree `951e98e8` |
| `VH5/` | `retro-3dfx/3dfx Driver Code/H5/W2K/Src/Video/Displays/H5/`, 3dfx's own Direct3D | spot-checked only |
| `EV/` | `KMD/evidence/` | |
| `TR` | `EV/glidelab/trace/20260929_155718_192.168.1.124_fill.trace` | A level-2 Glide trace recorded on `.124`: 4 chips, 1024x768x16, cfg 3 (2-way SLI with 2-sample AA). |

**Conventions**
- *computed* marks a value worked out from the code's own formula, not read from a register on silicon.
- *(inferred)* marks a conclusion reached by reasoning, not found in code or measured.

**The board.** `.124`'s V5 6000 runs in the 256 MB VBIOS mode, so each chip has **64 MB** (`TR:21`, `h3Mem MB` = `0x40`; `KMD/miniport/vcrmp_multi.c:126`, `:174`). Every address in this report assumes that.

**Companion reports in this folder:** `perf.md` (measurements and build order) and `vendor.md` (3dfx's driver).

---

## 0. What this means for all-chip D3D

1. **One stream feeds all four chips.** Glide programs only the master's `cmdFifo0` and writes packets through the master's write-combined memBase1. The slaves snoop both and each runs the same stream from its own memory, so bus and CPU cost stay one chip's (`minihwc/minihwc.c:2816-2895`, `minihwc/hwcio.h:90-93`, `glide3/src/fifo.c:1017-1040`; snooping evidence in §2.3).
2. **The kernel already does the SLI setup.** Program the master's tiled overlay. Then send Glide's cfg-5 request (4 chips, SLI on, AA off, analog, `dwsli_nlines` = band, tileMark = colour buffer 0) through the escape the display DLL already forwards to `IOCTL_VCR_SLI`. After that, write any further IO register on the master only. The kernel copies the master's video registers to the slaves before it turns snooping on, and snooping carries everything written later (`minihwc/minihwc.c:5229-5258`, `KMD/display/vcrdd_escape.c:229-252`, `KMD/miniport/vcrmp_sli.c:586-619`, `TR:35-73`).
3. **Only `sliCtrl` (and `aaCtrl`) is per chip.** In the stream: `chipMask = 1<<chip`, then `sliCtrl`, once per chip, then restore the mask. All other state is broadcast. At 1024x768 the four words are `0x061F0060`/`0x061F2060`/`0x061F4060`/`0x061F6060` (`glide3/src/gsst.c:4068-4134`, `:3981-4008`).
4. **Render into tiled buffers that hold each chip's share of the lines.**
   - Stride is `strideInTiles | BIT15`.
   - Height is H/4, rounded up to whole bands and to 32-line tiles: 384 KB at 1024x768x16.
   - The buffer sits at the same address on every chip and is scanned out through the tiled overlay, with the desktop surface off (`glide3/src/gsst.c:2957-2959`, `minihwc/minihwc.c:6732-6795`, `:5024-5029`).
5. **Transport is packet 3 into a hole-counted FIFO.**
   - No bump writes and no status read per vertex.
   - Room is measured against the slowest chip's `readPtrL`.
   - A `P6FENCE` every 64K words; the wrap is a packet-0 jump, `0x00180018`.
   - G01 measured that an enabled FIFO on its own stops PIO triangles, so no 3D write may bypass the FIFO while it is on (`glide3/src/gpci.c:1904`, `glide3/src/fifo.c:1006-1197`, `KMD/include/vcr_fifoguard.h:13-16`).
6. **Use 2PPC whenever exactly one TMU textures.** Set `combineMode` BIT29 on the FBI, TMU0 and TMU1, and `renderMode[24:22]` = 2. Dropping back costs 12 TMU `nopCMD`s (`glide3/src/distate.c:1568-1575`, `:1836-1848`; `glide3/src/gtex.c:1036-1078`; `glide3/src/gsst.c:4182-4183`).
7. **Swap from the stream, never from the CPU.** Write `leftOverlayBuf` = front, `swapbufferCMD` = 1 (or `((n-1)<<1)|1`), then `colBufferAddr` = the new back buffer. The CPU waits only while more than 3 swaps are queued: no engine idle, no vblank polling (`glide3/src/gglide.c:2752-2906`, `:3109-3218`).
8. **Never fastfill with SLI on.** Glide clears band-aligned rectangles with a 2D fill whose height is divided by the chip count, and anything else with a triangle fill. 3dfx's D3D turns `sliCtrl` off, fastfills the packed rows, then restores `sliCtrl` per chip (`glide3/src/gglide.c:1596-1716`; `VH5/D7DP2.C:882-940`).
9. **Textures land in every chip, so SLI adds no texture memory.**
   - Glide's packet-5 downloads write physical addresses (`glide3/src/xtexdl_def.c:85`, `glide3/src/gtexdl.c:1570-1575`). That leaves ~61.8 MB per chip at 1024x768x16 (*computed* for 64 MB chips).
   - D3D's linear heap (0-27 MB on `.124`) reaches every chip by memBase1 snooping (G51 §0 item 4, `KMD/README.md:497-500`).
10. **SLI multiplies fill rate only.**
    - Fill goes from 330.2 to 1124.6 Mpix/s (`EV/glidelab/vcrkmd-paced-2.jsonl:1,4`), but every chip still sets up every triangle, so the FIFO and packet 3 must land first.
    - UT2003 spends 116.7 of 123 ms a frame in DrawPrimitive (`perf.md:105`).
    - There the HAL makes 12 uncached writes and a status read per vertex (`KMD/display/vcrdd_3d.c:182-238`, `KMD/display/vcrdd_2d.c:111-127`).

---

## 1. SLI/AA setup seen from Glide: calls, order, and the per-chip state Glide writes itself

### 1.1 Order inside `grSstWinOpen`

| step | where | what it does that matters for SLI |
|---|---|---|
| buffer allocation | `glide3/src/gsst.c:2341` → `minihwc/minihwc.c:2419-2620` | Per-chip buffer heights (§3), top-down placement, and the FIFO and texture window (§2.1). |
| video setup | `glide3/src/gsst.c:2373` → `hwcInitVideo` | Mode set; tiled overlay surface (`minihwc/minihwc.c:2936-2985`); overlay filter (`:4982-5020`); desktop surface and chroma key off when AA is off (`:5024-5029`); tiled `lfbMemoryConfig` aperture (`:5104-5116`); `dramInit1` triple-buffer bit and `vidDesktopOverlayStride` in tiles (`:5160-5173`). |
| SLI request | same function, `minihwc/minihwc.c:5219-5306` | Sends `HWCEXT_SLI_AA_REQUEST` through ExtEscape. A refusal fails the open (`:5299-5306`). |
| after the request | `minihwc/minihwc.c:5307-5311`, `:5363-5376` | Rewrites `vidScreenSize` on the master, traced "(master, snooped)", because "the w2k miniport doesn't copy this value to the slave chips". Rewrites `lfbMemoryConfig`: "the minivdd screws with lfbMemoryConfig". Writes `vidMaxRGBDelta`: "This will automagically get broadcast to all chips". |
| FIFO | `glide3/src/gsst.c:2487-2516` → `minihwc/minihwc.c:2816-2895` | The command FIFO, programmed on the master only, after snooping is on (§2.2). |
| first FIFO writes | `glide3/src/gsst.c:2945-2975` | `leftOverlayBuf`, `swapbufferCMD 0` (immediate), chipMask, then `colBufferAddr/Stride` and `auxBufferAddr/Stride` (tiled). |
| per-chip SLI | `glide3/src/gsst.c:3019-3021` → `_grEnableSliCtrl` `:4068-4134` | `sliCtrl` per chip, through chipMask (§1.4). |
| defaults | `glide3/src/gsst.c:3122` → `:889-917` | chipMask = all (`:897`); 2PPC off (`:917`); origin, which rewrites `renderMode` and `sliCtrl` (`:904` → `:3831-3881`). |

**With AA off, Glide writes no PCI config register.**
- Its `HWCEXT_PCI_OP` writes (`cfgAALfbCtrl`, `cfgAADepthBufferAperture`, `cfgVideoCtrl0-2`) run only for 2-sample AA (`minihwc/minihwc.c:5381-5534`).
- After the request it reads each chip's tile control and AA config for a debug print only (`:5536-5667`).
- The AA read toggles are dormant (§6.2).

### 1.2 The request Glide sends (NT path, `minihwc/minihwc.c:5229-5258`)

| field | source | cfg 5 at 1024x768x16 on `.124` |
|---|---|---|
| `dwChips` | `pciInfo.numChips` | 4 |
| `dwsliEn` / `dwaaEn` | `h3nwaySli > 1` / `h3pixelSample > 1` | 1 / 0 |
| `dwaaSampleHigh` | 4 samples → 1, 8 samples → 2 | 0 |
| `dwsliAaAnalog` | `h3analogSli`, forced to 1 on 4-chip boards (`glide3/src/gsst.c:2171`; `minihwc/minihwc.c:4974` → `minihwc/h5sliaa.h:157-160`) | 1 (`TR:27` shows 1) |
| `dwsli_nlines` | `1 << sliBandHeight` (`glide3/src/gsst.c:2336`) | 32 |
| `dwCfgSwapAlgorithm` | constant 1, commented "What the *F* is this about?" (`minihwc/minihwc.c:5239`) | 1 |
| `dwTotalMemory` | `h3Mem * 1024 * 1024`, in bytes despite the struct's "In MB" comment (`minihwc/minihwc.c:5242`, `:904`) | `0x04000000` |
| `dwTileMark`, `dwTileCmpMark` | `colBuffStart0[0]` (`:5243`) | `0x3EDE000` (*computed*, §3.3) |
| secondary colour/depth, `dwBpp` | AA buffers; bpp | unused without AA; 16 |

The kernel logs `dwTotalMemory` and `dwTileMark` and uses them only in its vendor AA recipe (`KMD/miniport/vcrmp_sli.c:1620-1624`). The tiled CPU aperture comes from Glide's own `lfbMemoryConfig` (§3.3), not from the request. `TR:25-30` shows the same fields for cfg 3 at 1024x768x16: 4 chips, SLI 1, AA 1, analog 1, 32 lines, bpp 16, tileMark `0x03dbe000`, total `0x04000000`.

### 1.3 What the kernel writes for that request (`KMD/miniport/vcrmp_sli.c`)

`vcr_sli_set_ex` (`:1551-1625`) validates the request, then calls `sli_enable` (`:1106-1166`), a port of Glide GPL `dos_mode.c` `hwcSetSLIAAMode`:

1. Programs the V5 6000's external clock (`:1117-1124`).
2. Runs `init_slave` for each slave (`:1128-1129`).
3. For each slave, runs `build_mode`, `set_mode_slave` and `copy_video` (`:1131-1139`). **`copy_video` clones the master's video registers into the slave** before snooping is on (`:586-619`): `vidScreenSize`, `vidProcCfg` (processor off, then on), overlay coordinates, `vidDesktopOverlayStride`, `vidOverlayDudx`, `vidMaxRGBDelta` and `vidDesktopStartAddr`.
4. Runs `config_chip` on every chip (`:1142-1144`, body `:893-1080`):

   | write | chip | value (config space; the header's bits sit `<<8` in `cfgInitEnable`) | line |
   |---|---|---|---|
   | `pciInit0`, `tmuGbeInit` | all | wait states; AA clock delay 2, inverted | `:903-908` |
   | `cfgInitEnable` swap | master | `SWAPBUFFER_ALGORITHM` + `SWAP_MASTER` | `:911-918` |
   | `cfgInitEnable` swap | slaves | `SWAPBUFFER_ALGORITHM` | `:911-918` |
   | `cfgInitEnable` snoop | master | `ADDRESS_SNOOP_ENABLE` | `:920-925` |
   | `cfgInitEnable` snoop | slaves | `ADDRESS_SNOOP` + `MEMBASE0_SNOOP_EN` + `MEMBASE1_SNOOP_EN` + `ADDRESS_SNOOP_SLAVE` + `INIT_REGISTER_SNOOP` + the master's BAR0[31:22] in the 10-bit `MEMBASE0_SNOOP` field + `QUICK_SAMPLING` (more than 2 chips) | `:926-934` |
   | `cfgPciDecode` | slaves | master BAR1[31:22], the memBase1 snoop field | `:936-940` |
   | `cfgSliLfbCtrl` | all | see below | `:944-961` |
   | `cfgSliAAMisc` vsync offset | slaves | 7 pixels, 4 or 5 characters | `:1023-1041` |
   | video mux | all | `cfgVideoCtrl0/1/2` per chip | `:1045` |
   | PLL / DAC | slaves; master | Slaves: video PLL from the master's sync clock, RAMDAC off. Master (4-way): PLL from a slave. | `:1067-1078` |

5. Writes `sliCtrl` per chip by PIO, master first (`:1146-1153`), with the comment "once snooping is on, a write to the master's memBase0 also lands on every slave". Glide rewrites `sliCtrl` through its FIFO anyway.

The header's bit positions are at `incsrc/h3defs.h:1908-1922`, from `ENABLE_HARDWARE_INIT_WRITES` BIT0 to `INIT_REGISTER_SNOOP_ENABLE` BIT22. Config space holds them `<<8`, so the last one is config bit 30.

**`cfgSliLfbCtrl` for cfg 5** (`KMD/miniport/vcrmp_sli.c:950-961`; fields `incsrc/h3defs.h:1862-1872`):

`render = 3<<L | compare = (chip<<L)<<8 | scan = (band-1)<<16 | log2(4)<<24 | CPU_WRITE(26) | DISPATCH_WRITE(27) | READ(28)`

At 1024x768 (L = 5) this gives (*computed*):

| chip 0 | chip 1 | chip 2 | chip 3 |
|---|---|---|---|
| `0x1E1F0060` | `0x1E1F2060` | `0x1E1F4060` | `0x1E1F6060` |

### 1.4 The per-chip state Glide writes itself: `sliCtrl` (and `aaCtrl`), nothing else

**How `_grEnableSliCtrl` builds the word** (`glide3/src/gsst.c:4068-4134`):

| field | value |
|---|---|
| `renderMask` | `(chips/div - 1) << L` |
| `scanMask` | `(1<<L) - 1` |
| `log2chipCount` | `log2(chips/div)` |
| `compareMask` | `chip/div << L`, or `(chips-chip-1)/div << L` when `fbzMode` has `SST_YORIGIN` (lower-left origin) |

`div` is 1 for SLI without AA. For each chip the routine writes `_grChipMask(1 << chip)` and then a `sliCtrl` packet; at the end it restores `_grChipMask(gc->chipmask)`.

**Setting chipMask.** `_grChipMask` (`glide3/src/gsst.c:3981-4008`) writes `chipMask` (3D register `0x214`) only when the value changes: "changing the chipMask field causes a pipeline flush!". `_grDisableSliCtrl` (`:4141-4160`) writes 0 the same way. AA adds `aaCtrl` and per-chip jitter through the same chipMask pattern (`glide3/src/gglide.c:5422-5626`).

**The FIFO header's chip field is not an SLI chip select.** Its 4 bits (14:11; `glide3/src/fxcmd.h:582-592`, `:693-695`) address units inside every chip: 0 = broadcast, 1 = FBI, 2 = TMU0, 4 = TMU1. **SLI chips are selected only through `chipMask`.**

`sliCtrl` per mode, 4-way SLI with upper-left origin (what D3D uses; *computed*; band rule in §3.2):

| mode | band (L) | chip 0 | chip 1 | chip 2 | chip 3 |
|---|---|---|---|---|---|
| 640x480 | 8 (3) | `0x06070018` | `0x06070818` | `0x06071018` | `0x06071818` |
| 800x600 | 2 (1) | `0x06010006` | `0x06010206` | `0x06010406` | `0x06010606` |
| 1024x768 | 32 (5) | `0x061F0060` | `0x061F2060` | `0x061F4060` | `0x061F6060` |
| 1280x960 | 16 (4) | `0x060F0030` | `0x060F1030` | `0x060F2030` | `0x060F3030` |
| 1280x1024 | 32 (5) | as 1024x768 | | | |
| 1600x1200 | 4 (2) | `0x0603000C` | `0x0603040C` | `0x0603080C` | `0x06030C0C` |

Bits: render mask in 7:0, compare mask in 15:8, scan mask in 23:16, log2 chip count in 25:24, `SLI_ENABLE` BIT26 (`incsrc/h3defs.h:549-557`). These agree with the kernel's `vcr_sli_slictrl` (`KMD/miniport/vcrmp_sli.c:1084-1104`) and with G51 §3.4 for bands of 16 and 32.

---

## 2. The command FIFO

### 2.1 Where it lives

- **Location.** Napalm puts the FIFO at a fixed low address: "Napalm restricts its cmd fifo within 16MB range so we place it at low address 0x0". A 96 KB pad keeps it clear of VGA (`minihwc/minihwc.c:2555-2594`).
  - `fifoStart` = `0x18000`.
  - `fifoLength` = `MAXFIFOSIZE_16MB` = `0xFF000` (1,044,480 bytes).
  - Texture memory starts right after it: `tramOffset` = `0x117000` (`:2572`, `:2592`).
- **CPU path.** The CPU writes the FIFO at `rawLfbBase + fifoStart`, where `rawLfbBase` is memBase1 (`minihwc/minihwc.c:2297-2298`).
  - On our kernel, Glide's memBase1 mapping is write-combined (`VIDEO_MEMORY_SPACE_P6CACHE`, `KMD/miniport/vcrmp_map.c:129-130`, `:166`). The register window is uncached (`:164`).
  - The display DLL's own LFB view is also P6CACHE (`KMD/miniport/vcrmp.c:711-718`). The D3D HAL therefore already holds a write-combined mapping that covers the FIFO window.
- **Reserved for it.** The kernel keeps `[0, 0x118000)` out of the display heap and puts the desktop at the top of memory, because Glide's FIFO lives there (`KMD/miniport/vcrmp_hw.c:528-537`).

### 2.2 How it is started (`hwcInitFifo`, `minihwc/minihwc.c:2816-2895`)

Every store goes through `HWC_CAGP_STORE`, which writes only the master's `cmdAGPBase` = memBase0 + `0x80000` (`minihwc/hwcio.h:90-93`, `minihwc/minihwc.c:2242-2243`).

| order | register (CMDAGP offset) | value |
|---|---|---|
| 0 | idle wait, all chips | `hwcIdleHardwareWithTimeout` |
| 1 | `cmdFifo0.baseSize` (`0x24`) | 0 (off) |
| 2 | `baseAddrL` (`0x20`) | `0x18` (`fifoStart >> 12`) |
| 3 | `readPtrL` (`0x2c`) / `readPtrH` (`0x30`) | `0x18000` / 0 |
| 4 | `aMin` (`0x34`) / `aMax` (`0x3c`) | `0x17FFC` / `0x17FFC` |
| 5 | `depth` (`0x44`) / `holeCount` (`0x48`) | 0 / 0 |
| 6 | `cmdFifoThresh` (`0x80`) | `(0xF << 5) \| 8` = `0x1E8` (VSA-100) |
| 7 | `baseSize` | `0xFE \| SST_EN_CMDFIFO` = **`0x1FE`**: 255 pages, enabled, hole counting on (`SST_CMDFIFO_DISABLE_HOLES` BIT10 clear), not AGP (`incsrc/h3gdefs.h:174-176`) |

**Hole counting ("autoBump") is the default.**
- `autoBump = (GETENV("FX_GLIDE_BUMP") == NULL)` (`glide3/src/gpci.c:1904`).
- The chip advances the FIFO write pointer itself as posted writes land, so Glide never writes `bump`.
- `_grBumpNGrind` and the bump branches run only when `!autoBump` (`glide3/src/fifo.c:1000-1002`).

**The jump that closes the ring** is set at `glide3/src/gsst.c:2886-2888`: `fifoJmpHdr[0] = SSTCP_PKT0_JMP_LOCAL | (fifoOffset << 4)` = `0x18 | 0x180000` = **`0x00180018`** (*computed*).

### 2.3 Broadcast and per-chip writes, and memBase0 snooping

**What reaches which chip**
- **Stream data reaches every chip.** The slaves snoop memBase1 (§1.3), so every FIFO word lands at the same offset in every chip's memory, and each chip's FIFO reader fetches from its own copy.
- **Per-chip effects come only from `chipMask` packets** (§1.4).

**On Windows, Glide writes no slave FIFO register.**
- It keeps a pointer to each slave's IO, CMDAGP and 3D registers (`minihwc/minihwc.c:2268-2271`, `glide3/src/gsst.c:2315-2316`). Our kernel maps each slave's own IO, CMDAGP, 2D and 3D pages for it (`KMD/miniport/vcrmp_map.c:167-173`).
- The room check reads each slave's `readPtrL` (`glide3/src/fifo.c:1017-1040` → `:1334-1352`) and asserts it lies inside the master's FIFO window (`:1027-1028`).
- Two slave paths are compiled out:
  - the slave `readPtrL`/`depth` reads in `_grBufferNumPending` (`glide3/src/gglide.c:3145-3172`), behind `#if CHECK_SLAVE_SWAPCMD`;
  - the slave `baseSize` writes, behind `#if LFB_DISABLE_SLAVE_FIFO` (`glide3/src/glfb.c:1318`, `:1920`, `:2102`).

  Neither macro is defined anywhere in the Glide tree or in `build-stack.sh` (case-insensitive search).
- Glide's only slave stores are `lfbMemoryConfig` read-select words: `UPDATE_CONTROL` BIT30 and `READ_CONTROL` BIT29 (`incsrc/h3defs.h:1474-1476`). They belong to a readback after the request whose values go only to debug output (`minihwc/minihwc.c:5536-5667`).
- The kernel writes no slave FIFO register either. Its only `cmdFifo` writes are 0s on chip 0: at an engine reset and in the stale-FIFO guard (`KMD/miniport/vcrmp_hw.c:191`, `:296`; case-insensitive search of `KMD/miniport`).

**Do the master's memBase0 writes reach the slaves?** G51 calls this experiment E1. It records that SPEC L5426 says no, while 3dfx's driver and our kernel's comment assume yes (`EV/d3dplan_1112/designs/G51.md:834-837`). The `.124` record settles two of the four blocks:

1. **IO block: yes, measured.**
   - In `TR`, Glide stores `lfbMemoryConfig` (IO `0x0c`) = `0x00907dbe` on the master only (`TR:35`).
   - The readback of every chip's own register returns `0x00907dbe` (`TR:43`, `:53`, `:63`, `:73`); chips 1-3 are read through their own mappings.
   - The kernel writes `lfbMemoryConfig` only on chip 0 (`KMD/miniport/vcrmp_hw.c:798`, `:1050`; no other writer in `KMD/miniport`, `KMD/display` or `KMD/include`). The slaves' copies can therefore only have come from snooping, whether in this session or an earlier identical one.
   - What the trace cannot tell: whether the init-register snoop (`cfgInitEnable` bit 30, G51's second E1 question) or the general memBase0 snoop carried it.
   - Glide also assumes the video registers are snooped (`minihwc/minihwc.c:5307-5311`, `:5374-5376`). This trace does not show that.
2. **CMDAGP block: yes, inferred.**
   - The slaves' FIFOs run, and only the master's FIFO registers are ever written. Glide programs them after the SLI request has turned snooping on (`glide3/src/gsst.c:2373` runs before `:2488`).
   - Glide's room check then waits on each slave's `readPtrL` inside the master's window.
   - 4-chip SLI renders every band at 3.4x one chip's fill on `.124` (`EV/glidelab/vcrkmd-paced-2.jsonl:1,4`; `EV/glide_q2_4chip_cfg5_vcrkmd_build1.csv`).
3. **2D and 3D blocks by PIO: unproven.**
   - Glide makes no such write while SLI is live.
   - It matters for the HAL's PIO paths: 3D state, 2D blits, and the texture-port write-back at memBase0 + `0x600000` (G51 §3.2).
   - The slave snoop address field holds 10 bits of BAR0 (`incsrc/h3defs.h:1915-1916`), a 4 MB granule. Whether it covers `+0x600000` is open (*inferred* concern).

3dfx's own D3D relies on the same snooping: "reenable cmdfifo on master, slaves are snooping membase0" (`VH5/DDFXNT.C:3161`).

### 2.4 Packet types (`incsrc/h3gdefs.h:173-280`, `glide3/src/fxcmd.h`)

| type | Glide use | header |
|---|---|---|
| 0 | the ring wrap only | `JMP_LOCAL` (`3<<3 \| 0`) \| word address `<<6` = `0x00180018` (`incsrc/h3gdefs.h:199-201`; `glide3/src/gsst.c:2886-2888`); written at the wrap (`glide3/src/fifo.c:1177`) |
| 1 | single stores; the 2D NOPs around texture flushes | `nWords<<16 \| SSTCP_INC (BIT15) \| SSTCP_PKT1_2D (BIT14) \| FIFO_REG(chip, reg) \| 1` (`incsrc/h3gdefs.h:213-216`; `glide3/src/fxcmd.h:731`, `:857`; `glide3/src/gsst.c:1380-1400`) |
| 2 | **not used** (defined only, `incsrc/h3gdefs.h:219-220`; case-insensitive search of every `.c/.h/.asm/.S`) | |
| 3 | every triangle, strip and fan | `(smode<<22) \| packed(BIT28) \| paramMask<<10 \| nVerts<<6 \| cmd<<3 \| 3` (`incsrc/h3gdefs.h:223-234`; `glide3/src/fxcmd.h:1024-1050`) |
| 4 | register groups by mask (state); 2D WAX groups | `mask<<15 \| SSTCP_PKT4_2D (BIT14) \| FIFO_REG(chip, base) \| 4` (`incsrc/h3gdefs.h:245-247`; `glide3/src/fxcmd.h:699`, `:712`) |
| 5 | texture downloads, linear writes | hdr1 = `space \| W2 byte mask<<26 \| WN byte mask<<22 \| nWords<<3 \| 5`, hdr2 = `addr & 0x7FFFFFF` (`incsrc/h3gdefs.h:250-262`; `glide3/src/fxcmd.h:1249-1268`) |
| 6 | **not used** (AGP move; defined only, `incsrc/h3gdefs.h:265-280`) | |

`FIFO_REG(chip, field)` = `(offsetof(SstRegs, field) << 1) | (chip << 11)`: the register number lands in bits 10:3 and the unit field in bits 14:11 (`glide3/src/fxcmd.h:693-695`).

### 2.5 Waiting for room, fences, flushing

- **Fast path.** `GR_CHECK_FOR_ROOM` (`glide3/src/fxcmd.h:299`) compares the request with `fifoRoom` and calls `_grCommandTransportMakeRoom` (`glide3/src/fifo.c:798`) only when it falls short.
- **What `_grCommandTransportMakeRoom` does:**
  1. Brings `roomToReadPtr` and `roomToEnd` up to date.
  2. Stalls until `roomToReadPtr >= blockSize` (`:1006-1135`):
     - reads the master pointer through `HW_FIFO_PTR` → `_grHwFifoPtr` (`:1264`), which reads `readPtrL` twice, with a status read between, until two reads agree (its own multi-chip branch is disabled: `if (0 && …)`, `:1277`);
     - reads every slave's pointer (`:1017-1040`, `_grHwFifoPtrSlave` `:1334-1352`);
     - uses **whichever pointer has advanced least**;
     - gives up after 4,000,000 polls with no progress (wedge-break, `:1047-1065`; retro3dfx G3).
  3. At the end of the ring (`:1150-1197`): with autoBump, writes `fifoJmpHdr[0]` without advancing the pointer, sets `roomToEnd = fifoSize - FIFO_END_ADJUST` (32 bytes, `glide3/src/fxcmd.h:223`) and `fifoPtr = fifoStart`.
  4. Sets `fifoRoom = min(roomToReadPtr, roomToEnd)`.
- **3dfx's D3D** loops over every chip's `readPtrL` the same way and keeps the smallest room (`VH5/CFIFO.C:266-391`).
- **Fences.** `GR_CHECK_FOR_FENCE` (`glide3/src/fxcmd.h:288`) issues `P6FENCE` once 64K words have been written since the last fence ("we must fence every 64K writes"; `fenceLimit` `0x10000`, `glide3/src/gpci.c:1928-1931`). Further fences come at the wrap and at every swap.
- **Flush.** `_FifoFlush` = `MakeRoom(0)` (`glide3/src/fifo.c:788-793`).
- **Idle waits.** Nothing in the draw path waits for idle. Idle waits happen only at open, at LFB locks and in `grFinish`/`grSstIdle`, and they cover all chips.

### 2.6 A FIFO and PIO do not mix

G01 measured this on `.124`. With a stale `cmdFifo0` left enabled, "every Direct3D triangle was lost while clears still worked … an enabled FIFO alone stops the PIO triangles" (`KMD/include/vcr_fifoguard.h:8-16`).

A D3D FIFO must therefore do one of two things:
- carry every 3D write while it is on, or
- be drained and turned off before any PIO.

The stale-FIFO guard also has to tell a live D3D FIFO from a stale Glide one (§9).

---

## 3. Buffers

### 3.1 Tiles and strides

- **Tile size.** A tile is 128 bytes × 32 lines (`incsrc/h3defs.h:1047-1050`; `minihwc/minihwc.h:261-265`): 64x32 pixels at 16 bpp, 32x32 at 32 bpp.
- **Stride.** `strideInTiles = ceil(W × Bpp / 128)` (`glide3/src/gsst.c:2191`; `minihwc/minihwc.c:6712-6729`).
- **Register values.**
  - Colour and aux strides are `strideInTiles | SST_BUFFER_MEMORY_TILED` (BIT15, `incsrc/h3defs.h:1043`). They are set at `glide3/src/gsst.c:2957-2959` and written in the first FIFO group.
  - `vidDesktopOverlayStride` = `(tiles<<16) | tiles` (`minihwc/minihwc.c:5171-5173`).

### 3.2 Per-chip height and the band rule

- **Default band.** L = 5 (32 lines) when H ≥ 768, otherwise 4 (16 lines) (`glide3/src/gsst.c:1684-1689`). `FX_GLIDE_SLI_BAND_HEIGHT` overrides it, clamped to 1..5 (`:1694-1703`).
- **SLI clamp.** The band is reduced to the largest power of two that divides H/sliCount (`:2207-2231`), so `L = min(default, v2(H/4))`, where v2(x) is the largest k such that 2^k divides x.
- **Per-chip height.** `calcBufferHeightInTiles` (`minihwc/minihwc.c:6732-6760`) takes `yres >> (nwaySli >> 1)`, rounds up to whole bands, then to whole 32-line tiles. `calcBufferSize` = stride × 4 KB × tile rows (`:6775-6795`).

| mode | band | lines per chip | tile rows | stride in tiles, 16 / 32 bpp | buffer size, 16 / 32 bpp (*computed*) |
|---|---|---|---|---|---|
| 640x480 | 8 | 120 | 4 | 10 / 20 | 160 KB / 320 KB |
| 800x600 | 2 | 150 | 5 | 13 / 25 | 260 KB / 500 KB |
| 1024x768 | 32 | 192 | 6 | 16 / 32 | 384 KB (`0x60000`) / 768 KB |
| 1280x960 | 16 | 240 | 8 | 20 / 40 | 640 KB / 1.25 MB |
| 1600x1200 | 4 | 300 | 10 | 25 / 50 | 1000 KB / 1.95 MB |

Under this rule the full screen height is always a multiple of 4 × band. A full-target clear therefore always qualifies for Glide's fast SLI clear (§6.3).

### 3.3 Placement, number of buffers, the CPU aperture

- **Placement.** Buffers are placed top-down from the top of each chip's memory (`h3Mem << 20`: 64 MB on `.124`; `minihwc/minihwc.c:2426`, `:2471`).
  - The aux buffer comes first, on an odd 4 KB page. Colour buffers follow, highest index first, each on an even page (`:2473-2507`).
  - `fbOffset` = `colBuffStart0[0]` (`:2510`). Textures fill `[0x117000, fbOffset)`.
  - Every chip uses the same addresses.
- **Checked against silicon.** In `TR` (2-way SLI: 384 lines per chip, 768 KB buffers at 1024x768x16) the recorded values are:
  - aux = `0x03f3f000` (`TR:24`);
  - colour buffer 0 = `0x03dbe000` (`TR:22`);
  - `lfbMemoryConfig` = `0x00907dbe` (`TR:35`).

  These are exactly what this rule and the formula below give for 64 MB chips.
- **Worked layout at 1024x768x16, cfg 5, 2 colour buffers + 1 aux** (*computed*):

  | item | address |
  |---|---|
  | aux | `0x3F9F000` |
  | col[1] | `0x3F3E000` |
  | col[0] | `0x3EDE000` |
  | textures | `0x117000`–`0x3EDE000` = 61.78 MB per chip |
  | FIFO | `0x18000`–`0x117000` |

  At 32 bpp: aux `0x3F3F000`, col[1] `0x3E7E000`, col[0] `0x3DBE000`, textures 60.65 MB.
- **TMU split.** Without UMA, with two TMUs, TMU1 gets the upper half of the texture range (`glide3/src/gsst.c:2443-2470`).
- **Colour buffer count.** The application asks for `nColBuffers` (or `FX_GLIDE_ALLOC_COLOR` sets it). More than 2 sets `dramInit1` `TRIPLE_BUFFER_EN` (`minihwc/minihwc.c:2441-2444`, `:5160-5166`).
- **CPU aperture.**
  - `lfbMemoryConfig = TILE_BEGIN_PAGE_MUNGE(col0 >> 12) | 8 KB stride | strideInTiles << 16` (`minihwc/minihwc.c:5104-5113`; `incsrc/h3defs.h:1490-1499`).
  - MUNGE moves page bits 14:13 up to bits 24:23, which is why a 64 MB layout sets bit 23.
  - Values at 1024x768: `0x00907EDE` at 16 bpp, `0x00A07DBE` at 32 bpp (*computed*).
  - A second store writes `SST_RAW_LFB_WRITE_CONTROL` alone (`:5114-5116`; `TR:36`).
- **What the CPU sees.**
  - Everything at or above colour buffer 0 is tiled in the CPU's LFB view.
  - Lock pointers add `lfbYOffset = (tileRow×32 + line) << (nwaySli>>1)` at an 8 KB line stride (`minihwc/minihwc.c:6855-6860`, `:2456`). The CPU therefore addresses full-screen Y, and the SLI LFB control routes each line to its owning chip (§6.2).

### 3.4 Scan-out and the 32 bpp differences

- **Glide scans out through the video overlay** (`minihwc/minihwc.c:2936-2985`):
  - tiled, with `SST_OVERLAY_TILED_EN` forced on and the cursor off;
  - without AA, `SST_DESKTOP_EN` and `SST_CHROMA_EN` are off, so the desktop surface is not scanned at all (`:5024-5029`).
- **Overlay filter:** point sampling at 32 bpp; 4x4 at 16 bpp in SLI, for un-dithering (`:4982-5020`).
- **Band merging.** Each chip scans its own bands, and the kernel's video-mux settings merge them (`KMD/miniport/vcrmp_sli.c:1045`).
- **What 32 bpp changes:** stride and buffer size double, `renderMode` goes to 32 bpp with every channel written, and the overlay filter drops to point. The band rule, the `sliCtrl` words and the layout logic stay the same. Glide's environment default keeps 2PPC on (§4).

---

## 4. 2PPC (two pixels per clock)

- **Register bits.**
  - `combineMode` BIT29 (`incsrc/h3defs.h:463`), written in one call to the FBI (broadcast), TMU0 (unit field 2) and TMU1 (unit field 4) (`glide3/src/gtex.c:1036-1078`).
  - Band select: `renderMode[24:22]` = `band2ppc` = 2 (`glide3/src/gsst.c:4182-4183`; `incsrc/h3defs.h:135-136`; default `glide3/src/gpci.c:1877`). It is written once with the render mode ("an expensive register to write").
- **Where 2PPC may be used.**
  - 3dfx's table (`glide3/src/gsst.c:2040-2111`): on at 15/16 bpp in every mode except 1600x1200 and the 1792+ modes; at 32 bpp only at 1600x1024.
  - That matches the spec's advice. G51 cites SPEC L6238, "2PPC not recommended" at 32 bpp (`EV/d3dplan_1112/designs/G51.md:208`).
  - Our build overrides the table: `FX_GLIDE_2PPC` defaults to 1 (`glide3/src/gpci.c:1875`), and `glide3/src/gsst.c:2122-2127` then sets `do2ppc = TRUE` in every mode and depth.
- **When it is switched on** (`_grValidateTMUState`, `glide3/src/distate.c:1457-1849`).
  - **Off** when a TMU's result is needed downstream (two textures combined) or the texture is palettized: `_grTex2ppc(FXFALSE)` (`:1568-1575`).
  - **On** when only one TMU's result is used:
    - Glide copies that TMU's state to the other TMU, because "when 2PPC mode is enabled, any writes that go to one TMU will get sent to both";
    - it clears the unused TMU's mask bit, so that TMU's W/S/T are not sent;
    - it sets `mode2ppcTMU` and calls `_grTex2ppc(FXTRUE)` (`:1836-1848`).
  - A pass-through case for TMU0 is handled at `:1513-1523`.
- **Leaving it.** Before `combineMode` is written, Glide sends 12 `nopCMD`s to TMU0|TMU1: "flush the tmu pipeline going from 2ppc to 1ppc by sending 12 nopCMD" (`glide3/src/gtex.c:1042-1053`). `_grTex2ppc` returns early when nothing changes (`:1007`). The open starts with 2PPC off (`glide3/src/gsst.c:917`).
- **What it buys.** Glide fills at 330.2 Mpix/s on one chip and 1124.6 Mpix/s on four at 1024x768x16, both with 2PPC on (`EV/glidelab/vcrkmd-paced-2.jsonl:1,4`). The single-chip HAL-versus-Glide comparison (0.236 vs 0.851 px/clk, textured + Z) mixes 2PPC with tiled-versus-linear effects. Nothing measured separates the two (`perf.md` §2.6).

---

## 5. Swap, flip and vsync

**`grBufferSwap`** (`glide3/src/gglide.c:2619-2921`) does the following:

1. Sets chipMask to all chips (`:2669`).
2. Picks the interval. AA forces at least 1 (`:2743-2744`). `FX_GLIDE_SWAPINTERVAL` overrides the application's choice (`:2747-2750`); on `.124` it is 1.
3. Encodes it for the hardware (`:2752-2755`): 0 = immediate, 1 = next vsync, n > 1 → `((n-1)<<1) | 1` (`SST_SWAP_EN_WAIT_ON_VSYNC` BIT0, interval in bits 8:1, `incsrc/h3defs.h:1702-1704`).
4. **Throttles** (`:2760-2775`): spins while `_grBufferNumPending() > swapPendingCount`.
   - Default 3, clamped to 0..6: "The hardware counter is 3 bits. Anything above this will cause a hang." (`glide3/src/gpci.c:1887-1892`)
   - A retro3dfx wedge-break applies after 4M spins.
5. Rotates front, back and current, records this swap's FIFO offset in `bufferSwaps[]`, and increments `swapsPending` (`:2793-2808`).
6. Writes to the FIFO, broadcast:
   - `leftOverlayBuf = buffers0[front]` (`:2812-2814`)
   - with AA: `leftDesktopBuf` + `SST_SWAP_DESKTOP_EN` (`:2816-2823`)
   - `swapbufferCMD = interval` (`:2826-2828`)
   - `colBufferAddr = buffers0[cur]` (`:2848-2850`)
7. Restores chipMask (`:2890`).
8. Sends `nopCMD 0`: "If we don't put this freaky NOP/Flush here things turn up missing … on voodoo5 agp cards" (`:2896-2906`).
9. Fences, and bumps only if `!autoBump`.

**Counting pending swaps** (`_grBufferNumPending`, `glide3/src/gglide.c:3109-3218`).
- It reads only the master's `readPtrL`, polling until the value is stable: "swap commands are synchronized across chips" (`:3142-3144`).
- The slave check (`:3145-3172`) and its switch `FX_GLIDE_CHECKSLAVESWAPCMD` (`glide3/src/gpci.c:1905-1906`) sit behind `#if CHECK_SLAVE_SWAPCMD`. That macro is defined nowhere (§2.3), so both are compiled out.
- A swap counts as done once the read pointer has passed its recorded offset; wrap-around is handled.

**Keeping the chips' swaps in step.** The chips swap together through the hardware swap algorithm: `cfgInitEnable` `SWAPBUFFER_ALGORITHM`, with `SWAP_MASTER` on chip 0 (`KMD/miniport/vcrmp_sli.c:911-918`), requested with `dwCfgSwapAlgorithm = 1` (`minihwc/minihwc.c:5239`). The CPU never polls retrace.

Glide queues up to three swaps over two buffers and never waits for a swap before drawing the next frame. That is safe only if the stream stalls at a `swapbufferCMD` until the swap has happened *(inferred)*.

**3dfx's D3D flip** has the same shape: packet-1 `leftOverlayBuf` + `swapbufferCMD` in its FIFO (`VH5/DDFLIP.C:442-445`). It counts swaps through `swapBufferPend` (`:77`) rather than by FIFO offsets.

**Our HAL today** flips in `Dd_Flip` (`KMD/display/vcrdd_ddraw.c:315-358`):
- `VcrDd2dSync`, a full engine idle;
- a CPU write of the desktop start address;
- vblank tracked in software.

---

## 6. Textures, LFB, clear

### 6.1 Texture download and texture memory

- **Download path.** Glide's download procs use packet 5 in LFB space: `#define PACKET5_MODE SSTCP_PKT5_LFB`, because "this is uma … we can try to address the bits directly via 2d lfb accesses" (`glide3/src/xtexdl_def.c:80-85`).
  - The address is `tramOffset + startAddress + texOffset`, a physical framebuffer offset (`glide3/src/gtexdl.c:1570-1575`).
  - Under `USE_PACKET_FIFO`, `LINEAR_WRITE_BEGIN` becomes the FIFO version (`glide3/src/fxcmd.h:1394-1407`).
- **Replication.** Every chip runs the stream, so every chip writes the same texels at the same address. Texture memory is replicated, and the usable budget is one chip's: ~61.8 MB at 1024x768x16 on `.124` (§3.3).
- **Cache flush packets** (`glide3/src/gsst.c:1380-1400`):
  - before the download: 2D `NOP|GO`;
  - after it: `texBaseAddr = ~value`, `nopCMD`, `texBaseAddr = value`, 2D `NOP|GO`.
- **Render targets other than the flip chain.** Glide has none. 3dfx's D3D writes `sliCtrl = 0` before rendering to any non-chain target, so every chip renders it whole and render-to-texture stays correct (`VH5/D6DP2.C:6027-6081`, cited in `EV/d3dplan_1112/designs/G51.md:54-56`).
- **The HAL has its own texture limit.**
  - Its default path writes the Voodoo3's 24-bit `texBaseAddr` field, so on a 64 MB VSA-100 a texture placed above 16 MB is sampled 16 MB lower unless a `D3DBigTex` bit is set.
  - `.124`'s D3D heap is 0-27 MB (`KMD/README.md:497-500`).

### 6.2 LFB access in SLI

- **Lock pointers** point into the master's tiled memBase1 aperture, at `lfbBuffers[i]` with an 8 KB stride (`glide3/src/glfb.c:1745-1840`).
- **Routing** is done by hardware, through the kernel's `cfgSliLfbCtrl` (CPU write, dispatch write and read enable, §1.3). Each line's write or read goes to the chip that owns it.
- **Glide's own read toggles do nothing.** `hwcSLIReadEnable`/`Disable` act only when `FX_GLIDE_A0_READ_ABORT` is set (`minihwc/minihwc.c:6435-6500`, called at `glide3/src/glfb.c:1399`, `:1903`, `:2155-2166`).
- **AA:** multi-chip AA reads are refused (`glide3/src/glfb.c:1381`).
- **Unlock** restores `colBufferAddr`, plus `zaColor` and `fbzMode` after writes, then rewrites `renderMode` and re-runs `_grEnableSliCtrl` (`glide3/src/glfb.c:2121-2147`).

### 6.3 Clear and fastfill

`grBufferClear` is at `glide3/src/gglide.c:1526`. A second definition at `:2531` sits inside `#if 0`.

**SLI path** (`:1596-1716`).
- It runs only when all three hold:
  - clip top and bottom have no bits in `(sliCount << band) - 1`, i.e. both are multiples of 4 × band;
  - `waxon` is set (default 1, `glide3/src/gpci.c:1806`);
  - the write masks are full.
- It then calls `_grBufferClear2D` (`:942`) on the colour buffer (and the AA buffer) and on the aux buffer. Each call is a 2D `RECTFILL`:
  - `dstBaseAddr = buffer | SSTG_IS_TILED` (`:1052`);
  - the 16 bpp colour squashed to 565;
  - the height divided by the chip count: `clipTop >>= (sliCount >> 1)`, because "since WAX doesn't speak Sli, we have to explicitly tell it to do less work".
- Every chip runs the same 2D fill on its own packed share.
- Anything not band-aligned falls back to `_grTriFill` (`:1138`), a 3D triangle fill that is correct for any rectangle.

**Non-SLI path** (`:1720-1740`): `zaColor` + `c1`, then `fastfillCMD = 1`, then restore. **Glide never issues `fastfillCMD` with SLI on.** G51 cites SPEC L2705-2709: FASTFILL in SLI runs at single-chip fill rate (`EV/d3dplan_1112/designs/G51.md:97`).

**3dfx's D3D**, for a full-height clear of a tiled target in SLI (`VH5/D7DP2.C:882-940`):
1. `sliCtrl = 0` (broadcast);
2. `fastfillCMD` over clip `(0, dwMaxHeight)`, so each chip fills its own packed rows in parallel;
3. `chipMask = BIT(i)` and `sliCtrl` for each chip;
4. restore chipMask.

---

## 7. Triangle setup

- **The header** is computed once per state change (`_grUpdateTriPacketHdr`, `glide3/src/gglide.c:4772-4810`):
  - `smode` = cull enable plus positive/negative, or `PingPongDisable` when culling is off;
  - `cullStripHdr = (smode<<22) | paramMask | 3`;
  - `triPacketHdr = cullStripHdr | 3<<6 | BDDBDD`.
- **The parameter mask** (`glide3/src/gglide.c:6249-6259`):
  - `curVertexSize = (2 + params) × 4` bytes;
  - `paramMask = SST_SETUP_* << 10`;
  - `SSTCP_PKT3_PACKEDCOLOR` (BIT28) when the vertex colour is packed ARGB. Packed colour costs **one** word for RGBA, where float colour costs four (`:5770-5812`). D3D's `D3DCOLOR` is exactly this form.
- **The vertex.** Each vertex is x, y, then the parameters in `tsuDataList` order: colour, Z, Wfbi, W0/S0/T0, W1/S1/T1. The common D3D vertex (diffuse, Z, 1/W, one texture) is 8 words with packed colour: x, y, ARGB, z, oowFbi, oow0, sow0, tow0.
- **Independent triangles** (`_grDrawTriangles_Default`, `glide3/src/gdraw.c:1069-1140`): up to 15 vertices (5 triangles) per `BDDBDD` packet (`:1099-1124`).
- **Strips and fans** (`_grDrawVertexList`, `glide3/src/gstrip.c:166-265`): up to 15 vertices per packet (`:200`). The first packet uses the caller's command (`BDDDDD`), continuation packets `DDDDDD` (`:231`, `:263`). A fan sets `kSetupFan` in smode (`glide3/src/fxcmd.h:659-666`).
- **CPU cost per triangle.** Plain stores into write-combined memory, no register reads:
  - lists: 1/5 of a header word + 3 × 8 = **24.2 words** per triangle;
  - strips: **8 words** per additional triangle.

  The HAL today sends the same vertex as 11 uncached writes, plus 1 command and 1 status read. That is 36 writes and 3 reads per triangle, with nothing shared between triangles (`KMD/display/vcrdd_3d.c:182-238`; `KMD/display/vcrdd_2d.c:111-127`). `perf.md` §2.5 models the costs (*inferred bus costs*):

  | path | per triangle |
  |---|---|
  | HAL today | 4.6–8.4 µs |
  | packet 3, lists | 0.5–1.0 µs |
  | packet 3, strips | 0.17–0.34 µs |

---

## 8. Glide technique → HAL today → plan item

| Glide technique | HAL today | design item |
|---|---|---|
| FIFO in memBase1 at `0x18000`, hole-counted, write-combined | uncached PIO to chip 0, status read per vertex (`KMD/display/vcrdd_3d.c:24-27`, `:182-238`) | G47 (`EV/d3dplan_1112/designs/G47.md` §3.1-3.2 take Glide's window and thresholds), G48 |
| room = slowest chip's `readPtrL` | `VcrDdRoom` on chip 0's status (`KMD/display/vcrdd_2d.c:111-127`) | G47 / G51 §3.2 |
| packet 3, 15-vertex batches, strips `BDDDDD`/`DDDDDD`, packed colour | 3 vertices + `sBeginTriCMD`/`sDrawTriCMD`, colour as 4 floats | G47 §3.4.2, G49 |
| 2PPC when one TMU is used | never programmed | G50 |
| tiled targets, per-chip height, overlay scan-out | linear target (`BS_LINEAR_STRIDE`, `KMD/include/vcr_3dseq.h:58-80`) | G51 §3.3 (private tiled chain buffers) |
| SLI request + per-chip `sliCtrl` through chipMask | baseline writes `chipMask = ALL`, `sliCtrl = 0`; "G51 MUST replace writes 1 and 2" (`KMD/include/vcr_3dseq.h:248-261`) | G51 §3.4-3.5 |
| swap in the stream, throttled at 3 pending | engine idle + CPU start-address write (`KMD/display/vcrdd_ddraw.c:315-358`) | G54, G51 §3.8 |
| clear: WAX ÷ chips, or 3dfx's `sliCtrl` 0 + fastfill | fastfill (single chip) | G51 §3.7 |
| textures in the stream (replicated) | CPU writes to the linear heap; memBase1 snooping replicates them (G51 §0 item 4) | G51 §3.6 |

---

## 9. Open questions

1. **2D- and 3D-block PIO snooping (the rest of G51's E1).**
   - IO-block snooping is measured and CMDAGP snooping inferred (§2.3), while SPEC L5426 says memBase0 writes do not reach the slaves (G51 §10.1).
   - Open: are the HAL's PIO writes broadcast? That covers 3D state, 2D blits and the texture-port write-back at memBase0 + `0x600000`.
   - The 10-bit snoop address field may not cover `+0x600000` (*inferred* concern).
   - If they are not broadcast, all of it must move into the FIFO.
2. **The `.124` DLL against this source.** The deployed Glide is `07c96fd9`, which is not in this clone (HEAD `0401004`). Diff the fork before relying on any line number here.
3. **The stale-FIFO guard against a D3D FIFO.** The G01 guard treats an enabled `cmdFifo0` with no live Glide owner as stale (`KMD/include/vcr_fifoguard.h`). A D3D-owned FIFO in Glide's window must be told apart (G47 §3.5).
4. **Which IO registers must the HAL rewrite after its request?**
   - The kernel copies a fixed list before snooping is on (`KMD/miniport/vcrmp_sli.c:586-619`).
   - Glide rewrites `vidScreenSize`, `lfbMemoryConfig` and `vidMaxRGBDelta` on the master afterwards (`minihwc/minihwc.c:5307-5376`).
   - Snooping is measured for `lfbMemoryConfig` only.
5. **GDI and 2D under promotion.** While D3D is in SLI, GDI or 2D drawing to the tiled chain would land in one chip's packed layout, and WAX does not understand SLI. G51 §3.9 plans resolves and demotion. Which titles lock or blit the chain each frame (G51 E3)?
6. **Do slave swaps ever lag the master?** Glide counts pending swaps on the master only. A D3D `Lock` or `GetFlipStatus` right after a swap probably needs an all-chip check, like 3dfx's room check.
7. **2PPC at 32 bpp.** SPEC L6238 advises against it and 3dfx's table kept it off, but our Glide forces it on. There is no 32 bpp Glide fill measurement on `.124` (`perf.md` §2.6).
8. **Do 2-line bands at 800x600 cost anything measurable?** 3dfx's D3D used a 16/32-line rule (G51 §10.8).
9. **Does `swapbufferCMD` stall the stream until the swap happens?** Glide's three-deep queue over two buffers relies on it *(inferred)*. The answer decides whether the HAL can return from Flip before the swap.
10. **Which clear is fastest on silicon?** Compare 3dfx's "`sliCtrl` 0 + fastfill over the packed rows" with Glide's WAX fill. SPEC L2705-2709 says fastfill with SLI on runs at single-chip rate.
11. **Gamma across bands in 4-way analog SLI.** The kernel powers the slave RAMDACs down, while 3dfx reloads the DAC "so slaves will snoop it" (`VH5/DDFXNT.C:3168-3169`). Is a D3D gamma ramp uniform across bands (G51 §10.5)?
12. **Will the CPU become the limit?** Once the transport is fixed, are the D3D titles fill-bound, or bound by software T&L on the Athlon XP (G51 §10.3, E2)? If the CPU binds first, SLI gains nothing for that title.

---

## 10. Source index (all read-only)

| topic | file:line |
|---|---|
| open order | `glide3/src/gsst.c:2341`, `:2373`, `:2487-2516`, `:2945-2975`, `:3019-3021`, `:3122`, `:889-917` |
| SLI request | `minihwc/minihwc.c:5219-5306`, `:5237-5243`, `:904`; `minihwc/h5sliaa.h:157-160`; `glide3/src/gsst.c:2171`, `:2336`; `KMD/display/vcrdd_escape.c:229-252` |
| Glide config writes / readback | `minihwc/minihwc.c:5381-5534` (2-sample AA only), `:5536-5667` (debug readback) |
| kernel SLI | `KMD/miniport/vcrmp_sli.c:586-619`, `:893-1080`, `:1084-1104`, `:1106-1166`, `:1551-1625` |
| `sliCtrl` / chipMask | `glide3/src/gsst.c:3981-4008`, `:4068-4160`; `incsrc/h3defs.h:549-557`, `:711` |
| snooping | `incsrc/h3defs.h:1908-1922`; `TR:21-36`, `:43`, `:53`, `:63`, `:73`; `KMD/miniport/vcrmp_hw.c:191`, `:296`, `:798`, `:1050`; `KMD/miniport/vcrmp_map.c:167-173`; `EV/d3dplan_1112/designs/G51.md:834-837`; `VH5/DDFXNT.C:3161` |
| FIFO | `minihwc/minihwc.c:2555-2594`, `:2816-2895`; `minihwc/hwcio.h:90-93`; `glide3/src/fifo.c:788-1352`; `glide3/src/fxcmd.h:223-307`, `:582-740`, `:857`, `:1024-1050`, `:1249-1268`; `glide3/src/gpci.c:1904-1931`; `glide3/src/gsst.c:2875-2889`; `incsrc/h3gdefs.h:173-280`; `KMD/include/vcr_fifoguard.h:8-16` |
| compiled-out slave paths | `glide3/src/gglide.c:3145-3172`; `glide3/src/gpci.c:1905-1906`; `glide3/src/glfb.c:1318`, `:1920`, `:2102` |
| buffers | `glide3/src/gsst.c:1684-1703`, `:2186-2250`, `:2957-2959`; `minihwc/minihwc.c:2419-2510`, `:5104-5116`, `:6712-6867`; `incsrc/h3defs.h:1043-1050`, `:1474-1499` |
| scan-out | `minihwc/minihwc.c:2936-2985`, `:4982-5029`, `:5160-5173` |
| 2PPC | `glide3/src/gsst.c:2040-2127`, `:4182-4183`; `glide3/src/gtex.c:986-1085`; `glide3/src/distate.c:1457-1849`; `glide3/src/gpci.c:1875-1877`; `incsrc/h3defs.h:135-136`, `:463` |
| swap | `glide3/src/gglide.c:2619-2921`, `:3109-3218`; `glide3/src/gpci.c:1887-1906`; `incsrc/h3defs.h:1702-1704` |
| clear | `glide3/src/gglide.c:942-1123`, `:1138`, `:1526-1745` |
| textures | `glide3/src/xtexdl_def.c:80-85`; `glide3/src/gtexdl.c:1570-1575`; `glide3/src/gsst.c:1380-1400`, `:2443-2470`; `KMD/README.md:497-500` |
| LFB | `glide3/src/glfb.c:1381`, `:1399`, `:1745-1840`, `:1903`, `:2121-2166`; `minihwc/minihwc.c:6435-6500` |
| triangles | `glide3/src/gglide.c:4772-4810`, `:5770-5812`, `:6249-6259`; `glide3/src/gdraw.c:1069-1140`; `glide3/src/gstrip.c:166-265`; `incsrc/h3gdefs.h:223-234` |
| HAL today | `KMD/display/vcrdd_3d.c:24-27`, `:45-70`, `:182-238`; `KMD/display/vcrdd_2d.c:111-127`; `KMD/display/vcrdd_ddraw.c:315-358`; `KMD/include/vcr_3dseq.h:58-80`, `:248-261` |
| mappings / memory | `KMD/miniport/vcrmp.c:709-756`; `KMD/miniport/vcrmp_map.c:129-130`, `:164-173`; `KMD/miniport/vcrmp_hw.c:528-537`; `KMD/miniport/vcrmp_multi.c:126`, `:174` |
| 3dfx's D3D (spot checks) | `VH5/DDFXNT.C:3161`, `:3168-3169`; `VH5/D7DP2.C:882-940`; `VH5/CFIFO.C:266-391`; `VH5/DDFLIP.C:77`, `:276-277`, `:442-445` |
| measurements | `EV/glidelab/vcrkmd-paced-2.jsonl:1,4`; `EV/glide_q2_4chip_cfg5_vcrkmd_build1.csv`; `TR`; `perf.md:105`, §2.5-2.6 |
