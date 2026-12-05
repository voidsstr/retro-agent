# Direct3D on all four chips of the Voodoo 5 6000 (.124): what has been measured, what was designed, and the order to build it

2026-12-05. Clean-room lane: `voodoo-cleanroom/vcr-kmd`, our DX7-level Direct3D HAL in `vcrdd.dll`, over
`vcrmp.sys`.

This is a read-only synthesis. Nothing was run on the box to write it. Every number is quoted from the evidence
named beside it. "Inferred" marks a model, never a measurement.

Code lines were re-checked against this worktree's HEAD (`951e98e8`, which already contains the d3dsafe merge
`cebccb6e` and `2e73adc5`). The 11-12 designs cite the 11-12 tree, and several of their line numbers have moved
since. Section 3 gives today's numbers.

| alias | path |
|---|---|
| `KMD` | `/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench/voodoo-cleanroom/vcr-kmd` |
| `EV` | `KMD/evidence` |
| `DES` | `EV/d3dplan_1112/designs` (G46-G58 ...) |
| `REP` | `EV/d3dplan_1112/reports` (`perf.md`, `vendor.md`) |
| `PLAN` | `KMD/docs/d3d-plan.md` |
| `V56K` | `/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench/docs/v56k-benchmark-plan.md` |
| `GL5` | `/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench/voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5` (our h5 Glide) |
| `TL` | `/home/voidsstr/development/retro-agent/.claude/worktrees/tiledlab/voodoo-cleanroom/vcr-kmd` (branch `worktree-tiledlab`, `bbc33b02`, **not on master**) |
| `FIND` | `/home/voidsstr/development/retro-3dfx/FINDINGS.md` |

---

## 0. What this means for all-chip D3D

1. **D3D titles fall into two kinds, and the 11-12 designs only saw one.**
   - The DX5/DX6 titles are low-poly and **GPU-fill-bound on one chip**: System Shock 2 draws ~1,057 triangles a
     frame, Jedi Knight ~280. SS2's frame rate follows the core clock (fps x0.891 for clock x0.898), and a 33 %
     faster CPU moved it only 4.6 %.
   - UT2003 at 640x480 (18,586 HAL triangles a frame) is **transport-bound**.
2. **The largest single defect is fill per pixel, and 2PPC is not it.** On the same chip and the same kernel,
   Glide at ONE pixel a clock does texture + Z at **0.851 px/clk**; our HAL does **0.236** (3.6x). Flat fill is
   equal (0.999 against 0.955), so the gap grows with every memory stream a pixel adds
   (`EV/ss2_1204/INDEX.md:121-137`).
3. **The leading suspect is the buffer layout.** Glide renders into TILED colour and aux buffers
   (`GL5/glide3/src/gsst.c:2957`); the HAL renders into LINEAR ones (`KMD/include/vcr_3dseq.h:73-76`). The lab
   that A/Bs exactly this already exists (`TL`, `vcrctl lab set 1/3`) but **has never run on silicon**. It goes
   first.
4. **Tiled targets are not a separate project.** G51's stage S1 is the same work: a private tiled chain + Z,
   overlay scanout, `swapbufferCMD` flips and resolve-on-Lock, all on one chip (`DES/G51.md:41-52`, `:236-243`).
   It is also the prerequisite for SLI. **Move it from last place to third.**
5. **Two design predictions are wrong for these titles.**
   - G51's "SLI buys nothing today" (`DES/G51.md:29`) and G50's "640x480 titles probably hold 85 Hz"
     (`DES/G50.md:912`) do not hold: SS2 runs **39.5-45.4 fps at 640x480** and **21.8 at 1024x768**, and JK
     **22 fps**.
   - G50's 2PPC model started from a baseline about 4x too high: ~150 Mpix/s assumed for texture + Z, 39.4
     measured. Glide gains only **+5 %** for texture + Z from 2PPC.
