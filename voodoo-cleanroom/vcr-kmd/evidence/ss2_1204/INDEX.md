# System Shock 2 on the Voodoo 5 6000 (.124) — vcr-kmd D3D HAL, 2026-12-04

User report: *"the game runs with lots of artifacts and slowly - i also want more
higher resolutions with 32 bit color in that game."* This folder is the measured
evidence for all three. Stack: **vcr-kmd** (our miniport + display DLL, DX7 D3D HAL,
`vcrdd` 95678704), Diag `D3D32=1 D3DBigTex=7 SliAA=0`, `Reset3D` off, `LogLevel=2
LogEntries=16384`. Box: Athlon XP at 1503 MHz (FSB fell back to 100), desktop
1280x1024x32@85 on the Sony CPD-G200. Game: the staged retail tree (Dark engine,
SafeDisc v1 `SHOCK2.ICD` loader, unpatched 1.0), started through its staged
launcher. **All rows are vcr-kmd rows** — not AmigaMerlin, not the vintage H5 stack.

## 1. The artifacts are G03 (stale Glide/OpenGL combine state), proven A/B/A

| step | frames | what it shows |
|---|---|---|
| A: clean D3D after boot | `runA_*`, `t32_*` | renders as the .133 GeForce4 reference does (`compare/ref133_gf4_vs_ours_center.png`, `compare/diff_ref133_vs_ours_640.png`: the difference is dither/filter noise) |
| B: after one clean Quake II timedemo (MesaFX 0.1.84 over our h5 Glide, `g03_repro/q2/`, PASS 82.0 fps) | `g03_01..03`, `g03_idle_*`, `g03_50..52` | **lightmaps only, every textured surface black** — 80.7% of pixels differ from A |
| A again: `vcrctl reset-engine` (no title running), same launch | `g03c_*` | clean again |

`compare/g03_clean_afterQ2_afterReset.png` is the three side by side. Ring:
`g03_repro/ring_q2_then_ss2.tsv`. The D3D HAL draws through the extended combine
that MesaFX leaves in `combineMode` on the FBI and TMUs; nothing in the D3D path
re-establishes it. This is the **G03** defect of the D3D plan
(`../d3dplan_1112/designs/G03.md`); the fix is that design's D3D-owned register
baseline (`Diag\D3DSafe` bit 1), on top of the G01 command-FIFO guard (bit 0).
The user's session (SS2 after Quake II and Carmageddon II) is exactly case B.

## 2. The slowness is GPU fill on ONE chip — the clock A/B

Same scripted run (`tools/timedrun.sh`: new game, 60 s of the opening tram ride,
ESC, quit), same 1280x1024x16, only the master core clock changed live with
`vcrctl clock set` between runs (no title running), then restored:

| core clock | flips | in-game span | fps | ring |
|---|---|---|---|---|
| 166.806 MHz (stock, pllCtrl1 0xE721) | 754 | 59.30 s | **12.71** | `ring_clk167.tsv` |
| 149.744 MHz (0xF929) | 688 | 60.67 s | **11.33** | `ring_clk150.tsv` |

fps ratio **0.891** for a clock ratio **0.898**: the frame time is, within run
noise, entirely proportional to the GPU clock. Not the CPU, not the bus. (The
clock was restored and read back at 0xE721 / 166806 kHz on all four chips.)

### Frame rate against resolution (all 16 bpp, same tram scene)

| mode | flips / span | fps | ring |
|---|---|---|---|
| 640x480 | 668 / 16.91 s | 39.5 (short window incl. the start) | `ring_t32b.tsv` |
| 640x480 (MedSci, `first_level medsci1.mis`) | 7606 / 167.53 s | 45.4 | `ring_medsci.tsv` |
| 1024x768 | 8156 / 391.03 s | 20.86 | `ring_runA.tsv` |
| 1280x1024 | 3560 / 280.73 s | 12.69 | `ring_t32.tsv` |
| 1280x1024 | 754 / 59.30 s | 12.71 | `ring_clk167.tsv` |

Triangles per frame are constant (~1057, 0 clears, 5 texture flushes per context),
so the cost is per PIXEL: frame time ≈ 1.7 ms + **59 ns per screen pixel** — at
166.8 MHz that is **~9.8 GPU clocks per screen pixel**. With the D3D HAL drawing on
the master chip only (no SLI for D3D: perf plan P9) at one pixel per clock (2PPC
off: perf plan P2), that is ~10 pixel-pipeline passes over the screen per frame.
Next measurement: the hardware pixel counters (`fbiPixelsIn/Out`, perf plan P0)
to split depth complexity from per-pixel stalls.

### What one pixel costs on our HAL — `d3dprobe perf --fill` (2026-12-04)

