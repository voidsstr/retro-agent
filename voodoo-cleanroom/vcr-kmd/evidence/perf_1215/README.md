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