6. **Expected effect of tiled targets on one chip** (inferred from Glide's 1PPC ratios, 2.1-3.6x): SS2 at
   1024x768x16 goes from ~46 ms to **~15-24 ms** a frame, and JK about the same.
   - With vsync at 100 Hz and a 2-buffer chain that shows as **33-50 fps**, not 100.
   - The 10 ms bucket also needs SLI and a thinner transport.
7. **4-chip SLI then divides raster time by ~3.4** (Glide: 330.2 to 1124.6 Mpix/s). First answer G51's
   experiment E1: are memBase0 writes snooped?
   - Yes: SLI on today's PIO path, with all-chip credit room checks (T-A).
   - No: SLI waits for the CMDFIFO (G47).
8. **Once fill shrinks, the PIO transport becomes the floor, even for SS2.** Today a triangle costs 27-45 uncached
   writes plus 3 status reads, 4.6-8.4 µs. For SS2's 1,057 triangles that is 4.9-8.9 ms a frame.
   - Do the cheap fixes first: G52 log gate, G48 credit room checks, G58 packed colour.
   - Then G49, G47 and G54 for UE2, Halo and 3DMark-style polygon loads. UT2003 model: 9.4 to 13-17 fps, then
     30-45 fps.
9. **At 32 bpp ("highest quality") the HAL runs at 0.53x its 16 bpp rate**, and 2PPC does not apply there.
   Only tiled targets and SLI move it.
   - None of the performance switches exists in code on any branch: D3DStats, D3DFastSetup, D3D2ppc, D3DSli,
     D3DCmdFifo, D3DHwSwap, LogGate.
   - So every gain below is a model until it is built and measured.
10. **Order:**
    1. Baseline plus the tiled-lab A/B.
    2. G52 + G48 + G58.
    3. G51 S1: a tiled chain on one chip.
    4. E1.
    5. G51 S2: 4 chips.
    6. G50 (2PPC, 16 bpp single-stage).
    7. G49 + G53 + G47 + G54.

    Each step is gated by the d3dprobe correctness matrix, a fill or setup number, and an in-game fps from the
    ring. One Diag change per clean boot.

---

## 1. The conditions behind the numbers (they differ by date; record them with every row)

| when | driver (md5) | Diag | CPU | desktop | evidence |
|---|---|---|---|---|---|
| 2026-11-12/13 (UT2003, UT2004, Halo) | vcrdd 95678704 / vcrmp fda1b8c9 (`PLAN:3`) | D3D32=1, D3DBigTex=7, LogLevel=3 | Athlon XP 2400+ | 1280x960 staged titles; UT2003 flyby at 640x480x16@120 | `EV/d3dplan_1112/onbox/` |
| 2026-12-04 (SS2 fill, clock A/B, Glide fill) | vcrdd 95678704 / vcrmp fda1b8c9 | D3D32=1, D3DBigTex=7, SliAA=0, LogLevel=2, LogEntries=16384 | **1503 MHz** (FSB fell back to 100) | 1280x1024x32@85 | `EV/ss2_1204/INDEX.md:5-10` |
| 2026-12-05 afternoon (Q3/Q2/CS, SS2 after Q3, JK) | same | same | **2004 MHz** (restored) | **1024x768x32@100**; vsync on box-wide (`FX_GLIDE_SWAPINTERVAL=1`) | `EV/lan_20261205/NOTES.md:3-6` |
| 2026-12-05 evening (d3dsafe) | **vcrmp a89cd341 / vcrdd e8fb8d88** | D3DSafe=3, LogLevel back to 2 | 2004 MHz | 1024x768x32@100 | `EV/lan_20261205/NOTES.md:168-192` |

- The core clock is 166.806 MHz (pllCtrl1 0xE721) on all four chips. Read it before a run, never during
  (`EV/ss2_1204/INDEX.md:36-41`).
- `deploy_box.py install` sets LogLevel 3. At level 3, SS2 wraps the 16k ring within one run and loses the
  context-create time that the fps calculation needs. Put it back to 2 after a deploy (`FIND:20-21`).

---

## 2. Every measured number, what it proves, and what it does not

### 2.1 Direct3D games on our HAL (always ONE chip)

| title, mode | fps | provenance | proves / does not prove |
|---|---|---|---|
| UT2003 flyby, 640x480x16@120, `UseVSync=False` | **9.41 avg / 2.07 min** (CSV frame times: 8.13) | `DES/G46.md:87`; `EV/d3dplan_1112/onbox/games/UT2003_flyby/` | 116.73 of 122.99 ms is in DrawPrimitive (`DES/G46.md:88`), which is HAL + runtime + any FIFO-full wait. It does **not** split bus time from raster waits (G46 H1 against H2, `DES/G46.md:548-556`). |
| UT2004 botmatch, 1280x960 | **4 cur / 6 avg** | `DES/G51.md:31-32` (onbox `session_log.md` 10:23, 10:40) | The per-triangle cost is ≤ 11.8 µs, **1.9x UT2003's at 640x480** on the same map (`DES/G46.md:125`). The extra cost grows with pixels, so part of it is raster (inferred). |
| Halo timedemo | did not finish in 485 s | `DES/G46.md` §1.1 | Bink intros run at 0.48-0.67 s a frame. The CPU does the StretchRect because `Dd_Blt` refuses a stretch (`DES/G56.md:75`, `:159`). |
| SS2, 640x480x16@85 | **39.5** (short window with the start); **45.4** (MedSci, 7,606 flips / 167.5 s) | `EV/ss2_1204/INDEX.md:47-48` | 640x480 does **not** hold the refresh, which contradicts `DES/G50.md:912`. |
| SS2, 1024x768x16@85 | **20.86** (8,156 flips / 391 s) | `EV/ss2_1204/INDEX.md:49` | CPU at 1503 MHz. |
| SS2, 1024x768x16@100 | **21.81** (1,416 flips, 1,496,882 triangles), after Q3 | `EV/lan_20261205/NOTES.md:149-151` | CPU at 2004 MHz: **+33 % CPU gave +4.6 % fps** (the refresh also changed). Consistent with fill-bound. |
| SS2 after Quake II, d3dsafe build, 1024x768x16@100 | 1,418 flips / 1,497,830 triangles (the same as the 21.8 run; start time lost to ring wrap) | `EV/lan_20261205/NOTES.md:179-185` | G01 + G03 cost nothing measurable. |
| SS2, 1280x1024x16@85 | **12.69 / 12.71** | `EV/ss2_1204/INDEX.md:50-51` | |
| SS2, 1280x1024x16@85, **core 149.744 MHz** | **11.33** (688 flips / 60.67 s) | `EV/ss2_1204/INDEX.md:34-41`, rings `ring_clk167.tsv` / `ring_clk150.tsv`, step log `EV/ss2_1204/clk150_run.log` | fps x0.891 for clock x0.898: **the frame time is GPU time on one chip**. |
| SS2, user's own session, 1024x768x16@60 | **23.3** (262 flips / 11.25 s; 948 triangles a frame) | `EV/ss2_1204/INDEX.md:189-198` | The 60 Hz came from the desktop the user had set. |
| Jedi Knight, 1024x768x16@100, point-sampled | **22.3** (bSysBackbuffer 1) / **22.9** (0) | `EV/lan_20261205/NOTES.md:163-166`, `jk/ring_jk_sysbb*.tsv` | About 280 triangles a frame: **fill-bound like SS2** (inferred from the triangle count; no clock A/B for JK). |
| Jedi Knight, bilinear (d3dsafe build) | **22.1** (2,452 flips / 110.9 s) | `EV/lan_20261205/NOTES.md:186-192` | Filtering costs nothing; the limit is fill on one chip. |

**SS2 model** (`EV/ss2_1204/INDEX.md:53-57`): frame ≈ **1.7 ms + 59 ns per screen pixel**.
- That is **~9.8 GPU clocks per screen pixel** at 166.8 MHz.
- The triangle count is constant across resolutions (~1,057 a frame, 0 clears, 5 texture flushes per context),
  so the cost is per pixel.
- At 1024x768 the model gives 48.1 ms; measured: 47.9 ms (@85) and 45.9 ms (@100).

### 2.2 Our HAL, synthetic (`d3dprobe`)

| case | result | provenance | meaning |
|---|---|---|---|
| `perf`, 640x480x16, `--novsync` | **151.2 / 151.1 / 150.9 fps** | `EV/silicon/vcrkmd-v5-6.jsonl:11`, `vcrkmd-v5-7.jsonl:14`, `vcrkmd-256-1.jsonl:14` | A fill-bound scene: 200 triangles, 67 with area, ~1.3 Mpix computed (`REP/perf.md` §3.2). Its `tris_s` is **not** a triangle rate. |
| `perf`, vsync honoured (before FLIPNOVSYNC) / 640x480x32 vsync / on-box 11-12 | 85.0 / 84.2 / 85.1 and 84.4 | `EV/silicon/vcrkmd-v5-4.jsonl:5`; `EV/silicon/d3d32_step16/step16_run.log:25-28`; `EV/d3dplan_1112/onbox/session_log.md:15` | Only that the scene fits in one refresh. |
| `perf --fill 0` (Clear + Present), 1280x1024x16 | **667.8 fps** | `EV/ss2_1204/fill_1204.jsonl` row 1 | Clear + flip cost about 1.5 ms. |
| `--fill 8 --tex 0` | 159.2 Mpix/s = **0.955 px/clk** | row 3 | The one-pixel ceiling, the same as Glide 1PPC (0.999). |
| `--tex 0 --blend` | 78.1 = **0.468** | row 9 | |
| `--tex 0 --zt` | 60.1 = **0.360** | row 8 | |
| `--tex 1` (bilinear) / `--tex 1 --point` / repeat | 75.3 = **0.452** / 76.0 = 0.456 / 75.5 = 0.453 | rows 2, 4, 6 | Point sampling costs the same as bilinear: memory-bound, not filter-bound. |
| `--tex 2` | 66.8 = **0.400** | row 5 | |
| `--tex 1 --zt` | 39.4 = **0.236** | row 7 | **The SS2/JK pixel.** |
| 1024x768x16: `--tex 1 --zt --zfmt d16` / `--tex 2 --zt` | 44.9 = **0.269** / 40.3 = **0.242** | rows 10-11; `EV/ss2_1204/INDEX.md:175-179` | |
| 1024x768x32 (d24x8): `--tex 1 --zt` / `--tex 2 --zt` | 23.6 = **0.142** / 21.5 = **0.129** | rows 12-13 | **32 bpp = 0.53x of 16 bpp.** |
| 1280x960x32: `--tex 1 --zt` / `--tex 2 --zt` | 21.0 = 0.126 / 19.0 = 0.114 | rows 14-15 | |

Every fill row: fullscreen, `--novsync`, 8 layers, 120 frames, `--pace 5000`, core 166.806 MHz read before the
run. Each row carries its exact command line in the `cmd` field.

### 2.3 Glide on the same chip and on four: the ceilings

| case (Glide, our h5 `07c96fd9`, our kernel) | result | provenance |
|---|---|---|
| 1 chip, 2PPC, 1024x768, flat / blended | **330.2 / 315.8 Mpix/s = 1.98 / 1.89 px/clk** | `EV/glidelab/vcrkmd-paced-2.jsonl:1-2` |
| **4 chips** (cfg 2 and cfg 5), 1024x768, flat / blended | **1124.6 / 1122.4 Mpix/s** (**x3.41**; 1.69 px/clk per chip); bands 0 bad on every chip | `EV/glidelab/vcrkmd-paced-2.jsonl:4-9` |
| AmigaMerlin 3.1-R11, 4 chips, 1024x768 / 1600x1200 | 1124.5 / 1117.2 Mpix/s (flat) | `EV/glidelab/amigamerlin-3.1-r11.jsonl:1,4,7,10` |

So the 4-chip fill ceiling is **~1.12 Gpix/s** on either kernel, flat across resolution.

Same chip, d3dprobe's cases on Glide. 1280x1024x16@85, cfg 0 (one chip), 8 layers, 120 frames
(`EV/ss2_1204/glidefill_1204.jsonl`; table at `EV/ss2_1204/INDEX.md:121-130`):

| case | Glide 2PPC | Glide 1PPC (`--no2ppc`) | our HAL | Glide 1PPC / HAL | Glide 2PPC / 1PPC |
|---|---|---|---|---|---|
| untextured, no Z | 1.927 | 0.999 | 0.955 | 1.05 | **1.93** |
| untextured + Z | 1.656 | 0.941 | 0.360 | **2.6** | 1.76 |
| 1 texture, bilinear | 1.465 | 0.938 | 0.452 | **2.1** | **1.56** |
| 2 textures (Glide always 1PPC) | 0.841 | - | 0.400 | **2.1** | 1.0 |
| 1 texture + Z | 0.891 | 0.851 | 0.236 | **3.6** | **1.05** |
| 2 textures + Z | 0.625 | - | 0.242 (1024x768) | **2.6** | - |
| untextured + blend | 1.788 | - | 0.468 | (3.8 vs 2PPC) | - |

Traps recorded with these rows (`EV/ss2_1204/INDEX.md:150-164`; `FIND:55-57`):
- `FX_GLIDE_SWAPINTERVAL=1` in .124's environment turned the first ten Glide rows into retrace counts
  (refresh/k). glidelab now pins `-1`.
- Pass `--glide C:\WINDOWS\system32\glide3x.dll`: the old default is gone from the box.

### 2.4 OpenGL and Glide titles on the same box, and the vendor stack (for the target)

| title, mode | ours | AmigaMerlin 3.1 on the same box | provenance |
|---|---|---|---|
| Quake III, 1024x768 (4 chips, ICD 0.1.84 + h5 Glide) | **93.3** vsync off / **67.0** vsync on (64.2 on 12-04) | 101.1 (cfg 5; 51.3 / 75.1 / 101.1 / 110.3 / 115.0 from 1600x1200 down to 640x480) | `EV/lan_20261205/NOTES.md:10-14`; `EV/q3_1204/20261204_233151/summary.json`; `V56K:85` |
| Quake II demo1 | **155.0** vsync off / 99.6 on | 147-173, flat | `EV/lan_20261205/NOTES.md:13`; `V56K:87` |
| CS 1.6, best of 3 | 88.5 off / 77.0 on (it pages: 255 MB) | - | `EV/lan_20261205/NOTES.md:21-24` |
| September baseline, 1280x960x32, vsync off | Q3 84.7, Q2 138.5, CS 93.1 | - | `EV/lan_20261205/NOTES.md:20` |
| UT99 436 GlideDrv, 1024x768x16, cfg 5 | **62.9** vsync on (row written 2026-12-05 20:38Z by a sibling step) | 65.0 (56.0-67.1 across resolution) | `EV/perf_1205/ut99/glide_vsync_box/results.csv`; `V56K:89` |
| **UT99 436 D3DDrv**, cfg 5 | not run on our HAL | **69.1 @1024x768, 69.5 @800x600, dies at 1280x960+; 32-bit 68.1 @800x600** (70.35 @640x480, flat, so CPU-bound) | `V56K:91`; `DES/G46.md:94` |

The UT99 D3DDrv row is the **only Direct3D game number measured on this card with a vendor-lineage HAL**. That
HAL runs D3D in 4-way SLI by default, with a CMDFIFO, packet-3 vertices and 2PPC (`REP/vendor.md:100-107`).

### 2.5 Counters and derived unit costs

| quantity | value | provenance |
|---|---|---|
| UT2003, per frame | 287.7 DrawPrimitive calls; 29,362 primitives; 33,846 software-processed vertices; Present 0.77 ms; 2 clears; 380 state changes; 57 texture changes | `DES/G46.md:88` |
| UT2003, HAL side | **18,586 triangles a frame** (63.3 %) in 29.9 DP2 calls; **≤ 6.28 µs per HAL triangle**; 3.75 µs per primitive (median); fit DP ms ≈ -28.6 + 0.00495 x primitives, R² 0.953; primitive/vertex correlation 0.994 (runtime and HAL cannot be split from this) | `DES/G46.md:38-45`, `:105-120` |
| UT2003, game outside DrawPrimitive | 6.26 ms mean | `DES/G46.md:102` |
| UT2004 / Halo sessions | 15.2M triangles in 242 s / 26.1M in 498 s, loading included (50-90K triangles/s) | `DES/G47.md:440-441` |
| logging | ≤ 55 events a frame; **0.3-0.8 ms of 123 ms (< 1 %)**; would be 2.3-7 % of an 85 Hz frame | `DES/G52.md:24-29`, `:127-128` |
| full state re-send | 15-26 uncached writes + 2-4 reads (58 with a fog reload); ~0.2-0.5 ms a frame; 11-13 sync registers drain the pipe in a row | `DES/G53.md:37-45`, `:107-113` |
| flip today | ~20-50 µs a frame (CPU drain + IOCTL) | `DES/G54.md:27` |
| per-triangle transport model (1 texture) | 36 writes + 3 reads = **4.6-8.4 µs, 120-220K triangles/s**; credit + packed colour 2.2-5.1 µs; strip continuation 0.8-1.8 µs; CMDFIFO packet 3: 0.5-1.0 µs (list), 0.17-0.34 µs (strip) | `REP/perf.md:350-367` (inferred bus costs) |
| texture flushes per session | UT2003 42, UT2004 63/22, Halo 77 | `DES/G56.md` §1 |

### 2.6 What none of this measures yet

- No per-frame split of HAL bus time against FIFO-full (raster) spins against runtime SWVP. G46's D3DStats,
  D3DPerfTest, `d3dperf.py`, `cputimes.exe` and `ue2stats.py` are designed, not built.
- No triangles-per-second number for the HAL. `d3dprobe perf --mode setup` and `--prim` (G48, G74) are not
  built.
- No tiled-target number on the HAL. The lab exists on `worktree-tiledlab` only and was never run:
  `EV/ss2_1204/tiledlab_fill.jsonl` does not exist.
- No Glide fill at 32 bpp: glidelab opens at 16 bpp (`EV/ss2_1204/INDEX.md:115-117`).
- No hardware pixel counters (`fbiPixelsIn/Out`) for any title (`EV/ss2_1204/INDEX.md:58-59`).
- No 3DMark2000/2001 run. They are on the share and not staged (`REP/perf.md:831-832`).

---

## 3. The code behind those numbers (file:line at `951e98e8`)

| fact | where |
|---|---|
| Every 3D register write is a `volatile` store into chip 0's register window. | `KMD/display/vcrdd_3d.c:24-34` (`w3`, `wf`) |
| That window is mapped **uncached**: plain `VIDEO_MEMORY_SPACE_MEMORY`, no P6CACHE. | `KMD/miniport/vcrmp.c:741-751` |
| The LFB is mapped **write-combined** (`VIDEO_MEMORY_SPACE_P6CACHE`), which is what a CMDFIFO would be written through. | `KMD/miniport/vcrmp.c:712-723` |
| **A FIFO-room check before every vertex.** | `KMD/display/vcrdd_3d.c:188` |
| `VcrDdRoom` spins on `status[4:0]` (`ST_FIFO_FREE`), bounded by `SPIN_CAP`. | `KMD/display/vcrdd_2d.c:111-127`, `:69`, `:72` |
| Colour goes as four floats per vertex. | `KMD/display/vcrdd_3d.c:197-200` |
| **Render target and Z strides are LINEAR.** | `KMD/include/vcr_3dseq.h:73-76`; `BS_LINEAR_STRIDE` at `KMD/include/vcr_3dregs.h:224` |
| Glide's buffers are **TILED**: stride in tiles, `SST_BUFFER_MEMORY_TILED`. | `GL5/glide3/src/gsst.c:2191-2197`, `:2957` |
| With snooping off, only chip 0 sees the D3D writes. | `KMD/include/vcr_3dseq.h:99-101` |
| `combineMode = 0` in the reset sequence and in the G03 baseline, so 2PPC is off. | `KMD/include/vcr_3dseq.h:195`, `:268` |
| Glide turns 2PPC on by default, with band 2. | `GL5/glide3/src/gpci.c:1875-1877` |
| The scanout can read tiled memory: desktop and overlay tiled-enable bits. | `KMD/include/vcr_regs.h:145-146` |
| `VcrDd()` formats the message and makes an IOCTL on every call. | `KMD/display/vcrdd_log.c:20-39` |
| The level is filtered only in the miniport, after the round trip. | `KMD/miniport/vcrmp_log.c:326` |
| `prepare()` re-sends target + state on every dirty batch. | `KMD/display/vcrdd_d3d.c:1461-1509` (`VcrDd3dTarget`/`VcrDd3dState` at `:1506`) |
| Strips, fans and indexed primitives are expanded into independent triangles. | `KMD/display/vcrdd_d3d.c:1779-1850` |
| The flip is a CPU drain plus a register write via IOCTL. | `KMD/display/vcrdd_ddraw.c:315-366` (`VcrDd2dSync` at `:334`) |
| Lock drains the engine. | `KMD/display/vcrdd_ddraw.c:647-658` |
| A stretch Blt is refused to the HEL; this is Halo's Bink. | `KMD/display/vcrdd_ddraw.c:529-532` |
| `DDCAPS2_FLIPNOVSYNC` | `KMD/display/vcrdd_ddraw.c:105` |
| `D3DDEVCAPS_CANRENDERAFTERFLIP` | `KMD/display/vcrdd_d3d.c:2229` |
| The kernel's 4-chip SLI entry, the proven Glide cfg-5 shape. | `KMD/miniport/vcrmp_sli.c:1551` (`vcr_sli_set_ex`) |
| Tiled lab: per-buffer refusal rules, the stride patch, the `VCR_ESC_LAB` escape and `vcrctl lab`. | `TL/include/vcr_tiled.h`, `TL/display/vcrdd_lab.c`, `TL/tools/vcrctl.c` (commits `f1ed598f`, `bbc33b02`); operator notes `TL/README.md:506-575` |
| **No performance switch exists in code.** A case-insensitive grep of `miniport/`, `display/` and `include/` in every worktree found 0 hits for D3DStats, D3DPerfTest, D3DCmdFifo, D3DFastSetup, D3D2ppc, D3DSli, D3DShadow, D3DHwSwap, D3DLockScope, LogGate and D3DNoVsync. Only D3DSafe, D3DBigTex and D3D32 exist. | grep, 2026-12-05 |

Line moves since the 11-12 designs:

| item | 11-12 | today |
|---|---|---|
| `VcrDdRoom` | `vcrdd_2d.c:92-108` | `:111-127` |
| `vcr_sli_set_ex` | `vcrmp_sli.c:1106` | `:1551` |
| LFB mapping | `vcrmp.c:699` | `:712` |
| DP2 walker | `vcrdd_d3d.c:1612-1689` | `:1779-1850` |
| linear strides | `vcr_3dseq.h:72-74` | `:73-76` |

---

## 4. Expected gain per step, and where the designs disagree with the measurements

### 4.1 Step by step

None of these steps is built yet.

**Tiled colour/Z targets**
- **Design and switch.** There is no product design of its own. It is G51 stage S1 (`D3DSli` bit 0,
  `DES/G51.md:236-243`), and today it exists only as the measurement-only lab on `TL`.
- **Design's expected gain.** Not modelled in G46-G56. G46's what-if table has no tiled term
  (`DES/G46.md:529-541`).
- **What 12-04/12-05 measured.** Glide 1PPC against the HAL on the same chip: **2.1x** (one texture),
  **2.6x** (Z; two textures + Z), **3.6x** (texture + Z). This is the leading cause of the gap (inferred until
  the lab runs).
- **Who it matters for.** SS2, JK, every 1280x960 title, and all of 32 bpp.

**2PPC**
- **Design and switch.** G50, `D3D2ppc` armed at `0x221`.
- **Design's expected gain.** t0/t1 at least 1.6x and t1z at least 1.3x (`DES/G50.md:848`); `perf` 151 to
  200-255 fps (`:904`); texture + Z from ~150 to 220-300 Mpix/s (`:900`).
- **What was measured.** Glide gains **+93 %** flat, **+56 %** one texture, **+5 %** texture + Z, and **0** for
  two textures. It applies at 16 bpp only (SPEC, quoted at `REP/vendor.md:902`).
- **Who it matters for.** Untextured and single-texture no-Z passes (HUD, sky, particles) and 3DMark's
  single-texture fill. **Little for SS2/JK.**

**CMDFIFO + packet 3**
- **Design and switch.** G47, `D3DCmdFifo`.
- **Design's expected gain.** 0.7-1.4 µs a triangle against 4.6-8.4 today. UT2003 about 2x, 9.4 to ~18
  (`DES/G47.md:430-437`); cumulatively 30-45 fps (`DES/G46.md:573`).
- **What was measured.** Nothing new. It is also the snooped transport SLI needs if E1 says memBase0 is not
  snooped (`DES/G51.md:62-70`, `:260-262`).
- **Who it matters for.** UT2003/2004, Halo and 3DMark polygon tests. It also exposes, and then hides, SS2's
  ~5-9 ms of transport once fill is fixed.

**Strips and fans**
- **Design and switch.** G49, `D3DFastSetup` 0x04 (continuation) and 0x08 (autostrip).
- **Design's expected gain.** -33 % writes for a quad, -67 % for long strips. UT2003 ~12 fps at f=0.5 and ~16
  at f=0.8 (`DES/G49.md:656-657`).
- **What was measured.** Nothing new.
- **Who it matters for.** UE2. JK/MotS execute buffers are indexed lists, so autostrip.

**No per-vertex status read**
- **Design and switch.** G48, `D3DFastSetup` 0x02 (credit) and 0x40 (no reserve).
- **Design's expected gain.** Reads per triangle 3 to 1.29/1.71/2.14 (0.87/1.16/1.45 with 0x40). UT2003
  **+18-30 %** (9-11.5 fps) (`DES/G48.md:43`, `:445-454`).
- **What was measured.** Nothing new. The "~1 µs" status-read cost was never measured; the comment saying so is
  ours (`DES/G48.md` §1).
- **Who it matters for.** Every title, and more so once fill is fixed.

**Packed colour, no duplicate `sOow1`**
- **Design and switch.** G58, `D3DFastSetup` 0x01.
- **Design's expected gain.** -9 writes a triangle (-12 with two stages) (`DES/G46.md:533`).
- **What was measured.** Nothing new.
- **Who it matters for.** Every title.

**No logging on the draw path**
- **Design and switch.** G52 (default ON when built).
- **Design's expected gain.** < 1 % today; 2.3-7 % at an 85 Hz frame (`DES/G52.md:27-29`, `:127-128`).
- **What was measured.** LogLevel 3 also wraps the ring within one SS2 run (`FIND:20-21`).
- **Who it matters for.** Every title. Trivial.

**State dedup (register shadows)**
- **Design and switch.** G53, `D3DShadow`.
- **Design's expected gain.** ~0.2-0.5 ms a frame today. 11-13 sync registers can drain the pipe
  (`DES/G53.md:37-45`, `:113`).
- **What was measured.** Nothing new.
- **Who it matters for.** State-heavy titles; UE2 makes 380 changes a frame.

**No idle waits at flip and Lock**
- **Design and switch.** G54 (`D3DHwSwap`), plus G56 + G61 (stretch blit).
- **Design's expected gain.** The flip costs 20-50 µs today and matters only after G47 (`DES/G54.md:27`).
  Halo's Bink costs 0.48-0.67 s a frame (`DES/G56.md:75`).
- **What was measured.** Vsync at 100 Hz quantises a 2-buffer chain to 100/n. SS2 at 21.8 and JK at 22 sit
  between 20 and 25. Glide triple buffering gave nothing in Q3/Q2 (`EV/lan_20261205/NOTES.md:10-18`).
- **Who it matters for.** Every title, once frames are short.

**4-chip SLI**
- **Design and switch.** G51, `D3DSli` bits 0-2.
- **Design's expected gain.** "Buys nothing today" (`DES/G51.md:29`). Raster ÷ 3.4 (`DES/G46.md:541`).
- **What was measured.** SS2 and JK are fill-bound. Glide on 4 chips measured **x3.41**.
- **Who it matters for.** SS2, JK, every 1280x960 title, and 32 bpp.

### 4.2 Where earlier designs disagree with later measurements

- **D1. G51 §0.2, "SLI buys nothing today... D3D numbers are CPU/transport-bound"** (`DES/G51.md:29-37`;
  likewise `PLAN:103`, "bounded by the transport, not the chip").
  - **Wrong for SS2 and JK.** SS2's clock A/B (`EV/ss2_1204/INDEX.md:28-41`) and the 1503 to 2004 MHz CPU change
    (+4.6 % fps) both show GPU fill. JK draws ~280 triangles a frame at 22 fps.
  - **Still plausible for UT2003 at 640x480.**
  - **Only half true for UT2004 at 1280x960** (inferred). Its per-triangle cost is 1.9x UT2003's (6.28 against
    11.8 µs), and ~12.6K triangles x ~5.5 µs extra is ~69 ms. That matches a 2-texture + Z raster of
    1.23 Mpix x 2.5 overdraw at the measured 40.3 Mpix/s (~77 ms).