The new fill mode of `tools/d3dprobe.c` (`perf --fill L`: L full-screen quads a
frame after a Clear, `--tex 0|1|2`, `--zt`, `--blend`, `--point`, `--minify K`;
`mpix_s = L·w·h·fps`), run through `tools/d3dprobe_run.py` by `tools/fillrun.py`.
Every row: fullscreen 1280x1024x16, `--novsync`, 8 layers, 120 frames, one chip
(the HAL draws on the master only), core clock read before the runs with `vcrctl
clock get` = 166.806 MHz. Raw RESULTs: `fill_1204.jsonl` (the first seven rows
were printed as summaries by the runner of the day and are recovered from the
session; the last two carry the whole RESULT).

| case | memory streams per pixel | Mpix/s | **px/clk** |
|---|---|---|---|
| Clear + Present only (`--fill 0`) | — | 667.8 fps | — |
| untextured, no Z | colour write | 159.2 | **0.955** |
| untextured + alpha blend | colour read + write | 78.1 | **0.468** |
| untextured + Z test/write (D16) | Z read + Z write + colour write | 60.1 | **0.360** |
| 1 texture, bilinear, 1:1 | texture read + colour write | 75.3 / 75.5 | **0.452** |
| 1 texture, point | texture read + colour write | 76.0 | 0.456 |
| 2 textures (TMU1 → TMU0) | 2 texture reads + colour write | 66.8 | 0.400 |
| 1 texture + Z | texture + Z read/write + colour write | 39.4 | **0.236** |

**Every extra memory stream roughly halves the rate.** Our own h5 Glide on the
same chip, same kernel driver, fills **330.2 Mpix/s flat = 1.98 px/clk and 315.8
blended = 1.89 px/clk** (`../glidelab/`, `vcrkmd-paced-2`, 1024x768, cfg 0):
blending costs Glide 4 %, and costs our HAL 51 %. Two differences can account
for it, and both are known gaps of the D3D plan:

