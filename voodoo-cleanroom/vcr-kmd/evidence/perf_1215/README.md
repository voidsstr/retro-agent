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

## THE ~10%: mipmap dithering in the Glide registry key (`lod_dither_ab/`, `lod_dither_titles/`)

The plan's critique found it, not a driver bisect. `HKLM\SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide`
(the 3dfx Control Panel's key; our Glide reads it through hwcGetenv: environment, then HKCU, then
this key) held **`FX_GLIDE_LOD_DITHER` = 1** ("MIP Map Dithering") by 12-05. It also held
`SSTH3_ALPHADITHERMODE` 3, `FX_GLIDE_SWAPPENDINGCOUNT` 1 ("Maximum Buffered Frames"), `FX_GLIDE_BPP` 16 and
`FX_GLIDE_2PPC` 1.

| title, 1024x768, cfg 5, vsync off | dither 1 (registry) | dither 0 (env) | gain |
|---|---|---|---|
| Quake III `demo four` x32 | 97.2, 97.5 | **108.1, 108.2** | +11.1% |
| RtCW `wolfbench` x32 | 61.7 | **68.2** | +10.5% |
| Serious Sam TSE x32 | 37.3 | **41.7** | +11.8% |
| Quake II `demo1` x32 | 159.1 | **170.3** | +7.0% |
| UT 436 GlideDrv x16 | 63.4 (warm) | 64.0 | +1% (CPU-bound) |
| CS 1.6 `cs16_bench.dem` x32 | 94.0 (warm 52.6) | 124.9 | noisy - needs a median |

**The user chose OFF (2026-12-15, "Off: speed").** The value was set to `"0"` (REG_SZ, read back) at 06:40;
the reviews ran with the vendor default, off. The bench now records every Glide setting from all
four sources in `versions.json` (commit 8b1a3034), so a key like this cannot hide again. One UT run
in `lod_dither_titles` exited before printing fps (`ut99-glide_warm_dither1`). Its log is in that folder.

## Round 1 of the GPU-side work (`opt_round1/`), Quake III 1024x768x32, dither off

| arm | build | fps |
|---|---|---|
| A0 / A1 | ICD 0.1.86 + Glide 0fa2da0a (deployed) | 107.8 / 108.4 |
| S0 | + Glide `retro3dfx-stats` 04f57c2 (40a967cb), stats unset | 108.4 (costs nothing) |
| S1 | same, `FX_GLIDE_STATS` set | 108.1, and the line below |
| T0 / T2 / T1 | ICD 0.1.87 (`retro3dfx-strips` 7024674): off / `RETROGL_STRIPS=2` (exact fans) / `=1` (strips) | 108.3 / 106.6 / 108.5 - **no gain; dropped** |
| U0 / U1 / U2 / U3 | ICD 0.1.88 (`retro3dfx-statetex` 583e3a8): off / `RETROGL_EXT_SHADOW=1` / `RETROGL_EAGER_TEX=1` / both | 108.0 / **109.7** / 107.8 / 109.4 |

**What the card is fed: Glide stats, steady block, 983 frames at 103.4 fps (`gstats_q3.jsonl`).**

| per frame | value |
|---|---|
| triangles from the ICD (array / drawtri / fan) | 5,515 (4,757 / 354 / 404) |
| culled on the CPU (back faces / zero area) | 1,785 (1,696 / 89) |
| vertices | 10,780; 335 KB of vertex data |
| command FIFO | 364 KB (about 38 MB/s; 0.35 wraps a frame) |
| FIFO-room waits | 10.7, 0.60 ms |
| swap-queue waits | 0.13, 0.35 ms |
| texture downloads in the timed frames | 0 (39 download frames, all at level load) |
| `_grValidateState` / register writes | 98 / 191 |

So:
- The bus is far from full.
- The CPU waits about 1 ms a frame (~10%). CPU and card are nearly balanced, about 8.7 ms
  against 9.7 ms.
- The card side is per-chip memory bandwidth: 32-bit colour + depth + 32-bit texels. That is
  why dithering (texture-cache misses) cost 11%, and why 16-bit textures had given +12.7%.
- Shared vertices cannot help, and they didn't.
- Skipping redundant state is a small real win: +1.3-1.6%; repeat before making it default.

## Texture compression: +6% for Quake III, user decision (`q3_compress/`)

Quake III `r_ext_compressed_textures 1` asks for GL_RGB4_S3TC. The ICD stores that as FXT1, the
VSA-100's own format (fxddtex.c `FX_COMPRESS_S3TC_AS_FXT1_HACK`). At 1024x768x32, dither off:
**114.4 / 114.9** compressed against **108.2** uncompressed (+6%); the log reads
"compressed textures: enabled/disabled".

Quality: matched engine shots of the same demo stretch (`shots/`, `lan_check.py --phases shot
--cvar`) are indistinguishable at full size. At 2x zoom the stone walls are slightly softer, with no
blocks or banding (`compare_off_top_on_bottom_zoom.png`: top off, bottom on).

Quake III's own default is uncompressed (id `tr_init.c`: `r_ext_compressed_textures "0"`), so the
reviews' rows were too and ours stay uncompressed for comparison. **User (2026-12-15): "default to
compressed, but allow me to change it in the 3dfx tool".** Built next:
- ICD 0.1.89 with `RETROGL_TEXCOMPRESS`;
- a "Texture compression" row in our 3dfx Control Panel;
- the per-box id Tech 3 preset asks for compression;
- the bench pins it off for comparison rows.