- **D2. G50, "The 640x480 titles probably hold 85 Hz already"** (`DES/G50.md:912`). SS2 at 640x480x16@85 ran
  39.5 and 45.4 fps (`EV/ss2_1204/INDEX.md:47-48`).
- **D3. G50's baseline and gates.**
  - It assumes a "1 ppc baseline (inferred ~140-166 Mpix/s, about 1 px/clk)" (`DES/G50.md:835`), and a
    texture + Z row of ~150 rising to 220-300 (`:900`).
  - Measured on the HAL: **39.4 Mpix/s (0.236 px/clk)** for texture + Z and 75 for one texture
    (`EV/ss2_1204/fill_1204.jsonl` rows 2, 7).
  - On Glide, where the memory is not the limit, 2PPC adds **+5 %** to texture + Z
    (`EV/ss2_1204/INDEX.md:132-137`).
  - So **G50's gate "t1z at least 1.3x" (`DES/G50.md:848`) is unreachable** and must be rewritten: t1z at
    least 1.0x, t1 at least 1.4x, t0 at least 1.6x, on tiled targets.
  - On linear targets 2PPC may give nothing at all for textured passes (inferred: memory-bound).
- **D4. `REP/perf.md` §3.2 and perf-03, "the measurement fits ~1 textured pixel per clock".** That figure rests on
  a coverage of ~0.99 Mpix that was computed, not measured. The fill mode measures **0.452 px/clk** for one
  texture at 1280x1024x16. Either the 640x480 coverage model is wrong, or the linear penalty grows with the pitch
  (1,280 against 2,560 bytes a row). The 1024x768 texture + Z row (0.269) against the 1280x1024 row (0.236) hints
  at the second (inferred). Open question 3.
