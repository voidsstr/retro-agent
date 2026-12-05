# Kernel SLI as Glide uses it today (vcr-kmd, clean-room lane)

This read-only study was written on 2026-12-05 for the perf_1205 campaign, whose goal is Direct3D on all four chips of the V5 6000 on `.124`.

- No code was edited, nothing was built and no fleet machine was contacted.
- Every code claim carries a `file:line`.
- **Inferred** marks a conclusion that neither the code nor the evidence states outright.

Path prefixes:

| prefix | meaning |
|---|---|
| `KMD/` | `/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench/voodoo-cleanroom/vcr-kmd/` |
| `GL5/` | `/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench/voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/` (our h5 Glide fork) |
| `G51` | `KMD/evidence/d3dplan_1112/designs/G51.md`, the Direct3D SLI design. Its `VH5/` and `VMP/` cites (3dfx's own D3D HAL and W2K miniport) are quoted from G51 and were not re-read here. |
| `D:<n>` | Glide GPL `dos_mode.c` line, as `KMD/miniport/vcrmp_sli.c` cites it in its own comments |
| `R3D/` | `/home/voidsstr/development/retro-3dfx/` |

Goldens are under `KMD/golden/`, all from `.124`:

| short name | file | taken | what it is |
|---|---|---|---|
| ours-640 | `sli_vcrkmd-sli_cfg5_192.168.1.124.json` | 2026-09-26T02:51:12 | Glide ran its default cfg 2, "the same state as cfg 5 inside Glide" (the file's own `cfg_via`) |
| ours-1600 | `sli_vcrkmd-sli_cfg5_1600_192.168.1.124.json` | 02:49:01 | |
| AM-640, AM-1600 | `sli_amigamerlin-3.1-r11_cfg5_*` | 01:53:11 for 640 | AmigaMerlin 3.1's kernel |
| AM-off | `sli_amigamerlin-3.1-r11_cfg0_*` | 03:19:20 | AmigaMerlin, not in SLI |
| ours-off | `sli_vcrkmd_cfg0_*` | 01:46:22 | taken on a single-chip build before slave placement existed (see §7) |

---

## 0. What this means for all-chip D3D

1. **The kernel half is done and proven.**
   - Glide's 4-way SLI request leaves config space identical to AmigaMerlin's on all four chips (`KMD/README.md:355-362`).
   - Quake II on 4 chips matches the vendor: 201.3 vs 201.5 fps at 640x480 (`KMD/README.md:366-372`).
   - Glide fill rises from 330.2 to 1124.6 Mpix/s (`KMD/evidence/glidelab/vcrkmd-paced-2.jsonl`, lines 1 and 7).
   - D3D can send the same request, `{4 chips, sli, no AA, analog}`, through the same `IOCTL_VCR_SLI`.
2. **Promote once, after the fullscreen mode set.**
   - The enable clones the master's current mode onto the slaves and sets the 6000's external clock from it (`vcrmp_sli.c:1117-1140`).
   - Every mode set turns SLI off (`vcrmp_hw.c:861`).
   - Each enable re-syncs the CRT, so treat it as a mode switch (`tools/vcr_sliaa.h:18-23`).
3. **One write stream reaches all four chips.**
   - The slaves snoop the master's memBase0 (0xD0000000) and memBase1 (0xC0000000) and its init registers (slave `cfgInitEnable` 0x4BA07B01, `cfgPciDecode` 0x0C011445).
   - Only `sliCtrl` is per chip. Glide writes it behind `chipMask = 1<<chip` (`GL5/glide3/src/gsst.c:4067-4132`).
4. **Targets must be packed, tiled and scanned out by the overlay.**
   - Chip c owns frame line y when `((y >> lb) & 3) == c`.
   - Each chip stores h/4 rows at the same offset.
   - Every chip's overlay scans out with the desktop off (`vidProcCfg` 0x026C0101 on all four).
   - Today's linear chip-0 HAL surfaces cannot simply be shown in SLI.
5. **Flips must travel in the command stream.**
   - The vendor uses `leftOverlayBuf` + `swapbufferCMD` in the stream (`G51.md:144-148`).
   - Today's DirectDraw flip is a chip-0 `vidDesktopStartAddr` PIO write (`vcrmp_dd.c:65-80`).
6. **Room and idle must cover every chip.**
   - vcrdd reads only chip 0's status (`display/vcrdd_2d.c:111-152`).
   - The vendor's D3D takes the minimum FIFO room over chips (`G51.md:151`).
   - Glide ORs every chip's busy bit (`gsst.c:3508-3534`) but tracks only the master's read pointer (`GL5/glide3/src/gglide.c:3142-3144`).
7. **vcrdd has no SLI path at all.**
   - Its register view is chip 0's only (`vcrmp.c:733-760`), and it has no CMDFIFO.
   - Its G03 baseline writes `chipMask=ALL, sliCtrl=0` before every draw call (`include/vcr_3dseq.h:213-261`), which switches SLI off, at least on the master.
8. **Reusable as is:**
   - slave placement and mappings (`vcrmp_multi.c:148`, `vcrmp_sli.c:264-372`);
   - the request path, which refuses before it writes (`vcrmp_multi.c:340-436`, `vcrmp_sli.c:1551-1622`);
   - the 6000 clock, and `VcrSliOff` at mode set, display reset and re-enable;
   - the bugcheck video reset, the flushed phases and `vcr_proc_alive`.
9. **Missing:**
   - an SLI owner. Any escape caller can enable or disable (`display/vcrdd_escape.c:229-255`), and nothing tears SLI down when its owner process dies.
   - slave register views for vcrdd;
   - chip-aware G01/G03;
   - demotion, including restoring the slaves' `lfbMemoryConfig` (the mode set rewrites chip 0's only, `vcrmp_hw.c:798`);
   - a full state and texture re-send after promotion, because every enable resets the slave engines (`vcrmp_sli.c:374-389, 459-465`);
   - refusal of a 2-of-4-chip request.
10. **The one unproven premise is E1** (`G51.md:694-716`): do PIO writes to the master's 3D block reach the slaves?
    - IO-register snoop is proven. `lfbMemoryConfig` is written to the master only (`GL5/minihwc/minihwc.c:5366-5372`) and reads the same on all four chips.
    - Slave CMDFIFO setup can only come from snoop. `hwcInitFifo` writes the master only (`minihwc.c:2864-2898`), after the request (`gsst.c:2371-2488`).
    - So the CMDFIFO transport (T-B, G47) is the proven shape and should come first.

---

## 1. Q1 - what the enable writes and what the disable restores, per register and per chip

### 1.1 How the kernel touches the chips

The sequence is plain C running over an accessor table, `vcr_sli_io` (`include/vcr_sli.h:60-76`). The miniport fills that table (`miniport/vcrmp_multi.c:42-115`, `make_io` at :115):

- **Config space:** `k_cfg_rd` / `k_cfg_wr` (`vcrmp_multi.c:42`, `:50`). The master goes through the HAL, the slaves by raw 0xCF8 cycles.
- **IO, CMD, 2D and 3D registers:** each chip's own kernel mapping of its memBase0 register windows (`VCR_MMIO_MAP_LEN` 0x400000, `vcrmp.h:108`).
- **VGA:** all four chips share ONE I/O BAR (0xC000 in every golden). The sequence turns I/O decode on for one chip at a time, master off first (`vcrmp_sli.c:234-255`).
- **Logging:** every step is logged by `k_log` (`vcrmp_multi.c:97-108`). It also records each chip's `pciInit0` as written (`sli_pci0[]`, used only by the AA readback, `vcrmp_multi.c:329`). With `Diag\SliPersistAll` every step is a flushed phase (`vcrmp_multi.c:365`).

### 1.2 Boot: placing the slaves (once, never undone)

`VcrMultiInit` (`vcrmp_multi.c:148`) runs `vcr_sli_map_slaves` (`vcrmp_sli.c:264-372`):

| step | chip 0 | chips 1-3 | line |
|---|---|---|---|
| master decode narrowed: memBase0 32 MB, memBase1 2x memory, I/O 256 B | `cfgPciDecode` | - | `:296-298`, `:317-319` |
| BASE_ADDR_WRITES on | - | `cfgInitEnable` | `:328-330` |
| decode plus snoop sizes | - | `cfgPciDecode` | `:335-339` |
| BARs (see note) | - | BAR0, BAR1, I/O BAR | `:321-326`, `:342-344` |
| memory decode on, I/O decode off | - | command | `:347-351` |
| BASE_ADDR_WRITES off, then read back (`W_READBACK` on a mismatch) | - | | `:354-364` |

BAR rule: BAR0 = master BAR0 + 32 MB x c. BAR1 = master BAR1 + memBase1 size, the same for every slave ("All slaves share the same memBase1"). The I/O BAR equals the master's.

Golden result:

- chip 0: BAR0 0xD0000000, BAR1 0xC0000000, cmd 0x0003;
- chips 1-3: BAR0 0xD2000000, 0xD4000000 and 0xD6000000; BAR1 0xC4000000 each; I/O 0xC000; cmd 0x0002.

Glide is then told `nchips = glide_chips` (`vcrmp_map.c:147-178`). Nothing ever removes the placement: the disable touches no BAR (`vcrmp_sli.c:1173-1209`).

Between sessions the slaves idle. Their syncs are tristated, and every mode set with no SLI session re-checks that (`vcrmp_hw.c:862-882`). The slaves keep their boot core clock (50.1 MHz) and reset DRAM timings until the first enable copies the master's (`miniport/vcrmp_clock.c:75-96`).

### 1.3 The enable, in the order it runs

`vcr_sli_set_ex` (`vcrmp_sli.c:1551-1622`) validates the request first (§4.2). It then runs `sli_enable` (`:1106-1166`), which never stops partway: each step ORs a warning bit into the result.

**Step 1. 6000 clock** (`:1117-1125`; `vcrmp_multi.c:132`; `vcrmp_clock.c:39-73`; `include/vcr_ics307.h:1-20, 49-57`)
- Runs when the board really has 4 chips (`real_chips()`, `:189`), whatever `dwChips` the request asks for.
- Chip 0: programs the HiNT bridge GPIO 0xC4 serially, which sets the ICS307 to the master's pixel clock / 4. The GPIO register reads 0x00111101 before and 0x00222201 after.
- Chips 1-3: nothing.

**Step 2. `init_slave`, per slave** (`:429-473`)
- Chip 0: `miscInit0` is written without byte swizzle (`:441-443`).
- Chips 1-3:
  - copy core clock `pllCtrl1`, `dramInit0`, `dramInit1` and `pciInit0` from the master (`:422-427`, `:437-439`);
  - `miscInit0` (`:441-443`);
  - `miscInit1`, keeping the slave's straps (`:447-450`);
  - `tmuGbeInit` (`:451-452`);
  - `dramData` 0x37 and `dramCommand` 0x10D (`:455-456`);
  - **full engine reset**: command stream, GRX, FBI FIFO, video, 2D, memory timing and VGA timing pulsed for 10 us (`:374-389`);
  - VGA init (`:392-420`);
  - I/O decode is switched to the slave around these writes and back to the master after them (`:459-465`).

**Step 3. `build_mode`** (`:1132`, `:512-529`)
- Chip 0: read the master's current CRTC (x16), misc, SR01, `pllCtrl0` and `dacMode`.
- Chips 1-3: nothing.

**Step 4. `set_mode_slave` + `copy_video`, per slave** (`:1135-1140`, `:531-620`)
- Chip 0: `vidProcCfg` is rewritten with the video processor off, then on (`:601-606`).
- Chips 1-3:
  - VGA misc, CRTC (unlock, program, CR17), `pllCtrl0`, `dacMode`, `vidProcCfg` 1x/2x, SR01/SR00, `vgaInit0` EXTSHIFTOUT, ATTR (`:531-584`);
  - copied from the master: `vidScreenSize`, overlay start/end coordinates, `dudxOffsetSrcWidth`, `desktopOverlayStride`, `dudx`, `vidMaxRGBDelta`, `vidDesktopStartAddr` (`:588-597`);
  - `vidPixelBufThold` 0x10410 (`:614-619`);
  - **no** overlay start address: "done as part of the 3D init stuff" (`:607-608`).

**Step 5. `config_chip`, every chip** (`:1143-1144`, `:893-1080`)
- Both chip 0 and chips 1-3:
  - `pciInit0`: READ_WS and WRITE_WS on; retry interval and FORCE_FB_HIGH off (`:904-906`);
  - `tmuGbeInit`: AA clock delay 2, inverted (`:907-909`);
  - `cfgSliLfbCtrl` (`:943` onward);
  - video mux (`:1045`, analog 4-way branch `:720-730`).
- Chip 0 only:
  - `cfgInitEnable` SWAP_MASTER + SWAPBUFFER_ALGORITHM (`:912-918`) + ADDRESS_SNOOP (`:921-925`);
  - VIDPLL_SEL, the "Special Case 4 way where master also needs to sync from slave" (D:1465-1471, `:1074-1078`).
- Chips 1-3 only:
  - swap-slave bits (`:912-918`);
  - MB0 + MB1 snoop enable, ADDRESS_SNOOP_SLAVE, MB0 snoop address = master BAR0 >> 22, QUICK_SAMPLING, INIT_REGISTER_SNOOP (`:926-935`);
  - `cfgPciDecode` MB1 snoop address = master BAR1 >> 22 (`:937-941`);
  - `cfgSliAAMisc` vsync offset 39 px (`:1023-1042`);
  - VIDPLL_SEL and `miscInit1` POWERDOWN_DAC (`:1066-1073`).

**Step 6. `sliCtrl`, per chip, by PIO into each chip's own 3D window** (`:1146-1153`; value from `vcr_sli_slictrl`, `:1084-1104`)
- The master is written first. "Once snooping is on, a write to the master's memBase0 also lands on every slave, so a slave's own value must come after it."
- The slaves follow.

Glide then continues on its own side, outside the kernel. Its init order is `hwcAllocBuffers`, then `hwcInitVideo` (mode set plus the SLI request), then `hwcInitFifo` (`gsst.c:2341`, `:2371-2378`, `:2488`):

- **Master `lfbMemoryConfig`** (`minihwc.c:5366-5372`). Next comes `vidMaxRGBDelta`, with 3dfx's comment "This will automagically get broadcast to all chips" (`:5374-5377`).
- **`hwcInitFifo`**, master `cmdFifo0` registers only (`minihwc.c:2864-2898`).
- **Per-chip `sliCtrl` again**, in its command FIFO behind `chipMask` (`gsst.c:4067-4132`). With a lower-left Y origin it also reverses the compare masks (`gsst.c:4104-4109`). The kernel never swaps the Y origin (`vcrmp_sli.c:1082-1083`).

### 1.4 The resulting state on each chip (goldens)

**Config space at 640x480.** Ours and AmigaMerlin's are identical on every row (`KMD/README.md:355-362`, `sli_compare.py`).

| register | chip 0 | chip 1 | chip 2 | chip 3 |
|---|---|---|---|---|
| command | 0x0003 | 0x0002 | 0x0002 | 0x0002 |
| BAR0 / BAR1 | D0000000 / C0000000 | D2000000 / C4000000 | D4000000 / C4000000 | D6000000 / C4000000 |
| I/O BAR | C000 | C000 | C000 | C000 |
| 0x40 cfgInitEnable | 06000B01 | 4BA07B01 | 4BA07B01 | 4BA07B01 |
| 0x48 cfgPciDecode | 00000045 | 0C011445 | 0C011445 | 0C011445 |
| 0x80 cfgVideoCtrl0 | 00000801 | 00000803 | 00000803 | 00000803 |
| 0x84 cfgVideoCtrl1 | 00180018 | 08180818 | 10181018 | 18181818 |
| 0x88 cfgVideoCtrl2 | 0000FF00 | 0000FF00 | 0000FF00 | 0000FF00 |
| 0x8C cfgSliLfbCtrl | 1E070018 | 1E070818 | 1E071018 | 1E071818 |
| 0x90 / 0x94 (AA LFB, AA depth aperture) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| 0xAC cfgSliAAMisc | 00000800 | 00000827 | 00000827 | 00000827 |
| bridge 0xC4 | 00222201 | | | |

**IO registers at 640x480.** Where AmigaMerlin's column says "same", its value matches ours on all four chips.

| register | ours, chip 0 | ours, chips 1-3 | AmigaMerlin |
|---|---|---|---|
| pciInit0 | 01841328 | 01841328 | 01841B28. Bit 11: "the vendor turns the chips' I/O decode off; our VGA access needs the I/O BAR" (`README.md:358-361`). |
| lfbMemoryConfig | 00147F0E | 00147F0E | same |
| miscInit0 | 077C0000 | 077C0000 | slaves 0. Deliberate: "dos_mode.c copies the master's; the vendor leaves 0". |
| miscInit1 | 26008001 | 26008101 / 36008101 / 36008101 | same. Bit 8 = slave DAC powered down; the slave straps differ. |
| tmuGbeInit | 00500FF0 | 00500FF0 | same |
| vgaInit0 | 1140 | 1340 | same |
| pllCtrl0 / pllCtrl1 | 560F / E721 | 560F / E721 | same at 640 |
| dacMode | 0 | 0 | same |
| vidProcCfg | 026C0101 | 026C0101 | 036C0101 (bit 24, desktop-tiled, also set; the desktop is off either way) |
| vidPixelBufThold | 20820 | 10410 | same |
| vidScreenSize | 001E0280 | 001E0280 | same |
| vidDesktopStartAddr | 01ED4000 | 01ED4000 | 01EC0000 |
| desktopOverlayStride | 00140014 | 00140014 | same |
| overlay start (sampled) | 01F0E000 | 01F0E000 x3 | 01F0E000 / 01F5E000 / 01F0E000 / 01F5E000 |

**1600x1200 (ours-1600 against AM-1600).**

- `cfgVideoCtrl1`: 000C000C, 040C040C, 080C080C, 0C0C0C0C.
- `cfgSliLfbCtrl`: 1E03000C, 1E03040C, 1E03080C, 1E030C0C. The band is 4 lines.
- `lfbMemoryConfig` 00327A22 and `miscInit0` 12BC0000 on all four chips.
- `pllCtrl0`: ours 5005, AmigaMerlin AD19. That is the refresh difference (`README.md:369-372`).
- Desktop start 018AD000, stride 00320032.
- Sampled overlay start:
  - ours: 01A22000, 01A22000, 01C16000, 01C16000;
  - AmigaMerlin: 01A22000, 01C16000, 01A22000, 01A22000.

### 1.5 Decoding the SLI words (640x480: n = 4, band 8, lb = 3)

**Field layouts** (`include/vcr_sli.h:270-386`):

| register | fields |
|---|---|
| `cfgSliLfbCtrl` | render mask (bits 0-7), compare mask (8-15), scan mask (16-23), log2 chips (24-25), CPU_WRITE_EN (26), DISPATCH_WRITE_EN (27), READ_EN (28) |
| `sliCtrl` (3D) | render, compare and scan masks in the same places, log2 chips at 24, ENABLE at 26 |
| `cfgVideoCtrl1` | render fetch, compare fetch, render CRT, compare CRT |

**Values:**

- **`cfgSliLfbCtrl`** = 0x18 (render, 3<<3) | (8c << 8) (compare) | 7 << 16 (scan) | 2 << 24 | 0x1C000000. That gives 0x1E07cc18, where cc = 00, 08, 10, 18 for chips 0-3.
- **`sliCtrl`** is never read back, because 3D registers do not return written values. `G51.md:711-713`: the readback gives 0x280/0x1E0, the mode. Computed instead:
  - chip c = 0x06070018 + c x 0x800 at 640x480;
  - chip c = 0x0603000C + c x 0x400 at 1600x1200.
- **`cfgVideoCtrl1`** = 0x18 | (8c << 8) | 0x18 << 16 | (8c << 24). Every chip fetches and drives only its own lines.
- **`cfgVideoCtrl0`**:
  - master 0x801 = ENHANCED_VIDEO_EN | VIDPLL_SEL;
  - slaves 0x803 = the same plus ENHANCED_VIDEO_SLV;
  - both mux fields are 0 (PIPE/PIPE, every chip outputs its own pipe), divide by 1 (`vcr_sli.h:340-355`).
- **`cfgVideoCtrl2`** 0xFF00: the AA-FIFO compare mask is 0xFF, which never matches. No AA path is used.
- **`cfgInitEnable`** is stored << 8 (`vcr_sli.h:270-287`):
  - master 0x06000B: HW_INIT_WRITES, PCI_FIFO_WRITES, ADDRESS_SNOOP, SWAPBUFFER_ALGORITHM, SWAP_MASTER;
  - slave 0x4BA07B: HW_INIT_WRITES, PCI_FIFO_WRITES, ADDRESS_SNOOP, MEMBASE0_SNOOP_EN, MEMBASE1_SNOOP_EN, ADDRESS_SNOOP_SLAVE, MB0 snoop field 0x340 (x 4 MB = 0xD0000000, the master's BAR0), SWAPBUFFER_ALGORITHM, QUICK_SAMPLING, INIT_REGISTER_SNOOP. BASE_ADDR_WRITES is off.
- **Slave `cfgPciDecode`** 0x0C011445 (`vcr_sli.h:289-296`): MB0 snoop size code 5, MB1 snoop size code 4, MB1 snoop field 0x300 (x 4 MB = 0xC0000000, the master's BAR1).
- **Slave `cfgSliAAMisc`** 0x827: the vsync offset is 0x27, i.e. 4 characters plus 7 pixels = 39 px. On the vintage stack 31 px (0x81F) hard-froze the box (`R3D/V56K-SLI-FINDINGS.md:1543`).
- **`vidProcCfg`** 0x026C0101 (`include/vcr_regs.h:129-148`): video processor on, overlay on, overlay tiled (bit 25), desktop format RGB32, desktop off (bit 7 clear).
- **`lfbMemoryConfig`** 0x00147F0E on all chips: tile begin page 0x1F0E = 0x01F0E000, the same address every overlay scans out. Lines are 8 KB apart. The tile stride is 20 tiles, so these captures ran 32 bpp.

### 1.6 The disable: what it writes

`VcrSliOff` (`vcrmp_multi.c:233-252`) calls `sli_disable` (`vcrmp_multi.c:223-231`). That sends a zeroed request with `dwChips = n` through `vcr_sli_set_ex`, which goes straight to `sli_disable` (`vcrmp_sli.c:1574-1575`, `:1211-1231`) and then to `sli_disable_video` (`:1173-1209`).

| register | chip 0 | chips 1-3 |
|---|---|---|
| `sliCtrl` (3D, PIO, bounded wait) | 0, written while snooping is still on | 0 |
| `aaCtrl` | 0 only with `Diag\SliOffAaCtrl` (`vcrmp_multi.c:365-366`) | same |
| `cfgInitEnable` | snoop and swap bits cleared | same |
| `cfgSliLfbCtrl`, `cfgAALfbCtrl` | 0 | 0 |
| `cfgSliAAMisc` | vsync offset and slave-wait fields cleared, bit 11 kept | same |
| `cfgVideoCtrl0` | 0 | 0x03000000 (DAC H and V syncs tristated) |
| `cfgVideoCtrl1`, `cfgVideoCtrl2`, AA depth aperture | 0 | 0 |
| `dacMode` | - | DPMS syncs off |
| `vidProcCfg` | - | video processor off |

`VcrSliOff` then clears `sli_chips`, `sli_active` and `Diag\SliAALive` (`vcrmp_multi.c:240-250`).

### 1.7 What the disable leaves behind

- **The placement**: BARs, decode and command. Permanent by design.
- **`tmuGbeInit` 0x00500FF0 on every chip.** ours-off, the single-chip build, read 0x00000FF0.
- **Slave state.** The slaves keep `miscInit1` POWERDOWN_DAC, `pllCtrl0` (the mode's pixel clock), and the `pllCtrl1` and DRAM timings copied from the master. They are idle, with the video processor off and syncs tristated. In AM-off the vendor's slaves show the DAC powered up, `pllCtrl0` 0x0C01, `dacMode` 0x0A and `vidProcCfg` 0.
- **The ICS307 keeps running.** The bridge GPIO stays 0x00222201. Clearing `cfgVideoCtrl0` takes the master off it (VIDPLL_SEL).
  - The bugcheck path exists because a bugcheck *during* SLI leaves the master on the external synthesizer (`R3D/FINDINGS.md:1310-1314`).
- **`pciInit0` READ_WS and WRITE_WS.** Harmless: ours-off already read 0x01841320 on the master.
- **The slaves' `lfbMemoryConfig` and `miscInit0`, whatever was snooped during the session.** The mode set that follows rewrites chip 0's only:
  - `voodoo_program`, `vcrmp_hw.c:741`, `:798-799`;
  - chip 0's linear `lfbMemoryConfig` is `Diag\LfbMemoryConfig`, default 0x01803FFF (`vcrmp_hw.c:545`).
  - G51's test list already names this ("Old-buggy: the slaves keep TileCompare bit 15", `G51.md:656-657`).
- **The master's video.** Only the mode set that follows a teardown rewrites it (`vcrmp_hw.c:741-800`).

### 1.8 Who runs the disable

| trigger | path | lines |
|---|---|---|
| Glide closes | SLI_AA_REQUEST with sli = aa = 0 → `VcrSliOff("Glide asked")` | `GL5/minihwc/minihwc.c:6024-6059`; `vcrmp_multi.c:389-394` |
| Glide releases | HWCRLSEXCLUSIVE → RESTORE_MODE → `VcrHwRestoreMode` → `VcrHwSetMode` → `VcrSliOff("mode set")` | `display/vcrdd_escape.c:136-203` (`:166`); `vcrmp.c:869-871`; `vcrmp_hw.c:910-917`, `:861` |
| any mode set | SET_CURRENT_MODE → `VcrHwSetMode`. The code comment says "this is also the teardown of a Glide client that died with SLI on". | `vcrmp.c:684-689`; `vcrmp_hw.c:858-861` |
| display taken away (DOS box, lock, session switch) | `DrvAssertMode(FALSE)` → RESET_DEVICE → `VcrSliOff("display reset")` | `display/vcrdd.c:570-632` (`:629`); `vcrmp.c:690-708` (`:706`) |
| a second enable while one is live | `VcrSliOff("re-enable")` first | `vcrmp_multi.c:403-405` |
| bugcheck or `HwResetHw` | the video half only | `vcrmp.c:311-317` → `vcrmp_hw.c:1029` → `:994-1028` → `vcrmp_sli.c:1251-1261` |
| boot after an AA freeze | disarms AA in the registry; touches no SLI register | `vcrmp_multi.c:442-462` |

`sli_video_reset` judges by the hardware, not by bookkeeping. It acts when the master's `cfgVideoCtrl0 != 0` or `sli_chips` is set (`vcrmp_hw.c:994-1028`).

---

## 2. Q2 - framebuffer layout, scanout, and the GDI primary

### 2.1 Band height

- **The kernel takes the band from the request.** It accepts 2..128 lines, powers of two only (`log2_lines`, `vcrmp_sli.c:632-639`; refusal at `:1597-1598`).
- **Glide's rule** (`GL5/glide3/src/gsst.c:1684-1689`):
  1. The default is 2^5 = 32 lines at 768 lines and above, otherwise 2^4 = 16.
  2. That is then clamped to the largest power of two dividing `height / chips` (`gsst.c:2203-2246`, compiled into `GLIDE_INIT_HWC`/Napalm builds), unless `sliBandHeightForce` is set (env/registry override, `gsst.c:1693-1703`).
  3. Glide sends the result as `dwsli_nlines = h3sliBandHeight` (`gsst.c:2336`).
- **The vendor's D3D** uses 16 lines below 768 and 32 from 768 up, with a registry override of 2..128 (`G51.md:135-136`).

| mode | rows per chip (h/4) | Glide band | vendor D3D band | rows / vendor band |
|---|---|---|---|---|
| 640x480 | 120 | 8 | 16 | 7.5 |
| 800x600 | 150 | 2 | 16 | 9.4 |
| 1024x768 | 192 | 32 | 32 | 6 |
| 1280x960 | 240 | 16 | 32 | 7.5 |
| 1280x1024 | 256 | 32 | 32 | 8 |
| 1600x1200 | 300 | 4 | 32 | 9.4 |

Glide's bands ran Quake II in 4-chip SLI at every mode in this table except 1280x1024 (`G51.md:166-180`). The vendor's bands do not divide h/4 at four of these modes. The vendor sizes a packed `dwMaxHeight` (`G51.md:135-136`), which implies padding (inferred).

On the vintage stack, forcing band 16 at 640x480 4-way rebooted the box (`R3D/V56K-SLI-FINDINGS.md:1506`). G51 therefore follows Glide's bands (`G51.md:864-866`).

### 2.2 Line ownership and storage

- **Ownership.** Chip c renders, stores, scans out and answers LFB accesses for frame line y when `(y & ((n-1) << lb)) == (c << lb)`, i.e. `((y >> lb) & 3) == c`. This follows from the render and compare masks above, which are the same in `sliCtrl`, `cfgSliLfbCtrl` and `cfgVideoCtrl1`.
- **Storage.** Each chip stores only its own rows. Glide sizes every SLI buffer at `chipScreenHeight = height / sliCount`, rounded up to whole bands (`gsst.c:2236-2246`).
- **Offsets.** Every chip holds each buffer at the same offset: one allocation, snooped (§3.2). The overlay start, tile begin and desktop start are identical on all four chips in ours-640.
- **The LFB aperture** lies above `lfbMemoryConfig`'s tile begin page in memBase1. With READ_EN each chip answers its own bands, so the master's aperture presents the whole 4-chip frame. "A buffer's aperture line is its chip-local line << log2(units)" (`README.md:157`; `minihwc.c:6816-6866` `hwcBufferLfbAddr`).
- **Glide's lfbMemoryConfig.** Glide sets the tile begin at its first colour buffer and uses TileCompare = 0 (`minihwc.c:5104-5116`; `G51.md:184-185`).

### 2.3 Scanout and the merge

- **Every chip runs its own video processor and overlay**, with the desktop layer off (`vidProcCfg` 0x026C0101 on all four).
  - Each chip scans the same tiled buffer address.
  - Its fetch masks make it read only its own lines; its CRT masks make it drive only those lines (`cfgVideoCtrl1`).
- **Clocking.** "The slaves' video PLL follows the master's sync clock, the V5 6000's external clock is set, the video is re-muxed" (`tools/vcr_sliaa.h:18-21`).
  - The master also selects the external clock: VIDPLL_SEL in 4-way (`vcrmp_sli.c:1074-1078`).
  - The slaves: VIDPLL_SEL plus SLV (`:1066-1073`).
  - The vsync offset of 39 px aligns the slaves' timing (`:1023-1042`).
- **DACs.** The slaves' DACs are powered down (`miscInit1` bit 8, `:1066-1073`), yet the request comment calls 4-way analog "video merged in the DACs" (`include/vcr_sli.h:88`). How the slaves' lines reach the connector is not explained in any source read (open question).
- **On-monitor result.** AmigaMerlin's 4-way shows no skew; the skew seen earlier was the vintage driver's defect (`R3D/FINDINGS.md:3136-3150`). No on-monitor verdict for *our* kernel was found. A case-insensitive search of `docs/v56k-benchmark-plan.md` and `voodoo-cleanroom/README.md` found none, and every proof of ours is an LFB readback, which cannot show skew.

### 2.4 Where the GDI primary lives

- **The desktop sits at the top of each chip's memory** (`include/vcr_modes.h:103-108`; computed at mode set, `vcrmp_hw.c:886-888`; written to chip 0 only, `vcrmp_hw.c:793`).
  - In ours-640: 0x01ED4000 = 32 MB - 640x480x4.
  - In ours-1600: 0x018AD000 = 32 MB - 1600x1200x4.
- **What the display driver maps.**
  - `MAP_VIDEO_MEMORY`: chip 0's memBase1 for one chip's memory, frame buffer at `desktop_offset` (`vcrmp.c:709-726`).
  - DirectDraw process views are capped at one chip's memory (`vcrmp_dd.c:24-52`, `:36`).
- **Glide owns the bottom of memory:** "its command FIFO spans 96 KB .. ~1116 KB" (`vcr_modes.h:103-108`).
- **Glide's colour buffers sit at the top too, overlapping the desktop.**
  - The front buffer and tile begin are at 0x01F0E000, inside the 640x480 desktop range 0x01ED4000-0x02000000.
  - The second buffer, seen in AmigaMerlin's sample, is at 0x01F5E000.
  - So a Glide session overwrites the desktop's memory on every chip it uses (inferred from the addresses). Under snoop, that is all four.

### 2.5 2D, GDI, DirectDraw and D3D during a Glide SLI session

- **Every hardware path in vcrdd is gated on `!exclusive_pid`.** Glide sets it with HWCSETEXCLUSIVE after draining the 2D engine (`display/vcrdd_escape.c:128-134`). The gates:
  - 2D: `usable()` (`vcrdd_2d.c:172-175`);
  - GDI punts: `vcrdd_punt.c:60, 99, 192, 512, 611, 637`;
  - DirectDraw blits: `vcrdd_ddraw.c:416`;
  - D3D `drawable`: `vcrdd_d3d.c:1906, 2018, 2047`;
  - the hardware pointer: `vcrdd_pointer.c:32, 70`.
- So nothing of ours drives the chip during SLI.
- **Inferred:** whatever GDI still draws goes through its software path into chip 0's desktop memory, via the master's memBase1. Under SLI those writes are snooped by the slaves, and the part above the tile begin page is band-filtered. They are invisible (the desktop layer is off), but they land in Glide's buffers.
- **The 2D engine is not band-aware.** It has no SLI masks in any source read, so it draws in each chip's local coordinates (inferred).
- **This is why G51 plans the following:**
  - demote, or route through the aperture, any Blt/Lock on chain surfaces (`G51.md:466-492`);
  - keep the desktop below the tile-compare split (E4, `G51.md:729-736`).

---

## 3. Q3 - how commands reach all four chips

### 3.1 Register and memory windows

| who | what is mapped | lines |
|---|---|---|
| kernel (SLI sequence) | each chip's own memBase0 register windows (IO, CMD, 2D, 3D) plus config space | `vcrmp_multi.c:42-115`; `vcrmp.h:108` |
| Glide process | chip 0's memBase0 and LFB, plus four 4 KB pages per slave (IO, CMD/AGP, 2D, 3D) | `vcrmp_map.c:147-178` (slave pages `:162-174`) |
| how Glide gets them | `GETLINEARADDR` and `GET_SLAVE_REGS` escapes | `display/vcrdd_escape.c:103-126`; Glide's slave pointers `gsst.c:2308-2320`, bases `minihwc.c:2269-2291` |
| vcrdd (display DLL) | **chip 0 only**: 10 MB of memBase0, i.e. registers plus the texture port at 0x600000 and TMU1 at 0x800000; system space only, and a request to map into a process is refused | `vcrmp.c:733-760`; `vcrmp.h:109-110` |

### 3.2 Snoop: what is replicated, and what is proven

With the slave bits of §1.5, a slave captures any write addressed to the master's memBase0 (0xD0000000, 32 MB) or memBase1 (0xC0000000, 64 MB) and applies it to itself. The master runs ADDRESS_SNOOP plus the swap-master bits.

| traffic | replicated? | evidence |
|---|---|---|
| IO registers (memBase0 + 0) | **yes, proven** | `lfbMemoryConfig` 0x00147F0E on all four chips (ours-640), but Glide writes only the master's (`minihwc.c:5366-5372`), and neither kernel copy list contains it (`vcrmp_sli.c:422-427`, `:588-597`). 3dfx's comment on `vidMaxRGBDelta`: "automagically get broadcast to all chips" (`minihwc.c:5374`). |
| CMD/AGP block (memBase0 + 0x80000) | **yes, inferred strongly** | `hwcInitFifo` stores `cmdFifo0` base, read pointer and thresholds on the master only (`minihwc.c:2864-2898`), and does so after the SLI request (`gsst.c:2371-2378` before `:2488`). Yet every slave executes the stream and has its own `cmdFifo0.readPtrL`, which Glide reads (`GL5/glide3/src/fifo.c:1333-1350`). |
| memBase1 (frame-buffer memory, linear) | **yes, proven** | The CMDFIFO lives there and every chip renders from it (fill 1124.6 Mpix/s on 4 chips). |
| 3D block (memBase0 + 0x200000) by PIO | **unproven** | 3D registers do not read back (`G51.md:711-713`), and SPEC L5426 says no (`G51.md:835-836`). The vendor's D3D (`VH5/DDFXNT.C:3161`) and the kernel's own ordering comment (`vcrmp_sli.c:1146-1148`) assume yes. E1 decides (`G51.md:694-716`). |
| 2D block by PIO | unproven | part of E1 |

### 3.3 The CMDFIFO

- **Location.** Glide places one command FIFO in the master's frame-buffer memory at offset 96 KB ("Get out of the way of VGA"). Its length is `MAXFIFOSIZE_16MB` (0xFF000); textures start right after it (`tramOffset`) (`minihwc.c:2554-2593`; `MAXFIFOSIZE` `:1043-1044`).
- **Replication.** The CPU writes it through the master's memBase1, so memBase1 snoop puts a copy at the same offset in every chip's memory. Each chip's command processor runs its own copy.
- **Room tracking is the master's only.**
  - The multi-chip read-pointer check is compiled out: `if (0 && gc->chipCount > 1)` (`fifo.c:1277`).
  - "KCD: I believe that swap commands are synchronized across chips, so it should be good enough to just track the master's read pointer." (`gglide.c:3142-3144`)
  - The vendor's D3D instead takes the minimum over chips (`G51.md:151`).
- **Idle and busy.** `_grSstStatus` ORs every slave's status into the master's (`gsst.c:3508-3534`).

### 3.4 Per-chip writes: `chipMask`

- **`chipMask`** is a 3D register. "A chip whose bit is clear ignores every 3D write and command after it" (`include/vcr_3dseq.h:216-218`). It is always taken by every chip.
- **Glide's per-chip `sliCtrl`.** Glide writes `_grChipMask(1<<chip)` and that chip's `sliCtrl` into the shared FIFO, then restores the mask (`gsst.c:4067-4132`). Other per-chip state is batched the same way (`gglide.c:5422-5626`).
- **The vendor's per-target rule** (`G51.md:137-140`):
  - per-chip `sliCtrl` for a tiled chain target;
  - `sliCtrl = 0` for any other target, so render-to-texture is drawn whole by every chip.

### 3.5 Textures

- **Glide downloads textures through the FIFO** as packet 5 writes (`GL5/glide3/src/gtexdl.c:1135-1250`), with `chipMask` = ALL around texture state (`GL5/glide3/src/gtex.c:1134-1141`, `:2419-2425`).
- **Result.** Every chip executes the download from its own FIFO copy and writes the texture at the same `tramOffset`, so textures are replicated. Usable texture memory is therefore one chip's worth (inferred from the mechanism).
- **The vendor's D3D** uses an "SLI extra linear heap" made possible by the tile-compare split (`G51.md:156-157`).
- **D3D textures today.** vcrdd's surfaces are reached through chip 0's memBase1 (`vcrmp_dd.c:24-52`).
  - A CPU write made *while SLI is live* lands in the master's memBase1. It is therefore snooped into every chip, linearly when below the tile begin page.
  - A texture uploaded *before* promotion exists on chip 0 only.
  - Both points are inferred from the snoop and aperture rules above.

### 3.6 LFB writes and reads

- **Writes to the tiled aperture.** A CPU write is seen by every chip (memBase1 snoop). Only the chip whose compare mask matches the line stores it: CPU_WRITE_EN plus the masks in `cfgSliLfbCtrl`. DISPATCH_WRITE_EN applies the same filter to LFB writes that arrive as commands (inferred from the bit name; `vcr_sli.h:299-305`).
- **Reads from the tiled aperture.** READ_EN makes the owning chip answer, so a master-aperture read returns the whole frame (`README.md:157`).
- **Outside the aperture.** A raw tile-offset read returns one chip's bands, and `fbshot` refuses it (`README.md:157`).

### 3.7 Swaps

- **Swap sync.** The master carries SWAP_MASTER and SWAPBUFFER_ALGORITHM; the slaves carry the swap-slave bits (`vcrmp_sli.c:912-918`).
- **Glide's buffer swaps** go in the stream (overlay address plus swap command), so every chip executes the swap from its own FIFO copy. The vendor's D3D does the same: `leftOverlayBuf` + `swapbufferCMD`, at most 6 pending, with the pending count read from the master (`G51.md:144-148`).
- **Sampled overlay starts differ between chips** within one capture, under both kernels (§1.4). Whether that is a sampling race (the reads are sequential) or chips swapping at different times is not established (open question).

---

## 4. Q4 - the request path, refusals, timeouts, client death and safety

### 4.1 The call chain

1. Glide `hwcInitVideo` (mode set) sends ExtEscape `HWCEXT_SLI_AA_REQUEST` (`minihwc.c:5262-5310`). Under our fork's SLIAA-GUARD a refusal fails Glide's open.
2. vcrdd `DrvEscape` handles it (`display/vcrdd_escape.c:229-255`). It runs on the app's thread, under win32k's display lock (`README.md:157`).
3. That calls `EngDeviceIoControl(IOCTL_VCR_SLI)` (`vcrmp.c:872-877`).
4. Then `VcrSliRequest` (`vcrmp_multi.c:340-436`).
5. Then `vcr_sli_set_ex` (`vcrmp_sli.c:1551-1622`).

`VcrSliRequest` answers `{result, sli_chips, clock_6k_hz}` (`vcrmp_multi.c:430-435`). vcrdd reports OK when the IOCTL succeeds and `result >= 0` (`vcrdd_escape.c:248`).

Before the request, the same Glide open has already done these:

- GETLINEARADDR, which maps the board into its process (`vcrdd_escape.c:103-115`);
- GET_SLAVE_REGS (`:116-126`);
- HWCSETEXCLUSIVE (`:128-134`).

`vcrctl sliaa` sends the identical escape (`tools/vcr_sliaa.h:11-16`).

### 4.2 Refusals (every one before the first write)

| check | where | result |
|---|---|---|
| request too short | `vcrmp_multi.c:353-354` | ERROR_INSUFFICIENT_BUFFER |
| the request is copied before the answer is zeroed: METHOD_BUFFERED shares one buffer, and zeroing first turned the first 4-chip enable into a disable | `vcrmp_multi.c:349-356` | - |
| AA while `Diag\SliAA` = 0, the kill switch | policy `vcrmp_multi.c:370-388`; `sli_aa_allowed` `:263-266` | EDENIED (-4) |
| a shape with no video-mux branch, e.g. {4,0,1,0,1}, which froze `.124` | policy, `include/vcr_sli.h:495-536`, and again at `vcrmp_sli.c:1601-1608` | EINVAL |
| vendor AA recipe with unusable memory info | `vcrmp_multi.c:370-388`; `vcrmp_sli.c:1611-1613` | EINVAL |
| not a VSA-100, n < 1, or n > `glide_chips` | `vcrmp_multi.c:395-401` | EINVAL |
| chips not 1, 2 or 4; chip 0 not a VSA-100; a slave absent | `vcrmp_sli.c:176-179`, `:1561-1569` | EINVAL / ENODEV |
| more than 8 samples; SLI on 1 chip; band not 2..128 and a power of two; AA bpp | `vcrmp_sli.c:1593-1600` | EINVAL |
| **not refused:** dwChips = 2 on the 4-chip board | `chips_ok` accepts 2 (`vcrmp_sli.c:176-179`); only n > `glide_chips` is refused (`vcrmp_multi.c:395-401`) | **accepted** |

The last row matters for D3D:

- The vendor's miniport refuses "fewer chips than the board has", because "Asking a 4-chip board for 2 chips ... wedged the machine hard" (`G51.md:159-160`).
- Under the vintage stack, `FX_GLIDE_NUM_CHIPS=2` killed `.124` until a power cycle (`R3D/V56K-SLI-FINDINGS.md:56-75`).
- Our Glide clamps that variable client-side (`minihwc.c:1080-1094`). Our kernel does not.
- 2-of-4 has never been tried on our kernel. Note that its 6000-clock step keys on the *real* chip count (`vcrmp_sli.c:1117-1119`).

### 4.3 Timeouts and partial failure

- **Every register wait is bounded**: 10000 polls x 1 us (`include/vcr_sli.h:122-125`; `wait_room`, `vcrmp_sli.c:207-219`).
- **A 3D write that finds no FIFO room is skipped**, with warning `W_TIMEOUT` (`write_3d`, `:222-232`). The original's CHECKFORROOM spins forever.
- **The enable never aborts midway.**
  - Warnings (`W_TIMEOUT`, `W_NOCLOCK`, `W_READBACK`) are ORed into a positive result (`vcrmp_sli.c:1106-1166`; `vcr_sli.h:100-121`).
  - The session is still recorded (`sli_chips = n`, `vcrmp_multi.c:408-410`), so teardown will run.
  - vcrdd tells the caller OK (`vcrdd_escape.c:248`). **A caller that needs a clean enable must check `result == 0` itself.**
- **Nothing bounds the whole sequence in time.** It is only the sum of bounded waits. With `SliPersistAll` a 4-chip enable is about 440 flushes of 15-30 ms (`README.md:101`).

### 4.4 Client death

- **No SLI teardown is tied to a process.**
  - `vcrmp_map.c` keys processes by (pid, EPROCESS, create time) and can test liveness (`vcr_proc_alive`, `:20-59`). It uses that only for mapping slots and the G01 FIFO guard (`VcrGlideLiveOwners`, `:209` onward).
  - `VcrSliOff`'s only callers are the mode set, the display reset, Glide's own requests and the re-enable (`vcrmp_hw.c:861`; `vcrmp.c:706`; `vcrmp_multi.c:393`, `:405`).
- **A killed fullscreen client** is normally followed by Windows restoring the desktop mode, which is a mode set and therefore a `VcrSliOff` (`vcrmp_hw.c:858-861`).
- **A killed owner in a session with no mode change stays the owner** "until the next mode change, lock or DOS switch". A non-owner's release is refused rather than allowed to mode-set under a live SLI stream (`vcrdd_escape.c:136-164`). `DrvAssertMode(TRUE)` clears a stale owner (`vcrdd.c:574-596`).

### 4.5 The safety net

- **The AA kill switch.** `Diag\SliAA` (`vcrmp_multi.c:263-271`; `README.md:98-101`). Every AA shape tried on `.124` froze the PC until the 2026-09-30 READ_EN fix. Non-AA SLI (cfg 5) needs no switch.
- **The AA wedge marker.** `Diag\SliAALive` is flushed *before* Glide's next MMIO (`vcrmp_multi.c:411-419`). The next boot's `VcrSliAABootGuard` sees it after a freeze and disarms AA (`vcrmp_multi.c:442-462`; `include/vcr_aaguard.h:2-23`).
- **Refuse before writing** (§4.2), including the combo rule that blocks the shape which froze `.124` under both kernels (`vcrmp_sli.c:1601-1606`).
- **Bounded waits** and **flushed phases.** Refusals are persisted phases (`vcrmp_multi.c:378`).
- **The bugcheck video reset** (`vcrmp_hw.c:994-1028`). **Slave-sync tristate repair** at every non-SLI mode set (`vcrmp_hw.c:862-882`).
- **The PCI_OP poke policy** for config writes from user mode (`vcrmp.c:495-580`). **BootAttempts**, the boot-loop breaker (`README.md:58-61`).
- **The tool gates.** `vcrctl sliaa` requires `--i-am-at-the-box` for every enable, is paced as a mode switch and runs under HWCSETEXCLUSIVE (`tools/vcr_sliaa.h:18-30`).

---

## 5. Q5 - what vcrdd lacks to put the board in SLI for a fullscreen-exclusive D3D app

### 5.1 Kernel services that are reusable as they stand

| service | lines | notes for D3D |
|---|---|---|
| slave placement and per-chip config/register access | `vcrmp_multi.c:148`; `vcrmp_sli.c:264-372` | placed at every boot; nothing to add |
| the enable/disable sequence and its validation | `vcrmp_sli.c:1551-1622`, `:1106-1231` | a D3D request equal to Glide's cfg-5 request writes the same sequence (the test G51 asks for, `G51.md:654-655`) |
| the IOCTL | `vcrmp.c:872-877` | vcrdd can issue it directly with `VcrIoctl`, as its escape handler already does (`vcrdd_escape.c:233-235`) |
| the 6000 external clock | `vcrmp_multi.c:132`; `vcrmp_clock.c:39-73` | follows the master's mode, so promote after the mode set |
| `VcrSliOff` at mode set, display reset and re-enable | `vcrmp_hw.c:861`; `vcrmp.c:706`; `vcrmp_multi.c:403-405` | alt-tab (`DrvAssertMode(FALSE)`) already tears SLI down |
| the bugcheck video reset, flushed phases, bounded waits | `vcrmp_hw.c:994-1028`; `vcrmp_sli.c:207-232` | unchanged |
| per-chip idle wait in the kernel | `VcrHwWaitIdle(x, chip, loops)`, `vcrmp_hw.c:155` | already takes a chip index |
| process liveness | `vcr_proc_alive`, `vcrmp_map.c:20-59` | the building block for an owner-death teardown |
| CLUT writes on chip 0 | `vcrmp_hw.c:642-652`, `:699-725` | presumably snooped (DAC registers live in the IO block); unverified for gamma (§6) |

### 5.2 Missing kernel pieces

1. **An SLI owner.**
   - The session state is `sli_chips`, `sli_active` and `sli_result`, with no owner (`vcrmp.h:176-181`).
   - `VcrSliRequest` accepts an enable or a disable from any caller (`vcrmp_multi.c:340-436`).
   - `SLI_AA_REQUEST` checks no `exclusive_pid` (`vcrdd_escape.c:229-255`).
   - A Glide or `vcrctl` request during a D3D session would tear D3D's SLI down and re-enable it ("re-enable", `vcrmp_multi.c:403-405`).
   - G51 plans "owner D3D" (`G51.md:493-543`).
2. **System-space slave register views for vcrdd.**
   - `QUERY_PUBLIC_ACCESS_RANGES` maps chip 0 only (`vcrmp.c:733-760`).
   - `MAP_GLIDE` maps into the *calling user process* only (`vcrmp_map.c:147-178`).
   - G51 proposes `IOCTL_VCR_SLI_REGS` (`G51.md:251-252`, `:533`).
3. **Restoring the slaves' `lfbMemoryConfig` and `miscInit0`** at the disable or the following mode set. Today only chip 0's are rewritten (`vcrmp_hw.c:798-799`; `G51.md:656-657`).
4. **Refusing dwChips < the board's chips** for an SLI or AA enable on the 6000 (§4.2), matching the vendor miniport.
5. **An owner-death teardown** for a session that ends with no mode change, using `vcr_proc_alive` (§4.4).
6. **An SLI-aware G01.**
   - The stale-FIFO guard returns `VCR_FG_SLI` while `sli_chips` is set, because "a master reset would reach the slaves" (`include/vcr_fifoguard.h:190-213`; read at `vcrmp_hw.c:271`, `:291`).
   - A D3D session that is itself in SLI needs that answer to name its own session, not refuse.

### 5.3 Missing display-driver pieces (vcrdd)

| need | how Glide or the vendor does it | vcrdd today | gap |
|---|---|---|---|
| when to promote | vendor: at creation of an exclusive, fullscreen, double- or triple-buffered primary chain, not half-mode (`G51.md:121-125`) | never | a promotion point after the fullscreen mode set (`G51.md:338-385`) |
| program the scanout first | Glide programs the master's video registers before the request, and the kernel copies them (`G51.md:181-183`; `vcrmp_sli.c:586-620`) | desktop layer, linear | overlay on and desktop off on the master *before* the IOCTL. After it, rely on IO snoop (proven for `lfbMemoryConfig`). |
| packed, tiled chain buffers | Glide: h/4-row tiled buffers at the top of memory, `lfbMemoryConfig` tile begin (`gsst.c:2236-2246`; `minihwc.c:5104-5116`, `:6731-6760`) | linear chip-0 surfaces | an SLI buffer allocator (`G51.md:270-309`), with the desktop kept outside the tile aperture (E4) |
| transport | one snooped CMDFIFO in master memBase1 | PIO into chip 0's 3D window (`display/vcrdd_3d.c:1-27`) | T-B (G47) first; T-A only if E1 passes (`G51.md:244-268`) |
| per-chip `sliCtrl` | behind `chipMask=1<<chip` per chain target, 0 for other targets | the G03 baseline writes `chipMask=ALL, sliCtrl=0` before every draw (`vcr_3dseq.h:213-261`), and its comment says "G51 MUST replace writes 1 and 2" (`:248-250`) | per-target per-chip `sliCtrl` |
| room and idle | min over chips (vendor), or OR of busy plus the master's read pointer (Glide) | chip 0's status only (`vcrdd_2d.c:111-152`) | all-chip room and idle, credit-based (`G51.md:249-256`) |
| state after promotion | vendor: context dirtied (`G51.md:126-133`); Glide: inits after the request | per-device state cache | the slaves were reset (`vcrmp_sli.c:374-389`): re-send every 3D state with `chipMask` = ALL |
| textures | replicated by FIFO packet 5, or the "SLI extra linear heap" | uploaded into chip 0's memory | re-upload or replicate textures that existed before promotion; new uploads must be replicated (FIFO, or snooped CPU writes below the tile begin) |
| clears | full clear with `sliCtrl=0` over the packed rows, fastfill, then per-chip `sliCtrl` (`G51.md:141-143`) | chip-0 fastfill | SLI clear path |
| flips | `leftOverlayBuf` + `swapbufferCMD` in the stream, at most 6 pending, master pending count (`G51.md:144-148`) | `IOCTL_VCR_DDFLIP` writes chip 0's desktop start (`vcrmp_dd.c:65-80`) | stream-ordered overlay swaps |
| vblank | master status | `IOCTL_VCR_VBLANK`, chip 0 (`vcrmp_dd.c:81-103`) | probably fine (the chips are locked to one clock, inferred); completion comes from the swap count |
| Lock, Blt and GetDC on chain surfaces | LFB aperture with READ_EN / CPU_WRITE_EN | 2D engine on chip 0 | aperture path or demotion (`G51.md:466-492`) |
| cursor and gamma | hidden while exclusive | `vcrdd_pointer.c:32, 70` gate on `exclusive_pid` only | hide while promoted; check that gamma is uniform across bands (`G51.md:842-846`) |
| demotion | `Exit_3DApplication` (`G51.md:134`) | - | at chain destroy, `DrvAssertMode(FALSE)` (already reaches `VcrSliOff`) and app exit, followed by a mode set or an explicit master-video restore |
| failure | Glide fails its open on a refusal | - | fall back to single chip on any result < 0. Treat > 0 (warnings) as suspect. Always send dwChips = 4. |

### 5.4 Promotion order this implies (inferred from the kernel order and the vendor's, `G51.md:126-133`)

1. Fullscreen mode set done; chain created.
2. Drain chip 0; turn the CMDFIFO off if one is running.
3. Master video: overlay on, desktop off, overlay registers for the chain's front buffer, `lfbMemoryConfig` tile begin at the chain.
4. `IOCTL_VCR_SLI` {4, sli 1, aa 0, high 0, analog 1, nlines per Glide's rule, swap algorithm 1}. Check `result == 0`.
5. Init the CMDFIFO on the master; the slaves follow by snoop, as under Glide.
6. Re-send all state (`chipMask` = ALL) and replicate the live textures.
7. Per-chip `sliCtrl` for chain targets.
8. Render; flip by stream swaps.
9. Demote: SLI-off IOCTL, restore the slaves' `lfbMemoryConfig`, restore the master's video (mode set).

---

## 6. Open questions

1. **E1.** Do PIO writes to the master's 3D and 2D blocks reach the slaves (`G51.md:694-716`, `:835-836`)? This decides whether T-A is possible at all. A related question: under PIO, does the master's PCI-FIFO free count say anything about the slaves' FIFOs?
2. **The slaves' CMDFIFO state during a Glide session.** Read each slave's `cmdFifo0` base and read pointer during a live session. That would turn "set up by snoop" from inferred into measured.
3. **Is tracking only the master's read pointer safe** (Glide, `gglide.c:3142-3144`)? Or must D3D take the minimum over chips, as the vendor does (`G51.md:151`)?
4. **How do the slaves' lines reach the monitor in 4-way analog** with their DACs powered down (`vcrmp_sli.c:1066-1073` against `include/vcr_sli.h:88`)? Is the gamma ramp uniform across bands (`G51.md:842-844`)?
5. **Why do the sampled overlay start addresses differ per chip** in one capture, under both kernels? A sampling race, or a real swap skew? No on-monitor skew verdict exists for our kernel; LFB readbacks cannot show one.
6. **Bands.** Are Glide's 2-line (800x600) and 4-line (1600x1200) bands efficient for D3D scenes compared with the vendor's 16/32 (`G51.md:849-850`)? The vendor's bands do not divide h/4 at 640, 800, 1280x960 or 1600.
7. **Does an enable on a 2-of-4 request wedge our kernel** as it did the vintage stack? Should it be refused (§4.2)?
8. **Residue after the disable.** Do the slave `lfbMemoryConfig` (tiled), `tmuGbeInit` 0x00500FF0, the slave DAC power-down and the live ICS307 matter for single-chip D3D after a Glide SLI session? (G03 and G01 cover 3D state, not these.)
9. **The slaves' `miscInit0`.** Ours copies the master's Y origin into the slaves; the vendor leaves 0 (`README.md:360-361`). This is irrelevant for D3D's upper-left origin, but it is a difference.
10. **The hardware cursor under SLI.** Chip 0's bands only? `G51.md:845-846`.
11. **E4.** Is the tile-compare translation relative to TileCtrl, and can linear surfaces live above it (`G51.md:729-736`, `:838-839`)?
12. **Which titles are fill-bound enough for SLI to pay (E2)?** Glide's fill scaled 3.4x (330.2 to 1124.6 Mpix/s), which bounds the gain on fill-bound frames. The D3D HAL's own single-chip transport is a separate limit (G47-G50).

---

## 7. Corrections to the record found while reading

- **Stale cites in `G51.md:189-197` (§1.4).**
  - `VcrSliOff` at mode set is now `vcrmp_hw.c:861` (G51 says `:674`).
  - At display reset it is now `vcrmp.c:706` (G51 says `:693`).
  - `sli_enable` ends at `vcrmp_sli.c:1166` (G51 says `:1168`).
- **The README's "Every chip draws its bands" luma is not per chip** (`README.md:363-365`). `evidence/sli_shots/q2_vcrkmd_cfg5_1024x768_16.json` records `nlines: 8` at 1024x768, a tool default (`tools/vcr_sliaa.h`; glidelab's `bands` assumes 8 unless `SSTH3_SLI_BAND_HEIGHT` is set, `tools/glidelab.c:1380-1384`). Glide's own rule gives 32 at 768 lines unless overridden. So the four luma values (13.2 / 13.5 / 13.8 / 13.9) are averages over 8-line stripes. The same goes for glidelab's `bad_per_chip`. What both prove is an intact gathered frame (0 bad lines, `evidence/glidelab/vcrkmd-paced-2.jsonl` line 9), not a per-chip attribution.
- **`ours-off` is not a current reference** (`sli_vcrkmd_cfg0_192.168.1.124.json`). It was taken at 01:46:22 and committed in `d9ada976` (01:57:53), before slave placement existed (`9837e880`, 02:53:17, "four chips"). Its slaves are unplaced. No golden of our current non-SLI state with placed slaves was found.
- **`fifo.c`'s dead multi-chip check is at `:1277`.**

---

## 8. Evidence index

- **Kernel**
  - `KMD/miniport/vcrmp_sli.c`, the whole sequence:
    - helpers `:158-255`; placement `:264-372`; `reset_all` `:374-389`; `init_slave` `:429-473`;
    - mode copy `:512-620`; band rule `:632-639`; mux `:641-730`; `config_chip` `:893-1080`; `slictrl` `:1084-1104`;
    - enable `:1106-1166`; disable `:1173-1231`; reset `:1251-1261`; `set_ex` `:1551-1622`.
  - `KMD/miniport/vcrmp_multi.c`: accessors `:42-115`, clock `:132`, init `:148`, `VcrSliOff` `:223-252`, AA switches `:263-338`, request `:340-436`, boot guard `:442-462`.
  - `KMD/miniport/vcrmp.c`: mode set `:684-689`, reset `:690-708`, LFB map `:709-726`, register map `:733-760`, restore `:869-871`, SLI `:872-877`.
  - `KMD/miniport/vcrmp_hw.c`: `voodoo_program` `:741-800`, `VcrHwSetMode` `:839-908` (`VcrSliOff` `:861`, tristate `:862-882`), restore `:910-917`, SLI video reset `:994-1028`.
  - `KMD/miniport/vcrmp_map.c:20-59, 147-178, 209`; `KMD/miniport/vcrmp_dd.c:24-103`; `KMD/miniport/vcrmp_clock.c:39-96`; `KMD/miniport/vcrmp.h:107-110, 176-186`.
  - `KMD/include/vcr_sli.h:60-125, 270-386, 495-536`; `vcr_regs.h:129-148`; `vcr_3dseq.h:202-262`; `vcr_fifoguard.h:190-213`; `vcr_modes.h:103-108`; `vcr_ics307.h:1-57`.
- **Display driver**
  - `KMD/display/vcrdd_escape.c:103-255`; `vcrdd.c:570-632`; `vcrdd_2d.c:111-175`; `vcrdd_3d.c:1-27`; the `exclusive_pid` gates listed in §2.5.
- **Tools**
  - `KMD/tools/vcr_sliaa.h:1-62`; `tools/glidelab.c:1378-1425`.
- **Glide**
  - `GL5/glide3/src/gsst.c:1684-1703, 2203-2246, 2308-2320, 2336-2378, 2488, 3508-3534, 4067-4157`.
  - `GL5/glide3/src/fifo.c:1277, 1333-1350`; `gglide.c:3142-3144, 5422-5626`; `gtexdl.c:1135-1250`; `gtex.c:1134-1141, 2419-2425`.
  - `GL5/minihwc/minihwc.c:1043-1044, 1080-1094, 2269-2291, 2554-2593, 2816-2898, 5104-5116, 5262-5310, 5366-5377, 6024-6059, 6731-6760, 6816-6866`.
- **Goldens**
  - `KMD/golden/sli_vcrkmd-sli_cfg5_192.168.1.124.json`, `sli_vcrkmd-sli_cfg5_1600_192.168.1.124.json`, `sli_amigamerlin-3.1-r11_cfg5_192.168.1.124.json`, `sli_amigamerlin-3.1-r11_cfg5_1600_192.168.1.124.json`, `sli_amigamerlin-3.1-r11_cfg0_192.168.1.124.json`, `sli_vcrkmd_cfg0_192.168.1.124.json`.
- **Measurements**
  - `KMD/evidence/glidelab/vcrkmd-paced-2.jsonl` (lines 1, 4, 7, 9); `KMD/evidence/sli_shots/q2_vcrkmd_cfg5_1024x768_16.json`; `KMD/README.md:347-372`.
- **Design and history**
  - `KMD/evidence/d3dplan_1112/designs/G51.md` (§1.2-1.4 `:119-199`, §3.2 `:244-268`, §3.3 `:270`, §3.9 `:466`, §3.10 `:493`, E1 `:694-716`, E4 `:729-736`, §10 `:832-855`, §11 `:857-870`).
  - `R3D/V56K-SLI-FINDINGS.md:56-75, 1495-1545`; `R3D/FINDINGS.md:1310-1314, 3136-3150`.