## The like-for-like non-AA matrix (`matrix_noaa/`, 2026-12-15)

Stack: vcr-kmd f8364ee6/a47e964c, Glide 0fa2da0a, ICD 0.1.86. Mipmap dithering off (registry),
textures uncompressed (`--cvar r_ext_compressed_textures=0` pinned: an earlier A/B had left `1`
in the game's q3config, see `aborted_compressed/`). 4 chips, cfg 5, vsync off; one warm-up run per
title discarded. References from `../perf_1205/TARGETS.md`.

| cell | ours | published | verdict |
|---|---|---|---|
| Quake III 640x480x32 | 125.7 | X86 148.2 (Barton 2142 MHz, 512 KB L2) | -15%, CPU-bound (our ceiling: 132.6 at 320x240) |
| Quake III 800x600x32 | 121.5 | X86 141.8 | -14%, CPU-bound |
| Quake III 1024x768x16 | 128.3 | SUD 192 (a lighter demo, inferred) | not comparable |
| Quake III 1024x768x32 | 108.4 | GN 115.5 (2.13 GHz T-bred), X86 130.3 | -6% / -17% |
| Quake III 1280x1024x32 | 74.5 | X86 92.1, RG 103.9 | -19%: card memory bandwidth |
| Quake III 1600x1200x16 | 78.7 | SUD 87 | -10% (AmigaMerlin on this box: 79.0) |
| Quake III 1600x1200x32 | 51.1 | SUD 63, PCW 60 | -19% (AmigaMerlin on this box: 51.3) |
| Quake II 640x480x16 | **201.8** | VAS 159.2 (other demo) | **beaten** |
| Quake II 1024x768x32 | **170.6** | VA 138.9, ML 131.5 | **beaten** |
| Quake II 1280x960x32 | **127.0** | 107.1 (at 1280x1024) | **beaten** |
| Quake II 1600x1200x16 | 88.5 | ML21 114 / 128 (`demo1.dm2`) | not like-for-like: our ICD renders a 16-bit request in 32-bit |
| RtCW 1024x768x32 | 64.7 | - | no published number |
| UT 436 GlideDrv 1024x768x16 | 63.3 | DGv 84 (Barton 3000+, FSB 333, Win98SE) | -25%, CPU-bound in the engine |
| Serious Sam TSE 1024x768x32 | 41.6 | RG 50.8 (1.4 GHz), 3DC 49.1 (1.0 GHz, WickedGL, 183 MHz card) | -18%: not the CPU |
| CS 1.6 1024x768x32 | **129.2** (median of 119.4 / 130.4 / 129.2) | LTT 119 (low confidence) | **beaten** |

Next levers, by cell:
- the CPU-bound Quake III cells: CPU-side ICD/Glide savings;
- Quake III at 1024 and above: compression (the user's default) and card-side bandwidth;
- Quake II 1600x1200x16: honour a 16-bit request;
- TSE: profile;
- AA cells: with the user present.

## Serious Sam TSE: what the card is fed (`prof/gstats_tse.jsonl`, 1024x768x32, 42.6 fps)

- **A game-local Glide does NOT shadow system32 for a title that reaches our ICD through
  Windows' opengl32.** opengl32 loads `system32\retroicd.dll`, and the ICD's `glide3x.dll` import
  is then resolved from system32. The stats Glide beside `Bin\SeriousSam.exe` was never loaded and
  wrote nothing. The game-local-shadow rule holds for a game-local ICD (Quake III's `retrogl.dll`).
  The stats build therefore went into system32 for one run (0fa2da0a was put back afterwards and
  verified).
- **The ICD profiler (RETROGL_PROF) does not arm on the opengl32 path either.** It arms in the
  ICD's own wglMakeCurrent, and opengl32 calls DrvSetContext. To fix in the next ICD build.
  `MESA_FX_INFO` must START with `r` (`env_check`), and its `%TEMP%\MESA.LOG` was created
  empty, most likely an unflushed stderr at exit.
- Glide stats, whole session (7,300 frames; the "steady" block is useless here: TSE downloads
  small textures in 7,085 of 7,300 frames), per frame:

| per frame | value |
|---|---|
| triangles | 14,165 (5,049 culled) |
| vertices | 25,256 |
| command FIFO | 829 KB (about 31 MB/s) |
| FIFO-room waits | 0.74 ms |
| swap waits | 0.20 ms |
| **idle waits** | **6.6, 1.22 ms** (pipeline drains) |
| **LFB locks** | **3.3** |
| status reads | 564 (Quake III: 123) |
| texture downloads | ~11 KB (dynamic) |

- **TSE is CPU-bound** (about 92% of each 23-27 ms frame the CPU is not waiting on the card).
  3DCenter's 49.1 ran on a 1.0 GHz CPU, so our CPU cost per frame for Serious Engine is far above
  the period drivers'. The 3.3 LFB locks and 6.6 drains a frame (most likely the engine's
  depth-buffer reads for lens-flare occlusion, inferred) serialise CPU and card. Next: the ICD
  profiler on the opengl32 path, then this title's hot spots.