- **D5. `REP/perf.md` §4.1's fill table assumed "1 px/clk (today)".** It gives 18.4 ms at 1280x960 with
  overdraw 2.5 (`REP/perf.md:378`). At the measured 0.236-0.452 px/clk that is **40-78 ms**, so the fill term is
  2-4x larger than modelled. Every 1280x960 title (Halo, H&D, Shogo, Thief II, UT2003/4, Max Payne) is
  fill-limited on one chip even after a perfect transport.
- **D6. G46's what-if table** (`DES/G46.md:529-541`) has `G50: raster halved` and `G51: raster ÷ 3.4`, but **no
  tiled term**. Add one: raster ÷ 2.1-3.6, chosen by stream mix. Halving the raster for 2PPC is also wrong for
  Z-tested textured passes (D3).
- **D7. G47 §3.7 treats UT2003's 237k triangles/s as "the PIO ceiling"** (`DES/G47.md:437`). Part of that
  DrawPrimitive time can be the CPU spinning for FIFO room behind a 0.24 px/clk raster: G46's H2, never measured.
  At 640x480 the 2-texture + Z raster is ~19 ms a frame (0.77 Mpix at 40.3 Mpix/s, overdraw 2.5 inferred), so
  most of the 116.7 ms is still transport. G47 alone may still give less than 2x, because tiled targets are not
  yet there to take the raster out.
