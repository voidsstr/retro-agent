# V5 6000 performance campaign - 2026-12-15 baseline on our whole stack (clean-room lane)

`.124`: Athlon XP 2400+ at 2004 MHz, V5 6000 (4x VSA-100, 64 MB a chip = 256 MB), 4-chip SLI cfg 5, no
AA. Stack: vcr-kmd master f1b3673f (vcrmp a47e964c / vcrdd f8364ee6), `PalGuard` 1, `ClutRead` 1,
LogLevel 3 for this boot (the deploy's), D3DSafe 19 / D3DFeat 3. Our h5 Glide `104fa84` (samemode,
md5 0fa2da0a) in system32. Our ICD 0.1.86 (97ac2aae). Measured with **vsync OFF**
(`FX_GLIDE_SWAPINTERVAL=0` in the run's launcher only), as the published numbers were. The box's own
state stays vsync ON.

## Baseline, 1024x768x32, no AA (`baseline_bench/`, `v56k_bench.py`)

| title | lane | fps | note |
|---|---|---|---|
| Quake III 1.32c, `demo four` | `quake3:retrogl` (game-local ICD 0.1.86 + system32 Glide) | **97.5** | = the 12-06 0.1.86 number |
| Quake II 3.20, `demo1` | `quake2:retrogl` | **156.9** | world single-pass (GL_SGIS_multitexture) |
| RtCW MP, `wolfbench` | `rtcw:retrogl` (system ICD) | 57.6, then **63.0-63.1** warm | see the A/B below |
| UT 436, UTbench | `ut99:opengl` (our ICD) | **56.9** | min 34.9 / max 95.7 |
| UT 436 | `ut99:glide` | - | skipped: GlideDrv is Glide 2 (16 bpp only) - its own 16 bpp cell |
| Serious Sam TFE | `serioussam` (OpenGL) | **92.4** | 93.3 without peaks |
| Serious Sam TSE | `serioussam2` (OpenGL) | **36.4** | 37.7 without peaks |
| Counter-Strike 1.6, `cs16_bench.dem` | `cs16` (system ICD) | **53.5** | |

Also through the desktop shortcut's own path (`lan_check.py`, `baseline_shortcut/`): ioquake3
`demo four` **98.4**, Quake II **156.3**.

## The colour fix costs nothing - RtCW A/B/A (`rtcw_samemode_ab/`)

| run | the PDEV under Glide | fps |
|---|---|---|
| A1 | samemode: 1024x768x**16** | 58.2 (first RtCW run of the set: cold file cache) |
| B | `FX_GLIDE_SAMEMODE_BPP=8`: the old 8 bpp | 63.0 |
| A2 | samemode: 16 bpp | **63.1** |

**A cold first run reads about 8% low.** RtCW's first run after other titles measured 57.6 and 58.2;
the next runs read 63. The campaign therefore warms each title up once before the measured run.

## Incident during the baseline (fixed)

The first attempt ran from a fresh worktree with no ICD build of its own. `v56k_bench.py` then
staged the MAIN tree's stale 0.1.76 over Quake III's game-local 0.1.86, and created a copy in
Quake II's tree. It was stopped before `rtcw:retrogl`, which writes `system32\retroicd.dll`. Both
files were put back (Quake III `97ac2aae` verified, Quake II's copy deleted), and the run's rows are
kept apart in `baseline_bench_aborted_0176/`. The bench now uses only the checkout's own build or
`$V56K_CLEANROOM_ICD`, and refuses to stage a build older than the box runs (commit 9dd44b99,
`tests/python/test_v56k_bench.py`).

## Where did October's 104.2 go? Not into the drivers (2026-12-15, `q3_bisect/`, `kmd_ab/`, `bootfresh/`, `q3_lowres/`, `desk_layout/`, `cpu_account/`, `prof/`)

Quake III 1.32c `demo four`, 1024x768x32, 4 chips, vsync off. October 1 (all-ours) read 104.2;
today 97.5. Every driver layer was swapped back to its October build, one at a time, and every
arm read the same:

| arm | ICD | Glide | kernel | fps |
|---|---|---|---|---|
| X0 | 0.1.86 | 104fa84 (0fa2da0a) | today (f8364ee6/a47e964c) | 97.6, 97.4 |
| X1 | 0.1.76 | 104fa84 | today | 94.1 (0.1.76's forced -0.5 LOD bias, as 12-06 measured) |
| X2 | 0.1.86 | 2df2f969 (Sept) | today | 97.5 |
| X3 | 0.1.76 | 2df2f969 | today | **94.1** = October's exact DLLs |
| K | 0.1.86 | 104fa84 | **9fefeec9** (the 10-01 kernel) | 97.5, 97.2 |

- **Not the CPU or PC:** 320x240x16 read 132.6 (133 in September). 640x480x32 read 125.6
  today against 121.5 in October, and 123.7 on the October kernel. CPU 2004 MHz then and now.
- **Not the card:** glidelab fill 640x480 cfg 5 read 1110.6 Mpix/s (October: 1110.7). The core
  clock reads 166.806 MHz on all four chips.
- **Not boot freshness:** runs 1-4 after a reboot read 97.3, 97.2, 97.4, 97.5. October's 123.2
  "first run" started at `picmip 1`.
- **Not the desktop layout:** with a 1280x1024x32@85 desktop (the October one) it read 97.7 and
  97.5.
- **Not a background thief:** typeperf over a run showed user 93-95%, DPC 1.5-3%, interrupts
  <1.5%, and no other process with CPU time in the timed window.
- **What it was: the game's config.** On 10-01/02, after the 104.2 run, `v56k_tune.py` set
  Quake III (and RtCW, SoF II, JKA) to its full-quality preset, and Quake II to full-colour
  trilinear textures (it had been 8-bit paletted, which is October's Quake II 174.6). The bench
  pins resolution, depths, picmip and compression, but not `r_detailtextures`,
  `r_dynamiclight` or `cg_shadows`. So a comparison row must pin every quality cvar to the
  review's preset.

## Where the frame goes at 1024x768x32 (`prof/`, ICD sampling profiler)

- 36.4% `quake3.exe`; 33.3% our Glide; 16.8% our ICD; 4.8% ntdll; 2.5% kernel32; 5.8% unattributed.
- About 17% of the samples are **Glide waiting on the card**:
  - `_grCommandTransportMakeRoom` 6.3% (command FIFO full);
  - `_grSstStatus` 6.1%;
  - `_grBufferNumPending` 3.0% (the swap queue, FX_GLIDE_SWAPPENDINGCOUNT 3);
  - `_grHwFifoPtr` 1.7%.
- The sampler counted another 14.5% as idle.
- **So this cell is card/bus-bound, not CPU-bound.** CPU-only savings move it little. What
  helps is less card work per frame: fewer command bytes per triangle, fewer state writes, no
  texture downloads inside the timed frames.
- The FIFO is already the hardware's maximum: 255 pages = 1020 KB (`MAXFIFOSIZE_16MB`, an
  8-bit page count). 2PPC is already forced on at every depth (`FX_GLIDE_2PPC` defaults to 1).
- **`r_primitives`** (`q3_primitives/`): 0 97.6, 1 90.8, 3 94.4, 2 97.5, 0 97.6. Engine-side
  strips cost more Mesa CPU than they save; shared vertices have to come from the ICD.

## The fair target

**GamersNexus 115.5** (`TARGETS.md`): `FOUR.DM_68`, Maximum settings, an Athlon XP 2600+ at
2.13 GHz with 256 KB L2 (like ours), Resource Group 1.05.04 drivers. x86-secret's 130.3 ran on a
Barton at 2142 MHz with 512 KB L2, a faster CPU.