* **Glide renders into TILED colour and depth buffers** (`gsst.c:2957`:
  `colBufferStride = strideInTiles | SST_BUFFER_MEMORY_TILED`, the aux buffer the
  same; its linear form is `#ifdef HAL_CSIM` only). **Our HAL's are LINEAR**
  (`include/vcr_3dseq.h:72-74`, `BS_LINEAR_STRIDE`; the DirectDraw heap is linear,
  `miniport/vcrmp_hw.c:607-611`). The chip spec says why that matters (SPEC
  §18.3, `avenger_spec.doc` L6052): *"Tiled memory is suited for 3D performance,
  where localized access is needed"*, and lists *"Tiled, interleaved bank memory
  organization for optimal performance"* (L6435). A tile is 128 bytes x 32 rows
  = 4 KB. The pattern above — one memory access per clock however the pixel's
  accesses are spread — is what un-coalesced linear accesses look like
  (inferred). **The A/B is the tiled buffer lab** (2026-12-04: built and
  host-tested, NOT yet run on silicon - `../../README.md`, "THE TILED BUFFER
  LAB"): with no title running, `vcrctl lab set 1` tiles the Z and `set 3` the Z
  and the colour buffer, the same `perf --fill` cases follow with `vcrctl lab`
  read after each, and `set 0` (or a reboot) ends it. Its numbers are lab rows,
  never product rows.
* **2PPC is off** (design G50): Glide's flat fill runs two pixels a clock; the
  HAL's untextured 0.955 is the one-pixel ceiling.

So System Shock 2's ~9.8 clocks per screen pixel are consistent with only ~2.3
layers of textured, Z-tested pixels at ~4.2 clocks each (inferred - Dark's real
mix of base, lightmap and blended passes is not measured; the pixel counters
would say): the cost is per pixel, in how our HAL lays out memory, more than in
Dark's overdraw. That contradicts G51's "Direct3D is transport-bound, SLI buys
nothing today" for this title: SS2 is fill-bound (§2's clock A/B).

### The same cases on Glide, same chip, same driver (2026-12-04, 21:29-21:43)

`glidelab fill` (`--tex 0|1|2`, `--zt`, `--point`, `--no2ppc`; built and run from the
glidefill branch at 8abb6bd3, landed on master unchanged as ff390eb5 / cf4bced2 /
d15b1ff0 = the branch's 45f09be8 / 870dc406 / 8abb6bd3) runs d3dprobe's cases through OUR h5 Glide (system32 `glide3x.dll`,
07c96fd9) on OUR vcr-kmd: one chip (cfg 0), 166.806 MHz read before each batch,
1280x1024x16@85 (Glide opens 16 bpp; 1280x1024@85 is the desktop's own mode, so
the CRT keeps the timing it already runs), 8 layers, 120 frames. Rows:
`glidefill_1204.jsonl`, by `tools/glidefill.py`. Glide renders into TILED colour and aux buffers; the HAL
column is the linear-target table above.

| case | Glide 2PPC | Glide 1PPC (`--no2ppc`) | our D3D HAL | Glide 1PPC / HAL |
|---|---|---|---|---|
| untextured, no Z | 1.927 | **0.999** | **0.955** | 1.05 |
| untextured + Z test/write | 1.656 | 0.941 | 0.360 | **2.6x** |
| 1 texture, bilinear | 1.465 | 0.938 | 0.452 | **2.1x** |
| 1 texture, point | 1.465 | | 0.456 | |
| 2 textures (always 1PPC in Glide) | 0.841 | | 0.400 | **2.1x** |
| 1 texture + Z | 0.891 | 0.851 | 0.236 | **3.6x** |
| 2 textures + Z (always 1PPC) | 0.625 | | 0.242 (1024x768) | **2.6x** |
| untextured + alpha blend | 1.788 | | 0.468 | |

**One pixel a clock, flat: the two are the same chip (0.999 vs 0.955).** The gap
opens with every memory stream a pixel adds. The HAL behaves like ~1 memory access
a clock - blend (2 streams) 0.47, Z (3) 0.36, texture + Z (4) 0.24 - while Glide,
at ONE pixel a clock, keeps Z alone at 0.94, a texture at 0.94 and texture + Z at
0.85. **2PPC is not the gap for SS2's kind of pixel**: it adds 5 % to texture + Z
(0.891 vs 0.851) and nothing to multi-texture, which Glide runs at 1PPC anyway.
What is left is the buffer layout - tiled in Glide, linear in the HAL - the
strongest remaining candidate (inferred until the tiled-target lab A/B runs on the
HAL itself). If the HAL's texture + Z cost fell to Glide's, SS2's fill share of a
frame would shrink ~3x; what then bounds it (CPU, transport) is not measured.

Not quite the same work, and in which direction: Glide's texture modulates a
constant colour (d3dprobe's an iterated diffuse); Glide's rows without Z have no
per-frame clear while d3dprobe's carry one colour clear a frame (at most 1/9 of the
work at 8 layers, so those HAL rows read up to ~11 % low - nowhere near 2-3.6x);
both map the texture 1:1 over the window, and both Z cases read, pass and write
every pixel (Glide: 16-bit LEQUAL against a 0xffff clear).

**Two traps on the way, both fixed:**
* **The first 10 Glide rows were retrace counts.** `.124` holds
  `FX_GLIDE_SWAPINTERVAL=1` in its machine AND user environment (the stability
  campaign's vsync for the games), and h5 Glide lets a value >= 0 replace every
  `grBufferSwap`'s own interval (`gpci.c:1868`, `gglide.c:2749`), so fill's
  `grBufferSwap(0)` waited for the retrace: 28.35 / 21.26 / 14.17 / 12.15 / 9.45
  fps = 85/3, /4, /6, /7, /9. They stay in the file (tagged glidelab 870dc406) as
  lower bounds; glidelab now pins `-1`, Glide's own "honour the app" default, in
  every run, and reports a value the box held as `inherited_swapinterval`.
  **A Glide fill number whose fps is refresh/k for a whole k is suspect.**
* **`glidelab_run.py`'s default `--glide` is gone from `.124`**:
  `C:\Games\Quake2Complete\glide3x.dll` was moved aside (`glide3x_38a891e8.bak`);
  our h5 build is system32's. The first try failed at LoadLibrary (error 126, before
  any mode set) and its RESULT was not valid JSON (the path's backslashes) - fixed
  in 8abb6bd3. Pass `--glide C:\WINDOWS\system32\glide3x.dll` on `.124`.

After the 22 Glide sessions `vcrctl reset-engine` ran (G03: Glide leaves the 3D
state a later D3D title inherits); the FIFO read clean.

### 32 bits a pixel costs twice as much (2026-12-04, 19:21-19:26)

Same tool and conditions (one chip, 166.806 MHz read before each set, `--novsync`,
8 layers, 120 frames), textured + Z cases, `--zfmt d16` at 16 bpp and `--zfmt
d24x8` at 32 bpp (rows in `fill_1204.jsonl`):

| mode | 1 texture + Z | 2 textures + Z |
|---|---|---|
| 1024x768x16 | 0.269 px/clk (44.9 Mpix/s) | 0.242 (40.3) |
| 1024x768x32 | **0.142** (23.6) | **0.129** (21.5) |
| 1280x960x32 | 0.126 (21.0) | 0.114 (19.0) |

32 bpp runs at 0.53x the 16 bpp rate: the bytes a pixel moves double and the rate
halves, as a memory-bound linear path would. Applied to SS2's ~9.8 clocks a pixel
at 16 bpp, a 32-bit NewDark display on TODAY's HAL would give roughly **11 fps at
1024x768x32 and 7 at 1280x960x32** (inferred: the same scene and pass mix, NewDark's
own costs not included) - against the 20.9 fps of vanilla 1024x768x16. 32-bit is
therefore worth staging only after the fill-rate work (tiled targets, 2PPC, D3D on
more than one chip), not before.

### The user's own session, from the ring (seq 17080-17450)

`ring_user_session_from17080.tsv` (pulled 19:28, no title running): the one SS2
context of the user's session ran **262 flips in 11.25 s = 23.3 fps at
1024x768x16@60** (mode 82; `flips 262: retrace 4, deadline 257`), 248,309
triangles (948 a frame), 30 texture flushes. It came 60 Hz because the desktop had
just been put at 1024x768x32@60 (mode 150, seq 17089; DirectDraw hands a title
that asks for refresh 0 the desktop's rate - every later run, with the desktop at
1280x1024x32@85, opened at 85 Hz). `GameResBoot` (11:51) shows the agent's startup
refresh raise ran and found nothing to raise then: the 60 Hz desktop came later.
`boxwatch_1725-1755.txt` and `agent124_log_to_1746.txt` are the session's
foreground/mode watch and the agent log; `research/` holds the research
workflow's synthesis and critic (`research_plan_critic_1204.json`) and the measured
PE/md5 tables it rests on.

## 3. Resolution and 32-bit colour — retail is 16-bit only

* `cam.cfg` `game_screen_size` **is** honoured above the menu's 1024x768:
  1280x1024x16@85 ran (`t32_*`, `configs/cam_after_t32.cfg`).
* `shock.cfg`'s `game_screen_depth 16` overrides `cam.cfg`. With depth 32 in
  **both** files (`configs/shock_test32.cfg`, `configs/cam_test32b.cfg`) the engine
  fell back to its default **640x480x16** (`t32b_*`, `ring_t32b.tsv`). The game
  rewrites `cam.cfg` on exit (`configs/cam_after_t32b.cfg`).
* Period sources agree: the retail Dark engine is fixed at 16 bpp; 32-bit came
  only with DDFix (a DirectDraw wrapper) and then **NewDark**, whose Direct3D 9
  display (`use_d3d_display`, `force_32bit`, `user_mode1..8`) is already proven on
  this HAL by Thief II NewDark 1.26 at 1280x960x32 (`../newdark_thief2/INDEX.txt`).
* `first_level <mission>.mis` in `cam.cfg` starts a new game in another mission
  (used for the MedSci frames, `ms_*`).

## Files

* `tools/` — the scripts that produced this (`ss2.py` drives the box one step at a
  time with the foreground checked before every key/click; `timedrun.sh`;
  `fpsring.py` computes fps from a ring dump; `hudburst.py`; `fillrun.py` runs
  the fill cases and appends every RESULT to `fill_1204.jsonl`; `glidefill.py`
  runs the same cases on Glide through the glidefill branch's `glidelab_run.py`
  and appends to `glidefill_1204.jsonl`).
* `configs/` — every `cam.cfg`/`shock.cfg` variant used, as copied off the box.
  `shock.cfg` is the staged original (md5 63c57511572aa5158b199bd662006ce4).
  `cam.cfg` (md5 ef4e6046bf229251d9b92e81bc6e1644, `game_screen_size 1024 768`)
  is the user's own file as found; it was put back on `.124` at the end
  (UPLOAD, read back identical) and the leftover `shock.cfg.orig` deleted.
  `GRLEDGER_124.TXT` is `.124`'s GAMERES ledger at the start.
* `user_session_ring_timeline_1735.txt` — the flight-recorder timeline of the
  user's own session (three Quake II GL sessions, Carmageddon II Glide in 4-chip
  SLI, then SS2 with no engine reset between them); `clk150_run.log` — the
  149.7 MHz run's step log; `gameres_124_1746.txt` — `GAMERES` on `.124` that
  afternoon (persisted desktop 1024x768@60); `findings_working_notes.md` — the
  day's G01/G03 notes as drafted, now in `retro-3dfx/FINDINGS.md`.
* `compare/` — side-by-sides used above.
* A GDI `SCREENSHOT` of a DirectDraw page-flipping title reads the fixed GDI
  primary, which is the front buffer only half the time: a frame can be a back
  buffer mid-render (Dark draws far to near, so an old HUD can linger). Judge
  correctness from several frames, not one.