- **D8. The M4 order** (`PLAN:231-242`: G52, G48, G53, G49, G50, G47, G54/G56, G51 last) has **no tiled step**
  and puts SLI last because of D1. The new evidence moves tiled targets (G51 S1) to right after the cheap
  transport fixes, and 4 chips (S2) to right after E1.
- **D9. `PLAN:262-264` (keep UE2 at 16 bpp until M4)** is confirmed and sharpened: 32 bpp halves the HAL's rate
  (`EV/ss2_1204/INDEX.md:169-187`). For SS2 under NewDark that is ~11 fps at 1024x768x32 and ~7 at 1280x960x32
  on today's HAL (inferred there).

---

## 5. The measurement tools, with exact invocations

### 5.1 Rules for every run on .124

- **One Diag change per clean boot.** Reboot only through `scripts/fleet/safe-reboot.py`, after the activation
  check.
- **Mode switches at least 5 s apart.** d3dprobe enforces it with `--pace 5000`; glidelab with `--pace 5`;
  vcrctl's `vcr_pace.h` floor is 3 s.
- **Never run vcrctl, vcrlog or fbshot while a D3D title runs** (`PLAN:161`; `REP/perf.md:538`).
  Max Payne only with the user present.
- **Never `taskkill /f` a fullscreen Glide game.** `lan_check.py` quits through the engine.
- **`Diag\LogEntries=16384` and LogLevel 2** for instrumented boots.
- **Start every baseline from a clean engine.** `vcrctl fifo` must read the command FIFO off; after any Glide/GL
  session, either keep D3DSafe=3 or run `vcrctl reset-engine` (G01/G03, `FIND:17-21`, `:81-100`).
- **Read the core clock before a run, never during:** `vcrctl clock get`.

### 5.2 `d3dprobe.exe` and `d3dprobe_run.py`

Modes are in `KMD/tools/d3dprobe.c:1-105`; argument parsing at `:1796-1823`.

| invocation | measures |
|---|---|
| `d3dprobe_run.py 192.168.1.124 caps` | `D3DCAPS8`, formats, zmatch; no device, no mode switch |
| `d3dprobe_run.py 192.168.1.124 render --full --res 640x480 --bpp 16` and `--res 1024x768 --bpp 32` | the correctness gate: 40/40 fullscreen. Windowed (no `--full`) is 42/42. `--noz`; `--zfmt d16`, `d24x8` or `d24s8`; `--tests a,b` |
| `--tests mip`, `tex512,tex1024,tex2048,mip2048,tex8888,dxt1,dxt3,dxt5,texhigh` | explicit texture tests (D3DBigTex) |
| `--tests fifo`, `--tests residue` | G01 command-FIFO check, G03 residue check (explicit only) |
| `d3dprobe_run.py 192.168.1.124 perf --full --novsync --res 640x480 --frames 300` | the old fill-bound perf scene, kept for continuity (151 fps) |
| `d3dprobe_run.py 192.168.1.124 perf --full --novsync --res 1280x1024 --bpp 16 --frames 120 --pace 5000 --fill 8 --tex 1 --zt` | **fill rate**: L full-screen quads a frame, so `mpix_s = L·w·h·fps`. `--tex 0`, `1` or `2`; `--zt`; `--blend`; `--point`; `--minify K`; `--fill 0` is the Clear + Present control. Divide by `vcrctl clock get` to get px/clk |

