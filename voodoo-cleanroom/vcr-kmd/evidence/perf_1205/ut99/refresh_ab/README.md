# UT 436 Glide on `.124`: refresh, triple buffering, texture cache (2026-12-05)

The user's report: "unreal tournament lags / stutters once in a while and doesn't seem as fast as it should be."
The stutter was the agent watchdog (`../watchdog/`, `../hitch/`). This folder answers the speed half.

- **Box:** `.124`, Voodoo 5 6000 (4 chips, cfg 5, FSAA off), Athlon XP 2004 MHz.
- **Stack:** vcr-kmd vcrmp a89cd341 / vcrdd e8fb8d88, our h5 glide3x 07c96fd9. UT 436 GlideDrv →
  GlideXP 2.70 `glide2x.dll` → glide3x (`versions.json`).
- **Demo:** UTbench at 1024x768x16 (`v56k_bench.py --titles ut99:glide`). Each arm ran once,
  in this order, in one boot. Each row is 2937-2939 frames. `run_ab.sh` re-runs all six arms.

| arm | knobs | avg fps | UTbench min / max |
|---|---|---|---|
| A | vsync on (`FX_GLIDE_SWAPINTERVAL=1`), staged `RefreshRate=60Hz`: as played | 55.36 | 40.89 / 60.71 |
| B | A + `[GlideDrv.GlideRenderDevice] RefreshRate=100Hz` | **62.71** | 38.37 / 89.69 |
| C | B + `FX_GLIDE_ALLOC_COLOR=3` (triple buffering) | 62.52 | 39.64 / 89.47 |
| D | C + `[Engine.GameEngine] CacheSizeMegs=32` | 62.46 | 39.41 / 91.41 |
| E | vsync off, `CacheSizeMegs=32`, 60Hz | 63.17 | 39.52 / 86.82 |
| F | vsync off, 60Hz | 63.69 | 39.86 / 103.44 |

**Findings**

- **The staged 60Hz was the cap.** With vsync on, a 60 Hz mode holds UT to 60 fps (A's max is
  60.71). At 100 Hz, vsync on costs 1.5 % against vsync off (B vs F).
- **Past 100 Hz the CPU is the limit.** Vsync-off runs are 63-64 fps on the single-core
  Athlon, with 4 chips.
- **Triple buffering and a bigger texture cache do nothing here** (C, D, E). UTbench is a
  timedemo, so the level is already cached; a cache effect during live play is not measured.
- The arm B game log has no `Glide: Refresh ... failed, falling back` line, so 100 Hz was
  accepted at 1024x768.

**Fix:** agent 1.101.1, GAMERES `%GLIDEHZ%` (`agent/shared/gameres.h:gr_glide_hz`). It writes
the largest of GlideDrv's own rates (60/70/72/75/80/85/90/100/120) that is not above the
box's best at the title's target. The value goes into UT 436's `UnrealTournament.ini` and
`Voodoo.ini`, and into Unreal Gold's `Unreal.ini`. A box with no measured rate keeps the
staged 60Hz. Test: `tests/native/test_gameres.c::t_ue1_glidedrv_gets_the_tubes_best_rate`.

**Verified after the fix** (`after_fix/`): agent 1.101.1 was published, and `.124` updated at a `RESTART`. Its startup GAMERES pass changed 3 values: UT 436's `UnrealTournament.ini` and `Voodoo.ini`, and Unreal Gold's `Unreal.ini`, all to `RefreshRate=100Hz`. It reported `verify ok=88 wrong=0` with no command from us. UTbench was then run as played: vsync on and no bench ini knobs. It gave **62.31 fps avg, 39.78 min, 90.14 max** (2937 frames), against arm A's 55.36 / 60.71 max.

Files: `results.csv` (the bench rows, knobs in the `engine` column), `arm_X.log` (the bench's
own log, including the ini restore read-back), and `game_log_arm_X.log` (UT's `bench.log` for
that arm).