Each RESULT carries a `cmdfifo` before/after read. A run whose Glide FIFO was on before and still on after
fails with `STALE COMMAND FIFO (G01) - not a HAL result` (`KMD/tools/d3dprobe_run.py:1-50`).

### 5.3 `fillrun.py` and `glidefill.py` (both in `EV/ss2_1204/tools/`), and the tiled lab

- **`python3 EV/ss2_1204/tools/fillrun.py 1280x1024 16 "--tex 0 --zt" "--tex 0 --blend"`**
  - Refuses when a game holds the foreground. Reads `vcrctl clock get` first. Waits 6 s between runs.
  - Appends every RESULT to `EV/ss2_1204/fill_1204.jsonl` (`fillrun.py:1-15`).
- **`python3 EV/ss2_1204/tools/fillrun.py --lab 3 1024x768 16 "--tex 1 --zt"`** (the tiled lab)
  - Arms `vcrctl lab set 3` (1 = Z tiled, 2 = colour, 3 = both) before the first run.
  - Reads `vcrctl lab` after every run, and sets the lab back to 0 at the end, reading the 0 back.
  - Writes rows to `EV/ss2_1204/tiledlab_fill.jsonl`, which are **lab rows, never product rows**.
  - **Needs `vcrdd.dll` and `vcrctl.exe` from `TL` (`bbc33b02`), which are not deployed.**
- **The tiled lab's operator rules** (`TL/README.md:506-575`):
  - Arm it with no title running. A `set` to non-zero bits during a D3D context or a Glide session answers
    `BUSY` (exit 3).
  - It is RAM only: a reboot clears it, a mode set does not.
  - It refuses per buffer, with a reason:
    - a render-to-texture target;
    - a base off a 4 KB page (the DirectDraw heap aligns to 16 bytes);
    - a pitch not a multiple of 128 bytes (800x600x16);
    - a height not a multiple of 32 unless the allocation is known to hold the last tile row
      (1600x1200, 1920x1080).
  - A tiled colour buffer scans out scrambled, and `render`'s Lock readback is wrong under `set 2` or `set 3`.
    The fill numbers stand.
  - A run with any Lock, depth-fill or Blt warning is disqualified.
- **`EV/ss2_1204/tools/glidefill.py`** runs the same cases on Glide through `glidelab_run.py` and appends them to
  `glidefill_1204.jsonl`.

### 5.4 glidelab (`KMD/tools/glidelab.c`, `glidelab_run.py`, `glidelab_sweep.py`)

From the `glidelab_run.py` docstring:

- `glidelab_run.py 192.168.1.124 fill --res 1280x1024 --cfg 0 --layers 8 --frames 120 --tex 1 --zt --no2ppc --glide C:\WINDOWS\system32\glide3x.dll`
  measures one-chip fill with d3dprobe's cases.
- `glidelab_run.py 192.168.1.124 fill --res 1024x768 --cfg 5` measures 4-chip SLI fill (the 1124.6 reference).
- `glidelab_run.py 192.168.1.124 bands --res 1024x768 --cfg 5` checks per-chip scanline ownership.
- `cycle --cfg 5 --cycles 3` and `abandon --cfg 5 --then fill` exercise SLI setup/teardown and a killed client.
- `residue --leave <class> --bpp 32 --pace 5` leaves a G03 residue class on purpose.

Every Glide session costs two monitor re-syncs, and the mode is EDID-checked on the host first. Do not sweep fast.

### 5.5 `residue_ab.py` (`KMD/tools/residue_ab.py`)

`residue_ab.py 192.168.1.124 [--classes all,stencil,tmu,tmuconst] [--label armed]` is the G03 A/B: boot 1 with
D3DSafe bit 1 off, boot 2 with it on. **Its docstring still says "NOT RUN YET".** The 12-05 SS2-after-Q2 game run
proved the fix in a game, not this matrix (`EV/lan_20261205/NOTES.md:179-185`).

### 5.6 `vcrctl.exe` (usage header `KMD/tools/vcrctl.c:1-148`), run through `EXEC C:\vcr\vcrctl.exe ...`

| subcommand | use in this campaign |
|---|---|
| `info` | what the miniport found (`vcr_info`) |
| `log [after]`, `mark <text>` | the flight-recorder ring as TSV. Save it raw: the `ring_*.tsv` files are this |
| `fifo [--guard]` | Glide's command FIFOs on chip 0 and the slaves, plus the G01 guard counters. Must read off before a baseline |
| `reset-engine` | reset a 3D engine left dirty by Glide (cures G01 and G03 states) |
| `snapshot`, `reg <hexoff>`, `crtc`, `pci` | register reads; `reg 80024` = cmdFifo0 baseSize |
| `clock` / `clock set <MHz>` / `clock restore` | core clock for px/clk and for clock A/Bs (`vcrctl.c:2056-2084`) |
| `fbshot [path.bmp] [--probe]` | the scanned-out frame, including the overlay and the SLI frame. `--probe` goes through vcrprobe.sys alone; use it for any page-flipping or overlay title, where GDI reads the wrong buffer |
| `modes`, `setmode`, `modeseq PACE_MS W H BPP HZ ...`, `restore`, `pace-mark`, `pace-kill PID` | paced mode work; `pace-kill` is the only allowed kill of a lab |
| `dump [path]` | the ring plus the bugcheck out of a crash dump |
| `sliaa N SLI AA HIGH ANALOG ... --i-am-at-the-box` | G51's experiment E1 is `vcrctl sliaa 4 1 0 0 1 16 16 0 --i-am-at-the-box` with `Diag\AllowPoke=1`. **Supervised only** (`DES/G51.md` §6) |
| `lab` / `lab set <hex>` | **the tiled lab, on `TL` only** (`TL/README.md:159`) |

### 5.7 Deploy, ring and in-game fps

- **`deploy_box.py`.** `install <ip>` runs preflight (activation, dumps, rollback package), DRVUPDATE,
  safe-reboot and verify. `rollback <ip>` and `status <ip>` (`KMD/tools/deploy_box.py` docstring). Reset
  LogLevel to 2 afterwards.
- **`vcrlog.py`.** `fetch <host> [--after N]`, `decode <file>`, `events`. It decodes event names from
  `include/vcr_events.h` (`KMD/tools/vcrlog.py` docstring).
- **`EV/ss2_1204/tools/fpsring.py <ring.tsv>`** gives in-game fps per D3D context, counted from the first
  `combine` to the next mode set.
  - **It hard-codes SS2's 1,057 triangles a frame.** For any other title, use the context's
    `flips N: retrace a, deadline b` line over the in-game span (`EV/lan_20261205/NOTES.md:163-166`, `:191`).
- **`EV/ss2_1204/tools/timedrun.sh <tag> <seconds>`, driving `ss2.py`** is the scripted SS2 run: launch, new
  game, N seconds of the tram ride, ESC, quit. The 12-04 clock A/B used 60 s.
- **The UT2003/UT2004 botmatch** (`REP/perf.md:826`):
  `DM-Antalus?spectatoronly=true?numbots=8?quickstart=true?attractcam=true -benchmark -seconds=60`.
  The UT2003 flyby is the `-benchmark` route the 11-12 numbers came from (`DES/G46.md:87`).
- **UT99 436 UTbench, D3DDrv:** `scripts/benchmarks/utbench_sweep.py`. This is the ready D3D A/B against
  AmigaMerlin's 69.1 fps.

### 5.8 `lan_check.py` (`scripts/benchmarks/lan_check.py`): the OpenGL/Glide regression guard

- `python3 scripts/benchmarks/lan_check.py --host 192.168.1.124 --titles q3 --phases timedemo,shot`
  - Add `--env FX_GLIDE_SWAPINTERVAL=0` for the vsync-off column.
  - `--outdir` defaults to `scripts/benchmarks/results/v56k_lan_192.168.1.124`.
  - Titles used: q3, q2, cs16 and others; phases `timedemo`, `shot`, `soak`.
- It runs the desktop shortcut's own path and quits through the engine. Today's bar: Q3 93.3 / 67.0, Q2 155.0 /
  99.6.

### 5.9 Designed, not built (needed for the gates below)

- `d3dprobe perf --mode setup|state|upload|flip` and `--prim list|strip|fan|ilist` (`REP/perf.md:575`, `:784-800`;
  G48 `fifogrid`; G49 `prims`, `cull_prims`, `ilist_ab`; G50 `ppcband`, `ppcexact`; G51 `slibands`, `slitex`,
  `slirtt`, `sliclear`, `sliz`, `slilock`).
- `Diag\D3DStats` (per-frame counters plus `fbiPixelsIn/Out`) and `Diag\D3DPerfTest` (TRI_NULL), with
  `d3dperf.py`, `cputimes.exe` and `ue2stats.py` (G46 §3).
- A `D3DNoVsync` diagnostic, for unquantised in-game numbers (`REP/perf.md:855`).

None of these exists in `KMD/tools/d3dprobe.c` today: a grep found no `setup`, `fifogrid`, `prims` or
`slibands` mode.

---

## 6. Recommended order: D3D on 4 chips, tiled, CMDFIFO, 2PPC

### 6.1 The order and why

| # | step | switch (planned) | why here |
|---|---|---|---|
| 0 | **Re-baseline on a89cd341/e8fb8d88, then the tiled-lab A/B** | none in the product; the lab is RAM only on `TL` | It decides whether the 2.1-3.6x per-pixel gap is the layout. Every later number rests on that answer. |
| 1 | **G52 + G48 + G58**: log gate, credit room checks, packed colour | LogGate (default on), `D3DFastSetup` 0x02, 0x01, then 0x40 | Cheap, low-risk and default-off. It lowers the transport floor that S1/S2 will expose. UT2003 +30-45 % HAL time (model). |
| 2 | **G51 S1**: private tiled flip chain + Z, overlay scanout, `swapbufferCMD` flips, resolve-on-Lock, ONE chip | `D3DSli` bit 0 | The fill fix for SS2/JK and the mechanism SLI needs. Glide already scans out from the overlay on this box. |
| 3 | **E1**: are memBase0 writes snooped? | none (supervised poke) | Decides T-A (SLI on PIO) or T-B (SLI after the CMDFIFO) (`DES/G51.md:62-70`, `:248-262`). |
| 4 | **G51 S2 (+S2+)**: 4 chips, per-target `sliCtrl`, all-chip credit room/idle, packed buffers; fast full-target clears | `D3DSli` bits 0+1 (+2) | Raster ÷ ~3.4. If E1 says "not snooped", do step 6's G47 first. |
| 5 | **G50**: 2PPC at 16 bpp, single stage | `D3D2ppc` = 0x221 | Up to 1.56-1.93x on texture-only and flat passes, on tiled targets. +5 % for texture + Z. Must stay below the SLI band (`VH5/D3INIT.C:1070-1071`, quoted at `DES/G50.md:568`). |
| 6 | **G49 + G53 + G47 (+G54, G56/G61)**: strips/autostrip, shadows, CMDFIFO + packet 3, hardware swap queue, stretch blit | `D3DFastSetup` 0x04/0x08, `D3DShadow`, `D3DCmdFifo`, `D3DHwSwap` | The UE2, Halo and 3DMark-polygon path. Frame becomes max(CPU, GPU), not their sum, and the CPU can run ahead across flips. |
| 7 | **32 bpp and quality re-measure** | (`D3D32` already exists) | With tiled + SLI, 32 bpp becomes playable. Re-measure everything at 32 bpp. |

If E1 says memBase0 is **not** snooped, steps 4 and 6 swap: build G47 first, then put SLI on the snooped
CMDFIFO (T-B).

### 6.2 Expected effect per step (cumulative; all inferred except the "today" row)

Model inputs:
- SS2: frame = 1.7 ms + 59 ns x pixels (`EV/ss2_1204/INDEX.md:53-57`).
- Tiled factor 2.1-3.6 (Glide 1PPC against the HAL, §2.3).
- SLI factor 3.4 (`EV/glidelab/vcrkmd-paced-2.jsonl:1,4`).
- Transport 4.6-8.4 µs a triangle today, 2.2-5.1 after G48/G58, 0.5-1.0 µs on the CMDFIFO (`REP/perf.md:359-367`).
- Vsync is on at 100 Hz with a 2-buffer chain, so the visible rate is 100/n: 100, 50, 33, 25, 20.

| after step | SS2 1024x768x16@100 | Jedi Knight 1024x768x16@100 | UT2003 flyby 640x480x16 | 3DMark2000-like (1024x768x16) |
|---|---|---|---|---|
| today (measured) | **21.8** | **22.1-22.9** | **9.41** | single-texture fill ~75 Mtexel/s (0.452 px/clk); multitexture ~133 Mtexel/s; HAL ≤ 120-220K tris/s |
| 1: G52+G48+G58 | ~22-23 (fill-bound; a control) | ~22-23 | **13-17** (`DES/G46.md:568`); G48 alone 9-11.5 | polygons ~200-450K tris/s |
| 2: tiled chain, 1 chip | unquantised 15-24 ms (42-68 fps), so **33-50 shown** | 14-22 ms (45-73), so **33-50** | 14-20 if the ~19 ms raster was exposed (unknown: G46 H2) | single-texture ~156; multitexture ~280 Mtexel/s |
| 3+4: E1, 4 chips | raster 3.8-6.5 ms plus exposed transport 2.3-5.4 ms (after step 1) plus game, about 8-13 ms: **50-100 shown** | ~5-9 ms: **100** (cap) | no gain at 640x480: every chip sets up every triangle, and snoop wait states slow PIO (`DES/G51.md:258`; SPEC basis at `:94`). UT2004 at 1280x960: the fill floor falls from ~77 to ~9 ms | single-texture ~530; multitexture ~950 Mtexel/s |
| 5: 2PPC | +0-5 % (texture + Z) | +0-5 % | small | single-texture ~830 Mtexel/s (Glide's 4-chip ceiling is 1124.6) |
| 6: G49+G53+G47+G54 | **100** (cap): transport overlaps the raster | **100** | **30-45** (`DES/G46.md:573`); ceiling = the runtime's software T&L (unmeasured) | polygons 1-6M tris/s on the HAL side, so software-T&L-bound |
| 7: 32 bpp | NewDark only (retail SS2 is 16 bpp only, `EV/ss2_1204/INDEX.md:204-217`) | JK is 16 bpp | `PLAN:262-264` | fill halves on the HAL (0.53x); the tiled Glide 32 bpp rate is unmeasured |

How to read the table:
- The SS2/JK rows assume their pixel mix sits between the 2.1x and 3.6x cases. SS2's real pass mix is unmeasured;
  the pixel counters would give it.
- The 100 Hz cap means "100 fps on this box's CRT". It is not a capacity number. Use a `--novsync` probe or the
  title's own vsync switch to measure past it.
- The 3DMark row is its fill subtests in Mtexel/s (`px/clk × 166.8 × textures`).
- Its game tests (Helicopter, Adventure) should behave like the UT2003 column at 1024x768: transport first, then
  fill. They have never been run.
- Against the only D3D bar on this card: AmigaMerlin's HAL runs UT99 D3DDrv at 69.1 fps, CPU-bound and flat
  (`V56K:91`). Matching it needs a HAL that is no longer the limit. Steps 1-4 do that for low-poly titles;
  step 6 is needed for high-poly ones.

### 6.3 The gate for each step (measure before and after, one Diag change per clean boot)

**Every step:**
- `d3dprobe_run.py 192.168.1.124 render --full --res 640x480 --bpp 16` passes 40/40, and so does the same run at
  `1024x768 --bpp 32`.
- Windowed `render` passes 42/42 (`PLAN:139-165`).
- The lan_check timedemos for Q3, Q2 and CS 1.6 stay within run noise of 93.3 / 155.0 / ~88 vsync-off, so the
  OpenGL/Glide lanes are not regressed.
- Report the vcrdd/vcrmp md5s, the Diag values (ring lines 513/16 and 513/18), the core clock and the refresh
  with every row.

**Step 0: baseline and tiled-lab A/B.**
- Baseline: fill rows at 1280x1024x16 **and 640x480x16**, which answers D4, for
  `"--tex 0" "--tex 0 --zt" "--tex 1" "--tex 1 --zt" "--tex 2 --zt" "--tex 0 --blend"`.
- Baseline: SS2 `timedrun.sh` at 1024x768x16, JK on the staged launcher, the UT2003 flyby, and UT99 D3DDrv
  UTbench.
- Lab: deploy `TL`'s vcrdd and vcrctl through predeploy and `deploy_box.py`, then run `fillrun.py --lab 1 ...`
  and `fillrun.py --lab 3 ...` with the same cases.
- **Pass:** texture + Z at least **0.6 px/clk** (2.5x) with `vcrctl lab` showing colour and depth tiled,
  `warnings` 0 and `untracked` 0.
- **Fail (under 1.5x):** the layout is not the cause. Stop. Diff `vcrctl snapshot` after a Glide fill against
  after a d3dprobe fill (taken idle, never during) for fbzMode, renderMode, the column band and DRAM settings
  before building step 2.

**Step 1: G52 + G48 + G58.**
- Per G48's boot plan: boot A with nothing armed, B with `D3DFastSetup=0x22`, C with 0x02, D with 0x42.
- **Pass:** UT2003 flyby avg fps at least +15 % over step 0, with the d3dprobe matrix unchanged.
- Fill rows within ±3 %. SS2 and JK within ±5 % (controls: they are fill-bound).

**Step 2: G51 S1 (`D3DSli` bit 0).**
- **Pass, fill:** product texture + Z fill (no lab) at least 0.6 px/clk at 1280x1024x16 and 1024x768x16.
- **Pass, games:** SS2 1024x768x16@100 at least **33 fps**; JK at least 33 fps.
- Correctness:
  - `render` 40/40, including Lock readback through the resolve;
  - the windowed path stays linear;
  - frames judged with `vcrctl fbshot --probe`, not GDI;
  - Glide-after-D3D and D3D-after-Glide sequences clean;
  - a 30-minute soak;
  - the demotion counter never trips in SS2 or JK.

**Step 3: E1.** Supervised, with the user at the box. The gate is a recorded answer (snooped or not) plus a
`vcrctl fifo` that is clean afterwards.

**Step 4: G51 S2.**
- **Pass, correctness:** G51's `slibands`, `slitex`, `slirtt`, `sliclear`, `sliz` and `slilock` pass at every
  staged mode.
- **Pass, fill:** at least **3.0x** of S1 at 1280x960x16 (`DES/G51.md:688`).
- **Pass, games:** SS2 and JK at least 50 fps at 100 Hz, and 100 where the unquantised frame is under 10 ms.
- No AA bit is ever set (the cfg-5 shape only).

**Step 5: G50.**
- **Pass** on tiled targets: t0 at least 1.6x, t1 at least 1.4x, t1z at least 1.0x, t2 within ±3 % (the
  control), and 32 bpp unchanged. These gates are rewritten per D3.
- The SLI band stays above the 2PPC band.

**Step 6: G49, G53, G47, G54.**
- The `perf --mode setup` tris/s rises at least 3x. This needs that mode built first.
- **Pass:** UT2003 at least 1.8x of its step-1 value (`DES/G47.md:596-598`).
- A 30-minute soak with 0 FIFO failures, and recovery from a killed game.
- For G54: the on-time flip rate with vsync
  (`ddlab_run.py 192.168.1.124 flip --res 800x600 --bpp 16 --frames 120`, `KMD/tools/ddlab_run.py:5`).
- Halo's Bink at least 10x faster after G61's stretch blit.

### 6.4 Risks that set the pace

- **SLI and the AA wedge record.**
  - Every SLI step is supervised, AA stays off (`Diag\SliAA=0`), and the shape is cfg 5 only.
  - Keep `SliPersistAll=0` except when hunting a wedge (`FIND:291`).
  - The 2026-09-30 freezes were AA-only (`FIND:427-431`).
- **A tiled colour buffer is unreadable to the CPU, the 2D engine and a linear scanout.**
  - S1 must move the scanout to the overlay (tiled enable `KMD/include/vcr_regs.h:146`) and resolve Locks.
  - Windowed D3D stays linear.
  - Render-to-texture targets stay linear, because the TMU has no tiled texture layout (`TL/README.md:534-536`).
- **The DirectDraw heap aligns to 16 bytes.** Tiled chain buffers need 4 KB-aligned private allocations
  (`TL/README.md:536-537`; `DES/G51.md:41-52`, the vendor's extra linear heap).
- **Vsync quantisation hides gains.** A step can show 0 change at 100 Hz until a frame crosses 20, 10 or 6.7 ms.
  Gate on `--novsync` probes and unquantised frame times, as well as fps.

---

## 7. Open questions

1. Does tiling the HAL's colour and Z buffers close the 2.1-3.6x per-pixel gap? The tiled lab has never run on
   silicon. If it does not, what else differs between Glide's and the HAL's per-pixel register state?
2. Will the lab be able to tile a fullscreen BACK buffer at all? It refuses a base off a 4 KB page, and the
   DirectDraw heap aligns to 16 bytes. If the back buffer is refused, the A/B measures Z only.
3. Does the linear penalty depend on the pitch? `perf` at 640x480 implies ~1 textured px/clk; fill at 1280x1024
   measures 0.45. Run the fill cases at 640x480x16.
4. E1: are memBase0 writes snooped by the slave chips? That decides SLI on PIO (T-A) or SLI after the CMDFIFO
   (T-B).
5. How much of UT2003's 116.7 ms DrawPrimitive is bus time, FIFO-full raster waits, and runtime software T&L?
   G46's D3DStats and D3DPerfTest are not built.
6. What is the software-T&L ceiling of the D3D8/9 runtime on the 2.0 GHz Athlon XP (SSE, no SSE2)? It bounds
   every transport gain for UE2, Halo and 3DMark.
7. What are SS2's and JK's real pass mixes (base, lightmap, blended, Z)? That decides whether the 2.1x or the
   3.6x tiled factor applies. The pixel counters were never read.
8. Do SS2 and JK create 2- or 3-buffer flip chains? At 100 Hz a 2-buffer chain shows 50 fps for any frame
   between 10 and 20 ms.
9. Glide's 32 bpp tiled fill was never measured (glidelab opens at 16 bpp), so the 32 bpp expectation for tiled +
   SLI has no anchor.
10. What does "better than the online benchmarks for the 6000" mean in numbers? No period or online V5 6000
    reference figures (3DMark2000, D3D game fps) are recorded in the repo. The only on-box D3D bar is AmigaMerlin
    UT99 D3DDrv at 69.1 / 69.5 fps (`V56K:91`).
11. 3DMark2000 and 2001 SE are on the share but not staged, and their batch flags are unconfirmed
    (`REP/perf.md:831-832`).
12. Does the FASTFILL clear run at single-chip speed under SLI on this board (SPEC L2705-2709, `DES/G51.md:97`)? That is G51
    bit 2's reason, and it is unmeasured.
